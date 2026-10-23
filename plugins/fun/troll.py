# =============================================================================
# MÓDULO DE TROLL PARA TITAN BOT
# =============================================================================
# Conexión a MongoDB: ver config.py (MONGO_URI)
# Base de datos: TITAN
# Colección: Trolls
# =============================================================================

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from datetime import datetime
import os

# Importar configuración desde config.py
from utils.config import MONGO_URI, MONGO_DB_NAME

# Configuración desde config.py
DB_NAME = MONGO_DB_NAME
COLLECTION_NAME = "Trolls"

# Cliente MongoDB (lazy initialization)
_client = None
_collection = None

def get_collection():
    """Inicializa y retorna la conexión a MongoDB"""
    global _client, _collection
    
    if _client is None:
        _client = MongoClient(MONGO_URI)
        _db = _client[MONGO_DB_NAME]
        _collection = _db[COLLECTION_NAME]
        
        # Crear índice compuesto user_id + chat_id para búsquedas rápidas por grupo
        # Usar nombre específico para evitar conflictos con índice único existente
        _collection.create_index([("user_id", 1), ("chat_id", 1)], name="troll_user_chat_idx")
    
    return _collection

# Estado en memoria (para troll global - backward compatibility)
ID_GRUPO_OBJETIVO = -1002509194290
RANDOM = {"activo": False}
UF = {"activo": False}

def init_db():
    """Inicializa la base de datos creando la colección si no existe"""
    try:
        collection = get_collection()
        # Verificar conexión
        _client.admin.command('ping')
        print("✅ MongoDB conectado correctamente")
        return True
    except Exception as e:
        print(f"❌ Error conectando a MongoDB: {e}")
        return False

# =============================================================================
# FUNCIONES DEL MÓDULO DE TROLL
# =============================================================================

async def add_troll(user_id: int, chat_id: int, texto: str) -> bool:
    """
    Agrega o actualiza un troll en la base de datos para un grupo específico
    
    Args:
        user_id: ID del usuario a trollear
        chat_id: ID del grupo/chat
        texto: Mensaje de troll
    
    Returns:
        True si se agregó correctamente, False si hubo error
    """
    try:
        collection = get_collection()
        
        # Upsert: actualiza si existe, inserta si no
        result = collection.update_one(
            {"user_id": user_id, "chat_id": chat_id},
            {
                "$set": {
                    "user_id": user_id,
                    "chat_id": chat_id,
                    "mensaje": texto,
                    "activo": True,
                    "updated_at": datetime.now()
                },
                "$setOnInsert": {
                    "created_at": datetime.now()
                }
            },
            upsert=True
        )
        
        return True
    except DuplicateKeyError:
        # El índice único está causando problemas, intentar actualizar de todas formas
        try:
            collection = get_collection()
            result = collection.update_one(
                {"user_id": user_id, "chat_id": chat_id},
                {
                    "$set": {
                        "user_id": user_id,
                        "chat_id": chat_id,
                        "mensaje": texto,
                        "activo": True,
                        "updated_at": datetime.now()
                    }
                }
            )
            return True
        except Exception as e:
            print(f"Error add_troll (retry): {e}")
            return False
    except Exception as e:
        print(f"Error add_troll: {e}")
        return False

async def del_troll(user_id: int, chat_id: int = None) -> bool:
    """
    Elimina un troll de la base de datos
    
    Args:
        user_id: ID del usuario a eliminar
        chat_id: ID del grupo/chat (opcional, si no se especifica elimina todos los trolls del usuario)
                 Si es 0, elimina el troll global del usuario
    
    Returns:
        True si se eliminó correctamente, False si no existe o hubo error
    """
    try:
        collection = get_collection()
        
        if chat_id is not None:
            result = collection.delete_one({"user_id": user_id, "chat_id": chat_id})
        else:
            result = collection.delete_many({"user_id": user_id})
        
        return result.deleted_count > 0
    except Exception as e:
        print(f"Error del_troll: {e}")
        return False

async def get_trolls(chat_id: int = None) -> list:
    """
    Obtiene todos los trolls de la base de datos, opcionalmente filtrados por grupo
    
    Args:
        chat_id: ID del grupo (opcional). Si es 0, obtiene trolls globales.
    
    Returns:
        Lista de diccionarios con la información de cada troll
    """
    try:
        collection = get_collection()
        
        if chat_id is not None:
            trolls = list(collection.find({"chat_id": chat_id}, {"_id": 0}))
        else:
            trolls = list(collection.find({}, {"_id": 0}))
        
        return trolls
    except Exception as e:
        print(f"Error get_trolls: {e}")
        return []

