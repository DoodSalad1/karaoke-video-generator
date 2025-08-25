"""
Transcription engine using WhisperX for speech-to-text with word-level timestamps.
Handles audio transcription and timing alignment for karaoke video generation.
"""

import logging
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import torch
import ssl
import urllib3
import os

# Suppress warnings for cleaner output
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Fix SSL certificate issues on macOS
try:
    _create_unverified_https_context = ssl._create_unverified_context
except AttributeError:
    pass
else:
    ssl._create_default_https_context = _create_unverified_https_context


class TranscriptionEngine:
    """Handles audio transcription with word-level timestamps using WhisperX."""
    
    def __init__(self, model_size: str = "base", device: Optional[str] = None, 
                 compute_type: Optional[str] = None):
        """
        Initialize the transcription engine.
        
        Args:
            model_size: Whisper model size (tiny, base, small, medium, large-v2)
            device: Device to run on ("cuda", "cpu", or None for auto-detect)
            compute_type: Computation type ("float16", "int8", "float32", None for auto-detect)
        """
        self.model_size = model_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.compute_type = compute_type or self._get_optimal_compute_type()
        
        # Create model download directory
        self.download_root = Path("models")
        self.download_root.mkdir(exist_ok=True)
        
        # Model instances (loaded lazily)
        self.whisper_model = None
        self.alignment_model = None
        self.metadata = None
        self._using_faster_whisper = False
        
        logger.info(f"Initialized TranscriptionEngine with {model_size} model on {self.device} using {self.compute_type}")
    
    def _get_optimal_compute_type(self) -> str:
        """
        Determine the optimal compute type based on device capabilities.
        
        Returns:
            Optimal compute type string
        """
        if self.device == "cpu":
            # CPU works best with float32
            return "float32"
        
        # For CUDA devices, check if float16 is supported
        if torch.cuda.is_available():
            try:
                # Check if the GPU supports efficient float16
                device_props = torch.cuda.get_device_properties(0)
                # Modern GPUs (compute capability >= 7.0) support efficient float16
                if device_props.major >= 7:
                    return "float16"
                else:
                    logger.info("GPU doesn't support efficient float16, using float32")
                    return "float32"
            except Exception as e:
                logger.warning(f"Could not determine GPU capabilities: {e}, using float32")
                return "float32"
        
        # Default fallback
        return "float32"
    
    def _load_models(self) -> None:
        """Load WhisperX models if not already loaded."""
        if self.whisper_model is None:
            try:
                import whisperx
                
                logger.info(f"Loading Whisper {self.model_size} model with {self.compute_type}...")
                
                try:
                    # Updated for WhisperX 3.1.1 API with all required parameters
                    self.whisper_model = whisperx.load_model(
                        whisper_arch=self.model_size, 
                        device=self.device, 
                        compute_type=self.compute_type,
                        download_root=str(self.download_root),
                        asr_options={
                            "multilingual": True,
                            "max_new_tokens": None,
                            "clip_timestamps": "0",
                            "hallucination_silence_threshold": None,
                            "hotwords": None
                        }
                    )
                    logger.info("Whisper model loaded successfully")
                    
                except Exception as compute_error:
                    error_str = str(compute_error).lower()
                    if ("301" in error_str or "moved permanently" in error_str or "http error" in error_str):
                        logger.warning("HTTP redirect error detected. Trying without custom download root...")
                        # Try without download_root parameter in case it's causing issues
                        try:
                            self.whisper_model = whisperx.load_model(
                                whisper_arch=self.model_size, 
                                device=self.device, 
                                compute_type=self.compute_type,
                                asr_options={
                                    "multilingual": True,
                                    "max_new_tokens": None,
                                    "clip_timestamps": "0",
                                    "hallucination_silence_threshold": None,
                                    "hotwords": None
                                }
                            )
                            logger.info("Whisper model loaded successfully without download_root")
                        except Exception as retry_error:
                            logger.error(f"Failed to load model even without download_root: {retry_error}")
                            raise retry_error
                    elif ("ssl" in error_str or "certificate" in error_str):
                        logger.warning("SSL certificate error detected. This is common on macOS. Retrying with SSL workaround...")
                        # SSL error handling is already applied globally above
                        raise compute_error
                    elif self.compute_type != "float32" and ("float16" in error_str or "positional arguments" in error_str or "missing" in error_str):
                        logger.warning(f"Failed to load with {self.compute_type}, trying float32...")
                        self.compute_type = "float32"
                        self.whisper_model = whisperx.load_model(
                            whisper_arch=self.model_size, 
                            device=self.device, 
                            compute_type=self.compute_type,
                            download_root=str(self.download_root),
                            asr_options={
                                "multilingual": True,
                                "max_new_tokens": None,
                                "clip_timestamps": "0",
                                "hallucination_silence_threshold": None,
                                "hotwords": None
                            }
                        )
                        logger.info("Whisper model loaded successfully with float32 fallback")
                    else:
                        raise compute_error
                
            except ImportError:
                logger.error("WhisperX not installed. Run: pip install whisperx")
                raise
            except Exception as e:
                logger.error(f"Error loading WhisperX model: {str(e)}")
                logger.warning("WhisperX model loading failed. Trying faster-whisper fallback...")
                
                try:
                    # Fallback to faster-whisper directly
                    from faster_whisper import WhisperModel
                    
                    logger.info(f"Loading faster-whisper {self.model_size} model...")
                    self.whisper_model = WhisperModel(
                        self.model_size,
                        device=self.device,
                        compute_type=self.compute_type
                    )
                    logger.info("Faster-whisper model loaded successfully")
                    self._using_faster_whisper = True
                    
                except Exception as fallback_error:
                    logger.error(f"Faster-whisper fallback also failed: {str(fallback_error)}")
                    raise e
    
    def _load_alignment_model(self, language_code: str = "en") -> None:
        """Load alignment model for word-level timestamps."""
        if self.alignment_model is None:
            try:
                import whisperx
                
                logger.info(f"Loading alignment model for {language_code}...")
                self.alignment_model, self.metadata = whisperx.load_align_model(
                    language_code=language_code, 
                    device=self.device
                )
                
                logger.info("Alignment model loaded successfully")
                
            except Exception as e:
                logger.error(f"Error loading alignment model: {str(e)}")
                raise
    
    def transcribe_audio(self, audio_data: np.ndarray, sample_rate: int = 16000,
                        language: Optional[str] = None) -> Dict[str, Any]:
        """
        Transcribe audio with basic segment-level timestamps.
        
        Args:
            audio_data: Audio data array
            sample_rate: Audio sample rate
            language: Language code (None for auto-detection)
            
        Returns:
            Dictionary with transcription results
        """
        self._load_models()
        
        try:
            logger.info("Starting transcription...")
            
            if self._using_faster_whisper:
                # Use faster-whisper directly
                segments, info = self.whisper_model.transcribe(
                    audio_data,
                    language=language
                )
                
                # Convert faster-whisper segments to WhisperX format
                formatted_segments = []
                for segment in segments:
                    formatted_segments.append({
                        "start": segment.start,
                        "end": segment.end,
                        "text": segment.text
                    })
                
                detected_language = info.language
                logger.info(f"Detected language: {detected_language}")
                
                # Format results
                formatted_result = {
                    "language": detected_language,
                    "segments": formatted_segments,
                    "text": " ".join([seg["text"] for seg in formatted_segments]),
                    "word_timestamps": []  # Will be populated by alignment if available
                }
                
            else:
                # Use WhisperX
                import whisperx
                
                result = self.whisper_model.transcribe(
                    audio_data,
                    batch_size=16,  # Adjust based on GPU memory
                    language=language
                )
                
                # Extract detected language
                detected_language = result.get("language", "en")
                logger.info(f"Detected language: {detected_language}")
                
                # Format results
                formatted_result = {
                    "language": detected_language,
                    "segments": result["segments"],
                    "text": " ".join([seg["text"] for seg in result["segments"]]),
                    "word_timestamps": []  # Will be populated by alignment
                }
            
            logger.info(f"Transcription completed. Found {len(formatted_result['segments'])} segments")
            
            return formatted_result
            
        except Exception as e:
            logger.error(f"Error during transcription: {str(e)}")
            raise
    
    def align_transcription(self, transcription_result: Dict[str, Any], 
                          audio_data: np.ndarray) -> Dict[str, Any]:
        """
        Align transcription to get word-level timestamps.
        
        Args:
            transcription_result: Result from transcribe_audio
            audio_data: Original audio data
            
        Returns:
            Updated transcription with word-level timestamps
        """
        language = transcription_result.get("language", "en")
        
        if self._using_faster_whisper:
            logger.info("Using faster-whisper: skipping word-level alignment (not available)")
            # For faster-whisper, we can't do word-level alignment, so we'll create fake word timestamps
            # based on the segment timestamps
            word_timestamps = []
            for segment in transcription_result["segments"]:
                text = segment["text"].strip()
                words = text.split()
                if words:
                    duration = segment["end"] - segment["start"]
                    word_duration = duration / len(words)
                    
                    for i, word in enumerate(words):
                        start_time = segment["start"] + (i * word_duration)
                        end_time = start_time + word_duration
                        word_timestamps.append({
                            "word": word,
                            "start": start_time,
                            "end": end_time,
                            "score": 1.0  # Default confidence
                        })
            
            transcription_result["word_timestamps"] = word_timestamps
            logger.info(f"Generated approximate word timestamps. Found {len(word_timestamps)} words")
            return transcription_result
        
        # WhisperX alignment (if available)
        self._load_alignment_model(language)
        
        try:
            import whisperx
            
            logger.info("Starting word-level alignment...")
            
            # Align whisper output
            aligned_result = whisperx.align(
                transcription_result["segments"],
                self.alignment_model,
                self.metadata,
                audio_data,
                device=self.device,
                return_char_alignments=False
            )
            
            # Extract word-level timestamps
            word_timestamps = []
            for segment in aligned_result["segments"]:
                if "words" in segment:
                    for word in segment["words"]:
                        word_timestamps.append({
                            "word": word.get("word", "").strip(),
                            "start": word.get("start", 0),
                            "end": word.get("end", 0),
                            "score": word.get("score", 0.0)
                        })
            
            # Update result with word timestamps
            transcription_result["segments"] = aligned_result["segments"]
            transcription_result["word_timestamps"] = word_timestamps
            
            logger.info(f"Alignment completed. Found {len(word_timestamps)} words")
            
            return transcription_result
            
        except Exception as e:
            logger.error(f"Error during alignment: {str(e)}")
            # Return original result if alignment fails
            return transcription_result
    
    def transcribe_with_alignment(self, audio_data: np.ndarray, sample_rate: int = 16000,
                                language: Optional[str] = None) -> Dict[str, Any]:
        """
        Complete transcription pipeline with word-level timestamps.
        
        Args:
            audio_data: Audio data array
            sample_rate: Audio sample rate
            language: Language code (None for auto-detection)
            
        Returns:
            Complete transcription with word-level timestamps
        """
        # Step 1: Basic transcription
        result = self.transcribe_audio(audio_data, sample_rate, language)
        
        # Step 2: Word-level alignment
        aligned_result = self.align_transcription(result, audio_data)
        
        return aligned_result
    
    def get_timing_stats(self, transcription_result: Dict[str, Any]) -> Dict[str, float]:
        """
        Get timing statistics from transcription result.
        
        Args:
            transcription_result: Result from transcription
            
        Returns:
            Dictionary with timing statistics
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        if not word_timestamps:
            return {}
        
        # Calculate statistics
        durations = []
        gaps = []
        
        for i, word in enumerate(word_timestamps):
            duration = word["end"] - word["start"]
            durations.append(duration)
            
            if i > 0:
                gap = word["start"] - word_timestamps[i-1]["end"]
                gaps.append(gap)
        
        stats = {
            "total_words": len(word_timestamps),
            "total_duration": word_timestamps[-1]["end"] - word_timestamps[0]["start"],
            "avg_word_duration": np.mean(durations),
            "avg_gap_duration": np.mean(gaps) if gaps else 0,
            "words_per_minute": len(word_timestamps) / (word_timestamps[-1]["end"] / 60),
            "confidence_score": np.mean([w.get("score", 0) for w in word_timestamps])
        }
        
        return stats
    
    def filter_low_confidence_words(self, transcription_result: Dict[str, Any], 
                                  min_confidence: float = 0.5) -> Dict[str, Any]:
        """
        Filter out words with low confidence scores.
        
        Args:
            transcription_result: Transcription result
            min_confidence: Minimum confidence threshold
            
        Returns:
            Filtered transcription result
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        filtered_words = [
            word for word in word_timestamps 
            if word.get("score", 1.0) >= min_confidence
        ]
        
        logger.info(f"Filtered {len(word_timestamps) - len(filtered_words)} low-confidence words")
        
        transcription_result["word_timestamps"] = filtered_words
        return transcription_result
    
    def cleanup_models(self):
        """Clean up loaded models to free memory."""
        self.whisper_model = None
        self.alignment_model = None
        self.metadata = None
        
        # Clear GPU cache if using CUDA
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        
        logger.info("Models cleaned up")


if __name__ == "__main__":
    # Test the transcription engine
    engine = TranscriptionEngine(model_size="base")
    
    # Example with dummy audio data
    # In real usage, this would come from AudioProcessor
    dummy_audio = np.random.randn(16000 * 10)  # 10 seconds of random audio
    
    try:
        result = engine.transcribe_with_alignment(dummy_audio)
        print("Transcription result keys:", result.keys())
        
        if result.get("word_timestamps"):
            print(f"Found {len(result['word_timestamps'])} words")
            stats = engine.get_timing_stats(result)
            print("Timing stats:", stats)
        
    except Exception as e:
        print(f"Error during test: {e}")
        print("Note: This test uses dummy data. Use real audio for actual transcription.")
    
    finally:
        engine.cleanup_models()