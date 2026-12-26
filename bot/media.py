# -*- coding: utf-8 -*-
"""Генератор красивых мотивационных изображений (PNG) и вертикальных видео (MP4).

Всё рисуется процедурно через Pillow: градиенты, «звёздное небо», силуэты гор,
аккуратная типографика. Видео собирается покадрово и склеивается ffmpeg
(если недоступен — используется imageio-ffmpeg как fallback).
"""
import math
import os
import random
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import OUTPUT_DIR

W, H = 1080, 1350          # пост 4:5 — идеально для ленты/Telegram
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Стильные палитры: (верхний цвет, нижний цвет, акцент)
PALETTES = [
    ((12, 10, 38), (64, 22, 96), (255, 176, 59)),      # ночная фиолетовая
    ((2, 34, 56), (8, 90, 110), (255, 210, 92)),       # глубокий океан
    ((28, 12, 38), (148, 36, 63), (255, 196, 120)),    # закатная вуаль
    ((10, 12, 20), (26, 32, 58), (120, 200, 255)),     # полуночной синий
    ((34, 8, 24), (96, 20, 48), (255, 120, 90)),       # огонь углей
    ((6, 28, 22), (18, 72, 56), (230, 255, 160)),      # изумруд
    ((20, 6, 40), (70, 16, 120), (255, 120, 220)),     # неоновая орхидея
    ((16, 16, 20), (48, 48, 56), (255, 255, 255)),     # монохром-сталь
]


