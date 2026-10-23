from pymongo import MongoClient
from datetime import datetime
from typing import List, Optional
from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import MONGO_URI, MONGO_DB_NAME, OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner

logger = get_logger(__name__)

_client = None
_collection = None

DB_NAME = MONGO_DB_NAME
COLLECTION_NAME = "Filters"

def get_collection():
    global _client, _collection
    
    if _client is None:
        _client = MongoClient(MONGO_URI)
        _db = _client[MONGO_DB_NAME]
        _collection = _db[COLLECTION_NAME]
        _collection.create_index("phrase")
    
    return _collection


def init_db():
    try:
        collection = get_collection()
        _client.admin.command('ping')
        logger.info("✅ MongoDB Filters conectado correctamente")
        return True
    except Exception as e:
        logger.error(f"❌ Error conectando a MongoDB Filters: {e}")
        return False


def add_filter(phrase: str) -> bool:
    try:
        collection = get_collection()
        phrase = phrase.strip()
        
        existing = collection.find_one({"phrase": phrase})
        if existing:
            return False
        
        collection.insert_one({
            "phrase": phrase,
            "created_at": datetime.now()
        })
        return True
    except Exception as e:
        logger.error(f"Error adding filter: {e}")
        return False


def remove_filter(phrase: str) -> bool:
    try:
        collection = get_collection()
        phrase = phrase.strip()
        
        result = collection.delete_one({"phrase": phrase})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error removing filter: {e}")
        return False


def get_filters() -> List[str]:
    try:
        collection = get_collection()
        filters_list = list(collection.find({}, {"_id": 0, "phrase": 1}))
        return [f["phrase"] for f in filters_list]
    except Exception as e:
        logger.error(f"Error getting filters: {e}")
        return []


def filter_exists(phrase: str) -> bool:
    try:
        collection = get_collection()
        return collection.find_one({"phrase": phrase.strip()}) is not None
    except Exception as e:
        logger.error(f"Error checking filter: {e}")
        return False


async def filter_add(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-filteradd` **frase**\n\n"
                "Agrega una frase a la lista de filtros para limpiar captions."
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        phrase = " ".join(message.command[1:])
        
        if add_filter(phrase):
            msg = await message.reply(f"{get_emoji('check')} Filtro agregado: `{phrase}`")
        else:
            msg = await message.reply(f"{get_emoji('error')} El filtro ya existe: `{phrase}`")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def filter_del(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{get_emoji('joker')} Uso: `-filterdel` **frase**\n\n"
                "Elimina una frase de la lista de filtros."
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        phrase = " ".join(message.command[1:])
        
        if remove_filter(phrase):
            msg = await message.reply(f"{get_emoji('check')} Filtro eliminado: `{phrase}`")
        else:
            msg = await message.reply(f"{get_emoji('error')} Filtro no encontrado: `{phrase}`")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def filter_list(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        filters_list = get_filters()
        
        if not filters_list:
            msg = await message.reply(f"{get_emoji('joker')} No hay filtros configurados.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        text = f"{get_emoji('joker')} **Filtros configurados**\n\n"
        for i, f in enumerate(filters_list, 1):
            text += f"{i}. `{f}`\n"
        
        text += f"\nTotal: `{len(filters_list)}` filtros"
        
        msg = await message.reply(text)
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def filter_clear(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        collection = get_collection()
        result = collection.delete_many({})
        count = result.deleted_count
        
        msg = await message.reply(f"{get_emoji('check')} Todos los filtros eliminados ({count} filtros)")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = [
    "init_db", "add_filter", "remove_filter", "get_filters", "filter_exists",
    "filter_add", "filter_del", "filter_list", "filter_clear"
]
