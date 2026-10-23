# =============================================================================
# MÓDULO DE CITAS AUTOMÁTICAS PARA TITAN BOT
# =============================================================================
# Canal de publicación: ver config.py (QUOTES_CHANNEL_ID)
# API de citas: https://zenquotes.io/api/random
# Base de datos: TITAN
# Colección: QuotesConfig
# =============================================================================

import requests
import json
import asyncio
from datetime import datetime, timedelta
import os
from PIL import Image, ImageDraw, ImageFont
import textwrap

# Pyrogram imports
from pyrogram import enums

# MongoDB
from pymongo import MongoClient

# Importar configuración desde config.py
from utils.config import MONGO_URI, MONGO_DB_NAME, QUOTES_CHANNEL_ID

# Configuración desde config.py
DB_NAME = MONGO_DB_NAME
COLLECTION_NAME = "QuotesConfig"
CHANNEL_ID = QUOTES_CHANNEL_ID
QUOTE_API_URL = "https://zenquotes.io/api/random"

# Ruta de la imagen de fondo (puede ser override)
DEFAULT_BACKGROUND = "assets/back1.png"

# Cliente MongoDB (lazy initialization)
_client = None
_collection = None

def get_collection():
    """Inicializa y retorna la conexión a MongoDB"""
    global _client, _collection
    
    if _client is None:
        _client = MongoClient(MONGO_URI)
        _db = _client[DB_NAME]
        _collection = _db[COLLECTION_NAME]
        
        # Crear índice para búsquedas rápidas
        _collection.create_index("config_key", unique=True)
    
    return _collection

def init_db():
    """Inicializa la base de datos"""
    try:
        collection = get_collection()
        _client.admin.command('ping')
        print("✅ MongoDB Quotes conectado correctamente")
        
        # Configuración por defecto
        if not collection.find_one({"config_key": "daily_quotes"}):
            collection.insert_one({
                "config_key": "daily_quotes",
                "activo": False,
                "ultimo_envio": None,
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            })
        
        return True
    except Exception as e:
        print(f"❌ Error conectando a MongoDB Quotes: {e}")
        return False

# Variable para controlar la tarea programada
_quote_task = None

