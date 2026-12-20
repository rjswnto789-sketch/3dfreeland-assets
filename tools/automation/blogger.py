"""Blogger SEO post HTML package builder.

Generalised from round14 build_post.py: cards, spec table, English summary,
FAQ, free-tool paragraph and JSON-LD (ItemList + FAQPage) are all data-driven.
"""
import html
import json
import os

from . import config
from .loader import write_json
from .meta import ascii_punct, clamp_text, clean_body, dims_str, esc_attr, esc_text

PACK_STYLE = """<style>.df-pack{font:16px/1.75 system-ui,-apple-system,'Malgun Gothic',sans-serif;color:#1a2a32}
.df-pack h2{font-size:22px;line-height:1.35;color:#0d2a2e;margin:30px 0 12px}
.df-pack h3{font-size:18px;line-height:1.4;color:#10282c;margin:0 0 3px}
.df-pack p,.df-pack li{color:#33474f}
.df-pack a{color:#0b6e68}
.df-pack .df-pack-lead{font-size:17px;background:#f2f8f7;border:1px solid #cfe4e1;border-radius:14px;padding:16px 18px;margin:0 0 14px}
.df-pack .df-pack-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:14px 0}
.df-pack .df-pack-card{border:1px solid #d8e3e7;border-radius:14px;padding:14px;background:#fff}
.df-pack .df-pack-card img{display:block;width:100%;height:auto;border-radius:10px;margin:0 0 10px}
.df-pack .df-pack-meta{margin:6px 0 10px;padding:0;list-style:none;font-size:14px;line-height:1.65;color:#415560}
.df-pack .df-pack-meta strong{color:#12303a}
.df-pack .df-pack-btn{display:inline-block;padding:10px 14px;border-radius:9px;background:#0b7772;color:#fff!important;text-decoration:none!important;font-weight:700;font-size:14px}
.df-pack .df-pack-tbl{width:100%;border-collapse:collapse;font-size:14px;line-height:1.55;margin:8px 0 12px}
.df-pack .df-pack-tbl th,.df-pack .df-pack-tbl td{border:1px solid #d5e0e5;padding:8px 10px;text-align:left;vertical-align:top;color:#33474f}
.df-pack .df-pack-tbl th{background:#f1f7f7;color:#12303a;white-space:nowrap}
.df-pack .df-pack-en{background:#f7f9fb;border-left:4px solid #0b7772;padding:12px 16px;margin:18px 0;border-radius:0 10px 10px 0}
.df-pack .df-pack-faq{list-style:none;padding:0;margin:0}
.df-pack .df-pack-faq li{margin:0 0 12px}
.df-pack .df-pack-faq strong{display:block;color:#10282c;margin-bottom:2px}
.df-pack .df-pack-links{display:flex;flex-wrap:wrap;gap:14px;margin-top:16px;font-size:14px;font-weight:700}
.df-pack .df-pack-batch{display:inline-block;font-size:12px;font-weight:700;color:#0b7772;background:#e4f3f1;border-radius:999px;padding:1px 10px;margin:0 0 6px}
@media(max-width:620px){.df-pack .df-pack-grid{grid-template-columns:1fr}.df-pack .df-pack-tbl{display:block;overflow-x:auto}}</style>"""


def _fmt_dims(schema):
    return dims_str(schema)


def _model_block(rec, schema, poster, batch_label, site):
    aid = rec["id"]
    ko, en = rec["name"]["ko"], rec["name"]["en"]
    url = "%s/model/%s" % (site.rstrip("/"), aid)
    body = clean_body(rec["description"].get("ko") or "")
    sp = schema.get("specs", {})
    polys = sp.get("polygons", {})
    tri = polys.get("triangles") or 0
    obj = polys.get("meshes") or 0
    mat = polys.get("materials") or 0
    dims = _fmt_dims(schema)
    lic = schema.get("license", {}).get("id") or config.LICENSE_ID
    img = ('<a href="%s" target="_blank" rel="noopener"><img src="%s" alt="%s (%s) 무료 3D 모델 렌더" loading="lazy" width="640" height="640"></a>'
           % (url, esc_attr(poster), esc_attr(ko), esc_attr(en)))
    return ('<div class="df-pack-card">\n'
            '<span class="df-pack-batch">%s</span>\n%s\n'
            '<h3><a href="%s" target="_blank" rel="noopener">%s</a></h3>\n'
            '<p style="font-size:13px;color:#5b6b76;margin:0 0 6px" lang="en">%s</p>\n'
            '<p style="margin:0 0 8px;font-size:14.5px">%s</p>\n'
            '<ul class="df-pack-meta">\n'
            '<li><strong>치수:</strong> %s m (가로 × 높이 × 깊이)</li>\n'
            '<li><strong>삼각형:</strong> %s개 · <strong>오브젝트:</strong> %s개 · <strong>재질:</strong> %s개</li>\n'
            '<li><strong>분류:</strong> %s · <strong>포맷:</strong> GLB · GLTF · BLEND · FBX · OBJ · MTL · STL</li>\n'
            '<li><strong>라이선스:</strong> %s (상업용 가능, 출처 3DFreeland)</li>\n'
            '</ul>\n'
            '<a class="df-pack-btn" href="%s" target="_blank" rel="noopener">모델 페이지에서 보기 · 다운로드</a>\n'
            '</div>') % (
        esc_text(batch_label), img, url, esc_text(ko), esc_text(en), esc_text(body),
        dims, format(tri, ","), obj, mat, esc_text(rec["category"]["ko"]), esc_text(lic), url)


