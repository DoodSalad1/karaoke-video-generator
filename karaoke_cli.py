#!/usr/bin/env python3
"""
Command-line interface for the Karaoke Video Generator.
Provides an easy-to-use CLI for converting audio files to karaoke videos.
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional
import time

from audio_processor import AudioProcessor
from transcription import TranscriptionEngine
from video_generator import VideoGenerator
from subtitle_generator import SubtitleGenerator
from url_downloader import URLDownloader

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class KaraokeGenerator:
    """Main class that orchestrates the karaoke video generation process."""
    
    def __init__(self, whisper_model: str = "base", device: Optional[str] = None, audio_quality: str = "best"):
        """
        Initialize the karaoke generator.
        
        Args:
            whisper_model: Whisper model size to use
            device: Device to run on (cuda/cpu)
            audio_quality: Audio quality for downloads ("best", "good", "medium")
        """
        self.audio_processor = AudioProcessor()
        self.transcription_engine = TranscriptionEngine(model_size=whisper_model, device=device)
        self.subtitle_generator = SubtitleGenerator()
        self.video_generator = VideoGenerator()
        self.url_downloader = URLDownloader(quality=audio_quality)
    
    def generate_karaoke_video(self, input_audio: str, output_video: Optional[str] = None,
                             subtitle_format: str = "ass", language: Optional[str] = None,
                             style_config: Optional[dict] = None, keep_downloaded: bool = False) -> str:
        """
        Generate a complete karaoke video from an audio file or URL.
        
        Args:
            input_audio: Path to input audio file or URL
            output_video: Path for output video (optional)
            subtitle_format: Format for subtitles ("ass" or "srt")
            language: Language code for transcription (None for auto-detect)
            style_config: Styling configuration
            keep_downloaded: Keep downloaded audio files (for URLs)
            
        Returns:
            Path to generated karaoke video
        """
        # Check if input is a URL
        is_url = self._is_url(input_audio)
        downloaded_file = None
        
        try:
            if is_url:
                logger.info("🌐 Detected URL input, downloading audio...")
                download_info = self.url_downloader.download_youtube(input_audio) if self.url_downloader.detect_url_type(input_audio).startswith("youtube") else self.url_downloader.download_spotify(input_audio)
                
                input_audio = download_info['file_path']
                downloaded_file = input_audio
                
                logger.info(f"✅ Downloaded: {download_info.get('title', 'Unknown Title')}")
                
                # Use metadata for output filename if not specified
                if output_video is None:
                    title = download_info.get('title', 'downloaded_audio')
                    safe_title = self.url_downloader._sanitize_filename(title)
                    output_video = f"{safe_title}_karaoke.mp4"
            else:
                input_path = Path(input_audio)
                if output_video is None:
                    output_video = f"{input_path.stem}_karaoke.mp4"
        
            # Step 1: Process audio
            logger.info("📁 Processing audio file...")
            start_time = time.time()
            
            if not self.audio_processor.validate_audio_file(input_audio):
                raise ValueError(f"Invalid audio file: {input_audio}")
            
            audio_data, sample_rate = self.audio_processor.load_audio(input_audio)
            processed_audio = self.audio_processor.preprocess_audio(audio_data, sample_rate)
            
            audio_time = time.time() - start_time
            logger.info(f"✅ Audio processing completed in {audio_time:.2f} seconds")
            
            # Step 2: Transcribe audio with word-level timestamps
            logger.info("🎙️  Transcribing audio with AI...")
            transcribe_start = time.time()
            
            transcription_result = self.transcription_engine.transcribe_with_alignment(
                processed_audio, sample_rate, language
            )
            
            transcribe_time = time.time() - transcribe_start
            word_count = len(transcription_result.get("word_timestamps", []))
            logger.info(f"✅ Transcription completed in {transcribe_time:.2f} seconds")
            logger.info(f"📝 Found {word_count} words")
            
            # Step 3: Generate subtitles
            logger.info("📄 Generating subtitles...")
            subtitle_start = time.time()
            
            if subtitle_format.lower() == "ass":
                subtitle_path = self.subtitle_generator.generate_ass_karaoke(
                    transcription_result, style_config=style_config
                )
            else:
                subtitle_path = self.subtitle_generator.generate_srt(transcription_result)
            
            subtitle_time = time.time() - subtitle_start
            logger.info(f"✅ Subtitles generated in {subtitle_time:.2f} seconds")
            
            # Step 4: Create video
            logger.info("🎬 Creating karaoke video...")
            video_start = time.time()
            
            final_video = self.video_generator.create_karaoke_video_with_audio(
                audio_path=input_audio,
                subtitle_path=subtitle_path,
                output_path=output_video,
                style_config=style_config
            )
            
            video_time = time.time() - video_start
            total_time = time.time() - start_time
            
            logger.info(f"✅ Video generation completed in {video_time:.2f} seconds")
            logger.info(f"🎉 Total processing time: {total_time:.2f} seconds")
            
            # Get final video info
            video_info = self.video_generator.get_video_info(final_video)
            if video_info:
                logger.info(f"📊 Final video: {video_info['duration']:.1f}s, {video_info['size_mb']:.1f}MB")
            
            return final_video
            
        except Exception as e:
            logger.error(f"❌ Error generating karaoke video: {str(e)}")
            raise
        finally:
            # Cleanup
            if downloaded_file and not keep_downloaded:
                try:
                    os.unlink(downloaded_file)
                    logger.info("🗑️  Cleaned up downloaded audio file")
                except Exception as cleanup_error:
                    logger.warning(f"Could not clean up downloaded file: {cleanup_error}")
            
            self.cleanup()
    
    def get_audio_info(self, audio_path: str) -> dict:
        """Get information about an audio file or URL."""
        if self._is_url(audio_path):
            try:
                return self.url_downloader.get_download_info(audio_path)
            except Exception as e:
                logger.error(f"Could not get URL info: {str(e)}")
                return {}
        else:
            return self.audio_processor.get_audio_info(audio_path)
    
    def _is_url(self, input_string: str) -> bool:
        """Check if input string is a URL."""
        import validators
        return validators.url(input_string) or False
    
    def cleanup(self):
        """Clean up resources and temporary files."""
        try:
            self.transcription_engine.cleanup_models()
            self.audio_processor.cleanup_temp_files()
            logger.info("🧹 Cleanup completed")
        except Exception as e:
            logger.warning(f"Warning during cleanup: {str(e)}")


def main():
    """Main CLI function."""
    parser = argparse.ArgumentParser(
        description="Generate karaoke videos from audio files using AI transcription",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s song.mp3                                    # Generate karaoke video from local file
  %(prog)s "https://youtube.com/watch?v=..."           # Generate from YouTube URL
  %(prog)s "https://open.spotify.com/track/..."       # Generate from Spotify track
  %(prog)s song.mp3 -o my_karaoke.mp4                  # Specify output filename
  %(prog)s "https://youtube.com/..." --quality good    # Download in good quality
  %(prog)s song.mp3 --model large-v2                   # Use larger Whisper model
  %(prog)s "https://youtube.com/..." --keep-downloaded # Keep downloaded audio file
  %(prog)s --info "https://youtube.com/..."            # Get information about URL
        """
    )
    
    # Positional arguments
    parser.add_argument('input', help='Input audio file path or URL (YouTube, Spotify, etc.)')
    
    # Output options
    parser.add_argument('-o', '--output', 
                       help='Output video file path (default: input_name_karaoke.mp4)')
    
    # Model options
    parser.add_argument('--model', choices=['tiny', 'base', 'small', 'medium', 'large-v2'],
                       default='base', help='Whisper model size (default: base)')
    
    parser.add_argument('--device', choices=['cuda', 'cpu'],
                       help='Device to use for processing (default: auto-detect)')
    
    # Audio download options
    parser.add_argument('--quality', choices=['best', 'good', 'medium'], default='best',
                       help='Audio quality for URL downloads (default: best)')
    
    parser.add_argument('--keep-downloaded', action='store_true',
                       help='Keep downloaded audio files (useful for debugging)')
    
    # Transcription options
    parser.add_argument('--language', 
                       help='Language code for transcription (e.g., en, es, fr) - auto-detect if not specified')
    
    parser.add_argument('--format', choices=['ass', 'srt'], default='ass',
                       help='Subtitle format (default: ass for karaoke effects)')
    
    # Style options
    parser.add_argument('--fontsize', type=int, default=48,
                       help='Subtitle font size (default: 48)')
    
    parser.add_argument('--font-color', default='white',
                       help='Subtitle font color (default: white)')
    
    parser.add_argument('--highlight-color', default='orange',
                       help='Karaoke highlight color (default: orange)')
    
    # Utility options
    parser.add_argument('--info', action='store_true',
                       help='Show information about the audio file and exit')
    
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Enable verbose logging')
    
    parser.add_argument('--quiet', '-q', action='store_true',
                       help='Suppress non-error output')
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.ERROR)
    
    # Validate input (file or URL)
    import validators
    is_url = validators.url(args.input)
    
    if not is_url and not Path(args.input).exists():
        print(f"❌ Error: Input file not found: {args.input}")
        sys.exit(1)
    
    try:
        # Create karaoke generator
        generator = KaraokeGenerator(whisper_model=args.model, device=args.device, audio_quality=args.quality)
        
        # Show info and exit if requested
        if args.info:
            info = generator.get_audio_info(args.input)
            if info:
                if is_url:
                    print(f"🌐 URL Information:")
                    print(f"   Type: {info.get('type', 'Unknown')}")
                    print(f"   Title: {info.get('title', 'Unknown')}")
                    if info.get('duration'):
                        print(f"   Duration: {info['duration']:.2f} seconds ({info['duration']/60:.1f} minutes)")
                    if info.get('uploader'):
                        print(f"   Uploader: {info['uploader']}")
                    if info.get('note'):
                        print(f"   Note: {info['note']}")
                else:
                    print(f"📊 Audio File Information:")
                    print(f"   Duration: {info['duration']:.2f} seconds ({info['duration']/60:.1f} minutes)")
                    print(f"   Sample Rate: {info['sample_rate']} Hz")
                    print(f"   Format: {info['format']}")
                    print(f"   File Size: {info['size_mb']:.2f} MB")
            else:
                print("❌ Could not read audio/URL information")
            sys.exit(0)
        
        # Build style configuration
        style_config = {
            'fontsize': args.fontsize,
            'font_color': args.font_color,
            'highlight_color': args.highlight_color
        }
        
        # Generate karaoke video
        print(f"🚀 Starting karaoke video generation...")
        print(f"📥 Input: {args.input}")
        if is_url:
            print(f"🎵 Quality: {args.quality}")
        print(f"🤖 Model: {args.model}")
        print(f"💻 Device: {args.device or 'auto-detect'}")
        print(f"📄 Format: {args.format.upper()}")
        if args.language:
            print(f"🌐 Language: {args.language}")
        print()
        
        output_video = generator.generate_karaoke_video(
            input_audio=args.input,
            output_video=args.output,
            subtitle_format=args.format,
            language=args.language,
            style_config=style_config,
            keep_downloaded=args.keep_downloaded
        )
        
        print()
        print(f"🎉 Karaoke video generated successfully!")
        print(f"📤 Output: {output_video}")
        print()
        print("🎵 Your karaoke video is ready! Enjoy singing along! 🎤")
        
    except KeyboardInterrupt:
        print("\\n⏹️  Process interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()