"""K$ media: image(), video(), slideshow(), caption(), view().

Real mode uses your own API keys:
  image  -> OpenAI (OPENAI_API_KEY), else Replicate (REPLICATE_API_TOKEN)
  video  -> Replicate (REPLICATE_API_TOKEN)
Demo mode (no keys, or demo(true)) makes local placeholder files for free.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zlib

from . import config
from .errors import KError

SIZES = {
    "square": (1024, 1024),
    "wide": (1536, 1024),
    "tall": (1024, 1536),
}
VIDEO_SIZES = {"wide": (1280, 720), "tall": (720, 1280), "square": (1024, 1024)}


# ---------- small helpers ----------
def slug(text, n=32):
    s = re.sub(r"[^A-Za-z0-9]+", "-", text.lower()).strip("-")[:n]
    return s or "kd"


def out_path(prompt, ext, out=None):
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        return out
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = os.path.join(config.out_dir(), f"{slug(prompt)}-{stamp}")
    path, i = base + ext, 2
    while os.path.exists(path):
        path, i = f"{base}-{i}{ext}", i + 1
    return path


def http_json(method, url, headers, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in headers.items():
        req.add_header(k, v)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:400]
        raise KError(f"API error {e.code} from {url.split('/')[2]}: {detail}")
    except urllib.error.URLError as e:
        raise KError(f"Network error: {e.reason}")


def download(url, path):
    try:
        with urllib.request.urlopen(url, timeout=300) as r, open(path, "wb") as f:
            shutil.copyfileobj(r, f)
    except urllib.error.URLError as e:
        raise KError(f"Download failed: {e}")
    return path


def have_ffmpeg():
    return shutil.which("ffmpeg") is not None


def status(msg):
    sys.stderr.write(f"\033[2m  … {msg}\033[0m\n" if sys.stderr.isatty() else f"  ... {msg}\n")
    sys.stderr.flush()


# ---------- demo image (free, local) ----------
def _colors(prompt):
    h = hashlib.sha256(prompt.encode()).digest()
    return (h[0], h[1], h[2]), (h[3], h[4], h[5])


def _shape_text(text):
    """Arabic needs reshaping to look right; use the helpers if they are installed."""
    if not re.search(r"[\u0600-\u06FF]", text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except ImportError:
        return None


def demo_image(prompt, w, h, path, label="K$ DEMO IMAGE"):
    c1, c2 = _colors(prompt)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        _png_gradient(w, h, c1, c2, path)
        return path
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        row = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
        for x in range(w):
            px[x, y] = row
    d = ImageDraw.Draw(img)

    def font(size):
        for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    big, small = font(max(24, w // 12)), font(max(16, w // 34))
    d.rounded_rectangle([w * 0.06, h * 0.36, w * 0.94, h * 0.70], radius=28, fill=(0, 0, 0))
    d.text((w / 2, h * 0.45), "K$", fill=(255, 196, 0), font=big, anchor="mm")
    shown = _shape_text(prompt)
    if shown:
        words, lines, cur = shown.split(), [], ""
        for word in words:
            if len(cur) + len(word) > 38:
                lines.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        lines.append(cur)
        for i, ln in enumerate(lines[:3]):
            d.text((w / 2, h * 0.55 + i * (w // 30)), ln, fill=(255, 255, 255), font=small, anchor="mm")
    d.text((w / 2, h * 0.92), label, fill=(255, 255, 255), font=small, anchor="mm")
    img.save(path)
    return path


def _png_gradient(w, h, c1, c2, path):
    """Pure-Python PNG writer, used when Pillow isn't installed."""
    raw = bytearray()
    for y in range(h):
        t = y / max(1, h - 1)
        row = bytes(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
        raw += b"\x00" + row * w

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------- providers ----------
def _openai_image(prompt, size, path):
    model = os.environ.get("KD_IMAGE_MODEL", "gpt-image-1")
    status(f"OpenAI ({model}) is drawing...")
    res = http_json("POST", "https://api.openai.com/v1/images/generations",
                    {"Authorization": f"Bearer {config.key('OPENAI_API_KEY')}"},
                    {"model": model, "prompt": prompt, "size": f"{size[0]}x{size[1]}", "n": 1}, timeout=300)
    item = res["data"][0]
    if item.get("b64_json"):
        with open(path, "wb") as f:
            f.write(base64.b64decode(item["b64_json"]))
    elif item.get("url"):
        download(item["url"], path)
    else:
        raise KError("OpenAI returned no image")
    return path


def _replicate_run(model, inputs, what):
    token = config.key("REPLICATE_API_TOKEN")
    headers = {"Authorization": f"Bearer {token}", "Prefer": "wait=60"}
    status(f"Replicate ({model}) is making your {what}...")
    pred = http_json("POST", f"https://api.replicate.com/v1/models/{model}/predictions", headers, {"input": inputs})
    waited = 0
    while pred.get("status") not in ("succeeded", "failed", "canceled"):
        time.sleep(3)
        waited += 3
        if waited % 30 == 0:
            status(f"still working ({waited}s)...")
        if waited > 900:
            raise KError("Replicate took more than 15 minutes; check your dashboard")
        pred = http_json("GET", pred["urls"]["get"], {"Authorization": f"Bearer {token}"})
    if pred["status"] != "succeeded":
        raise KError(f"Replicate {pred['status']}: {pred.get('error')}")
    out = pred.get("output")
    if isinstance(out, list):
        out = out[0] if out else None
    if not out:
        raise KError("Replicate returned no file")
    return out


def _ratio(size):
    w, h = size
    if w == h:
        return "1:1"
    return "16:9" if w > h else "9:16"


# ---------- built-ins ----------
def builtins(interp):
    from .interp import display

    def mode_for(*key_names):
        if config.demo_forced():
            return None
        for k in key_names:
            if config.key(k):
                return k
        return None

    def b_image(args, kw, line):
        if not args:
            raise KError('image() needs a prompt, e.g. image("a cat on the moon")')
        prompt = display(args[0])
        size_arg = kw.get("size", "square")
        if isinstance(size_arg, str) and size_arg in SIZES:
            size = SIZES[size_arg]
        else:
            try:
                size = tuple(int(x) for x in str(size_arg).lower().split("x"))
            except ValueError:
                raise KError("size must be 'square', 'wide', 'tall' or like '1024x1024'")
        path = out_path(prompt, ".png", kw.get("out"))
        provider = mode_for("OPENAI_API_KEY", "REPLICATE_API_TOKEN")
        if provider == "OPENAI_API_KEY":
            _openai_image(prompt, size, path)
        elif provider == "REPLICATE_API_TOKEN":
            model = os.environ.get("KD_IMAGE_MODEL_REPLICATE", "black-forest-labs/flux-schnell")
            url = _replicate_run(model, {"prompt": prompt, "aspect_ratio": _ratio(size), "output_format": "png"}, "image")
            download(url, path)
        else:
            demo_image(prompt, size[0] // 2, size[1] // 2, path)
        return path

    def b_video(args, kw, line):
        if not args:
            raise KError('video() needs a prompt, e.g. video("waves at sunset")')
        prompt = display(args[0])
        seconds = float(kw.get("seconds", 5))
        size_name = kw.get("size", "wide")
        path = out_path(prompt, ".mp4", kw.get("out"))
        if mode_for("REPLICATE_API_TOKEN"):
            model = os.environ.get("KD_VIDEO_MODEL", "minimax/video-01")
            inputs = {"prompt": prompt}
            start = kw.get("image")
            if start:
                inputs["first_frame_image"] = _as_data_uri(start)
            url = _replicate_run(model, inputs, "video")
            download(url, path)
            return path
        # demo: slow zoom on a demo picture
        if not have_ffmpeg():
            raise KError("Demo video needs ffmpeg installed (https://ffmpeg.org). Images work without it.")
        w, h = VIDEO_SIZES.get(size_name, (1280, 720))
        start = kw.get("image")
        if start:
            pic = start
        else:
            pic = out_path(prompt, ".frame.png")
            demo_image(prompt, w, h, pic, label="K$ DEMO VIDEO")
        _zoom_video(pic, path, w, h, seconds)
        if not start:
            os.remove(pic)
        return path

    def b_slideshow(args, kw, line):
        images = args[0] if args else kw.get("images")
        if not images or not isinstance(images, list):
            raise KError("slideshow() needs a list of image files")
        if not have_ffmpeg():
            raise KError("slideshow() needs ffmpeg installed (https://ffmpeg.org)")
        each = float(kw.get("seconds", 2))
        size_name = kw.get("size", "wide")
        w, h = VIDEO_SIZES.get(size_name, (1280, 720))
        path = out_path("slideshow", ".mp4", kw.get("out"))
        parts = []
        for i, img in enumerate(images):
            if not os.path.exists(img):
                raise KError(f"Image not found: {img}")
            part = path + f".part{i}.mp4"
            _zoom_video(img, part, w, h, each)
            parts.append(part)
        listfile = path + ".list.txt"
        with open(listfile, "w") as f:
            for p in parts:
                f.write(f"file '{os.path.abspath(p)}'\n")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listfile]
        music = kw.get("music")
        if music:
            cmd += ["-i", music, "-shortest", "-c:a", "aac"]
        cmd += ["-c:v", "copy", path]
        _ffmpeg(cmd)
        for p in parts + [listfile]:
            os.remove(p)
        return path

    def b_caption(args, kw, line):
        if len(args) < 2:
            raise KError('caption(image, "text") needs a picture and some text')
        src, text = args[0], display(args[1])
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            raise KError("caption() needs Pillow: pip install pillow")
        img = Image.open(src).convert("RGB")
        w, h = img.size
        d = ImageDraw.Draw(img)
        try:
            f = ImageFont.truetype("DejaVuSans-Bold.ttf", max(18, w // 22))
        except OSError:
            try:
                f = ImageFont.load_default(size=max(18, w // 22))
            except TypeError:
                f = ImageFont.load_default()
        shown = _shape_text(text) or text
        d.rectangle([0, h * 0.84, w, h], fill=(0, 0, 0))
        d.text((w / 2, h * 0.92), shown, fill=(255, 255, 255), font=f, anchor="mm")
        path = kw.get("out") or os.path.splitext(src)[0] + "-caption.png"
        img.save(path)
        return path

    def b_view(args, kw, line):
        path = args[0]
        if not os.path.exists(path):
            raise KError(f"File not found: {path}")
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return path

    def b_demo(args, kw, line):
        if args:
            config.set_demo(bool(args[0]))
        return config.demo_forced()

    def b_keys(args, kw, line):
        interp.write("API keys (set them in a .env file next to your code):")
        for k, what in config.KEYS:
            ok = config.key(k) is not None
            interp.write(f"  {'✔' if ok else '✘'} {k:<20} {what}")
        try:
            import anthropic  # noqa: F401
            sdk = "installed"
        except ImportError:
            sdk = "not installed (pip install anthropic)"
        interp.write(f"  anthropic SDK: {sdk}")
        interp.write(f"  ffmpeg: {'found' if have_ffmpeg() else 'not found (needed for videos)'}")
        interp.write(f"  demo mode: {'ON (forced)' if config.demo_forced() else 'auto (on when a key is missing)'}")

    return [
        ("image", b_image, 'image(prompt, size="square|wide|tall", out=path) - make a picture, returns its file path'),
        ("video", b_video, 'video(prompt, seconds=5, size="wide|tall|square", image=start_picture, out=path) - make a video'),
        ("slideshow", b_slideshow, 'slideshow([pictures], seconds=2, music=file, out=path) - turn pictures into a video (free, uses ffmpeg)'),
        ("caption", b_caption, 'caption(picture, "text", out=path) - write text on a picture (free)'),
        ("view", b_view, "view(path) - open a file with your computer's viewer"),
        ("demo", b_demo, "demo(true/false) - force demo mode on or off; demo() tells you the current state"),
        ("keys", b_keys, "keys() - show which API keys K$ can see"),
    ]


def _as_data_uri(path):
    if path.startswith("http"):
        return path
    with open(path, "rb") as f:
        b = base64.b64encode(f.read()).decode()
    ext = os.path.splitext(path)[1].lstrip(".").lower() or "png"
    return f"data:image/{'jpeg' if ext == 'jpg' else ext};base64,{b}"


def _ffmpeg(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise KError("ffmpeg failed: " + r.stderr.strip()[-300:])


def _zoom_video(pic, path, w, h, seconds, fps=25):
    frames = max(1, int(seconds * fps))
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='min(zoom+0.0012,1.25)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}")
    _ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-i", pic, "-vf", vf, "-frames:v", str(frames),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", path])
