"""
Web application for the Karaoke Video Generator.
FastAPI-based web server with file upload and progress tracking.
"""

import asyncio
import logging
import os
import threading
import uuid
from pathlib import Path
from typing import Dict, Any, Optional
import json
import time

from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Form
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, validator
import uvicorn
import validators

from audio_processor import AudioProcessor
from transcription import TranscriptionEngine
from video_generator import VideoGenerator
from subtitle_generator import SubtitleGenerator
from url_downloader import URLDownloader

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Karaoke Video Generator", version="1.0.0")

# Create directories
UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("output")
STATIC_DIR = Path("static")

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
# NOTE: Removed output static mount - now using custom streaming endpoint

# Job persistence
JOBS_FILE = OUTPUT_DIR / "jobs.json"
jobs_lock = threading.Lock()

def _save_jobs_unsafe():
    """Save jobs to JSON file without locking (caller must hold lock)."""
    try:
        with open(JOBS_FILE, 'w') as f:
            # Convert to serializable format
            serializable_jobs = {}
            for job_id, job_data in jobs.items():
                serializable_jobs[job_id] = dict(job_data)
            json.dump(serializable_jobs, f, indent=2, default=str)
    except Exception as e:
        logger.error(f"Failed to save jobs: {e}")

def save_jobs():
    """Save jobs to JSON file with thread safety."""
    with jobs_lock:
        _save_jobs_unsafe()

def load_jobs():
    """Load jobs from JSON file."""
    global jobs
    try:
        if JOBS_FILE.exists():
            with open(JOBS_FILE, 'r') as f:
                loaded_jobs = json.load(f)
                # Clean up old completed jobs (older than 24 hours)
                current_time = time.time()
                cleaned_jobs = {}
                for job_id, job_data in loaded_jobs.items():
                    # Keep jobs that are still processing or completed recently
                    if (job_data.get("status") in ["processing", "queued"] or 
                        (job_data.get("status") == "completed" and 
                         current_time - job_data.get("timestamp", 0) < 86400)):  # 24 hours
                        cleaned_jobs[job_id] = job_data
                jobs = cleaned_jobs
                logger.info(f"Loaded {len(jobs)} jobs from persistence file")
        else:
            jobs = {}
            logger.info("No existing jobs file found, starting fresh")
    except Exception as e:
        logger.error(f"Failed to load jobs: {e}")
        jobs = {}

def update_job(job_id: str, updates: Dict[str, Any]):
    """Thread-safe job update with persistence."""
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(updates)
            jobs[job_id]["timestamp"] = time.time()
            _save_jobs_unsafe()

# Global job tracking
jobs: Dict[str, Dict[str, Any]] = {}
load_jobs()  # Load existing jobs on startup

# Initialize components
audio_processor = AudioProcessor()
transcription_engine = TranscriptionEngine(model_size="base")
url_downloader = URLDownloader()
subtitle_generator = SubtitleGenerator()
video_generator = VideoGenerator()


class JobStatus(BaseModel):
    job_id: str
    status: str  # "processing", "completed", "error"
    progress: float  # 0-100
    message: str
    result_url: Optional[str] = None
    error: Optional[str] = None


class ProcessingConfig(BaseModel):
    model_size: str = "base"
    subtitle_format: str = "ass"
    language: Optional[str] = None
    font_size: int = 48
    font_color: str = "white"
    highlight_color: str = "orange"
    # Enhanced karaoke options
    use_enhanced_karaoke: bool = True  # Enable bouncing ball by default
    lead_time_ms: int = 300  # Milliseconds to highlight words early
    ball_size: int = 20  # Ball size in pixels
    ball_color: str = "lime"  # Ball color
    bounce_height: int = 30  # Pixels to bounce up
    bounce_duration: int = 200  # Milliseconds for bounce animation


class URLRequest(BaseModel):
    url: str
    quality: str = "best"
    keep_downloaded: bool = False
    config: ProcessingConfig = ProcessingConfig()
    
    @validator('url')
    def validate_url(cls, v):
        # Temporarily disabled URL validation for debugging
        logger.info(f"🔍 URLRequest validation called for: {v}")
        return v
    
    @validator('quality')
    def validate_quality(cls, v):
        if v not in ['best', 'good', 'medium']:
            raise ValueError('Quality must be best, good, or medium')
        return v


class URLInfoRequest(BaseModel):
    url: str
    
    @validator('url')
    def validate_url(cls, v):
        # Temporarily disabled URL validation for debugging
        logger.info(f"🔍 URLInfoRequest validation called for: {v}")
        return v


