# =============================================================================
# Módulo de limpieza de captions de Telegram
# =============================================================================

import asyncio
import re

from pyrogram import Client
from pyrogram.errors import FloodWait
from pyrogram.types import Message

import requests


def get_listado():
    """Obtiene el listado de frases a eliminar desde BD o URL externa"""
    try:
        from plugins.utils.filters import get_filters
        filters_list = get_filters()
        if filters_list:
            return filters_list
    except Exception as e:
        print(f"Error obteniendo filtros de BD: {e}")
    
    url = "https://datafacil.vercel.app/listado.json"
    response = requests.get(url)
    frases = response.json()
    return frases


def limpiar_caption(caption):
    """Limpia el caption eliminando las frases del listado"""
    if not caption:
        return caption

    texto_limpio = caption
    for frase in get_listado():
        texto_limpio = texto_limpio.replace(frase, "").strip()

    while "\n\n\n" in texto_limpio:
        texto_limpio = texto_limpio.replace("\n\n\n", "\n\n")

    texto_limpio = texto_limpio.strip()

    # Si después de limpiar queda vacío, devolver el original
    if not texto_limpio:
        return caption

    return texto_limpio


def limpiar_nombre_archivo(nombre):
    """Limpia el nombre del archivo eliminando las frases del listado"""
    if not nombre:
        return nombre
    
    nombre_limpio = nombre
    for frase in get_listado():
        nombre_limpio = nombre_limpio.replace(frase, "").strip()
    
    while "  " in nombre_limpio:
        nombre_limpio = nombre_limpio.replace("  ", " ")
    
    return nombre_limpio.strip()