def _table_row(rec, schema, site):
    sp = schema.get("specs", {})
    polys = sp.get("polygons", {})
    pid = rec["id"]
    ko = rec["name"]["ko"]
    return ('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
            '<td><a href="%s/model/%s" target="_blank" rel="noopener">/model/%s</a></td></tr>'
            % (esc_text(ko), _fmt_dims(schema), format(polys.get("triangles") or 0, ","),
               polys.get("meshes") or 0, polys.get("materials") or 0, site.rstrip("/"), pid, pid))


def _tools_paragraph(site, blog, tool_urls, related_links):
    tu = tool_urls or config.TOOL_URLS
    rel_html = ""
    if related_links:
        items = []
        for label, url in related_links:
            items.append('<a href="%s" target="_blank" rel="noopener">%s</a>' % (esc_attr(url), esc_text(label)))
        rel_html = "이전 무료 팩과 가이드 글: " + ", ".join(items) + " 글도 함께 보세요. "
    return (
        'GLB 파일을 설치 없이 브라우저에서 회전·확대해 보고 OBJ·STL로 변환하려면 '
        '<a href="%s" target="_blank" rel="noopener">무료 온라인 3D 모델 뷰어 · 변환기</a>를 이용하세요. '
        '용도별 경량화는 <a href="%s" target="_blank" rel="noopener">3D Model Optimizer</a>, 오류 진단·복구는 '
        '<a href="%s" target="_blank" rel="noopener">3D Model Doctor</a>, 버전 관리는 '
        '<a href="%s" target="_blank" rel="noopener">3D Model Git</a>, AI 에이전트용 에셋 검색·추천 API는 '
        '<a href="%s" target="_blank" rel="noopener">AI Agent Asset Network</a>, AI 생성 모델 비교는 '
        '<a href="%s" target="_blank" rel="noopener">AI 3D Hub</a>, 웹에서 직접 무료 3D를 만들려면 '
        '<a href="%s" target="_blank" rel="noopener">3DFreeland 3D 제작실</a>을 열면 됩니다. %s'
        '전체 무료 에셋은 <a href="%s/" target="_blank" rel="noopener">3DFreeland 무료 에셋 자료실</a>과 '
        '<a href="%s/en/" target="_blank" rel="noopener" hreflang="en">English collection</a>에서 확인할 수 있습니다.'
    ) % (tu["converter"], tu["optimizer"], tu["doctor"], tu["git"], tu["agent"], tu["hub"], tu["studio"],
         rel_html, site.rstrip("/"), site.rstrip("/"))


