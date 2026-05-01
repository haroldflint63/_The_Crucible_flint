import subprocess
import json
import os
import sys


def check_ffmpeg():
    for tool in ("ffmpeg", "ffprobe"):
        try:
            result = subprocess.run([tool, "-version"], capture_output=True, text=True)
            if result.returncode != 0:
                print(f"[ERROR] '{tool}' not working.")
                sys.exit(1)
        except FileNotFoundError:
            print(f"[ERROR] '{tool}' not found. Run: brew install ffmpeg")
            sys.exit(1)


def get_video_info(filepath):
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        filepath
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] ffprobe failed: {result.stderr}")
        sys.exit(1)
    return json.loads(result.stdout)


def get_resolution(filepath):
    info = get_video_info(filepath)
    for stream in info.get("streams", []):
        if stream.get("codec_type") == "video":
            return int(stream["width"]), int(stream["height"])
    print("[ERROR] No video stream found.")
    sys.exit(1)


def get_file_size_mb(filepath):
    return os.path.getsize(filepath) / (1024 * 1024)


def create_proxy(input_path, output_path, scale_factor=3):
    width, height = get_resolution(input_path)
    proxy_w = width // scale_factor
    proxy_h = height // scale_factor

    # Make even numbers (ffmpeg requires even dimensions)
    proxy_w = proxy_w if proxy_w % 2 == 0 else proxy_w + 1
    proxy_h = proxy_h if proxy_h % 2 == 0 else proxy_h + 1

    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vf", f"scale={proxy_w}:{proxy_h}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac",
        output_path
    ]

    print(f"[PROXY] Creating proxy at {proxy_w}x{proxy_h}...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] Proxy creation failed:\n{result.stderr}")
        sys.exit(1)

    return proxy_w, proxy_h


def create_thumbnail(input_path, output_path):
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vf", "thumbnail",
        "-frames:v", "1",
        output_path
    ]

    print("[THUMB] Creating thumbnail screenshot...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] Thumbnail failed:\n{result.stderr}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Project 4 helpers
# ---------------------------------------------------------------------------

def get_video_stream(filepath):
    info = get_video_info(filepath)
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            return s
    print("[ERROR] No video stream.")
    sys.exit(1)


def get_fps(filepath):
    """Return frames-per-second as a float."""
    s = get_video_stream(filepath)
    rate = s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1"
    num, _, den = rate.partition("/")
    try:
        return float(num) / float(den) if den and float(den) != 0 else float(num)
    except ValueError:
        return 0.0


def get_total_frames(filepath):
    """Return total frame count of the video (best effort)."""
    s = get_video_stream(filepath)
    nb = s.get("nb_frames")
    if nb and nb.isdigit():
        return int(nb)
    # Fall back to duration * fps
    info = get_video_info(filepath)
    dur = float(info.get("format", {}).get("duration", 0.0))
    return int(round(dur * get_fps(filepath)))


def thumbnail_at_frame(input_path, frame_number, fps, output_path, size="96x74"):
    """Extract a single frame at frame_number, scaled to the given size."""
    ts = frame_number / fps if fps else 0
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{ts:.3f}",
        "-i", input_path,
        "-frames:v", "1",
        "-vf", f"scale={size.replace('x', ':')}",
        output_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] thumbnail_at_frame failed:\n{result.stderr}")
        sys.exit(1)


def render_shot(input_path, start_frame, end_frame, fps, output_path,
                watermark_text=None):
    """Render a clip between two frames. Optionally overlay a PNG watermark
    that is generated on the fly with Pillow (so we don't need ffmpeg's
    drawtext / libfreetype).
    """
    start_ts = start_frame / fps if fps else 0
    end_ts = (end_frame + 1) / fps if fps else 0
    cmd = ["ffmpeg", "-y", "-ss", f"{start_ts:.3f}", "-to", f"{end_ts:.3f}",
           "-i", input_path]
    wm_png = None
    if watermark_text:
        wm_png = output_path + ".wm.png"
        _make_watermark_png(watermark_text, wm_png)
        cmd += ["-i", wm_png,
                "-filter_complex",
                "[0:v][1:v]overlay=W-w-20:H-h-20",
                "-map", "0:a?"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", output_path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if wm_png and os.path.exists(wm_png):
        os.remove(wm_png)
    if result.returncode != 0:
        print(f"[ERROR] render_shot failed:\n{result.stderr}")
        sys.exit(1)


def _make_watermark_png(text: str, output_path: str) -> None:
    """Render `text` to a transparent PNG with a translucent black box."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype(
            "/System/Library/Fonts/Supplemental/Arial.ttf", 24)
    except Exception:
        font = ImageFont.load_default()
    # measure
    tmp = Image.new("RGBA", (1, 1))
    tw, th = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=font)[2:]
    pad = 8
    img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 128))
    ImageDraw.Draw(img).text((pad, pad), text, fill=(255, 255, 255, 255),
                             font=font)
    img.save(output_path)
