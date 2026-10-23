# =============================================================================
# MÓDULO HELPER - Funciones reutilizables para Titan Bot
# =============================================================================
# Contiene funciones comunes usadas en múltiples módulos para evitar duplicación
# =============================================================================

import os
import ffmpeg
import requests
from typing import Optional, Callable, Any
from pyrogram.types import Message
from utils.config import ENGINE

# =============================================================================
# FUNCIONES DE VIDEO
# =============================================================================

def get_video_info(media_path: str) -> dict:
    """
    Obtiene información de un video usando ffmpeg.probe
    
    Args:
        media_path: Ruta al archivo de video
        
    Returns:
        Dict con duration, width, height, video_codec, audio_codec, pix_fmt, fps, audio_stream
    """
    try:
        probe = ffmpeg.probe(media_path)
        
        video_stream = next((s for s in probe['streams'] if s['codec_type'] == 'video'), None)
        audio_stream = next((s for s in probe['streams'] if s['codec_type'] == 'audio'), None)

        return {
            'duration': float(video_stream.get('duration', 0)) if video_stream else 0,
            'width': int(video_stream.get('width', 0)) if video_stream else 0,
            'height': int(video_stream.get('height', 0)) if video_stream else 0,
            'video_codec': video_stream.get('codec_name', 'h264') if video_stream else 'h264',
            'audio_codec': audio_stream.get('codec_name') if audio_stream else None,
            'pix_fmt': video_stream.get('pix_fmt', 'yuv420p') if video_stream else 'yuv420p',
            'fps': eval(video_stream.get('r_frame_rate', '30/1')) if video_stream else 30,
            'audio_stream': audio_stream
        }

    except Exception as e:
        print(f"Error con ffmpeg.probe: {e}")
        return {
            'duration': 0,
            'width': 0,
            'height': 0,
            'video_codec': 'h264',
            'audio_codec': 'aac',
            'pix_fmt': 'yuv420p',
            'fps': 30,
            'audio_stream': None
        }


def get_video_duration(file_path: str) -> int:
    """
    Obtiene la duración de un video en segundos
    
    Args:
        file_path: Ruta al archivo de video
        
    Returns:
        Duración en segundos (int)
    """
    try:
        probe = ffmpeg.probe(file_path)
        duration = int(float(probe.get('format', {}).get('duration', 0)))
        return duration
    except Exception as e:
        print(f"Error obteniendo duración: {e}")
        return 0


