#!/usr/bin/env python3
"""
Script to create and optimize the carbon fiber background image for the sidebar.
Creates a dark carbon fiber texture pattern optimized for web use.
"""

from PIL import Image, ImageDraw, ImageFilter
import os

def create_carbon_fiber_pattern(width=400, height=600):
    """Create a carbon fiber-like pattern"""
    # Create base image with dark gray background
    img = Image.new('RGB', (width, height), color=(20, 20, 20))
    draw = ImageDraw.Draw(img)
    
    # Create diagonal weave pattern
    line_spacing = 4
    line_width = 2
    
    # Draw diagonal lines going one direction
    for i in range(0, width + height, line_spacing * 2):
        # Lines going from top-left to bottom-right
        start_x = i
        start_y = 0
        end_x = 0
        end_y = i
        
        if start_x > width:
            start_x = width
            start_y = i - width
        if end_y > height:
            end_y = height
            end_x = i - height
            
        draw.line([(start_x, start_y), (end_x, end_y)], 
                 fill=(35, 35, 35), width=line_width)
    
    # Draw diagonal lines going the other direction
    for i in range(-height, width, line_spacing * 2):
        # Lines going from bottom-left to top-right
        start_x = i
        start_y = height
        end_x = i + height
        end_y = 0
        
        if start_x < 0:
            start_x = 0
            start_y = height + i
        if end_x > width:
            end_x = width
            end_y = height - (width - i)
            
        draw.line([(start_x, start_y), (end_x, end_y)], 
                 fill=(30, 30, 30), width=line_width)
    
    # Add some texture with random dots
    import random
    for _ in range(width * height // 100):
        x = random.randint(0, width-1)
        y = random.randint(0, height-1)
        brightness = random.randint(25, 45)
        draw.point((x, y), fill=(brightness, brightness, brightness))
    
    # Apply slight blur for smoothing
    img = img.filter(ImageFilter.GaussianBlur(radius=0.5))
    
    return img

def main():
    print("Creating optimized carbon fiber background...")
    
    # Create the pattern
    img = create_carbon_fiber_pattern(400, 800)
    
    # Save optimized version
    output_path = "frontend/public/assets/sidebar-bg.png"
    img.save(output_path, "PNG", optimize=True, quality=85)
    
    # Get file size
    file_size = os.path.getsize(output_path)
    print(f"✅ Created optimized background image:")
    print(f"   📁 {output_path}")
    print(f"   📏 {img.width}x{img.height} pixels")
    print(f"   💾 {file_size / 1024:.1f} KB")

if __name__ == "__main__":
    main()