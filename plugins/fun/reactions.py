# =============================================================================
# MÓDULO DE REACCIONES POR USUARIO - Titan Bot
# =============================================================================
# Conexión a MongoDB: ver config.py (MONGO_URI)
# Base de datos: TITAN
# Colección: Reactions
# =============================================================================
# Estructura del documento:
# {
#   "user_id": 123456,
#   "chat_id": -100123456,
#   "emojis": ["😊", "😂"],
#   "activo": true,
#   "created_at": datetime,
#   "updated_at": datetime
# }

from pymongo import MongoClient
from datetime import datetime
from typing import List, Optional, Union
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from utils.config import MONGO_URI, MONGO_DB_NAME

try:
    from utils.logging import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)

DB_NAME = MONGO_DB_NAME
COLLECTION_NAME = "Reactions"
REACTION_INDEX_KEYS = [("user_id", 1), ("chat_id", 1)]
LEGACY_USER_INDEX_KEYS = [("user_id", 1)]
REACTION_INDEX_NAME = "user_chat_unique"
REACTION_VARIATION_SELECTORS = str.maketrans("", "", "\ufe0e\ufe0f")

_client = None
_collection = None


ReactionValue = Union[int, str]
LOG_PREFIX = "[reactions]"


def _reaction_context(message) -> str:
    chat = getattr(message, "chat", None)
    from_user = getattr(message, "from_user", None)
    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    text_preview = text.replace("\n", "\\n")[:80]

    return (
        f"chat_id={getattr(chat, 'id', None)} "
        f"chat_type={getattr(chat, 'type', None)} "
        f"user_id={getattr(from_user, 'id', None)} "
        f"msg_id={getattr(message, 'id', None)} "
        f"text={text_preview!r}"
    )


