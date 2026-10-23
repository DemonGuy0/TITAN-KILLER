from pyrogram import Client, filters, raw
from pyrogram.types import Message
import asyncio
import re

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner
from plugins.fun.troll import (
    add_troll, del_troll, get_trolls, set_troll_status, is_troll_active, check_and_respond
)
from plugins.fun.reactions import (
    add_reaction, remove_reaction_emoji, remove_all_user_reactions,
    get_user_reactions, toggle_user_reaction, check_and_react
)
from plugins.fun.quotes import (
    publish_quote, toggle_daily_quotes as toggle_quotes_module, get_quote_status
)

logger = get_logger(__name__)
REACTION_LOG_PREFIX = "[reactions.commands]"
REACTION_CONFIRMATION_TTL = 1
REACTION_LIST_TTL = 10
_AVAILABLE_STANDARD_REACTIONS = None
REACTION_VARIATION_SELECTORS = str.maketrans("", "", "\ufe0e\ufe0f")


def _is_custom_emoji_entity(entity) -> bool:
    entity_type = str(getattr(entity, "type", ""))
    return "CUSTOM_EMOJI" in entity_type or "custom_emoji" in entity_type.lower()


def _escape_reaction_text(value) -> str:
    text = str(value or "")
    return (
        text.replace("\\", "\\\\")
        .replace("`", "'")
        .replace("*", "\\*")
        .replace("_", "\\_")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


async def _format_reaction_user(client: Client, user_id: int) -> str:
    try:
        user = await client.get_users(user_id)
        name = " ".join(filter(None, [getattr(user, "first_name", None), getattr(user, "last_name", None)]))
        name = _escape_reaction_text(name or getattr(user, "username", None) or user_id)
        username = getattr(user, "username", None)
        username_text = f"@{username}" if username else "sin @"
        return f"{name} ({_escape_reaction_text(username_text)}) `{user_id}`"
    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} user_lookup_failed user_id={user_id}: {type(e).__name__}: {e}")
        return f"Usuario no disponible (sin @) `{user_id}`"


def _extract_reaction_args(message: Message) -> list[str]:
    text = message.text or ""
    match = re.match(r"^\S+\s*(.*)$", text, flags=re.S)
    raw_args = match.group(1).strip() if match else ""

    if not raw_args:
        return []

    args_start = text.find(raw_args)
    custom_entities = []

    for entity in message.entities or []:
        if not _is_custom_emoji_entity(entity):
            continue

        custom_emoji_id = getattr(entity, "custom_emoji_id", None)
        if not custom_emoji_id:
            continue

        offset = getattr(entity, "offset", 0)
        length = getattr(entity, "length", 1)
        custom_entities.append({
            "start": offset,
            "end": offset + length,
            "value": str(custom_emoji_id),
        })

    args = []
    for token in re.finditer(r"\S+", raw_args):
        token_start = args_start + token.start()
        token_end = args_start + token.end()
        token_custom_ids = [
            entity["value"]
            for entity in custom_entities
            if entity["start"] < token_end and entity["end"] > token_start
        ]

        if token_custom_ids:
            args.extend(token_custom_ids)
        else:
            args.append(token.group(0))

    unique_args = []
    for arg in args:
        if arg not in unique_args:
            unique_args.append(arg)

    logger.info(
        f"{REACTION_LOG_PREFIX} extracted_args raw_args={raw_args!r} "
        f"custom_entities={custom_entities} args={unique_args}"
    )
    return unique_args


def _is_custom_reaction_value(value: str) -> bool:
    return value.isdigit()


def _reaction_match_key(value: str) -> str:
    return value.translate(REACTION_VARIATION_SELECTORS)


async def _get_available_standard_reactions(client: Client) -> set[str]:
    global _AVAILABLE_STANDARD_REACTIONS

    if _AVAILABLE_STANDARD_REACTIONS is not None:
        return _AVAILABLE_STANDARD_REACTIONS

    result = await client.invoke(raw.functions.messages.GetAvailableReactions(hash=0))
    reactions = getattr(result, "reactions", []) or []
    _AVAILABLE_STANDARD_REACTIONS = {
        reaction.reaction
        for reaction in reactions
        if getattr(reaction, "reaction", None) and not getattr(reaction, "inactive", False)
    }

    logger.info(
        f"{REACTION_LOG_PREFIX} available_standard_reactions loaded "
        f"count={len(_AVAILABLE_STANDARD_REACTIONS)} reactions={sorted(_AVAILABLE_STANDARD_REACTIONS)}"
    )
    return _AVAILABLE_STANDARD_REACTIONS


