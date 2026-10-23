# =============================================================================
# Módulo de streaming de video
# =============================================================================

import os
import queue
import threading
import asyncio
import uuid

import ffmpeg
from pyrogram import Client
from plugins.media.spotify import active_streams
from utils.helper import progress_callback, create_progress_bar


async def stream_video(client: Client, message):
    from utils.config import OWNER_ID
    from plugins.media.stream import stream_video_thread, status_monitor, StreamStatusQueue
    
    await message.delete()
    
    if message.from_user.id not in OWNER_ID:
        return
    
    if not message.reply_to_message or not message.reply_to_message.video:
        msg = await message.reply("Debes responder a un video para transmitir.")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    try:
        stream_id = str(uuid.uuid4())
        
        if len(message.command) < 3:
            msg = await message.reply("Uso: `-stream [stream_url] [stream_key]`")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        stream_url = message.command[1]
        stream_key = message.command[2]
        
        status_msg = await message.reply(f"Descargando video para transmisión. ID de Stream: `{stream_id}`")
        print(stream_id)
        msg_id = await message.reply(f'`-stopstream {stream_id}`')
        await asyncio.sleep(10)
        await msg_id.delete()
        
        # Actualizar mensaje con barra de progreso
        progress_text = create_progress_bar(0, 0, "DOWNLOADING VIDEO")
        await status_msg.edit(text=progress_text)
        
        # Descargar con barra de progreso
        video_path = await client.download_media(
            message.reply_to_message.video,
            progress=progress_callback,
            progress_args=(status_msg, "DOWNLOADING VIDEO")
        )
        
        if not os.path.exists(video_path):
            await status_msg.edit("Error: No se pudo descargar el video.")
            await asyncio.sleep(10)
            await status_msg.delete()
            return
        
        stream_status_queue = StreamStatusQueue(message, status_msg, stream_id)
        
        monitor_thread = threading.Thread(
            target=status_monitor, 
            args=(stream_status_queue, client),
            daemon=True
        )
        monitor_thread.start()
        
        streaming_thread = threading.Thread(
            target=stream_video_thread, 
            args=(video_path, stream_url, stream_key, stream_status_queue),
            daemon=True
        )
        streaming_thread.start()
        
        active_streams[stream_id] = {
            'thread': streaming_thread,
            'stop_event': stream_status_queue.stop_event
        }
        
        await status_msg.edit(f"Transmisión iniciada en segundo plano. ID de Stream: `{stream_id}`")
    
    except Exception as ex:
        msg = await message.reply(f"Error general: {ex}")
        await asyncio.sleep(10)
        await msg.delete()


async def stop_stream(client: Client, message):
    from utils.config import OWNER_ID
    from plugins.media.spotify import active_streams
    
    await message.delete()
    
    if message.from_user.id not in OWNER_ID:
        return
    
    if len(message.command) < 2:
        msg = await message.reply("Uso: `-stopstream [stream_id]`")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    stream_id = message.command[1]
    
    if stream_id not in active_streams:
        msg = await message.reply(f"No se encontró un stream con ID: `{stream_id}`")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    try:
        active_streams[stream_id]['stop_event'].set()
        active_streams[stream_id]['thread'].join(timeout=1)
        del active_streams[stream_id]
        
        msg = await message.reply(f"Stream con ID `{stream_id}` detenido exitosamente.")
        await asyncio.sleep(10)
        await msg.delete()
    
    except Exception as ex:
        msg = await message.reply(f"Error al detener el stream: {ex}")
        await asyncio.sleep(10)
        await msg.delete()


class StreamStatusQueue:
    def __init__(self, message, status_msg, stream_id):
        self.message = message
        self.status_msg = status_msg
        self.stream_id = stream_id
        self.status_queue = queue.Queue()
        self.stop_event = threading.Event()


def status_monitor(stream_status_queue, client):
    while not stream_status_queue.stop_event.is_set():
        try:
            try:
                message_text, is_error = stream_status_queue.status_queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                asyncio.run(_update_status(
                    client,
                    stream_status_queue.message,
                    stream_status_queue.status_msg,
                    message_text,
                    is_error
                ))
            except Exception:
                pass
        except Exception:
            pass


async def _update_status(client, message, status_msg, message_text, is_error):
    try:
        await status_msg.edit(message_text)
    except Exception:
        await message.reply(message_text)


def configure_ffmpeg(video_path, output_url):
    from bot import get_video_info
    video_info = get_video_info(video_path)
    
    video_codec = video_info.get("video_codec", "h264")
    audio_codec = video_info.get("audio_codec", "aac")
    pix_fmt = video_info.get("pix_fmt", "yuv420p")
    fps = video_info.get("fps", 30)

    stream = ffmpeg.input(video_path, re=None)

    output_args = {
        "format": "flv",
        "preset": "veryfast",
        "crf": "23",
        "maxrate": "2500k",
        "bufsize": "5000k",
        "r": fps,
        "g": int(fps * 2),
        "pix_fmt": "yuv420p",
        "audio_bitrate": "128k",
        "ar": "44100",
        "tune": "zerolatency",
        "threads": "2"
    }

    output_args["vcodec"] = "libx264"
    output_args["acodec"] = "aac"

    stream = stream.output(output_url, **output_args)

    stream = stream.global_args(
        "-loglevel", "error",
        "-fflags", "+nobuffer",
        "-flags", "+low_delay",
        "-flush_packets", "1",
        "-vsync", "1",
        "-async", "1"
    )

    return stream


def stream_video_thread(video_path, stream_url, stream_key, stream_status_queue):
    try:
        if not os.path.exists(video_path):
            stream_status_queue.status_queue.put(("![⛔](tg://emoji?id=5275969776668134187) El archivo de video no existe.", True))
            return
        
        output_url = f"{stream_url}{stream_key}"
   
        try:
            stream_status_queue.status_queue.put(("![🎭](tg://emoji?id=5258093637450866522) Iniciando transmisión...", False))
            
            stream = configure_ffmpeg(video_path, output_url)
            
            ffmpeg.run(stream, overwrite_output=True)
            
            stream_status_queue.status_queue.put(("![✅](tg://emoji?id=5260726538302660868) Transmisión completada.", False))

        except ffmpeg.Error as e:
            error_message = e.stderr.decode() if e.stderr else "Error desconocido en ffmpeg."
            stream_status_queue.status_queue.put((f"![⛔](tg://emoji?id=5275969776668134187)️ Error al transmitir: {error_message}", True))
        except Exception as e:
            stream_status_queue.status_queue.put((f"![⛔](tg://emoji?id=5275969776668134187)️ Error al transmitir: {str(e)}", True))
    
    finally:
        if os.path.exists(video_path):
            os.remove(video_path)
        
        if stream_status_queue.stream_id in active_streams:
            del active_streams[stream_status_queue.stream_id]
        
        stream_status_queue.stop_event.set()
