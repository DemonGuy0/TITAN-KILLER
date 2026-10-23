# =============================================================================
# MÓDULO DE CONSTANTES - Titan Bot
# =============================================================================
# Centraliza todas las constantes, emojis y configuraciones del bot
# =============================================================================

from enum import Enum
from typing import Final

# =============================================================================
# EMOTICONS Y EMOJIS DEL BOT
# =============================================================================

class Emojis(Enum):
    """Emojis utilizados en toda la aplicación"""
    CUSTOM_EMOJI = "![❗️](tg://emoji?id=5258474669769497337)"
    PERFORMING_ARTS = "![🎭](tg://emoji?id=5258205968025525531)"
    CUSTOM_EMOJI_1 = "![⬇️](tg://emoji?id=5258336354642697821)"
    CUSTOM_EMOJI_2 = "![⬆️](tg://emoji?id=5258043150110301407)"
    CAMERA_WITH_FLASH = "![📸](tg://emoji?id=5442641323952401494)"
    BULLET = "•"
    HOURGLASS_WITH_FLOWING_SAND = "⏳"
    WHITE_CIRCLE = "○"
    CLIPBOARD = "📋"
    LINK_SYMBOL = "![🔗](tg://emoji?id=5429571366384842791)"
    LEFT_POINTING_MAGNIFYING_GLASS = "![🔍](tg://emoji?id=5258289810082111221)"
    PAGE_FACING_UP = "![📄](tg://emoji?id=5258289810082111221)"
    CUSTOM_EMOJI_3 = "![⚠️](tg://emoji?id=5258474669769497337)"
    CROSS_MARK = "❌"
    EMOJI = "⚠️"
    WHITE_HEAVY_CHECK_MARK = "✅"
    EM_DASH = "—"
    EMOJI_1 = "━━━━━━━━━━━"
    ALIEN_MONSTER = "👾"
    NO_ENTRY = "![⛔](tg://emoji?id=5275969776668134187)"
    VARIATION_SELECTOR_16 = "️"
    FILE_FOLDER = "![📁](tg://emoji?id=5258289810082111221)"
    INBOX_TRAY = "![📥](tg://emoji?id=5258336354642697821)"
    PERFORMING_ARTS_1 = "![🎭](tg://emoji?id=5258330865674494479)"
    PERFORMING_ARTS_2 = "![🎭](tg://emoji?id=5258420634785947640)"
    WHITE_HEAVY_CHECK_MARK_1 = "![✅](tg://emoji?id=5226513232549664618)"

    # Estados generales
    CHECK = "![✅](tg://emoji?id=5260726538302660868)"
    CROSS = "![❌](tg://emoji?id=5260342697075416641)"
    ERROR = "![❌](tg://emoji?id=5275969776668134187)"
    JOKER = "![🎭](tg://emoji?id=5258093637450866522)"
    INFO = "![ℹ️](tg://emoji?id=5258503720928288433)"
    
    # Tiempo y estados
    CLOCK = "![⏲](tg://emoji?id=5258258882022612173)"
    PROCESSING = "![🎭](tg://emoji?id=5258419835922030550)"
    WAITING = "![⏳](tg://emoji?id=5258258882022612173)"
    
    TIMER = "![⏲](tg://emoji?id=5258258882022612173)"
    TIME = "![⏱️](tg://emoji?id=5258258882022612173)"
    TOPIC = "![📑](tg://emoji?id=5249231689695115145)"
    
    # Servidor y sistema
    CPU = "![🎭](tg://emoji?id=4952075581228320313)"
    CPU_CORES = "![🎭](tg://emoji?id=4951713378046314259)"
    CPU_FREQ = "![🎭](tg://emoji?id=4954517484884462156)"
    CPU_PERCENT = "![🎭](tg://emoji?id=4951903821191186054)"
    
    MEMORY = "![🎭](tg://emoji?id=4952084759573431743)"
    MEM_TOTAL = "![🎭](tg://emoji?id=4951754317674579808)"
    MEM_USED = "![🎭](tg://emoji?id=4951963276423464261)"
    MEM_PERCENT = "![🎭](tg://emoji?id=4951903821191186054)"
    
    DISK = "![🎭](tg://emoji?id=4951808872349173896)"
    DISK_TOTAL = "![🎭](tg://emoji?id=4951808872349173896)"
    DISK_USED = "![🎭](tg://emoji?id=4951995239570081758)"
    DISK_PERCENT = "![🎭](tg://emoji?id=4951903821191186054)"
    
    SPEEDTEST = "![🎭](tg://emoji?id=4951803357611165293)"
    SPEEDTEST_RUN = "![⚡](tg://emoji?id=4951970431838979982)"
    SPEEDTEST_DOWN = "![🎭](tg://emoji?id=4952095423977227651)"
    SPEEDTEST_UP = "![🎭](tg://emoji?id=4951908056028940081)"
    SPEEDTEST_SERVER = "![🎭](tg://emoji?id=4952037583652652600)"
    SPEEDTEST_COUNTRY = "![🎭](tg://emoji?id=4952115266726136025)"
    SPEEDTEST_RESULT = "![🎭](tg://emoji?id=4952163361769916153)"
    
    # Barra de progreso
    BAR_FILLED = "⬢"
    BAR_EMPTY = "⬡"
    
    # URLs y tareas
    URL_PENDING = "![⏲](tg://emoji?id=5258258882022612173)"
    URL_PROCESSING = "![🎭](tg://emoji?id=5258419835922030550)"
    URL_COMPLETED = "![✅](tg://emoji?id=5258057130228849960)"
    URL_FAILED = "![❌](tg://emoji?id=5267123797600783095)"
    URL_CANCELLED = "![❌](tg://emoji?id=5275969776668134187)"
    URL_UNKNOWN = "![🎭](tg://emoji?id=5429411030960711866)"


