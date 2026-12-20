"""Promo package builder reused from round14 build_promo21.py.

Outputs (no API keys needed):
  pins/<n>.jpg or pins/<id>.jpg   Pinterest pin images (1100x770 JPG)
  pins_plan.json / pins_plan.csv  title / description / link per pin
  x_collage.jpg                   5x2 collage (2304x842 for 10 models)
  x_post_text.txt / x_post.json   weighted-280 X post text + image metadata
  x_batch.csv                     one-row CSV for batch posting
Official API publishing is available only when credentials are provided and the
caller explicitly opts in (publish_pinterest / publish_x below).
"""
import base64
import csv
import hashlib
import hmac
import json
import math
import os
import random
import re
import string
import time
import urllib.parse
import urllib.request
import uuid
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

from . import config
from .loader import write_json
from .meta import BASE_TAGS, clamp_text, clean_body

STUDIO_URL = config.DEFAULT_BLOG + "/p/3d-studio.html?m=1"
X_HASHTAGS = "#3D에셋 #GLB #Blender #Free3DModel #3DFreeland"


def pick_font(size, cfg=None):
    candidates = []
    if cfg and cfg.get("font"):
        candidates.append(cfg["font"])
    candidates += config.FONT_CANDIDATES
    for p in candidates:
        if p and os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def x_weight(text):
    """X (Twitter) weighted length: URLs count 23, CJK/full-width chars count 2."""
    t2 = re.sub(r"https?://\S+", lambda m: "x" * 23, text)
    return sum(2 if ord(ch) > 0x1100 else 1 for ch in t2)


def _first_desc(rec, cfg):
    aid = rec["id"]
    over = (cfg.get("first") or {}).get(aid)
    if over:
        return over
    body = clean_body(rec["description"].get("ko") or "")
    m = re.search(r"[.!?]\s", body)
    if m and m.start() > 20:
        body = body[: m.start() + 1]
    body = body.replace("입니다.", "").strip()
    return clamp_text(body, 120)


def _pin_title(rec, en_short):
    return "%s (%s) — 무료 3D 에셋 (3DFreeland)" % (rec["name"]["ko"], en_short)


def build_pin_plan(records, pin_images, cfg=None, site=None):
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    plan = []
    for n, rec in enumerate(records, 1):
        aid = rec["id"]
        ko, en = rec["name"]["ko"], rec["name"]["en"]
        en_short = cfg.get("short_en", {}).get(aid) or (en if len(en) <= 38 else clamp_text(en, 38))
        title = _pin_title(rec, en_short)
        if len(title) > 100:
            en_short = clamp_text(en_short, max(8, len(en_short) - (len(title) - 100)))
            title = _pin_title(rec, en_short)
        dm = (rec.get("specs", {}).get("dimensions_m") or {})
        w = int(round((dm.get("x") or 0) * 1000))
        h = int(round((dm.get("y") or 0) * 1000))
        d = int(round((dm.get("z") or 0) * 1000))
        tri = rec.get("specs", {}).get("triangles") or 0
        tags = (cfg.get("hashtag") or {}).get(aid)
        if not tags:
            tags = ["#%s" % rec["category"]["ko"].replace(" ", ""),
                    "#" + re.sub(r"[^A-Za-z0-9]", "", en_short)[:24]]
        desc = ("%s · %d x %d x %d mm · %s (삼각형 %s개)\n"
                "Free 3D model \"%s\" · CC BY 4.0 free download (GLB·ZIP) | 무료 웹 3D 제작실: %s\n\n"
                "%s %s" % (_first_desc(rec, cfg), w, h, d, rec["category"]["ko"], format(tri, ","),
                           en, STUDIO_URL, BASE_TAGS, " ".join(tags)))
        if len(desc) > 500:
            head, _sep, _tail = desc.partition("\n\n")
            desc = clamp_text(head, 500 - len(BASE_TAGS) - len(" ".join(tags)) - 4) + "\n\n" + BASE_TAGS + " " + " ".join(tags)
            if len(desc) > 500:
                desc = desc[:499] + "…"
        img = pin_images.get(aid)
        plan.append({
            "n": n, "id": aid, "name": ko, "en": en, "en_short": en_short,
            "category": rec["category"]["ko"], "triangles": tri,
            "image": img or "", "image_size": [1100, 770] if img else None,
            "title": title, "title_len": len(title), "title_ok": len(title) <= 100,
            "desc": desc, "desc_len": len(desc), "desc_ok": len(desc) <= 500,
            "link": "%s/model/%s" % (site, aid), "hashtags": tags,
        })
    return plan