def process_karaoke_video(job_id: str, audio_file_path: str, config: ProcessingConfig):
    """Background task to process karaoke video generation."""
    logger.info(f"🚀 BACKGROUND TASK STARTED: job {job_id}")
    logger.info(f"📁 Processing file: {audio_file_path}")
    logger.info(f"⚙️ Config: {config}")
    
    try:
        
        # Step 1: Audio Processing
        logger.info(f"🎵 Step 1/4: Starting audio processing for job {job_id}")
        update_job(job_id, {
            "status": "processing",
            "progress": 15,
            "message": "🎵 Step 1/4: Processing uploaded audio file..."
        })
        
        if not audio_processor.validate_audio_file(audio_file_path):
            raise ValueError("Invalid audio file")
        
        audio_data, sample_rate = audio_processor.load_audio(audio_file_path)
        processed_audio = audio_processor.preprocess_audio(audio_data, sample_rate)
        
        # Step 2: AI Transcription
        update_job(job_id, {
            "progress": 35,
            "message": "🤖 Step 2/4: Loading AI model and transcribing audio..."
        })
        
        transcription_result = transcription_engine.transcribe_with_alignment(
            processed_audio, sample_rate, config.language
        )
        
        word_count = len(transcription_result.get("word_timestamps", []))
        detected_language = transcription_result.get("language", "unknown")
        logger.info(f"Job {job_id}: Found {word_count} words in {detected_language}")
        
        # Step 3: Subtitle Generation
        update_job(job_id, {
            "progress": 65,
            "message": f"📄 Step 3/4: Generating karaoke subtitles ({word_count} words in {detected_language})..."
        })
        
        # Step 3: Generate subtitles
        style_config = {
            'fontsize': config.font_size,
            'primary_color': '&H00FFFFFF' if config.font_color == 'white' else '&H00000000',
            'secondary_color': '&H000080FF' if config.highlight_color == 'orange' else '&H00FF0000'
        }
        
        # Ball configuration for enhanced karaoke
        ball_config = {
            'size': config.ball_size,
            'color': f'&H0000FF00' if config.ball_color == 'lime' else '&H000080FF',  # Convert color to ASS format
            'bounce_height': config.bounce_height,
            'bounce_duration': config.bounce_duration
        }
        
        if config.subtitle_format.lower() == "ass":
            if config.use_enhanced_karaoke:
                # Use enhanced karaoke with bouncing ball
                subtitle_path = subtitle_generator.generate_enhanced_ass_karaoke(
                    transcription_result, 
                    output_path=OUTPUT_DIR / f"{job_id}_enhanced_karaoke.ass",
                    style_config=style_config,
                    ball_config=ball_config,
                    lead_time_ms=config.lead_time_ms
                )
            else:
                # Use standard karaoke with lead time
                subtitle_path = subtitle_generator.generate_ass_karaoke(
                    transcription_result, 
                    output_path=OUTPUT_DIR / f"{job_id}_karaoke.ass",
                    style_config=style_config,
                    lead_time_ms=config.lead_time_ms
                )
        else:
            subtitle_path = subtitle_generator.generate_srt(
                transcription_result,
                output_path=OUTPUT_DIR / f"{job_id}_subtitles.srt"
            )
        
        # Step 4: Video Generation with timeout
        update_job(job_id, {
            "progress": 85,
            "message": "🎬 Step 4/4: Creating karaoke video with synchronized lyrics..."
        })
        
        output_video_path = OUTPUT_DIR / f"{job_id}_karaoke.mp4"
        
        try:
            # Direct video generation call (timeout handling removed temporarily for debugging)
            final_video = video_generator.create_karaoke_video_with_audio(
                audio_path=audio_file_path,
                subtitle_path=subtitle_path,
                output_path=str(output_video_path),
                style_config=style_config
            )
            logger.info(f"Video generation completed: {final_video}")
        except Exception as video_error:
            logger.error(f"Video generation failed: {str(video_error)}")
            raise
        
        # Get video info for completion message
        video_info = video_generator.get_video_info(final_video)
        duration_text = f" ({video_info['duration']:.1f}s)" if video_info else ""
        
        # Complete job
        update_job(job_id, {
            "status": "completed",
            "progress": 100,
            "message": f"✅ Karaoke video generated successfully{duration_text}! Ready to download.",
            "result_url": f"/download/{job_id}"
        })
        
        logger.info(f"✅ BACKGROUND TASK COMPLETED SUCCESSFULLY: job {job_id}")
        logger.info(f"🎬 Final video: {final_video}")
        
    except Exception as e:
        logger.error(f"❌ BACKGROUND TASK FAILED: job {job_id}")
        logger.error(f"❌ Error: {str(e)}")
        import traceback
        logger.error(f"❌ Full traceback: {traceback.format_exc()}")
        
        update_job(job_id, {
            "status": "error",
            "error": str(e),
            "message": f"Error: {str(e)}"
        })


