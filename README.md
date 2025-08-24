# Karaoke Video Generator

An AI-powered app that converts any audio file into a karaoke video with synchronized, highlighted lyrics.

## Features

- Automatic speech-to-text transcription with word-level timestamps
- Professional karaoke video generation with highlighted lyrics
- Support for multiple audio formats (MP3, WAV, M4A)
- Customizable text styling and positioning
- Command-line and web interfaces

## Requirements

- Python 3.8+
- FFmpeg (for video processing)
- CUDA-compatible GPU (recommended for faster processing)

## Installation

1. Clone the repository
2. Create virtual environment: `python -m venv venv`
3. Activate virtual environment: `venv\Scripts\activate` (Windows) or `source venv/bin/activate` (macOS/Linux)
4. Install dependencies: `pip install -r requirements.txt`

## Usage

### Command Line
```bash
python karaoke_cli.py input_audio.mp3 --output karaoke_video.mp4
```

### Web Interface
```bash
python app.py
```
Then open http://localhost:8000 in your browser.

## Architecture

- `audio_processor.py` - Audio file handling and preprocessing
- `transcription.py` - WhisperX integration for speech-to-text
- `subtitle_generator.py` - SRT/ASS subtitle file generation
- `video_generator.py` - FFmpeg video processing pipeline
- `karaoke_cli.py` - Command-line interface
- `app.py` - Web API server