def build_collage(records, pin_images, out_path, cfg=None, site=None):
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    n = len(records)
    cols = 5
    rows = max(1, int(math.ceil(n / float(cols))))
    W = 2304
    H = 126 + rows * 346 + 24
    canvas = Image.new("RGB", (W, H), (13, 13, 13))
    draw = ImageDraw.Draw(canvas)
    f_title = pick_font(45, cfg)
    f_sub = pick_font(22, cfg)
    f_cap = pick_font(27, cfg)
    draw.text((24, 18), "3DFreeland — NEW Free 3D Assets ×%d" % n, font=f_title, fill=(255, 255, 255), stroke_width=1, stroke_fill=(255, 255, 255))
    host = urlparse(site).netloc or site
    draw.text((25, 82), "%d new CC BY 4.0 models · GLB/ZIP free download · %s" % (n, host), font=f_sub, fill=(166, 166, 166))

    def fit_caption(text, maxw=426):
        tokens = text.split(" ")
        out = []
        for t in tokens:
            cand = " ".join(out + [t])
            if f_cap.getlength(cand) <= maxw:
                out.append(t)
            else:
                break
        if not out:
            s = text
            while len(s) > 1 and f_cap.getlength(s) > maxw:
                s = s[:-1]
            return s.rstrip()
        return " ".join(out)

    captions = cfg.get("captions") or {}
    placed = 0
    for idx, rec in enumerate(records):
        aid = rec["id"]
        r = idx // cols
        c = idx % cols
        x = 24 + 454 * c
        y = 126 + 346 * r
        src = pin_images.get(aid)
        if src and os.path.isfile(src):
            im = Image.open(src).convert("RGB").resize((440, 308), Image.LANCZOS)
            canvas.paste(im, (x, y))
            placed += 1
        else:
            draw.rectangle((x, y, x + 440, y + 308), fill=(32, 32, 36))
            draw.text((x + 16, y + 140), "no preview", font=f_cap, fill=(140, 140, 140))
        cap_text = captions.get(aid) or cfg.get("short_ko", {}).get(aid) or rec["name"]["ko"]
        cap = fit_caption(cap_text)
        draw.text((x + 2, y + 314), cap, font=f_cap, fill=(247, 247, 247))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    canvas.save(out_path, "JPEG", quality=90)
    return {"path": out_path, "size": [W, H], "placed": placed}


def build_x_text(records, cfg=None, site=None):
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    n = len(records)
    hashtags = cfg.get("x_hashtags") or X_HASHTAGS
    short = cfg.get("short_ko") or {}
    items = cfg.get("x_summary") or "·".join(short.get(r["id"]) or re.sub(r"\([^()]*\)", "", r["name"]["ko"]).strip() for r in records)

    def compose(item_text):
        return ("3DFreeland 신작 무료 3D 에셋 %d종 공개! %s\n\nCC BY 4.0 무료 다운로드\n%s\n%s"
                % (n, item_text, site, hashtags))

    text = compose(items)
    while x_weight(text) > 280 and "·" in items:
        items = "·".join(items.split("·")[:-1])
        text = compose(items)
    if x_weight(text) > 280:
        text = clamp_text(compose(items), 260)
    return {"text": text, "weighted": x_weight(text), "chars": len(text), "limit": 280, "within_limit": x_weight(text) <= 280}


