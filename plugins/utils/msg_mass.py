from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio
import datetime

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner

logger = get_logger(__name__)

_active_mass: dict[int, tuple] = {}
DB_NAME = "TITAN"
COLLECTION_NAME = "msgmass"

_client = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is None:
        from pymongo import MongoClient
        from utils.config import MONGO_URI
        _client = MongoClient(MONGO_URI)
        _db = _client[DB_NAME]
        _collection = _db[COLLECTION_NAME]
        try:
            _collection.create_index("chat_id", unique=True)
        except Exception as e:
            print(f"[msgmass] Error creando índice: {e}")
    return _collection


def init_db():
    try:
        _get_collection()
        print("✅ MongoDB MsgMass conectado correctamente")
        return True
    except Exception as e:
        print(f"❌ Error conectando a MongoDB MsgMass: {e}")
        return False


def _save_state(chat_id: int, cantidad: int, sleep_time: float, enviados: int):
    try:
        col = _get_collection()
        col.update_one(
            {"chat_id": chat_id},
            {"$set": {
                "chat_id": chat_id,
                "cantidad": cantidad,
                "sleep_time": sleep_time,
                "enviados": enviados,
                "activo": True,
                "updated_at": datetime.datetime.utcnow()
            }},
            upsert=True
        )
    except Exception as e:
        logger.error(f"[msgmass] Error guardando estado en BD: {e}")


def _remove_state(chat_id: int):
    try:
        col = _get_collection()
        col.delete_one({"chat_id": chat_id})
    except Exception as e:
        logger.error(f"[msgmass] Error eliminando estado en BD: {e}")