def build_blogger_package(records, schemas, batch_meta, jsonld_batch, faq, posters, cfg=None,
                          site=None, blog=None, tool_urls=None, related_links=None, now=None):
    cfg = cfg or {}
    site = (site or config.DEFAULT_SITE).rstrip("/")
    blog = (blog or config.DEFAULT_BLOG).rstrip("/")
    if related_links is None:
        if cfg.get("related_links") is not None:
            related_links = [tuple(x) for x in cfg["related_links"]]
        else:
            related_links = [tuple(x) for x in config.RELATED_POSTS if not (batch_meta.get("batch_no") == "11차" and "11차" in x[0])]
    cards = "\n".join(_model_block(rec, schema, posters.get(rec["id"], rec.get("page_url", "")), batch_meta["batch_label"], site)
                      for rec, schema in zip(records, schemas))
    rows = "\n".join(_table_row(rec, schema, site) for rec, schema in zip(records, schemas))
    faq_html = "\n".join('<li><strong>%s</strong><span>%s</span></li>' % (esc_text(q), esc_text(a)) for q, a in faq)
    jd_text = json.dumps(jsonld_batch, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    parsed = json.loads(jd_text)
    item_list = parsed["@graph"][0]
    faq_page = parsed["@graph"][1]
    assert item_list["@type"] == "ItemList" and item_list["numberOfItems"] == len(records)
    assert faq_page["@type"] == "FAQPage" and len(faq_page["mainEntity"]) >= 1
    n = len(records)
    lead = batch_meta["lead"]
    title = batch_meta["title_ko"]
    kw = batch_meta["keywords_ko"]
    en = batch_meta["description_en_long"]
    tools_paragraph = _tools_paragraph(site, blog, tool_urls, related_links)
    tu = tool_urls or config.TOOL_URLS
    doc = """%s
<article class="df-pack">
<h1>%s</h1>
<p class="df-pack-lead">%s</p>
<p><strong>라이선스:</strong> 모든 모델 <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a> — 출처 <strong>3DFreeland</strong> 표기 시 상업적 이용 포함 무료. <strong>지원 형식:</strong> GLB · GLTF · BLEND · FBX · OBJ · MTL · STL + 2K PBR 텍스처.</p>
<p class="df-pack-batch">한/영 검색 키워드</p>
<p style="font-size:13.5px;color:#5b6b76;background:#f7f9fb;border:1px dashed #cfdbe3;border-radius:10px;padding:10px 14px;margin:0 0 12px">%s</p>

<h2>%s — %s 3D 모델 %d종</h2>
<div class="df-pack-grid">
%s
</div>

<h2>한눈에 보는 %d종 모델 정보</h2>
<table class="df-pack-tbl"><thead><tr><th>모델</th><th>치수 (m)</th><th>삼각형</th><th>오브젝트</th><th>재질</th><th>모델 링크</th></tr></thead><tbody>
%s
</tbody></table>

<div class="df-pack-en" lang="en"><strong>English summary</strong><p style="margin:6px 0 0">%s</p></div>

<h2>자주 묻는 질문 (FAQ) / Frequently Asked Questions</h2>
<ul class="df-pack-faq">
%s
</ul>

<h2>함께 쓰면 좋은 3DFreeland 무료 도구</h2>
<p>%s</p>
<p class="df-pack-links"><a href="%s/" target="_blank" rel="noopener">3DFreeland 전체 무료 에셋</a> <a href="%s" target="_blank" rel="noopener">무료 3D 뷰어 · 변환기</a> <a href="%s" target="_blank" rel="noopener">3D Model Optimizer</a> <a href="%s" target="_blank" rel="noopener">3D Model Doctor</a> <a href="%s" target="_blank" rel="noopener">3D Model Git</a> <a href="%s" target="_blank" rel="noopener">AI Agent Asset Network</a> <a href="%s" target="_blank" rel="noopener">AI 3D Hub</a> <a href="%s" target="_blank" rel="noopener">3D 제작실</a> <a href="%s/" target="_blank" rel="noopener">3DFreeland 블로그 홈</a></p>
</article>
<script type="application/ld+json">%s</script>
""" % (
        PACK_STYLE, esc_text(title), lead, esc_text(kw),
        esc_text(batch_meta["batch_label"]), esc_text("·".join(batch_meta["short_ko"].values())), n,
        cards, n, rows, esc_text(en), faq_html, tools_paragraph,
        site, tu["converter"], tu["optimizer"], tu["doctor"], tu["git"], tu["agent"], tu["hub"], tu["studio"], blog,
        jd_text,
    )
    slug = cfg.get("post_slug") or "post-%s-%d-models" % (batch_meta.get("batch_key") or "batch", n)
    labels = batch_meta.get("labels") or []
    meta = {
        "title": title,
        "title_length": len(title),
        "meta_description": batch_meta["meta_ko"],
        "meta_description_length": len(batch_meta["meta_ko"]),
        "labels": labels,
        "permalink_suggestion": slug,
        "keywords_ko": kw,
        "count": n,
        "ids": [r["id"] for r in records],
        "generated_at": now or "",
        "jsonld": {"numberOfItems": item_list["numberOfItems"], "faq": len(faq_page["mainEntity"])},
        "checks": {
            "cards": doc.count('class="df-pack-card"'),
            "model_links": sum(doc.count("/model/%s" % r["id"]) for r in records),
            "faq_items": doc.count("<li><strong>"),
            "html_bytes": len(doc.encode("utf-8")),
        },
    }
    publish_payload = {
        "kind": "blogger#post",
        "title": title,
        "content": doc,
        "labels": labels,
    }
    return {"slug": slug, "html": doc, "jsonld": parsed, "meta": meta, "publish_payload": publish_payload}


def write_blogger_package(pkg, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    slug = pkg["slug"]
    paths = {}
    html_path = os.path.join(out_dir, slug + ".html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(pkg["html"])
    paths["html"] = html_path
    paths["jsonld"] = os.path.join(out_dir, slug + ".jsonld.json")
    write_json(paths["jsonld"], pkg["jsonld"])
    paths["meta"] = os.path.join(out_dir, slug + ".meta.json")
    write_json(paths["meta"], pkg["meta"])
    paths["publish_payload"] = os.path.join(out_dir, slug + ".publish_payload.json")
    write_json(paths["publish_payload"], pkg["publish_payload"])
    return paths