async def _normalize_reaction_args(client: Client, args: list[str]) -> list[str]:
    try:
        standard_catalog = await _get_available_standard_reactions(client)
    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} reaction normalization skipped: {type(e).__name__}: {e}")
        return args

    normalized_args = []
    standard_by_key = {_reaction_match_key(reaction): reaction for reaction in standard_catalog}

    for value in args:
        if _is_custom_reaction_value(value):
            normalized_args.append(value)
            continue

        reaction_key = _reaction_match_key(value)
        catalog_value = standard_by_key.get(reaction_key)
        if not catalog_value:
            logger.info(f"{REACTION_LOG_PREFIX} standard_reaction_not_in_catalog raw={value!r}; saving raw")
            normalized_args.append(value)
            continue

        if value != catalog_value:
            logger.info(
                f"{REACTION_LOG_PREFIX} normalized_standard_reaction "
                f"raw={value!r} normalized={catalog_value!r}"
            )

        normalized_args.append(catalog_value)

    unique_normalized_args = []
    for value in normalized_args:
        if value not in unique_normalized_args:
            unique_normalized_args.append(value)

    logger.info(
        f"{REACTION_LOG_PREFIX} normalize_reaction_args args={args} normalized={unique_normalized_args}"
    )
    return unique_normalized_args