# Diccionario rápido para acceso directo
EMOJI_DICT: Final[dict] = {
    # Estados generales
    'check': "![✅](tg://emoji?id=5260726538302660868)",
    'cross': "![❌](tg://emoji?id=5260342697075416641)",
    'error': "![❌](tg://emoji?id=5275969776668134187)",
    'joker': "![🎭](tg://emoji?id=5258093637450866522)",
    'info': "![ℹ️](tg://emoji?id=5258503720928288433)",
    'clock': "![⏲](tg://emoji?id=5258258882022612173)",
    'processing': "![🎭](tg://emoji?id=5258419835922030550)",
    'waiting': "![⏳](tg://emoji?id=5258258882022612173)",
    
    # Servidor y sistema - CPU
    'cpu': "![🎭](tg://emoji?id=4952075581228320313)",
    'cpu_percent': "![🎭](tg://emoji?id=4951903821191186054)",
    'cpu_cores': "![🎭](tg://emoji?id=4951713378046314259)",
    'cpu_freq': "![🎭](tg://emoji?id=4954517484884462156)",
    
    # Servidor y sistema - Memoria
    'memory': "![🎭](tg://emoji?id=4952084759573431743)",
    'mem_total': "![🎭](tg://emoji?id=4951754317674579808)",
    'mem_used': "![🎭](tg://emoji?id=4951963276423464261)",
    'mem_percent': "![🎭](tg://emoji?id=4951903821191186054)",
    
    # Servidor y sistema - Almacenamiento
    'disk': "![🎭](tg://emoji?id=4951808872349173896)",
    'disk_total': "![🎭](tg://emoji?id=4951808872349173896)",
    'disk_used': "![🎭](tg://emoji?id=4951995239570081758)",
    'disk_percent': "![🎭](tg://emoji?id=4951903821191186054)",
    
    # Speedtest
    'speedtest': "![🎭](tg://emoji?id=4951803357611165293)",
    'speedtest_run': "![⚡](tg://emoji?id=4951970431838979982)",
    'speedtest_result': "![🎭](tg://emoji?id=4952163361769916153)",
    'speedtest_down': "![🎭](tg://emoji?id=4952095423977227651)",
    'speedtest_up': "![🎭](tg://emoji?id=4951908056028940081)",
    'speedtest_server': "![🎭](tg://emoji?id=4952037583652652600)",
    'speedtest_country': "![🎭](tg://emoji?id=4952115266726136025)",
    
    # URLs y tareas
    'url_pending': "![⏲](tg://emoji?id=5258258882022612173)",
    'url_processing': "![🎭](tg://emoji?id=5258419835922030550)",
    'url_completed': "![✅](tg://emoji?id=5258057130228849960)",
    'url_failed': "![❌](tg://emoji?id=5267123797600783095)",
    'url_cancelled': "![❌](tg://emoji?id=5275969776668134187)",
    # Timer y time
    'timer': "![⏲](tg://emoji?id=5258258882022612173)",
    'time': "![⏱️](tg://emoji?id=5258258882022612173)",
    'hourglass': "![⏳](tg://emoji?id=5258258882022612173)",
    
    # Topic
    'topic': "![📑](tg://emoji?id=5249231689695115145)",
    
    # Skip/Next
    'skip': "![⏭](tg://emoji?id=5258260022679420085)",
    
    # Progress bar
    'bar_filled': "▰",
    'bar_empty': "▱",
}

