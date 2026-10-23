"""
Modulo de informacion del servidor y speedtest
"""
import asyncio
import subprocess
import psutil
import speedtest
import humanize
import aiohttp


async def get_server_info():
    """Obtiene informacion del servidor: CPU, memoria y almacenamiento"""
    info = {}
    
    # CPU
    info['cpu_percent'] = psutil.cpu_percent(interval=1)
    info['cpu_count'] = psutil.cpu_count()
    info['cpu_freq'] = psutil.cpu_freq()
    if info['cpu_freq']:
        info['cpu_freq_current'] = info['cpu_freq'].current
    else:
        info['cpu_freq_current'] = "N/A"
    
    # Memoria
    memory = psutil.virtual_memory()
    info['memory_total'] = humanize.naturalsize(memory.total)
    info['memory_used'] = humanize.naturalsize(memory.used)
    info['memory_percent'] = memory.percent
    
    # Almacenamiento
    disk = psutil.disk_usage('/')
    info['disk_total'] = humanize.naturalsize(disk.total)
    info['disk_used'] = humanize.naturalsize(disk.used)
    info['disk_percent'] = disk.percent
    
    return info


async def run_speedtest():
    """Ejecuta el speedtest y devuelve los resultados"""
    try:
        st = speedtest.Speedtest()
        st.get_best_server()
        
        # Ejecutar en hilo para no bloquear
        loop = asyncio.get_event_loop()
        download_speed = await loop.run_in_executor(None, st.download)
        upload_speed = await loop.run_in_executor(None, st.upload)
        
        return {
            'download': round(download_speed / 1_000_000, 2),
            'upload': round(upload_speed / 1_000_000, 2),
            'server': st.results.server.get('sponsor', 'Unknown') if st.results.server else 'Unknown',
            'country': st.results.server.get('country', 'Unknown') if st.results.server else 'Unknown'
        }
    except Exception as e:
        return {'error': str(e), 'download': 'N/A', 'upload': 'N/A', 'server': 'N/A', 'country': 'N/A'}