async def troll_add(client: Client, message: Message):
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        # Eliminar el mensaje del comando inmediatamente
        await message.delete()
        
        # Verificar que se esté respondiendo a un mensaje
        if not message.reply_to_message or not message.reply_to_message.from_user:
            msg = await message.reply(f"{get_emoji('error')} Debes responder a un mensaje para agregar un troll a ese usuario.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Obtener el texto del troll (todo después del comando)
        if len(message.command) < 2:
            msg = await message.reply(f"{get_emoji('joker')} Uso: Responde a un mensaje y usa `-trolladd <texto del troll>`")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        texto = " ".join(message.command[1:])
        
        # Obtener user_id del usuario respondido y chat_id del chat actual
        user_id = message.reply_to_message.from_user.id
        chat_id = message.chat.id
        
        # Llamar a add_troll con los 3 argumentos correctos
        await add_troll(user_id, chat_id, texto)
        
        # Enviar mensaje de confirmación y eliminarlo después de 10 segundos
        msg = await message.reply(f"{get_emoji('check')} Troll agregado al usuario")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def troll_del(client: Client, message: Message):
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        # Verificar si se quiere eliminar todos los trolls
        if len(message.command) >= 2 and message.command[1].lower() == "all":
            # Eliminar todos los trolls de la base de datos
            from plugins.fun.troll import get_collection
            collection = get_collection()
            result = collection.delete_many({})
            
            msg = await message.reply(f"{get_emoji('check')} {result.deleted_count} trolls eliminados de la base de datos")
            await asyncio.sleep(10)
            await msg.delete()
            await message.delete()
            return
        
        # Verificar si se está respondiendo a un mensaje (eliminar troll de usuario específico)
        if message.reply_to_message and message.reply_to_message.from_user:
            user_id = message.reply_to_message.from_user.id
            chat_id = message.chat.id
            
            result = await del_troll(user_id, chat_id)
            
            await message.delete()
            
            if result:
                msg = await message.reply(f"{get_emoji('check')} Troll del usuario eliminado")
            else:
                msg = await message.reply(f"{get_emoji('error')} No se encontró troll para este usuario")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Si no es "all" ni se respondió a un mensaje, mostrar uso
        msg = await message.reply(f"{get_emoji('joker')} Uso: `-trolldel all` para eliminar todos, o responde a un mensaje para eliminar el troll de ese usuario")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        logger.error(f"Error en troll_del: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
        await message.delete()


async def troll_list(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        trolls = get_trolls()
        
        if not trolls:
            msg = await message.reply(f"{get_emoji('joker')} No hay trolls configurados")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        text = f"**{get_emoji('joker')} Trolls**\n\n"
        
        for troll in trolls[:20]:
            text += f"- `{troll['palabra']}`: {troll['respuesta'][:50]}\n"
        
        msg = await message.reply(text)
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def troll_toggle(client: Client, message: Message):
    logger.info(f"[troll_toggle] Comando recibido de user_id={message.from_user.id}")
    
    if not is_owner(message.from_user.id, OWNER_ID):
        logger.warning(f"[troll_toggle] Usuario no autorizado: {message.from_user.id}")
        return
    
    try:
        logger.info(f"[troll_toggle] Usuario autorizado, verificando reply_to_message")
        
        # Verificar que se esté respondiendo a un mensaje
        if not message.reply_to_message or not message.reply_to_message.from_user:
            logger.warning(f"[troll_toggle] No se está respondiendo a un mensaje válido")
            msg = await message.reply(f"{get_emoji('error')} Debes responder a un mensaje para desactivar el troll de ese usuario.")
            await asyncio.sleep(10)
            await msg.delete()
            await message.delete()
            return
        
        # Obtener user_id del usuario respondido y chat_id del chat actual
        user_id = message.reply_to_message.from_user.id
        chat_id = message.chat.id
        
        logger.info(f"[troll_toggle] Desactivando troll para user_id={user_id}, chat_id={chat_id}")
        
        # Desactivar el troll
        result = await set_troll_status(user_id, chat_id, False)
        
        logger.info(f"[troll_toggle] Resultado de set_troll_status: {result}")
        
        # Eliminar el mensaje del comando
        await message.delete()
        
        # Enviar mensaje de confirmación y eliminarlo después de 10 segundos
        if result:
            msg = await message.reply(f"{get_emoji('check')} Troll del usuario desactivado")
        else:
            msg = await message.reply(f"{get_emoji('error')} No se pudo desactivar el troll")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        logger.error(f"Error en troll_toggle: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
        await message.delete()


async def responder_trolls(client: Client, message: Message):
    if not message.text:
        return
    
    try:
        # check_and_respond ya envía la respuesta, solo necesitamos llamarla
        await check_and_respond(client, message)
            
    except Exception as e:
        logger.error(f"Error en responder_trolls: {e}")


async def reaccion_add(client: Client, message: Message):
    logger.info(
        f"{REACTION_LOG_PREFIX} -reac received chat_id={message.chat.id if message.chat else None} "
        f"from_user={message.from_user.id if message.from_user else None} "
        f"reply_user={message.reply_to_message.from_user.id if message.reply_to_message and message.reply_to_message.from_user else None} "
        f"command={getattr(message, 'command', None)}"
    )
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        logger.warning(f"{REACTION_LOG_PREFIX} -reac unauthorized from_user={message.from_user.id if message.from_user else None}")
        return

    try:
        if not message.reply_to_message or not message.reply_to_message.from_user:
            logger.info(f"{REACTION_LOG_PREFIX} -reac invalid missing_reply chat_id={message.chat.id if message.chat else None}")
            msg = await message.reply(f"{get_emoji('error')} Responde a un mensaje del usuario al que quieres agregar la reacción.\nUso: `-reac 😊`")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        target_user = message.reply_to_message.from_user
        user_id = target_user.id
        chat_id = message.chat.id

        emojis = _extract_reaction_args(message)
        logger.info(f"{REACTION_LOG_PREFIX} -reac target user_id={user_id} chat_id={chat_id} emojis={emojis}")

        if not emojis:
            logger.info(f"{REACTION_LOG_PREFIX} -reac invalid no_emojis user_id={user_id} chat_id={chat_id}")
            msg = await message.reply(f"{get_emoji('joker')} Uso: `-reac 😊` o `-reac 😊 😂 😅`\nResponde al mensaje de un usuario.")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        if len(emojis) > 3:
            logger.info(f"{REACTION_LOG_PREFIX} -reac invalid too_many user_id={user_id} chat_id={chat_id} emojis={emojis}")
            msg = await message.reply(f"{get_emoji('error')} Máximo 3 emojis por usuario (tienes premium).")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        emojis = await _normalize_reaction_args(client, emojis)
        logger.info(f"{REACTION_LOG_PREFIX} -reac normalized user_id={user_id} chat_id={chat_id} emojis={emojis}")

        already_emojis = []
        added_emojis = []
        maxed = False

        for emoji in emojis:
            result = await add_reaction(user_id, chat_id, emoji)
            logger.info(
                f"{REACTION_LOG_PREFIX} -reac add_result user_id={user_id} chat_id={chat_id} "
                f"emoji={emoji!r} result={result}"
            )
            if result["success"]:
                if result["status"] in ("added", "created"):
                    added_emojis.append(emoji)
                elif result["status"] == "exists":
                    already_emojis.append(emoji)
            elif result["status"] == "limit":
                maxed = True
                already_emojis = result["emojis"]
                break
            else:
                msg = await message.reply(f"{get_emoji('error')} Error: {result.get('error', 'desconocido')}")
                await asyncio.sleep(REACTION_CONFIRMATION_TTL)
                await msg.delete()
                return

        response_parts = []
        if added_emojis:
            response_parts.append(f"Agregados: {' '.join(added_emojis)}")
        if already_emojis:
            response_parts.append(f"Ya existían: {' '.join(already_emojis)}")
        if maxed:
            response_parts.append("Límite de 3 alcanzado")

        username = target_user.username or target_user.first_name
        logger.info(
            f"{REACTION_LOG_PREFIX} -reac done user_id={user_id} chat_id={chat_id} "
            f"added={added_emojis} existing={already_emojis} maxed={maxed}"
        )
        msg = await message.reply(
            f"{get_emoji('check')} Reacciones para **{username}**:\n" + "\n".join(response_parts)
        )
        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()

    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} -reac error: {type(e).__name__}: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()


async def reaccion_del(client: Client, message: Message):
    logger.info(
        f"{REACTION_LOG_PREFIX} -reacdel received chat_id={message.chat.id if message.chat else None} "
        f"from_user={message.from_user.id if message.from_user else None} "
        f"reply_user={message.reply_to_message.from_user.id if message.reply_to_message and message.reply_to_message.from_user else None} "
        f"text={message.text!r}"
    )
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        logger.warning(f"{REACTION_LOG_PREFIX} -reacdel unauthorized from_user={message.from_user.id if message.from_user else None}")
        return

    try:
        if not message.reply_to_message or not message.reply_to_message.from_user:
            logger.info(f"{REACTION_LOG_PREFIX} -reacdel invalid missing_reply chat_id={message.chat.id if message.chat else None}")
            msg = await message.reply(f"{get_emoji('error')} Responde a un mensaje del usuario.\nUso: `-reacdel` (elimina todas) o `-reacdel 😊` (elimina emoji específico)")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        target_user = message.reply_to_message.from_user
        user_id = target_user.id
        chat_id = message.chat.id

        reaction_args = _extract_reaction_args(message)
        emoji_raw = reaction_args[0] if reaction_args else ""
        logger.info(
            f"{REACTION_LOG_PREFIX} -reacdel parsed_args user_id={user_id} "
            f"chat_id={chat_id} args={reaction_args} emoji_raw={emoji_raw!r}"
        )

        if emoji_raw and emoji_raw.lower() != "all":
            result = await remove_reaction_emoji(user_id, chat_id, emoji_raw)
            logger.info(
                f"{REACTION_LOG_PREFIX} -reacdel emoji_result user_id={user_id} chat_id={chat_id} "
                f"emoji={emoji_raw!r} result={result}"
            )
            if result["success"]:
                username = target_user.username or target_user.first_name
                remaining = " ".join(str(emoji) for emoji in result["emojis"]) if result["emojis"] else "ninguno"
                msg = await message.reply(f"{get_emoji('check')} Emoji eliminado de **{username}**\nQuedan: {remaining}")
            else:
                msg = await message.reply(f"{get_emoji('error')} {result['status']}")
        else:
            removed = await remove_all_user_reactions(user_id, chat_id)
            logger.info(
                f"{REACTION_LOG_PREFIX} -reacdel all_result user_id={user_id} chat_id={chat_id} removed={removed}"
            )
            if removed:
                username = target_user.username or target_user.first_name
                msg = await message.reply(f"{get_emoji('check')} Reacciones eliminadas de **{username}**")
            else:
                msg = await message.reply(f"{get_emoji('error')} No había reacciones para este usuario")

        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()

    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} -reacdel error: {type(e).__name__}: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()


async def reaccion_list(client: Client, message: Message):
    logger.info(
        f"{REACTION_LOG_PREFIX} -reaclist received chat_id={message.chat.id if message.chat else None} "
        f"from_user={message.from_user.id if message.from_user else None}"
    )
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        logger.warning(f"{REACTION_LOG_PREFIX} -reaclist unauthorized from_user={message.from_user.id if message.from_user else None}")
        return

    try:
        reactions = await get_user_reactions()
        logger.info(f"{REACTION_LOG_PREFIX} -reaclist result count={len(reactions)}")

        if not reactions:
            msg = await message.reply(f"{get_emoji('joker')} No hay reacciones configuradas")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        text = f"**{get_emoji('joker')} Reacciones por Usuario**\n\n"

        for rx in reactions[:20]:
            user_id = rx.get("user_id")
            chat_id = rx.get("chat_id")
            emojis = rx.get("emojis", [])
            activo = rx.get("activo", False)
            estado = "✅" if activo else "❌"
            user_label = await _format_reaction_user(client, user_id)
            chat_label = "este chat" if chat_id == message.chat.id else f"chat `{chat_id}`"
            text += f"{estado} {user_label} | {chat_label}: {' '.join(str(emoji) for emoji in emojis)}\n"

        msg = await message.reply(text)
        await asyncio.sleep(REACTION_LIST_TTL)
        await msg.delete()

    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} -reaclist error: {type(e).__name__}: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()


async def reaccion_toggle(client: Client, message: Message):
    logger.info(
        f"{REACTION_LOG_PREFIX} -reactoggle received chat_id={message.chat.id if message.chat else None} "
        f"from_user={message.from_user.id if message.from_user else None} "
        f"reply_user={message.reply_to_message.from_user.id if message.reply_to_message and message.reply_to_message.from_user else None}"
    )
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        logger.warning(f"{REACTION_LOG_PREFIX} -reactoggle unauthorized from_user={message.from_user.id if message.from_user else None}")
        return

    try:
        if not message.reply_to_message or not message.reply_to_message.from_user:
            logger.info(f"{REACTION_LOG_PREFIX} -reactoggle invalid missing_reply chat_id={message.chat.id if message.chat else None}")
            msg = await message.reply(f"{get_emoji('error')} Responde a un mensaje del usuario para activar/desactivar sus reacciones.")
            await asyncio.sleep(REACTION_CONFIRMATION_TTL)
            await msg.delete()
            return

        target_user = message.reply_to_message.from_user
        user_id = target_user.id
        chat_id = message.chat.id

        result = await toggle_user_reaction(user_id, chat_id)
        logger.info(f"{REACTION_LOG_PREFIX} -reactoggle result user_id={user_id} chat_id={chat_id} result={result}")

        if result["success"]:
            estado = "activadas" if result["activo"] else "desactivadas"
            username = target_user.username or target_user.first_name
            msg = await message.reply(f"{get_emoji('check')} Reacciones de **{username}**: {estado}")
        else:
            msg = await message.reply(f"{get_emoji('error')} No hay reacciones configuradas para este usuario")

        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()

    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} -reactoggle error: {type(e).__name__}: {e}")
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(REACTION_CONFIRMATION_TTL)
        await msg.delete()
        await message.delete()