def generate_thumbnail(file_path: str, thumbnail_path: str = None) -> Optional[str]:
    """
    Genera una miniatura para un video desde el punto medio
    
    Args:
        file_path: Ruta al archivo de video
        thumbnail_path: Ruta donde guardar la miniatura (opcional)
        
    Returns:
        Ruta de la miniatura o None si falla
    """
    if thumbnail_path is None:
        thumbnail_path = f"{file_path}_thumb.jpg"
    
    try:
        duration = get_video_duration(file_path)
        
        (
            ffmpeg
            .input(file_path, ss=duration//2 if duration > 0 else 0)
            .filter('scale', 320, -1)
            .output(thumbnail_path, vframes=1)
            .overwrite_output()
            .run(capture_stdout=True, capture_stderr=True)
        )
        return thumbnail_path
    except Exception as e:
        print(f"Error generando miniatura: {e}")
        return None


# =============================================================================
# FUNCIONES DE ARCHIVO
# =============================================================================

def ensure_folder(folder: str) -> None:
    """
    Asegura que una carpeta exista, creándola si no existe
    
    Args:
        folder: Ruta de la carpeta
    """
    os.makedirs(folder, exist_ok=True)


def safe_delete_file(file_path: str) -> bool:
    """
    Elimina un archivo de forma segura
    
    Args:
        file_path: Ruta del archivo a eliminar
        
    Returns:
        True si se eliminó correctamente, False en caso contrario
    """
    try:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
            return True
        return False
    except Exception as e:
        print(f"Error eliminando archivo {file_path}: {e}")
        return False


def get_file_extension(filename: str) -> str:
    """
    Obtiene la extensión de un archivo
    
    Args:
        filename: Nombre del archivo
        
    Returns:
        Extensión en minúsculas (incluyendo el punto)
    """
    return os.path.splitext(filename)[1].lower()


def get_filename_without_ext(filename: str) -> str:
    """
    Obtiene el nombre del archivo sin extensión
    
    Args:
        filename: Nombre del archivo
        
    Returns:
        Nombre sin extensión
    """
    return os.path.splitext(filename)[0]


# =============================================================================
# FUNCIONES DE MENSAJES
# =============================================================================

async def send_error_message(client, chat_id: int, text: str, message_thread_id: int = None) -> Optional[Message]:
    """
    Envía un mensaje de error con el formato estándar del bot
    
    Args:
        client: Cliente de Pyrogram
        chat_id: ID del chat
        text: Mensaje de error
        message_thread_id: ID del hilo (opcional)
        
    Returns:
        Mensaje enviado o None si falla
    """
    try:
        return await client.send_message(
            chat_id,
            f"![❌](tg://emoji?id=5260342697075416641) {text}",
            message_thread_id=message_thread_id
        )
    except Exception as e:
        print(f"Error enviando mensaje de error: {e}")
        return None


async def delete_message_safe(client, message) -> bool:
    """
    Elimina un mensaje de forma segura
    
    Args:
        client: Cliente de Pyrogram
        message: Mensaje a eliminar
        
    Returns:
        True si se eliminó correctamente
    """
    try:
        if message:
            await message.delete()
            return True
        return False
    except:
        return False


async def edit_message_safe(message, text: str, **kwargs) -> bool:
    """
    Edita un mensaje de forma segura, manejando el error MESSAGE_NOT_MODIFIED
    
    Args:
        message: Mensaje a editar
        text: Nuevo texto
        **kwargs: Argumentos adicionales para edit
        
    Returns:
        True si se editó correctamente o el mensaje no necesita cambios
    """
    try:
        if message:
            await message.edit(text=text, **kwargs)
            return True
        return False
    except Exception as e:
        # Ignorar error de mensaje no modificado
        error_str = str(e)
        if "MESSAGE_NOT_MODIFIED" in error_str or "message was not modified" in error_str.lower():
            return True
        # Otros errores los imprimimos pero no fallamos
        print(f"Error editando mensaje: {e}")
        return False


# =============================================================================
# FUNCIONES DE FORMATEO
# =============================================================================

def format_size(size_bytes: int) -> str:
    """
    Formatea bytes a tamaño legible (KB, MB, GB, etc.)
    
    Args:
        size_bytes: Tamaño en bytes
        
    Returns:
        String formateado (ej: "150.5 MB")
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def format_duration(seconds: int) -> str:
    """
    Formatea segundos a formato mm:ss o hh:mm:ss
    
    Args:
        seconds: Duración en segundos
        
    Returns:
        String formateado
    """
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


# =============================================================================
# FUNCIONES DE BARRA DE PROGRESO (Estilo URLSave)
# =============================================================================

import time
import asyncio

# Variables globales para controlar frecuencia de actualizaciones
_last_progress_update = 0
_progress_update_interval = 5  # Actualizar cada 5 segundos mínimo


def create_progress_bar(current: int, total: int, operation: str, length: int = 15) -> str:
    """
    Crea una barra de progreso visual estilo urlsave
    
    Args:
        current: Bytes descargados/subidos actualmente
        total: Total de bytes
        operation: Nombre de la operación (DOWNLOADING, UPLOADING, etc.)
        length: Longitud de la barra en caracteres
        
    Returns:
        String con la barra de progreso formateada
    """
    if total == 0:
        text = f'┎ **{operation}**\n┠ **PROCESSED:** {format_size(current)} (Size Unknown)\n┖ **ENGINE:** __#{ENGINE}__'
        return text
    
    filled_length = int(length * current // total)
    bar = '⬢' * filled_length + '⬡' * (length - filled_length)
    percentage = round((current / total) * 100, 2)
    text = f'┎ **{operation}**\n┠[{bar}]\n┠PERCENTAGE: {percentage}%\n┠ **PROCESSED:** {format_size(current)}/{format_size(total)}\n┖ **ENGINE:** __#{ENGINE}__'
    return text


async def progress_callback(current: int, total: int, *args) -> bool:
    """
    Callback de progreso para descargas/subidas - estilo urlsave (versión async para downloads)
    
    Args:
        current: Bytes actuales transferidos
        total: Total de bytes
        *args: Argumentos adicionales (status_msg, operation, force_update, cancel_event)
        
    Returns:
        True si se actualizó el mensaje, False si se saltó
    """
    global _last_progress_update
    
    # Extraer argumentos con valores por defecto
    status_msg = args[0] if len(args) > 0 else None
    operation = args[1] if len(args) > 1 else "UPLOADING"
    force_update = args[2] if len(args) > 2 else False
    cancel_event = args[3] if len(args) > 3 else None
    
    # Verificar cancelación
    if cancel_event and cancel_event.is_set():
        print(f"[Progress] Operación cancelada")
        return False
    
    # Debug: verificar valores
    print(f"[Progress] Callback triggered: {operation}, current={current}, total={total}, status_msg={status_msg is not None}")
    
    # Si total es 0 o None, mostrar progreso sin porcentaje
    if not total or total == 0:
        file_size = format_size(current) if current else "0 B"
        progress_bar = f'┎ **{operation}**\n┠ **UPLOADED:** {file_size}\n┠ **STATUS:** Subiendo...\n┖ **ENGINE:** __#{ENGINE}__'
        
        if status_msg:
            try:
                await status_msg.edit(text=progress_bar)
            except Exception as e:
                print(f"[Progress] Error editando (total=0): {e}")
        return True
    
    try:
        current_time = asyncio.get_event_loop().time()
    except RuntimeError:
        current_time = time.time()
    
    # Solo actualizar si ha pasado el tiempo mínimo o se fuerza
    if not force_update and (current_time - _last_progress_update < _progress_update_interval):
        return False
    
    _last_progress_update = current_time
    
    # Crear la barra de progreso
    progress_bar = create_progress_bar(current, total, operation)
    print(f"[Progress] {operation}: {current}/{total} - {progress_bar[:50]}...")
    
    # Editar el mensaje de estado si existe
    if status_msg:
        try:
            from pyrogram.errors import FloodWait
            try:
                await status_msg.edit(text=f"{progress_bar}")
            except FloodWait as e:
                print(f"[Progress] FloodWait: esperando {e.value} segundos...")
                await asyncio.sleep(e.value)
                await status_msg.edit(text=f"{progress_bar}")
        except Exception as e:
            print(f"[Progress] Error editando mensaje: {e}")
    
    return True


def progress_callback_sync(current: int, total: int, *args):
    """
    Callback de progreso síncrono para uploads (Pyrogram send_video/send_document no acepta async)
    
    Args:
        current: Bytes actuales transferidos
        total: Total de bytes
        *args: Argumentos adicionales (status_msg, operation, force_update, cancel_event)
        
    Returns:
        True si se actualizó el mensaje, False si se saltó
    """
    global _last_progress_update
    
    # Extraer argumentos con valores por defecto
    status_msg = args[0] if len(args) > 0 else None
    operation = args[1] if len(args) > 1 else "UPLOADING"
    force_update = args[2] if len(args) > 2 else False
    cancel_event = args[3] if len(args) > 3 else None
    
    # Verificar cancelación
    if cancel_event and cancel_event.is_set():
        print(f"[Progress Sync] Operación cancelada")
        return False
    
    # Debug: verificar valores
    print(f"[Progress Sync] Callback triggered: {operation}, current={current}, total={total}, status_msg={status_msg is not None}")
    
    # Si total es 0 o None, mostrar progreso sin porcentaje
    if not total or total == 0:
        file_size = format_size(current) if current else "0 B"
        progress_bar = f'┎ **{operation}**\n┠ **UPLOADED:** {file_size}\n┠ **STATUS:** Subiendo...\n┖ **ENGINE:** __#{ENGINE}__'
        
        if status_msg:
            try:
                # Crear tarea asíncrona para editar el mensaje
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(_edit_message_async(status_msg, progress_bar))
                else:
                    loop.run_until_complete(_edit_message_async(status_msg, progress_bar))
            except Exception as e:
                print(f"[Progress Sync] Error editando (total=0): {e}")
        return True
    
    try:
        current_time = asyncio.get_event_loop().time()
    except RuntimeError:
        current_time = time.time()
    
    # Solo actualizar si ha pasado el tiempo mínimo o se fuerza
    if not force_update and (current_time - _last_progress_update < _progress_update_interval):
        return False
    
    _last_progress_update = current_time
    
    # Crear la barra de progreso
    progress_bar = create_progress_bar(current, total, operation)
    print(f"[Progress Sync] {operation}: {current}/{total} - {progress_bar[:50]}...")
    
    # Editar el mensaje de estado si existe
    if status_msg:
        try:
            # Crear tarea asíncrona para editar el mensaje
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.create_task(_edit_message_async(status_msg, progress_bar))
            else:
                loop.run_until_complete(_edit_message_async(status_msg, progress_bar))
        except Exception as e:
            print(f"[Progress Sync] Error editando mensaje: {e}")
    
    return True


async def _edit_message_async(status_msg, text: str):
    """Función auxiliar asíncrona para editar mensajes"""
    try:
        from pyrogram.errors import FloodWait
        try:
            await status_msg.edit(text=text)
        except FloodWait as e:
            print(f"[Progress] FloodWait: esperando {e.value} segundos...")
            await asyncio.sleep(e.value)
            await status_msg.edit(text=text)
    except Exception as e:
        print(f"[Progress] Error en _edit_message_async: {e}")


# =============================================================================
# FUNCIONES DE URL
# =============================================================================

def extract_url_from_text(text: str, domain: str = None) -> list:
    """
    Extrae URLs de un texto
    
    Args:
        text: Texto a analizar
        domain: Dominio específico a buscar (opcional, ej: 'terabox', 'spotify')
        
    Returns:
        Lista de URLs encontradas
    """
    import re
    
    if domain:
        pattern = rf'https?://[^\s]*{domain}[^\s]*'
    else:
        pattern = r'https?://[^\s]+'
    
    return re.findall(pattern, text)


def is_valid_url(url: str) -> bool:
    """
    Valida si una URL es válida
    
    Args:
        url: URL a validar
        
    Returns:
        True si es válida
    """
    import re
    pattern = r'^https?://[^\s]+$'
    return bool(re.match(pattern, url))