def process_karaoke_from_url(job_id: str, url: str, quality: str, keep_downloaded: bool, config: ProcessingConfig):
    """Background task to process karaoke video generation from URL."""
    logger.info(f"🚀 URL BACKGROUND TASK STARTED: job {job_id}")
    logger.info(f"🔗 Processing URL: {url}")
    logger.info(f"⚙️ Quality: {quality}, Keep: {keep_downloaded}")
    logger.info(f"⚙️ Config: {config}")
    
    downloaded_file = None
    try:
        
        # Step 1: URL Analysis
        update_job(job_id, {
            "status": "processing",
            "progress": 5,
            "message": "🔍 Step 1/6: Analyzing URL..."
        })
        
        url_type = url_downloader.detect_url_type(url)
        if url_type in ["invalid", "unsupported"]:
            raise ValueError(f"URL not supported: {url_type}")
        
        # Step 2: Audio Download
        update_job(job_id, {
            "progress": 15,
            "message": f"📥 Step 2/6: Downloading audio from {url_type.replace('_', ' ').title()}..."
        })
        
        if url_type.startswith("youtube"):
            download_info = url_downloader.download_youtube(url)
        elif url_type.startswith("spotify"):
            download_info = url_downloader.download_spotify(url)
        else:
            download_info = url_downloader.download_youtube(url)
        
        downloaded_file = download_info['file_path']
        audio_file_path = downloaded_file
        
        # Step 3: Audio Processing
        update_job(job_id, {
            "progress": 30,
            "message": f"🎵 Step 3/6: Processing audio - '{download_info.get('title', 'Unknown')}'..."
        })
        
        if not audio_processor.validate_audio_file(audio_file_path):
            raise ValueError("Downloaded audio file is invalid")
        
        audio_data, sample_rate = audio_processor.load_audio(audio_file_path)
        processed_audio = audio_processor.preprocess_audio(audio_data, sample_rate)
        
        # Step 4: Model Loading & Transcription  
        update_job(job_id, {
            "progress": 45,
            "message": "🤖 Step 4/6: Loading AI model and transcribing audio..."
        })
        
        transcription_result = transcription_engine.transcribe_with_alignment(
            processed_audio, sample_rate, config.language
        )
        
        word_count = len(transcription_result.get("word_timestamps", []))
        detected_language = transcription_result.get("language", "unknown")
        
        # Step 5: Subtitle Generation
        update_job(job_id, {
            "progress": 70,
            "message": f"📄 Step 5/6: Generating karaoke subtitles ({word_count} words in {detected_language})..."
        })
        
        # Step 5: Generate subtitles
        style_config = {
            'fontsize': config.font_size,
            'primary_color': '&H00FFFFFF' if config.font_color == 'white' else '&H00000000',
            'secondary_color': '&H000080FF' if config.highlight_color == 'orange' else '&H00FF0000'
        }
        
        # Ball configuration for enhanced karaoke
        ball_config = {
            'size': config.ball_size,
            'color': f'&H0000FF00' if config.ball_color == 'lime' else '&H000080FF',  # Convert color to ASS format
            'bounce_height': config.bounce_height,
            'bounce_duration': config.bounce_duration
        }
        
        if config.subtitle_format.lower() == "ass":
            if config.use_enhanced_karaoke:
                # Use enhanced karaoke with bouncing ball
                subtitle_path = subtitle_generator.generate_enhanced_ass_karaoke(
                    transcription_result, 
                    output_path=OUTPUT_DIR / f"{job_id}_enhanced_karaoke.ass",
                    style_config=style_config,
                    ball_config=ball_config,
                    lead_time_ms=config.lead_time_ms
                )
            else:
                # Use standard karaoke with lead time
                subtitle_path = subtitle_generator.generate_ass_karaoke(
                    transcription_result, 
                    output_path=OUTPUT_DIR / f"{job_id}_karaoke.ass",
                    style_config=style_config,
                    lead_time_ms=config.lead_time_ms
                )
        else:
            subtitle_path = subtitle_generator.generate_srt(
                transcription_result,
                output_path=OUTPUT_DIR / f"{job_id}_subtitles.srt"
            )
        
        # Step 6: Video Generation with timeout
        update_job(job_id, {
            "progress": 85,
            "message": "🎬 Step 6/6: Creating karaoke video with synchronized lyrics..."
        })
        
        output_video_path = OUTPUT_DIR / f"{job_id}_karaoke.mp4"
        
        try:
            # Direct video generation call (timeout handling removed temporarily for debugging)
            final_video = video_generator.create_karaoke_video_with_audio(
                audio_path=audio_file_path,
                subtitle_path=subtitle_path,
                output_path=str(output_video_path),
                style_config=style_config
            )
            logger.info(f"URL job video generation completed: {final_video}")
        except Exception as video_error:
            logger.error(f"URL job video generation failed: {str(video_error)}")
            raise
        
        # Get video info for completion message
        video_info = video_generator.get_video_info(final_video)
        duration_text = f" ({video_info['duration']:.1f}s)" if video_info else ""
        
        # Complete job
        update_job(job_id, {
            "status": "completed",
            "progress": 100,
            "message": f"✅ Karaoke video generated successfully{duration_text}! Ready to download.",
            "result_url": f"/download/{job_id}",
            "download_info": download_info
        })
        
        logger.info(f"✅ URL BACKGROUND TASK COMPLETED SUCCESSFULLY: job {job_id}")
        logger.info(f"🎬 Final video: {final_video}")
        
    except Exception as e:
        logger.error(f"❌ URL BACKGROUND TASK FAILED: job {job_id}")
        logger.error(f"❌ Error: {str(e)}")
        import traceback
        logger.error(f"❌ Full traceback: {traceback.format_exc()}")
        
        update_job(job_id, {
            "status": "error",
            "error": str(e),
            "message": f"Error: {str(e)}"
        })
    
    finally:
        # Cleanup downloaded file if requested
        if downloaded_file and not keep_downloaded:
            try:
                os.unlink(downloaded_file)
                logger.info(f"Cleaned up downloaded file: {downloaded_file}")
            except Exception as e:
                logger.warning(f"Could not clean up downloaded file: {e}")


