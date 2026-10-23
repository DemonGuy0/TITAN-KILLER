import datetime
import json
import re
import os
import asyncio
from bs4 import BeautifulSoup
from requests import Session
import lxml.html
from lxml.html import fromstring

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

from utils.config import LOG_CHANNEL
from utils.logging import get_logger
from utils.helper import get_video_duration, generate_thumbnail

logger = get_logger(__name__)

# Selectores de episodios - definidos una sola vez
_EPISODE_SELECTORS = [
    '//div[contains(@class, "contenedor-episondios")]//li//a',
    '//div[@class="contenedor-episondios"]//li//a',
    '//div[contains(@class, "episodios")]//li//a',
    '//a[contains(@class, "episodio")]'
]


def format_to_windows_filename(input_string):
    """Limpia nombres de archivos para Windows"""
    invalid_chars = r'[<>:"/\\|?*]'
    reserved_names = [
        "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5",
        "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5",
        "LPT6", "LPT7", "LPT8", "LPT9"
    ]
    cleaned_string = re.sub(invalid_chars, '_', str(input_string))
    cleaned_string = cleaned_string.rstrip(' .')
    if cleaned_string.upper() in reserved_names:
        cleaned_string += '_file'
    return cleaned_string if cleaned_string else 'default_file'


async def descargar_video(url, folder, nombre, status_msg, client=None):
    """Descarga un video de una URL"""
    if not yt_dlp:
        logger.error("yt-dlp no está instalado")
        return None
    
    nombre_clean = format_to_windows_filename(nombre.replace('\n', '').replace('  ', ''))
    downloads_dir = "downloads"
    os.makedirs(downloads_dir, exist_ok=True)

    opciones = {
        'format': 'best[height<=720]',
        'outtmpl': f'{downloads_dir}/{nombre_clean}.%(ext)s',
        'downloader': 'ffmpeg',
        'hls-use-mpegts': True,
        'quiet': True,
        'no_warnings': True,
    }

    try:
        if not os.path.exists(f'{downloads_dir}/{nombre_clean}.mp4'):
            loop = asyncio.get_event_loop()
            info_dict = await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(opciones).extract_info(url, download=True))
            video_url = yt_dlp.YoutubeDL(opciones).prepare_filename(info_dict)
            if video_url.split('.')[-1] == 'unknown_video':
                if os.path.exists(video_url):
                    os.unlink(video_url)
                return None
            return video_url
        else:
            return f'{downloads_dir}/{nombre_clean}.mp4'
    except Exception as e:
        logger.error(f"Error descargando {nombre_clean}: {e}")
        return None


async def upload_video(client, path, chat_id=None, caption=None):
    """Sube un video a Telegram"""
    if not client or not os.path.exists(path):
        return None
    
    try:
        duration = get_video_duration(path)
        thumbnail_path = generate_thumbnail(path)
        
        message = await client.send_video(
            chat_id or LOG_CHANNEL,
            path,
            caption=caption or os.path.basename(path),
            duration=duration,
            thumb=thumbnail_path
        )
        
        if os.path.exists(path):
            os.unlink(path)
        if thumbnail_path and os.path.exists(thumbnail_path):
            os.unlink(thumbnail_path)
        
        return message
    except Exception as e:
        logger.error(f"Error subiendo video {path}: {e}")
        return None