async def msg_mass(client: Client, message: Message) -> None:
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        return

    chat_id = message.chat.id

    if chat_id in _active_mass and not _active_mass[chat_id][0].done():
        msg = await message.reply(
            f"{get_emoji('error')} Ya hay un MsgMass en ejecución en este chat. Usa `-msgcancel` para cancelarlo."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return

    if len(message.command) < 3:
        msg = await message.reply(
            f"{get_emoji('error')} Uso: `-msgmass <cantidad> <sleep>`\n"
            f"Ejemplo: `-msgmass 10 2` (envía mensajes del 1 al 10 cada 2 segundos)"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return

    try:
        cantidad = int(message.command[1])
        sleep_time = float(message.command[2])
    except ValueError:
        msg = await message.reply(
            f"{get_emoji('error')} Cantidad y sleep deben ser números.\n"
            f"Ejemplo: `-msgmass 10 2`"
        )
        await asyncio.sleep(10)
        await msg.delete()
        return

    if cantidad < 1:
        msg = await message.reply(
            f"{get_emoji('error')} La cantidad debe ser mayor a 0."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return

    if sleep_time < 0.5:
        msg = await message.reply(
            f"{get_emoji('error')} El sleep mínimo es 0.5 segundos."
        )
        await asyncio.sleep(10)
        await msg.delete()
        return

    cancel_event = asyncio.Event()

    start_msg = await message.reply(
        f"![📢](tg://emoji?id=5258474669769497337) **MsgMass Iniciado**\n"
        f"![📊](tg://emoji?id=5258043150110301407) Cantidad: `{cantidad}`\n"
        f"![⏱️](tg://emoji?id=5258258882022612173) Sleep: `{sleep_time}s`\n\n"
        f"Enviando mensajes del 1 al {cantidad}..."
    )

    await asyncio.sleep(3)
    await start_msg.delete()

    _save_state(chat_id, cantidad, sleep_time, 0)

    logger.info(
        f"[msgmass] Iniciado chat={chat_id} owner={message.from_user.id}: cantidad={cantidad}, sleep={sleep_time}s"
    )

    async def _run():
        sent = 0
        for i in range(1, cantidad + 1):
            if cancel_event.is_set():
                break
            try:
                await message.reply(f"{i}")
                sent = i
                _save_state(chat_id, cantidad, sleep_time, sent)
                await asyncio.sleep(sleep_time)
            except Exception as e:
                logger.error(f"[msgmass] Error enviando mensaje {i} en chat={chat_id}: {e}")
                await asyncio.sleep(1)

        _active_mass.pop(chat_id, None)
        _remove_state(chat_id)

        if cancel_event.is_set():
            await message.reply(
                f"{get_emoji('cross')} **MsgMass Cancelado**\n"
                f"Se enviaron {sent}/{cantidad} mensajes."
            )
            logger.info(f"[msgmass] Cancelado chat={chat_id}. Enviados: {sent}/{cantidad}")
        else:
            done_msg = await message.reply(
                f"{get_emoji('check')} **MsgMass Completado**\n"
                f"Se enviaron {cantidad} mensajes."
            )
            await asyncio.sleep(1)
            await done_msg.delete()
            logger.info(f"[msgmass] Completado chat={chat_id}: {cantidad} mensajes enviados")

    task = asyncio.create_task(_run())
    _active_mass[chat_id] = (task, cancel_event)


async def msg_cancel(client: Client, message: Message) -> None:
    await message.delete()

    if not is_owner(message.from_user.id, OWNER_ID):
        return

    chat_id = message.chat.id

    if chat_id in _active_mass and not _active_mass[chat_id][0].done():
        _active_mass[chat_id][1].set()
        msg = await message.reply(
            f"{get_emoji('check')} Cancelando MsgMass en este chat..."
        )
        await asyncio.sleep(10)
        await msg.delete()
    else:
        msg = await message.reply(
            f"{get_emoji('info')} No hay ningún MsgMass en ejecución en este chat."
        )
        await asyncio.sleep(10)
        await msg.delete()


async def resume_pending_msgmass(client: Client):
    try:
        col = _get_collection()
        pending = list(col.find({"activo": True}))
    except Exception as e:
        logger.error(f"[msgmass] Error consultando pendientes en BD: {e}")
        return

    if not pending:
        return

    restored = 0
    for doc in pending:
        chat_id = doc.get("chat_id")
        cantidad = doc.get("cantidad")
        sleep_time = doc.get("sleep_time")
        enviados = doc.get("enviados", 0)

        if chat_id is None or cantidad is None or sleep_time is None:
            continue

        if chat_id in _active_mass and not _active_mass[chat_id][0].done():
            continue

        try:
            start_msg = await client.send_message(
                chat_id,
                f"![🔄](tg://emoji?id=5258043150110301407) **MsgMass Reanudado**\n"
                f"![📊](tg://emoji?id=5258043150110301407) Cantidad: `{cantidad}`\n"
                f"![⏱️](tg://emoji?id=5258258882022612173) Sleep: `{sleep_time}s`\n"
                f"![✅](tg://emoji?id=5260726538302660868) Progreso anterior: `{enviados}/{cantidad}`\n\n"
                f"Continuando desde {enviados + 1}..."
            )
            await asyncio.sleep(3)
            await start_msg.delete()
        except Exception as e:
            logger.error(f"[msgmass] Error enviando mensaje de reanudación en chat={chat_id}: {e}")
            _remove_state(chat_id)
            continue

        cancel_event = asyncio.Event()

        async def _run(_chat_id=chat_id, _cantidad=cantidad, _sleep_time=sleep_time, _enviados=enviados):
            sent = _enviados
            try:
                for i in range(_enviados + 1, _cantidad + 1):
                    if cancel_event.is_set():
                        break
                    try:
                        await client.send_message(_chat_id, f"{i}")
                        sent = i
                        _save_state(_chat_id, _cantidad, _sleep_time, sent)
                        await asyncio.sleep(_sleep_time)
                    except Exception as e:
                        logger.error(f"[msgmass] Error reanudando mensaje {i} en chat={_chat_id}: {e}")
                        await asyncio.sleep(1)
            finally:
                _active_mass.pop(_chat_id, None)
                _remove_state(_chat_id)

                if cancel_event.is_set():
                    try:
                        await client.send_message(
                            _chat_id,
                            f"{get_emoji('cross')} **MsgMass Cancelado**\n"
                            f"Se enviaron {sent}/{_cantidad} mensajes."
                        )
                    except Exception:
                        pass
                    logger.info(f"[msgmass] Reanudación cancelada chat={_chat_id}. Enviados: {sent}/{_cantidad}")
                else:
                    try:
                        done_msg = await client.send_message(
                            _chat_id,
                            f"{get_emoji('check')} **MsgMass Completado**\n"
                            f"Se enviaron {_cantidad} mensajes."
                        )
                        await asyncio.sleep(1)
                        await done_msg.delete()
                    except Exception:
                        pass
                    logger.info(f"[msgmass] Reanudación completada chat={_chat_id}: {_cantidad} mensajes enviados")

        task = asyncio.create_task(_run())
        _active_mass[chat_id] = (task, cancel_event)
        restored += 1

    logger.info(f"[msgmass] Reanudados {restored} msgmass pendientes desde BD")
