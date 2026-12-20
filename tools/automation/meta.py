"""Bilingual metadata, SEO, JSON-LD (3DModel + ItemList + FAQPage) and FAQ builders."""
import datetime
import html
import json
import os
import re

from . import config
from .loader import write_json

BASE_TAGS = "#3D에셋 #무료3D모델 #블렌더 #GLB #3DFreeland"


def ascii_punct(s):
    """Normalise punctuation for JSON-LD strings (same policy as round14 build_post.py)."""
    if s is None:
        return ""
    s = str(s)
    s = s.replace("·", " - ").replace("—", " - ").replace("–", " - ")
    s = s.replace("×", "x").replace("°", "").replace("→", "->").replace("∼", "~").replace("ㆍ", " ")
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def esc_text(s):
    return html.escape(s or "", quote=False)


def esc_attr(s):
    return html.escape(s or "", quote=True)


def clamp_text(s, limit):
    s = re.sub(r"\s+", " ", s or "").strip()
    if len(s) <= limit:
        return s
    cut = s[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,.;:·-") + "…"


def clean_body(desc):
    d = (desc or "").strip()
    marker = "— Free 3D Model · Free 3D Asset. "
    if marker in d:
        d = d.split(marker, 1)[1]
    if " 크기 " in d:
        d = d.split(" 크기 ", 1)[0]
    return d.strip()


def dims_str(schema_or_rec):
    if "specs" in schema_or_rec and isinstance(schema_or_rec["specs"].get("dimensions_m"), dict):
        dm = schema_or_rec["specs"]["dimensions_m"]
        if dm:
            return "%.3f x %.3f x %.3f" % (dm["x"], dm["y"], dm["z"])
    sp = schema_or_rec.get("specs", {})
    dm = sp.get("dimensions_m") or {}
    if dm:
        return "%.3f x %.3f x %.3f" % (dm.get("x", 0), dm.get("y", 0), dm.get("z", 0))
    mm = sp.get("dimensions_mm") or [0, 0, 0]
    return "%.3f x %.3f x %.3f" % (mm[0] / 1000.0, mm[1] / 1000.0, mm[2] / 1000.0)


def _dims_mm(dm):
    return (int(round((dm or {}).get("x", 0) * 1000)), int(round((dm or {}).get("y", 0) * 1000)), int(round((dm or {}).get("z", 0) * 1000)))


def poster_url_for(rec, site, raw):
    if rec.get("preview_image_url"):
        return rec["preview_image_url"]
    previews = (rec.get("catalog_raw") or {}).get("previews") or []
    if previews:
        return raw.rstrip("/") + "/" + previews[0].lstrip("/")
    return ""


def canonical_url(site, aid):
    return site.rstrip("/") + "/model/" + aid


def english_url(site, aid):
    return site.rstrip("/") + "/en/model/" + aid


# ------------------------------------------------------------------ per asset
def build_asset_seo(rec, schema, site=None, blog=None, raw=None):
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    raw = (raw or config.DEFAULT_RAW).rstrip("/")
    aid = rec["id"]
    ko = rec["name"]["ko"]
    en = rec["name"]["en"]
    dm = (schema.get("specs") or {}).get("dimensions_m") or {}
    dims = dims_str(schema)
    tri = (schema.get("specs", {}).get("polygons") or {}).get("triangles") or 0
    cat = rec["category"]
    lic = rec["license"].get("id") or config.LICENSE_ID
    title_ko = clamp_text("%s (%s) 무료 3D 모델 — CC BY 4.0 | 3DFreeland" % (ko, en), 80)
    description_ko = clamp_text(
        "%s 무료 3D 모델. %s m · 삼각형 %s개 · 2K PBR. GLB·BLEND·FBX·OBJ·STL 다운로드, %s 상업 이용 가능."
        % (ko, dims, format(tri, ","), lic), 160)
    title_en = clamp_text("%s — Free 3D Model (CC BY 4.0) | 3DFreeland" % en, 80)
    en_desc = rec["description"].get("en") or (
        "%s — free 3D model from 3DFreeland. Category: %s. Dimensions: %s m. Triangles: %s. "
        "Formats: GLB, GLTF, BLEND, FBX, OBJ, STL. License: %s."
        % (en, cat["en"], dims, format(tri, ","), lic))
    description_en = clamp_text(en_desc, 160)
    keywords = []
    for tok in [ko, en, cat["ko"], cat["en"], "무료 3D 모델", "무료 3D 에셋", "CC BY 4.0", "GLB", "Blender"] + list(rec.get("tags", []))[:10]:
        tok = (tok or "").strip()
        if tok and tok not in keywords:
            keywords.append(tok)
    canonical = canonical_url(site, aid)
    alternates = {"ko": canonical, "en": english_url(site, aid), "x-default": canonical}
    poster = poster_url_for(rec, site, raw)
    return {
        "id": aid,
        "title_ko": title_ko,
        "description_ko": description_ko,
        "title_en": title_en,
        "description_en": description_en,
        "keywords": keywords,
        "canonical": canonical,
        "alternates": alternates,
        "og": {"title": title_ko, "description": description_ko, "url": canonical, "image": poster, "type": "website", "locale": "ko_KR", "locale_alternate": "en_US"},
        "twitter": {"card": "summary_large_image", "title": title_ko, "description": description_ko, "image": poster},
        "license": rec["license"].get("id") or config.LICENSE_ID,
        "category": cat,
        "poster": poster,
    }


def _short_ko(rec, cfg):
    aid = rec["id"]
    over = (cfg.get("short_ko") or {}).get(aid)
    if over:
        return over
    ko = rec["name"]["ko"]
    ko = re.sub(r"\([^()]*\)", "", ko).strip()
    return ko


def _short_en(rec, cfg):
    aid = rec["id"]
    over = (cfg.get("short_en") or {}).get(aid)
    if over:
        return over
    en = rec["name"]["en"]
    en = re.sub(r"\([^()]*\)", "", en).strip()
    return en if len(en) <= 38 else clamp_text(en, 38)


def _batch_names(records, cfg):
    short_ko = [_short_ko(r, cfg) for r in records]
    short_en = [_short_en(r, cfg) for r in records]
    return short_ko, short_en


def build_batch_seo(records, schemas, cfg=None, site=None, blog=None, now=None):
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    batch_no = cfg.get("batch_no") or "신규"
    n = len(records)
    short_ko, short_en = _batch_names(records, cfg)
    ko_names = [r["name"]["ko"] for r in records]
    en_names = [r["name"]["en"] for r in records]
    if cfg.get("title"):
        title_ko = cfg["title"]
    else:
        title_ko = "%s | %s 3D 모델 %d종 팩 (CC BY 4.0)" % (
            "무료 상업용 %s 3D 모델 %d종 팩" % ("·".join(short_ko), n),
            "·".join(short_ko), n)
    if cfg.get("meta"):
        meta_ko = cfg["meta"]
    else:
        meta_ko = clamp_text("%s 신규 3D 모델 %d종 팩. %s. GLB·BLEND·FBX·OBJ·STL·2K PBR·CC BY 4.0." % (batch_no, n, ", ".join(short_ko)), 160)
    title_en = cfg.get("title_en") or ("Free Commercial-Use 3D Models — %s Batch of %d (CC BY 4.0) | 3DFreeland" % (batch_no, n))
    if cfg.get("en"):
        desc_en_long = cfg["en"]
    else:
        desc_en_long = ("A free commercial-use pack of %d PBR-ready 3D models from the %s 3DFreeland batch: %s. "
                        "Each model is built to real-world metric dimensions and comes in GLB, GLTF, BLEND, FBX, OBJ, MTL and STL formats "
                        "with 2K PBR textures. Free for commercial use under CC BY 4.0 (credit: 3DFreeland)."
                        % (n, batch_no, "; ".join(en_names)))
    desc_en = cfg.get("meta_en") or clamp_text(desc_en_long, 160)
    if cfg.get("keywords"):
        keywords_ko = cfg["keywords"]
    else:
        kw = ["무료 3D 모델 %d종" % n, "무료 상업용 3D 에셋", "CC BY 4.0 3D 에셋"]
        for r, sk in zip(records, short_ko):
            kw.append("%s 3D 모델" % sk)
        for r in records:
            kw.append("%s 3D model" % r["name"]["en"])
        kw += ["GLB", "BLEND", "FBX", "OBJ", "STL", "PBR", "2K texture"]
        keywords_ko = " · ".join(dict.fromkeys(kw))
    labels = cfg.get("labels") or list(dict.fromkeys(["3DFreeland", "무료 3D 모델", "CC BY 4.0", "GLB", "Blender"] + [r["category"]["ko"] for r in records]))
    lead = cfg.get("lead") or (
        "%s 신규 3D 모델 <strong>%d종</strong>을 CC BY 4.0 라이선스로 무료 공개합니다. 실제 치수와 2K PBR 재질로 제작한 고밀도 모델로, "
        "아키비즈·인테리어 렌더, 게임·VR 소품, 제품 시각화, 영상·광고에 그대로 쓸 수 있으며 상업 프로젝트에도 사용할 수 있습니다. "
        "각 모델은 치수·삼각형 수·재질이 정리되어 있고 GLB·GLTF·BLEND·FBX·OBJ·MTL·STL 원본과 2K PBR 텍스처를 내려받을 수 있습니다."
        % (batch_no, n))
    return {
        "batch_no": batch_no,
        "batch_label": cfg.get("batch_label") or ("%s 배치" % batch_no),
        "batch_key": cfg.get("batch_key") or "",
        "count": n,
        "title_ko": title_ko,
        "meta_ko": meta_ko,
        "title_en": title_en,
        "description_en": desc_en,
        "description_en_long": desc_en_long,
        "keywords_ko": keywords_ko,
        "labels": labels,
        "lead": lead,
        "short_ko": dict(zip([r["id"] for r in records], short_ko)),
        "short_en": dict(zip([r["id"] for r in records], short_en)),
        "ko_names": ko_names,
        "en_names": en_names,
        "generated_at": now or "",
    }


def build_faq(records, batch_meta, cfg=None, site=None, blog=None):
    cfg = cfg or {}
    if cfg.get("faq"):
        return [(q, a) for q, a in cfg["faq"]]
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    batch_no = batch_meta["batch_no"]
    n = len(records)
    names = ", ".join("%s (%s)" % (r["name"]["ko"], r["name"]["en"]) for r in records)
    dims_list = ", ".join("%s %s m / %s triangles" % (r["name"]["ko"], dims_str(r), format((r.get("specs", {}).get("triangles") or 0), ",")) for r in records) + "입니다."
    cats = list(dict.fromkeys(r["category"]["ko"] for r in records))
    prev = cfg.get("related_links")
    if prev is None:
        prev = [[label, url] for label, url in config.RELATED_POSTS if "11차" not in label or batch_no == "11차"]
    prev_text = ", ".join("%s('%s')" % (label, url) for label, url in prev) if prev else ""
    faq = [
        ("이 %s 3D 모델 %d종 팩은 상업적으로 사용할 수 있나요?" % (batch_no, n),
         "네. 모든 모델이 CC BY 4.0 라이선스이므로 출처(3DFreeland)를 표기하면 상업 프로젝트, 게임, 영상, 광고, 인쇄, 인테리어·건축 렌더, 제품 시각화 등에 무료로 사용할 수 있습니다."),
        ("%s 팩 %d종에는 어떤 모델이 들어 있나요?" % (batch_no, n),
         "%s까지 %d종입니다." % (names, n)),
        ("어떤 파일 형식을 지원하나요?",
         "GLB, GLTF, BLEND, FBX, OBJ, MTL, STL을 지원하며, 2K PBR 텍스처와 통합 키트도 함께 내려받을 수 있습니다."),
        ("치수와 삼각형 수는 어떻게 되나요?", dims_list),
        ("Blender나 SketchUp에서 바로 열 수 있나요?",
         "네. BLEND 원본과 OBJ, FBX, GLB, GLTF, STL을 제공하므로 Blender, SketchUp, Unity, Unreal Engine 등 대부분의 3D 도구에서 바로 열어 사용할 수 있습니다."),
        ("온라인에서 3D 모델을 미리 보고 최적화·변환할 수 있나요?",
         "네. 3DFreeland 무료 3D 뷰어·변환기에서 GLB 파일을 열어 회전·확대해 보고 OBJ나 STL로 변환할 수 있고, 3D Model Optimizer로 용도별 경량화, 3D Model Doctor로 오류 진단·복구, AI 3D Hub로 AI 생성 모델 비교까지 무료로 할 수 있습니다."),
        ("이 모델들은 어떤 곳에 활용할 수 있나요?",
         "%s 분야의 아키비즈, 게임·VR 소품, 영상·광고, 제품 시각화 소재로 쓸 수 있습니다." % ("·".join(cats) if cats else "3D")),
        ("이전 10차 10종 팩과 9차 10종 팩 등 다른 무료 팩은 어디에서 보나요?",
         ("%s 글도 함께 보세요. " % prev_text if prev_text else "") + "전체 무료 에셋은 3DFreeland 무료 에셋 자료실(%s/)과 English collection(%s/en/)에서 확인할 수 있습니다." % (site, site)),
    ]
    return faq


# ------------------------------------------------------------------ JSON-LD
def _model_core(rec, schema, poster, site, blog, keywords=None):
    ko, en = rec["name"]["ko"], rec["name"]["en"]
    lic = rec["license"].get("id") or config.LICENSE_ID
    lic_url = rec["license"].get("url") or config.LICENSE_URL
    tri = (schema.get("specs", {}).get("polygons") or {}).get("triangles") or 0
    dm = (schema.get("specs") or {}).get("dimensions_m") or {}
    body = ascii_punct(clean_body(rec["description"].get("ko") or ""))
    desc = ("%s 치수 %s m. 삼각형 %s. 포맷: GLB, GLTF, BLEND, FBX, OBJ, MTL, STL. 라이선스 %s (상업용 가능, 출처 3DFreeland)."
            % (body, dims_str(schema), format(tri, ","), lic))
    if not body:
        desc = "%s — %s 무료 3D 모델. 치수 %s m, 삼각형 %s. 라이선스 %s." % (ascii_punct(ko), ascii_punct(en), dims_str(schema), format(tri, ","), lic)
    model = {
        "@type": "3DModel",
        "name": ascii_punct(ko),
        "alternateName": ascii_punct(en),
        "url": canonical_url(site, rec["id"]),
        "description": desc,
        "image": poster or canonical_url(site, rec["id"]),
        "encodingFormat": ["model/gltf-binary", "application/octet-stream"],
        "isAccessibleForFree": True,
        "creativeWorkStatus": "Published",
        "license": lic_url,
        "creator": {"@type": "Organization", "name": "3DFreeland", "url": blog.rstrip("/") + "/"},
        "copyrightHolder": {"@type": "Organization", "name": "3DFreeland"},
        "creditText": "3DFreeland",
        "identifier": rec["id"],
        "keywords": ", ".join((keywords or rec.get("tags") or [])[:12]),
        "dateModified": rec.get("updated_at") or None,
        "width": {"@type": "QuantitativeValue", "value": dm.get("x"), "unitCode": "MTR"} if dm else None,
        "height": {"@type": "QuantitativeValue", "value": dm.get("z"), "unitCode": "MTR"} if dm else None,
        "depth": {"@type": "QuantitativeValue", "value": dm.get("y"), "unitCode": "MTR"} if dm else None,
    }
    return {k: v for k, v in model.items() if v is not None}


def build_model_jsonld(rec, schema, poster, site=None, blog=None, keywords=None):
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    doc = {"@context": "https://schema.org"}
    doc.update(_model_core(rec, schema, poster, site, blog, keywords))
    return doc


def build_batch_jsonld(records, schemas, posters, batch_meta, faq, site=None, blog=None):
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    items = []
    for pos, (rec, schema) in enumerate(zip(records, schemas), 1):
        core = _model_core(rec, schema, posters.get(rec["id"], ""), site, blog)
        core.pop("@type", None)
        model = {"@type": "3DModel"}
        model.update(core)
        items.append({"@type": "ListItem", "position": pos, "item": model})
    list_name = ascii_punct(batch_meta["title_ko"])
    list_desc = ascii_punct(batch_meta["lead"].replace("<strong>", "").replace("</strong>", ""))
    faq_q = [{"@type": "Question", "name": ascii_punct(q),
              "acceptedAnswer": {"@type": "Answer", "text": ascii_punct(a)}} for q, a in faq]
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "ItemList",
                "name": list_name,
                "description": list_desc,
                "itemListOrder": "https://schema.org/ItemListOrderAscending",
                "numberOfItems": len(items),
                "itemListElement": items,
            },
            {
                "@type": "FAQPage",
                "name": ascii_punct("%s %d종 팩 자주 묻는 질문" % (batch_meta.get("batch_no", ""), len(records))),
                "mainEntity": faq_q,
            },
        ],
    }


