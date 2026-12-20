"""Thumbnail, poster, Pinterest image creation from preview renders (WebP/PNG/JPG)."""
import os

from PIL import Image

from .loader import resolve_preview_path


def _to_rgb(im):
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (18, 18, 20))
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB")


def center_crop_resize(im, size):
    tw, th = size
    w, h = im.size
    scale = max(tw / float(w), th / float(h))
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im2 = im.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return im2.crop((left, top, left + tw, top + th))


def letterbox_resize(im, size, bg=(13, 13, 13)):
    tw, th = size
    w, h = im.size
    scale = min(tw / float(w), th / float(h))
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im2 = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGB", (tw, th), bg)
    canvas.paste(im2, ((tw - nw) // 2, (th - nh) // 2))
    return canvas


def save_jpeg(im, dst, max_kb=None, q=92):
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    quality = q
    while True:
        im.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
        if not max_kb or os.path.getsize(dst) / 1024.0 <= max_kb or quality <= 60:
            break
        quality -= 3
    return os.path.getsize(dst)


def save_webp(im, dst, size, max_kb=190, min_kb=58, q=94):
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    im2 = im if im.size == size else im.resize(size, Image.LANCZOS)
    kb, quality = 0, q
    for quality in range(q, 59, -2):
        im2.save(dst, "WEBP", quality=quality, method=6)
        kb = os.path.getsize(dst) / 1024.0
        if kb <= max_kb:
            break
    if kb < min_kb:
        for quality in range(q + 1, 101):
            im2.save(dst, "WEBP", quality=quality, method=6)
            kb = os.path.getsize(dst) / 1024.0
            if kb >= min_kb:
                break
    return kb


def build_thumbnails(records, previews_dir, out_dir, cache_dir=None, allow_download=True):
    """Create per-asset thumb (440x308), poster (640x640) and Pinterest JPG (1100x770).

    Returns {asset_id: {"preview_src", "thumb", "poster", "pin_jpg", "pin_size"}}.
    Missing previews are recorded as None (never fatal).
    """
    result = {}
    for rec in records:
        aid = rec["id"]
        src = resolve_preview_path(rec, previews_dir=previews_dir, cache_dir=cache_dir, allow_download=allow_download)
        item = {"preview_src": src, "thumb": None, "poster": None, "pin_jpg": None, "pin_size": None}
        if src and os.path.isfile(src):
            try:
                im = _to_rgb(Image.open(src))
                thumb = center_crop_resize(im, (440, 308))
                item["thumb"] = os.path.join(out_dir, "thumbs", aid + "_thumb.jpg")
                save_jpeg(thumb, item["thumb"], max_kb=90, q=92)
                poster = center_crop_resize(im, (640, 640))
                item["poster"] = os.path.join(out_dir, "posters", aid + "_poster.jpg")
                save_jpeg(poster, item["poster"], max_kb=180, q=92)
                pin = letterbox_resize(im, (1100, 770))
                item["pin_jpg"] = os.path.join(out_dir, "pins", "%s.jpg" % aid)
                save_jpeg(pin, item["pin_jpg"], max_kb=400, q=92)
                item["pin_size"] = [1100, 770]
            except Exception as exc:  # broken image should not stop the pipeline
                item["error"] = str(exc)
        result[aid] = item
    return result
