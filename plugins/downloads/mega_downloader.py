# =============================================================================
# MÓDULO DE MEGA DOWNLOADER PARA TITAN BOT
# =============================================================================
# Descarga archivos de Mega.nz y los sube a Telegram
# Usa la librería: https://github.com/ElJoker63/mega.py
# =============================================================================

import os
import re
import asyncio
import time
import requests
from typing import Optional, Dict, Any
from pyrogram import Client
from pyrogram.types import Message

# Importar la librería mega con un alias para evitar conflictos
import mega as mega_lib
from utils.helper import create_progress_bar, format_size, progress_callback, progress_callback_sync, get_video_info, generate_thumbnail, get_filename_without_ext
from utils.config import ENGINE

# Carpeta de descargas
DOWNLOADS_FOLDER = "downloads"
os.makedirs(DOWNLOADS_FOLDER, exist_ok=True)

# Diccionario para rastrear descargas activas
mega_active_downloads: Dict[int, Any] = {}

# Lock para acceso thread-safe
mega_lock = asyncio.Lock()


class MegaDownloader:
    """Clase para manejar descargas de Mega.nz"""
    
    def __init__(self):
        self._cancel_event = None
        self.mega = None
    
    def login(self):
        """Inicia sesión anónima en Mega"""
        self.mega = mega_lib.Mega()
        self.mega.login_anonymous()
        return self
    
    def set_cancel_event(self, chat_id: int):
        """Configura el evento de cancelación para un chat específico"""
        self._cancel_event = asyncio.Event()
        mega_active_downloads[chat_id] = {
            "cancel_event": self._cancel_event,
            "cancelled": False
        }
    
    def clear_cancel_event(self, chat_id: int):
        """Limpia el evento de cancelación"""
        if chat_id in mega_active_downloads:
            del mega_active_downloads[chat_id]
        self._cancel_event = None
    
    def check_cancelled(self) -> bool:
        """Verifica si la descarga fue cancelada"""
        if self._cancel_event and self._cancel_event.is_set():
            return True
        return False
    
    def get_file_info(self, url: str) -> dict:
        """
        Obtiene información del archivo desde Mega.nz
        
        Args:
            url: URL del archivo en Mega.nz
            
        Returns:
            Dict con información del archivo o None si hay error
        """
        try:
            if not self.mega:
                self.login()
            
            # Obtener información del archivo público
            file_info = self.mega.get_public_url_info(url)
            
            if file_info:
                return {
                    'filename': file_info.get('name', 'unknown'),
                    'size': file_info.get('size', 0),
                    'formatted_size': format_size(file_info.get('size', 0)),
                    'url': url,
                    'success': True
                }
            else:
                return {
                    'success': False,
                    'error': 'No se pudo obtener información del archivo'
                }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    async def download_file(self, url: str, dest_path: str, filename: str, file_size: int, 
                           status_msg=None, operation: str = "DOWNLOADING", chat_id: int = None) -> str:
        """
        Descarga el archivo desde Mega.nz con progreso
        
        Args:
            url: URL pública de Mega.nz
            dest_path: Ruta de destino
            filename: Nombre del archivo
            file_size: Tamaño del archivo en bytes
            status_msg: Mensaje de estado a actualizar
            operation: Nombre de la operación para la barra de progreso
            chat_id: ID del chat para verificar cancelación
            
        Returns:
            Ruta del archivo descargado o None/CANCELLED si hay error
        """
        if not self.mega:
            self.login()
        
        # Sanitizar nombre de archivo
        safe_filename = "".join(c for c in filename if c.isalnum() or c in '._- ')
        file_path = os.path.join(dest_path, safe_filename)
        
        # Obtener evento de cancelación
        cancel_event = None
        if chat_id and chat_id in mega_active_downloads:
            cancel_event = mega_active_downloads[chat_id].get("cancel_event")
        
        try:
            # Usar el método de descarga de la librería mega.py
            # Pero monitoreamos el archivo temporal para mostrar progreso
            
            # Crear archivo temporal para monitoreo
            temp_file = os.path.join(dest_path, f".mega_temp_{int(time.time())}.tmp")
            
            # Descargar usando requests con stream para control de progreso
            # Primero obtenemos el enlace de descarga directa desde Mega
            path = self.mega._parse_url(url).split("!")
            file_id = path[0]
            file_key = path[1]
            
            # Obtener URL de descarga
            file_data = self.mega._api_request({"a": "g", "g": 1, "p": file_id})
            
            if "g" not in file_data:
                return None
            
            file_url = file_data["g"]
            
            # Descargar con requests y monitoreo de progreso
            response = requests.get(file_url, stream=True, timeout=160)
            response.raise_for_status()
            
            downloaded = 0
            start_time = time.time()
            
            with open(temp_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1MB chunks
                    # Verificar cancelación
                    if cancel_event and cancel_event.is_set():
                        f.close()
                        if os.path.exists(temp_file):
                            os.remove(temp_file)
                        return "CANCELLED"
                    
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        # Reportar progreso usando el callback del helper
                        if status_msg and file_size > 0:
                            await progress_callback(downloaded, file_size, status_msg, operation)
            
            # Desencriptar el archivo
            from mega.crypto import base64_to_a32, a32_to_str, decrypt_attr, base64_url_decode
            from Crypto.Cipher import AES
            from Crypto.Util import Counter
            from mega.crypto import get_chunks
            
            file_key = base64_to_a32(file_key)
            k = (
                file_key[0] ^ file_key[4],
                file_key[1] ^ file_key[5],
                file_key[2] ^ file_key[6],
                file_key[3] ^ file_key[7],
            )
            iv = file_key[4:6] + (0, 0)
            
            k_str = a32_to_str(k)
            counter = Counter.new(128, initial_value=((iv[0] << 32) + iv[1]) << 64)
            aes = AES.new(k_str, AES.MODE_CTR, counter=counter)
            
            # Desencriptar archivo
            with open(temp_file, 'rb') as temp_f:
                with open(file_path, 'wb') as out_f:
                    for chunk_start, chunk_size in get_chunks(file_size):
                        chunk = temp_f.read(chunk_size)
                        if not chunk:
                            break
                        decrypted_chunk = aes.decrypt(chunk)
                        out_f.write(decrypted_chunk)
                        
                        # Verificar cancelación durante desencriptación
                        if cancel_event and cancel_event.is_set():
                            out_f.close()
                            temp_f.close()
                            if os.path.exists(file_path):
                                os.remove(file_path)
                            if os.path.exists(temp_file):
                                os.remove(temp_file)
                            return "CANCELLED"
            
            # Eliminar archivo temporal
            if os.path.exists(temp_file):
                os.remove(temp_file)
            
            # Actualización final forzada
            if status_msg and file_size > 0:
                await progress_callback(file_size, file_size, status_msg, operation, force_update=True)
            
            return file_path
            
        except asyncio.CancelledError:
            # Limpiar archivos parciales
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass
            temp_file = os.path.join(dest_path, f".mega_temp_{int(time.time())}.tmp")
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass
            return "CANCELLED"
        except Exception as e:
            # Limpiar archivos parciales
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass
            print(f"[Mega] Error descargando: {e}")
            return None


# Instancia global
mega_downloader = MegaDownloader()


# =============================================================================
# FUNCIONES PÚBLICAS
# =============================================================================

def is_mega_download_active(chat_id: int) -> bool:
    """Verifica si hay una descarga activa en el chat"""
    return chat_id in mega_active_downloads and not mega_active_downloads[chat_id].get("cancelled", False)


def cancel_mega_download(chat_id: int) -> bool:
    """Cancela una descarga activa de Mega"""
    if chat_id in mega_active_downloads:
        mega_active_downloads[chat_id]["cancelled"] = True
        event = mega_active_downloads[chat_id].get("cancel_event")
        if event:
            event.set()
        return True
    return False


def cancel_all_mega_downloads() -> int:
    """Cancela todas las descargas activas de Mega"""
    count = 0
    for chat_id in list(mega_active_downloads.keys()):
        if cancel_mega_download(chat_id):
            count += 1
    return count


def get_mega_download_status() -> dict:
    """Obtiene el estado de las descargas activas"""
    active = []
    for chat_id, info in mega_active_downloads.items():
        if not info.get("cancelled", False):
            active.append({
                "chat_id": chat_id,
                "status": "active"
            })
    return {"active_downloads": active, "total": len(active)}


async def extract_mega_url(text: str) -> Optional[str]:
    """Extrae URL de Mega de un texto"""
    patterns = [
        r'https?://mega\.nz/file/[^\s]+',
        r'https?://mega\.nz/folder/[^\s]+',
    ]
    
    for pattern in patterns:
        urls = re.findall(pattern, text)
        if urls:
            return urls[0]
    return None


async def is_mega_url(text: str) -> bool:
    """Verifica si el texto contiene una URL de Mega"""
    url = await extract_mega_url(text)
    return url is not None


# =============================================================================
# HANDLER PARA EL COMANDO -mega
# =============================================================================

async def mega_download_handler(client: Client, message: Message):
    """
    Handler para el comando -mega o detección automática de URLs de Mega
    Soporta: -mega URL o respondiendo a un mensaje con URL de Mega
    """
    from utils.config import OWNER_ID
    
    if message.from_user.id not in OWNER_ID:
        return
    
    await message.delete()
    
    chat_id = message.chat.id
    
    # Extraer URL del mensaje o del mensaje reply
    text = message.text or message.caption
    
    # Si es reply, intentar obtener URL del mensaje original
    if message.reply_to_message:
        reply_text = message.reply_to_message.text or message.reply_to_message.caption
        if reply_text:
            text = reply_text
    
    if not text:
        msg = await message.reply("❌ **No se encontró URL de Mega**")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    url = await extract_mega_url(text)
    
    if not url:
        msg = await message.reply(
            "❌ **URL de Mega no válida**\n\n"
            "Formatos soportados:\n"
            "• https://mega.nz/file/...\n"
            "• https://mega.nz/folder/..."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Verificar si hay descarga activa
    if is_mega_download_active(chat_id):
        msg = await message.reply(
            "⚠️ **Ya hay una descarga de Mega en progreso**\n"
            "Espera a que termine o usa `-mcancel` para cancelar."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Mensaje de inicio
    status_msg = await message.reply(
        "![🔗](tg://emoji?id=5429571366384842791) **Procesando enlace de Mega...**"
    )
    
    # Crear evento de cancelación
    cancel_event = asyncio.Event()
    mega_active_downloads[chat_id] = {
        "cancel_event": cancel_event,
        "cancelled": False,
        "files": []
    }
    
    # Ejecutar la descarga en una tarea separada
    async def run_mega_download():
        try:
            await _mega_download_process(client, message, url, status_msg, cancel_event)
        finally:
            # Limpiar al terminar
            if chat_id in mega_active_downloads:
                del mega_active_downloads[chat_id]
    
    # Crear tarea asíncrica
    task = asyncio.create_task(run_mega_download())
    mega_active_downloads[chat_id]["task"] = task
    
    # Responder inmediatamente al usuario
    msg = await message.reply(
        "![✅](tg://emoji?id=5260726538302660868) **Descarga de Mega iniciada en segundo plano**\n"
        "Puedes usar otros comandos mientras descarga.\n"
        "Usa `-mcancel` para cancelar."
    )
    await asyncio.sleep(10)
    await msg.delete()


async def _mega_download_process(client: Client, message: Message, url: str, status_msg, cancel_event):
    """
    Proceso interno de descarga de Mega (se ejecuta en segundo plano)
    """
    chat_id = message.chat.id
    await message.delete()
    # Si se llama desde la cola, registrar el cancel_event
    if chat_id not in mega_active_downloads and cancel_event:
        mega_active_downloads[chat_id] = {
            "cancel_event": cancel_event,
            "cancelled": False,
            "files": []
        }
    
    try:
        # Obtener información del archivo
        if status_msg:
            await status_msg.edit(
                "![🔍](tg://emoji?id=5258289810082111221) **Obteniendo información del archivo...**"
            )
        else:
            print(f"[Mega] Obteniendo información del archivo para chat {chat_id}")
        
        # Inicializar downloader
        mega_downloader.login()
        file_info = mega_downloader.get_file_info(url)
        
        if not file_info.get('success'):
            error_msg = f"![❌](tg://emoji?id=5260342697075416641) Error: {file_info.get('error', 'Error desconocido')}"
            if status_msg:
                await status_msg.edit(error_msg)
            else:
                print(f"[Mega] Error: {file_info.get('error', 'Error desconocido')}")
            return
        
        filename = file_info['filename']
        file_size = file_info['size']
        formatted_size = file_info['formatted_size']
        
        # Actualizar lista de archivos
        mega_active_downloads[chat_id]["files"] = [file_info]
        
        # Mostrar información del archivo
        info_text = (
            f"![📄](tg://emoji?id=5258289810082111221) **Archivo encontrado:**\n"
            f"**Nombre:** `{filename}`\n"
            f"**Tamaño:** `{formatted_size}`\n\n"
            f"![⬇️](tg://emoji?id=5258336354642697821) **Iniciando descarga...**"
        )
        if status_msg:
            await status_msg.edit(info_text)
            await asyncio.sleep(1)
        else:
            print(f"[Mega] Archivo: {filename} ({formatted_size})")
        
        # Verificar cancelación
        if cancel_event and cancel_event.is_set():
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            return
        
        # Descargar archivo con barra de progreso
        file_path = await mega_downloader.download_file(
            url=url,
            dest_path=DOWNLOADS_FOLDER,
            filename=filename,
            file_size=file_size,
            status_msg=status_msg,
            operation=f"DOWNLOADING",
            chat_id=chat_id
        )
        
        # Verificar si fue cancelado
        if file_path == "CANCELLED":
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            return
        
        if not file_path or not os.path.exists(file_path):
            if status_msg:
                await status_msg.edit(
                    f"![❌](tg://emoji?id=5260342697075416641) Error al descargar el archivo"
                )
            return
        
        # Verificar cancelación antes de subir
        if cancel_event and cancel_event.is_set():
            if os.path.exists(file_path):
                os.remove(file_path)
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            return
        
        # Subir a Telegram
        if status_msg:
            upload_progress_text = create_progress_bar(0, file_size, f"UPLOADING")
            try:
                await status_msg.edit(text=f"![⬆️](tg://emoji?id=5258043150110301407) {upload_progress_text}")
            except:
                pass
        
        file_ext = os.path.splitext(filename)[1].lower()
        video_exts = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm']
        audio_exts = ['.mp3', '.m4a', '.wav', '.flac', '.aac', '.ogg']
        photo_exts = ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp']
        
        try:
            # Obtener nombre sin extensión
            name_without_ext = get_filename_without_ext(filename)
            
            # Variables para thumbnail y duración
            thumbnail_path = None
            video_duration = None
            
            if not client:
                print(f"[Mega] No hay cliente disponible para subir el archivo")
                return
            
            if file_ext in video_exts:
                # Obtener información del video y generar miniatura
                video_info = get_video_info(file_path)
                video_duration = video_info.get('duration', 0)
                thumbnail_path = generate_thumbnail(file_path)
                
                await client.send_video(
                    chat_id=message.chat.id,
                    video=file_path,
                    message_thread_id=message.message_thread_id,
                    caption=f"`{name_without_ext}`",
                    duration=video_duration,
                    thumb=thumbnail_path,
                    progress=progress_callback_sync if status_msg else None,
                    progress_args=(status_msg, f"UPLOADING") if status_msg else None
                )
            elif file_ext in audio_exts:
                await client.send_audio(
                    chat_id=message.chat.id,
                    audio=file_path,
                    message_thread_id=message.message_thread_id,
                    caption=f"`{name_without_ext}`",
                    progress=progress_callback_sync if status_msg else None,
                    progress_args=(status_msg, f"UPLOADING") if status_msg else None
                )
            elif file_ext in photo_exts:
                await client.send_photo(
                    chat_id=message.chat.id,
                    photo=file_path,
                    message_thread_id=message.message_thread_id,
                    caption=f"`{name_without_ext}`",
                    progress=progress_callback_sync if status_msg else None,
                    progress_args=(status_msg, f"UPLOADING") if status_msg else None
                )
            else:
                await client.send_document(
                    chat_id=message.chat.id,
                    document=file_path,
                    message_thread_id=message.message_thread_id,
                    caption=f"`{name_without_ext}`",
                    progress=progress_callback_sync if status_msg else None,
                    progress_args=(status_msg, f"UPLOADING") if status_msg else None
                )
            
            # Limpiar miniatura
            if thumbnail_path and os.path.exists(thumbnail_path):
                try:
                    os.remove(thumbnail_path)
                except:
                    pass
            
        except Exception as upload_err:
            error_text = f"![❌](tg://emoji?id=5260342697075416641) Error subiendo `{filename}`: {str(upload_err)}"
            if client:
                msg = await message.reply(error_text)
                await asyncio.sleep(5)
                await msg.delete()
            else:
                print(f"[Mega] Error subiendo: {upload_err}")
        
        # Eliminar mensaje de progreso
        if status_msg:
            try:
                await status_msg.delete()
            except:
                pass
        
        # Confirmación final
        if client:
            try:
                msg = await message.reply(
                    f"![✅](tg://emoji?id=5260726538302660868) **Descarga completada**\n"
                    f"**Archivo:** `{filename}`"
                )
                await asyncio.sleep(5)
                await msg.delete()
            except:
                pass
        else:
            print(f"[Mega] Descarga completada: {filename}")
        
    except asyncio.CancelledError:
        if status_msg:
            try:
                msg = await status_msg.edit(
                    "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**"
                )
                await asyncio.sleep(20)
                await msg.delete()
            except Exception:
                pass
    except Exception as e:
        print(f"[Mega] Error general: {e}")
        try:
            if status_msg:
                msg = await status_msg.edit(
                    f"![❌](tg://emoji?id=5260342697075416641) Error: `{str(e)}`"
                )
                await asyncio.sleep(20)
                await msg.delete()
        except Exception:
            pass


# =============================================================================
# HANDLER PARA EL COMANDO -mcancel (CANCELAR DESCARGAS)
# =============================================================================

async def mega_cancel_handler(client: Client, message: Message):
    """
    Manejador del comando -mcancel
    Cancela las descargas de Mega en progreso
    """
    from utils.config import OWNER_ID
    await message.delete()
    
    # Verificar que sea el owner
    if message.from_user.id not in OWNER_ID:
        return
    
    chat_id = message.chat.id
    
    # Obtener argumentos
    args = message.text.split()
    
    # Si es "all", cancelar todas las descargas
    if len(args) > 1 and args[1].lower() == "all":
        count = cancel_all_mega_downloads()
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **{count} descarga(s) de Mega cancelada(s)**"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Cancelar descarga en el chat actual
    if is_mega_download_active(chat_id):
        cancel_mega_download(chat_id)
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **Descarga de Mega cancelada**"
        )
        await asyncio.sleep(10)
        await msg.delete()
    else:
        msg = await message.reply(
            f"![⚠️](tg://emoji?id=5258474669769497337) **No hay descargas de Mega activas en este chat**"
        )
        await asyncio.sleep(10)
        await msg.delete()
