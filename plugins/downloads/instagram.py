# =============================================================================
# MÓDULO DE INSTAGRAM PARA TITAN BOT
# =============================================================================
# Descarga videos de Instagram (Reels, posts, etc.)
# =============================================================================

import requests
import json
import time
import base64
import hashlib
import hmac
import os
import asyncio
from typing import Optional, Dict
from pyrogram import Client
from pyrogram.types import Message
from pyrogram.errors import FloodWait
from utils.helper import (
    get_video_info,
    generate_thumbnail,
    get_filename_without_ext,
    progress_callback,
    progress_callback_sync
)

# La clave encontrada en el JavaScript del sitio
KEY = "8bX3rT!kV9pZq2^fL7sGm@wY4dJcH6zN0aB$eR1tUoQ8yFvKjL5xW#iP2nDgM4h"

# =============================================================================
# SISTEMA DE COLA PARA DESCARGAS DE INSTAGRAM
# =============================================================================

class InstagramQueue:
    """Cola asíncrona para procesar descargas de Instagram"""
    
    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue()
        self._processing = False
        self._worker_task: Optional[asyncio.Task] = None
        self._client = None
        self._cancel_events: Dict[str, asyncio.Event] = {}
        self._downloads_in_queue: set = set()
    
    def set_client(self, client):
        """Establece el cliente de Pyrogram"""
        self._client = client
    
    async def add_download(self, download_id: str, url: str, chat_id: int, message_thread_id: Optional[int] = None):
        """Agrega una descarga a la cola"""
        if download_id in self._downloads_in_queue:
            print(f"[Instagram Queue] Descarga {download_id} ya está en cola")
            return False
        
        self._cancel_events[download_id] = asyncio.Event()
        self._downloads_in_queue.add(download_id)
        
        await self._queue.put({
            "download_id": download_id,
            "url": url,
            "chat_id": chat_id,
            "message_thread_id": message_thread_id
        })
        print(f"[Instagram Queue] Descarga {download_id} agregada a la cola")
        return True
    
    async def start(self):
        """Inicia el worker de procesamiento"""
        if self._processing:
            return
        
        self._processing = True
        self._worker_task = asyncio.create_task(self._worker())
        print("[Instagram Queue] Worker iniciado")
    
    async def stop(self):
        """Detiene el worker de procesamiento"""
        self._processing = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        print("[Instagram Queue] Worker detenido")
    
    async def _worker(self):
        """Worker que procesa las descargas de la cola"""
        while self._processing:
            try:
                # Obtener descarga de la cola con timeout
                download_data = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            
            download_id = download_data["download_id"]
            print(f"[Instagram Queue] Procesando descarga {download_id}")
            
            try:
                # Obtener evento de cancelación
                cancel_event = self._cancel_events.get(download_id)
                
                # Procesar la descarga
                await _instagram_download_process(
                    self._client,
                    download_data["url"],
                    download_data["chat_id"],
                    download_data["message_thread_id"],
                    cancel_event
                )
                
            except Exception as e:
                print(f"[Instagram Queue] Error procesando descarga {download_id}: {e}")
            
            finally:
                # Limpiar
                if download_id in self._downloads_in_queue:
                    self._downloads_in_queue.remove(download_id)
                if download_id in self._cancel_events:
                    del self._cancel_events[download_id]
                self._queue.task_done()
    
    def cancel_download(self, download_id: str):
        """Cancela una descarga específica"""
        if download_id in self._cancel_events:
            self._cancel_events[download_id].set()
            print(f"[Instagram Queue] Descarga {download_id} cancelada")
            return True
        return False
    
    def get_status(self) -> dict:
        """Retorna el estado de la cola"""
        return {
            "processing": self._processing,
            "queue_size": self._queue.qsize(),
            "downloads_in_queue": len(self._downloads_in_queue)
        }

# Instancia global de la cola
instagram_queue = InstagramQueue()

# Diccionario para rastrear descargas activas de Instagram (compatibilidad)
instagram_active_downloads = {}

