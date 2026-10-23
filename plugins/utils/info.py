from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID, TARGET_CHANNEL
from utils.constants import get_emoji
from utils.logging import get_logger
from utils.validators import is_owner
from pyrogram.enums import ParseMode

logger = get_logger(__name__)


async def userinfo(client: Client, message: Message):
    await message.delete()
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    dc_id = {
        1: "Miami FL | USA",
        2: "Amsterdam | NL",
        3: "Miami FL | USA",
        4: "Amsterdam | NL",
        5: "Singapore | SG"
    }
    
    msg = await message.reply(f"{get_emoji('processing')} Esperando información...")
    
    if message.reply_to_message:
        user = message.reply_to_message.from_user.id
    elif len(message.command) > 1:
        user = message.command[1]
    else:
        user = message.from_user.id
    
    try:
        ui = await client.get_users(user)
    except Exception as ex:
        return await msg.edit(f"{get_emoji('error')} Error\nEX:\n`{ex}`")
    
    dcid = f"{ui.dc_id} | {dc_id[ui.dc_id]}" if ui.dc_id else "Unknown"
    
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    button = InlineKeyboardButton(text="GOOGLE", url=f"https://www.google.com/")
    keyboard = InlineKeyboardMarkup([[button]])
    
    ui_text = [
        f"{get_emoji('joker')} User {ui.mention}\n",
        f"┠ Firstname : {ui.first_name}\n",
        f"┠ Lastname : {ui.last_name}\n" if ui.last_name else "",
        f"┠ Username : @{ui.username}\n" if ui.username else "",
        f"┠ ID: `{ui.id}`\n",
        f"┠ DCID: {dcid}\n",
        f"┠ Premium: {'Si' if ui.is_premium else 'No'}\n",
        f"┠ Status: {(str(ui.status)).split('.')[-1]}\n",
        f"┠ Bot: {'Si' if ui.is_bot else 'No'}\n",
        f"┠ Scam: {'Si' if ui.is_scam else 'No'}\n",
        f"┠ Contacto: {'Si' if ui.is_contact else 'No'}\n",
        f"┠ Verificado: {'Si' if ui.is_verified else 'No'}\n",
        f"┖ Chats en Común: {len(await ui.get_common_chats())}",
    ]
    
    pic = ui.photo.big_file_id if ui.photo else None
    
    if pic is not None:
        await msg.delete()
        photo = await client.download_media(pic)
        await message.reply_photo(
            photo=photo,
            caption="".join(ui_text),
            #reply_markup=keyboard,
        )
        if os.path.exists(photo):
            os.remove(photo)
    else:
        await msg.edit("".join(ui_text), reply_markup=keyboard)