async def limpiar_handler(client: Client, message: Message):
    """
    Manejador del comando -limpiar
    Limpia los captions de un rango de mensajes de Telegram
    Uso: -limpiar https://t.me/c/ID_CHAT/MENSAJE_INICIAL-MENSAJE_FINAL
    Ejemplo: -limpiar https://t.me/c/2156709388/46555-46578
    """
    from utils.config import OWNER_ID
    from utils.constants import get_emoji
    from utils.helper import edit_message_safe, create_progress_bar
    
    await message.delete()
    
    if message.from_user.id not in OWNER_ID:
        return
    
    # Emojis premium
    emoji_check = get_emoji('check')
    emoji_error = get_emoji('error')
    emoji_joker = get_emoji('joker')
    emoji_processing = get_emoji('processing')
    emoji_clock = get_emoji('clock')
    emoji_waiting = get_emoji('waiting')
    
    try:
        if len(message.command) < 2:
            msg = await message.reply(
                f"{emoji_joker} **Limpiar Captions**\n\n"
                "Uso: `-limpiar [enlace de Telegram]`\n\n"
                "**Ejemplo:** `-limpiar https://t.me/c/2156709388/46555-46578`\n"
                "Esto limpiará los captions desde el mensaje 46555 hasta el 46578\n\n"
                "El enlace debe tener el formato: https://t.me/c/CHAT_ID/MENSAJE_INICIAL-MENSAJE_FINAL"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        link = message.command[1]
        
        # Parsear el enlace
        # Formato: https://t.me/c/ID_CHAT/MENSAJE_INICIAL-MENSAJE_FINAL
        pattern = r'https://t\.me/c/(\d+)/(\d+)-(\d+)'
        match = re.match(pattern, link)
        
        if not match:
            msg = await message.reply(
                f"{emoji_error} Formato de enlace inválido.\n"
                "Uso: `-limpiar https://t.me/c/ID_CHAT/MENSAJE_INICIAL-MENSAJE_FINAL`\n"
                "**Ejemplo:** `-limpiar https://t.me/c/2156709388/46555-46578`"
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        chat_id_part = match.group(1)
        start_id = int(match.group(2))
        end_id = int(match.group(3))
        
        # Convertir chat_id al formato correcto (canales/grupos privados usan -100XXXXXXXXXX)
        chat_id_int = int(chat_id_part)
        if chat_id_int > 999999999:
            chat_id = -1000000000000 - chat_id_int
        else:
            chat_id = -100000000000 - chat_id_int
        
        # Calcular cantidad de mensajes
        count = end_id - start_id + 1
        
        if count <= 0:
            msg = await message.reply(
                f"{emoji_error} El rango de mensajes es inválido.\n"
                "El mensaje inicial debe ser menor o igual al final."
            )
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        # Mensaje de estado inicial
        initial_text = f'{emoji_processing} **LIMPIEZA DE CAPTIONS**\n{emoji_clock} Chat: `{chat_id}`\n{emoji_joker} Rango: `{start_id}` - `{end_id}` ({count} msgs)\n⏳ Obteniendo filtros...'
        status_msg = await message.reply(initial_text)
        
        # Obtener el listado de frases a eliminar
        frases = get_listado()
        
        # Procesar cada mensaje
        success_count = 0
        error_count = 0
        no_caption_count = 0
        flood_wait_count = 0
        processed = 0
        
        # Actualizar estado inicial con progreso
        progress_text = create_progress_bar(0, count, f"CLEANING: {start_id}-{end_id}")
        progress_text += f'\n\n{emoji_check} Limpiados: `{success_count}` | {emoji_error} Errores: `{error_count}` | ○ Sin caption: `{no_caption_count}`'
        await edit_message_safe(status_msg, progress_text)
        
        for msg_id in range(start_id, end_id + 1):
            try:
                # Obtener el mensaje
                msg = await client.get_messages(chat_id, msg_id)
                
                if not msg:
                    error_count += 1
                    processed += 1
                    continue
                
                # Verificar si tiene caption
                if not msg.caption:
                    no_caption_count += 1
                    processed += 1
                    continue
                
                # Limpiar el caption
                caption_original = msg.caption
                texto_limpio = caption_original
                for frase in frases:
                    texto_limpio = texto_limpio.replace(frase, "").strip()
                
                # Limpiar saltos de línea múltiples
                while "\n\n\n" in texto_limpio:
                    texto_limpio = texto_limpio.replace("\n\n\n", "\n\n")
                
                texto_limpio = texto_limpio.strip()
                
                # Solo editar si el caption cambió
                if texto_limpio != caption_original:
                    await client.edit_message_caption(
                        chat_id=chat_id,
                        message_id=msg_id,
                        caption=texto_limpio
                    )
                    success_count += 1
                
                processed += 1
                
                # Actualizar progreso cada 5 mensajes o al final
                if processed % 5 == 0 or processed == count:
                    progress_text = create_progress_bar(processed, count, f"CLEANING: {start_id}-{end_id}")
                    progress_text += f'\n\n{emoji_check} Limpiados: `{success_count}` | {emoji_error} Errores: `{error_count}` | ○ Sin caption: `{no_caption_count}`'
                    if flood_wait_count > 0:
                        progress_text += f'\n{emoji_waiting} FloodWaits: `{flood_wait_count}`'
                    await edit_message_safe(status_msg, progress_text)
                
                # Pequeña pausa para evitar rate limits
                await asyncio.sleep(0.1)
                
            except FloodWait as e:
                # Protección contra FloodWait
                flood_wait_count += 1
                print(f"FloodWait detectado: esperando {e.value} segundos...")
                
                # Actualizar mensaje de espera
                wait_text = f'{emoji_waiting} **ESPERANDO FLOODWAIT...**\n{emoji_clock} Esperando `{e.value}` segundos\n{emoji_processing} Procesados: `{processed}/{count}`\n📋 chat_id: `{chat_id}`'
                await edit_message_safe(status_msg, wait_text)
                
                # Esperar el tiempo requerido
                await asyncio.sleep(e.value)
                
                # Reintentar el mensaje actual
                try:
                    msg = await client.get_messages(chat_id, msg_id)
                    if msg and msg.caption:
                        caption_original = msg.caption
                        texto_limpio = caption_original
                        for frase in frases:
                            texto_limpio = texto_limpio.replace(frase, "").strip()
                        while "\n\n\n" in texto_limpio:
                            texto_limpio = texto_limpio.replace("\n\n\n", "\n\n")
                        texto_limpio = texto_limpio.strip()
                        
                        if texto_limpio != caption_original:
                            await client.edit_message_caption(
                                chat_id=chat_id,
                                message_id=msg_id,
                                caption=texto_limpio
                            )
                            success_count += 1
                except Exception as retry_error:
                    print(f"Error en reintento: {retry_error}")
                    error_count += 1
                
                processed += 1
                
            except Exception as e:
                error_count += 1
                processed += 1
                print(f"Error limpiando mensaje {msg_id}: {e}")
        
        # Mensaje final
        final_text = create_progress_bar(processed, count, f"CLEANED: {success_count}/{count}")
        final_text += f'\n\n{emoji_check} Limpiados: `{success_count}` | {emoji_error} Errores: `{error_count}` | ○ Sin caption: `{no_caption_count}`'
        if flood_wait_count > 0:
            final_text += f'\n{emoji_waiting} FloodWaits: `{flood_wait_count}`'
        
        await edit_message_safe(status_msg, f"{emoji_check} Listo!")
        await asyncio.sleep(10)
        await status_msg.delete()
        
    except Exception as e:
        print(f"Error en comando -limpiar: {e}")
        msg = await message.reply(f"{emoji_error} Error: `{str(e)}`")
        await asyncio.sleep(10)
        await msg.delete()