# =============================================================================
# TIMEOUTS Y TIEMPOS
# =============================================================================

class Timeouts(Enum):
    """Tiempos de espera y timeouts del bot"""
    PROGRESS_UPDATE_INTERVAL: int = 2  # Segundos entre actualizaciones de progreso
    STATUS_MESSAGE_LIFETIME: int = 120  # Segundos antes de eliminar mensajes de estado
    SERVER_INFO_LIFETIME: int = 60  # Segundos para mensaje de info del servidor
    AFK_CHECK_INTERVAL: int = 5  # Segundos para verificar estado AFK
    QUEUE_CLEANUP_INTERVAL: int = 300  # Segundos para limpiar cola completada (5 min)
    
    # Timeouts de operaciones
    DOWNLOAD_TIMEOUT: int = 3600  # 1 hora máxima para descargas
    UPLOAD_TIMEOUT: int = 3600  # 1 hora máxima para subidas
    STREAM_TIMEOUT: int = 7200  # 2 horas máxima para streams
    
    # Flood wait
    FLOOD_WAIT_RETRY: int = 10  # Segundos base para retry en FloodWait


# =============================================================================
# LÍMITES Y UMBRALES
# =============================================================================

class Limits(Enum):
    """Límites y umbrales del bot"""
    MAX_DOWNLOAD_SIZE_MB: int = 2000  # Tamaño máximo antes de comprimir
    MAX_CONCURRENT_DOWNLOADS: int = 3  # Máximo de descargas simultáneas
    MAX_RETRIES: int = 3  # Máximo de reintentos para operaciones fallidas
    MAX_HELP_MESSAGE_AGE: int = 120  # Segundos antes de eliminar mensaje de ayuda
    
    # Límites de usuarios
    MAX_TROLLS_PER_USER: int = 10  # Máximo de trolls por usuario
    MAX_REACTIONS_PER_MESSAGE: int = 3  # Máximo de reacciones por mensaje
    
    # Límites de cola
    MAX_QUEUE_SIZE: int = 100  # Máximo de elementos en cola
    MAX_URLSAVE_BATCH: int = 1000  # Máximo de mensajes a guardar por lote


# =============================================================================
# RUTAS Y DIRECTORIOS
# =============================================================================

class Paths(Enum):
    """Rutas utilizadas por el bot"""
    DOWNLOADS: str = "downloads"
    ASSETS: str = "assets"
    THUMBNAILS: str = "thumbnails"
    TEMP: str = "temp"
    LOGS: str = "logs"


# =============================================================================
# MENSAJES PREDEFINIDOS
# =============================================================================

