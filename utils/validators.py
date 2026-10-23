# =============================================================================
# MÓDULO DE VALIDADORES - Titan Bot
# =============================================================================
# Funciones de validación para inputs del bot
# =============================================================================

import re
from typing import Optional, Tuple, List, Union
from pyrogram.types import Message
from utils.constants import ValidationPatterns


def validate_url(url: str) -> bool:
    """
    Valida si una URL es válida
    
    Args:
        url: URL a validar
        
    Returns:
        True si es válida, False en caso contrario
    """
    if not url or not isinstance(url, str):
        return False
    
    pattern = ValidationPatterns.URL.value
    return bool(re.match(pattern, url.strip()))


def validate_telegram_id(chat_id: Union[str, int]) -> Optional[int]:
    """
    Valida y convierte un ID de Telegram
    
    Args:
        chat_id: ID a validar (string o int)
        
    Returns:
        ID como entero si es válido, None en caso contrario
    """
    try:
        if isinstance(chat_id, int):
            return chat_id
        
        if isinstance(chat_id, str):
            chat_id = chat_id.strip()
            pattern = ValidationPatterns.TELEGRAM_ID.value
            if re.match(pattern, chat_id):
                return int(chat_id)
    except (ValueError, TypeError):
        pass
    
    return None


def validate_username(username: str) -> Optional[str]:
    """
    Valida un nombre de usuario de Telegram
    
    Args:
        username: Nombre de usuario a validar
        
    Returns:
        Username limpio (con @) si es válido, None en caso contrario
    """
    if not username or not isinstance(username, str):
        return None
    
    username = username.strip()
    
    # Remover @ si está presente
    if username.startswith('@'):
        username = username[1:]
    
    pattern = ValidationPatterns.USERNAME.value
    # Ajustar patrón para que no requiera @ al inicio
    pattern = pattern.replace('^@', '^')
    
    if re.match(pattern, username):
        return f"@{username}"
    
    return None


def extract_urls_from_text(text: str, domain: Optional[str] = None) -> List[str]:
    """
    Extrae URLs válidas de un texto
    
    Args:
        text: Texto a analizar
        domain: Dominio específico a buscar (opcional)
        
    Returns:
        Lista de URLs válidas encontradas
    """
    if not text or not isinstance(text, str):
        return []
    
    if domain:
        # Construir patrón para dominio específico
        pattern = rf'https?://[^\s]*{re.escape(domain)}[^\s]*'
    else:
        pattern = r'https?://[^\s]+'
    
    urls = re.findall(pattern, text)
    
    # Filtrar solo URLs válidas
    return [url for url in urls if validate_url(url)]


def validate_positive_integer(value: Union[str, int], min_val: int = 1, max_val: int = None) -> Optional[int]:
    """
    Valida que un valor sea un entero positivo dentro de un rango
    
    Args:
        value: Valor a validar
        min_val: Valor mínimo permitido
        max_val: Valor máximo permitido (None = sin límite)
        
    Returns:
        Entero si es válido, None en caso contrario
    """
    try:
        if isinstance(value, str):
            value = int(value.strip())
        elif not isinstance(value, int):
            return None
        
        if value < min_val:
            return None
        
        if max_val is not None and value > max_val:
            return None
        
        return value
    except (ValueError, TypeError):
        return None


def parse_command_args(message: Message, expected_count: int) -> Tuple[bool, List[str], str]:
    """
    Parsea argumentos de un comando
    
    Args:
        message: Mensaje de Pyrogram
        expected_count: Número esperado de argumentos
        
    Returns:
        Tupla (éxito, lista_de_argumentos, mensaje_de_error)
    """
    if not message or not hasattr(message, 'text'):
        return False, [], "Mensaje inválido"
    
    parts = message.text.split(maxsplit=expected_count)
    
    if len(parts) < 2:  # Al menos comando + 1 argumento
        return False, [], f"Se requieren {expected_count} argumentos"
    
    args = parts[1:]  # Excluir el comando
    
    if len(args) != expected_count:
        return False, [], f"Se requieren exactamente {expected_count} argumentos, se recibieron {len(args)}"
    
    return True, args, ""


def validate_channel_id(channel_id: Union[str, int]) -> Tuple[bool, Optional[int], str]:
    """
    Valida un ID de canal de Telegram
    
    Args:
        channel_id: ID del canal
        
    Returns:
        Tupla (es_válido, ID_procesado, mensaje_de_error)
    """
    validated = validate_telegram_id(channel_id)
    
    if validated is None:
        return False, None, "ID de canal inválido. Debe ser un número entero"
    
    # Los canales suelen tener IDs negativos largos
    # Pero aceptamos cualquier entero válido
    return True, validated, ""


def is_owner(user_id: int, owner_ids: List[int]) -> bool:
    """
    Verifica si un usuario es propietario
    
    Args:
        user_id: ID del usuario a verificar
        owner_ids: Lista de IDs de propietarios
        
    Returns:
        True si es propietario, False en caso contrario
    """
    if not isinstance(user_id, int) or not isinstance(owner_ids, list):
        return False
    
    return user_id in owner_ids


def sanitize_filename(filename: str) -> str:
    """
    Sanitiza un nombre de archivo eliminando caracteres inválidos
    
    Args:
        filename: Nombre original del archivo
        
    Returns:
        Nombre sanitizado
    """
    if not filename or not isinstance(filename, str):
        return "default_file"
    
    # Caracteres inválidos en Windows/Linux
    invalid_chars = r'[<>:"/\\|?*]'
    cleaned = re.sub(invalid_chars, '_', filename)
    
    # Remover espacios al final
    cleaned = cleaned.rstrip(' .')
    
    # Nombres reservados en Windows
    reserved_names = {'CON', 'PRN', 'AUX', 'NUL', 
                      'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
                      'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'}
    
    if cleaned.upper() in reserved_names:
        cleaned += '_file'
    
    return cleaned if cleaned else "default_file"


def validate_file_size(size_bytes: int, max_mb: int = 2000) -> Tuple[bool, str]:
    """
    Valida el tamaño de un archivo
    
    Args:
        size_bytes: Tamaño en bytes
        max_mb: Tamaño máximo en megabytes
        
    Returns:
        Tupla (es_válido, mensaje_de_error)
    """
    if not isinstance(size_bytes, (int, float)) or size_bytes <= 0:
        return False, "Tamaño de archivo inválido"
    
    max_bytes = max_mb * 1024 * 1024
    
    if size_bytes > max_bytes:
        return False, f"Archivo demasiado grande ({size_bytes / (1024*1024):.1f} MB). Máximo: {max_mb} MB"
    
    return True, ""
