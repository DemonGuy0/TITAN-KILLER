from pyrogram import Client, filters
from pyrogram.types import Message

from utils.config import OWNER_ID, VERSION, ENGINE
from utils.constants import get_emoji
from utils.logging import get_logger

logger = get_logger(__name__)


async def start_command(client: Client, message: Message) -> None:
    emoji_joker = get_emoji('joker')
    emoji_check = get_emoji('check')
    
    await message.delete()
    
    if message.from_user.id not in OWNER_ID:
        return
    
    username = message.from_user.first_name or "Usuario"
    welcome_text = f"**{emoji_joker} Hola {username}!**\n\n**{ENGINE}** v{VERSION}\n\nUsa `-help` para ver comandos."
    
    await message.reply(welcome_text)


__all__ = ["start_command"]