async def get_chat_info(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        chat = None
        if message.reply_to_message:
            chat = message.reply_to_message.chat
        elif len(message.command) > 1:
            chat_id = int(message.command[1])
            chat = await client.get_chat(chat_id)
        else:
            chat = message.chat
        
        if not chat:
            msg = await message.reply(f"{get_emoji('error')} Chat no encontrado")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        members_count = await client.get_chat_members_count(chat.id)
        
        text = f"""**{get_emoji('joker')} Chat Info**

**ID:** `{chat.id}`
**Título:** {chat.title}
**Tipo:** {chat.type}
**Username:** @{chat.username}
**Miembros:** {members_count}
"""
        
        msg = await message.reply(text, parse_mode=ParseMode.MARKDOWN)
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('error')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def save_handler(client: Client, message: Message):
    await message.delete()
    
    if not message.from_user.id in OWNER_ID:
        return
    
    try:
        if len(message.command) < 4:
            msg = await message.reply(
                f"{get_emoji('cross')} Uso: `-save` **id_canal_origen** **id_mensaje_inicial** **cantidad** [**id_canal_destino**] [**topic_id**] [**media**]\n\n"
                f"**Ejemplo:** `-save -1002340570971 1 500` (envía a TARGET_CHANNEL)\n"
                f"**Ejemplo:** `-save -1002340570971 1 500 -1002340570972` (envía a canal específico)\n"
                f"**Ejemplo:** `-save -1002340570971 1 500 -1002340570972 media` (solo mensajes con media)\n"
                "Usa `media` al final para solo reenviar mensajes con contenido multimedia."
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        media_only = False
        if "media" in message.command:
            media_only = True
        
        try:
            source_channel = int(message.command[1])
            start_id = int(message.command[2])
            count = int(message.command[3])
            
            if len(message.command) > 4:
                potential_dest = message.command[4]
                if potential_dest.lstrip('-').isdigit():
                    destination_channel = int(potential_dest)
                else:
                    destination_channel = TARGET_CHANNEL
            else:
                destination_channel = TARGET_CHANNEL
        except Exception as e:
            msg = await message.reply(f"{get_emoji('cross')} Error: {e}")
            await asyncio.sleep(10)
            await msg.delete()
            return

        topic_id = None 
        if len(message.command) > 5:
            potential_topic = message.command[5]
            if potential_topic != "media" and potential_topic.lstrip('-').isdigit():
                try:
                    topic_id = int(potential_topic)
                except ValueError:
                    msg = await message.reply(f"{get_emoji('cross')} El ID del tema debe ser un número entero.")
                    await asyncio.sleep(10)
                    await msg.delete()
                    return

        pauses_needed = (count // 100)
        estimated_total_seconds = (count * 5) + (pauses_needed * 5)
        
        def format_time_remaining(seconds):
            hours = int(seconds // 3600)
            mins = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            if hours > 0:
                return f"{hours}h:{mins:02d}m:{secs:02d}s"
            elif mins > 0:
                return f"{mins}m:{secs:02d}s"
            return f"{secs}s"

        filter_text = " (solo media)" if media_only else ""
        time_estimate_text = f"Tiempo estimado: ~{format_time_remaining(estimated_total_seconds)}"
        if destination_channel == source_channel:
            status_text = f"{get_emoji('processing')} Reenviando `{count}` mensajes desde `{source_channel}`{filter_text}...\n"
        else:
            status_text = f"{get_emoji('processing')} Reenviando `{count}` mensajes desde `{source_channel}` a `{destination_channel}`{filter_text}...\n"
        status_text += f"{get_emoji('timer')} {time_estimate_text}"
        if topic_id:
            status_text += f"\n{get_emoji('topic')} Topic ID: `{topic_id}`"
        status_msg = await message.reply(status_text)

        success_count = 0
        error_count = 0
        skipped_count = 0
        total_messages = count
        start_time = datetime.datetime.now()

        for current_message_id in range(start_id, start_id + count):
            try:
                if success_count > 0 and success_count % 100 == 0:
                    await status_msg.edit(f"{get_emoji('timer')} Pausa de 5 segundos para evitar flood después de {success_count} mensajes...")
                    await asyncio.sleep(5)
                    progress = (success_count / total_messages) * 100
                    elapsed = (datetime.datetime.now() - start_time).total_seconds()
                    if success_count > 0:
                        time_per_msg = elapsed / success_count
                        remaining_msgs = total_messages - success_count
                        time_remaining = time_per_msg * remaining_msgs
                        time_text = format_time_remaining(int(time_remaining))
                    else:
                        time_text = "calculando..."
                    await status_msg.edit(
                        f"{get_emoji('processing')} Reenviando...\n"
                        f"Progreso: [{get_emoji('bar_filled') * int(progress / 5)}{get_emoji('bar_empty') * (20 - int(progress / 5))}] {progress:.1f}%\n"
                        f"{get_emoji('check')} Éxitos: {success_count} | {get_emoji('cross')} Errores: {error_count} | {get_emoji('skip')} Saltados: {skipped_count}\n"
                        f"{get_emoji('timer')} Tiempo restante estimado: {time_text}"
                    )

                if media_only:
                    try:
                        msg = await client.get_messages(source_channel, current_message_id)
                        if not msg.media:
                            skipped_count += 1
                            continue
                    except:
                        skipped_count += 1
                        continue

                await client.forward_messages(
                    destination_channel,
                    source_channel,
                    current_message_id,
                    topic_id=topic_id
                )
                success_count += 1

            except Exception as e:
                error_count += 1
                continue

        end_time = datetime.datetime.now()
        total_time = (end_time - start_time).total_seconds()
        time_text = format_time_remaining(int(total_time))

        final_text = (
            f"{get_emoji('check')} **Reenvío completado**\n\n"
            f"**Estadísticas:**\n"
            f"{get_emoji('check')} Éxitos: `{success_count}`\n"
            f"{get_emoji('cross')} Errores: `{error_count}`\n"
            f"{get_emoji('skip')} Saltados: `{skipped_count}`\n"
            f"{get_emoji('time')} Tiempo total: `{time_text}`"
        )

        await status_msg.edit(final_text)
        await asyncio.sleep(10)
        await status_msg.delete()

    except Exception as e:
        logger.error(f"Error in save_handler: {e}")
        msg = await message.reply(f"{get_emoji('cross')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


async def save_forward_message(client: Client, message: Message):
    await message.delete()
    
    if not message.from_user.id in OWNER_ID:
        return
    
    if not message.reply_to_message:
        msg = await message.reply("Responde a un mensaje para guardar")
        await asyncio.sleep(10)
        await msg.delete()
        return
    
    try:
        await client.forward_messages(
            TARGET_CHANNEL,
            message.chat.id,
            message.reply_to_message.id
        )
        
        msg = await message.reply(f"{get_emoji('check')} Mensaje guardado!")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        msg = await message.reply(f"{get_emoji('cross')} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = ["userinfo", "get_chat_info", "save_handler", "save_forward_message"]
