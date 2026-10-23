# =============================================================================
# MÓDULO DE TERABOX PARA TITAN BOT
# =============================================================================
# Descarga archivos de Terabox y los sube a Telegram
# =============================================================================

import cloudscraper
import requests
import asyncio
import os
import threading
from pyrogram import Client
from pyrogram.types import Message
from pyrogram.errors import FloodWait
from utils.helper import (
    get_video_info,
    generate_thumbnail,
    get_filename_without_ext,
    safe_delete_file,
    progress_callback,
    create_progress_bar,
    format_size
)

# Carpeta de descargas
DOWNLOADS_FOLDER = "downloads"

# Headers para la API de Terabox
TERABOX_HEADERS = {"Referer": "https://teraboxdl.site/"}

# API endpoints de Terabox
API_ENDPOINTS = [
    "https://www.teraboxdl.site/api/proxy",
    "https://teraboxdl.site/api/proxy",
]

# Headers para descargar segmentos m3u8
M3U8_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://teraboxdl.site/"
}

# Dominios soportados de Terabox
TERABOX_DOMAINS = [
    'terabox.com', '1024terabox.com', 'teraboxapp.com', 'freeterabox.com', 'terabox.app',
    'mirrobox.com', 'nephobox.com', '1024tera.com', '4funbox.com', '4funbox.co',
    'momerybox.com', 'tibibox.com', 'teraboxlink.com', 'terasharelink.com', 'terafileshare.com',
    'teraboxshare.com', 'terabox.club', 'teraboxurl.com', 'terasharefile.com', 'terabox.fun',
    'gibibox.com', 'terabox1024.com', 'terabox.space', 'terabox.site', 'terabox.link'
]