def get_quote_from_api():
    """
    Obtiene una cita aleatoria de ZenQuotes API
    
    Returns:
        dict con 'q' (cita), 'a' (autor), 'h' (html formateado)
    """
    try:
        response = requests.get(QUOTE_API_URL, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data and len(data) > 0:
                return data[0]
        return None
    except Exception as e:
        print(f"Error obteniendo cita: {e}")
        return None

def translate_text(text: str, target_lang: str = "es") -> str:
    """
    Traduce texto usando Deep Translator
    
    Args:
        text: Texto a traducir
        target_lang: Idioma objetivo (default: español)
    
    Returns:
        Texto traducido
    """
    try:
        from deep_translator import GoogleTranslator
        translator = GoogleTranslator(source='auto', target=target_lang)
        translated = translator.translate(text)
        return translated if translated else text
    except ImportError:
        # Fallback: devolver texto original si no hay traductor
        print("[WARN] deep-translator no instalado, devolviendo texto original")
        return text
    except Exception as e:
        print(f"Error traduciendo: {e}")
        return text

def create_quote_image(
    quote: str,
    author: str,
    background_path: str = DEFAULT_BACKGROUND,
    text_color: str = "#FFFFFF",  # Texto siempre en blanco
    font_size: int = 48,
    image_size: tuple = (1080, 1080)
) -> Image.Image:
    """
    Crea una imagen con la cita
    
    Args:
        quote: Texto de la cita
        author: Nombre del autor
        background_path: Ruta a la imagen de fondo
        text_color: Color del texto en formato hex (si es None usa color aleatorio)
        font_size: Tamaño de la fuente
        image_size: Tupla (width, height) de la imagen
    
    Returns:
        Imagen PIL
    """
    # Crear imagen base
    img = Image.new('RGB', image_size, color=(30, 30, 30))
    
    # Intentar cargar fondo si existe
    if os.path.exists(background_path):
        try:
            bg = Image.open(background_path).resize(image_size)
            img = bg.copy()
        except Exception as e:
            print(f"[WARN] No se pudo cargar fondo: {e}")
    
    draw = ImageDraw.Draw(img)
    
    # Color del texto (blanco) y autor (azul oscuro)
    text_rgb = (255, 255, 255)  # Blanco para la cita
    author_rgb = (255, 0, 255)  # Azul oscuro para el autor
    
    # Cargar fuente Playfair Display desde la carpeta assets
    font_path = "assets/ChelaOne-Regular.ttf"
    
    try:
        if os.path.exists(font_path):
            font = ImageFont.truetype(font_path, font_size)
            print(f"[INFO] Fuente cargada: {font_path}")
        else:
            font = ImageFont.load_default()
            print("[WARN] No se encontró Playfair Display, usando fuente por defecto")
    except Exception as e:
        print(f"[WARN] Error cargando fuente: {e}")
        font = ImageFont.load_default()
    
    # Configurar márgenes y wrapper
    margin = 100
    max_width = image_size[0] - (margin * 2)
    
    # Dividir texto en líneas - respetar saltos de línea \n manuales
    lines = []
    
    # Primero dividir por saltos de línea manuales
    manual_lines = quote.split('\n')
    
    for manual_line in manual_lines:
        # Si la línea cabe en el ancho máximo, agregarla directamente
        try:
            left, top, right, bottom = draw.textbbox((0, 0), manual_line, font=font)
            line_width_px = right - left
        except AttributeError:
            line_width_px = draw.textlength(manual_line, font=font)
        
        if line_width_px <= max_width:
            lines.append(manual_line)
        else:
            # Necesita wrapping - dividir en palabras
            words = manual_line.split()
            current_line = ""
            
            for word in words:
                test_line = current_line + (" " if current_line else "") + word
                try:
                    left, top, right, bottom = draw.textbbox((0, 0), test_line, font=font)
                    width = right - left
                except AttributeError:
                    width = draw.textlength(test_line, font=font)
                
                if width <= max_width:
                    current_line = test_line
                else:
                    if current_line:
                        lines.append(current_line)
                    current_line = word
            
            if current_line:
                lines.append(current_line)
    
    # Calcular posición vertical para centrar
    line_height = font_size + 20
    total_height = len(lines) * line_height + 100  # +100 para autor y firma
    
    start_y = (image_size[1] - total_height) // 2
    
    # Dibujar texto de la cita
    y_offset = start_y
    for line in lines:
        try:
            left, top, right, bottom = draw.textbbox((0, 0), line, font=font)
            width = right - left
        except AttributeError:
            width = draw.textlength(line, font=font)
        
        x_offset = (image_size[0] - width) // 2
        draw.text((x_offset, y_offset), line, fill=text_rgb, font=font)
        y_offset += line_height
    
    # Dibujar línea separadora
    separator_y = y_offset + 20
    line_width = 200
    x1 = (image_size[0] - line_width) // 2
    x2 = x1 + line_width
    draw.line([(x1, separator_y), (x2, separator_y)], fill=text_rgb, width=3)
    
    # Dibujar autor
    author_y = separator_y + 50
    author_text = f"- {author}"
    
    try:
        left, top, right, bottom = draw.textbbox((0, 0), author_text, font=font)
        author_width = right - left
    except AttributeError:
        author_width = draw.textlength(author_text, font=font)
    
    author_x = (image_size[0] - author_width) // 2
    draw.text((author_x, author_y), author_text, fill=author_rgb, font=font)
    
    # Dibujar firma
    firma_y = image_size[1] - 80
    firma_text = "@killerj00 | Telegram"
    
    # Usar fuente más pequeña para la firma
    try:
        if os.path.exists(font_path):
            firma_font = ImageFont.truetype(font_path, 32)
        else:
            firma_font = ImageFont.load_default()
    except:
        firma_font = font
    
    try:
        left, top, right, bottom = draw.textbbox((0, 0), firma_text, font=firma_font)
        firma_width = right - left
    except AttributeError:
        firma_width = draw.textlength(firma_text, font=firma_font)
    
    firma_x = (image_size[0] - firma_width) // 2
    draw.text((firma_x, firma_y), firma_text, fill=author_rgb, font=firma_font)
    
    return img

def save_quote_image(
    img: Image.Image,
    filename: str = "quote.png"
) -> str:
    """
    Guarda la imagen de la cita
    
    Args:
        img: Imagen PIL
        filename: Nombre del archivo
    
    Returns:
        Ruta del archivo guardado
    """
    # Asegurar directorio de salida
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    
    filepath = os.path.join(output_dir, filename)
    img.save(filepath, quality=95, format='PNG')
    return filepath

async def publish_quote_as_image(
    bot,
    quote: str,
    author: str,
    channel_id: int = None,
    background_path: str = None
) -> bool:
    """
    Publica una cita como imagen (texto siempre en blanco)
    
    Args:
        bot: Instancia del bot
        quote: Texto de la cita
        author: Autor de la cita
        channel_id: ID del canal
        background_path: Ruta a imagen de fondo
    
    Returns:
        True si se publicó correctamente
    """
    target_channel = channel_id or CHANNEL_ID
    bg_path = background_path or DEFAULT_BACKGROUND
    
    try:
        # Crear imagen con la cita (texto en blanco)
        img = create_quote_image(
            quote=quote,
            author=author,
            background_path=bg_path,
            text_color="#FFFFFF"  # Texto siempre en blanco
        )
        
        # Guardar imagen temporal
        temp_path = save_quote_image(img, "quote_temp.png")
        
        # Publicar imagen
        if target_channel is None:
            await bot.send_photo(
            "me",
            photo=temp_path,
            caption=f"\n\n<blockquote>{quote}</blockquote>\n— <i>{author}</i>",
            parse_mode=enums.ParseMode.HTML
        )
        else:
            await bot.send_photo(
            target_channel,
            photo=temp_path,
            caption=f"\n\n<blockquote>{quote}</blockquote>\n— <i>{author}</i>",
            parse_mode=enums.ParseMode.HTML
        )
        
        # Eliminar archivo temporal
        if os.path.exists(temp_path):
            os.remove(temp_path)
        
        return True
        
    except Exception as e:
        print(f"Error publicando imagen: {e}")
        return False

def is_daily_quotes_enabled() -> bool:
    """
    Verifica si las citas diarias están habilitadas
    
    Returns:
        True si están habilitadas, False si no
    """
    try:
        collection = get_collection()
        config = collection.find_one({"config_key": "daily_quotes"})
        if config:
            return config.get("activo", False)
        return False
    except Exception as e:
        print(f"Error verificando estado de citas: {e}")
        return False

def get_last_quote_time() -> datetime:
    """
    Obtiene la última vez que se publicó una cita
    
    Returns:
        datetime de la última publicación o None
    """
    try:
        collection = get_collection()
        config = collection.find_one({"config_key": "daily_quotes"})
        if config and config.get("ultimo_envio"):
            return config["ultimo_envio"]
        return None
    except Exception as e:
        print(f"Error obteniendo última cita: {e}")
        return None

def set_daily_quotes_status(activo: bool) -> bool:
    """
    Activa o desactiva las citas diarias
    
    Args:
        activo: True para activar, False para desactivar
    
    Returns:
        True si se actualizó correctamente
    """
    try:
        collection = get_collection()
        result = collection.update_one(
            {"config_key": "daily_quotes"},
            {
                "$set": {
                    "activo": activo,
                    "updated_at": datetime.now()
                }
            }
        )
        return result.modified_count > 0 or result.matched_count > 0
    except Exception as e:
        print(f"Error actualizando estado de citas: {e}")
        return False

def update_last_quote_time() -> bool:
    """
    Actualiza la última vez que se publicó una cita
    
    Returns:
        True si se actualizó correctamente
    """
    try:
        collection = get_collection()
        result = collection.update_one(
            {"config_key": "daily_quotes"},
            {
                "$set": {
                    "ultimo_envio": datetime.now(),
                    "updated_at": datetime.now()
                }
            }
        )
        return result.modified_count > 0 or result.matched_count > 0
    except Exception as e:
        print(f"Error actualizando tiempo de cita: {e}")
        return False

async def publish_quote(bot, channel_id: int = None):
    """
    Publica una cita en el canal (inglés y español como imágenes)
    
    Args:
        bot: Instancia del bot de Pyrogram
        channel_id: ID del canal (usa CHANNEL_ID por defecto)
    
    Returns:
        True si se publicó correctamente, False si no
    """
    target_channel = channel_id or CHANNEL_ID
    
    # Obtener cita de la API
    quote_data = get_quote_from_api()
    
    if not quote_data:
        print("[ERROR] No se pudo obtener la cita")
        return False
    
    quote_en = quote_data.get('q', '')
    author = quote_data.get('a', '')
    
    if not quote_en:
        print("[ERROR] Cita vacía")
        return False
    
    try:
        # Publicar cita en inglés (como imagen)
        success_en = await publish_quote_as_image(
            bot=bot,
            quote=quote_en,
            author=author,
            channel_id=target_channel
        )
        
        if success_en:
            print(f"[INFO] Cita en inglés publicada: {quote_en[:50]}...")
        
        # Esperar 5 segundos antes de publicar la traducción
        await asyncio.sleep(5)
        
        # Traducir al español
        quote_es = translate_text(quote_en, "es")
        
        # Publicar cita en español (como imagen)
        success_es = await publish_quote_as_image(
            bot=bot,
            quote=quote_es,
            author=author,
            channel_id=target_channel
        )
        
        if success_es:
            print(f"[INFO] Cita en español publicada: {quote_es[:50]}...")
        
        # Actualizar tiempo de última cita
        if success_en or success_es:
            update_last_quote_time()
        
        return success_en or success_es
        
    except Exception as e:
        print(f"Error publicando cita: {e}")
        return False

async def start_daily_quotes(bot):
    """
    Inicia la tarea de publicar citas cada 24 horas
    Lee el estado de MongoDB para determinar si debe iniciar
    Solo envía cita si han pasado al menos 24 horas desde la última
    
    Args:
        bot: Instancia del bot de Pyrogram
    """
    global _quote_task
    
    # Verificar si las citas están habilitadas en MongoDB
    if not is_daily_quotes_enabled():
        print("[INFO] Citas diarias desactivadas en configuración")
        return
    
    if _quote_task and not _quote_task.done():
        print("[WARN] La tarea de citas ya está ejecutándose")
        return
    
    async def daily_loop():
        """Loop que publica una cita cada 24 horas"""
        while True:
            try:
                # Verificar tiempo desde última publicación
                ultimo = get_last_quote_time()
                if ultimo:
                    tiempo_transcurrido = datetime.now() - ultimo
                    horas_transcurridas = tiempo_transcurrido.total_seconds() / 3600
                    
                    if horas_transcurridas < 8:
                        # Quedan horas para la próxima cita
                        horas_espera = 8 - horas_transcurridas
                        print(f"[INFO] Cita próxima en {horas_espera:.1f} horas")
                        await asyncio.sleep(horas_espera * 3600)
                        continue
                
                # Publicar cita
                await publish_quote(bot)
            except Exception as e:
                print(f"Error en loop de citas: {e}")
            
            # Esperar 24 horas (86400 segundos)
            await asyncio.sleep(8 * 3600)
    
    _quote_task = asyncio.create_task(daily_loop())
    print("[INFO] Tarea de citas diaria iniciada")

async def stop_daily_quotes():
    """
    Detiene la tarea de publicar citas diarias
    Actualiza MongoDB para reflejar el estado
    
    Returns:
        True si se detuvo correctamente, False si no
    """
    global _quote_task
    
    if _quote_task and not _quote_task.done():
        _quote_task.cancel()
        try:
            await _quote_task
        except asyncio.CancelledError:
            pass
        _quote_task = None
        print("[INFO] Tarea de citas diaria detenida")
        
        # Actualizar MongoDB
        set_daily_quotes_status(False)
        return True
    else:
        # Actualizar MongoDB de todas formas
        set_daily_quotes_status(False)
        return False

async def toggle_daily_quotes(bot) -> bool:
    """
    Activa o desactiva las citas diarias
    Lee/escribe el estado desde/hacia MongoDB
    
    Args:
        bot: Instancia del bot de Pyrogram
    
    Returns:
        True si quedaron activadas, False si se desactivaron
    """
    # Obtener estado actual
    activo = is_daily_quotes_enabled()
    
    # Toggle
    nuevo_estado = not activo
    set_daily_quotes_status(nuevo_estado)
    
    if nuevo_estado:
        # Iniciar tarea
        await start_daily_quotes(bot)
    else:
        # Detener tarea
        await stop_daily_quotes()
    
    return nuevo_estado

def is_daily_quotes_active() -> bool:
    """
    Verifica si la tarea de citas diarias está activa en memoria
    
    Returns:
        True si está activa, False si no
    """
    return _quote_task is not None and not _quote_task.done()

def get_quote_status() -> dict:
    """
    Obtiene el estado completo de las citas
    
    Returns:
        Dict con estado, última vez, etc.
    """
    return {
        "habilitado": is_daily_quotes_enabled(),
        "tarea_activa": is_daily_quotes_active(),
        "ultimo_envio": get_last_quote_time()
    }

# Funciones de utilidad para testing
def test_quote_image(
    quote: str = "La vida es lo que pasa mientras estás ocupado haciendo otros planes.",
    author: str = "John Lennon",
    background_path: str = None
):
    """
    Genera una imagen de prueba con una cita
    
    Args:
        quote: Texto de la cita
        author: Autor de la cita
        background_path: Ruta a imagen de fondo
    """
    img = create_quote_image(
        quote=quote,
        author=author,
        background_path=background_path or DEFAULT_BACKGROUND
    )
    
    output_path = save_quote_image(img, "quote_test.png")
    print(f"Imagen de prueba guardada en: {output_path}")
    
    return output_path