async def toggle_trolls() -> bool:
    """
    Activa o desactiva todos los trolls
    
    Returns:
        True si quedan activos, False si se desactivaron
    """
    try:
        collection = get_collection()
        
        # Contar cuántos están activos
        activos = collection.count_documents({"activo": True})
        
        if activos > 0:
            # Desactivar todos
            collection.update_many({}, {"$set": {"activo": False}})
            return False
        else:
            # Activar todos
            collection.update_many({}, {"$set": {"activo": True}})
            return True
    except Exception as e:
        print(f"Error toggle_trolls: {e}")
        return False

async def is_troll_active(user_id: int, chat_id: int) -> tuple:
    """
    Verifica si un usuario tiene troll activo en un grupo específico y retorna su mensaje
    
    Args:
        user_id: ID del usuario a verificar
        chat_id: ID del grupo/chat
    
    Returns:
        (activo: bool, mensaje: str)
    """
    try:
        collection = get_collection()
        troll = collection.find_one({"user_id": user_id, "chat_id": chat_id})
        if troll:
            activo = troll.get("activo", False)
            mensaje = troll.get("mensaje", "")
            # Depuración
            #print(f"[TROLL DEBUG] user_id={user_id}, chat_id={chat_id}, activo={activo}, mensaje={mensaje}")
            return activo, mensaje
        # Depuración
        #print(f"[TROLL DEBUG] No se encontró troll para user_id={user_id}, chat_id={chat_id}")
        return False, ""
    except Exception as e:
        print(f"Error is_troll_active: {e}")
        return False, ""

async def del_trolls_by_chat(chat_id: int) -> int:
    """
    Elimina todos los trolls de un grupo específico
    
    Args:
        chat_id: ID del grupo/chat
    
    Returns:
        Número de trolls eliminados
    """
    try:
        collection = get_collection()
        result = collection.delete_many({"chat_id": chat_id})
        return result.deleted_count
    except Exception as e:
        print(f"Error del_trolls_by_chat: {e}")
        return 0

async def set_troll_status(user_id: int, chat_id: int, activo: bool) -> bool:
    """
    Activa o desactiva un troll específico en un grupo
    
    Args:
        user_id: ID del usuario
        chat_id: ID del grupo/chat
        activo: True para activar, False para desactivar
    
    Returns:
        True si se actualizó correctamente
    """
    try:
        collection = get_collection()
        result = collection.update_one(
            {"user_id": user_id, "chat_id": chat_id},
            {"$set": {"activo": activo, "updated_at": datetime.now()}}
        )
        return result.modified_count > 0 or result.matched_count > 0
    except Exception as e:
        print(f"Error set_troll_status: {e}")
        return False


# =============================================================================
# MANEJO DE MENSAJES (para integración con bot.py)
# =============================================================================

async def check_and_respond(client, message, groq_session=None, dividir_respuesta_func=None):
    """
    Verifica si el mensaje es de un troll y responde automáticamente
    
    Args:
        client: Cliente de Pyrogram
        message: Mensaje entrante
        groq_session: Sesión de Groq (opcional, para respuestas con IA)
        dividir_respuesta_func: Función para dividir respuestas largas (opcional)
    
    Returns:
        True si respondió, False si no
    """
    if not message.from_user:
        return False
    
    if not message.chat:
        return False
    
    user_id = message.from_user.id
    chat_id = message.chat.id
    activo, texto = await is_troll_active(user_id, chat_id)
    
    if activo and texto:
        await message.reply(texto)
        return True
    
    return False


# =============================================================================
# FUNCIONES DE COMPATIBILIDAD (para backward compatibility)
# =============================================================================

async def add_troll_global(user_id: int, texto: str) -> bool:
    """
    Agrega un troll global (para compatibilidad con versiones anteriores)
    Usa chat_id = 0 como indicador de troll global
    """
    return await add_troll(user_id, 0, texto)


async def del_troll_global(user_id: int) -> bool:
    """
    Elimina un troll global (para compatibilidad con versiones anteriores)
    Elimina solo el troll con chat_id = 0 (global)
    """
    return await del_troll(user_id, 0)


async def get_trolls_global() -> list:
    """
    Obtiene todos los trolls globales (para compatibilidad con versiones anteriores)
    Solo devuelve trolls con chat_id = 0
    """
    try:
        collection = get_collection()
        trolls = list(collection.find({"chat_id": 0}, {"_id": 0}))
        return trolls
    except Exception as e:
        print(f"Error get_trolls_global: {e}")
        return []


async def is_troll_active_global(user_id: int) -> tuple:
    """
    Verifica si un usuario tiene troll global activo (para compatibilidad)
    """
    return await is_troll_active(user_id, 0)