@app.get("/", response_class=HTMLResponse)
async def home():
    """Serve the main web interface."""
    html_content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Karaoke Video Generator</title>
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                padding: 20px;
            }
            .container {
                max-width: 800px;
                margin: 0 auto;
                background: white;
                border-radius: 20px;
                padding: 40px;
                box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            }
            h1 {
                text-align: center;
                color: #333;
                margin-bottom: 10px;
                font-size: 2.5em;
            }
            .subtitle {
                text-align: center;
                color: #666;
                margin-bottom: 40px;
                font-size: 1.2em;
            }
            .upload-area {
                border: 3px dashed #ddd;
                border-radius: 10px;
                padding: 60px 20px;
                text-align: center;
                transition: border-color 0.3s ease;
                background: #fafafa;
                margin-bottom: 30px;
            }
            .upload-area:hover {
                border-color: #667eea;
                background: #f0f4ff;
            }
            .upload-area.dragover {
                border-color: #667eea;
                background: #e8f0fe;
            }
            .upload-icon {
                font-size: 4em;
                color: #ddd;
                margin-bottom: 20px;
            }
            .upload-text {
                color: #666;
                font-size: 1.1em;
                margin-bottom: 20px;
            }
            .file-input {
                display: none;
            }
            .upload-btn {
                background: #667eea;
                color: white;
                border: none;
                padding: 15px 30px;
                border-radius: 8px;
                font-size: 1.1em;
                cursor: pointer;
                transition: background 0.3s ease;
            }
            .upload-btn:hover {
                background: #5a6fd8;
            }
            .config-section {
                background: #f8f9fa;
                border-radius: 10px;
                padding: 25px;
                margin: 30px 0;
            }
            .config-row {
                display: flex;
                gap: 20px;
                margin-bottom: 20px;
                flex-wrap: wrap;
            }
            .config-group {
                flex: 1;
                min-width: 150px;
            }
            label {
                display: block;
                color: #555;
                margin-bottom: 8px;
                font-weight: 500;
            }
            select, input {
                width: 100%;
                padding: 12px;
                border: 2px solid #ddd;
                border-radius: 6px;
                font-size: 1em;
                transition: border-color 0.3s ease;
            }
            select:focus, input:focus {
                outline: none;
                border-color: #667eea;
            }
            .generate-btn {
                width: 100%;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                border: none;
                padding: 18px;
                border-radius: 10px;
                font-size: 1.2em;
                font-weight: 600;
                cursor: pointer;
                transition: transform 0.2s ease;
                margin-top: 20px;
            }
            .generate-btn:hover {
                transform: translateY(-2px);
            }
            .generate-btn:disabled {
                background: #ccc;
                cursor: not-allowed;
                transform: none;
            }
            .progress-section {
                margin-top: 30px;
                padding: 25px;
                background: #f8f9fa;
                border-radius: 10px;
                display: none;
                border: 2px solid #e9ecef;
            }
            .progress-bar {
                width: 100%;
                height: 25px;
                background: #e9ecef;
                border-radius: 12px;
                overflow: hidden;
                margin: 15px 0;
                box-shadow: inset 0 2px 4px rgba(0,0,0,0.1);
            }
            .progress-fill {
                height: 100%;
                background: linear-gradient(90deg, #667eea, #764ba2);
                width: 0%;
                transition: width 0.3s ease;
                border-radius: 12px;
                position: relative;
            }
            .progress-fill::after {
                content: '';
                position: absolute;
                top: 0;
                left: 0;
                bottom: 0;
                right: 0;
                background: linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent);
                animation: shimmer 2s infinite;
            }
            @keyframes shimmer {
                0% { transform: translateX(-100%); }
                100% { transform: translateX(100%); }
            }
            #progressMessage {
                font-size: 16px;
                font-weight: 600;
                color: #495057;
                background: white;
                padding: 12px;
                border-radius: 8px;
                border-left: 4px solid #667eea;
                margin: 10px 0;
                min-height: 20px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            }
            .result-section {
                margin-top: 30px;
                padding: 25px;
                background: #d4edda;
                border: 1px solid #c3e6cb;
                border-radius: 10px;
                display: none;
            }
            .download-btn {
                background: #28a745;
                color: white;
                border: none;
                padding: 15px 30px;
                border-radius: 8px;
                font-size: 1.1em;
                cursor: pointer;
                text-decoration: none;
                display: inline-block;
                transition: background 0.3s ease;
            }
            .download-btn:hover {
                background: #218838;
            }
            .error-section {
                margin-top: 30px;
                padding: 25px;
                background: #f8d7da;
                border: 1px solid #f5c6cb;
                border-radius: 10px;
                display: none;
            }
            .selected-file {
                margin-top: 20px;
                padding: 15px;
                background: #e8f5e8;
                border-radius: 8px;
                display: none;
            }
            .input-tabs {
                display: flex;
                margin-bottom: 30px;
                border-radius: 10px;
                overflow: hidden;
                box-shadow: 0 2px 5px rgba(0,0,0,0.1);
            }
            .tab-button {
                flex: 1;
                padding: 15px;
                background: #f0f0f0;
                border: none;
                cursor: pointer;
                font-size: 1.1em;
                transition: background 0.3s ease;
            }
            .tab-button.active {
                background: #667eea;
                color: white;
            }
            .tab-button:hover:not(.active) {
                background: #e0e0e0;
            }
            .tab-content {
                display: none;
            }
            .tab-content.active {
                display: block;
            }
            .url-input {
                width: 100%;
                padding: 15px;
                border: 2px solid #ddd;
                border-radius: 8px;
                font-size: 1.1em;
                margin-bottom: 20px;
            }
            .url-input:focus {
                border-color: #667eea;
                outline: none;
            }
            .url-info {
                background: #f0f4ff;
                border-radius: 8px;
                padding: 15px;
                margin-bottom: 20px;
                display: none;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎤 Karaoke Video Generator</h1>
            <p class="subtitle">Transform any song into a professional karaoke video with AI-powered lyrics</p>
            
            <div class="input-tabs">
                <button class="tab-button active" onclick="switchTab('file')">📁 Upload File</button>
                <button class="tab-button" onclick="switchTab('url')">🔗 From URL</button>
            </div>
            
            <div id="fileTab" class="tab-content active">
                <div class="upload-area" id="uploadArea">
                    <div class="upload-icon">🎵</div>
                    <div class="upload-text">
                        Drag and drop your audio file here, or click to select<br>
                        <small>Supports MP3, WAV, M4A, FLAC, OGG, AAC</small>
                    </div>
                    <button class="upload-btn" onclick="document.getElementById('audioFile').click()">
                        Choose Audio File
                    </button>
                    <input type="file" id="audioFile" class="file-input" accept="audio/*,.mp4,.webm">
                </div>
                
                <div class="selected-file" id="selectedFile">
                    <strong>Selected file:</strong> <span id="fileName"></span>
                </div>
            </div>
            
            <div id="urlTab" class="tab-content">
                <input type="text" id="urlInput" class="url-input" placeholder="Paste YouTube, Spotify, or other supported URL here..." onchange="checkUrl()">
                
                <div class="url-info" id="urlInfo">
                    <strong>URL Info:</strong>
                    <div id="urlDetails"></div>
                </div>
                
                <div class="config-row">
                    <div class="config-group">
                        <label for="audioQuality">Download Quality</label>
                        <select id="audioQuality">
                            <option value="best" selected>Best Quality</option>
                            <option value="good">Good Quality (192kbps)</option>
                            <option value="medium">Medium Quality (128kbps)</option>
                        </select>
                    </div>
                    <div class="config-group">
                        <label>
                            <input type="checkbox" id="keepDownloaded"> Keep downloaded file
                        </label>
                    </div>
                </div>
            </div>
            
            <div class="config-section">
                <h3>⚙️ Settings</h3>
                <div class="config-row">
                    <div class="config-group">
                        <label for="modelSize">AI Model Quality</label>
                        <select id="modelSize">
                            <option value="tiny">Tiny (Fast)</option>
                            <option value="base" selected>Base (Recommended)</option>
                            <option value="small">Small (Better)</option>
                            <option value="medium">Medium (High Quality)</option>
                            <option value="large-v2">Large (Best Quality)</option>
                        </select>
                    </div>
                    <div class="config-group">
                        <label for="subtitleFormat">Subtitle Format</label>
                        <select id="subtitleFormat">
                            <option value="ass" selected>ASS (Karaoke Effects)</option>
                            <option value="srt">SRT (Simple)</option>
                        </select>
                    </div>
                </div>
                <div class="config-row">
                    <div class="config-group">
                        <label for="language">Language (Optional)</label>
                        <select id="language">
                            <option value="">Auto-detect</option>
                            <option value="en">English</option>
                            <option value="es">Spanish</option>
                            <option value="fr">French</option>
                            <option value="de">German</option>
                            <option value="it">Italian</option>
                            <option value="pt">Portuguese</option>
                            <option value="ja">Japanese</option>
                            <option value="ko">Korean</option>
                            <option value="zh">Chinese</option>
                        </select>
                    </div>
                    <div class="config-group">
                        <label for="fontSize">Font Size</label>
                        <input type="number" id="fontSize" value="48" min="24" max="72">
                    </div>
                </div>
            </div>
            
            <button class="generate-btn" id="generateBtn" onclick="startGeneration()" disabled>
                🚀 Generate Karaoke Video
            </button>
            
            <div class="progress-section" id="progressSection">
                <h3>🔄 Processing...</h3>
                <div class="progress-bar">
                    <div class="progress-fill" id="progressFill"></div>
                </div>
                <p id="progressMessage">Starting...</p>
            </div>
            
            <div class="result-section" id="resultSection">
                <h3>🎉 Your karaoke video is ready!</h3>
                <p>Video generated successfully. Click below to download:</p>
                <br>
                <a href="#" class="download-btn" id="downloadBtn">📥 Download Video</a>
            </div>
            
            <div class="error-section" id="errorSection">
                <h3>❌ Error</h3>
                <p id="errorMessage"></p>
            </div>
        </div>

        <script>
            let selectedFile = null;
            let selectedUrl = null;
            let currentJobId = null;
            let inputMode = 'file'; // 'file' or 'url'

            // Tab switching
            function switchTab(tab) {
                inputMode = tab;
                
                // Update tab buttons
                document.querySelectorAll('.tab-button').forEach(btn => btn.classList.remove('active'));
                event.target.classList.add('active');
                
                // Update tab content
                document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
                document.getElementById(tab + 'Tab').classList.add('active');
                
                // Reset selection
                selectedFile = null;
                selectedUrl = null;
                document.getElementById('selectedFile').style.display = 'none';
                document.getElementById('urlInfo').style.display = 'none';
                updateGenerateButton();
            }

            // URL handling
            async function checkUrl() {
                const url = document.getElementById('urlInput').value.trim();
                const urlInfo = document.getElementById('urlInfo');
                const urlDetails = document.getElementById('urlDetails');
                
                if (!url) {
                    urlInfo.style.display = 'none';
                    selectedUrl = null;
                    updateGenerateButton();
                    return;
                }
                
                try {
                    const response = await fetch('/url-info', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ url: url })
                    });
                    
                    if (response.ok) {
                        const result = await response.json();
                        const info = result.info;
                        
                        selectedUrl = url;
                        urlDetails.innerHTML = `
                            <strong>Type:</strong> ${info.type || 'Unknown'}<br>
                            <strong>Title:</strong> ${info.title || 'Unknown'}<br>
                            ${info.duration ? `<strong>Duration:</strong> ${Math.floor(info.duration/60)}:${String(Math.floor(info.duration%60)).padStart(2,'0')}<br>` : ''}
                            ${info.uploader ? `<strong>Uploader:</strong> ${info.uploader}<br>` : ''}
                            ${info.note ? `<em>${info.note}</em>` : ''}
                        `;
                        urlInfo.style.display = 'block';
                    } else {
                        const error = await response.json();
                        urlDetails.innerHTML = `<span style="color: red;">Error: ${error.detail}</span>`;
                        urlInfo.style.display = 'block';
                        selectedUrl = null;
                    }
                } catch (error) {
                    urlDetails.innerHTML = `<span style="color: red;">Error checking URL: ${error.message}</span>`;
                    urlInfo.style.display = 'block';
                    selectedUrl = null;
                }
                
                updateGenerateButton();
            }

            function updateGenerateButton() {
                const generateBtn = document.getElementById('generateBtn');
                const canGenerate = (inputMode === 'file' && selectedFile) || (inputMode === 'url' && selectedUrl);
                generateBtn.disabled = !canGenerate;
            }

            // File upload handling
            const uploadArea = document.getElementById('uploadArea');
            const audioFile = document.getElementById('audioFile');
            const generateBtn = document.getElementById('generateBtn');

            uploadArea.addEventListener('dragover', (e) => {
                e.preventDefault();
                uploadArea.classList.add('dragover');
            });

            uploadArea.addEventListener('dragleave', () => {
                uploadArea.classList.remove('dragover');
            });

            uploadArea.addEventListener('drop', (e) => {
                e.preventDefault();
                uploadArea.classList.remove('dragover');
                const files = e.dataTransfer.files;
                if (files.length > 0) {
                    handleFileSelect(files[0]);
                }
            });

            audioFile.addEventListener('change', (e) => {
                if (e.target.files.length > 0) {
                    handleFileSelect(e.target.files[0]);
                }
            });

            function handleFileSelect(file) {
                selectedFile = file;
                document.getElementById('selectedFile').style.display = 'block';
                document.getElementById('fileName').textContent = file.name;
                updateGenerateButton();
            }

            async function startGeneration() {
                const canGenerate = (inputMode === 'file' && selectedFile) || (inputMode === 'url' && selectedUrl);
                if (!canGenerate) return;

                // Show progress section
                document.getElementById('progressSection').style.display = 'block';
                document.getElementById('resultSection').style.display = 'none';
                document.getElementById('errorSection').style.display = 'none';
                generateBtn.disabled = true;

                try {
                    let response;
                    
                    if (inputMode === 'file') {
                        // File upload mode
                        const formData = new FormData();
                        formData.append('audio_file', selectedFile);
                        formData.append('model_size', document.getElementById('modelSize').value);
                        formData.append('subtitle_format', document.getElementById('subtitleFormat').value);
                        formData.append('language', document.getElementById('language').value || null);
                        formData.append('font_size', document.getElementById('fontSize').value);
                        formData.append('font_color', 'white');
                        formData.append('highlight_color', 'orange');

                        response = await fetch('/generate', {
                            method: 'POST',
                            body: formData
                        });
                    } else {
                        // URL mode
                        const requestData = {
                            url: selectedUrl,
                            quality: document.getElementById('audioQuality').value,
                            keep_downloaded: document.getElementById('keepDownloaded').checked,
                            config: {
                                model_size: document.getElementById('modelSize').value,
                                subtitle_format: document.getElementById('subtitleFormat').value,
                                language: document.getElementById('language').value || null,
                                font_size: parseInt(document.getElementById('fontSize').value),
                                font_color: 'white',
                                highlight_color: 'orange'
                            }
                        };

                        response = await fetch('/generate-from-url', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json',
                            },
                            body: JSON.stringify(requestData)
                        });
                    }

                    if (!response.ok) throw new Error('Failed to start processing');

                    const result = await response.json();
                    currentJobId = result.job_id;

                    // Poll for progress
                    pollProgress();

                } catch (error) {
                    showError('Failed to start processing: ' + error.message);
                }
            }

            let pollRetryCount = 0;
            const MAX_RETRIES = 5;
            const BASE_POLL_INTERVAL = 3000; // 3 seconds base interval
            
            async function pollProgress() {
                if (!currentJobId) return;

                try {
                    const response = await fetch(`/status/${currentJobId}`);
                    
                    if (!response.ok) {
                        if (response.status === 404) {
                            // Job not found - likely server restart or job expired
                            handleJobNotFound();
                            return;
                        }
                        throw new Error(`Server responded with ${response.status}: ${response.statusText}`);
                    }

                    const status = await response.json();
                    
                    // Reset retry count on successful request
                    pollRetryCount = 0;

                    // Update progress
                    document.getElementById('progressFill').style.width = status.progress + '%';
                    document.getElementById('progressMessage').textContent = status.message;

                    if (status.status === 'completed') {
                        // Show result
                        document.getElementById('progressSection').style.display = 'none';
                        document.getElementById('resultSection').style.display = 'block';
                        document.getElementById('downloadBtn').href = status.result_url;
                        generateBtn.disabled = false;
                        currentJobId = null; // Clear job ID
                    } else if (status.status === 'error') {
                        showError(status.error || 'Processing failed');
                        currentJobId = null; // Clear job ID
                    } else {
                        // Continue polling with base interval
                        setTimeout(pollProgress, BASE_POLL_INTERVAL);
                    }

                } catch (error) {
                    console.warn('Polling error:', error.message);
                    handlePollError(error);
                }
            }
            
            function handleJobNotFound() {
                showError('Job not found. This may happen if the server was restarted or the job expired. Please try generating the video again.');
                currentJobId = null;
            }
            
            function handlePollError(error) {
                pollRetryCount++;
                
                if (pollRetryCount >= MAX_RETRIES) {
                    // Max retries reached
                    showError('Lost connection to server after multiple attempts. Please check your internet connection and try again.');
                    currentJobId = null;
                    return;
                }
                
                // Exponential backoff: 3s, 6s, 12s, 24s, 48s
                const retryDelay = BASE_POLL_INTERVAL * Math.pow(2, pollRetryCount - 1);
                const maxDelay = 30000; // Cap at 30 seconds
                const actualDelay = Math.min(retryDelay, maxDelay);
                
                // Show retry message
                const progressMessage = document.getElementById('progressMessage');
                progressMessage.textContent = `Connection issue. Retrying in ${Math.ceil(actualDelay/1000)}s... (${pollRetryCount}/${MAX_RETRIES})`;
                
                console.log(`Retrying poll in ${actualDelay}ms (attempt ${pollRetryCount}/${MAX_RETRIES})`);
                setTimeout(pollProgress, actualDelay);
            }

            function showError(message) {
                document.getElementById('progressSection').style.display = 'none';
                document.getElementById('errorSection').style.display = 'block';
                document.getElementById('errorMessage').textContent = message;
                updateGenerateButton();
            }

            // Initialize the interface
            function initializeInterface() {
                // Clear any cached job state
                currentJobId = null;
                // Reset all sections
                document.getElementById('progressSection').style.display = 'none';
                document.getElementById('resultSection').style.display = 'none';
                document.getElementById('errorSection').style.display = 'none';
                // Update button state
                updateGenerateButton();
            }
            
            // Initialize on page load
            initializeInterface();
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


