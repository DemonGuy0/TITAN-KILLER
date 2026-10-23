from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner

logger = get_logger(__name__)


async def join_chat(client: Client, message: Message):
    """Únete a un canal o grupo mediante enlace de invitación"""
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-join` **enlace**\n\n"
                "Únete a un canal o grupo mediante enlace de invitación.\n\n"
                "**Ejemplo:** `-join https://t.me/+ABC123DEF`"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        invite_link = message.command[1]
        
        status_msg = await message.reply(f"{get_emoji('processing')} Uniéndote al chat...")
        
        try:
            chat = await client.join_chat(invite_link)
            await status_msg.edit(
                f"{get_emoji('check')} ¡Te has unido exitosamente!\n\n"
                f"**Chat:** {chat.title}\n"
                f"**ID:** `{chat.id}`\n"
                f"**Tipo:** {chat.type}"
            )
            logger.info(f"Unido al chat: {chat.title} ({chat.id})")
        except Exception as e:
            await status_msg.edit(
                f"{get_emoji('error')} Error al unirse: {str(e)}"
            )
            logger.error(f"Error al unirse al chat: {e}")
        
        await asyncio.sleep(10)
        await status_msg.delete()
    
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
        logger.error(f"Error en join_chat: {e}")


async def leave_chat(client: Client, message: Message):
    """Abandona un canal o grupo"""
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-leave` **chat_id**\n\n"
                "Abandona un canal o grupo.\n\n"
                "**Ejemplo:** `-leave -1001234567890`"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        chat_id = message.command[1]
        
        status_msg = await message.reply(f"{get_emoji('processing')} Abandonando el chat...")
        
        try:
            await client.leave_chat(int(chat_id))
            await status_msg.edit(
                f"{get_emoji('check')} Has abandonado el chat: `{chat_id}`"
            )
            logger.info(f"Abandonado el chat: {chat_id}")
        except Exception as e:
            await status_msg.edit(
                f"{get_emoji('error')} Error al abandonar: {str(e)}"
            )
            logger.error(f"Error al abandonar chat: {e}")
        
        await asyncio.sleep(10)
        await status_msg.delete()
    
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
        logger.error(f"Error en leave_chat: {e}")


async def get_chat(client: Client, message: Message):
    """Obtiene información de un chat"""
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-chatinfo` **chat_id**\n\n"
                "Obtiene información de un chat.\n\n"
                "**Ejemplo:** `-chatinfo -1001234567890`"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        chat_id = message.command[1]
        
        try:
            chat = await client.get_chat(int(chat_id))
            
            info = f"""**{get_emoji('joker')} Info del Chat**

**Nombre:** {chat.title}
**Username:** @{chat.username if chat.username else 'N/A'}
**ID:** `{chat.id}`
**Tipo:** {chat.type}

**Miembros:** {chat.members_count if hasattr(chat, 'members_count') else 'N/A'}
"""
            if hasattr(chat, 'description') and chat.description:
                info += f"**Descripción:**\n{chat.description}"
            
            msg = await message.reply(info)
            await asyncio.sleep(10)
            await msg.delete()
            
        except Exception as e:
            msg = await message.reply(
                f"{get_emoji('error')} Error obtaining chat info: {str(e)}"
            )
            await asyncio.sleep(10)
            await msg.delete()
            logger.error(f"Error getting chat info: {e}")
    
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
        logger.error(f"Error en get_chat: {e}")


__all__ = ["join_chat", "leave_chat", "get_chat"]
