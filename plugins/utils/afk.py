from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner

logger = get_logger(__name__)

AFK = False
AFK_REASON = ""
AFK_TIME = ""


async def set_afk(client: Client, message: Message):
    global AFK, AFK_REASON, AFK_TIME
    
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    import datetime
    AFK = True
    AFK_REASON = message.text.split(maxsplit=1)[1] if len(message.command) > 1 else "Sin razón"
    AFK_TIME = datetime.datetime.now().strftime("%H:%M")
    
    msg = await message.reply(f"{get_emoji('check')} AFK activado: {AFK_REASON}")
    await asyncio.sleep(10)
    await msg.delete()


async def unset_afk(client: Client, message: Message):
    global AFK, AFK_REASON, AFK_TIME
    
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    if AFK:
        AFK = False
        
        msg = await message.reply(f"{get_emoji('check')} AFK desactivado!")
        await asyncio.sleep(10)
        await msg.delete()
        
        try:
            from plugins.fun.quotes import get_quote_status
            estado = get_quote_status()
            
            if estado.get("habilitado"):
                msg2 = await message.reply(f"**Mensajes ignorados:**\n\n{AFK_REASON}")
                await asyncio.sleep(10)
                await msg2.delete()
        except:
            pass


async def collect_afk_messages(client: Client, message: Message):
    global AFK, AFK_REASON, AFK_TIME
    
    if not AFK:
        return
    
    if message.from_user.id in OWNER_ID:
        return
    
    try:
        await client.forward_messages(
            OWNER_ID[0],
            message.chat.id,
            message.id
        )
    except Exception as e:
        logger.error(f"Error forwarding AFK message: {e}")


async def auto_unset_afk(client: Client, message: Message):
    global AFK
    
    if not AFK:
        return
    
    if message.from_user.id not in OWNER_ID:
        return
    
    AFK = False


def is_afk():
    return AFK


def get_afk_info():
    return {"afk": AFK, "reason": AFK_REASON, "time": AFK_TIME}


__all__ = ["set_afk", "unset_afk", "collect_afk_messages", "auto_unset_afk", "is_afk", "get_afk_info"]