@app.post("/generate")
async def generate_karaoke(
    background_tasks: BackgroundTasks,
    audio_file: UploadFile = File(...),
    model_size: str = Form("base"),
    subtitle_format: str = Form("ass"),
    language: Optional[str] = Form(None),
    font_size: int = Form(48),
    font_color: str = Form("white"),
    highlight_color: str = Form("orange")
):
    """Start karaoke video generation."""
    
    # Validate file type
    if not audio_file.content_type or not audio_file.content_type.startswith('audio/'):
        raise HTTPException(status_code=400, detail="Please upload an audio file")
    
    # Generate unique job ID
    job_id = str(uuid.uuid4())
    
    # Save uploaded file
    file_path = UPLOAD_DIR / f"{job_id}_{audio_file.filename}"
    
    try:
        with open(file_path, "wb") as buffer:
            content = await audio_file.read()
            buffer.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    # Initialize job status
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "processing",
            "progress": 0,
            "message": "Job queued...",
            "result_url": None,
            "error": None,
            "timestamp": time.time()
        }
        save_jobs()
    
    # Create processing config
    config = ProcessingConfig(
        model_size=model_size,
        subtitle_format=subtitle_format,
        language=language if language else None,
        font_size=font_size,
        font_color=font_color,
        highlight_color=highlight_color
    )
    
    # Start background processing
    background_tasks.add_task(process_karaoke_video, job_id, str(file_path), config)
    
    return {"job_id": job_id, "message": "Processing started"}


