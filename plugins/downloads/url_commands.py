from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID, TARGET_CHANNEL
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner, validate_url
from plugins.downloads.url_save_queue import (
    get_all_tasks, cancel_task, cancel_all_tasks, 
    add_task, TASK_STATUS, url_save_queue, create_task,
    delete_all_tasks
)
from pyrogram.enums import ParseMode

logger = get_logger(__name__)


async def url_queue_status(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        all_tasks = get_all_tasks()
        
        if not all_tasks:
            msg = await message.reply(f"{get_emoji('joker')} No hay tareas en la cola.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        pendientes = sum(1 for t in all_tasks if t.get('status') == TASK_STATUS['PENDING'])
        procesando = sum(1 for t in all_tasks if t.get('status') == TASK_STATUS['PROCESSING'])
        completadas = sum(1 for t in all_tasks if t.get('status') == TASK_STATUS['COMPLETED'])
        fallidas = sum(1 for t in all_tasks if t.get('status') == TASK_STATUS['FAILED'])
        
        text = f"""**{get_emoji('joker')} URL Save Queue**

**Estado:**
- Pendientes: `{pendientes}`
- Procesando: `{procesando}`
- Completadas: `{completadas}`
- Fallidas: `{fallidas}`
- Total: `{len(all_tasks)}`
"""
        
        msg = await message.reply(text, parse_mode=ParseMode.MARKDOWN)
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def url_cancel_task(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        task_id = None
        if len(message.command) >= 2:
            task_id = message.command[1]
        
        # Si se usa -urlcancel all, cancelar todas las tareas
        if task_id and task_id.lower() == "all":
            cancel_all_tasks()
            msg = await message.reply(f"{get_emoji('check')} Todas las tareas canceladas.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Mostrar lista de tareas activas para cancelar
        active_tasks = [t for t in get_all_tasks() if t.get('status') in [TASK_STATUS['PENDING'], TASK_STATUS['PROCESSING']]]
        
        if not active_tasks:
            msg = await message.reply(f"{get_emoji('joker')} No hay tareas activas para cancelar.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Si se especificó un ID, intentar cancelar
        if task_id:
            cancel_task(task_id)
            msg = await message.reply(f"{get_emoji('check')} Tarea `{task_id}` cancelada.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Mostrar lista de tareas activas
        status_text = f"{get_emoji('clock')} **Tareas Activas - URL Save**\n\n"
        status_text += "Usa `-urlcancel <id>` para cancelar una tarea específica\n"
        status_text += "Usa `-urlcancel all` para cancelar todas las tareas\n\n"
        status_text += "**Tareas Activas:**\n"
        
        for task in active_tasks[:10]:
            task_id_str = str(task.get('_id', ''))
            link = task.get('link', '')[:40]
            count = task.get('count', 0)
            processed = task.get('processed_count', 0)
            status_text += f"• `{task_id_str[:12]}...` | {processed}/{count} | {link}...\n"
        
        msg = await message.reply(status_text, parse_mode=ParseMode.MARKDOWN)
        await asyncio.sleep(10)
        await msg.delete()
            
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def urlsave_handler(client: Client, message: Message):
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 3:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-urlsave` **url** **cantidad** **channel_id** [**topic_id**] [`media`]\n\n"
                "**Ejemplo:** `-urlsave https://t.me/c/xxxxxxxxxx/2 28 -100xxxxxxxxxx`\n"
                "**Ejemplo con topic:** `-urlsave https://t.me/c/xxxxxxxxxx/2 28 -100xxxxxxxxxx 5631`\n"
                "**Ejemplo solo media:** `-urlsave https://t.me/c/xxxxxxxxxx/2 28 -100xxxxxxxxxx media`\n"
                "**Ejemplo completo:** `-urlsave https://t.me/c/xxxxxxxxxx/2 28 -100xxxxxxxxxx 5631 media`"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        DEFAULT_CHANNEL_ID = TARGET_CHANNEL
        
        link = message.command[1]
        count = int(message.command[2])
        
        if len(message.command) >= 4:
            target_channel = int(message.command[3])
        else:
            target_channel = DEFAULT_CHANNEL_ID
        
        target_topic = None
        media_only = False
        
        for arg in message.command[4:]:
            if arg.lstrip('-').isdigit():
                target_topic = int(arg)
            elif arg.lower() == "media":
                media_only = True
        
        if not validate_url(link):
            msg = await message.reply(f"{get_emoji('error')} URL inválida")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        task_id = create_task(
            link, count, target_channel, 
            target_topic=target_topic, 
            media_only=media_only,
            source_chat_id=message.chat.id
        )
        
        await url_save_queue.add_task(task_id)
        
        media_info = " (solo multimedia)" if media_only else ""
        topic_info = f" (topic: {target_topic})" if target_topic else ""
        msg = await message.reply(f"{get_emoji('check')} Tarea agregada: `{task_id}`{media_info}{topic_info}")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def url_delete_task(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    from plugins.downloads.url_save_queue import delete_all_tasks
    
    try:
        delete_all_tasks()
        msg = await message.reply(f"{get_emoji('check')} Todas las tareas eliminadas!")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = ["url_queue_status", "url_cancel_task", "urlsave_handler", "url_delete_task"]
