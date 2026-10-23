import asyncio
import os
import requests
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.types.messages_and_media import Message as MsgType

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner
from plugins.media.spotify import songs_from_url, sync_download_song, active_downloads, get_downloader_options, get_url_info
from plugins.media.lacartoon import Cartoons

logger = get_logger(__name__)

cartoon = Cartoons()


async def edit_message_safe(msg: Message, text: str):
    """Edita un mensaje de forma segura"""
    try:
        await msg.edit(text)
    except Exception as e:
        logger.error(f"Error editing message: {e}")


async def download_cartoon(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    try:
        if len(message.command) < 2:
            msg = await message.reply(f"{get_emoji('joker')} Uso: `-cartoon` **url**")
            await asyncio.sleep(10)
            await msg.delete()
            return
        url = message.command[1]
        status_msg = await message.reply(f"{get_emoji('processing')} Procesando serie...")
        await cartoon.descargar(url, status_msg, client)
        await asyncio.sleep(10)
        await status_msg.delete()
    except Exception as e:
        logger.error(f"Error downloading cartoon: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def download_music(client: Client, message: Message):
    print(f"\n[DLMUSIC] Comando recibido de {message.from_user.id if message.from_user else 'None'}")
    print(f"[DLMUSIC] URL: {message.command[1] if len(message.command) > 1 else 'NONE'}")
    logger.info(f"download_music() called - from_user: {message.from_user.id if message.from_user else 'None'}")
    
    if not is_owner(message.from_user.id, OWNER_ID):
        print(f"[DLMUSIC] No es owner: {message.from_user.id}")
        return
    
    try:
        chat_id = message.chat.id
        message_thread_id = getattr(message, 'message_thread_id', None)
        await message.delete()
        
        if active_downloads.get(chat_id, False):
            await client.send_message(chat_id, f"{get_emoji('error')} Ya hay una descarga en progreso en este chat.")
            return
        
        if len(message.command) < 2:
            await client.send_message(chat_id, f"{get_emoji('error')} Debes proporcionar una URL de Spotify.\n**Uso:** `-dlmusic URL [play]`")
            return
        
        url = message.command[1]
        play = len(message.command) > 2 and message.command[2].lower() == "play"
        print(f"[DLMUSIC] URL: {url}, play: {play}")
        
        active_downloads[chat_id] = True
        
        if play:
            status_msg = await client.send_message(chat_id, f"{get_emoji('processing')} Procesando enlace para reproducir")
            await client.pin_chat_message(chat_id, status_msg.id, disable_notification=True)
        else:
            status_msg = await client.send_message(chat_id, f"{get_emoji('processing')} Procesando enlace...")
            await client.pin_chat_message(chat_id, status_msg.id)
        
        try:
            print(f"[DLMUSIC] Obteniendo info de URL...")
            info = await get_url_info(url)
            print(f"[DLMUSIC] Info obtenida: {info['type']} - {info['name']}")
            
            type_emoji = {"playlist": "📋", "album": "💿", "artist": "👤", "song": "🎵"}.get(info["type"], "🎵")
            
            if info["type"] == "playlist":
                info_text = f"{type_emoji} **Playlist:** {info['name']}\n👤 {info['artist']}\n🎵 {info['song_count']} canciones"
            elif info["type"] == "album":
                info_text = f"{type_emoji} **Album:** {info['name']}\n👤 {info['artist']}\n🎵 {info['song_count']} canciones"
            elif info["type"] == "artist":
                info_text = f"{type_emoji} **Artista:** {info['name']}\n🎵 {info['song_count']} canciones"
            else:
                info_text = f"{type_emoji} **{info['name']}**\n👤 {info['artist']}"
            
            await edit_message_safe(status_msg, f"{info_text}\n\n{get_emoji('check')} Canción encontrada\n{get_emoji('download')} Iniciando descarga...")
            
            songs = info["songs"]
            options = get_downloader_options()
            processed = 0
            total_songs = len(songs)
            
            for i, song in enumerate(songs):
                if not active_downloads.get(chat_id, False):
                    await edit_message_safe(status_msg, f"{get_emoji('stop')} Descarga detenida.")
                    break
                
                await edit_message_safe(status_msg, f"{get_emoji('download')} Descargando: `{song.name}` - `{song.artists[0] if song.artists else 'Unknown'}`\n**[{i+1}/{total_songs}]**")
                
                try:
                    download_result = await sync_download_song(song, options)
                    if not active_downloads.get(chat_id, False):
                        await edit_message_safe(status_msg, f"{get_emoji('stop')} Descarga detenida.")
                        break
                    _, file_path = download_result
                    file_path_str = str(file_path) if file_path else None
                except Exception as e:
                    logger.error(f"Error downloading {song.name}: {e}")
                    file_path_str = None
                
                if file_path_str and os.path.exists(file_path_str):
                    await edit_message_safe(status_msg, f"{get_emoji('upload')} Subiendo: `{song.name}` - `{song.artists[0] if song.artists else 'Unknown'}`")
                    
                    thumb_path = None
                    if song.cover_url:
                        thumb_path = f"{file_path_str}_thumb.jpg"
                        try:
                            response = requests.get(song.cover_url)
                            if response.status_code == 200:
                                with open(thumb_path, 'wb') as f:
                                    f.write(response.content)
                            else:
                                thumb_path = None
                        except Exception:
                            thumb_path = None
                    
                    if not active_downloads.get(chat_id, False):
                        await edit_message_safe(status_msg, f"{get_emoji('stop')} Descarga detenida.")
                        break
                    
                    try:
                        if play:
                            audio_msg = await client.send_audio(
                                chat_id=chat_id,
                                audio=file_path_str,
                                message_thread_id=message_thread_id,
                                thumb=thumb_path
                            )
                            if not active_downloads.get(chat_id, False):
                                await edit_message_safe(status_msg, f"{get_emoji('stop')} Descarga detenida.")
                                await audio_msg.delete()
                                break
                            from pyrogram.types import ReplyParameters
                            await client.send_message(
                                chat_id, 
                                "/play@wawita_music_bot", 
                                message_thread_id=message_thread_id,
                                reply_parameters=ReplyParameters(message_id=audio_msg.id)
                            )
                            await asyncio.sleep(2)
                            await audio_msg.delete()
                            
                            if not (i + 1) == total_songs:
                                await edit_message_safe(status_msg, f"{get_emoji('wait')} Esperando... Sea paciente...")
                                for _ in range(60):
                                    if not active_downloads.get(chat_id, False):
                                        await edit_message_safe(status_msg, f"{get_emoji('stop')} Descarga detenida.")
                                        break
                                    await asyncio.sleep(1)
                                if not active_downloads.get(chat_id, False):
                                    break
                        else:
                            await client.send_audio(
                                chat_id=chat_id,
                                audio=file_path_str,
                                message_thread_id=message_thread_id,
                                thumb=thumb_path
                            )
                        processed += 1
                    except Exception as upload_error:
                        error_msg = await client.send_message(
                            chat_id,
                            f"{get_emoji('error')} Error al subir: `{str(upload_error)}`"
                        )
                        await asyncio.sleep(5)
                        await error_msg.delete()
                    finally:
                        if thumb_path and os.path.exists(thumb_path):
                            os.remove(thumb_path)
                    
                    try:
                        os.remove(file_path_str)
                    except Exception as file_error:
                        logger.error(f"Error removing file: {file_error}")
                else:
                    error_msg = await client.send_message(
                        chat_id,
                        f"{get_emoji('error')} Error al descargar: `{song.name}`"
                    )
                    await asyncio.sleep(5)
                    await error_msg.delete()
            
            if processed > 0:
                await edit_message_safe(status_msg, f"{get_emoji('check')} Descarga completada: {processed}/{total_songs} canción(es).")
            else:
                await edit_message_safe(status_msg, f"{get_emoji('error')} No se pudo descargar ninguna canción.")
            
            active_downloads[chat_id] = False
            await asyncio.sleep(10)
            await status_msg.delete()
            
        except Exception as e:
            active_downloads[chat_id] = False
            error_msg = str(e)
            logger.error(f"Error in download_music: {error_msg}")
            await edit_message_safe(status_msg, f"{get_emoji('error')} Error: `{error_msg}`")
            
    except Exception as outer_e:
        logger.error(f"Outer error in download_music: {outer_e}")


async def stop_download_music(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    try:
        active_downloads.clear()
        msg = await message.reply(f"{get_emoji('check')} Descargas canceladas!")
        await asyncio.sleep(10)
        await msg.delete()
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()

async def play_music(client: Client, message: Message):
    pass

async def handle_premium_emoji(client: Client, message: Message):
    from pyrogram.enums import ChatType
    
    if not message.from_user or message.from_user.id not in OWNER_ID:
        return
    
    if message.chat.type != ChatType.PRIVATE:
        return
    
    if message.chat.id != OWNER_ID[0]:
        return
    
    emoji_ids = []
    emojis_found = []
    
    if message.text and hasattr(message, 'entities') and message.entities:
        for entity in message.entities:
            entity_type = str(entity.type) if hasattr(entity, 'type') else ""
            if 'CUSTOM_EMOJI' in entity_type or 'custom_emoji' in entity_type.lower():
                custom_emoji_id = getattr(entity, 'custom_emoji_id', None)
                if custom_emoji_id:
                    emoji_ids.append(custom_emoji_id)
                    offset = getattr(entity, 'offset', 0)
                    length = getattr(entity, 'length', 1)
                    emoji_found = None
                    if message.text and offset < len(message.text):
                        end_pos = min(offset + length, len(message.text))
                        try:
                            emoji_found = message.text[offset:end_pos]
                        except UnicodeDecodeError:
                            pass
                    emojis_found.append(emoji_found)
    
    if emoji_ids:
        for i, emoji_id in enumerate(emoji_ids):
            emoji = emojis_found[i] if i < len(emojis_found) and emojis_found[i] else "🎭"
            mk_code = f"![{emoji}](tg://emoji?id={emoji_id})"
            html_code = f'<tg-emoji emoji-id="{emoji_id}">{emoji}</tg-emoji>'
            
            await message.reply(
                f"📌 Emoji: {emoji}\n"
                f"ID: `{emoji_id}`\n\n"
                f"Markdown:\n"
                f"`{mk_code}`\n\n"
                f"HTML:\n"
                f"`&lt;tg-emoji emoji-id=\"{emoji_id}\"&gt;{emoji}&lt;/tg-emoji&gt;`"
            )


__all__ = ["download_cartoon", "download_music", "stop_download_music", "play_music", "handle_premium_emoji"]