@app.get("/status/{job_id}")
async def get_job_status(job_id: str):
    """Get the status of a processing job."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return jobs[job_id]


@app.get("/download/{job_id}")
async def download_video(job_id: str):
    """Download the generated karaoke video with proper streaming support."""
    # Check if job exists and is completed
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = jobs[job_id]
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="Job not completed yet")
    
    # Construct video file path
    video_path = OUTPUT_DIR / f"{job_id}_karaoke.mp4"
    
    # Check if file exists
    if not video_path.exists():
        logger.error(f"Video file not found: {video_path}")
        raise HTTPException(status_code=404, detail="Video file not found")
    
    # Return file with proper headers for video streaming
    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=f"karaoke_{job_id}.mp4",
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-cache",
            "Content-Disposition": f'inline; filename="karaoke_{job_id}.mp4"'
        }
    )


@app.post("/generate-from-url")
async def generate_karaoke_from_url(
    background_tasks: BackgroundTasks,
    request: URLRequest
):
    """Start karaoke video generation from URL."""
    logger.info("🚀 ENDPOINT: /generate-from-url called")
    logger.info(f"📝 ENDPOINT: Received URL: {request.url}")
    
    # Generate unique job ID
    logger.info("🆔 ENDPOINT: Generating job ID...")
    job_id = str(uuid.uuid4())
    logger.info(f"🆔 ENDPOINT: Generated job ID: {job_id}")
    
    # Initialize job status
    logger.info("💾 ENDPOINT: Initializing job status...")
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "processing",
            "progress": 0,
            "message": "Job queued...",
            "result_url": None,
            "error": None,
            "timestamp": time.time()
        }
        logger.info("💾 ENDPOINT: Job added to memory, saving to file...")
        _save_jobs_unsafe()
        logger.info("💾 ENDPOINT: Job saved to file")
    
    # Start background processing
    logger.info("📋 ENDPOINT: Adding background task...")
    background_tasks.add_task(
        process_karaoke_from_url, 
        job_id, 
        request.url, 
        request.quality,
        request.keep_downloaded,
        request.config
    )
    logger.info("📋 ENDPOINT: Background task added")
    
    logger.info("✅ ENDPOINT: Returning response")
    return {"job_id": job_id, "message": "URL processing started"}


@app.post("/url-info")
async def get_url_info(request: URLInfoRequest):
    """Get information about a URL without downloading."""
    try:
        info = url_downloader.get_download_info(request.url)
        return {"success": True, "info": info}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not get URL info: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "message": "Karaoke Video Generator API is running"}


if __name__ == "__main__":
    print("🎤 Starting Karaoke Video Generator Web App...")
    print("🌐 Web interface will be available at: http://localhost:8000")
    print("📋 API documentation at: http://localhost:8000/docs")
    print()
    
    uvicorn.run(
        "web_app:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        log_level="info"
    )