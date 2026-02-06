"""Generate icon.ico for the tray app (optional, for PyInstaller --icon)."""
from PIL import Image, ImageDraw

size = 64
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.ellipse([4, 4, size - 4, size - 4], fill=(59, 130, 246, 255), outline=(30, 64, 175, 255))
d.ellipse([size // 4, size // 4, size // 2, size // 2], fill=(255, 255, 255, 180))
# ICO format: save as PNG then convert; Pillow's ICO writer uses first size only for multi-size
img.resize((32, 32)).save("icon.ico", format="ICO")
print("Created icon.ico")
