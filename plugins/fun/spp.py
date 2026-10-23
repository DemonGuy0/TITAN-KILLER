import requests
import base64
import time

# Datos de tu app de Spotify
client_id="5941bb8af55d4a52a91c5297f616e325"
client_secret="408f04b237aa4dd2ba1b8bfc5da9eff8"


def _format_duration(duration_ms: int) -> str:
    """Formatea duración de ms a mm:ss"""
    minutes = duration_ms // 60000
    seconds = (duration_ms % 60000) // 1000
    return f"{minutes}:{seconds:02d}"


class SP:
    def __init__(self):
        self.token = None
        self.token_expiry = 0

    def get_token(self):
        """Obtiene token con cacheo de 1 hora"""
        if self.token and time.time() < self.token_expiry:
            return self.token
        
        auth_str = f"{client_id}:{client_secret}"
        b64_auth_str = base64.b64encode(auth_str.encode()).decode()

        token_url = "https://accounts.spotify.com/api/token"
        response = requests.post(token_url, {
            "grant_type": "client_credentials"
        }, headers={
            "Authorization": f"Basic {b64_auth_str}"
        })
        
        self.token = response.json()["access_token"]
        self.token_expiry = time.time() + 3600  # 1 hora de validez
        return self.token


    def get_playlist_info(self, playlist_id):
        url = f"https://api.spotify.com/v1/playlists/{playlist_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        return response.json()
    
    def get_playlist_tracks(self, playlist_id):
        url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        return response.json()
    
    def get_track_raw(self, track_id: str):
        """Devuelve el JSON crudo de /v1/tracks/{id}"""
        url = f"https://api.spotify.com/v1/tracks/{track_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        r = requests.get(url, headers=headers)
        r.raise_for_status()
        return r.json()

    def get_album_info(self, album_id: str):
        """Devuelve el JSON crudo de /v1/albums/{id}"""
        url = f"https://api.spotify.com/v1/albums/{album_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        r = requests.get(url, headers=headers)
        r.raise_for_status()
        return r.json()
    
    def get_artist_info(self, artist_id: str):
        """Devuelve el JSON crudo de /v1/artists/{id}"""
        url = f"https://api.spotify.com/v1/artists/{artist_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        r = requests.get(url, headers=headers)
        r.raise_for_status()
        return r.json()

    def get_playlist_full_data(self, playlist_id: str):
        """Devuelve los datos completos de la playlist en formato para JSON y MongoDB"""
        # Obtener info de la playlist
        playlist_info = self.get_playlist_info(playlist_id)
        title = playlist_info.get('name', '')
        cover = playlist_info.get('images', [{}])[0].get('url', '') if playlist_info.get('images') else ''

        # Obtener todas las tracks con paginación
        songs = []
        albums = set()  # Para recopilar albums únicos
        url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks"
        headers = {"Authorization": f"Bearer {self.token}"}
        while url:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
            for item in data['items']:
                if item['track']:  # Algunos items pueden ser None
                    track = item['track']
                    # Duración en formato mm:ss
                    duracion = _format_duration(track.get('duration_ms', 0))
                    # Artista principal
                    artista = track['artists'][0]['name'] if track['artists'] else ''
                    artist_id = track['artists'][0]['id'] if track['artists'] else ''
                    # Album info
                    album_id = track['album']['id'] if track.get('album') else ''
                    if album_id:
                        albums.add(album_id)
                    # Cover de la canción (del album)
                    song_cover = track['album']['images'][0]['url'] if track['album'].get('images') else ''
                    song = {
                        "id": track['id'],
                        "title": track['name'],
                        "artista": artista,
                        "artist_id": artist_id,
                        "album_id": album_id,
                        "cover": song_cover,
                        "duracion": duracion,
                        "link": ""  # Vacío por ahora
                    }
                    songs.append(song)
            url = data.get('next')  # Siguiente página

        playlist_data = {
            "title": title,
            "id": playlist_id,
            "cover": cover,
            "songs": songs,
            "albums": list(albums)  # Lista de albums únicos
        }
        return playlist_data

    def get_artist_data_with_songs(self, artist_id: str, artist_name: str, song_ids: list):
        """Devuelve datos del artista con lista de IDs de canciones relacionadas"""
        artist_info = self.get_artist_info(artist_id)
        photo = artist_info.get('images', [{}])[0].get('url', '') if artist_info.get('images') else ''
        artist_data = {
            "name": artist_name,
            "photo": photo,
            "songs": song_ids
        }
        return artist_data

    def get_artist_albums(self, artist_id: str):
        """Devuelve lista de albums del artista"""
        url = f"https://api.spotify.com/v1/artists/{artist_id}/albums"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data.get('items', [])

    def get_album_data_with_songs(self, album_id: str):
        """Devuelve datos del album con sus canciones"""
        album_info = self.get_album_info(album_id)
        name = album_info.get('name', '')
        cover = album_info.get('images', [{}])[0].get('url', '') if album_info.get('images') else ''
        artist_id = album_info.get('artists', [{}])[0].get('id', '') if album_info.get('artists') else ''

        # Obtener tracks del album
        url = f"https://api.spotify.com/v1/albums/{album_id}/tracks"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        tracks_data = response.json()

        songs = []
        for track in tracks_data.get('items', []):
            songs.append(track['id'])

        album_data = {
            "id": album_id,
            "name": name,
            "cover": cover,
            "artist_id": artist_id,
            "songs": songs
        }
        return album_data

    def get_album_full_data(self, album_id: str):
        """Devuelve los datos completos del album con todas las canciones procesadas"""
        album_info = self.get_album_info(album_id)
        name = album_info.get('name', '')
        cover = album_info.get('images', [{}])[0].get('url', '') if album_info.get('images') else ''
        artist_id = album_info.get('artists', [{}])[0].get('id', '') if album_info.get('artists') else ''
        artist_name = album_info.get('artists', [{}])[0].get('name', '') if album_info.get('artists') else ''

        # Obtener tracks del album con paginación
        songs = []
        url = f"https://api.spotify.com/v1/albums/{album_id}/tracks"
        headers = {"Authorization": f"Bearer {self.token}"}
        while url:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
            for track in data.get('items', []):
                # Duración en formato mm:ss
                duracion = _format_duration(track.get('duration_ms', 0))

                song_cover = album_info.get('images', [{}])[0].get('url', '') if album_info.get('images') else ''
                song = {
                    "id": track['id'],
                    "title": track['name'],
                    "artista": artist_name,
                    "artist_id": artist_id,
                    "album_id": album_id,
                    "cover": song_cover,
                    "duracion": duracion,
                    "link": ""
                }
                songs.append(song)
            url = data.get('next')

        album_data = {
            "title": name,
            "id": album_id,
            "cover": cover,
            "songs": songs,
            "artist_id": artist_id,
            "artist_name": artist_name
        }
        return album_data

    def get_artist_full_data(self, artist_id: str):
        """Devuelve los datos completos del artista con todas sus canciones y albums"""
        artist_info = self.get_artist_info(artist_id)
        name = artist_info.get('name', '')
        photo = artist_info.get('images', [{}])[0].get('url', '') if artist_info.get('images') else ''

        # Obtener albums del artista
        albums = self.get_artist_albums(artist_id)
        album_ids = [album['id'] for album in albums]

        # Obtener todas las canciones de todos los albums
        songs = []
        for album in albums:
            try:
                album_data = self.get_album_full_data(album['id'])
                songs.extend(album_data['songs'])
            except Exception as e:
                print(f"[ERROR] Error obteniendo album {album['id']}: {e}")

        artist_data = {
            "title": name,
            "id": artist_id,
            "photo": photo,
            "songs": songs,
            "albums": album_ids
        }
        return artist_data

    def detect_id_type(self, spotify_id: str):
        """Detecta si el ID es de playlist, album o artista optimizado"""
        # Verificar formato del ID primero (evita API calls innecesarios)
        # Spotify IDs: 22 caracteres base62
        if not spotify_id or len(spotify_id) < 10:
            return None
        
        # Playlist IDs típicamente empiezan con '37i9dQZF1'
        if spotify_id.startswith('37i9dQZF1'):
            return "playlist"
        
        # Si tiene formato de Spotify URI
        if ':' in spotify_id:
            parts = spotify_id.split(':')
            if len(parts) >= 3:
                return parts[1]
        
        # Solo hacer API call si no podemos determinarlo por formato
        headers = {"Authorization": f"Bearer {self.get_token()}"}
        
        # Intentar obtener info con una sola llamada (playlist/album/artist)
        # Playlist
        try:
            url = f"https://api.spotify.com/v1/playlists/{spotify_id}"
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return "playlist"
        except:
            pass
        
        # Album
        try:
            url = f"https://api.spotify.com/v1/albums/{spotify_id}"
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return "album"
        except:
            pass
        
        # Artist
        try:
            url = f"https://api.spotify.com/v1/artists/{spotify_id}"
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return "artist"
        except:
            pass
        
        return None
    
    def get_track_info(self, track_id: str):
        """Devuelve los datos de una canción específica"""
        url = f"https://api.spotify.com/v1/tracks/{track_id}"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        track_info = response.json()
        duration_ms = track_info.get('duration_ms', 0)
        duracion = _format_duration(duration_ms)
        song_cover = track_info.get('album', {}).get('images', [{}])[0].get('url', '') if track_info.get('album') else ''
        return {
            "id": track_info['id'],
            "title": track_info['name'],
            "artista": track_info['artists'][0]['name'] if track_info.get('artists') else '',
            "artist_id": track_info['artists'][0]['id'] if track_info.get('artists') else '',
            "album_id": track_info['album']['id'] if track_info.get('album') else '',
            "cover": song_cover,
            "duracion": duracion,
            "link": ""
        }
    
    def get_player_info(self):
        """Devuelve los datos de un reproductor específico"""
        url = f"https://api.spotify.com/v1/me/player"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        return response.json()
    
    def get_currently_playing(self):
        """Devuelve los datos de la canción actualmente reproduciéndose"""
        url = f"https://api.spotify.com/v1/me/player/currently-playing"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        if response.status_code == 204:
            return None  # No hay canción reproduciéndose
        response.raise_for_status()
        return response.json()
    
    def get_available_devices(self):
        """Devuelve la lista de dispositivos disponibles para reproducir música"""
        url = f"https://api.spotify.com/v1/me/player/devices"
        headers = {"Authorization": f"Bearer {self.token}"}
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json()