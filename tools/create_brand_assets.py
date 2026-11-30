"""Regenerate the project's original geometric icon; requires Pillow only."""

from pathlib import Path

from PIL import Image, ImageDraw

OUTPUT = Path(__file__).resolve().parents[1] / "custom_components/pt32_wifi/brand"


def draw_icon(size):
    """Draw a generic thermostat and WiFi symbol without third-party artwork."""
    factor = size / 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def box(coordinates):
        return tuple(round(value * factor) for value in coordinates)

    def line(points, color, width):
        draw.line([box(point) for point in points], fill=color, width=round(width * factor))

    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=round(45 * factor), fill="#163345")
    draw.rounded_rectangle(box((54, 37, 102, 178)), radius=round(24 * factor), fill="#F3F9FC")
    draw.ellipse(box((38, 149, 118, 229)), fill="#F3F9FC")
    draw.rounded_rectangle(box((69, 86, 87, 190)), radius=round(9 * factor), fill="#F39A50")
    draw.ellipse(box((54, 165, 102, 213)), fill="#F39A50")
    for radius in (49, 32):
        draw.arc(box((178 - radius, 123 - radius, 178 + radius, 123 + radius)), start=217, end=323, fill="#62D8D0", width=round(9 * factor))
    draw.ellipse(box((172, 113, 184, 125)), fill="#62D8D0")
    line(((147, 173), (213, 173)), "#8CA7B8", 8)
    line(((147, 194), (190, 194)), "#8CA7B8", 8)
    return image


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    large = draw_icon(1024)
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        image = large.resize((size, size), Image.Resampling.LANCZOS)
        image.save(OUTPUT / name, optimize=True)
        print(f"Generated {name}: {size}x{size}")