def get_instagram_info(ig_url):
    """Obtiene información de un reel/post de Instagram usando la API de delirius.online"""
    api_url = f"https://api.delirius.online/download/instagramv2?url={ig_url}"
    try:
        response = requests.get(api_url, timeout=30).json()
        if response.get("status") and "data" in response:
            data = response["data"]
            return {
                "success": True,
                "username": data.get("username", "unknown"),
                "caption": data.get("caption", ""),
                "download": data.get("download", []),
                "duration": 0
            }
        else:
            return {"success": False, "message": "No se pudo extraer la información"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def is_instagram_download_active(chat_id: int) -> bool:
    """Verifica si hay una descarga activa en el chat"""
    return chat_id in instagram_active_downloads and not instagram_active_downloads[chat_id].get("cancelled", False)


def cancel_instagram_download(chat_id: int) -> bool:
    """Cancela una descarga activa de Instagram"""
    if chat_id in instagram_active_downloads:
        instagram_active_downloads[chat_id]["cancelled"] = True
        return True
    return False


def get_instagram_download_status() -> dict:
    """Obtiene el estado de las descargas activas"""
    active = []
    for chat_id, info in instagram_active_downloads.items():
        if not info.get("cancelled", False):
            active.append({
                "chat_id": chat_id,
                "status": "active"
            })
    return {"active_downloads": active, "total": len(active)}


# =============================================================================
# HANDLER PARA EL COMANDO -ig (EJECUTA EN HILO SEPARADO)
# =============================================================================

async def instagram_download_handler(client: Client, message: Message):
    """
    Manejador del comando -ig
    Uso: -ig <url> o responder a un mensaje con URL de Instagram
    Agrega la descarga a la cola para procesamiento asíncrono
    """
    try:
        from utils.config import OWNER_ID
        print(f"[Instagram] Handler iniciado - message.chat.id: {message.chat.id}")
        await message.delete()
        print(f"[Instagram] Mensaje eliminado")
        
        # Verificar que sea el owner
        if message.from_user.id not in OWNER_ID:
            print(f"[Instagram] Usuario no es owner")
            return
        print(f"[Instagram] Usuario verificado como owner")
        
        # Obtener URL - del comando o de respuesta
        url = None
        
        if message.command and len(message.command) > 1:
            # URL proporcionada en el comando
            url = message.command[1]
        elif message.reply_to_message and message.reply_to_message.text:
            # Responder a un mensaje con URL
            text = message.reply_to_message.text
            import re
            urls = re.findall(r'https?://[^\s]+instagram\.com[^\s]*', text)
            if urls:
                url = urls[0]
        elif message.reply_to_message and message.reply_to_message.caption:
            # Responder a un mensaje con caption que contiene URL
            text = message.reply_to_message.caption
            import re
            urls = re.findall(r'https?://[^\s]+instagram\.com[^\s]*', text)
            if urls:
                url = urls[0]
        
        if not url:
            msg = await message.reply(
                "![❌](tg://emoji?id=5260342697075416641) **Error**: Debes proporcionar una URL de Instagram.\n"
                "**Uso:** `-ig <URL>`\n"
                "O responde a un mensaje que contenga una URL de Instagram."
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Generar ID único para la descarga
        import uuid
        download_id = str(uuid.uuid4())[:8]
        chat_id = message.chat.id
        message_thread_id = message.message_thread_id
        
        # Asegurar que el worker esté iniciado
        if not instagram_queue._processing:
            instagram_queue.set_client(client)
            await instagram_queue.start()
        
        # Agregar a la cola
        added = await instagram_queue.add_download(download_id, url, chat_id, message_thread_id)
        
        if not added:
            msg = await message.reply(
                "![❗️](tg://emoji?id=5258474669769497337) **Esta descarga ya está en cola**"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Obtener estado de la cola
        status = instagram_queue.get_status()
        
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **Descarga agregada a la cola**\n"
            f"**ID:** `{download_id}`\n"
            f"**En cola:** {status['queue_size']}"
        )
        await asyncio.sleep(5)
        await msg.delete()
        
    except Exception as e:
        print(f"[Instagram] Error en handler: {e}")
        try:
            msg = await message.reply(
                f"![❌](tg://emoji?id=5260342697075416641) **Error**: {str(e)}"
            )
            await asyncio.sleep(20)
            await msg.delete()
        except:
            pass


async def _instagram_download_process(client: Client, url: str, chat_id: int, message_thread_id: Optional[int], cancel_event: Optional[asyncio.Event] = None):
    """
    Proceso interno de descarga de Instagram (se ejecuta en segundo plano)
    """
    try:
        # Verificar cancelación
        if cancel_event and cancel_event.is_set():
            return
        
        # Enviar mensaje de inicio
        status_msg = await client.send_message(
            chat_id,
            "![🎭](tg://emoji?id=5258205968025525531) Obteniendo informacion del reel...",
            message_thread_id=message_thread_id
        )
        
        # Verificar cancelación
        if cancel_event and cancel_event.is_set():
            msg = await status_msg.edit(
                "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
            )
            await asyncio.sleep(20)
            await msg.delete()
            return
        
        # Obtener información del post
        ig_info = get_instagram_info(url)
        
        if not ig_info.get("success"):
            await status_msg.edit(
                f"![❌](tg://emoji?id=5260342697075416641) **Error**: {ig_info.get('message', 'Error desconocido')}"
            )
            return
        
        downloads = ig_info.get("download", [])
        caption = ig_info.get("caption", "")
        username = ig_info.get("username", "unknown")
        
        if not downloads:
            await status_msg.edit(
                "![❌](tg://emoji?id=5260342697075416641) **Error**: No se encontraron archivos para descargar."
            )
            return
        
        # Mostrar info del video
        await status_msg.edit(
            f"![🎭](tg://emoji?id=5258205968025525531) Post de @{username}\n"
            f"![⏲](tg://emoji?id=5258258882022612173) Elementos: {len(downloads)}\n\n"
            "![⬇️](tg://emoji?id=5258336354642697821) Descargando..."
        )
        
        downloads_folder = "downloads"
        os.makedirs(downloads_folder, exist_ok=True)
        
        for idx, item in enumerate(downloads, start=1):
            if cancel_event.is_set():
                break
                
            item_url = item.get("url")
            item_type = item.get("type", "video")
            ext = "jpg" if item_type == "image" else "mp4"
            
            if not item_url:
                continue

            # Verificar cancelación antes de descargar
            if cancel_event.is_set():
                msg = await status_msg.edit(
                    "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
                )
                await asyncio.sleep(20)
                await msg.delete()
                return
                
            await status_msg.edit(
                f"![⬇️](tg://emoji?id=5258336354642697821) Descargando elemento {idx}/{len(downloads)}..."
            )
            
            # Descargar el archivo
            file_filename = f"instagram_{int(time.time())}_{idx}.{ext}"
            file_path = os.path.join(downloads_folder, file_filename)
            
            # Descargar con progreso
            response = requests.get(item_url, stream=True, timeout=60)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1MB chunks
                    # Verificar cancelación
                    if cancel_event.is_set():
                        if os.path.exists(file_path):
                            try:
                                os.remove(file_path)
                            except:
                                pass
                        msg = await status_msg.edit(
                            "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
                        )
                        await asyncio.sleep(20)
                        await msg.delete()
                        return
                    
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
            
            # Verificar que el archivo se descargó correctamente
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                continue
            
            # Verificar tamaño del archivo
            file_size = os.path.getsize(file_path)
            print(f"[Instagram] Archivo descargado: {file_path} - Tamaño: {file_size} bytes")
            
            # Actualizar mensaje con progreso de subida
            await status_msg.edit(
                f"![⬆️](tg://emoji?id=5258043150110301407) Subiendo a Telegram elemento {idx}/{len(downloads)}..."
            )
            
            if item_type == "image":
                try:
                    await client.send_photo(
                        chat_id=chat_id,
                        photo=file_path,
                        message_thread_id=message_thread_id,
                        caption=f"{caption[:1000]}" if caption else f"",
                        progress=progress_callback_sync,
                        progress_args=(status_msg, "UPLOADING", False, cancel_event)
                    )
                except Exception as upload_error:
                    print(f"[Instagram] Error al subir foto: {upload_error}")
            else:
                # Es un video
                # Obtener información del video para la miniatura
                video_info = get_video_info(file_path)
                video_duration = video_info.get('duration', 0)
                
                # Generar miniatura (si falla, continuamos sin ella)
                thumbnail_path = None
                try:
                    thumbnail_path = generate_thumbnail(file_path)
                except Exception as e:
                    print(f"[Instagram] Error generando miniatura: {e}")
                
                # Enviar el video a Telegram
                try:
                    await client.send_video(
                        chat_id=chat_id,
                        video=file_path,
                        message_thread_id=message_thread_id,
                        caption=f"{caption[:1000]}" if caption else f"",
                        duration=video_duration,
                        thumb=thumbnail_path if thumbnail_path else None,
                        progress=progress_callback_sync,
                        progress_args=(status_msg, "UPLOADING", False, cancel_event)
                    )
                except Exception as upload_error:
                    print(f"[Instagram] Error al subir video: {upload_error}")
                    # Si falla con thumb, intentar sin ella
                    if thumbnail_path:
                        try:
                            await client.send_video(
                                chat_id=chat_id,
                                video=file_path,
                                message_thread_id=message_thread_id,
                                caption=f"{caption[:1000]}" if caption else f"![🎭](tg://emoji?id=5258205968025525531)",
                                duration=video_duration,
                                progress=progress_callback_sync,
                                progress_args=(status_msg, "UPLOADING", False, cancel_event)
                            )
                        except Exception as upload_error2:
                            print(f"[Instagram] Error al subir video sin thumb: {upload_error2}")
                
                # Limpiar thumbnail
                if thumbnail_path and os.path.exists(thumbnail_path):
                    try:
                        os.remove(thumbnail_path)
                    except:
                        pass
            
            # Limpiar archivo principal
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass
        
        # Eliminar mensaje de progreso
        await status_msg.delete()
        
        # Confirmación final
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **Descarga completada**"
        )
        await asyncio.sleep(5)
        await msg.delete()
        
    except asyncio.CancelledError:
        msg = await status_msg.edit(
            "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
        )
        await asyncio.sleep(20)
        await msg.delete()
    except Exception as e:
        print(f"[Instagram] Error general: {e}")
        try:
            msg = await status_msg.edit(
                f"![❌](tg://emoji?id=5260342697075416641) **Error**: {str(e)}"
            )
            await asyncio.sleep(20)
            await msg.delete()
        except:
            pass


# =============================================================================
# HANDLER PARA EL COMANDO -igcancel (CANCELAR DESCARGAS)
# =============================================================================

async def instagram_cancel_handler(client: Client, message: Message):
    """
    Manejador del comando -igcancel
    Cancela las descargas de Instagram en progreso
    """
    from utils.config import OWNER_ID
    await message.delete()
    
    # Verificar que sea el owner
    if message.from_user.id not in OWNER_ID:
        return
    
    # Si se proporciona un ID, cancelar esa descarga específica
    if len(message.command) > 1:
        download_id = message.command[1]
        if instagram_queue.cancel_download(download_id):
            msg = await message.reply(
                f"![✅](tg://emoji?id=5260726538302660868) **Descarga `{download_id}` cancelada**"
            )
            await asyncio.sleep(10)
            await msg.delete()
        else:
            msg = await message.reply(
                f"![❌](tg://emoji?id=5260342697075416641) **Descarga `{download_id}` no encontrada**"
            )
            await asyncio.sleep(10)
            await msg.delete()
        return
    
    # Cancelar todas las descargas de este chat
    chat_id = message.chat.id
    status = instagram_queue.get_status()
    
    if status['queue_size'] == 0 and status['downloads_in_queue'] == 0:
        msg = await message.reply(
            "![ℹ️](tg://emoji?id=5258503720928288433) No hay descargas de Instagram en cola."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Cancelar todas las descargas
    count = 0
    for download_id in list(instagram_queue._cancel_events.keys()):
        if instagram_queue.cancel_download(download_id):
            count += 1
    
    msg = await message.reply(
        f"![✅](tg://emoji?id=5260726538302660868) **{count} descarga(s) cancelada(s)**"
    )
    await asyncio.sleep(10)
    await msg.delete()


# =============================================================================
# HANDLER PARA EL COMANDO -igstatus (VER ESTADO)
# =============================================================================

async def instagram_status_handler(client: Client, message: Message):
    """
    Manejador del comando -igstatus
    Muestra el estado de las descargas de Instagram
    """
    from utils.config import OWNER_ID
    await message.delete()
    
    # Verificar que sea el owner
    if message.from_user.id not in OWNER_ID:
        return
    
    status = instagram_queue.get_status()
    
    status_text = f"![📸](tg://emoji?id=5442641323952401494) **Cola de Instagram**\n\n"
    status_text += f"**Procesando:** {'✅' if status['processing'] else '❌'}\n"
    status_text += f"**En cola:** {status['queue_size']}\n"
    status_text += f"**En proceso:** {status['downloads_in_queue']}\n"
    
    msg = await message.reply(status_text)
    await asyncio.sleep(10)
    await msg.delete()
