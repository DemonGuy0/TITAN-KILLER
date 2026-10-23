from pyrogram.types import Message
import asyncio
import math
import os

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner
from utils.helper import get_video_info, safe_delete_file

logger = get_logger(__name__)


async def _send_story_with_retry(client, media_path, caption, status_msg, part_num=None, max_retries=3):
    """Envía media a historia con reintentos"""
    part_info = f"parte {part_num}/" if part_num else ""
    
    for attempt in range(max_retries):
        try:
            file_name = os.path.basename(media_path)
            await client.send_story(chat_id="me", media=media_path, file_name=file_name, caption=caption)
            logger.info(f"Segmento {part_info}enviado en intento {attempt+1}")
            await asyncio.sleep(5 if part_num else 3)
            return True
        except Exception as e:
            logger.error(f"Error enviando {part_info}en intento {attempt+1}: {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(5)

    return False


def _convert_video_segment(input_path, output_path, start_time, duration, audio_stream):
    """Convierte un segmento de video"""
    try:
        import ffmpeg
        # Obtener información del video original
        probe = ffmpeg.probe(input_path)
        video_stream = next((s for s in probe['streams'] if s['codec_type'] == 'video'), None)
        original_bitrate = int(probe['format'].get('bit_rate', 0))
        original_width = int(video_stream['width']) if video_stream else 0
        original_height = int(video_stream['height']) if video_stream else 0
        
        logger.info(f"Video original - Bitrate: {original_bitrate/1000:.2f} kbps, Resolución: {original_width}x{original_height}")
        logger.info(f"Convirtiendo segmento: start={start_time}, duration={duration}, audio={audio_stream}")
        
        video = ffmpeg.input(input_path, ss=start_time, t=duration).video
        video = video.filter('scale', '720', '1280', force_original_aspect_ratio='decrease')
        video = video.filter('pad', '720', '1280', '(ow-iw)/2', '(oh-ih)/2', 'black')
        
        if audio_stream:
            audio = ffmpeg.input(input_path, ss=start_time, t=duration).audio
            output = ffmpeg.output(video, audio, output_path, format='mp4',
                                  vcodec='libx264', acodec='aac', preset='fast',
                                  crf=24, video_bitrate='1200k', maxrate='1200k', bufsize='1200k',
                                  fflags='+genpts', avoid_negative_ts='make_zero')
        else:
            output = ffmpeg.output(video, output_path, format='mp4',
                                  vcodec='libx264', preset='fast', crf=24,
                                  video_bitrate='1200k', maxrate='1200k', bufsize='1200k',
                                  fflags='+genpts', avoid_negative_ts='make_zero')
        
        output.overwrite_output().run(capture_stdout=True, capture_stderr=True)
        
        # Obtener información del archivo convertido
        probe_converted = ffmpeg.probe(output_path)
        converted_bitrate = int(probe_converted['format'].get('bit_rate', 0))
        logger.info(f"Segmento convertido exitosamente: {output_path}")
        logger.info(f"Video convertido - Bitrate: {converted_bitrate/1000:.2f} kbps")
        return True
    except Exception as e:
        logger.error(f"FFmpeg error en _convert_video_segment: {e}")
        logger.error(f"Input: {input_path}, Output: {output_path}, Start: {start_time}, Duration: {duration}")
        return False


def _build_ffmpeg_stream(input_path, audio_stream=None, output_path=None):
    """Construye y ejecuta stream de FFmpeg con escalado y padding"""
    import ffmpeg
    stream = ffmpeg.input(input_path).video
    stream = stream.filter('scale', '720', '1280', force_original_aspect_ratio='decrease')
    stream = stream.filter('pad', '720', '1280', '(ow-iw)/2', '(oh-ih)/2', 'black')
    
    if audio_stream:
        audio = ffmpeg.input(input_path).audio
        output = ffmpeg.output(stream, audio, output_path, format='mp4', 
                              vcodec='libx264', acodec='aac', preset='fast', 
                              crf=24, video_bitrate='1200k', maxrate='1200k', bufsize='1200k',
                              fflags='+genpts', avoid_negative_ts='make_zero')
    else:
        output = ffmpeg.output(stream, output_path, format='mp4',
                              vcodec='libx264', preset='fast', crf=24,
                              video_bitrate='1200k', maxrate='1200k', bufsize='1200k',
                              fflags='+genpts', avoid_negative_ts='make_zero')
    
    output.overwrite_output().run(capture_stdout=True, capture_stderr=True)


def _convert_image(input_path, output_path):
    """Convierte imagen con escalado y padding"""
    try:
        import ffmpeg
        stream = ffmpeg.input(input_path)
        stream = stream.filter('scale', '720', '1280', force_original_aspect_ratio='decrease')
        stream = stream.filter('pad', '720', '1280', '(ow-iw)/2', '(oh-ih)/2', 'black')
        stream.output(output_path, format='mjpeg').overwrite_output().run(
            capture_stdout=True, capture_stderr=True
        )
        return True
    except Exception as e:
        logger.error(f"FFmpeg error: {e}")
        return False


async def upload_to_story(client, message: Message):
    """Sube un archivo multimedia (foto/video) a la historia de Telegram"""
    if not is_owner(message.from_user.id, OWNER_ID):
        return

    if not message.reply_to_message:
        await message.reply(f"{get_emoji('error')} Debes responder a un mensaje con multimedia.")
        return

    msg = message.reply_to_message
    if not msg or not (msg.video or msg.photo):
        await message.reply(f"{get_emoji('error')} El mensaje al que respondiste no contiene un archivo multimedia.")
        return

    try:
        status_msg = await message.reply(f"{get_emoji('processing')} Procesando multimedia...")

        media = msg.video if msg.video else msg.photo
        media_path = await client.download_media(media)

        if len(message.command) > 1:
            caption = " ".join(message.command[1:])
        else:
            caption = None

        if msg.video:
            video_info = get_video_info(media_path)
            audio_stream = video_info['audio_stream']
            duration = video_info['duration']

            is_compatible = (
                video_info['width'] == 720 and video_info['height'] == 1280 and
                video_info['video_codec'] == 'h264' and
                audio_stream is not None and
                duration <= 60
            )

            if duration > 60:
                num_segments = math.ceil(duration / 60)
                successful_segments = 0
                for i in range(num_segments):
                    start = i * 60
                    segment_duration = min(60, duration - start)
                    if segment_duration < 1:
                        continue
                    output_path = f"{media_path}_part{i+1}.mp4"

                    await status_msg.edit(f"{get_emoji('processing')} Procesando parte {i+1}/{num_segments}...")

                    logger.info(f"Iniciando conversión de segmento {i+1}/{num_segments}")
                    success = _convert_video_segment(media_path, output_path, start, segment_duration, audio_stream)
                    if not success:
                        logger.error(f"Error convirtiendo segmento {i+1}/{num_segments}")
                        await status_msg.edit(f"{get_emoji('error')} Error convirtiendo parte {i+1}/{num_segments}. Intentando siguiente segmento...")
                        await asyncio.sleep(2)
                        continue

                    logger.info(f"Segmento {i+1} convertido exitosamente, enviando a historia...")
                    file_size = os.path.getsize(output_path)
                    logger.info(f"Tamaño del segmento {i+1}: {file_size / (1024*1024):.2f} MB")
                    success = await _send_story_with_retry(client, output_path, caption, status_msg, part_num=i+1)

                    if success:
                        successful_segments += 1
                        logger.info(f"Segmento {i+1} enviado exitosamente")
                        await asyncio.sleep(10)
                    else:
                        logger.error(f"Error enviando segmento {i+1} a historia")

                    safe_delete_file(output_path)
                
                if successful_segments == 0:
                    await status_msg.edit(f"{get_emoji('error')} No se pudo convertir ni enviar ningún segmento. Revisa el log para más detalles.")
                    await asyncio.sleep(5)
                    await status_msg.delete()
                    safe_delete_file(media_path)
                    return
            else:
                if is_compatible:
                    sent_successfully = await _send_story_with_retry(client, media_path, caption, status_msg)
                else:
                    sent_successfully = False

                if not sent_successfully:
                    output_path = f"{media_path}_converted.mp4"
                    try:
                        _build_ffmpeg_stream(media_path, audio_stream, output_path)
                    except Exception as e:
                        await status_msg.edit(f"{get_emoji('error')} Error convirtiendo video: {e}")
                        await asyncio.sleep(3)
                        await status_msg.delete()
                        return
                    
                    if not os.path.exists(output_path):
                        await status_msg.edit(f"{get_emoji('error')} Error: El archivo convertido no fue creado")
                        await asyncio.sleep(3)
                        await status_msg.delete()
                        return
                    
                    success = await _send_story_with_retry(client, output_path, caption, status_msg)
                    
                    if success:
                        safe_delete_file(output_path)
                    else:
                        safe_delete_file(output_path)
        else:
            output_path = f"{media_path}_converted.jpg"
            try:
                if not _convert_image(media_path, output_path):
                    raise Exception("Error en conversión")
            except Exception as e:
                await status_msg.edit(f"{get_emoji('error')} Error convirtiendo imagen: {e}")
                await asyncio.sleep(3)
                await status_msg.delete()
                return

            await _send_story_with_retry(client, output_path, caption, status_msg)
            safe_delete_file(output_path)

        safe_delete_file(media_path)

        await status_msg.edit(f"{get_emoji('check')} Archivo subido a tu historia exitosamente.")
        await asyncio.sleep(5)
        await status_msg.delete()

    except Exception as ex:
        logger.error(f"Error general en upload_to_story: {str(ex)}")
        await message.reply(f"{get_emoji('error')} Error al subir a la historia: {ex}")