def build_promo_package(records, promo_images, cfg=None, site=None, out_dir=None, now=None):
    """promo_images: {id: pin_jpg_path} (1100x770 JPG)."""
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    out_dir = out_dir or "."
    os.makedirs(out_dir, exist_ok=True)
    pin_dir = os.path.join(out_dir, "pins")
    os.makedirs(pin_dir, exist_ok=True)
    pin_images = {}
    for n, rec in enumerate(records, 1):
        src = promo_images.get(rec["id"])
        if src and os.path.isfile(src):
            dst = os.path.join(pin_dir, "%02d_%s.jpg" % (n, rec["id"]))
            if os.path.abspath(src) != os.path.abspath(dst):
                with open(src, "rb") as fi, open(dst, "wb") as fo:
                    fo.write(fi.read())
            pin_images[rec["id"]] = dst
    plan = build_pin_plan(records, pin_images, cfg=cfg, site=site)
    collage = build_collage(records, pin_images, os.path.join(out_dir, "x_collage.jpg"), cfg=cfg, site=site)
    x = build_x_text(records, cfg=cfg, site=site)
    x.update({"image": "x_collage.jpg", "collage_size": collage["size"]})

    write_json(os.path.join(out_dir, "pins_plan.json"), plan)
    with open(os.path.join(out_dir, "pins_plan.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["n", "id", "name", "en_short", "category", "title", "desc", "link", "image", "hashtags"])
        w.writeheader()
        for it in plan:
            w.writerow({"n": it["n"], "id": it["id"], "name": it["name"], "en_short": it["en_short"], "category": it["category"],
                        "title": it["title"], "desc": it["desc"], "link": it["link"], "image": it["image"],
                        "hashtags": " ".join(it["hashtags"])})
    with open(os.path.join(out_dir, "x_post_text.txt"), "w", encoding="utf-8") as f:
        f.write(x["text"])
    write_json(os.path.join(out_dir, "x_post.json"), {"text": x["text"], "weighted": x["weighted"], "chars": x["chars"],
                                                       "images": 1, "image": "x_collage.jpg", "collage_size": collage["size"],
                                                       "hashtags": cfg.get("x_hashtags") or X_HASHTAGS, "title_hint": cfg.get("title_ko", "")[:100]})
    with open(os.path.join(out_dir, "x_batch.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["text", "image", "image_width", "image_height", "weighted", "chars"])
        w.writerow([x["text"], "x_collage.jpg", collage["size"][0], collage["size"][1], x["weighted"], x["chars"]])
    summary = {
        "generated_at": now or "",
        "count": len(records),
        "pin_images": len(pin_images),
        "pins": {"plan_json": "pins_plan.json", "plan_csv": "pins_plan.csv",
                 "titles_ok": all(p["title_ok"] for p in plan), "descs_ok": all(p["desc_ok"] for p in plan),
                 "max_title_len": max([p["title_len"] for p in plan] or [0]),
                 "max_desc_len": max([p["desc_len"] for p in plan] or [0])},
        "collage": {"file": "x_collage.jpg", "size": collage["size"], "placed": collage["placed"]},
        "x": {"file": "x_post.json", "text_file": "x_post_text.txt", "weighted": x["weighted"], "chars": x["chars"], "within_limit": x["within_limit"]},
        "publish": "batch_files_only (official API posting requires credentials + explicit --publish flag)",
    }
    write_json(os.path.join(out_dir, "promo_summary.json"), summary)
    return {"plan": plan, "collage": collage, "x": x, "summary": summary, "dir": out_dir}


# ------------------------------------------------------- official API posting
def publish_pinterest(plan, access_token, board_id, timeout=60):
    """Pinterest API v5 create-pin (image_base64). Caller opts in explicitly."""
    results = []
    for item in plan:
        with open(item["image"], "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        payload = {
            "board_id": board_id,
            "title": item["title"][:100],
            "description": item["desc"][:500],
            "link": item["link"],
            "media_source": {"source_type": "image_base64", "content_type": "image/jpeg", "data": b64},
        }
        req = urllib.request.Request("https://api.pinterest.com/v5/pins",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + access_token,
                                              "Content-Type": "application/json",
                                              "User-Agent": "3DFreeland-Toolkit/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                results.append({"id": item["id"], "ok": True, "response": json.loads(r.read().decode("utf-8"))})
        except Exception as exc:
            results.append({"id": item["id"], "ok": False, "error": str(exc)})
    return results


def _oauth1_header(method, url, creds, params=None):
    oauth = {
        "oauth_consumer_key": creds["api_key"],
        "oauth_nonce": uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": creds["access_token"],
        "oauth_version": "1.0",
    }
    all_params = dict(params or {})
    all_params.update(oauth)
    enc = lambda s: urllib.parse.quote(str(s), safe="~")
    param_str = "&".join("%s=%s" % (enc(k), enc(v)) for k, v in sorted(all_params.items()))
    base = "&".join([method.upper(), enc(url), enc(param_str)])
    key = "%s&%s" % (enc(creds["api_secret"]), enc(creds["access_secret"]))
    sig = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    oauth["oauth_signature"] = sig
    return "OAuth " + ", ".join('%s="%s"' % (enc(k), enc(v)) for k, v in sorted(oauth.items()))


def publish_x(text, image_path, creds, timeout=90):
    """X API v2 tweet with v1.1 media upload (OAuth 1.0a). Caller opts in explicitly."""
    boundary = "----3dfreeland" + uuid.uuid4().hex
    with open(image_path, "rb") as f:
        img = f.read()
    body = b""
    body += ("--%s\r\nContent-Disposition: form-data; name=\"media\"; filename=\"collage.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n" % boundary).encode() + img + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()
    upload_url = "https://upload.twitter.com/1.1/media/upload.json"
    req = urllib.request.Request(upload_url, data=body, method="POST", headers={
        "Authorization": _oauth1_header("POST", upload_url, creds),
        "Content-Type": "multipart/form-data; boundary=" + boundary,
        "User-Agent": "3DFreeland-Toolkit/1.0",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        media = json.loads(r.read().decode("utf-8"))
    tweet_url = "https://api.twitter.com/2/tweets"
    payload = {"text": text, "media": {"media_ids": [str(media["media_id_string"])]}}
    req2 = urllib.request.Request(tweet_url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": _oauth1_header("POST", tweet_url, creds),
        "Content-Type": "application/json",
        "User-Agent": "3DFreeland-Toolkit/1.0",
    })
    with urllib.request.urlopen(req2, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))
