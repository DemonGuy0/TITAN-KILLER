from pyrogram import Client, filters
from pyrogram.types import Message

import asyncio
import os

from utils.config import OWNER_ID, VERSION, ENGINE
from utils.constants import get_emoji, Messages
from utils.logging import get_logger, log_error, log_operation
from utils.validators import is_owner
from plugins.fun.quotes import get_quote_status
from pyrogram import enums

logger = get_logger(__name__)


async def start(client: Client, message: Message) -> None:
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        estado = get_quote_status()
        estado_citas = get_emoji('check') if estado.get("habilitado") else get_emoji('cross')
        ultimo = estado.get("ultimo_envio")
        ultimo_str = ultimo.strftime("%Y-%m-%d %H:%M") if ultimo else "Nunca"
        citas_info = f"\n**Citas:** {estado_citas} ({ultimo_str})"
    except Exception as e:
        log_error(e, context="Error obteniendo estado de citas")
        citas_info = ""
    
    bienvenida = Messages.WELCOME.value.format(
        username=message.from_user.username,
        engine=ENGINE,
        version=VERSION,
        citas_info=citas_info
    )
    
    msg = await message.reply_photo(
        photo="assets/titan.png",
        caption=bienvenida,
        parse_mode=enums.ParseMode.MARKDOWN
    )
    
    await asyncio.sleep(10)
    await msg.delete()
    
    log_operation("START", "SUCCESS", {"user": message.from_user.username})


async def help_command(client: Client, message: Message) -> None:
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    help_text = f"""**{get_emoji('joker')} Comandos de {ENGINE} v{VERSION}**

**Generales**
`-start` - Inicia el bot
`-userinfo` - Info de usuario
`-chatinfo` - Info de chat
`-join` **enlace** - Unirse a canal/grupo
`-leave` **chat_id** - Abandonar chat
`-ping` - Verificar latencia
`-changelog` - Historial de cambios
`-urlqueue` - Estado de cola URL
`-urlcancel` - Cancelar tarea URL
`-urldelete` - Eliminar todas las tareas
`-urlsave` **url cantidad channel [topic] [media]** - Guardar desde URL
`-save` - Guardar mensaje al canal

**IA y Chat**
`-ai` **texto** - Chat con IA
`-ia` **texto** - Alias de -ai
`-reset` - Resetear chat con IA

**Multimedia**
`-cartoon` **url** - Descargar de La Cartoon
`-dlmusic` **url** - Descargar de Spotify
`-stopdl` - Detener descarga de música
`-story` - Subir a historia (responder a multimedia)
`-tdl` **url** - Descargar de Terabox
`-tcancel` - Cancelar descarga Terabox
`-tstatus` - Estado de descargas Terabox
`-ig` **url** - Descargar de Instagram
`-igcancel` - Cancelar descarga Instagram
`-igstatus` - Estado de descargas Instagram
`-mega` **url** - Descargar de Mega
`-mcancel` - Cancelar descarga Mega
`-fb` **url** - Descargar de Facebook
`-fbcancel` - Cancelar descarga Facebook

**Admin**
`-server` - Info del servidor
`-clear` - Limpiar descargas
`-stream` - Iniciar transmisión
`-stopstream` - Detener transmisión

**AFK**
`-afk` **razón** - Activar AFK
`-unafk` - Desactivar AFK

**Troll**
`-trolladd` **texto** - Agregar troll (responder a mensaje del usuario)
`-trolldel` **all** - Eliminar todos los trolls
`-trolldel` - Eliminar troll (responder a mensaje del usuario)
`-trolllist` - Listar trolls
`-trolltoggle` - Desactivar troll (responder a mensaje del usuario)

**Reacciones**
`-reac` **emoji(s)** - Responder a un mensaje de usuario para agregar emoji(s) (hasta 3, max 1 comando)
`-reacdel` **emoji** - Responder a mensaje para eliminar emoji específico
`-reacdel` - Responder a mensaje para eliminar TODAS las reacciones del usuario
`-reaclist` - Listar todas las reacciones por usuario
`-reactoggle` - Responder a mensaje para activar/desactivar reacciones de ese usuario

**Citas**
`-quote` - Enviar cita
`-quotedaily` - Toggle citas diarias

**Limpiar**
`-limpiar` **enlace** - Limpiar captions
`-filteradd` **frase** - Agregar filtro
`-filterdel` **frase** - Eliminar filtro
`-filterlist` - Listar filtros
`-filterclear` - Eliminar todos los filtros

**Guardar**
`-save` - Guardar mensaje al canal
`-urlsave` **url** **cantidad** **channel** [topic] [media] - Guardar desde URL

**Utilidades**
`-msgmass` **cantidad** **sleep** - Enviar mensajes masivos numerados (1 a cantidad) con intervalo en segundos
`-msgcancel` - Cancelar el proceso de MsgMass en ejecución
"""
    
    msg = await message.reply(help_text, parse_mode=enums.ParseMode.MARKDOWN)
    
    await asyncio.sleep(10)
    await msg.delete()


async def ping(client: Client, message: Message) -> None:
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    import time
    start = time.perf_counter()
    end = time.perf_counter()
    ms = (end - start) * 1000
    
    response = Messages.PING_RESPONSE.value.format(ms=ms)
    msg = await message.reply(response)
    
    await asyncio.sleep(10)
    await msg.delete()
    
    logger.debug(f"Ping: {ms:.2f}ms")


async def changelog(client: Client, message: Message):
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    changelog_text = f"""**{get_emoji('joker')} Changelog - {ENGINE} v{VERSION}**

**Novedades:**
✓ Comando `-story` para subir multimedia a historias
✓ Opción `media` en `-urlsave` (solo multimedia)
✓ Sistema de filtros en BD para limpiar captions
✓ Comandos: `-filteradd`, `-filterdel`, `-filterlist`, `-filterclear`

**Mejoras:**
✓ Sistema de trolls por usuario (responder a mensaje)
✓ `-trolldel all` para eliminar todos los trolls
✓ `-trolltoggle` ahora desactiva trolls (no toggle)
✓ Fix mensaje de status en story (siempre se elimina)
✓ Fix error MESSAGE_EMPTY en responder_trolls
✓ Fix índice MongoDB Trolls
✓ Migración de filtros a MongoDB
✓ Estructura de plugins mejorada
✓ Help actualizado con descripciones correctas

**Gracias por usar {ENGINE}!**
"""
    
    msg = await message.reply(changelog_text, parse_mode=enums.ParseMode.MARKDOWN)
    
    await asyncio.sleep(10)
    await msg.delete()


async def clear(client: Client, message: Message) -> None:
    await message.delete()
    
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    try:
        downloads_dir = "downloads"
        if not os.path.exists(downloads_dir):
            msg = await message.reply("No hay directorio de descargas.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        files = os.listdir(downloads_dir)
        if not files:
            msg = await message.reply("No hay archivos para limpiar.")
            await asyncio.sleep(10)
            await msg.delete()
            return
        
        for filename in files:
            file_path = os.path.join(downloads_dir, filename)
            if os.path.isfile(file_path):
                os.remove(file_path)
        
        msg = await message.reply(f"✅ {len(files)} archivo(s) limpiado(s)")
        await asyncio.sleep(10)
        await msg.delete()
        
    except Exception as e:
        logger.error(f"Error in clear command: {e}")
        msg = await message.reply(f"❌ Error: {str(e)}")
        await asyncio.sleep(10)
        await msg.delete()


__all__ = ["start", "help_command", "ping", "changelog", "clear"]
