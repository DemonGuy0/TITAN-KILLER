from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner
from plugins.ia.gemini import dividir_respuesta
from plugins.ia.groq_chat import GroqChatSession
from utils.config import GROQ
from pyrogram import enums
import os

logger = get_logger(__name__)

groq_session = None


async def set_groq_session(session):
    global groq_session
    groq_session = session


async def gemini(client: Client, message: Message):
    global groq_session
    await message.delete()
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        # Check if message is a reply and has no additional text
        if len(message.command) < 2:
            if message.reply_to_message and message.reply_to_message.text:
                user_input = message.reply_to_message.text
            else:
                msg = await message.reply(f"{get_emoji('joker')} Uso: `-ai` **texto** o responde a un mensaje con `-ai`")
                await asyncio.sleep(10)
                await msg.delete()
                return
        else:
            user_input = message.text.split(maxsplit=1)[1]
        
        status_msg = await message.reply(f"{get_emoji('processing')} Pensando...")
        
        if groq_session is None:
            groq_session = GroqChatSession(api_key=os.environ.get('GROQ', GROQ))
        response = groq_session.chat(user_input)
        response_parts = dividir_respuesta(response, max_chars=4000)
        messages_sent = []
        for part in response_parts:
            msg = await message.reply(part, parse_mode=enums.ParseMode.HTML)
            messages_sent.append(msg)
        
        await status_msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def reset(client: Client, message: Message):
    global groq_session
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if groq_session:
            groq_session.reset()
        
        msg = await message.reply(f"{get_emoji('check')} Chat reseteado!")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = ["gemini", "reset", "set_groq_session"]
