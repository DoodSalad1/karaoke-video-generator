# Karaoke Video Generator

An AI-powered app that converts any audio file or URL into a karaoke video with synchronized, highlighted lyrics.

## Features

- **Automatic speech-to-text transcription** with word-level timestamps using WhisperX
- **Professional karaoke video generation** with highlighted lyrics and effects
- **Multi-format support**: MP3, WAV, M4A, FLAC, OGG, AAC, WebM, Opus, MP4
- **URL Processing**: Direct support for YouTube, Spotify, and 50+ platforms
- **Customizable styling**: Fonts, colors, positioning, and karaoke effects
- **Command-line interface** (fully functional)
- **Web interface** (background task issues - see Current Status below)

## Current Status

✅ **CLI Interface**: Fully functional with file and URL support  
🔧 **Web Interface**: Background task execution issues - jobs get stuck at "Processing..."

**Recommendation**: Use the CLI interface for reliable karaoke video generation.

## Requirements

- Python 3.8+
- FFmpeg (for video processing)
- CUDA-compatible GPU (recommended for faster processing)
- Internet connection (for URL downloads)

## Installation

1. Clone the repository
2. Create virtual environment: `python -m venv venv`
3. Activate virtual environment: `venv\Scripts\activate` (Windows) or `source venv/bin/activate` (macOS/Linux)
4. Install dependencies: `pip install -r requirements.txt`

## Usage

### Command Line (Recommended)
```bash
# Process local audio file
python karaoke_cli.py input_audio.mp3 --output karaoke_video.mp4

# Process YouTube URL
python karaoke_cli.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# Process Spotify track
python karaoke_cli.py "https://open.spotify.com/track/4iV5W9uYEdYUVa79Axb7Rh"

# Advanced options
python karaoke_cli.py song.mp3 --model large-v2 --format ass --language en --fontsize 56
```

### Web Interface (Has Issues)
```bash
python web_app.py
```
Then open http://localhost:8000 in your browser.

**Note**: Web interface currently has background task execution issues. Jobs get stuck at "Processing..." - use CLI instead.

## Architecture

- `karaoke_cli.py` - Command-line interface (fully functional)
- `web_app.py` - FastAPI web interface (background task issues)
- `audio_processor.py` - Audio file handling and preprocessing
- `transcription.py` - WhisperX integration for speech-to-text with word timestamps
- `subtitle_generator.py` - SRT/ASS subtitle file generation with karaoke effects
- `video_generator.py` - FFmpeg video processing pipeline
- `url_downloader.py` - YouTube, Spotify, and multi-platform URL support

## Troubleshooting

**Web interface stuck at "Processing..."**: This is a known issue with FastAPI background tasks. Use the CLI interface instead.

For more detailed documentation, see [CLAUDE.md](CLAUDE.md).