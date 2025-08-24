# Karaoke Video Generator - Setup Guide

## 🚀 Quick Start Guide

### Step 1: Install Python
1. **Download Python**: Go to https://python.org/downloads/
2. **Install Python 3.8+**: Make sure to check "Add Python to PATH" during installation
3. **Verify installation**: Open Command Prompt and run: `python --version`

### Step 2: Install FFmpeg (Required for Video Generation)
1. **Download FFmpeg**: Go to https://ffmpeg.org/download.html
2. **For Windows**: Download the Windows build and extract to a folder (e.g., `C:\ffmpeg`)
3. **Add to PATH**: Add the `bin` folder to your system PATH (e.g., `C:\ffmpeg\bin`)
4. **Verify installation**: Run `ffmpeg -version` in Command Prompt

### Step 3: Set Up the Project
```bash
# Navigate to the project directory
cd "C:\Users\hays_\OneDrive\Desktop\karaoke"

# Create virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Step 4: Launch the Web Application
```bash
# Option 1: Use the startup script (recommended)
python start_web.py

# Option 2: Launch directly
python web_app.py
```

### Step 5: Access the Web Interface
1. Open your web browser
2. Go to: **http://localhost:8000**
3. Upload an audio file and generate your karaoke video!

## 🛠️ Manual Installation Steps

### Install Core Dependencies
```bash
pip install fastapi uvicorn python-multipart
pip install whisperx torch torchaudio
pip install librosa soundfile pydub
pip install ffmpeg-python
pip install numpy scipy pathlib2 tqdm pydantic aiofiles
```

### For Development
```bash
pip install pytest black flake8
```

## 🎯 Usage Instructions

### Web Interface
1. **Upload Audio**: Drag and drop or select an audio file (MP3, WAV, M4A, etc.)
2. **Configure Settings**:
   - **AI Model**: Choose quality vs speed (Base recommended for most users)
   - **Subtitle Format**: ASS for karaoke effects, SRT for simple subtitles
   - **Language**: Leave blank for auto-detection or specify language code
   - **Font Size**: Adjust subtitle size (default: 48)

3. **Generate Video**: Click "Generate Karaoke Video" and wait for processing
4. **Download**: Once complete, download your karaoke video!

### Command Line Interface
```bash
# Basic usage
python karaoke_cli.py song.mp3

# Advanced options
python karaoke_cli.py song.mp3 -o my_karaoke.mp4 --model large-v2 --format ass

# Get audio info
python karaoke_cli.py --info song.mp3

# Help
python karaoke_cli.py --help
```

## ⚡ Performance Tips

### For Faster Processing
- Use smaller Whisper models (tiny, base) for speed
- Use GPU if available (requires CUDA-compatible GPU)
- Ensure sufficient RAM (8GB+ recommended)

### For Better Quality
- Use larger models (medium, large-v2) for accuracy
- Ensure high-quality input audio
- Use ASS format for professional karaoke effects

## 🔧 Troubleshooting

### Common Issues

#### Python Not Found
```
Error: Python was not found
```
**Solution**: Install Python from python.org and make sure "Add to PATH" is checked

#### FFmpeg Not Found
```
Error: FFmpeg not found
```
**Solution**: Download FFmpeg and add to system PATH

#### Dependencies Missing
```
Error: No module named 'fastapi'
```
**Solution**: Install dependencies with `pip install -r requirements.txt`

#### Out of Memory (GPU)
```
Error: CUDA out of memory
```
**Solution**: Use smaller model or switch to CPU processing

#### Slow Processing
- **Use smaller Whisper models** for faster processing
- **Close other applications** to free up resources
- **Use GPU acceleration** if available

### Getting Help

#### Check System Status
```bash
# Check Python version
python --version

# Check FFmpeg
ffmpeg -version

# Check installed packages
pip list

# Test audio processing
python -c "import librosa, whisperx; print('Audio libraries OK')"
```

#### Test Individual Components
```bash
# Test audio processor
python audio_processor.py

# Test transcription (requires WhisperX)
python transcription.py

# Test video generation (requires FFmpeg)
python video_generator.py
```

## 🌐 Web Interface Features

### Real-Time Progress Tracking
- Live progress bar showing processing status
- Step-by-step updates (Audio → Transcription → Subtitles → Video)
- Estimated completion time

### Advanced Settings
- **Model Selection**: Choose between speed and accuracy
- **Language Detection**: Auto-detect or specify language
- **Custom Styling**: Font size and color options
- **Output Formats**: ASS (karaoke) or SRT (simple) subtitles

### File Management
- **Drag & Drop Upload**: Easy file selection
- **Format Validation**: Automatic audio format detection
- **Progress Persistence**: Resume interrupted sessions
- **Automatic Cleanup**: Temporary files are cleaned up

## 📊 System Requirements

### Minimum Requirements
- **OS**: Windows 10, macOS 10.14+, or Linux
- **Python**: 3.8 or higher
- **RAM**: 4GB (8GB recommended)
- **Storage**: 2GB free space
- **Internet**: Required for initial model download

### Recommended Configuration
- **RAM**: 16GB+ for large files
- **GPU**: CUDA-compatible for faster processing
- **CPU**: Multi-core processor
- **Storage**: SSD for better performance

## 🎵 Supported Formats

### Input Audio Formats
- MP3, WAV, M4A, FLAC, OGG, AAC
- Sample rates: 16kHz to 48kHz
- Mono or stereo (converted to mono for processing)

### Output Video Formats
- MP4 (H.264 video, AAC audio)
- 1920x1080 HD resolution
- 30fps video
- Optimized for web streaming

## 🔒 Privacy & Legal

### Data Processing
- **Local Processing**: All processing happens on your computer
- **No Cloud Upload**: Audio files are not sent to external servers
- **Temporary Files**: Automatically cleaned up after processing

### Copyright Notice
- Users are responsible for ensuring they have rights to process audio content
- This tool is for personal and educational use
- Respect copyright laws and artist rights

## 📞 Support

If you encounter issues:

1. **Check this guide** for common solutions
2. **Run diagnostics**: Use `python start_web.py` for automatic checks
3. **Check logs**: Look for error messages in the console
4. **Test components**: Run individual Python modules to isolate issues

### Debug Mode
```bash
# Launch with verbose logging
python karaoke_cli.py song.mp3 --verbose

# Check web app logs
python web_app.py  # Watch console output
```

---

🎤 **Happy Karaoke-ing!** Transform any song into a professional karaoke experience!