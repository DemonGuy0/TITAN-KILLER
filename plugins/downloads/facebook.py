import os
import re
import asyncio
import time
import json
import base64
import hashlib
import hmac
import requests
from typing import Optional, Dict, Any
from pyrogram import Client
from pyrogram.types import Message
from utils.helper import get_video_info, generate_thumbnail, format_size, progress_callback
from utils.config import OWNER_ID

DOWNLOADS_FOLDER = "downloads"
os.makedirs(DOWNLOADS_FOLDER, exist_ok=True)

BASE_API_URL = "https://api.saveigreel.com/"
KEY = "8bX3rT!kV9pZq2^fL7sGm@wY4dJcH6zN0aB$eR1tUoQ8yFvKjL5xW#iP2nDgM4h"

facebook_active_downloads: Dict[int, Any] = {}
facebook_lock = asyncio.Lock()


def get_facebook_info(fb_url):
    api_url = f"https://api.delirius.online/download/facebook?url={fb_url}"
    try:
        response = requests.get(api_url, timeout=30).json()
        if response.get("status") and "list" in response and len(response["list"]) > 0:
            # Seleccionar la mejor calidad (buscar HD o tomar la primera)
            best_video = response["list"][0]
            for item in response["list"]:
                if "HD" in item.get("quality", "") or "720p" in item.get("quality", ""):
                    best_video = item
                    break
                    
            return {
                "success": True,
                "video_url": best_video.get("url"),
                "thumbnail": response.get("thumb"),
                "caption": "",
                "username": "unknown",
                "duration": 0
            }
        else:
            return {"success": False, "message": "No se pudo extraer la información"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def is_facebook_download_active(chat_id: int) -> bool:
    return chat_id in facebook_active_downloads and not facebook_active_downloads[chat_id].get("cancelled", False)


def cancel_facebook_download(chat_id: int) -> bool:
    if chat_id in facebook_active_downloads:
        facebook_active_downloads[chat_id]["cancelled"] = True
        event = facebook_active_downloads[chat_id].get("cancel_event")
        if event:
            event.set()
        return True
    return False


def cancel_all_facebook_downloads() -> int:
    count = 0
    for chat_id in list(facebook_active_downloads.keys()):
        if cancel_facebook_download(chat_id):
            count += 1
    return count


def get_facebook_download_status() -> dict:
    active = []
    for chat_id, info in facebook_active_downloads.items():
        if not info.get("cancelled", False):
            active.append({
                "chat_id": chat_id,
                "status": "active"
            })
    return {"active_downloads": active, "total": len(active)}


async def extract_facebook_url(text: str) -> Optional[str]:
    patterns = [
        r'https?://[^\s]*facebook\.com[^\s]*',
        r'https?://[^\s]*fb\.watch[^\s]*',
        r'https?://[^\s]*fbcdn\.net[^\s]*',
    ]
    for pattern in patterns:
        urls = re.findall(pattern, text, re.IGNORECASE)
        if urls:
            return urls[0]
    return None


async def is_facebook_url(text: str) -> bool:
    url = await extract_facebook_url(text)
    return url is not None


async def facebook_download_handler(client: Client, message: Message):
    from utils.config import OWNER_ID
    
    if message.from_user.id not in OWNER_ID:
        return
    
    await message.delete()
    
    chat_id = message.chat.id
    text = message.text or message.caption
    
    if message.reply_to_message:
        reply_text = message.reply_to_message.text or message.reply_to_message.caption
        if reply_text:
            text = reply_text
    
    if not text:
        msg = await message.reply("❌ **No se encontró URL de Facebook**")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    url = await extract_facebook_url(text)
    
    if not url:
        msg = await message.reply(
            "❌ **URL de Facebook no válida**\n\n"
            "Formatos soportados:\n"
            "• https://facebook.com/...\n"
            "• https://fb.watch/..."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    if is_facebook_download_active(chat_id):
        msg = await message.reply(
            "⚠️ **Ya hay una descarga de Facebook en progreso**\n"
            "Espera a que termine o usa `-fbcancel` para cancelar."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    status_msg = await message.reply(
        "![🎭](tg://emoji?id=5258205968025525531) **Procesando enlace de Facebook...**"
    )
    
    cancel_event = asyncio.Event()
    facebook_active_downloads[chat_id] = {
        "cancel_event": cancel_event,
        "cancelled": False
    }
    
    async def run_facebook_download():
        try:
            await _facebook_download_process(client, message, url, status_msg, cancel_event)
        finally:
            if chat_id in facebook_active_downloads:
                del facebook_active_downloads[chat_id]
    
    task = asyncio.create_task(run_facebook_download())
    facebook_active_downloads[chat_id]["task"] = task
    
    msg = await message.reply(
        "![✅](tg://emoji?id=5260726538302660868) **Descarga de Facebook iniciada en segundo plano**\n"
        "Puedes usar otros comandos mientras descarga.\n"
        "Usa `-fbcancel` para cancelar."
    )
    await asyncio.sleep(10)
    await msg.delete()


async def _facebook_download_process(client: Client, message: Message, url: str, status_msg, cancel_event):
    chat_id = message.chat.id
    await message.delete()
    
    if chat_id not in facebook_active_downloads and cancel_event:
        facebook_active_downloads[chat_id] = {
            "cancel_event": cancel_event,
            "cancelled": False
        }
    
    try:
        if status_msg:
            await status_msg.edit(
                "![🔍](tg://emoji?id=5258289810082111221) **Obteniendo información del video...**"
            )
        
        if cancel_event and cancel_event.is_set():
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            return
        
        fb_info = get_facebook_info(url)
        
        if not fb_info.get("success"):
            if status_msg:
                await status_msg.edit(
                    f"![❌](tg://emoji?id=5260342697075416641) Error: {fb_info.get('message', 'Error desconocido')}"
                )
            return
        
        video_url = fb_info.get("video_url")
        thumbnail = fb_info.get("thumbnail")
        caption = fb_info.get("caption", "")
        username = fb_info.get("username", "unknown")
        duration = fb_info.get("duration", 0)
        
        if not video_url:
            if status_msg:
                await status_msg.edit(
                    "![❌](tg://emoji?id=5260342697075416641) **Error**: No se pudo obtener la URL del video."
                )
            return
        
        content_type = "Video"
        if "reel" in url.lower() or "fb.watch" in url.lower():
            content_type = "Reel"
        elif "story" in url.lower():
            content_type = "Story"
        
        if status_msg:
            await status_msg.edit(
                f"![🎭](tg://emoji?id=5258205968025525531) {content_type} de Facebook\n"
                f"![👤](tg://emoji?id=5258043150110301407) Usuario: @{username}\n"
                f"![⏲](tg://emoji?id=5258258882022612173) Duracion: {duration}s\n\n"
                "![⬇️](tg://emoji?id=5258336354642697821) Descargando..."
            )
        
        if cancel_event and cancel_event.is_set():
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            return
        
        video_filename = f"facebook_{int(time.time())}.mp4"
        video_path = os.path.join(DOWNLOADS_FOLDER, video_filename)
        
        response = requests.get(video_url, stream=True, timeout=60)
        response.raise_for_status()
        
        total_size = int(response.headers.get('content-length', 0))
        downloaded = 0
        
        with open(video_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if cancel_event and cancel_event.is_set():
                    if os.path.exists(video_path):
                        try:
                            os.remove(video_path)
                        except:
                            pass
                    if status_msg:
                        await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                        await asyncio.sleep(20)
                        await status_msg.delete()
                    return
                
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
        
        if not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
            if status_msg:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Error al descargar el video**")
            return
        
        file_size = os.path.getsize(video_path)
        
        if status_msg:
            await status_msg.edit("![⬆️](tg://emoji?id=5258043150110301407) **Subiendo a Telegram...**")
        
        video_info = get_video_info(video_path)
        video_duration = video_info.get('duration', duration)
        
        thumbnail_path = None
        try:
            thumbnail_path = generate_thumbnail(video_path)
        except Exception as e:
            print(f"[Facebook] Error generando miniatura: {e}")
        
        try:
            await client.send_video(
                chat_id=message.chat.id,
                video=video_path,
                message_thread_id=message.message_thread_id,
                caption=f"{caption[:1000]}" if caption else f"![🎭](tg://emoji?id=5258205968025525531) Video de Facebook",
                duration=video_duration,
                thumb=thumbnail_path,
                progress=progress_callback if status_msg else None,
                progress_args=(status_msg, "UPLOADING") if status_msg else None
            )
        except Exception as upload_error:
            print(f"[Facebook] Error al subir video: {upload_error}")
            if thumbnail_path:
                try:
                    await client.send_video(
                        chat_id=message.chat.id,
                        video=video_path,
                        message_thread_id=message.message_thread_id,
                        caption=f"{caption[:1000]}" if caption else f"![🎭](tg://emoji?id=5258205968025525531)",
                        duration=video_duration,
                        progress=progress_callback if status_msg else None,
                        progress_args=(status_msg, "UPLOADING") if status_msg else None
                    )
                except Exception as upload_error2:
                    raise upload_error2
        
        try:
            if video_path and os.path.exists(video_path):
                os.remove(video_path)
            if thumbnail_path and os.path.exists(thumbnail_path):
                os.remove(thumbnail_path)
        except Exception as e:
            print(f"[Facebook] Error eliminando archivo: {e}")
        
        if status_msg:
            try:
                await status_msg.delete()
            except:
                pass
        
        try:
            msg = await client.send_message(
                chat_id=message.chat.id,
                message_thread_id=message.message_thread_id,
                text=f"![✅](tg://emoji?id=5260726538302660868) **Descarga de Facebook completada**"
            )
            await asyncio.sleep(5)
            await msg.delete()
        except:
            pass
    
    except asyncio.CancelledError:
        if status_msg:
            try:
                await status_msg.edit("![❌](tg://emoji?id=5260342697075416641) **Descarga cancelada**")
                await asyncio.sleep(20)
                await status_msg.delete()
            except:
                pass
    except Exception as e:
        print(f"[Facebook] Error general: {e}")
        try:
            if status_msg:
                msg = await status_msg.edit(f"![❌](tg://emoji?id=5260342697075416641) Error: `{str(e)}`")
                await asyncio.sleep(20)
                await msg.delete()
        except:
            pass


async def facebook_cancel_handler(client: Client, message: Message):
    await message.delete()
    
    if message.from_user.id not in OWNER_ID:
        return
    
    chat_id = message.chat.id
    args = message.text.split()
    
    if len(args) > 1 and args[1].lower() == "all":
        count = cancel_all_facebook_downloads()
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **{count} descarga(s) de Facebook cancelada(s)**"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    if is_facebook_download_active(chat_id):
        cancel_facebook_download(chat_id)
        msg = await message.reply(
            f"![✅](tg://emoji?id=5260726538302660868) **Descarga de Facebook cancelada**"
        )
        await asyncio.sleep(10)
        await msg.delete()
    else:
        msg = await message.reply(
            f"![⚠️](tg://emoji?id=5258474669769497337) **No hay descargas de Facebook activas en este chat**"
        )
        await asyncio.sleep(10)
        await msg.delete()
