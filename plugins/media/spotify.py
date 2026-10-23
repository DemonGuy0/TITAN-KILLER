# =============================================================================
# Módulo de funciones para Spotify
# Descarga y gestión de música desde Spotify
# =============================================================================

import json
import os
import asyncio
from spotdl import Spotdl
from spotdl.utils.spotify import SpotifyClient
from spotdl.download.downloader import Downloader
from spotdl.utils.config import get_config_file
from spotdl.types.song import Song
from spotdl.types.options import DownloaderOptions
from spotdl.types.playlist import Playlist
from spotdl.types.album import Album
from spotdl.types.artist import Artist

# Diccionario para rastrear descargas y streams activos
active_downloads = {}
active_streams = {}


def _init_spotify_client():
    """Inicializa el cliente de Spotify"""
    client_id, client_secret = spotuserinfo()
    
    if not SpotifyClient._instance:
        SpotifyClient.init(
            client_id=client_id,
            client_secret=client_secret,
            user_auth=False,
            no_cache=True
        )


async def songs_from_url(url: str):
    """
    Obtiene las canciones desde una URL de Spotify (async)
    
    Args:
        url: URL de Spotify (puede ser canción, playlist, album o artista)
    
    Returns:
        Lista de canciones
    """
    def _fetch_songs():
        _init_spotify_client()
        
        if "playlist" in url:
            playlist = Playlist.from_url(url)
            return list(map(Song.from_url, playlist.urls))
        if "album" in url:
            album = Album.from_url(url)
            return list(map(Song.from_url, album.urls))
        if "artist" in url:
            artist = Artist.from_url(url)
            return list(map(Song.from_url, artist.urls))
        return [Song.from_url(url)]
    
    return await asyncio.to_thread(_fetch_songs)


def spotuserinfo():
    """
    Obtiene las credenciales de Spotify desde el archivo de configuración
    o usa valores por defecto
    
    Returns:
        Tupla (client_id, client_secret)
    """
    try:
        with open(get_config_file(), "r") as file:
            userinfo = json.load(file)
            # Credenciales por defecto
            client_id = "5941bb8af55d4a52a91c5297f616e325"
            client_secret = "408f04b237aa4dd2ba1b8bfc5da9eff8"
            file.close()
        return client_id, client_secret
    except:
        # Fallback con valores por defecto
        return "5941bb8af55d4a52a91c5297f616e325", "408f04b237aa4dd2ba1b8bfc5da9eff8"


def get_spotdl_instance():
    """
    Obtiene una instancia de Spotdl, inicializándola si no existe
    
    Returns:
        Instancia de Spotdl
    """
    client_id, client_secret = spotuserinfo()
    if not SpotifyClient._instance:
        return Spotdl(client_id=client_id, client_secret=client_secret)
    return None


def get_downloader_options(output_dir: str = "downloads"):
    """
    Obtiene las opciones de descarga configuradas
    
    Args:
        output_dir: Directorio de salida para las descargas
    
    Returns:
        Instancia de DownloaderOptions
    """
    return DownloaderOptions(
        output=output_dir,
        format="mp3",
        save_file=False,
        overwrite="skip",
        log_level="CRITICAL",
        log_level_console="ERROR",
        simple_tui=True,
        lyrics_providers=["genius", "musixmatch"],
        audio_providers=["youtube-music", "youtube", "bandcamp"],
    )


async def sync_download_song(song, options):
    """
    Descarga una canción de forma asíncrona
    
    Args:
        song: Objeto Song de spotdl
        options: Opciones de descarga
    
    Returns:
        Ruta del archivo descargado
    """
    def _download():
        _init_spotify_client()
        local_downloader = Downloader(options)
        return local_downloader.download_song(song)
    
    return await asyncio.to_thread(_download)


async def get_url_info(url: str):
    """
    Obtiene información de una URL de Spotify (playlist, album, artist o song)
    
    Returns:
        Dict con info y lista de canciones
    """
    def _fetch_info():
        _init_spotify_client()
        
        if "playlist" in url:
            playlist = Playlist.from_url(url)
            return {
                "type": "playlist",
                "name": getattr(playlist, 'name', 'Unknown Playlist'),
                "artist": getattr(playlist, 'author', 'Unknown'),
                "song_count": len(playlist.urls),
                "songs": list(map(Song.from_url, playlist.urls))
            }
        if "album" in url:
            album = Album.from_url(url)
            return {
                "type": "album",
                "name": getattr(album, 'name', 'Unknown Album'),
                "artist": getattr(album, 'artist', 'Unknown'),
                "song_count": len(album.urls),
                "songs": list(map(Song.from_url, album.urls))
            }
        if "artist" in url:
            artist = Artist.from_url(url)
            return {
                "type": "artist",
                "name": getattr(artist, 'name', 'Unknown Artist'),
                "song_count": len(artist.urls),
                "songs": list(map(Song.from_url, artist.urls))
            }
        song = Song.from_url(url)
        return {
            "type": "song",
            "name": getattr(song, 'name', 'Unknown'),
            "artist": song.artists[0] if song.artists else "Unknown",
            "song_count": 1,
            "songs": [song]
        }
    
    return await asyncio.to_thread(_fetch_info)
