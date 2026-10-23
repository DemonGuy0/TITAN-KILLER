# =============================================================================
# MÓDULO DE LOGGING - Titan Bot
# =============================================================================
# Sistema centralizado de logging para toda la aplicación
# =============================================================================

import logging
import os
from logging.handlers import RotatingFileHandler
from typing import Optional
from utils.constants import LogConfig


class LoggerSetup:
    """Clase para configurar y gestionar el logging del bot"""
    
    _instance: Optional['LoggerSetup'] = None
    _loggers: dict = {}
    
    def __new__(cls) -> 'LoggerSetup':
        """Singleton pattern para LoggerSetup"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.log_dir = "logs"
        self.log_file = os.path.join(self.log_dir, "titan_bot.log")
        self.max_bytes = LogConfig.FILE_MAX_SIZE_MB.value * 1024 * 1024
        self.backup_count = LogConfig.FILE_BACKUP_COUNT.value
        self.console_output = LogConfig.CONSOLE_OUTPUT.value
        self.file_output = LogConfig.FILE_OUTPUT.value
        
        self._setup_log_directory()
        self._configure_root_logger()
        self._initialized = True
    
    def _setup_log_directory(self) -> None:
        """Crea el directorio de logs si no existe"""
        os.makedirs(self.log_dir, exist_ok=True)
    
    def _configure_root_logger(self) -> None:
        """Configura el logger raíz con handlers de consola y archivo"""
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, LogConfig.LEVEL.value))
        
        # Limpiar handlers existentes
        root_logger.handlers.clear()
        
        # Formatter
        formatter = logging.Formatter(
            LogConfig.FORMAT.value,
            datefmt=LogConfig.DATE_FORMAT.value
        )
        
        # Handler de consola
        if self.console_output:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_handler.setFormatter(formatter)
            root_logger.addHandler(console_handler)
        
        # Handler de archivo rotativo
        if self.file_output:
            try:
                file_handler = RotatingFileHandler(
                    self.log_file,
                    maxBytes=self.max_bytes,
                    backupCount=self.backup_count,
                    encoding='utf-8'
                )
                file_handler.setLevel(logging.DEBUG)
                file_handler.setFormatter(formatter)
                root_logger.addHandler(file_handler)
            except Exception as e:
                print(f"Error creando archivo de log: {e}")
    
    def get_logger(self, name: str) -> logging.Logger:
        """
        Obtiene un logger con el nombre especificado
        
        Args:
            name: Nombre del logger (usualmente __name__ del módulo)
            
        Returns:
            Logger configurado
        """
        if name not in self._loggers:
            logger = logging.getLogger(name)
            self._loggers[name] = logger
        return self._loggers[name]


# Instancia global
logger_setup = LoggerSetup()


def get_logger(name: str) -> logging.Logger:
    """
    Función convenience para obtener un logger
    
    Args:
        name: Nombre del logger
        
    Returns:
        Logger configurado
    """
    return logger_setup.get_logger(name)


# Logger por defecto para uso general
logger = get_logger(__name__)


def log_error(error: Exception, context: str = "", extra_info: dict = None) -> None:
    """
    Registra un error con contexto adicional
    
    Args:
        error: Excepción capturada
        context: Contexto donde ocurrió el error
        extra_info: Información adicional en formato dict
    """
    log_msg = f"{context}: {str(error)}"
    if extra_info:
        log_msg += f" | Info: {extra_info}"
    
    logger.error(log_msg, exc_info=True)


def log_operation(operation: str, status: str, details: dict = None) -> None:
    """
    Registra operaciones del bot
    
    Args:
        operation: Nombre de la operación
        status: Estado (SUCCESS, FAILED, PENDING, etc.)
        details: Detalles adicionales
    """
    log_msg = f"[{operation}] {status}"
    if details:
        log_msg += f" | {details}"
    
    if status == "SUCCESS":
        logger.info(log_msg)
    elif status == "FAILED":
        logger.error(log_msg)
    else:
        logger.debug(log_msg)
