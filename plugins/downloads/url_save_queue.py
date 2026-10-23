# =============================================================================
# Módulo de base de datos para URL Save Queue
# Persistencia MongoDB para continuar tareas después de reinicios
# =============================================================================

from pymongo import MongoClient
from datetime import datetime
from typing import Optional, Dict, Any, List
import os
from utils.config import MONGO_URI, MONGO_DB_NAME
from utils.helper import progress_callback, progress_callback_sync, create_progress_bar


def format_duration(seconds: float) -> str:
    """Formatea segundos a formato HH:MM:SS.mm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:05.2f}"

# Cliente MongoDB (lazy initialization)
_client = None
_collection = None

# Estados de tarea
TASK_STATUS = {
    "PENDING": "pending",
    "PROCESSING": "processing", 
    "COMPLETED": "completed",
    "FAILED": "failed",
    "PAUSED": "paused",
    "CANCELLED": "cancelled"
}

def get_collection():
    """Inicializa y retorna la conexión a MongoDB"""
    global _client, _collection
    
    if _client is None:
        print("[DEBUG] Inicializando conexión MongoDB para URL Save...")
        _client = MongoClient(MONGO_URI)
    
    if _collection is None:
        db = _client[MONGO_DB_NAME]
        _collection = db["url_save_queue"]
        # Crear índices para mejor rendimiento
        _collection.create_index("status")
        _collection.create_index("created_at")
    
    return _collection

def init_db() -> bool:
    """Inicializa la base de datos y verifica conexión"""
    try:
        collection = get_collection()
        _client.admin.command('ping')
        print("✅ MongoDB URL Save Queue conectado correctamente")
        return True
    except Exception as e:
        print(f"❌ Error conectando a MongoDB URL Save: {e}")
        return False

def create_task(link: str, count: int, target_channel: int, target_topic: Optional[int] = None, 
                    source_chat_id: Optional[int] = None, source_message_id: Optional[int] = None,
                    media_only: bool = False) -> str:
    """Crea una nueva tarea en la cola y retorna su ID"""
    collection = get_collection()
    
    task = {
        "link": link,
        "count": count,
        "target_channel": target_channel,
        "target_topic": target_topic,
        "media_only": media_only,
        "status": TASK_STATUS["PENDING"],
        "processed_count": 0,
        "last_message_id": None,
        "source_chat_id": source_chat_id,
        "source_message_id": source_message_id,
        "error_message": None,
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }
    
    result = collection.insert_one(task)
    return str(result.inserted_id)

def get_pending_tasks(limit: int = 0) -> List[Dict[str, Any]]:
    """
    Obtiene todas las tareas pendientes y en procesamiento (incluyendo canceladas)

    Args:
        limit: Límite de tareas a obtener (0 = sin límite)
    """
    collection = get_collection()
    query = {
        "status": {"$in": [TASK_STATUS["PENDING"], TASK_STATUS["PROCESSING"], TASK_STATUS["CANCELLED"]]}
    }
    cursor = collection.find(query).sort("created_at", 1)
    if limit > 0:
        cursor = cursor.limit(limit)
    return list(cursor)

def get_task_by_id(task_id: str) -> Optional[Dict[str, Any]]:
    """Obtiene una tarea por su ID"""
    from bson import ObjectId
    collection = get_collection()
    return collection.find_one({"_id": ObjectId(task_id)})

def get_task_by_link(link: str) -> Optional[Dict[str, Any]]:
    """Obtiene una tarea existente por su enlace (no completada ni fallida)"""
    collection = get_collection()
    return collection.find_one({
        "link": link,
        "status": {"$in": [TASK_STATUS["PENDING"], TASK_STATUS["PROCESSING"], TASK_STATUS["PAUSED"]]}
    })

def update_task_status(task_id: str, status: str, processed_count: Optional[int] = None, 
                       last_message_id: Optional[int] = None, error_message: Optional[str] = None):
    """Actualiza el estado de una tarea"""
    from bson import ObjectId
    collection = get_collection()
    
    update_data = {
        "status": status,
        "updated_at": datetime.now()
    }
    
    if processed_count is not None:
        update_data["processed_count"] = processed_count
    if last_message_id is not None:
        update_data["last_message_id"] = last_message_id
    if error_message is not None:
        update_data["error_message"] = error_message
    
    collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": update_data}
    )

def update_task_progress(task_id: str, processed_count: int, last_message_id: int):
    """Actualiza el progreso de una tarea (para guardar estado frecuentemente)"""
    from bson import ObjectId
    collection = get_collection()
    
    collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {
            "processed_count": processed_count,
            "last_message_id": last_message_id,
            "updated_at": datetime.now(),
            "status": TASK_STATUS["PROCESSING"]
        }}
    )

def mark_task_completed(task_id: str):
    """Marca una tarea como completada"""
    update_task_status(task_id, TASK_STATUS["COMPLETED"])

def mark_task_failed(task_id: str, error_message: str):
    """Marca una tarea como fallida"""
    update_task_status(task_id, TASK_STATUS["FAILED"], error_message=error_message)

def mark_task_paused(task_id: str):
    """Marca una tarea como pausada"""
    update_task_status(task_id, TASK_STATUS["PAUSED"])

def delete_task(task_id: str):
    """Elimina una tarea de la cola"""
    from bson import ObjectId
    collection = get_collection()
    collection.delete_one({"_id": ObjectId(task_id)})

def get_queue_status() -> Dict[str, int]:
    """Obtiene el estado de la cola"""
    collection = get_collection()
    
    return {
        "pending": collection.count_documents({"status": TASK_STATUS["PENDING"]}),
        "processing": collection.count_documents({"status": TASK_STATUS["PROCESSING"]}),
        "completed": collection.count_documents({"status": TASK_STATUS["COMPLETED"]}),
        "failed": collection.count_documents({"status": TASK_STATUS["FAILED"]}),
        "paused": collection.count_documents({"status": TASK_STATUS["PAUSED"]}),
        "cancelled": collection.count_documents({"status": TASK_STATUS["CANCELLED"]}),
        "total": collection.count_documents({})
    }

def cancel_task(task_id: str):
    """Marca una tarea como cancelada y la elimina de la cola de procesamiento"""
    from bson import ObjectId
    collection = get_collection()
    
    # Marcar como cancelada en MongoDB
    collection.update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {
            "status": TASK_STATUS["CANCELLED"],
            "updated_at": datetime.now()
        }}
    )
    print(f"[URL Save Queue] Tarea {task_id} marcada como cancelada")
    
    # Activar evento de cancelación para interrumpir operaciones en progreso
    if task_id in url_save_queue._cancel_events:
        url_save_queue._cancel_events[task_id].set()
        print(f"[URL Save Queue] Evento de cancelación activado para tarea {task_id}")
    
    # Eliminar de la cola de procesamiento si está allí
    if task_id in url_save_queue._tasks_in_queue:
        url_save_queue._tasks_in_queue.remove(task_id)
        print(f"[URL Save Queue] Tarea {task_id} eliminada de _tasks_in_queue")
    
    # Si es la tarea actual, no se puede eliminar directamente del queue,
    # pero el worker verificará el estado en el siguiente ciclo

def cancel_all_tasks():
    """Cancela todas las tareas pendientes y en procesamiento"""
    collection = get_collection()
    
    # Obtener todas las tareas pendientes y en procesamiento
    tasks_to_cancel = list(collection.find(
        {"status": {"$in": [TASK_STATUS["PENDING"], TASK_STATUS["PROCESSING"]]}},
        {"_id": 1}
    ))
    
    # Marcar como canceladas en MongoDB
    result = collection.update_many(
        {"status": {"$in": [TASK_STATUS["PENDING"], TASK_STATUS["PROCESSING"]]}},
        {"$set": {
            "status": TASK_STATUS["CANCELLED"],
            "updated_at": datetime.now()
        }}
    )
    print(f"[URL Save Queue] {result.modified_count} tareas canceladas")
    
    # Activar eventos de cancelación para interrumpir operaciones en progreso
    for task in tasks_to_cancel:
        task_id = str(task["_id"])
        if task_id in url_save_queue._cancel_events:
            url_save_queue._cancel_events[task_id].set()
            print(f"[URL Save Queue] Evento de cancelación activado para tarea {task_id}")
    
    # Eliminar todas de la cola de procesamiento
    for task in tasks_to_cancel:
        task_id = str(task["_id"])
        if task_id in url_save_queue._tasks_in_queue:
            url_save_queue._tasks_in_queue.remove(task_id)
    
    print(f"[URL Save Queue] {len(tasks_to_cancel)} tareas eliminadas de _tasks_in_queue")
    return result.modified_count

def clear_completed_tasks():
    """Elimina todas las tareas completadas"""
    collection = get_collection()
    collection.delete_many({"status": TASK_STATUS["COMPLETED"]})

def delete_all_tasks():
    """Elimina todas las tareas de la base de datos"""
    collection = get_collection()
    collection.delete_many({})
    print("[URL Save Queue] Todas las tareas eliminadas")

# =============================================================================
# Clase de Cola Asíncrona para URL Save
# =============================================================================

import asyncio
from typing import Optional, Callable
from datetime import datetime
import re

class URLSaveQueue:
    """Cola asíncrona para procesar tareas de URL Save"""
    
    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue()
        self._processing = False
        self._current_task: Optional[str] = None
        self._worker_task: Optional[asyncio.Task] = None
        self._progress_callback: Optional[Callable] = None
        self._client = None  # Cliente de Pyrogram
        self._tasks_in_queue: set = set()  # Rastrear tareas en cola
        self._cancel_events: Dict[str, asyncio.Event] = {}  # Eventos de cancelación por task_id
    
    def set_client(self, client):
        """Establece el cliente de Pyrogram"""
        self._client = client
    
    def set_progress_callback(self, callback: Callable):
        """Establece el callback para reportar progreso"""
        self._progress_callback = callback
    
    async def add_task(self, task_id: str):
        """Agrega una tarea a la cola (si no está ya en cola o procesamiento)"""
        # Verificar si la tarea ya está en la cola o en procesamiento
        if task_id in self._tasks_in_queue:
            print(f"[URL Save Queue] Tarea {task_id} ya está en cola, omitiendo")
            return
        
        # Verificar si la tarea está en procesamiento actualmente
        if self._current_task == task_id:
            print(f"[URL Save Queue] Tarea {task_id} ya está en procesamiento, omitiendo")
            return
        
        # Crear evento de cancelación para esta tarea
        self._cancel_events[task_id] = asyncio.Event()
        
        self._tasks_in_queue.add(task_id)
        await self._queue.put(task_id)
        print(f"[URL Save Queue] Tarea {task_id} agregada a la cola")
    
    async def start(self):
        """Inicia el worker de procesamiento"""
        if self._processing:
            return
        
        self._processing = True
        self._worker_task = asyncio.create_task(self._worker())
        print("[URL Save Queue] Worker iniciado")
    
    async def stop(self):
        """Detiene el worker de procesamiento"""
        self._processing = False
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        print("[URL Save Queue] Worker detenido")
    
    async def _worker(self):
        """Worker que procesa las tareas de la cola"""
        from plugins.downloads.url_save_queue import (
            get_task_by_id, update_task_progress, mark_task_completed, 
            mark_task_failed, TASK_STATUS
        )
        
        while self._processing:
            try:
                # Obtener tarea de la cola con timeout
                task_id = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            
            self._current_task = task_id
            print(f"[URL Save Queue] Procesando tarea {task_id}")
            
            # Actualizar estado a procesamiento
            update_task_status(task_id, TASK_STATUS["PROCESSING"])
            
            try:
                task = get_task_by_id(task_id)
                if not task:
                    print(f"[URL Save Queue] Tarea {task_id} no encontrada")
                    continue
                
                # Verificar si la tarea fue cancelada
                if task.get('status') == TASK_STATUS["CANCELLED"]:
                    print(f"[URL Save Queue] Tarea {task_id} cancelada, saltando...")
                    continue
                
                # Obtener el cliente de Pyrogram
                if not self._client:
                    print(f"[URL Save Queue] Cliente de Pyrogram no disponible")
                    mark_task_failed(task_id, "Cliente de Pyrogram no disponible")
                    continue
                
                # Obtener evento de cancelación para esta tarea
                cancel_event = self._cancel_events.get(task_id)
                
                # Procesar la tarea con el cliente y evento de cancelación
                success = await process_url_save_task(
                    task, 
                    self._client,
                    self._progress_callback,
                    cancel_event
                )
                
                if success:
                    mark_task_completed(task_id)
                    print(f"[URL Save Queue] Tarea {task_id} completada")
                else:
                    mark_task_failed(task_id, "Error en el procesamiento")
                    print(f"[URL Save Queue] Tarea {task_id} fallida")
                    
            except Exception as e:
                print(f"[URL Save Queue] Error procesando tarea {task_id}: {e}")
                mark_task_failed(task_id, str(e))
            
            finally:
                # Remover de las tareas en cola
                if task_id in self._tasks_in_queue:
                    self._tasks_in_queue.remove(task_id)
                # Limpiar evento de cancelación
                if task_id in self._cancel_events:
                    del self._cancel_events[task_id]
                self._current_task = None
                self._queue.task_done()
    
    def get_status(self) -> dict:
        """Retorna el estado de la cola"""
        return {
            "processing": self._processing,
            "queue_size": self._queue.qsize(),
            "current_task": self._current_task
        }

# Instancia global de la cola
url_save_queue = URLSaveQueue()

async def add_task(task_id: str):
    """Agrega una tarea a la cola (función independiente)"""
    await url_save_queue.add_task(task_id)

def get_queue_status() -> dict:
    """Retorna el estado de la cola (función independiente)"""
    return url_save_queue.get_status()

def get_all_tasks() -> List[Dict[str, Any]]:
    """Obtiene todas las tareas"""
    collection = get_collection()
    return list(collection.find({}).sort("created_at", -1))

# =============================================================================
# Funciones de procesamiento de URL Save
# =============================================================================

async def process_url_save_task(task: dict, client=None, progress_callback: Optional[Callable] = None, cancel_event: Optional[asyncio.Event] = None):
    """
    Procesa una tarea de URL Save
    
    Args:
        task: Diccionario con los datos de la tarea
        client: Cliente de Pyrogram para realizar operaciones
        progress_callback: Función opcional para reportar progreso
        cancel_event: Evento de asyncio para verificar cancelación
    
    Returns:
        True si el procesamiento fue exitoso, False otherwise
    """
    import os
    import re
    import asyncio
    from datetime import datetime
    
    from plugins.downloads.url_save_queue import (
        update_task_progress, update_task_status, get_task_by_id, TASK_STATUS
    )
    from utils.config import TARGET_CHANNEL
    from utils.helper import get_video_info
    from utils.cleaner import limpiar_caption, limpiar_nombre_archivo
    try:
        import ffmpeg
    except ImportError:
        ffmpeg = None
    
    try:
        from plugins.media.lacartoon import determine_media_type
    except ImportError:
        def determine_media_type(path):
            ext = os.path.splitext(path)[1].lower()
            if ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']:
                return "photo"
            elif ext in ['.mp4', '.avi', '.mov', '.mkv']:
                return "video"
            elif ext in ['.mp3', '.wav', '.ogg']:
                return "audio"
            return "document"
    
    link = task["link"]
    count = task["count"]
    
    target_channel = task["target_channel"]
    if isinstance(target_channel, dict) and "$numberLong" in target_channel:
        target_channel = int(target_channel["$numberLong"])
    elif isinstance(target_channel, str):
        target_channel = int(target_channel)
    
    target_topic = task.get("target_topic")
    media_only = task.get("media_only", False)
    task_id = str(task["_id"])
    
    # Obtener progreso anterior (para reanudar)
    processed_count = task.get("processed_count", 0)
    source_chat_id = task.get("source_chat_id")
    print(f"[DEBUG] source_chat_id raw: {source_chat_id} (type: {type(source_chat_id)})")
    if isinstance(source_chat_id, dict) and "$numberLong" in source_chat_id:
        source_chat_id = int(source_chat_id["$numberLong"])
    elif isinstance(source_chat_id, str):
        source_chat_id = int(source_chat_id)
    print(f"[DEBUG] source_chat_id converted: {source_chat_id}")
    source_message_id = task.get("source_message_id")
    
    # Mensaje de estado para enviar progreso
    status_message = None
    progress_message_id = None
    progress_message_chat = None
    last_progress_update = 0
    
    async def save_progress(success_count, current_msg_id, current_file_name=None):
        nonlocal last_progress_update, progress_message_id, progress_message_chat
        update_task_progress(task_id, success_count, current_msg_id)
        
        current_time = asyncio.get_event_loop().time()
        if current_time - last_progress_update < 5:
            return
        
        last_progress_update = current_time
        
        print(f"[DEBUG] save_progress called - source_chat_id: {source_chat_id}, success_count: {success_count}")
        if source_chat_id:
            nonlocal progress_message_id, progress_message_chat
            try:
                progress_text = f"![⏳](tg://emoji?id=5258258882022612173) **Progreso:** `{success_count}/{count}`\n"
                
                if current_file_name:
                    file_name_short = current_file_name + "..." if len(current_file_name) > 30 else current_file_name
                    progress_text += f"![📄](tg://emoji?id=5258289810082111221) **Archivo:** `{file_name_short}`\n"
                
                progress_text += f"![🔗](tg://emoji?id=5258330865674494479) **Último msg:** `{current_msg_id}`\n"
                progress_text += f"![🎭](tg://emoji?id=5258330865674494479) **Tarea:** `{task_id}...`"
                
                if progress_message_id is None:
                    msg = await client.send_message(source_chat_id, progress_text)
                    progress_message_id = msg.id
                    progress_message_chat = source_chat_id
                else:
                    await client.edit_message_text(progress_message_chat, progress_message_id, progress_text)
            except Exception as e:
                print(f"[URL Save] Error actualizando progreso: {e}")
    
    # Patrones para diferentes tipos de enlaces
    private_with_topic = r"https?://t\.me/c/(\d+)/(\d+)/(\d+)"
    private_pattern = r"https?://t\.me/c/(\d+)/(\d+)"
    public_pattern = r"https?://t\.me/([\w\d_]+)/(\d+)"
    bot_pattern = r"https?://t\.me/b/([\w\d_]+)/(\d+)"
    
    chat_id = None
    message_id = None
    topic_id = None
    
    if re.match(private_with_topic, link):
        match = re.match(private_with_topic, link)
        chat_id = int("-100" + match.group(1))
        message_id = int(match.group(3))
        topic_id = int(match.group(2))
    elif re.match(private_pattern, link):
        match = re.match(private_pattern, link)
        chat_id = int("-100" + match.group(1))
        message_id = int(match.group(2))
    elif re.match(public_pattern, link):
        match = re.match(public_pattern, link)
        chat_id = match.group(1)
        message_id = int(match.group(2))
    elif re.match(bot_pattern, link):
        match = re.match(bot_pattern, link)
        chat_id = match.group(1)
        message_id = int(match.group(2))
    else:
        print(f"[URL Save] Enlace no válido: {link}")
        return False
    
    # Contadores
    success_count = processed_count
    error_count = 0
    total_messages = count
    start_time = datetime.now()
    
    # Iniciar desde el mensaje donde se quedó
    start_index = processed_count
    
    print(f"[URL Save] Reanudando tarea {task_id} desde el mensaje {start_index}")
    
    # Eliminar mensaje de progreso anterior si existe (al reanudar tarea)
    if source_chat_id and task.get('last_message_id'):
        try:
            await client.delete_messages(source_chat_id, task.get('last_message_id'))
            print(f"[URL Save] Mensaje de progreso anterior eliminado: {task.get('last_message_id')}")
        except Exception as e:
            print(f"[URL Save] Error eliminando mensaje de progreso anterior: {e}")
    
    # Enviar mensaje inicial de progreso ANTES de empezar el loop
    if source_chat_id:
        try:
            initial_text = (
                f"![🚀](tg://emoji?id=5258043150110301407) **Iniciando tarea de guardado**\n"
                f"![⏳](tg://emoji?id=5258258882022612173) **Total:** `{count}` mensajes\n"
                f"![🎭](tg://emoji?id=5258330865674494479) **Tarea:** `{task_id}...`\n\n"
                f"Procesando..."
            )
            status_message = await client.send_message(source_chat_id, initial_text)
            progress_message_id = status_message.id
            progress_message_chat = source_chat_id
            print(f"[URL Save] Mensaje inicial de progreso creado: {progress_message_id}")
        except Exception as e:
            print(f"[URL Save] Error enviando mensaje inicial: {e}")
    
    for i in range(start_index, count):
        try:
            # Verificar si la tarea fue cancelada
            current_task = get_task_by_id(task_id)
            if current_task and current_task.get('status') == TASK_STATUS["CANCELLED"]:
                print(f"[URL Save] Tarea {task_id} cancelada por usuario")
                return False
            
            # Pausa para evitar flood - 2 segundos entre cada mensaje
            if success_count > 0:
                await asyncio.sleep(2)

            current_message_id = message_id + i
            msg = await client.get_messages(chat_id, current_message_id)

            if not msg:
                error_count += 1
                continue
            
            # Si no hay media y no hay texto, saltar
            if not msg.media and not (msg.text or msg.caption):
                continue
            
            # Si media_only=True, solo procesar mensajes con multimedia
            if media_only and not msg.media:
                continue

            # Verificar si es un álbum (múltiples medios en un mensaje)
            grouped_id = msg.media_group_id if hasattr(msg, 'media_group_id') else None
            
            # Si tiene grouped_id, es parte de un álbum - recolectar todos los mensajes del grupo
            album_messages = []
            if grouped_id:
                # Buscar mensajes relacionados en el historial
                try:
                    async for historical_msg in client.get_chat_history(msg.chat.id, limit=50):
                        if hasattr(historical_msg, 'media_group_id') and historical_msg.media_group_id == grouped_id:
                            album_messages.append(historical_msg)
                        if len(album_messages) >= 10:  # Límite de seguridad
                            break
                except Exception as e:
                    print(f"[URL Save] Error recolectando álbum: {e}")
                
                # Si ya procesamos este grupo, saltar
                if album_messages and album_messages[0].id < current_message_id - len(album_messages):
                    # Ya fue procesado, continuar
                    pass
                elif album_messages:
                    # Procesar el álbum completo
                    album_file_names = []
                    media_group = []
                    for album_msg in album_messages:
                        if album_msg.media:
                            media_path = await client.download_media(album_msg)
                            if media_path:
                                # Guardar nombre para progreso
                                album_file_names.append(os.path.basename(media_path))
                                
                                # Limpiar nombre
                                nombre_original = os.path.basename(media_path)
                                nombre_limpio = limpiar_nombre_archivo(nombre_original)
                                if nombre_original != nombre_limpio:
                                    nuevo_path = os.path.join(os.path.dirname(media_path), nombre_limpio)
                                    os.rename(media_path, nuevo_path)
                                    media_path = nuevo_path
                                
                                # Determinar tipo y agregar al grupo
                                media_type = determine_media_type(media_path)
                                text = album_msg.text if album_msg.text else (album_msg.caption if album_msg.caption else None)
                                caption = limpiar_caption(text) if text else None

                                # Si no hay caption, usar el nombre del archivo sin extensión
                                if not caption:
                                    file_name = os.path.basename(media_path)
                                    file_name_without_ext = os.path.splitext(file_name)[0]
                                    caption = file_name_without_ext
                                
                                if media_type == "photo":
                                    media_group.append({"type": "photo", "photo": media_path, "caption": caption})
                                elif media_type == "video":
                                    media_group.append({"type": "video", "video": media_path, "caption": caption})
                                elif media_type == "document":
                                    media_group.append({"type": "document", "document": media_path, "caption": caption})
                    
                    # Enviar como grupo de medios
                    if media_group:
                        try:
                            # Preparar InputMediaPhoto/Video
                            from pyrogram.types import InputMediaPhoto, InputMediaVideo, InputMediaDocument
                            
                            input_media = []
                            for m in media_group:
                                if m["type"] == "photo":
                                    input_media.append(InputMediaPhoto(media=m[m["type"]], caption=m["caption"]))
                                elif m["type"] == "video":
                                    input_media.append(InputMediaVideo(media=m[m["type"]], caption=m["caption"]))
                                elif m["type"] == "document":
                                    input_media.append(InputMediaDocument(media=m[m["type"]], caption=m["caption"]))
                            
                            if input_media:
                                await client.send_media_group(
                                    chat_id=target_channel,
                                    message_thread_id=target_topic,
                                    media=input_media
                                )
                                success_count += len(media_group)
                                
                                # Limpiar archivos
                                for m in media_group:
                                    if os.path.exists(m[m["type"]]):
                                        try:
                                            os.remove(m[m["type"]])
                                        except:
                                            pass
                                
                                # Guardar progreso
                                album_info = f"Álbum ({len(album_file_names)} archivos)"
                                await save_progress(success_count, current_message_id, album_info)
                                continue
                        except Exception as e:
                            print(f"[URL Save] Error enviando álbum: {e}")
                            # Limpiar archivos en caso de error
                            for m in media_group:
                                if m.get(m["type"]) and os.path.exists(m[m["type"]]):
                                    try:
                                        os.remove(m[m["type"]])
                                    except:
                                        pass
            
            # Procesamiento normal (sin álbum)

            # Descargar contenido multimedia
            media_path = None
            
            # Obtener nombre de archivo del mensaje para el progreso
            file_name = "media"
            if msg.media:
                # Intentar obtener el nombre del archivo del mensaje
                if hasattr(msg, 'document') and msg.document:
                    file_name = msg.document.file_name or "document"
                elif hasattr(msg, 'video') and msg.video:
                    file_name = msg.video.file_name or "video.mp4"
                elif hasattr(msg, 'photo') and msg.photo:
                    file_name = "photo.jpg"
                elif hasattr(msg, 'audio') and msg.audio:
                    file_name = msg.audio.file_name or "audio"
            
            # Mensaje de progreso de descarga
            download_msg = None
            file_name_short = file_name + "..." if len(file_name) > 20 else file_name
            if msg.media:
                try:
                    download_text = create_progress_bar(0, 1, f"DOWNLOADING\n┠{file_name_short}")
                    download_msg = await client.send_message(source_chat_id, download_text)
                except Exception:
                    pass
            
            # Callback de progreso de descarga (con throttling de 5 segundos)
            last_download_edit = 0
            
            async def download_progress(current: int, total: int):
                nonlocal last_download_edit
                # Verificar cancelación
                if cancel_event and cancel_event.is_set():
                    print(f"[URL Save] Descarga cancelada por usuario")
                    return False
                if download_msg and total > 0:
                    current_time = asyncio.get_event_loop().time()
                    if current_time - last_download_edit < 5:
                        return
                    last_download_edit = current_time
                    try:
                        bar = create_progress_bar(current, total, f"DOWNLOADING\n┠{file_name_short}")
                        await download_msg.edit(bar)
                    except Exception:
                        pass
            
            if msg.media:
                media_path = await client.download_media(msg, progress=download_progress)

                # Verificar si la tarea fue cancelada después de descargar
                if cancel_event and cancel_event.is_set():
                    print(f"[URL Save] Tarea {task_id} cancelada después de descargar")
                    if media_path and os.path.exists(media_path):
                        os.remove(media_path)
                    return False
                
                current_task = get_task_by_id(task_id)
                if current_task and current_task.get('status') == TASK_STATUS["CANCELLED"]:
                    print(f"[URL Save] Tarea {task_id} cancelada después de descargar")
                    if media_path and os.path.exists(media_path):
                        os.remove(media_path)
                    return False

                # Mensaje final de descarga
                if download_msg:
                    try:
                        await download_msg.edit(
                            f"![✅](tg://emoji?id=5260726538302660868) **Descargado**\n"
                            f"![📄](tg://emoji?id=5258289810082111221) `{file_name}`"
                        )
                        await asyncio.sleep(2)
                        await download_msg.delete()
                    except:
                        pass

                if not media_path:
                    continue

                # Limpiar nombre del archivo
                nombre_original = os.path.basename(media_path)
                nombre_limpio = limpiar_nombre_archivo(nombre_original)
                if nombre_original != nombre_limpio:
                    nuevo_path = os.path.join(os.path.dirname(media_path), nombre_limpio)
                    os.rename(media_path, nuevo_path)
                    media_path = nuevo_path

            # Preparar información del mensaje
            text = msg.text if msg.text else (msg.caption if msg.caption else None)
            caption = limpiar_caption(text) if text else None

            # Si no hay caption y hay archivo, usar el nombre del archivo sin extensión
            if not caption and media_path:
                file_name = os.path.basename(media_path)
                file_name_without_ext = os.path.splitext(file_name)[0]
                caption = file_name_without_ext

            # Determinar el tipo de archivo
            media_type = determine_media_type(media_path) if media_path else None
            
            # Obtener nombre del archivo para progreso
            current_file_name = os.path.basename(media_path) if media_path else None

            # Parámetros comunes
            common_params = {
                "chat_id": target_channel,
                "message_thread_id": target_topic
            }
            
            # Mensaje de progreso de upload (crear solo una vez, progress_callback actualiza)
            upload_status_msg = None
            try:
                upload_file_name = os.path.basename(media_path) if media_path else "archivo"
                progress_text = create_progress_bar(0, 1, f"UPLOADING\n┠{upload_file_name}")
                print(f"[URL Save] Creando mensaje de upload para: {upload_file_name}, source_chat_id: {source_chat_id}")
                upload_status_msg = await client.send_message(source_chat_id, progress_text)
                print(f"[URL Save] Mensaje de upload creado: {upload_status_msg.id}")
            except Exception as e:
                print(f"[URL Save] Error creando mensaje de upload: {e}")

            # Verificar si la tarea fue cancelada antes de subir
            if cancel_event and cancel_event.is_set():
                print(f"[URL Save] Tarea {task_id} cancelada antes de subir")
                if media_path and os.path.exists(media_path):
                    os.remove(media_path)
                return False
            
            current_task = get_task_by_id(task_id)
            if current_task and current_task.get('status') == TASK_STATUS["CANCELLED"]:
                print(f"[URL Save] Tarea {task_id} cancelada antes de subir")
                if media_path and os.path.exists(media_path):
                    os.remove(media_path)
                return False

            # Enviar según el tipo
            if media_type == "video":
                video_info = get_video_info(media_path)
                thumbnail_path = f"{media_path}_thumb.jpg"
                try:
                    (
                    ffmpeg
                    .input(media_path, ss=video_info['duration']//2 if video_info['duration'] > 0 else 0)
                    .filter('scale', 320, -1)
                    .output(thumbnail_path, vframes=1)
                    .overwrite_output()
                    .run(capture_stdout=True, capture_stderr=True)
                    )
                except:
                    thumbnail_path = None
                
                await client.send_video(
                    **common_params,
                    video=media_path,
                    caption=caption,
                    duration=video_info['duration'],
                    width=video_info['width'],
                    height=video_info['height'],
                    thumb=thumbnail_path if os.path.exists(thumbnail_path) else None,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
                if os.path.exists(thumbnail_path):
                    os.remove(thumbnail_path)
                    
            elif media_type == "photo":
                await client.send_photo(
                    photo=media_path,
                    caption=caption,
                    **common_params,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
                
            elif media_type == "document":
                await client.send_document(
                    document=media_path,
                    caption=caption,
                    **common_params,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
                
            elif media_type == "audio":
                await client.send_audio(
                    audio=media_path,
                    caption=caption,
                    **common_params,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
                
            elif media_type == "voice":
                await client.send_voice(
                    voice=media_path,
                    caption=caption,
                    **common_params,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
                
            elif media_type == "sticker":
                await client.send_sticker(
                    sticker=media_path,
                    **common_params,
                    progress=progress_callback_sync,
                    progress_args=(upload_status_msg, f"UPLOADING\n┠{os.path.basename(media_path)}", False, cancel_event)
                )
            
            # Verificar si la tarea fue cancelada después de subir
            if cancel_event and cancel_event.is_set():
                print(f"[URL Save] Tarea {task_id} cancelada después de subir")
                if media_path and os.path.exists(media_path):
                    os.remove(media_path)
                return False
            
            # Actualizar mensaje de upload y luego eliminarlo
            if upload_status_msg:
                try:
                    await upload_status_msg.edit(create_progress_bar(1, 1, f"UPLOADING: Completado"))
                    await asyncio.sleep(1)
                    await upload_status_msg.delete()
                except:
                    pass

            # Enviar mensaje de texto si no hay media
            if not media_path and (text or caption):
                await client.send_message(
                    text=caption,
                    **common_params
                )

            # Limpiar archivo descargado
            if media_path and os.path.exists(media_path):
                try:
                    os.remove(media_path)
                except:
                    pass

            success_count += 1
            
            # Guardar progreso cada mensaje
            await save_progress(success_count, current_message_id, current_file_name)

        except Exception as e:
            print(f"[URL Save] Error procesando mensaje {current_message_id}: {e}")
            error_count += 1
            continue

    # Guardar progreso final
    await save_progress(success_count, current_message_id if 'current_message_id' in locals() else None)
    
    # Eliminar mensaje de progreso cuando termine la tarea completa
    if source_chat_id and progress_message_id:
        try:
            await client.delete_messages(source_chat_id, progress_message_id)
        except Exception as e:
            print(f"[URL Save] Error eliminando mensaje de progreso: {e}")
    
    # Mensaje final
    if source_chat_id:
        try:
            elapsed = (datetime.now() - start_time).total_seconds()
            text = await client.send_message(
                source_chat_id,
                f"![✅](tg://emoji?id=5226513232549664618) Tarea completada!\n"
                f"Mensajes guardados: {success_count}\n"
                f"Errores: {error_count}\n"
                f"Tiempo: {format_duration(elapsed)}"
            )
            await asyncio.sleep(15)
            await text.delete()
        except Exception as e:
            print(f"[URL Save] Error enviando mensaje final: {e}")
    
    return success_count > 0
