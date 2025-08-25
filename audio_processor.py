"""
Audio processing module for the karaoke video generator.
Handles audio file loading, validation, and preprocessing.
"""

import os
import librosa
import soundfile as sf
from pathlib import Path
from typing import Tuple, Optional
import numpy as np
from pydub import AudioSegment
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AudioProcessor:
    """Handles audio file processing and validation."""
    
    SUPPORTED_FORMATS = {'.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.webm', '.opus', '.mp4'}
    TARGET_SAMPLE_RATE = 16000  # WhisperX optimal sample rate
    
    def __init__(self):
        self.temp_dir = Path("temp_audio")
        self.temp_dir.mkdir(exist_ok=True)
    
    def validate_audio_file(self, file_path: str) -> bool:
        """
        Validate if the audio file exists and has supported format.
        Also supports URLs which will be handled by the downloader.
        
        Args:
            file_path: Path to audio file or URL
            
        Returns:
            bool: True if valid, False otherwise
        """
        # Check if it's a URL
        try:
            import validators
            if validators.url(file_path):
                return True  # URLs are handled by the downloader
        except ImportError:
            pass
        
        path = Path(file_path)
        
        if not path.exists():
            logger.error(f"Audio file not found: {file_path}")
            return False
            
        if path.suffix.lower() not in self.SUPPORTED_FORMATS:
            logger.error(f"Unsupported format: {path.suffix}")
            return False
            
        return True
    
    def load_audio(self, file_path: str) -> Tuple[np.ndarray, int]:
        """
        Load audio file and return audio data with sample rate.
        
        Args:
            file_path: Path to audio file
            
        Returns:
            Tuple of (audio_data, sample_rate)
            
        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file format is unsupported
        """
        if not self.validate_audio_file(file_path):
            raise ValueError(f"Invalid audio file: {file_path}")
        
        try:
            # Load audio using librosa for consistent format
            audio_data, sample_rate = librosa.load(
                file_path, 
                sr=self.TARGET_SAMPLE_RATE,
                mono=True  # Convert to mono for speech recognition
            )
            
            logger.info(f"Loaded audio: {file_path}")
            logger.info(f"Duration: {len(audio_data) / sample_rate:.2f}s")
            logger.info(f"Sample rate: {sample_rate}Hz")
            
            return audio_data, sample_rate
            
        except Exception as e:
            logger.error(f"Error loading audio file {file_path}: {str(e)}")
            raise
    
    def preprocess_audio(self, audio_data: np.ndarray, sample_rate: int) -> np.ndarray:
        """
        Preprocess audio for optimal transcription quality.
        
        Args:
            audio_data: Audio data array
            sample_rate: Sample rate
            
        Returns:
            Preprocessed audio data
        """
        # Normalize audio to prevent clipping
        audio_normalized = librosa.util.normalize(audio_data)
        
        # Apply basic noise reduction using spectral gating
        audio_denoised = self._spectral_gate_denoise(audio_normalized, sample_rate)
        
        return audio_denoised
    
    def _spectral_gate_denoise(self, audio: np.ndarray, sr: int, 
                              stationary: bool = True, 
                              prop_decrease: float = 1.0) -> np.ndarray:
        """
        Simple spectral gating noise reduction.
        
        Args:
            audio: Audio signal
            sr: Sample rate
            stationary: Whether noise is stationary
            prop_decrease: Proportion to decrease noise
            
        Returns:
            Denoised audio
        """
        # Simple implementation - in production, could use more sophisticated methods
        # For now, just apply basic high-pass filtering to remove low-frequency noise
        
        # High-pass filter to remove low-frequency noise
        audio_filtered = librosa.effects.preemphasis(audio)
        
        return audio_filtered
    
    def convert_to_wav(self, input_path: str, output_path: Optional[str] = None) -> str:
        """
        Convert audio file to WAV format for processing.
        
        Args:
            input_path: Input audio file path
            output_path: Output WAV file path (optional)
            
        Returns:
            Path to converted WAV file
        """
        if not self.validate_audio_file(input_path):
            raise ValueError(f"Invalid input file: {input_path}")
        
        input_path = Path(input_path)
        
        if output_path is None:
            output_path = self.temp_dir / f"{input_path.stem}_converted.wav"
        
        try:
            # Load with pydub for format conversion
            audio = AudioSegment.from_file(str(input_path))
            
            # Convert to mono and set sample rate
            audio = audio.set_channels(1).set_frame_rate(self.TARGET_SAMPLE_RATE)
            
            # Export as WAV
            audio.export(str(output_path), format="wav")
            
            logger.info(f"Converted {input_path} to {output_path}")
            return str(output_path)
            
        except Exception as e:
            logger.error(f"Error converting audio file: {str(e)}")
            raise
    
    def get_audio_info(self, file_path: str) -> dict:
        """
        Get basic information about the audio file.
        
        Args:
            file_path: Path to audio file
            
        Returns:
            Dictionary with audio information
        """
        if not self.validate_audio_file(file_path):
            return {}
        
        try:
            audio_data, sample_rate = self.load_audio(file_path)
            
            return {
                'file_path': file_path,
                'duration': len(audio_data) / sample_rate,
                'sample_rate': sample_rate,
                'channels': 1,  # We convert to mono
                'format': Path(file_path).suffix.lower(),
                'size_mb': Path(file_path).stat().st_size / (1024 * 1024)
            }
            
        except Exception as e:
            logger.error(f"Error getting audio info: {str(e)}")
            return {}
    
    def cleanup_temp_files(self):
        """Remove temporary audio files."""
        try:
            for temp_file in self.temp_dir.glob("*"):
                temp_file.unlink()
            logger.info("Cleaned up temporary audio files")
        except Exception as e:
            logger.error(f"Error cleaning temp files: {str(e)}")


if __name__ == "__main__":
    # Test the audio processor
    processor = AudioProcessor()
    
    # Example usage
    test_file = "test_audio.mp3"  # Replace with actual test file
    
    if Path(test_file).exists():
        info = processor.get_audio_info(test_file)
        print("Audio Info:", info)
        
        audio_data, sr = processor.load_audio(test_file)
        processed_audio = processor.preprocess_audio(audio_data, sr)
        print(f"Processed audio shape: {processed_audio.shape}")
    else:
        print(f"Test file {test_file} not found. Create a test audio file to run tests.")