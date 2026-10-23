from pyrogram import Client, filters
from pyrogram.types import Message
import asyncio

from utils.config import OWNER_ID
from utils.constants import get_emoji
from utils.logging import get_logger, log_error, log_operation
from utils.validators import is_owner

logger = get_logger(__name__)


async def server_command(client: Client, message: Message) -> None:
    """
    Comando -server: Muestra información del servidor y ejecuta speedtest
    """
    if not is_owner(message.from_user.id, OWNER_ID):
        return
    
    await message.delete()
    
    try:
        from plugins.admin.server_info import get_server_info, run_speedtest
        
        server_info = await get_server_info()
        
        initial_text = f"""**[SERVER] Información del Servidor**

{get_emoji('cpu')} **CPU**
- {get_emoji('cpu_percent')} Porcentaje: `{server_info['cpu_percent']}%`
- {get_emoji('cpu_cores')} Núcleos: `{server_info['cpu_count']}`
- {get_emoji('cpu_freq')} Frecuencia: `{server_info['cpu_freq_current']:.2f} MHz`

{get_emoji('memory')} **Memoria**
- {get_emoji('mem_total')} Total: `{server_info['memory_total']}`
- {get_emoji('mem_used')} Usada: `{server_info['memory_used']}`
- {get_emoji('mem_percent')} Porcentaje: `{server_info['memory_percent']}%`

{get_emoji('disk')} **Almacenamiento**
- {get_emoji('disk_total')} Total: `{server_info['disk_total']}`
- {get_emoji('disk_used')} Usado: `{server_info['disk_used']}`
- {get_emoji('disk_percent')} Porcentaje: `{server_info['disk_percent']}%`

{get_emoji('speedtest')} **Speedtest**
- {get_emoji('speedtest_run')} Ejecutando speedtest..."""
        
        status_msg = await message.reply(initial_text)
        
        speedtest_result = await run_speedtest()
        
        if 'error' in speedtest_result:
            log_error(Exception(speedtest_result['error']), context="Speedtest falló")
            updated_text = initial_text.replace(
                f"{get_emoji('speedtest')} **Speedtest**\n- {get_emoji('speedtest_run')} Ejecutando speedtest...",
                f"{get_emoji('speedtest')} **Speedtest**\n- Error: `{speedtest_result['error']}`"
            )
        else:
            updated_text = f"""**[SERVER] Información del Servidor**

{get_emoji('cpu')} **CPU**
- {get_emoji('cpu_percent')} Porcentaje: `{server_info['cpu_percent']}%`
- {get_emoji('cpu_cores')} Núcleos: `{server_info['cpu_count']}`
- {get_emoji('cpu_freq')} Frecuencia: `{server_info['cpu_freq_current']:.2f} MHz`

{get_emoji('memory')} **Memoria**
- {get_emoji('mem_total')} Total: `{server_info['memory_total']}`
- {get_emoji('mem_used')} Usada: `{server_info['memory_used']}`
- {get_emoji('mem_percent')} Porcentaje: `{server_info['memory_percent']}%`

{get_emoji('disk')} **Almacenamiento**
- {get_emoji('disk_total')} Total: `{server_info['disk_total']}`
- {get_emoji('disk_used')} Usado: `{server_info['disk_used']}`
- {get_emoji('disk_percent')} Porcentaje: `{server_info['disk_percent']}%`

{get_emoji('speedtest_result')} **Speedtest**
- {get_emoji('speedtest_down')} Bajada: `{speedtest_result['download']} Mbps`
- {get_emoji('speedtest_up')} Subida: `{speedtest_result['upload']} Mbps`
- {get_emoji('speedtest_server')} Servidor: `{speedtest_result['server']}`
- {get_emoji('speedtest_country')} País: `{speedtest_result['country']}`"""
        
        try:
            await status_msg.edit(updated_text)
        except Exception as e:
            logger.error(f"Error editing message: {e}")
        
        await asyncio.sleep(60)
        try:
            await status_msg.delete()
        except Exception as e:
            logger.error(f"Error deleting message: {e}")
        
        log_operation("SERVER", "SUCCESS", {"user": message.from_user.username})
        
    except Exception as e:
        log_error(e, context="Error en comando server")
        error_text = f"{get_emoji('error')} Error obteniendo información del servidor: `{str(e)}`"
        try:
            await message.reply(error_text)
        except Exception as reply_error:
            logger.error(f"No se pudo enviar mensaje de error: {reply_error}")


__all__ = ["server_command"]
