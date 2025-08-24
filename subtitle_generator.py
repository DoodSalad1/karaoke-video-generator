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
                           max_words_per_line: int = 8,
                           max_duration_per_line: float = 4.0) -> List[List[Dict[str, Any]]]:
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
                           style_config: Optional[Dict[str, Any]] = None) -> str:
        """
        Generate ASS subtitle file with karaoke effects.
        
        Args:
            transcription_result: Transcription with word timestamps
            output_path: Output file path (optional)
            style_config: Style configuration dictionary
            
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
        
        # Generate dialogue lines with karaoke effects
        for line_words in lines:
            if not line_words:
                continue
            
            start_time = line_words[0]["start"]
            end_time = line_words[-1]["end"]
            
            # Build karaoke timing string
            karaoke_text = ""
            current_time = start_time
            
            for word in line_words:
                word_start = word["start"]
                word_end = word["end"]
                word_text = word["word"]
                
                # Calculate timing in centiseconds
                word_duration_cs = int((word_end - word_start) * 100)
                
                # Add karaoke timing tag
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