def _exception_summary(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


def _reaction_storage_key(emoji) -> str:
    if isinstance(emoji, int):
        return f"custom:{emoji}"

    value = str(emoji).strip()
    if value.isdigit():
        return f"custom:{int(value)}"

    return f"emoji:{value.translate(REACTION_VARIATION_SELECTORS)}"


def _find_reaction_index(emojis: list, target) -> int:
    target_key = _reaction_storage_key(target)

    for index, emoji in enumerate(emojis):
        if _reaction_storage_key(emoji) == target_key:
            return index

    return -1


def _ensure_reaction_indexes(collection):
    indexes = collection.index_information()

    for index_name, index_info in indexes.items():
        index_keys = index_info.get("key", [])
        if (
            index_name != "_id_"
            and index_info.get("unique")
            and index_keys == LEGACY_USER_INDEX_KEYS
        ):
            logger.warning(
                f"{LOG_PREFIX} Eliminando índice legacy incompatible "
                f"name={index_name} keys={index_keys}"
            )
            collection.drop_index(index_name)

    indexes = collection.index_information()
    for index_name, index_info in indexes.items():
        index_keys = index_info.get("key", [])
        if index_keys == REACTION_INDEX_KEYS:
            if index_info.get("unique"):
                logger.info(
                    f"{LOG_PREFIX} Índice compuesto ya existe "
                    f"name={index_name} keys={index_keys}"
                )
                return

            logger.warning(
                f"{LOG_PREFIX} Eliminando índice compuesto no único "
                f"name={index_name} keys={index_keys}"
            )
            collection.drop_index(index_name)
            break

    collection.create_index(
        REACTION_INDEX_KEYS,
        unique=True,
        name=REACTION_INDEX_NAME,
    )
    logger.info(
        f"{LOG_PREFIX} Índice MongoDB listo "
        f"name={REACTION_INDEX_NAME} keys={REACTION_INDEX_KEYS}"
    )


def get_collection():
    global _client, _collection

    if _collection is None:
        logger.info(f"{LOG_PREFIX} Inicializando colección MongoDB db={DB_NAME} collection={COLLECTION_NAME}")
        _client = MongoClient(MONGO_URI)
        _db = _client[DB_NAME]
        _collection = _db[COLLECTION_NAME]

        try:
            _ensure_reaction_indexes(_collection)
        except Exception as e:
            logger.exception(f"{LOG_PREFIX} Error creando índice MongoDB: {_exception_summary(e)}")
            print(f"[DEBUG] Error creando índice: {e}")

    return _collection


def init_db():
    try:
        get_collection()
        _client.admin.command('ping')
        logger.info(f"{LOG_PREFIX} MongoDB conectado correctamente para reacciones")
        print("✅ MongoDB Reactions conectado correctamente")
        return True
    except Exception as e:
        logger.exception(f"{LOG_PREFIX} Error conectando a MongoDB Reactions: {_exception_summary(e)}")
        print(f"❌ Error conectando a MongoDB Reactions: {e}")
        return False


# =============================================================================
# FUNCIONES DEL MÓDULO DE REACCIONES
# =============================================================================

async def add_reaction(user_id: int, chat_id: int, emoji: str) -> dict:
    try:
        emoji = emoji.strip()
        logger.info(f"{LOG_PREFIX} add_reaction start user_id={user_id} chat_id={chat_id} emoji={emoji!r}")
        collection = get_collection()

        existing = collection.find_one({"user_id": user_id, "chat_id": chat_id})

        if existing:
            emojis = existing.get("emojis", [])
            existing_index = _find_reaction_index(emojis, emoji)
            logger.info(
                f"{LOG_PREFIX} add_reaction existing user_id={user_id} chat_id={chat_id} "
                f"activo={existing.get('activo')} emojis={emojis}"
            )

            if existing_index >= 0:
                logger.info(
                    f"{LOG_PREFIX} add_reaction exists user_id={user_id} chat_id={chat_id} "
                    f"emoji={emoji!r} stored={emojis[existing_index]!r}"
                )
                return {"success": True, "status": "exists", "emojis": emojis}

            if len(emojis) >= 3:
                logger.info(f"{LOG_PREFIX} add_reaction limit user_id={user_id} chat_id={chat_id} current={emojis}")
                return {"success": False, "status": "limit", "emojis": emojis}

            emojis.append(emoji)
            result = collection.update_one(
                {"user_id": user_id, "chat_id": chat_id},
                {"$set": {"emojis": emojis, "activo": True, "updated_at": datetime.now()}}
            )
            logger.info(
                f"{LOG_PREFIX} add_reaction added user_id={user_id} chat_id={chat_id} "
                f"emoji={emoji!r} result={emojis} matched={result.matched_count} modified={result.modified_count}"
            )
            return {"success": True, "status": "added", "emojis": emojis}
        else:
            result = collection.insert_one({
                "user_id": user_id,
                "chat_id": chat_id,
                "emojis": [emoji],
                "activo": True,
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            })
            logger.info(
                f"{LOG_PREFIX} add_reaction created user_id={user_id} chat_id={chat_id} "
                f"emoji={emoji!r} inserted_id={result.inserted_id}"
            )
            return {"success": True, "status": "created", "emojis": [emoji]}

    except Exception as e:
        logger.exception(
            f"{LOG_PREFIX} add_reaction error user_id={user_id} chat_id={chat_id} "
            f"emoji={emoji!r}: {_exception_summary(e)}"
        )
        print(f"Error add_reaction: {e}")
        return {"success": False, "status": "error", "error": str(e)}


def _normalize_reaction_value(emoji: ReactionValue) -> Optional[ReactionValue]:
    if isinstance(emoji, int):
        return emoji

    emoji = str(emoji).strip()
    if not emoji:
        return None

    if emoji.isdigit():
        value = int(emoji)
        logger.info(f"{LOG_PREFIX} Emoji premium/custom detectado raw={emoji!r} document_id={value}")
        return value

    return emoji


def _normalize_reaction_values(emojis: list) -> List[ReactionValue]:
    normalized = []

    for emoji in emojis:
        value = _normalize_reaction_value(emoji)
        if value is not None and value not in normalized:
            normalized.append(value)

    return normalized[:3]


async def remove_reaction_emoji(user_id: int, chat_id: int, emoji: str) -> dict:
    try:
        logger.info(f"{LOG_PREFIX} remove_reaction_emoji start user_id={user_id} chat_id={chat_id} emoji={emoji!r}")
        collection = get_collection()
        existing = collection.find_one({"user_id": user_id, "chat_id": chat_id})

        if not existing:
            logger.info(f"{LOG_PREFIX} remove_reaction_emoji not_found user_id={user_id} chat_id={chat_id}")
            return {"success": False, "status": "not_found"}

        emojis = existing.get("emojis", [])
        emoji_index = _find_reaction_index(emojis, emoji)
        if emoji_index < 0:
            logger.info(
                f"{LOG_PREFIX} remove_reaction_emoji emoji_not_found user_id={user_id} chat_id={chat_id} "
                f"emoji={emoji!r} current={emojis}"
            )
            return {"success": False, "status": "emoji_not_found", "emojis": emojis}

        removed_emoji = emojis.pop(emoji_index)

        if emojis:
            result = collection.update_one(
                {"user_id": user_id, "chat_id": chat_id},
                {"$set": {"emojis": emojis, "updated_at": datetime.now()}}
            )
            logger.info(
                f"{LOG_PREFIX} remove_reaction_emoji removed user_id={user_id} chat_id={chat_id} "
                f"removed={removed_emoji!r} remaining={emojis} "
                f"matched={result.matched_count} modified={result.modified_count}"
            )
        else:
            result = collection.delete_one({"user_id": user_id, "chat_id": chat_id})
            logger.info(
                f"{LOG_PREFIX} remove_reaction_emoji deleted_empty user_id={user_id} "
                f"chat_id={chat_id} deleted={result.deleted_count}"
            )

        return {"success": True, "status": "removed", "emojis": emojis, "removed": removed_emoji}

    except Exception as e:
        logger.exception(
            f"{LOG_PREFIX} remove_reaction_emoji error user_id={user_id} chat_id={chat_id} "
            f"emoji={emoji!r}: {_exception_summary(e)}"
        )
        print(f"Error remove_reaction_emoji: {e}")
        return {"success": False, "status": "error", "error": str(e)}


async def toggle_user_reaction(user_id: int, chat_id: int) -> dict:
    try:
        logger.info(f"{LOG_PREFIX} toggle_user_reaction start user_id={user_id} chat_id={chat_id}")
        collection = get_collection()
        existing = collection.find_one({"user_id": user_id, "chat_id": chat_id})

        if not existing:
            logger.info(f"{LOG_PREFIX} toggle_user_reaction not_found user_id={user_id} chat_id={chat_id}")
            return {"success": False, "status": "not_found"}

        nuevo_estado = not existing.get("activo", False)
        result = collection.update_one(
            {"user_id": user_id, "chat_id": chat_id},
            {"$set": {"activo": nuevo_estado, "updated_at": datetime.now()}}
        )
        logger.info(
            f"{LOG_PREFIX} toggle_user_reaction done user_id={user_id} chat_id={chat_id} "
            f"activo={nuevo_estado} matched={result.matched_count} modified={result.modified_count}"
        )
        return {"success": True, "status": "toggled", "activo": nuevo_estado}

    except Exception as e:
        logger.exception(
            f"{LOG_PREFIX} toggle_user_reaction error user_id={user_id} chat_id={chat_id}: {_exception_summary(e)}"
        )
        print(f"Error toggle_user_reaction: {e}")
        return {"success": False, "status": "error", "error": str(e)}


async def get_user_reactions(chat_id: int = None) -> list:
    try:
        collection = get_collection()
        query = {}
        if chat_id:
            query["chat_id"] = chat_id
        reactions = list(collection.find(query, {"_id": 0}))
        logger.info(f"{LOG_PREFIX} get_user_reactions query={query} count={len(reactions)}")
        return reactions
    except Exception as e:
        logger.exception(f"{LOG_PREFIX} get_user_reactions error chat_id={chat_id}: {_exception_summary(e)}")
        print(f"Error get_user_reactions: {e}")
        return []


async def get_reaction(user_id: int, chat_id: int) -> tuple:
    try:
        logger.info(f"{LOG_PREFIX} get_reaction query user_id={user_id} chat_id={chat_id}")
        collection = get_collection()
        reaction = collection.find_one({"user_id": user_id, "chat_id": chat_id})
        if reaction:
            logger.info(
                f"{LOG_PREFIX} get_reaction found user_id={user_id} chat_id={chat_id} "
                f"activo={reaction.get('activo', False)} emojis={reaction.get('emojis', [])}"
            )
            return reaction.get("activo", False), reaction.get("emojis", [])
        logger.info(f"{LOG_PREFIX} get_reaction missing user_id={user_id} chat_id={chat_id}")
        return False, []
    except Exception as e:
        logger.exception(
            f"{LOG_PREFIX} get_reaction error user_id={user_id} chat_id={chat_id}: {_exception_summary(e)}"
        )
        print(f"Error get_reaction: {e}")
        return False, []


async def get_all_active_reactions(chat_id: int = None) -> dict:
    try:
        collection = get_collection()
        query = {"activo": True}
        if chat_id:
            query["chat_id"] = chat_id
        reactions = {}
        for r in collection.find(query):
            reactions[r["user_id"]] = r.get("emojis", [])
        logger.info(f"{LOG_PREFIX} get_all_active_reactions query={query} count={len(reactions)}")
        return reactions
    except Exception as e:
        logger.exception(f"{LOG_PREFIX} get_all_active_reactions error chat_id={chat_id}: {_exception_summary(e)}")
        print(f"Error get_all_active_reactions: {e}")
        return {}


async def remove_all_user_reactions(user_id: int, chat_id: int) -> bool:
    try:
        logger.info(f"{LOG_PREFIX} remove_all_user_reactions start user_id={user_id} chat_id={chat_id}")
        collection = get_collection()
        result = collection.delete_one({"user_id": user_id, "chat_id": chat_id})
        logger.info(
            f"{LOG_PREFIX} remove_all_user_reactions done user_id={user_id} chat_id={chat_id} "
            f"deleted={result.deleted_count}"
        )
        return result.deleted_count > 0
    except Exception as e:
        logger.exception(
            f"{LOG_PREFIX} remove_all_user_reactions error user_id={user_id} chat_id={chat_id}: {_exception_summary(e)}"
        )
        print(f"Error remove_all_user_reactions: {e}")
        return False


async def delete_inactive_reactions() -> int:
    try:
        collection = get_collection()
        result = collection.delete_many({"activo": False})
        logger.info(f"{LOG_PREFIX} delete_inactive_reactions deleted={result.deleted_count}")
        return result.deleted_count
    except Exception as e:
        logger.exception(f"{LOG_PREFIX} delete_inactive_reactions error: {_exception_summary(e)}")
        print(f"Error delete_inactive_reactions: {e}")
        return 0


# =============================================================================
# MANEJO DE REACCIONES (para integración con bot.py)
# =============================================================================

async def check_and_react(client, message):
    if not message.from_user or not message.chat:
        logger.info(f"{LOG_PREFIX} check_and_react skip missing_from_user_or_chat {_reaction_context(message)}")
        return False

    user_id = message.from_user.id
    chat_id = message.chat.id
    logger.info(f"{LOG_PREFIX} check_and_react start {_reaction_context(message)}")

    try:
        activo, emojis = await get_reaction(user_id, chat_id)
        logger.info(f"{LOG_PREFIX} check_and_react db_result user_id={user_id} chat_id={chat_id} activo={activo} emojis={emojis}")
    except Exception as e:
        logger.exception(f"{LOG_PREFIX} check_and_react db_error {_reaction_context(message)}: {_exception_summary(e)}")
        return False

    if activo and emojis:
        reaction_values = _normalize_reaction_values(emojis)
        logger.info(
            f"{LOG_PREFIX} check_and_react normalized user_id={user_id} chat_id={chat_id} "
            f"raw={emojis} normalized={reaction_values}"
        )
        if not reaction_values:
            logger.info(f"{LOG_PREFIX} check_and_react skip empty_normalized {_reaction_context(message)} raw={emojis}")
            return False

        try:
            logger.info(
                f"{LOG_PREFIX} check_and_react sending_multiple {_reaction_context(message)} "
                f"reactions={reaction_values}"
            )
            await message.react(reaction_values)
            logger.info(
                f"{LOG_PREFIX} check_and_react success_multiple {_reaction_context(message)} "
                f"reactions={reaction_values}"
            )
        except Exception as e:
            logger.exception(
                f"{LOG_PREFIX} check_and_react error_multiple {_reaction_context(message)} "
                f"reactions={reaction_values}: {_exception_summary(e)}"
            )

            if len(reaction_values) <= 1:
                logger.info(f"{LOG_PREFIX} check_and_react no_fallback single_reaction {_reaction_context(message)}")
                return False

            logger.info(f"{LOG_PREFIX} check_and_react fallback_individual start {_reaction_context(message)}")
            successful_reactions = []
            for emoji in reaction_values:
                try:
                    logger.info(f"{LOG_PREFIX} check_and_react sending_single {_reaction_context(message)} reaction={emoji!r}")
                    await message.react(emoji)
                    successful_reactions.append(emoji)
                    logger.info(f"{LOG_PREFIX} check_and_react success_single {_reaction_context(message)} reaction={emoji!r}")
                except Exception as single_error:
                    logger.exception(
                        f"{LOG_PREFIX} check_and_react error_single {_reaction_context(message)} "
                        f"reaction={emoji!r}: {_exception_summary(single_error)}"
                    )

            if len(successful_reactions) > 1:
                try:
                    logger.info(
                        f"{LOG_PREFIX} check_and_react retry_successful_multiple "
                        f"{_reaction_context(message)} reactions={successful_reactions}"
                    )
                    await message.react(successful_reactions)
                except Exception as retry_error:
                    logger.exception(
                        f"{LOG_PREFIX} check_and_react retry_successful_multiple_error "
                        f"{_reaction_context(message)} reactions={successful_reactions}: "
                        f"{_exception_summary(retry_error)}"
                    )

            success = bool(successful_reactions)
            logger.info(
                f"{LOG_PREFIX} check_and_react fallback_individual done "
                f"{_reaction_context(message)} success={success} successful={successful_reactions}"
            )
            return success

        return True

    logger.info(
        f"{LOG_PREFIX} check_and_react skip inactive_or_empty {_reaction_context(message)} "
        f"activo={activo} emojis={emojis}"
    )
    return False
