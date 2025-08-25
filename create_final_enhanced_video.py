#!/usr/bin/env python3
"""
Create the final improved enhanced SpongeBob karaoke video.
"""

from video_generator import VideoGenerator
from pathlib import Path

def create_final_enhanced_video():
    """Create the final improved enhanced karaoke video."""
    print("🎬 Creating Final Enhanced SpongeBob Karaoke Video...")
    
    video_generator = VideoGenerator()
    
    # File paths
    audio_path = "temp_downloads/＂SpongeBob SquarePants＂ Theme Song (NEW HD) ｜ Episode Opening Credits ｜ Nick Animation.mp3"
    subtitle_path = "output/improved_enhanced_karaoke.ass"
    output_path = "output/final_enhanced_spongebob_karaoke.mp4"
    
    try:
        print(f"🎵 Audio file: {audio_path}")
        print(f"🎯 Improved Enhanced ASS file: {subtitle_path}")
        print(f"📹 Output video: {output_path}")
        
        # Check if files exist
        if not Path(audio_path).exists():
            print(f"❌ Audio file not found: {audio_path}")
            return False
            
        if not Path(subtitle_path).exists():
            print(f"❌ Subtitle file not found: {subtitle_path}")
            return False
        
        print("🚀 Starting final video generation with improved enhanced karaoke...")
        print("✨ Features: Yellow bouncing ball, proper word spacing, better text wrapping")
        
        # Create the final enhanced karaoke video
        final_video = video_generator.create_karaoke_video_with_audio(
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            output_path=output_path
        )
        
        print(f"✅ Final Enhanced SpongeBob karaoke video created: {final_video}")
        
        # Get file size
        video_size = Path(final_video).stat().st_size
        print(f"📊 Video file size: {video_size:,} bytes ({video_size/1024/1024:.1f} MB)")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating final video: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = create_final_enhanced_video()
    if success:
        print("\n🎉 Final Enhanced SpongeBob karaoke video is ready!")
        print("📍 Location: output/final_enhanced_spongebob_karaoke.mp4")
        print("\n✨ New features:")
        print("  🟡 Bright yellow bouncing ball for better visibility")
        print("  📝 Proper spacing between words")
        print("  📏 Better text wrapping to prevent cutoff")
        print("  ⏱️  300ms lead time for early word highlighting")
    else:
        print("\n💥 Video creation failed.")