class Cartoons:
    def __init__(self):
        self.base_url = 'https://lacartoons.com'
        self.scraper = Session()
        agent = 'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:115.0) Gecko/20100101 Firefox/115.0'
        self.scraper.headers['User-Agent'] = agent
        self.scraper.headers['referer'] = self.base_url

    def get_series_links(self, page=1):
        url = f"{self.base_url}/?page={page}"
        response = self.scraper.get(url)
        soup = BeautifulSoup(response.content, 'html.parser')
        series_links = []
        series_div = soup.find_all('a', href=True)
        for serie in series_div:
            if '/serie/' in serie['href']:
                full_url = f"{self.base_url}{serie['href']}"
                series_links.append(full_url)
        return series_links

    def get_all_pages(self):
        url = self.base_url
        response = self.scraper.get(url)
        soup = BeautifulSoup(response.content, 'html.parser')
        pagination = soup.find('ul', class_='pagination')
        last_page = 1
        if pagination:
            last_page_link = pagination.find_all('a', href=True)[-2]  # Penúltima página es la última numerada
            last_page = int(re.search(r'page=(\d+)', last_page_link['href']).group(1))
        return last_page

    def get_series_details(self, series_url):
        response = self.scraper.get(series_url)
        tree = fromstring(response.content)
        title_element = tree.xpath('//h2[contains(@class, "subtitulo-serie-seccion")]/text()')
        title = title_element[0].strip() if title_element else None
        episodes_count_element = tree.xpath('//p[contains(text(), "Episodios:")]/span/text()')
        episodes_count = episodes_count_element[0].strip() if episodes_count_element else None
        language_element = tree.xpath('//p[contains(text(), "Idioma:")]/span/text()')
        language = language_element[0].strip() if language_element else None
        year_element = tree.xpath('//span[@class="marcador marcador-año"]/text()')
        year = year_element[0].strip() if year_element else None
        rating_element = tree.xpath('//span[@class="valoracion1"]/text()')
        rating = rating_element[0].strip() if rating_element else None
        review_element = tree.xpath('//p[contains(text(), "Reseña:")]/span/text()')
        review = review_element[0].strip() if review_element else None
        image_element = tree.xpath('//div[@class="imagen-serie"]//img/@src')
        image = f"{self.base_url}{image_element[0]}" if image_element else None
        episodes = self.get_episodes(tree)
        
        return {
            'title': title,
            'episodes_count': episodes_count,
            'language': language,
            'year': year,
            'rating': rating,
            'review': review,
            'image': image,
            'episodes': episodes,
            'url': series_url
        }

    def get_episodes(self, tree):
        episodes = []
        
        for selector in _EPISODE_SELECTORS:
            episode_links = tree.xpath(selector)            
            if episode_links:
                for episode in episode_links:                    
                    link = f"{self.base_url}{episode.get('href')}" if episode.get('href') else None
                    title = None
                    if episode.text:
                        title = episode.text.strip()
                    elif episode.xpath('text()'):
                        title = episode.xpath('text()')[0].strip()
                    if not title:
                        title_elements = episode.xpath('text()')
                        title = ' '.join(title_elements) if title_elements else "No Title"
                    iframe_src = self.get_chapter_iframe(link) if link else None
                
                    episodes.append({
                        'link': link,
                        'title': title,
                        'iframe': iframe_src
                    })
                if episodes:
                    break        
        return episodes

    def get_chapter_iframe(self, chapter_url):
        try:
            response = self.scraper.get(chapter_url)
            tree = fromstring(response.content)
            iframe = tree.xpath('//iframe/@src')
            return iframe[0] if iframe else None
        except Exception:
            return None

    def scrape_all_series(self):
        last_page = self.get_all_pages()
        all_series_links = []
        for page in range(1, last_page + 1):
            print(f"Scraping page {page}...")
            links = self.get_series_links(page)
            all_series_links.extend(links)
        all_series_details = []
        for link in all_series_links:
            print(f"Scraping series details from {link}...")
            details = self.get_series_details(link)
            all_series_details.append(details)
        return all_series_details

    async def descargar(self, url, status_msg=None, client=None):
        """Descarga una serie completa de cartoons"""
        
        if not client:
            logger.error("Client de Pyrogram no proporcionado")
            return 0
        
        details = self.get_series_details(url)
        folder = details.get('title', 'series').split('\n')[0] if details.get('title') else "series"
        folder = format_to_windows_filename(folder)
        
        downloaded_count = 0
        total_episodes = len(details.get('episodes', []))
        
        status_text = f"📺 **{details.get('title', 'Serie')}**\n"
        status_text += f"📝 Episodios: {total_episodes}\n"
        status_text += f"🌍 Idioma: {details.get('language', 'N/A')}\n"
        status_text += f"📅 Año: {details.get('year', 'N/A')}\n\n"
        status_text += f"⬇️ Descargando serie..."
        
        if status_msg:
            await status_msg.edit(status_text)
        
        for i, episode in enumerate(details.get('episodes', [])):
            episode_title = episode.get('title', 'Unknown')
            episode_title_clean = format_to_windows_filename(episode_title)
            iframe = episode.get('iframe')
            
            if status_msg:
                await status_msg.edit(f"{status_text}\n\n📥 Descargando: {episode_title} ({i+1}/{total_episodes})")
            
            if not iframe:
                logger.warning(f"No iframe para episodio: {episode_title}")
                continue
            
            try:
                download_path = await descargar_video(iframe, folder, episode_title_clean, status_msg, client)
                
                if download_path and os.path.exists(download_path):
                    await upload_video(client, download_path, caption=episode_title_clean)
                    downloaded_count += 1
            except Exception as e:
                logger.error(f"Error descargando {episode_title}: {e}")
                continue
        
        final_text = f"✅ Descarga completada! ({downloaded_count}/{total_episodes})"
        
        if status_msg:
            await status_msg.edit(f"{status_text}\n\n{final_text}")
            await asyncio.sleep(5)
            await status_msg.delete()
        
        return downloaded_count