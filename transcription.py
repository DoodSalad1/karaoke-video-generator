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

# Suppress warnings for cleaner output
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TranscriptionEngine:
    """Handles audio transcription with word-level timestamps using WhisperX."""
    
    def __init__(self, model_size: str = "base", device: Optional[str] = None, 
                 compute_type: str = "float16"):
        """
        Initialize the transcription engine.
        
        Args:
            model_size: Whisper model size (tiny, base, small, medium, large-v2)
            device: Device to run on ("cuda", "cpu", or None for auto-detect)
            compute_type: Computation type ("float16", "int8", "float32")
        """
        self.model_size = model_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.compute_type = compute_type
        
        # Model instances (loaded lazily)
        self.whisper_model = None
        self.alignment_model = None
        self.metadata = None
        
        logger.info(f"Initialized TranscriptionEngine with {model_size} model on {self.device}")
    
    def _load_models(self) -> None:
        """Load WhisperX models if not already loaded."""
        if self.whisper_model is None:
            try:
                import whisperx
                
                logger.info(f"Loading Whisper {self.model_size} model...")
                self.whisper_model = whisperx.load_model(
                    self.model_size, 
                    self.device, 
                    compute_type=self.compute_type
                )
                
                logger.info("Whisper model loaded successfully")
                
            except ImportError:
                logger.error("WhisperX not installed. Run: pip install whisperx")
                raise
            except Exception as e:
                logger.error(f"Error loading Whisper model: {str(e)}")
                raise
    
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
            import whisperx
            
            logger.info("Starting transcription...")
            
            # Transcribe with WhisperX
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
            
            logger.info(f"Transcription completed. Found {len(result['segments'])} segments")
            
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