class Messages(Enum):
    """Mensajes predefinidos del bot"""
    WELCOME: str = "** Hola {username}\n\n**{engine}** v{version} | {citas_info}\n\nUsa `-help` para ver comandos.\nUsa `-changelog` para ver actualizaciones.\n"
    HELP_TITLE: str = "**![🎭](tg://emoji?id=5258093637450866522) Comandos de {engine} v{version}**"
    PING_RESPONSE: str = "![🎭](tg://emoji?id=5258093637450866522) Pong! `{ms:.2f} ms`"
    ERROR_GENERIC: str = "![⛔](tg://emoji?id=5275969776668134187) Error: `{error}`"
    CLEAR_SUCCESS: str = "![✅](tg://emoji?id=5260726538302660868) Descargas eliminadas correctamente"
    
    # Mensajes de progreso
    PROGRESS_DOWNLOAD: str = "┎ **DOWNLOADING**\n┠[{bar}]\n┠PERCENTAGE: {percentage}%\n┠ **PROCESSED:** {current}/{total}\n┖ **ENGINE:** __#{engine}__"
    PROGRESS_UPLOAD: str = "┎ **UPLOADING**\n┠[{bar}]\n┠PERCENTAGE: {percentage}%\n┠ **PROCESSED:** {current}/{total}\n┖ **ENGINE:** __#{engine}__"
    PROGRESS_UNKNOWN_SIZE: str = "┎ **{operation}**\n┠ **PROCESSED:** {current} (Size Unknown)\n┖ **ENGINE:** __#{engine}__"


# =============================================================================
# CONFIGURACIÓN DE LOGGING
# =============================================================================

class LogConfig(Enum):
    """Configuración del sistema de logging"""
    LEVEL: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"
    FILE_MAX_SIZE_MB: int = 10  # Tamaño máximo por archivo de log
    FILE_BACKUP_COUNT: int = 5  # Número de archivos de log a mantener
    CONSOLE_OUTPUT: bool = True  # Mostrar logs en consola
    FILE_OUTPUT: bool = True  # Guardar logs en archivo


# =============================================================================
# VALIDACIONES
# =============================================================================

class ValidationPatterns(Enum):
    """Patrones de validación regex"""
    URL: str = r'^https?://[^\s]+$'
    TELEGRAM_ID: str = r'^-?\d+$'
    USERNAME: str = r'^@[a-zA-Z0-9_]{3,32}$'
    EMAIL: str = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    
    # Dominios soportados
    TERABOX_DOMAIN: str = r'(terabox\.com|teraboxapp\.com|1024tera\.com)'
    INSTAGRAM_DOMAIN: str = r'(instagram\.com|instagr\.am)'
    SPOTIFY_DOMAIN: str = r'(open\.spotify\.com)'
    YOUTUBE_DOMAIN: str = r'(youtube\.com|youtu\.be)'


# =============================================================================
# ESTADOS Y CÓDIGOS
# =============================================================================

class TaskStatus(Enum):
    """Estados posibles para tareas"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class OperationType(Enum):
    """Tipos de operaciones"""
    DOWNLOAD = "DOWNLOADING"
    UPLOAD = "UPLOADING"
    PROCESS = "PROCESSING"
    STREAM = "STREAMING"
    COMPRESS = "COMPRESSING"


# =============================================================================
# FUNCIONES UTILITARIAS PARA CONSTANTES
# =============================================================================

def get_emoji(name: str, default: str = "![🎭](tg://emoji?id=5258093637450866522)") -> str:
    """
    Obtiene un emoji por nombre
    
    Args:
        name: Nombre del emoji (ej: 'check', 'cross')
        default: Emoji por defecto si no se encuentra
        
    Returns:
        String con el emoji formateado
    """
    return EMOJI_DICT.get(name.lower(), default)


def get_timeout(name: str, default: int = 5) -> int:
    """
    Obtiene un timeout por nombre
    
    Args:
        name: Nombre del timeout
        default: Valor por defecto
        
    Returns:
        Timeout en segundos
    """
    try:
        return Timeouts[name.upper()].value
    except KeyError:
        return default


def get_limit(name: str, default: int = 100) -> int:
    """
    Obtiene un límite por nombre
    
    Args:
        name: Nombre del límite
        default: Valor por defecto
        
    Returns:
        Valor del límite
    """
    try:
        return Limits[name.upper()].value
    except KeyError:
        return default
