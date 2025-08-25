#!/usr/bin/env python3
"""
Create the enhanced SpongeBob karaoke video manually.
"""

from video_generator import VideoGenerator
from pathlib import Path

def create_enhanced_video():
    """Create the enhanced karaoke video."""
    print("🎬 Creating Enhanced SpongeBob Karaoke Video...")
    
    video_generator = VideoGenerator()
    
    # File paths
    audio_path = "temp_downloads/＂SpongeBob SquarePants＂ Theme Song (NEW HD) ｜ Episode Opening Credits ｜ Nick Animation.mp3"
    subtitle_path = "output/7faabc5f-39b5-4f4a-b289-0a05a3dbdf72_enhanced_karaoke.ass"
    output_path = "output/enhanced_spongebob_karaoke.mp4"
    
    try:
        print(f"🎵 Audio file: {audio_path}")
        print(f"🎯 Enhanced ASS file: {subtitle_path}")
        print(f"📹 Output video: {output_path}")
        
        # Check if files exist
        if not Path(audio_path).exists():
            print(f"❌ Audio file not found: {audio_path}")
            return False
            
        if not Path(subtitle_path).exists():
            print(f"❌ Subtitle file not found: {subtitle_path}")
            return False
        
        print("🚀 Starting video generation with enhanced karaoke...")
        
        # Create the enhanced karaoke video
        final_video = video_generator.create_karaoke_video_with_audio(
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            output_path=output_path
        )
        
        print(f"✅ Enhanced SpongeBob karaoke video created: {final_video}")
        
        # Get file size
        video_size = Path(final_video).stat().st_size
        print(f"📊 Video file size: {video_size:,} bytes ({video_size/1024/1024:.1f} MB)")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating video: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = create_enhanced_video()
    if success:
        print("\n🎉 Enhanced SpongeBob karaoke video with bouncing ball is ready!")
        print("📍 Location: output/enhanced_spongebob_karaoke.mp4")
    else:
        print("\n💥 Video creation failed.")