async def responder_reacciones(client: Client, message: Message):
    try:
        content_preview = (message.text or message.caption or "").replace("\n", "\\n")[:80]
        logger.info(
            f"{REACTION_LOG_PREFIX} responder_reacciones received "
            f"chat_id={message.chat.id if message.chat else None} "
            f"from_user={message.from_user.id if message.from_user else None} "
            f"msg_id={message.id} content={content_preview!r}"
        )
        reacted = await check_and_react(client, message)
        logger.info(
            f"{REACTION_LOG_PREFIX} responder_reacciones done "
            f"chat_id={message.chat.id if message.chat else None} "
            f"from_user={message.from_user.id if message.from_user else None} "
            f"msg_id={message.id} reacted={reacted}"
        )
    except Exception as e:
        logger.exception(f"{REACTION_LOG_PREFIX} responder_reacciones error: {type(e).__name__}: {e}")


async def send_quote(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        await publish_quote(client)
        
        msg = await message.reply(f"{get_emoji('check')} Cita publicada!")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def toggle_daily_quotes(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        result = toggle_quotes_module()
        
        estado = "activadas" if result else "desactivadas"
        
        msg = await message.reply(f"{get_emoji('check')} Citas diarias **{estado}**")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = [
    "troll_add", "troll_del", "troll_list", "troll_toggle", "responder_trolls",
    "reaccion_add", "reaccion_del", "reaccion_list", "reaccion_toggle", "responder_reacciones",
    "send_quote", "toggle_daily_quotes"
]
