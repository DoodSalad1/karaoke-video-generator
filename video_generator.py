"""
Video generator using FFmpeg for creating karaoke videos with synchronized subtitles.
Handles video creation, subtitle overlay, and output formatting.
"""

import logging
import subprocess
import os
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import json
import ffmpeg

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VideoGenerator:
    """Generates karaoke videos using FFmpeg with subtitle overlays."""
    
    def __init__(self, output_dir: str = "output"):
        """
        Initialize the video generator.
        
        Args:
            output_dir: Directory for output videos
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
        # Check FFmpeg availability
        self._check_ffmpeg()
    
    def _check_ffmpeg(self) -> bool:
        """Check if FFmpeg is available in the system."""
        # Try different possible FFmpeg locations
        ffmpeg_paths = [
            'ffmpeg',  # System PATH
            r'C:\ffmpeg\bin\ffmpeg.exe',  # Our installation
        ]
        
        for ffmpeg_cmd in ffmpeg_paths:
            try:
                result = subprocess.run([ffmpeg_cmd, '-version'], 
                                      capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    logger.info(f"FFmpeg found at: {ffmpeg_cmd}")
                    # Store the working command for later use
                    self.ffmpeg_cmd = ffmpeg_cmd
                    return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        
        logger.error("FFmpeg not found. Please install FFmpeg and add it to PATH.")
        raise RuntimeError("FFmpeg not available")
    
    def create_background_video(self, duration: float, width: int = 1920, height: int = 1080,
                              background_color: str = "#1a1a2e", output_path: Optional[str] = None) -> str:
        """
        Create a solid color background video for the karaoke.
        
        Args:
            duration: Video duration in seconds
            width: Video width in pixels
            height: Video height in pixels
            background_color: Background color (hex format)
            output_path: Output video path (optional)
            
        Returns:
            Path to created background video
        """
        if output_path is None:
            output_path = self.output_dir / "background.mp4"
        
        try:
            # Create solid color video using FFmpeg
            (
                ffmpeg
                .input('color=c={}:s={}x{}:d={}'.format(
                    background_color, width, height, duration
                ), f='lavfi')
                .output(str(output_path), vcodec='libx264', pix_fmt='yuv420p', r=30)
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
            
            logger.info(f"Created background video: {output_path}")
            return str(output_path)
            
        except ffmpeg.Error as e:
            logger.error(f"Error creating background video: {e.stderr.decode()}")
            raise
    
    def create_karaoke_video_with_audio(self, audio_path: str, subtitle_path: str,
                                      output_path: Optional[str] = None,
                                      background_video: Optional[str] = None,
                                      style_config: Optional[Dict[str, Any]] = None) -> str:
        """
        Create karaoke video by combining audio and subtitle overlay.
        
        Args:
            audio_path: Path to audio file
            subtitle_path: Path to subtitle file (ASS or SRT)
            output_path: Output video path (optional)
            background_video: Background video path (optional, creates default if None)
            style_config: Style configuration for subtitles
            
        Returns:
            Path to generated karaoke video
        """
        audio_path = Path(audio_path)
        subtitle_path = Path(subtitle_path)
        
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        if not subtitle_path.exists():
            raise FileNotFoundError(f"Subtitle file not found: {subtitle_path}")
        
        if output_path is None:
            output_path = self.output_dir / f"{audio_path.stem}_karaoke.mp4"
        
        # Get audio duration
        audio_duration = self._get_audio_duration(str(audio_path))
        
        # Create background video if not provided
        if background_video is None:
            background_video = self.create_background_video(audio_duration)
        
        try:
            # Determine subtitle format and apply accordingly
            if subtitle_path.suffix.lower() == '.ass':
                output_video = self._create_video_with_ass(
                    str(audio_path), background_video, str(subtitle_path), 
                    str(output_path), style_config
                )
            else:  # SRT
                output_video = self._create_video_with_srt(
                    str(audio_path), background_video, str(subtitle_path), 
                    str(output_path), style_config
                )
            
            logger.info(f"Generated karaoke video: {output_video}")
            return output_video
            
        except Exception as e:
            logger.error(f"Error creating karaoke video: {str(e)}")
            raise
    
    def _create_video_with_ass(self, audio_path: str, background_video: str, 
                              ass_path: str, output_path: str,
                              style_config: Optional[Dict[str, Any]] = None) -> str:
        """Create video with ASS subtitle overlay."""
        try:
            # Use ffmpeg-python for ASS subtitles
            input_video = ffmpeg.input(background_video)
            input_audio = ffmpeg.input(audio_path)
            
            # Apply ASS subtitles filter
            video_with_subs = input_video.filter('ass', ass_path)
            
            # Combine video and audio
            output = ffmpeg.output(
                video_with_subs, input_audio, output_path,
                vcodec='libx264',
                acodec='aac',
                pix_fmt='yuv420p',
                **{'b:v': '2M', 'b:a': '192k'}
            )
            
            ffmpeg.run(output, overwrite_output=True, capture_stdout=True, capture_stderr=True)
            
            return output_path
            
        except ffmpeg.Error as e:
            logger.error(f"FFmpeg error: {e.stderr.decode()}")
            raise
    
    def _create_video_with_srt(self, audio_path: str, background_video: str,
                              srt_path: str, output_path: str,
                              style_config: Optional[Dict[str, Any]] = None) -> str:
        """Create video with SRT subtitle overlay using drawtext-style formatting."""
        try:
            # Default style configuration for SRT
            default_style = {
                'fontfile': None,  # Use system default
                'fontsize': 48,
                'fontcolor': 'white',
                'box': 1,
                'boxcolor': 'black@0.5',
                'boxborderw': 5,
                'x': '(w-text_w)/2',  # Center horizontally
                'y': 'h-th-50'  # Position near bottom
            }
            
            if style_config:
                default_style.update(style_config)
            
            # Build subtitles filter
            subtitle_filter = f"subtitles={srt_path}:force_style='FontSize={default_style['fontsize']},PrimaryColour=&H00FFFFFF,Alignment=2'"
            
            input_video = ffmpeg.input(background_video)
            input_audio = ffmpeg.input(audio_path)
            
            # Apply subtitle filter
            video_with_subs = input_video.filter('subtitles', srt_path, 
                                               force_style=f"FontSize={default_style['fontsize']},PrimaryColour=&H00FFFFFF,Alignment=2")
            
            # Combine video and audio
            output = ffmpeg.output(
                video_with_subs, input_audio, output_path,
                vcodec='libx264',
                acodec='aac',
                pix_fmt='yuv420p',
                **{'b:v': '2M', 'b:a': '192k'}
            )
            
            ffmpeg.run(output, overwrite_output=True, capture_stdout=True, capture_stderr=True)
            
            return output_path
            
        except ffmpeg.Error as e:
            logger.error(f"FFmpeg error: {e.stderr.decode()}")
            raise
    
    def _get_audio_duration(self, audio_path: str) -> float:
        """Get audio duration in seconds."""
        try:
            probe = ffmpeg.probe(audio_path)
            duration = float(probe['streams'][0]['duration'])
            return duration
        except Exception as e:
            logger.error(f"Error getting audio duration: {str(e)}")
            return 180.0  # Default 3 minutes if unable to determine
    
    def create_lyric_video(self, audio_path: str, transcription_result: Dict[str, Any],
                          output_path: Optional[str] = None,
                          video_config: Optional[Dict[str, Any]] = None) -> str:
        """
        Complete pipeline: Create karaoke video from audio and transcription.
        
        Args:
            audio_path: Path to audio file
            transcription_result: Transcription result with word timestamps
            output_path: Output video path (optional)
            video_config: Video configuration options
            
        Returns:
            Path to generated karaoke video
        """
        from subtitle_generator import SubtitleGenerator
        
        # Default video configuration
        default_config = {
            'format': 'ass',  # 'ass' or 'srt'
            'background_color': '#1a1a2e',
            'width': 1920,
            'height': 1080,
            'style': {
                'fontsize': 48,
                'primary_color': '&H00FFFFFF',
                'secondary_color': '&H000080FF'
            }
        }
        
        if video_config:
            default_config.update(video_config)
        
        if output_path is None:
            audio_name = Path(audio_path).stem
            output_path = self.output_dir / f"{audio_name}_karaoke.mp4"
        
        # Generate subtitle file
        subtitle_generator = SubtitleGenerator()
        
        if default_config['format'] == 'ass':
            subtitle_path = subtitle_generator.generate_ass_karaoke(
                transcription_result,
                style_config=default_config['style']
            )
        else:
            subtitle_path = subtitle_generator.generate_srt(transcription_result)
        
        # Create karaoke video
        karaoke_video = self.create_karaoke_video_with_audio(
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            output_path=str(output_path),
            style_config=default_config['style']
        )
        
        logger.info(f"Complete karaoke video created: {karaoke_video}")
        return karaoke_video
    
    def get_video_info(self, video_path: str) -> Dict[str, Any]:
        """
        Get information about a video file.
        
        Args:
            video_path: Path to video file
            
        Returns:
            Dictionary with video information
        """
        try:
            probe = ffmpeg.probe(video_path)
            
            video_stream = next((stream for stream in probe['streams'] 
                               if stream['codec_type'] == 'video'), None)
            audio_stream = next((stream for stream in probe['streams'] 
                               if stream['codec_type'] == 'audio'), None)
            
            info = {
                'duration': float(probe['format']['duration']),
                'size_mb': int(probe['format']['size']) / (1024 * 1024),
                'format_name': probe['format']['format_name']
            }
            
            if video_stream:
                info.update({
                    'width': int(video_stream['width']),
                    'height': int(video_stream['height']),
                    'fps': eval(video_stream['r_frame_rate']),
                    'video_codec': video_stream['codec_name']
                })
            
            if audio_stream:
                info.update({
                    'audio_codec': audio_stream['codec_name'],
                    'sample_rate': int(audio_stream['sample_rate']),
                    'channels': int(audio_stream['channels'])
                })
            
            return info
            
        except Exception as e:
            logger.error(f"Error getting video info: {str(e)}")
            return {}
    
    def optimize_video(self, input_path: str, output_path: Optional[str] = None,
                      preset: str = 'medium') -> str:
        """
        Optimize video for smaller file size while maintaining quality.
        
        Args:
            input_path: Input video path
            output_path: Output video path (optional)
            preset: FFmpeg preset (ultrafast, superfast, veryfast, faster, fast, medium, slow, slower, veryslow)
            
        Returns:
            Path to optimized video
        """
        if output_path is None:
            input_path_obj = Path(input_path)
            output_path = input_path_obj.parent / f"{input_path_obj.stem}_optimized{input_path_obj.suffix}"
        
        try:
            (
                ffmpeg
                .input(input_path)
                .output(str(output_path), 
                       vcodec='libx264', 
                       preset=preset,
                       crf=23,  # Quality factor (0-51, lower is better quality)
                       acodec='aac',
                       **{'b:a': '128k'})
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
            
            logger.info(f"Optimized video: {output_path}")
            return str(output_path)
            
        except ffmpeg.Error as e:
            logger.error(f"Error optimizing video: {e.stderr.decode()}")
            raise


if __name__ == "__main__":
    # Test the video generator
    generator = VideoGenerator()
    
    try:
        # Test background video creation
        bg_video = generator.create_background_video(duration=10.0)
        print(f"Created background video: {bg_video}")
        
        # Get video info
        info = generator.get_video_info(bg_video)
        print(f"Video info: {info}")
        
    except Exception as e:
        print(f"Error during test: {e}")
        print("Note: Ensure FFmpeg is installed and available in PATH.")