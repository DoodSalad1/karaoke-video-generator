"""
Subtitle generator for creating SRT and ASS files with karaoke-style effects.
Converts word-level timestamps into synchronized subtitle formats.
"""

import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import timedelta
import re

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BallAnimator:
    """Handles bouncing ball animations for karaoke videos."""
    
    def __init__(self, ball_config: Optional[Dict[str, Any]] = None):
        """
        Initialize ball animator.
        
        Args:
            ball_config: Configuration for ball appearance and behavior
        """
        default_config = {
            "size": 28,  # Ball size in pixels
            "color": "&H0000FFFF",  # Yellow color in ASS format (BGR format)
            "bounce_height": 40,  # Pixels to bounce up
            "bounce_duration": 250,  # Milliseconds for bounce animation
            "trail_length": 0.1,  # Seconds for trail effect
        }
        
        self.config = default_config
        if ball_config:
            self.config.update(ball_config)
    
    def calculate_word_positions(self, line_words: List[Dict[str, Any]], 
                               line_width: int = 1920, font_size: int = 48) -> List[Dict[str, Any]]:
        """
        Calculate approximate horizontal positions for words in a line.
        
        Args:
            line_words: List of words with timing data
            line_width: Video width in pixels
            font_size: Font size for character width estimation
            
        Returns:
            List of word dictionaries with added 'x_position' field
        """
        # Rough estimation: each character is about 0.6 * font_size pixels wide
        char_width = font_size * 0.6
        
        # Calculate total line width with proper spacing
        total_text = " ".join(word["word"] for word in line_words)
        estimated_text_width = len(total_text) * char_width
        
        # Ensure text doesn't exceed 90% of screen width
        max_text_width = line_width * 0.9
        if estimated_text_width > max_text_width:
            char_width = max_text_width / len(total_text)
        
        # Center the text horizontally
        start_x = (line_width - estimated_text_width) / 2
        
        # Calculate position for each word
        current_x = start_x
        positioned_words = []
        
        for word in line_words:
            word_text = word["word"]
            word_width = len(word_text) * char_width
            
            # Position at center of word
            word_center_x = current_x + (word_width / 2)
            
            positioned_word = word.copy()
            positioned_word["x_position"] = word_center_x
            positioned_word["word_width"] = word_width
            positioned_words.append(positioned_word)
            
            # Move to next word (including space)
            current_x += word_width + char_width  # Add space width
        
        return positioned_words
    
    def generate_ball_movement(self, positioned_words: List[Dict[str, Any]], 
                             y_position: int = 300) -> List[str]:
        """
        Generate ASS animation tags for bouncing ball movement.
        
        Args:
            positioned_words: Words with calculated positions
            y_position: Base Y position for the ball (pixels from top)
            
        Returns:
            List of ASS dialogue lines for ball animation
        """
        ball_lines = []
        bounce_height = self.config["bounce_height"]
        bounce_duration_ms = self.config["bounce_duration"]
        
        for i, word in enumerate(positioned_words):
            start_time = word["start"]
            end_time = word["end"]
            x_pos = word["x_position"]
            
            # Create bounce animation for this word
            # Ball starts above the word, bounces down at word start, bounces up at word end
            
            # Ball appears slightly before word starts
            ball_start_time = max(0, start_time - 0.1)  # 100ms before
            ball_end_time = end_time + 0.1  # 100ms after
            
            # Calculate bounce timing
            bounce_start = start_time
            bounce_mid = start_time + (bounce_duration_ms / 1000.0) / 2
            bounce_end = start_time + (bounce_duration_ms / 1000.0)
            
            # Create ball with bounce animation
            # Start position: above the word
            start_y = y_position - bounce_height
            bounce_y = y_position  # Lowest point
            end_y = y_position - bounce_height
            
            # ASS animation: move from start to end position
            if i < len(positioned_words) - 1:
                next_x = positioned_words[i + 1]["x_position"]
                move_tag = f"\\move({x_pos},{start_y},{next_x},{start_y})"
            else:
                move_tag = f"\\pos({x_pos},{start_y})"
            
            # Add bounce animation with scaling effect
            bounce_animation = (
                f"\\t({self.format_time_ms(bounce_start)},{self.format_time_ms(bounce_mid)},"
                f"\\pos({x_pos},{bounce_y})\\fscx(120)\\fscy(80))"
                f"\\t({self.format_time_ms(bounce_mid)},{self.format_time_ms(bounce_end)},"
                f"\\pos({x_pos},{start_y})\\fscx(100)\\fscy(100))"
            )
            
            # Create ball character (using circle symbol)
            ball_text = "●"  # Unicode circle
            
            # Create dialogue line for the ball
            dialogue_line = (
                f"Dialogue: 1,"
                f"{self.format_timestamp_ass(ball_start_time)},"
                f"{self.format_timestamp_ass(ball_end_time)},"
                f"Ball,,0,0,0,,"
                f"{{{move_tag}{bounce_animation}\\c{self.config['color']}\\fs{self.config['size']}}}"
                f"{ball_text}"
            )
            
            ball_lines.append(dialogue_line)
        
        return ball_lines
    
    def format_time_ms(self, seconds: float) -> int:
        """Convert seconds to milliseconds for ASS timing."""
        return int(seconds * 1000)
    
    def format_timestamp_ass(self, seconds: float) -> str:
        """Format timestamp for ASS format (H:MM:SS.cc)."""
        td = timedelta(seconds=seconds)
        hours = int(td.total_seconds() // 3600)
        minutes = int((td.total_seconds() % 3600) // 60)
        secs = int(td.total_seconds() % 60)
        centisecs = int((td.total_seconds() % 1) * 100)
        
        return f"{hours}:{minutes:02d}:{secs:02d}.{centisecs:02d}"


class SubtitleGenerator:
    """Generates subtitle files in SRT and ASS formats with karaoke effects."""
    
    def __init__(self):
        self.output_dir = Path("output")
        self.output_dir.mkdir(exist_ok=True)
    
    def format_timestamp_srt(self, seconds: float) -> str:
        """
        Format timestamp for SRT format (HH:MM:SS,mmm).
        
        Args:
            seconds: Time in seconds
            
        Returns:
            Formatted timestamp string
        """
        td = timedelta(seconds=seconds)
        hours = int(td.total_seconds() // 3600)
        minutes = int((td.total_seconds() % 3600) // 60)
        secs = int(td.total_seconds() % 60)
        millisecs = int((td.total_seconds() % 1) * 1000)
        
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millisecs:03d}"
    
    def format_timestamp_ass(self, seconds: float) -> str:
        """
        Format timestamp for ASS format (H:MM:SS.cc).
        
        Args:
            seconds: Time in seconds
            
        Returns:
            Formatted timestamp string
        """
        td = timedelta(seconds=seconds)
        hours = int(td.total_seconds() // 3600)
        minutes = int((td.total_seconds() % 3600) // 60)
        secs = int(td.total_seconds() % 60)
        centisecs = int((td.total_seconds() % 1) * 100)
        
        return f"{hours}:{minutes:02d}:{secs:02d}.{centisecs:02d}"
    
    def group_words_by_lines(self, word_timestamps: List[Dict[str, Any]], 
                           max_words_per_line: int = 6,
                           max_duration_per_line: float = 3.0) -> List[List[Dict[str, Any]]]:
        """
        Group words into lines for better readability.
        
        Args:
            word_timestamps: List of word timing data
            max_words_per_line: Maximum words per subtitle line
            max_duration_per_line: Maximum duration per line in seconds
            
        Returns:
            List of word groups (lines)
        """
        if not word_timestamps:
            return []
        
        lines = []
        current_line = []
        line_start_time = word_timestamps[0]["start"]
        
        for word in word_timestamps:
            # Check if we should start a new line
            should_break = (
                len(current_line) >= max_words_per_line or
                (word["start"] - line_start_time) > max_duration_per_line or
                (word["word"].endswith('.') or word["word"].endswith('!') or word["word"].endswith('?'))
            )
            
            if should_break and current_line:
                lines.append(current_line)
                current_line = [word]
                line_start_time = word["start"]
            else:
                current_line.append(word)
        
        # Add remaining words
        if current_line:
            lines.append(current_line)
        
        return lines
    
    def generate_srt(self, transcription_result: Dict[str, Any], 
                    output_path: Optional[str] = None) -> str:
        """
        Generate SRT subtitle file.
        
        Args:
            transcription_result: Transcription with word timestamps
            output_path: Output file path (optional)
            
        Returns:
            Path to generated SRT file
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        if not word_timestamps:
            raise ValueError("No word timestamps found in transcription result")
        
        if output_path is None:
            output_path = self.output_dir / "subtitles.srt"
        
        # Group words into lines
        lines = self.group_words_by_lines(word_timestamps)
        
        srt_content = []
        
        for i, line_words in enumerate(lines, 1):
            if not line_words:
                continue
            
            start_time = line_words[0]["start"]
            end_time = line_words[-1]["end"]
            
            # Create subtitle text
            subtitle_text = " ".join(word["word"] for word in line_words)
            subtitle_text = subtitle_text.strip()
            
            # Format SRT entry
            srt_entry = [
                str(i),
                f"{self.format_timestamp_srt(start_time)} --> {self.format_timestamp_srt(end_time)}",
                subtitle_text,
                ""
            ]
            
            srt_content.extend(srt_entry)
        
        # Write SRT file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(srt_content))
        
        logger.info(f"Generated SRT file: {output_path}")
        logger.info(f"Created {len(lines)} subtitle entries")
        
        return str(output_path)
    
    def generate_ass_karaoke(self, transcription_result: Dict[str, Any],
                           output_path: Optional[str] = None,
                           style_config: Optional[Dict[str, Any]] = None,
                           lead_time_ms: int = 300) -> str:
        """
        Generate ASS subtitle file with karaoke effects.
        
        Args:
            transcription_result: Transcription with word timestamps
            output_path: Output file path (optional)
            style_config: Style configuration dictionary
            lead_time_ms: Milliseconds to highlight words before they're sung (default 300ms)
            
        Returns:
            Path to generated ASS file
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        if not word_timestamps:
            raise ValueError("No word timestamps found in transcription result")
        
        if output_path is None:
            output_path = self.output_dir / "karaoke.ass"
        
        # Default style configuration
        default_style = {
            "fontname": "Arial",
            "fontsize": 48,
            "primary_color": "&H00FFFFFF",  # White
            "secondary_color": "&H000080FF",  # Orange (highlighted)
            "outline_color": "&H00000000",  # Black outline
            "back_color": "&H80000000",  # Semi-transparent black
            "alignment": 2,  # Bottom center
            "margin_left": 30,
            "margin_right": 30,
            "margin_vertical": 30
        }
        
        if style_config:
            default_style.update(style_config)
        
        # Group words into lines
        lines = self.group_words_by_lines(word_timestamps)
        
        # ASS file header
        ass_content = [
            "[Script Info]",
            "Title: Karaoke Subtitles",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Karaoke,{default_style['fontname']},{default_style['fontsize']},{default_style['primary_color']},{default_style['secondary_color']},{default_style['outline_color']},{default_style['back_color']},1,0,0,0,100,100,0,0,1,2,0,{default_style['alignment']},{default_style['margin_left']},{default_style['margin_right']},{default_style['margin_vertical']},1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]
        
        # Convert lead time to seconds
        lead_time_s = lead_time_ms / 1000.0
        
        # Generate dialogue lines with karaoke effects
        for line_words in lines:
            if not line_words:
                continue
            
            # Apply lead time offset to line timing
            original_start_time = line_words[0]["start"]
            start_time = max(0, original_start_time - lead_time_s)  # Don't go below 0
            end_time = line_words[-1]["end"]
            
            # Build karaoke timing string
            karaoke_text = ""
            
            for i, word in enumerate(line_words):
                word_start = word["start"]
                word_end = word["end"]
                word_text = word["word"]
                
                # Apply lead time to word timing
                adjusted_word_start = max(0, word_start - lead_time_s)
                
                # Calculate word duration (keep original duration)
                word_duration_cs = int((word_end - word_start) * 100)
                
                # For first word, add delay if needed to sync with adjusted start time
                if i == 0 and adjusted_word_start < start_time:
                    # Add initial delay to align with line start
                    initial_delay_cs = int((original_start_time - start_time) * 100)
                    if initial_delay_cs > 0:
                        karaoke_text += f"{{\\k{initial_delay_cs}}}"
                
                # Add karaoke timing tag for the word
                if i > 0:  # Add space before words (except the first)
                    karaoke_text += " "
                karaoke_text += f"{{\\k{word_duration_cs}}}{word_text}"
            
            # Create dialogue line
            dialogue_line = f"Dialogue: 0,{self.format_timestamp_ass(start_time)},{self.format_timestamp_ass(end_time)},Karaoke,,0,0,0,,{karaoke_text}"
            ass_content.append(dialogue_line)
        
        # Write ASS file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ass_content))
        
        logger.info(f"Generated ASS karaoke file: {output_path}")
        logger.info(f"Created {len(lines)} karaoke lines")
        
        return str(output_path)
    
    def generate_enhanced_ass_karaoke(self, transcription_result: Dict[str, Any],
                                    output_path: Optional[str] = None,
                                    style_config: Optional[Dict[str, Any]] = None,
                                    ball_config: Optional[Dict[str, Any]] = None,
                                    lead_time_ms: int = 300) -> str:
        """
        Generate enhanced ASS subtitle file with karaoke effects and bouncing ball.
        
        Args:
            transcription_result: Transcription with word timestamps
            output_path: Output file path (optional)
            style_config: Style configuration dictionary
            ball_config: Ball animation configuration dictionary
            lead_time_ms: Milliseconds to highlight words before they're sung (default 300ms)
            
        Returns:
            Path to generated enhanced ASS file
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        if not word_timestamps:
            raise ValueError("No word timestamps found in transcription result")
        
        if output_path is None:
            output_path = self.output_dir / "enhanced_karaoke.ass"
        
        # Initialize ball animator
        ball_animator = BallAnimator(ball_config)
        
        # Default style configuration
        default_style = {
            "fontname": "Arial",
            "fontsize": 48,
            "primary_color": "&H00FFFFFF",  # White
            "secondary_color": "&H000080FF",  # Orange (highlighted)
            "outline_color": "&H00000000",  # Black outline
            "back_color": "&H80000000",  # Semi-transparent black
            "alignment": 2,  # Bottom center
            "margin_left": 30,
            "margin_right": 30,
            "margin_vertical": 30
        }
        
        if style_config:
            default_style.update(style_config)
        
        # Group words into lines
        lines = self.group_words_by_lines(word_timestamps)
        
        # ASS file header with ball style
        ass_content = [
            "[Script Info]",
            "Title: Enhanced Karaoke with Bouncing Ball",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            # Karaoke text style
            f"Style: Karaoke,{default_style['fontname']},{default_style['fontsize']},{default_style['primary_color']},{default_style['secondary_color']},{default_style['outline_color']},{default_style['back_color']},1,0,0,0,100,100,0,0,1,2,0,{default_style['alignment']},{default_style['margin_left']},{default_style['margin_right']},{default_style['margin_vertical']},1",
            # Ball style
            f"Style: Ball,Arial,{ball_animator.config['size']},{ball_animator.config['color']},{ball_animator.config['color']},&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]
        
        # Convert lead time to seconds
        lead_time_s = lead_time_ms / 1000.0
        
        # Generate dialogue lines with karaoke effects and ball animations
        for line_words in lines:
            if not line_words:
                continue
            
            # Apply lead time offset to line timing
            original_start_time = line_words[0]["start"]
            start_time = max(0, original_start_time - lead_time_s)
            end_time = line_words[-1]["end"]
            
            # Build karaoke timing string (same as before)
            karaoke_text = ""
            
            for i, word in enumerate(line_words):
                word_start = word["start"]
                word_end = word["end"]
                word_text = word["word"]
                
                # Apply lead time to word timing
                adjusted_word_start = max(0, word_start - lead_time_s)
                
                # Calculate word duration (keep original duration)
                word_duration_cs = int((word_end - word_start) * 100)
                
                # For first word, add delay if needed to sync with adjusted start time
                if i == 0 and adjusted_word_start < start_time:
                    # Add initial delay to align with line start
                    initial_delay_cs = int((original_start_time - start_time) * 100)
                    if initial_delay_cs > 0:
                        karaoke_text += f"{{\\k{initial_delay_cs}}}"
                
                # Add karaoke timing tag for the word
                if i > 0:  # Add space before words (except the first)
                    karaoke_text += " "
                karaoke_text += f"{{\\k{word_duration_cs}}}{word_text}"
            
            # Create karaoke text dialogue line (Layer 0)
            dialogue_line = f"Dialogue: 0,{self.format_timestamp_ass(start_time)},{self.format_timestamp_ass(end_time)},Karaoke,,0,0,0,,{karaoke_text}"
            ass_content.append(dialogue_line)
            
            # Generate ball animations for this line (Layer 1)
            positioned_words = ball_animator.calculate_word_positions(
                line_words, 
                line_width=1920, 
                font_size=default_style['fontsize']
            )
            
            # Calculate ball Y position (above the text)
            ball_y_position = 1080 - default_style['margin_vertical'] - default_style['fontsize'] - 100
            
            ball_lines = ball_animator.generate_ball_movement(positioned_words, ball_y_position)
            ass_content.extend(ball_lines)
        
        # Write ASS file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ass_content))
        
        logger.info(f"Generated enhanced ASS karaoke file with bouncing ball: {output_path}")
        logger.info(f"Created {len(lines)} karaoke lines with ball animations")
        
        return str(output_path)
    
    def generate_word_by_word_ass(self, transcription_result: Dict[str, Any],
                                output_path: Optional[str] = None) -> str:
        """
        Generate ASS file with word-by-word highlighting (more precise karaoke).
        
        Args:
            transcription_result: Transcription with word timestamps
            output_path: Output file path (optional)
            
        Returns:
            Path to generated ASS file
        """
        word_timestamps = transcription_result.get("word_timestamps", [])
        
        if not word_timestamps:
            raise ValueError("No word timestamps found in transcription result")
        
        if output_path is None:
            output_path = self.output_dir / "word_karaoke.ass"
        
        # ASS file header (simplified for word-by-word)
        ass_content = [
            "[Script Info]",
            "Title: Word-by-Word Karaoke",
            "ScriptType: v4.00+",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: WordKaraoke,Arial,48,&H00FFFFFF,&H000080FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,0,2,30,30,30,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]
        
        # Create individual word entries for precise timing
        for word in word_timestamps:
            start_time = word["start"]
            end_time = word["end"]
            word_text = word["word"]
            
            # Create word-level dialogue
            dialogue_line = f"Dialogue: 0,{self.format_timestamp_ass(start_time)},{self.format_timestamp_ass(end_time)},WordKaraoke,,0,0,0,,{word_text}"
            ass_content.append(dialogue_line)
        
        # Write ASS file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ass_content))
        
        logger.info(f"Generated word-by-word ASS file: {output_path}")
        logger.info(f"Created {len(word_timestamps)} word entries")
        
        return str(output_path)
    
    def validate_subtitle_timing(self, subtitle_path: str) -> Dict[str, Any]:
        """
        Validate subtitle file timing and detect potential issues.
        
        Args:
            subtitle_path: Path to subtitle file
            
        Returns:
            Validation results dictionary
        """
        path = Path(subtitle_path)
        
        if not path.exists():
            return {"valid": False, "error": "File not found"}
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            issues = []
            
            if path.suffix.lower() == '.srt':
                # Basic SRT validation
                entries = content.strip().split('\n\n')
                
                for i, entry in enumerate(entries, 1):
                    lines = entry.strip().split('\n')
                    if len(lines) < 3:
                        issues.append(f"Entry {i}: Incomplete SRT entry")
            
            elif path.suffix.lower() == '.ass':
                # Basic ASS validation
                if "[Events]" not in content:
                    issues.append("Missing [Events] section")
                
                if "Dialogue:" not in content:
                    issues.append("No dialogue entries found")
            
            return {
                "valid": len(issues) == 0,
                "issues": issues,
                "file_size": path.stat().st_size,
                "encoding": "utf-8"
            }
            
        except Exception as e:
            return {"valid": False, "error": str(e)}


if __name__ == "__main__":
    # Test the subtitle generator
    generator = SubtitleGenerator()
    
    # Example transcription result
    test_transcription = {
        "word_timestamps": [
            {"word": "Hello", "start": 0.0, "end": 0.5, "score": 0.9},
            {"word": "world", "start": 0.6, "end": 1.0, "score": 0.8},
            {"word": "this", "start": 1.2, "end": 1.5, "score": 0.9},
            {"word": "is", "start": 1.6, "end": 1.8, "score": 0.95},
            {"word": "a", "start": 1.9, "end": 2.0, "score": 0.7},
            {"word": "test", "start": 2.1, "end": 2.5, "score": 0.85}
        ]
    }
    
    try:
        # Generate SRT
        srt_path = generator.generate_srt(test_transcription, "test_output.srt")
        print(f"Generated SRT: {srt_path}")
        
        # Generate ASS karaoke
        ass_path = generator.generate_ass_karaoke(test_transcription, "test_karaoke.ass")
        print(f"Generated ASS: {ass_path}")
        
        # Validate files
        srt_validation = generator.validate_subtitle_timing(srt_path)
        print(f"SRT validation: {srt_validation}")
        
    except Exception as e:
        print(f"Error during test: {e}")