def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vertical_gradient(top, bottom, w=W, h=H, noise=0):
    grad = Image.new("RGB", (1, h))
    px = grad.load()
    for y in range(h):
        px[0, y] = _lerp(top, bottom, y / max(1, h - 1))
    img = grad.resize((w, h))
    if noise:
        rnd = random.Random(noise)
        overlay = Image.new("RGB", (w // 3, h // 3))
        d = ImageDraw.Draw(overlay)
        for _ in range(w * h // 900):
            c = rnd.randint(0, 25)
            d.point((rnd.randrange(w // 3), rnd.randrange(h // 3)), fill=(c, c, c))
        img = Image.blend(img, img.point(lambda v: min(255, v + 8)) , 0.0)
    return img


def _stars(img, seed, count=160):
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(count):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.62)
        r = rnd.uniform(0.6, 2.6)
        a = rnd.randint(60, 200)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    return img


def _mountains(img, seed, accent):
    """Силуэты гор у горизонта + светящееся солнце."""
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = W * 0.5, H * 0.60
    # солнце
    sun_r = 130
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for rr, aa in [(sun_r * 2.6, 26), (sun_r * 1.8, 46), (sun_r * 1.25, 80)]:
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(*accent, aa))
    gd.ellipse([cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r], fill=(*accent, 235))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img, "RGBA")
    # три слоя хребтов
    base_y = int(H * 0.66)
    for layer, (amp, col) in enumerate([(150, (0, 0, 0, 120)), (110, (0, 0, 0, 170)), (70, (0, 0, 0, 235))]):
        pts = [(0, H)]
        x = 0
        y = base_y + layer * 40
        while x <= W:
            step = rnd.randint(90, 220)
            y2 = max(base_y - amp + layer * 60, min(H - 40, y + rnd.randint(-amp, amp)))
            pts.append((x, y2))
            x += step
            y = y2
        pts.append((W, H))
        d.polygon(pts, fill=col)
    # линия горизонта
    d.rectangle([0, H - 2, W, H], fill=(0, 0, 0, 200))
    return img


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def _fit_font(draw, text, max_w, max_lines, start, minimum, path=FONT_BOLD):
    size = start
    while size > minimum:
        f = _font(path, size)
        if len(_wrap(draw, text, f, max_w)) <= max_lines:
            return f
        size -= 4
    return _font(path, minimum)


def make_quote_image(text: str, author: str = "", seed: int | None = None,
                     tag: str = "MOTIVO") -> str:
    """Создаёт стильный PNG с цитатой. Возвращает путь к файлу."""
    seed = seed if seed is not None else random.randrange(10 ** 9)
    rnd = random.Random(seed)
    top, bottom, accent = rnd.choice(PALETTES)

    img = _vertical_gradient(top, bottom, noise=seed)
    img = img.convert("RGBA")
    _stars(img, seed, count=rnd.randint(90, 220))
    _mountains(img, seed, accent)

    # лёгкая виньетка
    vig = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-W * 0.25, -H * 0.25, W * 1.25, H * 1.25], fill=70)
    vig = vig.filter(ImageFilter.GaussianBlur(220))
    black = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    img.paste(black, (0, 0), vig.point(lambda v: 255 - v))

    d = ImageDraw.Draw(img)
    margin = 110
    max_w = W - margin * 2

    f_small = _font(FONT_BOLD, 34)
    # верхний тег
    d.text((margin, 92), f"— {tag} —", font=f_small, fill=(*accent, 220))
    d.line([margin, 150, margin + 220, 150], fill=(*accent, 160), width=4)

    # кавычка-орнамент
    f_mark = _font(FONT_BOLD, 220)
    d.text((margin - 18, 170), "“", font=f_mark, fill=(255, 255, 255, 46))

    f_big = _fit_font(d, text, max_w, 7, 84, 44)
    lines = _wrap(d, text, f_big, max_w)
    lh = int(f_big.size * 1.28)
    block_h = lh * len(lines)
    y = int(H * 0.66 - block_h / 2)
    for ln in lines:
        # мягкая тень
        d.text((margin + 3, y + 4), ln, font=f_big, fill=(0, 0, 0, 140))
        d.text((margin, y), ln, font=f_big, fill=(255, 255, 255, 255))
        y += lh

    if author:
        f_auth = _font(FONT_REG, 46)
        aw = d.textlength(author, font=f_auth)
        ay = min(H - 170, y + 40)
        d.line([margin, ay + 26, margin + 70, ay + 26], fill=(*accent, 220), width=5)
        d.text((margin + 96, ay - 12), author, font=f_auth, fill=(*accent, 255))

    out = os.path.join(OUTPUT_DIR, f"quote_{seed}.png")
    img.convert("RGB").save(out, "PNG", optimize=True)
    return out


# ------------------------------------------------------------------ video ---
def _has_ffmpeg():
    return shutil.which("ffmpeg") is not None or _imageio_ffmpeg_path() is not None


def _imageio_ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _video_frame(palette_idx: int, phase: float, text: str, author: str,
                 w=720, h=1280, fps_frame=0) -> Image.Image:
    """Один кадр анимированного motivational-видео."""
    top, bottom, accent = PALETTES[palette_idx % len(PALETTES)]
    # дышащий градиент: цвета слегка смещаются по фазе
    shift = 0.5 + 0.5 * math.sin(phase * 2 * math.pi)
    top2 = _lerp(top, bottom, 0.25 * shift)
    bot2 = _lerp(bottom, top, 0.18 * shift)

    img = Image.new("RGB", (w, h))
    g = _vertical_gradient(top2, bot2, w, h)
    img.paste(g, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    rnd = random.Random(palette_idx * 1000)

    # звёзды мерцают
    for _ in range(110):
        x = rnd.uniform(0, w)
        y = rnd.uniform(0, h * 0.55)
        tw = 0.5 + 0.5 * math.sin(phase * 6 * math.pi + x * 0.05)
        r = rnd.uniform(0.8, 2.4)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, int(40 + 170 * tw)))

    # восходящее солнце
    cx, cy = w / 2, h * (0.62 - 0.05 * shift)
    sr = 90 + 18 * shift
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for rr, aa in [(sr * 2.4, 30), (sr * 1.6, 60), (sr * 1.1, 100)]:
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(*accent, aa))
    gd.ellipse([cx - sr, cy - sr, cx + sr, cy + sr], fill=(*accent, 240))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    img.paste(glow, (0, 0), glow)

    d = ImageDraw.Draw(img, "RGBA")
    # силуэт гор
    mnt = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    md = ImageDraw.Draw(mnt)
    rnd2 = random.Random(palette_idx + 7)
    for layer, alpha in [(0, 110), (1, 170), (2, 235)]:
        pts = [(0, h)]
        x = 0
        y = h * 0.66 + layer * 26
        while x <= w:
            step = rnd2.randint(60, 160)
            y = max(h * 0.55 + layer * 30, min(h - 20, y + rnd2.randint(-90, 90)))
            pts.append((x, y))
            x += step
        pts.append((w, h))
        md.polygon(pts, fill=(0, 0, 0, alpha))
    img.paste(mnt, (0, 0), mnt)
    d = ImageDraw.Draw(img, "RGBA")

    # текст: появляется по буквам
    margin = 70
    f_big = _fit_font(d, text, w - margin * 2, 6, 64, 30)
    lines = _wrap(d, text, f_big, w - margin * 2)
    lh = int(f_big.size * 1.3)
    total_chars = sum(len(l) for l in lines)
    shown = int(total_chars * min(1.0, phase * 2.2))
    y = int(h * 0.30 - lh * len(lines) / 2)
    for ln in lines:
        take = ln[:max(0, shown)]
        shown -= len(ln)
        if take:
            d.text((margin + 2, y + 3), take, font=f_big, fill=(0, 0, 0, 150))
            d.text((margin, y), take, font=f_big, fill=(255, 255, 255, 255))
        y += lh

    if phase > 0.55 and author:
        fa = _font(FONT_REG, 34)
        aa = int(min(1.0, (phase - 0.55) / 0.2) * 255)
        d.text((margin, y + 18), "— " + author, font=fa, fill=(*accent, aa))

    # нижняя плашка бренда
    fb = _font(FONT_BOLD, 26)
    d.rectangle([0, h - 64, w, h], fill=(0, 0, 0, 120))
    brand = "MOTIVO • СИЛА ПРИВЫЧЕК"
    bw = d.textlength(brand, font=fb)
    d.text(((w - bw) / 2, h - 50), brand, font=fb, fill=(*accent, 255))
    return img


def make_motivation_video(text: str, author: str = "", seed: int | None = None,
                          duration: float = 6.0, fps: int = 24) -> str | None:
    """Рендерит вертикальное MP4-видео с анимацией. None, если нет энкодера."""
    ff = shutil.which("ffmpeg") or _imageio_ffmpeg_path()
    if not ff:
        return None
    seed = seed if seed is not None else random.randrange(10 ** 9)
    palette = seed % len(PALETTES)
    frames_n = int(duration * fps)
    tmp = tempfile.mkdtemp(prefix="motivo_vid_")
    try:
        for i in range(frames_n):
            phase = i / max(1, frames_n - 1)
            fr = _video_frame(palette, phase, text, author)
            fr.save(os.path.join(tmp, f"f_{i:04d}.png"))
        out = os.path.join(OUTPUT_DIR, f"video_{seed}.mp4")
        cmd = [ff, "-y", "-framerate", str(fps), "-i", os.path.join(tmp, "f_%04d.png"),
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "veryfast",
               "-movflags", "+faststart", out]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        if r.returncode != 0 or not os.path.exists(out):
            return None
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