def generate_metadata(store, ids, cfg=None, out_dir=None, now=None):
    """Build per-asset SEO + JSON-LD + batch JSON-LD; optionally write files."""
    cfg = cfg or {}
    records = store.records(ids)
    schemas = []
    from .schema import build_asset_schema
    for rec in records:
        schemas.append(build_asset_schema(rec, site=store.site, repo=store.repo, now=now))
    batch = build_batch_seo(records, schemas, cfg=cfg, site=store.site, blog=store.blog, now=now)
    asset_metas = {}
    models = {}
    posters = {}
    for rec, schema in zip(records, schemas):
        seo = build_asset_seo(rec, schema, site=store.site, blog=store.blog, raw=store.raw)
        asset_metas[rec["id"]] = seo
        posters[rec["id"]] = seo["poster"]
        models[rec["id"]] = build_model_jsonld(rec, schema, seo["poster"], site=store.site, blog=store.blog, keywords=seo["keywords"])
    faq = build_faq(records, batch, cfg=cfg, site=store.site, blog=store.blog)
    batch_jsonld = build_batch_jsonld(records, schemas, posters, batch, faq, site=store.site, blog=store.blog)
    result = {
        "generated_at": now or "",
        "batch": batch,
        "faq": faq,
        "assets": asset_metas,
        "models": models,
        "batch_jsonld": batch_jsonld,
        "posters": posters,
        "schemas": schemas,
        "records": records,
    }
    if out_dir:
        meta_dir = os.path.join(out_dir, "meta")
        jsonld_dir = os.path.join(out_dir, "jsonld")
        os.makedirs(meta_dir, exist_ok=True)
        os.makedirs(jsonld_dir, exist_ok=True)
        for aid, seo in asset_metas.items():
            write_json(os.path.join(meta_dir, aid + ".json"), seo)
            write_json(os.path.join(jsonld_dir, aid + ".jsonld"), models[aid])
        write_json(os.path.join(meta_dir, "manifest.json"), {"generated_at": now or "", "batch": batch, "faq": faq, "assets": asset_metas})
        write_json(os.path.join(jsonld_dir, "batch.jsonld.json"), batch_jsonld)
    return result