# Scraper con cloudscraper
scraper = cloudscraper.create_scraper(
    browser={
        'browser': 'chrome',
        'platforms': ['desktop'],
        'desktop': {'platform': 'Windows', 'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    }
)


def is_terabox_url(url: str) -> bool:
    """Verifica si la URL es de un dominio de TeraBox"""
    return any(domain in url.lower() for domain in TERABOX_DOMAINS)

# =============================================================================
# SISTEMA DE DESCARGAS EN HILO SEPARADO
# =============================================================================

# Diccionario para rastrear descargas activas de TeraBox
# Estructura: {chat_id: {"task": asyncio.Task, "cancelled": bool, "files": list}}
terabox_active_downloads = {}

# Lock para acceso thread-safe al diccionario
terabox_lock = asyncio.Lock()


def is_terabox_download_active(chat_id: int) -> bool:
    """Verifica si hay una descarga activa en el chat"""
    return chat_id in terabox_active_downloads and not terabox_active_downloads[chat_id].get("cancelled", False)


def cancel_terabox_download(chat_id: int) -> bool:
    """Cancela una descarga activa de TeraBox"""
    if chat_id in terabox_active_downloads:
        terabox_active_downloads[chat_id]["cancelled"] = True
        task = terabox_active_downloads[chat_id].get("task")
        if task and not task.done():
            task.cancel()
        return True
    return False


def cancel_all_terabox_downloads() -> int:
    """Cancela todas las descargas activas de TeraBox"""
    count = 0
    for chat_id in list(terabox_active_downloads.keys()):
        if cancel_terabox_download(chat_id):
            count += 1
    return count


def get_terabox_download_status() -> dict:
    """Obtiene el estado de las descargas activas"""
    active = []
    for chat_id, info in terabox_active_downloads.items():
        if not info.get("cancelled", False):
            files = info.get("files", [])
            active.append({
                "chat_id": chat_id,
                "files_count": len(files),
                "status": "active" if not info.get("task", None).done() else "finishing"
            })
    return {"active_downloads": active, "total": len(active)}


def is_m3u8_url(url: str) -> bool:
    """Verifica si la URL es un archivo m3u8 por la extensión o contenido"""
    if not url:
        return False
    url_lower = url.lower()
    if '.m3u8' in url_lower or 'm3u8' in url_lower:
        return True
    return False


def check_url_is_m3u8(url: str) -> bool:
    """Verifica si una URL devuelve contenido m3u8"""
    try:
        resp = requests.head(url, headers=M3U8_HEADERS, timeout=10, allow_redirects=True)
        content_type = resp.headers.get('Content-Type', '').lower()
        if 'mpegurl' in content_type or 'vnd.apple' in content_type:
            print(f"[TeraBox] URL detectada como m3u8 por Content-Type: {content_type}")
            return True
        if '.m3u8' in resp.url.lower():
            return True
    except Exception as e:
        print(f"[TeraBox] Error verificando URL: {e}")
    return False


def parse_m3u8(m3u8_content: str, base_url: str) -> list:
    """
    Parsea un archivo m3u8 y devuelve lista de segmentos
    
    Args:
        m3u8_content: Contenido del archivo m3u8
        base_url: URL base para resolver segmentos relativos
        
    Returns:
        Lista de URLs de segmentos
    """
    segments = []
    lines = m3u8_content.split('\n')
    
    base_url_dir = base_url.rsplit('/', 1)[0]
    
    for line in lines:
        line = line.strip()
        if line and not line.startswith('#'):
            if line.startswith('http'):
                segments.append(line)
            elif line.endswith('.m3u8'):
                segments.append(f"{base_url_dir}/{line}")
            else:
                segments.append(f"{base_url_dir}/{line}")
    
    print(f"[TeraBox] Parseado m3u8: {len(segments)} segmentos/urls encontradas")
    return segments


async def download_m3u8_video(m3u8_url: str, output_path: str, status_msg=None, operation: str = "DOWNLOADING", chat_id: int = None) -> str:
    """
    Descarga un video desde una URL m3u8
    
    Args:
        m3u8_url: URL del archivo m3u8
        output_path: Ruta donde guardar el video descargado
        status_msg: Mensaje de estado para actualizar progreso
        operation: Nombre de la operación
        chat_id: ID del chat para verificar cancelación
        
    Returns:
        Ruta del archivo descargado o None si hay error
    """
    from urllib.parse import urljoin
    
    cancel_event = None
    if chat_id and chat_id in terabox_active_downloads:
        cancel_event = terabox_active_downloads[chat_id].get("cancel_event")
    
    try:
        await status_msg.edit(f"![🔍](tg://emoji?id=5258289810082111221) **Descargando playlist m3u8...**")
        
        print(f"[TeraBox] Descargando m3u8 desde: {m3u8_url}")
        response = requests.get(m3u8_url, headers=M3U8_HEADERS, timeout=30)
        response.raise_for_status()
        
        m3u8_content = response.text
        base_url = m3u8_url
        print(f"[TeraBox] m3u8 content length: {len(m3u8_content)} chars")
        
        segments = parse_m3u8(m3u8_content, base_url)
        
        if not segments:
            print("[TeraBox] No se encontraron segmentos en el m3u8")
            print(f"[TeraBox] m3u8 content preview: {m3u8_content[:500]}")
            return None
        
        if any('.m3u8' in s for s in segments):
            print("[TeraBox] Detectado subm3u8, obteniendo playlist de mayor calidad...")
            for s in segments:
                if '.m3u8' in s:
                    m3u8_url = s
                    break
            print(f"[TeraBox] Nueva m3u8 url: {m3u8_url}")
            response = requests.get(m3u8_url, headers=M3U8_HEADERS, timeout=30)
            response.raise_for_status()
            m3u8_content = response.text
            segments = parse_m3u8(m3u8_content, m3u8_url)
            print(f"[TeraBox] Nueva cantidad de segmentos: {len(segments)}")
        
        total_segments = len(segments)
        print(f"[TeraBox] Descargando {total_segments} segmentos...")
        
        initial_progress = create_progress_bar(0, total_segments, "DOWNLOADING: DESCARGANDO")
        try:
            await status_msg.edit(text=initial_progress)
        except:
            pass
        
        temp_dir = os.path.join(DOWNLOADS_FOLDER, "temp_m3u8")
        os.makedirs(temp_dir, exist_ok=True)
        
        segment_files = []
        failed_segments = []
        
        async def download_segment(idx: int, segment_url: str) -> tuple:
            """Descarga un segmento de forma asíncrona"""
            try:
                loop = asyncio.get_event_loop()
                seg_response = await loop.run_in_executor(
                    None,
                    lambda: requests.get(segment_url, headers=M3U8_HEADERS, timeout=60)
                )
                seg_response.raise_for_status()
                
                segment_path = os.path.join(temp_dir, f"segment_{idx:05d}.ts")
                with open(segment_path, 'wb') as f:
                    f.write(seg_response.content)
                
                return idx, segment_path, None
            except Exception as e:
                print(f"[TeraBox] Error segmento {idx}: {e}")
                return idx, None, str(e)
        
        print(f"[TeraBox] Descargando {total_segments} segmentos concurrentemente...")
        
        tasks = [download_segment(idx, url) for idx, url in enumerate(segments)]
        
        completed = []
        last_update = 0
        
        for task in asyncio.as_completed(tasks):
            result = await task
            idx, path, err = result
            if path:
                segment_files.append(path)
            else:
                failed_segments.append(idx)
            completed.append(idx)
            
            current_time = asyncio.get_event_loop().time()
            if current_time - last_update > 5 and status_msg:
                progress_text = create_progress_bar(
                    len(segment_files),
                    total_segments,
                    f"{operation}: DESCARGANDO"
                )
                try:
                    await status_msg.edit(text=progress_text)
                except:
                    pass
                last_update = current_time
        
        print(f"[TeraBox] Segmentos descargados: {len(segment_files)}/{total_segments}, fallidos: {len(failed_segments)}")
        
        segment_files.sort(key=lambda x: int(os.path.basename(x).split('_')[1].split('.')[0]))
        
        if status_msg and total_segments > 0:
            progress_text = create_progress_bar(
                len(segment_files),
                total_segments,
                f"{operation}: DESCARGANDO"
            )
            try:
                await status_msg.edit(text=progress_text)
            except:
                pass
        
        with open(output_path, 'wb') as outfile:
            for seg_file in segment_files:
                try:
                    with open(seg_file, 'rb') as infile:
                        outfile.write(infile.read())
                    os.remove(seg_file)
                except Exception as e:
                    print(f"[TeraBox] Error concatenando segmento: {e}")
                    continue
        
        try:
            os.rmdir(temp_dir)
        except:
            pass
        
        if os.path.exists(output_path):
            print(f"[TeraBox] Video descargado exitosamente: {output_path}")
            return output_path
        return None
        
    except Exception as e:
        print(f"[TeraBox] Error descargando m3u8: {e}")
        return None


class TeraBox:
    """Clase para manejar descargas de Terabox"""
    
    def __init__(self):
        self.api_url = "https://teraboxdl.site/api/proxy"
        self._cancel_event = None  # Evento para cancelar descargas
    
    def set_cancel_event(self, chat_id: int):
        """Configura el evento de cancelación para un chat específico"""
        self._cancel_event = asyncio.Event()
        terabox_active_downloads[chat_id] = {
            "cancel_event": self._cancel_event,
            "cancelled": False
        }
    
    def clear_cancel_event(self, chat_id: int):
        """Limpia el evento de cancelación"""
        if chat_id in terabox_active_downloads:
            del terabox_active_downloads[chat_id]
        self._cancel_event = None
    
    def check_cancelled(self) -> bool:
        """Verifica si la descarga fue cancelada"""
        if self._cancel_event and self._cancel_event.is_set():
            return True
        return False
    
    def get_file_info(self, url: str) -> dict:
        """
        Obtiene información del archivo desde Terabox usando cloudscraper
        
        Args:
            url: URL del archivo en Terabox
            
        Returns:
            Dict con información del archivo o None si hay error
        """
        if not is_terabox_url(url):
            return {'success': False, 'error': 'URL de TeraBox inválida'}
        
        data = None
        headers = {"Content-Type": "application/json"}
        
        # Probar cada endpoint
        for endpoint in API_ENDPOINTS:
            try:
                response = scraper.post(
                    endpoint,
                    json={"url": url},
                    headers=headers,
                    timeout=30
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("list"):
                        break
            except Exception as e:
                continue
        
        if not data or not data.get("list"):
            return {'success': False, 'error': 'No se pudo obtener información del archivo'}
        
        # Procesar lista de archivos
        files = []
        for item in data["list"]:
            download_url = item.get("stream_download_url") or item.get("direct_link")
            stream_url = item.get("stream_url")
            
            print(f"[TeraBox] Item: {item.get('server_filename')}")
            print(f"[TeraBox]   direct_link: {download_url}")
            print(f"[TeraBox]   stream_url: {stream_url}")
            print(f"[TeraBox]   quality: {item.get('quality')}")
            
            if download_url:
                files.append({
                    'filename': item.get('server_filename', 'unknown'),
                    'size': item.get('size', 0),
                    'formatted_size': item.get('formatted_size', '0 B'),
                    'direct_link': download_url,
                    'thumb': item.get('thumbs', {}).get('url1'),
                    'category': item.get('category'),
                    'stream_url': stream_url,
                    'quality': item.get('quality')
                })
        
        if not files:
            return {'success': False, 'error': 'No se encontraron archivos descargables'}
        
        return {
            'files': files,
            'count': len(files),
            'success': True
        }
    
    async def download_file(self, direct_link: str, filename: str, status_msg=None, operation: str = "DOWNLOADING", chat_id: int = None) -> str:
        """
        Descarga el archivo con progreso. Soporta archivos normales y m3u8.
        
        Args:
            direct_link: Enlace directo de descarga (puede ser URL directa o m3u8)
            filename: Nombre del archivo a guardar
            status_msg: Mensaje de estado a actualizar (Message de Pyrogram)
            operation: Nombre de la operación para la barra de progreso
            chat_id: ID del chat para verificar cancelación
            
        Returns:
            Ruta del archivo descargado o None si hay error
        """
        print(f"[TeraBox] download_file llamado con URL: {direct_link}")
        
        is_m3u8 = is_m3u8_url(direct_link) or check_url_is_m3u8(direct_link)
        
        if is_m3u8:
            print(f"[TeraBox] Detectado URL m3u8 (is_m3u8={is_m3u8_url(direct_link)}, check={check_url_is_m3u8(direct_link)})")
            safe_filename = "".join(c for c in filename if c.isalnum() or c in '._- ')
            if not safe_filename.endswith('.mp4'):
                safe_filename += '.mp4'
            file_path = os.path.join(DOWNLOADS_FOLDER, safe_filename)
            return await download_m3u8_video(
                direct_link,
                file_path,
                status_msg,
                operation,
                chat_id
            )
        
        # Crear carpeta de descargas si no existe
        os.makedirs(DOWNLOADS_FOLDER, exist_ok=True)
        
        # Sanitizar nombre de archivo
        safe_filename = "".join(c for c in filename if c.isalnum() or c in '._- ')
        file_path = os.path.join(DOWNLOADS_FOLDER, safe_filename)
        
        # Obtener evento de cancelación si está disponible
        cancel_event = None
        if chat_id and chat_id in terabox_active_downloads:
            cancel_event = terabox_active_downloads[chat_id].get("cancel_event")
        
        try:
            response = requests.get(direct_link, stream=True, timeout=60)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1MB chunks
                    # Verificar cancelación
                    if cancel_event and cancel_event.is_set():
                        # Limpiar archivo parcial
                        if os.path.exists(file_path):
                            try:
                                os.remove(file_path)
                            except:
                                pass
                        return "CANCELLED"
                    
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        # Reportar progreso usando la nueva función del helper
                        if status_msg and total_size > 0:
                            from utils.helper import progress_callback as helper_progress
                            await helper_progress(downloaded, total_size, status_msg, operation)
            
            # Actualización final forzada
            if status_msg and total_size > 0:
                from utils.helper import progress_callback as helper_progress
                await helper_progress(downloaded, total_size, status_msg, operation, force_update=True)
            
            return file_path
            
        except asyncio.CancelledError:
            # Limpiar archivo parcial si hay cancelación
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass
            return "CANCELLED"
        except Exception as e:
            # Limpiar archivo parcial si hay error
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except:
                    pass
            return None


# Instancia global
terabox = TeraBox()


# =============================================================================
# HANDLER PARA EL COMANDO -tdl (EJECUTA EN HILO SEPARADO)
# =============================================================================

async def terabox_download_handler(client: Client, message: Message):
    """
    Manejador del comando -tdl
    Uso: -tdl <url> o responder a un mensaje con URL de Terabox
    Ejecuta la descarga en un hilo separado para no bloquear el bot
    """
    from utils.config import OWNER_ID
    await message.delete()
    # Verificar que sea el owner
    if message.from_user.id not in OWNER_ID:
        return
    
    # Obtener URL - del comando o de respuesta
    url = None
    
    if message.command and len(message.command) > 1:
        # URL proporcionada en el comando
        url = message.command[1]
    elif message.reply_to_message:
        # Responder a un mensaje con URL
        if message.reply_to_message.text:
            # Buscar URL en el texto
            text = message.reply_to_message.text
            if 'terabox' in text.lower():
                # Extraer URL
                import re
                urls = re.findall(r'https?://[^\s]+terabox[^\s]*', text)
                if urls:
                    url = urls[0]
    
    if not url:
        await message.reply(
            "![❌](tg://emoji?id=5260342697075416641) Error: Debes proporcionar una URL de Terabox.\n"
            "**Uso:** `-tdl <url>`\n"
            "O responde a un mensaje que contenga una URL de Terabox."
        )
        return
    
    # Verificar si ya hay una descarga activa en este chat
    chat_id = message.chat.id
    if is_terabox_download_active(chat_id):
        msg = await message.reply(
            "![⚠️](tg://emoji?id=5258474669769497337) Ya hay una descarga de TeraBox en progreso en este chat.\n"
            "Usa `-tcancel` para cancelar la descarga actual."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Mensaje de inicio
    status_msg = await message.reply(
        "![🔗](tg://emoji?id=5429571366384842791) **Procesando enlace de Terabox...**"
    )
    
    # Crear evento de cancelación para este chat
    cancel_event = asyncio.Event()
    terabox_active_downloads[chat_id] = {
        "cancel_event": cancel_event,
        "cancelled": False,
        "files": []
    }
    
    # Ejecutar la descarga en una tarea separada (no bloquea el bot)
    async def run_terabox_download():
        try:
            await _terabox_download_process(client, message, url, status_msg, cancel_event)
        finally:
            # Limpiar al terminar
            if chat_id in terabox_active_downloads:
                del terabox_active_downloads[chat_id]
    
    # Crear tarea asíncrona (se ejecuta en segundo plano)
    task = asyncio.create_task(run_terabox_download())
    terabox_active_downloads[chat_id]["task"] = task
    
    # Responder inmediatamente al usuario
    msg = await message.reply(
        "![✅](tg://emoji?id=5260726538302660868) **Descarga de TeraBox iniciada en segundo plano**\n"
        "Puedes usar otros comandos mientras descarga.\n"
        "Usa `-tcancel` para cancelar."
    )
    await asyncio.sleep(10)
    await msg.delete()


async def _terabox_download_process(client: Client, message: Message, url: str, status_msg, cancel_event):
    """
    Proceso interno de descarga de TeraBox (se ejecuta en segundo plano)
    """
    chat_id = message.chat.id
    
    try:
        # Obtener información del archivo
        await status_msg.edit(
            "![🔍](tg://emoji?id=5258289810082111221) **Obteniendo información de los archivos...**"
        )
        
        file_info = terabox.get_file_info(url)
        
        if not file_info.get('success'):
            await status_msg.edit(
                f"![❌](tg://emoji?id=5260342697075416641) Error: {file_info.get('error', 'Error desconocido')}"
            )
            return
        
        files = file_info.get('files', [])
        total_files = len(files)
        
        # Actualizar lista de archivos en el tracker
        terabox_active_downloads[chat_id]["files"] = files
        
        if total_files == 0:
            await status_msg.edit(
                "![❌](tg://emoji?id=5260342697075416641) No se encontraron archivos."
            )
            return
        
        # Mostrar info de archivos
        if total_files == 1:
            file_data = files[0]
            await status_msg.edit(
                f"![📄](tg://emoji?id=5258289810082111221) **Archivo encontrado:**\n"
                f"**Nombre:** `{file_data['filename']}`\n"
                f"**Tamaño:** `{file_data['formatted_size']}`\n\n"
                f"![⬇️](tg://emoji?id=5258336354642697821) **Iniciando descarga...**"
            )
        else:
            # Mostrar lista de archivos
            file_list_text = "**Archivos encontrados:**\n"
            total_size = 0
            for i, f in enumerate(files):
                total_size += f['size']
                file_list_text += f"{i+1}. `{f['filename']}` ({f['formatted_size']})\n"
            
            from humanize import naturalsize
            total_size_str = naturalsize(total_size)
            
            await status_msg.edit(
                f"![📁](tg://emoji?id=5258289810082111221) {file_list_text}\n"
                f"**Total:** `{total_files} archivos` ({total_size_str})\n\n"
                f"![⬇️](tg://emoji?id=5258336354642697821) **Iniciando descarga...**"
            )
        
        # Procesar cada archivo
        uploaded_count = 0
        failed_count = 0
        
        for file_idx, file_data in enumerate(files):
            # Verificar cancelación antes de cada archivo
            if cancel_event.is_set():
                msg = await status_msg.edit(
                    "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
                )
                await asyncio.sleep(20)
                await msg.delete()
                return
            
            filename = file_data['filename']
            formatted_size = file_data['formatted_size']
            
            # Actualizar mensaje con barra de progreso de descarga
            download_progress_text = create_progress_bar(
                0, 
                file_data.get('size', 0), 
                f"DOWNLOADING [{file_idx+1}/{total_files}]: {filename}"
            )
            try:
                await status_msg.edit(text=f"![⬇️](tg://emoji?id=5258336354642697821) {download_progress_text}")
            except:
                pass
            
            # Descargar archivo usando la nueva función con barra de progreso
            download_url = file_data['direct_link']
            stream_url = file_data.get('stream_url')
            
            print(f"[TeraBox] === DESCARGANDO {filename} ===")
            print(f"[TeraBox] direct_link: {download_url}")
            print(f"[TeraBox] stream_url: {stream_url}")
            
            # Siempre usar stream_download_url primero
            print(f"[TeraBox] Usando stream_download_url (direct_link)")
            file_path = await terabox.download_file(
                download_url,
                filename,
                status_msg,
                f"DOWNLOADING [{file_idx+1}/{total_files}]: {filename}",
                chat_id
            )
            
            # Si falló, intentar con stream_url
            if not file_path and stream_url:
                print(f"[TeraBox] Retry con stream_url")
                file_path = await terabox.download_file(
                    stream_url,
                    filename,
                    status_msg,
                    f"DOWNLOADING [{file_idx+1}/{total_files}]: {filename}",
                    chat_id
                )
            
            # Verificar si fue cancelado durante la descarga
            if file_path == "CANCELLED":
                msg = await status_msg.edit(
                    "![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada por el usuario**"
                )
                await asyncio.sleep(20)
                await msg.delete()
                return
            
            if not file_path or not os.path.exists(file_path):
                failed_count += 1
                msg = await message.reply(
                    f"![❌](tg://emoji?id=5260342697075416641) Error al descargar: `{filename}`"
                )
                await asyncio.sleep(20)
                await msg.delete()
                continue
            
            # Subir a Telegram - Actualizar mensaje con barra de progreso
            upload_progress_text = create_progress_bar(
                0, 
                file_data.get('size', 0), 
                f"UPLOADING [{file_idx+1}/{total_files}]: {filename}"
            )
            try:
                await status_msg.edit(text=f"![⬆️](tg://emoji?id=5258043150110301407) {upload_progress_text}")
            except:
                pass
            
            # Determinar tipo de archivo
            file_ext = os.path.splitext(filename)[1].lower()
            video_exts = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm']
            audio_exts = ['.mp3', '.m4a', '.wav', '.flac', '.aac', '.ogg']
            photo_exts = ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp']
            
            try:
                # Obtener nombre sin extensión (usando helper)
                name_without_ext = get_filename_without_ext(filename)
                
                # Variables para thumbnail y duración
                thumbnail_path = None
                video_duration = None
                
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
                        progress=progress_callback,
                        progress_args=(status_msg, f"UPLOADING [{file_idx+1}/{total_files}]: {filename}")
                    )
                elif file_ext in audio_exts:
                    await client.send_audio(
                        chat_id=message.chat.id,
                        audio=file_path,
                        message_thread_id=message.message_thread_id,
                        caption=f"`{name_without_ext}`",
                        progress=progress_callback,
                        progress_args=(status_msg, f"UPLOADING [{file_idx+1}/{total_files}]: {filename}")
                    )
                elif file_ext in photo_exts:
                    await client.send_photo(
                        chat_id=message.chat.id,
                        photo=file_path,
                        message_thread_id=message.message_thread_id,
                        caption=f"`{name_without_ext}`",
                        progress=progress_callback,
                        progress_args=(status_msg, f"UPLOADING [{file_idx+1}/{total_files}]: {filename}")
                    )
                else:
                    await client.send_document(
                        chat_id=message.chat.id,
                        document=file_path,
                        message_thread_id=message.message_thread_id,
                        caption=f"`{name_without_ext}`",
                        progress=progress_callback,
                        progress_args=(status_msg, f"UPLOADING [{file_idx+1}/{total_files}]: {filename}")
                    )
                
                uploaded_count += 1
                
                # Limpiar miniatura
                if thumbnail_path and os.path.exists(thumbnail_path):
                    try:
                        os.remove(thumbnail_path)
                    except:
                        pass
                
            except Exception as upload_err:
                failed_count += 1
                msg = await message.reply(
                    f"![❌](tg://emoji?id=5260342697075416641) Error subiendo `{filename}`: {str(upload_err)}"
                )
                await asyncio.sleep(5)
                await msg.delete()
            
            # Eliminar archivo del servidor siempre
            try:
                if file_path and os.path.exists(file_path):
                    os.remove(file_path)
                    print(f"[TeraBox] Archivo eliminado: {file_path}")
            except Exception as e:
                print(f"[TeraBox] Error eliminando archivo: {e}")
        
        # Eliminar mensaje de progreso
        await status_msg.delete()
        
        # Confirmación final
        if failed_count == 0:
            msg = await message.reply(
                f"![✅](tg://emoji?id=5260726538302660868) **Descarga completada**\n"
                f"**Archivos subidos:** `{uploaded_count}/{total_files}`"
            )
            await asyncio.sleep(5)
            await msg.delete()
        else:
            msg = await message.reply(
                f"![⚠️](tg://emoji?id=5258474669769497337) **Descarga completada con errores**\n"
                f"**Exitosos:** `{uploaded_count}`\n"
                f"**Fallidos:** `{failed_count}`"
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
        print(f"[TeraBox] Error general: {e}")
        try:
            msg = await status_msg.edit(
                f"![❌](tg://emoji?id=5260342697075416641) Error: `{str(e)}`"
            )
            await asyncio.sleep(20)
            await msg.delete()
        except:
            pass


# =============================================================================
# HANDLER PARA EL COMANDO -tcancel (CANCELAR DESCARGAS)
# =============================================================================

async def terabox_cancel_handler(client: Client, message: Message):
    """
    Manejador del comando -tcancel
    Cancela las descargas de TeraBox en progreso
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
        count = cancel_all_terabox_downloads()
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **{count} descarga(s) de TeraBox cancelada(s)**"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    # Cancelar descarga en el chat actual
    if is_terabox_download_active(chat_id):
        # Establecer el evento de cancelación
        if chat_id in terabox_active_downloads:
            terabox_active_downloads[chat_id]["cancelled"] = True
            cancel_event = terabox_active_downloads[chat_id].get("cancel_event")
            if cancel_event:
                cancel_event.set()
            
            # Cancelar la tarea si está en progreso
            task = terabox_active_downloads[chat_id].get("task")
            if task and not task.done():
                task.cancel()
        
        msg = await message.reply(
            "![✅](tg://emoji?id=5260726538302660868) **Descarga de TeraBox cancelada**\n"
            "La descarga se detendrá en breve."
        )
        await asyncio.sleep(10)
        await msg.delete()
    else:
        msg = await message.reply(
            "![ℹ️](tg://emoji?id=5258503720928288433) No hay descarga de TeraBox activa en este chat."
        )
        await asyncio.sleep(10)
        await msg.delete()


# =============================================================================
# HANDLER PARA EL COMANDO -tstatus (VER ESTADO)
# =============================================================================

async def terabox_status_handler(client: Client, message: Message):
    """
    Manejador del comando -tstatus
    Muestra el estado de las descargas de TeraBox
    """
    from utils.config import OWNER_ID
    await message.delete()
    
    # Verificar que sea el owner
    if message.from_user.id not in OWNER_ID:
        return
    
    status = get_terabox_download_status()
    active = status["active_downloads"]
    
    if not active:
        msg = await message.reply(
            "![ℹ️](tg://emoji?id=5258503720928288433) **No hay descargas de TeraBox activas**"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    status_text = "![📥](tg://emoji?id=5258336354642697821) **Descargas de TeraBox activas:**\n\n"
    
    for download in active:
        status_text += f"• Chat `{download['chat_id']}`: {download['files_count']} archivos ({download['status']})\n"
    
    msg = await message.reply(status_text)
    await asyncio.sleep(10)
    await msg.delete()
