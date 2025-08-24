"""
Web application for the Karaoke Video Generator.
FastAPI-based web server with file upload and progress tracking.
"""

import asyncio
import logging
import os
import uuid
from pathlib import Path
from typing import Dict, Any, Optional
import json
import time

from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Form
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

from audio_processor import AudioProcessor
from transcription import TranscriptionEngine
from video_generator import VideoGenerator
from subtitle_generator import SubtitleGenerator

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
app.mount("/output", StaticFiles(directory="output"), name="output")

# Global job tracking
jobs: Dict[str, Dict[str, Any]] = {}

# Initialize components
audio_processor = AudioProcessor()
transcription_engine = TranscriptionEngine(model_size="base")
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


async def process_karaoke_video(job_id: str, audio_file_path: str, config: ProcessingConfig):
    """Background task to process karaoke video generation."""
    try:
        logger.info(f"Starting job {job_id}")
        
        # Update job status
        jobs[job_id]["status"] = "processing"
        jobs[job_id]["progress"] = 10
        jobs[job_id]["message"] = "Processing audio file..."
        
        # Step 1: Process audio
        if not audio_processor.validate_audio_file(audio_file_path):
            raise ValueError("Invalid audio file")
        
        audio_data, sample_rate = audio_processor.load_audio(audio_file_path)
        processed_audio = audio_processor.preprocess_audio(audio_data, sample_rate)
        
        jobs[job_id]["progress"] = 25
        jobs[job_id]["message"] = "Transcribing audio with AI..."
        
        # Step 2: Transcribe audio
        transcription_result = transcription_engine.transcribe_with_alignment(
            processed_audio, sample_rate, config.language
        )
        
        word_count = len(transcription_result.get("word_timestamps", []))
        logger.info(f"Job {job_id}: Found {word_count} words")
        
        jobs[job_id]["progress"] = 60
        jobs[job_id]["message"] = "Generating subtitles..."
        
        # Step 3: Generate subtitles
        style_config = {
            'fontsize': config.font_size,
            'primary_color': '&H00FFFFFF' if config.font_color == 'white' else '&H00000000',
            'secondary_color': '&H000080FF' if config.highlight_color == 'orange' else '&H00FF0000'
        }
        
        if config.subtitle_format.lower() == "ass":
            subtitle_path = subtitle_generator.generate_ass_karaoke(
                transcription_result, 
                output_path=OUTPUT_DIR / f"{job_id}_karaoke.ass",
                style_config=style_config
            )
        else:
            subtitle_path = subtitle_generator.generate_srt(
                transcription_result,
                output_path=OUTPUT_DIR / f"{job_id}_subtitles.srt"
            )
        
        jobs[job_id]["progress"] = 80
        jobs[job_id]["message"] = "Creating karaoke video..."
        
        # Step 4: Create video
        output_video_path = OUTPUT_DIR / f"{job_id}_karaoke.mp4"
        
        final_video = video_generator.create_karaoke_video_with_audio(
            audio_path=audio_file_path,
            subtitle_path=subtitle_path,
            output_path=str(output_video_path),
            style_config=style_config
        )
        
        # Complete job
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"] = "Karaoke video generated successfully!"
        jobs[job_id]["result_url"] = f"/output/{job_id}_karaoke.mp4"
        
        logger.info(f"Job {job_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Job {job_id} failed: {str(e)}")
        jobs[job_id]["status"] = "error"
        jobs[job_id]["error"] = str(e)
        jobs[job_id]["message"] = f"Error: {str(e)}"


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
            }
            .progress-bar {
                width: 100%;
                height: 20px;
                background: #e9ecef;
                border-radius: 10px;
                overflow: hidden;
                margin: 15px 0;
            }
            .progress-fill {
                height: 100%;
                background: linear-gradient(90deg, #667eea, #764ba2);
                width: 0%;
                transition: width 0.3s ease;
                border-radius: 10px;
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
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎤 Karaoke Video Generator</h1>
            <p class="subtitle">Transform any song into a professional karaoke video with AI-powered lyrics</p>
            
            <div class="upload-area" id="uploadArea">
                <div class="upload-icon">🎵</div>
                <div class="upload-text">
                    Drag and drop your audio file here, or click to select<br>
                    <small>Supports MP3, WAV, M4A, FLAC, OGG, AAC</small>
                </div>
                <button class="upload-btn" onclick="document.getElementById('audioFile').click()">
                    Choose Audio File
                </button>
                <input type="file" id="audioFile" class="file-input" accept="audio/*">
            </div>
            
            <div class="selected-file" id="selectedFile">
                <strong>Selected file:</strong> <span id="fileName"></span>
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
            let currentJobId = null;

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
                generateBtn.disabled = false;
            }

            async function startGeneration() {
                if (!selectedFile) return;

                // Show progress section
                document.getElementById('progressSection').style.display = 'block';
                document.getElementById('resultSection').style.display = 'none';
                document.getElementById('errorSection').style.display = 'none';
                generateBtn.disabled = true;

                // Prepare form data
                const formData = new FormData();
                formData.append('audio_file', selectedFile);
                formData.append('model_size', document.getElementById('modelSize').value);
                formData.append('subtitle_format', document.getElementById('subtitleFormat').value);
                formData.append('language', document.getElementById('language').value || null);
                formData.append('font_size', document.getElementById('fontSize').value);
                formData.append('font_color', 'white');
                formData.append('highlight_color', 'orange');

                try {
                    // Start processing
                    const response = await fetch('/generate', {
                        method: 'POST',
                        body: formData
                    });

                    if (!response.ok) throw new Error('Failed to start processing');

                    const result = await response.json();
                    currentJobId = result.job_id;

                    // Poll for progress
                    pollProgress();

                } catch (error) {
                    showError('Failed to start processing: ' + error.message);
                }
            }

            async function pollProgress() {
                if (!currentJobId) return;

                try {
                    const response = await fetch(`/status/${currentJobId}`);
                    const status = await response.json();

                    // Update progress
                    document.getElementById('progressFill').style.width = status.progress + '%';
                    document.getElementById('progressMessage').textContent = status.message;

                    if (status.status === 'completed') {
                        // Show result
                        document.getElementById('progressSection').style.display = 'none';
                        document.getElementById('resultSection').style.display = 'block';
                        document.getElementById('downloadBtn').href = status.result_url;
                        generateBtn.disabled = false;
                    } else if (status.status === 'error') {
                        showError(status.error || 'Processing failed');
                    } else {
                        // Continue polling
                        setTimeout(pollProgress, 2000);
                    }

                } catch (error) {
                    showError('Failed to check status: ' + error.message);
                }
            }

            function showError(message) {
                document.getElementById('progressSection').style.display = 'none';
                document.getElementById('errorSection').style.display = 'block';
                document.getElementById('errorMessage').textContent = message;
                generateBtn.disabled = false;
            }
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
    jobs[job_id] = {
        "job_id": job_id,
        "status": "processing",
        "progress": 0,
        "message": "Job queued...",
        "result_url": None,
        "error": None
    }
    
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