"""
URL Downloader module for the karaoke video generator.
Handles downloading audio from YouTube, Spotify, and other platforms.
"""

import os
import logging
import tempfile
import re
from pathlib import Path
from typing import Optional, Dict, Any, List
from urllib.parse import urlparse, parse_qs
import validators
import yt_dlp
from mutagen import File as MutagenFile

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class URLDownloader:
    """Handles downloading audio from various URL sources."""
    
    def __init__(self, download_dir: Optional[Path] = None, quality: str = "best"):
        """
        Initialize the URL downloader.
        
        Args:
            download_dir: Directory to save downloaded files (default: temp directory)
            quality: Audio quality preference ("best", "good", "medium")
        """
        self.download_dir = download_dir or Path("temp_downloads")
        self.download_dir.mkdir(exist_ok=True)
        self.quality = quality
        
        # Configure yt-dlp options
        self.ytdl_opts = {
            'format': self._get_format_selector(),
            'outtmpl': str(self.download_dir / '%(title)s.%(ext)s'),
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': self._get_audio_quality(),
            }],
            'ignoreerrors': True,
            'no_warnings': False,
            'extract_flat': False,
        }
    
    def _get_format_selector(self) -> str:
        """Get format selector based on quality setting."""
        quality_map = {
            "best": "bestaudio/best",
            "good": "bestaudio[abr<=192]/best[abr<=192]",
            "medium": "bestaudio[abr<=128]/best[abr<=128]"
        }
        return quality_map.get(self.quality, "bestaudio/best")
    
    def _get_audio_quality(self) -> str:
        """Get audio quality setting for yt-dlp."""
        quality_map = {
            "best": "0",      # Best quality
            "good": "3",      # Good quality (~192kbps)
            "medium": "5"     # Medium quality (~128kbps)
        }
        return quality_map.get(self.quality, "0")
    
    def detect_url_type(self, url: str) -> str:
        """
        Detect the type of URL provided.
        
        Args:
            url: URL to analyze
            
        Returns:
            URL type: "youtube", "spotify", "playlist", "unsupported", or "invalid"
        """
        if not validators.url(url):
            return "invalid"
        
        parsed = urlparse(url.lower())
        domain = parsed.netloc.replace('www.', '')
        
        # YouTube detection
        if 'youtube.com' in domain or 'youtu.be' in domain:
            if 'playlist' in parsed.query or 'list=' in parsed.query:
                return "youtube_playlist"
            return "youtube"
        
        # Spotify detection
        if 'spotify.com' in domain:
            if '/playlist/' in parsed.path:
                return "spotify_playlist"
            elif '/track/' in parsed.path:
                return "spotify_track"
            elif '/album/' in parsed.path:
                return "spotify_album"
            return "spotify"
        
        # Other video platforms that yt-dlp supports
        supported_domains = [
            'vimeo.com', 'dailymotion.com', 'soundcloud.com',
            'bandcamp.com', 'twitch.tv', 'facebook.com'
        ]
        
        for supported_domain in supported_domains:
            if supported_domain in domain:
                return "supported"
        
        return "unsupported"
    
    def download_youtube(self, url: str, custom_filename: Optional[str] = None) -> Dict[str, Any]:
        """
        Download audio from YouTube URL.
        
        Args:
            url: YouTube URL
            custom_filename: Custom filename (optional)
            
        Returns:
            Dictionary with download info including file path and metadata
        """
        try:
            opts = self.ytdl_opts.copy()
            
            if custom_filename:
                opts['outtmpl'] = str(self.download_dir / f"{custom_filename}.%(ext)s")
            
            with yt_dlp.YoutubeDL(opts) as ytdl:
                # Extract info first
                info = ytdl.extract_info(url, download=False)
                
                if not info:
                    raise ValueError("Could not extract video information")
                
                # Download the audio
                ytdl.download([url])
                
                # Find the downloaded file
                title = info.get('title', 'unknown')
                safe_title = self._sanitize_filename(custom_filename or title)
                
                downloaded_file = self._find_downloaded_file(safe_title)
                
                if not downloaded_file:
                    raise FileNotFoundError("Downloaded file not found")
                
                return {
                    'file_path': str(downloaded_file),
                    'title': title,
                    'duration': info.get('duration'),
                    'uploader': info.get('uploader'),
                    'description': info.get('description', '')[:200] + '...' if info.get('description') else '',
                    'url': url,
                    'source': 'youtube'
                }
                
        except Exception as e:
            logger.error(f"Error downloading from YouTube: {str(e)}")
            raise
    
    def download_spotify(self, url: str) -> Dict[str, Any]:
        """
        Download audio from Spotify URL using spotdl.
        
        Args:
            url: Spotify URL
            
        Returns:
            Dictionary with download info including file path and metadata
        """
        try:
            # Import spotdl here to avoid import errors if not installed
            import subprocess
            import json
            
            # Use spotdl command line tool
            temp_dir = tempfile.mkdtemp()
            
            cmd = [
                'spotdl',
                'download',
                url,
                '--output', temp_dir,
                '--format', 'mp3',
                '--bitrate', self._spotdl_bitrate(),
                '--threads', '4'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            if result.returncode != 0:
                logger.error(f"Spotdl error: {result.stderr}")
                raise RuntimeError(f"Spotdl download failed: {result.stderr}")
            
            # Find downloaded file
            temp_path = Path(temp_dir)
            downloaded_files = list(temp_path.glob("*.mp3"))
            
            if not downloaded_files:
                raise FileNotFoundError("No files downloaded by spotdl")
            
            downloaded_file = downloaded_files[0]
            
            # Move to our download directory
            final_path = self.download_dir / downloaded_file.name
            downloaded_file.rename(final_path)
            
            # Extract metadata
            metadata = self._extract_metadata(final_path)
            
            return {
                'file_path': str(final_path),
                'title': metadata.get('title', downloaded_file.stem),
                'artist': metadata.get('artist', 'Unknown Artist'),
                'album': metadata.get('album', 'Unknown Album'),
                'duration': metadata.get('duration'),
                'url': url,
                'source': 'spotify'
            }
            
        except subprocess.TimeoutExpired:
            raise TimeoutError("Spotify download timed out")
        except Exception as e:
            logger.error(f"Error downloading from Spotify: {str(e)}")
            raise
    
    def download_playlist(self, url: str, max_items: int = 50) -> List[Dict[str, Any]]:
        """
        Download multiple tracks from a playlist URL.
        
        Args:
            url: Playlist URL (YouTube or Spotify)
            max_items: Maximum number of items to download
            
        Returns:
            List of download info dictionaries
        """
        url_type = self.detect_url_type(url)
        
        if url_type == "youtube_playlist":
            return self._download_youtube_playlist(url, max_items)
        elif url_type in ["spotify_playlist", "spotify_album"]:
            return self._download_spotify_playlist(url, max_items)
        else:
            raise ValueError(f"Playlist type not supported: {url_type}")
    
    def _download_youtube_playlist(self, url: str, max_items: int) -> List[Dict[str, Any]]:
        """Download YouTube playlist."""
        try:
            opts = self.ytdl_opts.copy()
            opts['playlistend'] = max_items
            
            results = []
            
            with yt_dlp.YoutubeDL(opts) as ytdl:
                playlist_info = ytdl.extract_info(url, download=False)
                
                if not playlist_info.get('entries'):
                    raise ValueError("No entries found in playlist")
                
                for i, entry in enumerate(playlist_info['entries'][:max_items]):
                    if entry:
                        try:
                            result = self.download_youtube(entry['webpage_url'], 
                                                         custom_filename=f"track_{i+1:02d}_{entry.get('title', 'unknown')}")
                            results.append(result)
                        except Exception as e:
                            logger.warning(f"Failed to download playlist item {i+1}: {str(e)}")
                            continue
            
            return results
            
        except Exception as e:
            logger.error(f"Error downloading YouTube playlist: {str(e)}")
            raise
    
    def _download_spotify_playlist(self, url: str, max_items: int) -> List[Dict[str, Any]]:
        """Download Spotify playlist."""
        try:
            import subprocess
            
            temp_dir = tempfile.mkdtemp()
            
            cmd = [
                'spotdl',
                'download',
                url,
                '--output', temp_dir,
                '--format', 'mp3',
                '--max-songs', str(max_items)
            ]
            
            subprocess.run(cmd, check=True, timeout=600)
            
            # Process all downloaded files
            results = []
            temp_path = Path(temp_dir)
            
            for mp3_file in temp_path.glob("*.mp3"):
                final_path = self.download_dir / mp3_file.name
                mp3_file.rename(final_path)
                
                metadata = self._extract_metadata(final_path)
                
                results.append({
                    'file_path': str(final_path),
                    'title': metadata.get('title', mp3_file.stem),
                    'artist': metadata.get('artist', 'Unknown Artist'),
                    'album': metadata.get('album', 'Unknown Album'),
                    'duration': metadata.get('duration'),
                    'url': url,
                    'source': 'spotify'
                })
            
            return results
            
        except Exception as e:
            logger.error(f"Error downloading Spotify playlist: {str(e)}")
            raise
    
    def _spotdl_bitrate(self) -> str:
        """Get bitrate setting for spotdl."""
        quality_map = {
            "best": "320",
            "good": "192", 
            "medium": "128"
        }
        return quality_map.get(self.quality, "192")
    
    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for file system."""
        # Remove or replace problematic characters
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        filename = re.sub(r'\s+', '_', filename)  # Replace spaces with underscores
        return filename[:100]  # Limit length
    
    def _find_downloaded_file(self, title: str) -> Optional[Path]:
        """Find downloaded file by title."""
        safe_title = self._sanitize_filename(title)
        
        # Check for various extensions
        extensions = ['.mp3', '.m4a', '.wav', '.opus', '.webm']
        
        # First, try exact match
        for ext in extensions:
            file_path = self.download_dir / f"{safe_title}{ext}"
            if file_path.exists():
                return file_path
        
        # If exact match not found, look for files containing parts of the title
        title_words = safe_title.lower().split('_')[:3]  # First 3 words
        
        for file_path in self.download_dir.iterdir():
            if file_path.is_file():
                file_stem = file_path.stem.lower()
                # Check if any title words are in the filename
                if any(word in file_stem for word in title_words if len(word) > 3):
                    return file_path
        
        # Last resort: return the most recent file in the directory
        files = [f for f in self.download_dir.iterdir() if f.is_file()]
        if files:
            return max(files, key=lambda f: f.stat().st_mtime)
        
        return None
    
    def _extract_metadata(self, file_path: Path) -> Dict[str, Any]:
        """Extract metadata from audio file."""
        try:
            audio_file = MutagenFile(file_path)
            if not audio_file:
                return {}
            
            metadata = {}
            
            # Common metadata fields
            if hasattr(audio_file, 'info'):
                metadata['duration'] = getattr(audio_file.info, 'length', None)
            
            # Extract tags
            tags = audio_file.tags or {}
            
            # Handle different tag formats
            for key in ['TIT2', 'TITLE', '\xa9nam']:  # Title
                if key in tags:
                    metadata['title'] = str(tags[key][0]) if isinstance(tags[key], list) else str(tags[key])
                    break
            
            for key in ['TPE1', 'ARTIST', '\xa9ART']:  # Artist
                if key in tags:
                    metadata['artist'] = str(tags[key][0]) if isinstance(tags[key], list) else str(tags[key])
                    break
            
            for key in ['TALB', 'ALBUM', '\xa9alb']:  # Album
                if key in tags:
                    metadata['album'] = str(tags[key][0]) if isinstance(tags[key], list) else str(tags[key])
                    break
            
            return metadata
            
        except Exception as e:
            logger.warning(f"Could not extract metadata from {file_path}: {str(e)}")
            return {}
    
    def cleanup(self):
        """Clean up temporary download directory."""
        try:
            import shutil
            if self.download_dir.exists():
                shutil.rmtree(self.download_dir)
                logger.info(f"Cleaned up download directory: {self.download_dir}")
        except Exception as e:
            logger.warning(f"Error during cleanup: {str(e)}")
    
    def get_download_info(self, url: str) -> Dict[str, Any]:
        """
        Get information about a URL without downloading.
        
        Args:
            url: URL to analyze
            
        Returns:
            Dictionary with URL information
        """
        url_type = self.detect_url_type(url)
        
        if url_type == "invalid":
            raise ValueError("Invalid URL provided")
        elif url_type == "unsupported":
            raise ValueError("URL type not supported")
        
        try:
            if url_type.startswith("youtube"):
                with yt_dlp.YoutubeDL({'quiet': True}) as ytdl:
                    info = ytdl.extract_info(url, download=False)
                    
                    return {
                        'type': url_type,
                        'title': info.get('title', 'Unknown'),
                        'duration': info.get('duration'),
                        'uploader': info.get('uploader'),
                        'view_count': info.get('view_count'),
                        'upload_date': info.get('upload_date')
                    }
            
            elif url_type.startswith("spotify"):
                return {
                    'type': url_type,
                    'title': 'Spotify Content',
                    'note': 'Will search for matching tracks on YouTube'
                }
            
            else:
                return {
                    'type': url_type,
                    'title': 'Supported Content',
                    'note': 'Will attempt to download audio'
                }
                
        except Exception as e:
            logger.error(f"Error getting URL info: {str(e)}")
            raise


# Test function
if __name__ == "__main__":
    downloader = URLDownloader()
    
    # Test URL detection
    test_urls = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://open.spotify.com/track/4iV5W9uYEdYUVa79Axb7Rh",
        "https://invalid-url",
        "https://youtube.com/playlist?list=PLrAXtmRdnEQy8G9P8YhGKJbKiYJqn5h9N"
    ]
    
    for url in test_urls:
        url_type = downloader.detect_url_type(url)
        print(f"URL: {url}")
        print(f"Type: {url_type}")
        print("---")