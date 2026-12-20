"""sitemap.xml generator / updater (merge with existing URL set, hreflang alternates)."""
import datetime
import os
import xml.etree.ElementTree as ET

SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
XHTML_NS = "http://www.w3.org/1999/xhtml"
ET.register_namespace("", SITEMAP_NS)
ET.register_namespace("xhtml", XHTML_NS)


def _q(ns, tag):
    return "{%s}%s" % (ns, tag)


def parse_sitemap(path):
    """Parse an existing sitemap.xml into a list of entry dicts."""
    if not path or not os.path.isfile(path):
        return []
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return []
    entries = []
    for url in root.findall(_q(SITEMAP_NS, "url")):
        loc = url.findtext(_q(SITEMAP_NS, "loc"))
        if not loc:
            continue
        entry = {"loc": loc.strip()}
        for key in ("lastmod", "changefreq", "priority"):
            v = url.findtext(_q(SITEMAP_NS, key))
            if v:
                entry[key] = v.strip()
        alts = {}
        for link in url.findall(_q(XHTML_NS, "link")):
            hl = link.get("hreflang")
            href = link.get("href")
            if hl and href:
                alts[hl] = href
        if alts:
            entry["alternates"] = alts
        entries.append(entry)
    return entries


def asset_entries(records, site, lastmod=None):
    site = site.rstrip("/")
    lastmod = lastmod or datetime.date.today().isoformat()
    out = []
    for r in records:
        aid = r["id"]
        ko = site + "/model/" + aid
        en = site + "/en/model/" + aid
        lm = (r.get("updated_at") or lastmod)[:10]
        alt = {"ko": ko, "en": en, "x-default": ko}
        out.append({"loc": ko, "lastmod": lm, "changefreq": "weekly", "priority": "0.8", "alternates": alt})
        out.append({"loc": en, "lastmod": lm, "changefreq": "monthly", "priority": "0.6", "alternates": alt})
    return out


def merge_entries(existing, new):
    merged = {}
    order = []
    for e in existing:
        merged[e["loc"]] = dict(e)
        order.append(e["loc"])
    added = updated = 0
    for e in new:
        loc = e["loc"]
        if loc not in merged:
            merged[loc] = dict(e)
            order.append(loc)
            added += 1
        else:
            old = merged[loc]
            new_entry = dict(old)
            new_entry.update(e)
            if new_entry != old:
                updated += 1
                merged[loc] = new_entry
    unchanged = max(0, len(existing) - updated)
    return [merged[loc] for loc in order], {"added": added, "updated": updated, "unchanged": unchanged, "total": len(order)}


def build_sitemap_xml(entries):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="%s" xmlns:xhtml="%s">' % (SITEMAP_NS, XHTML_NS)]
    for e in entries:
        lines.append("  <url>")
        lines.append("    <loc>%s</loc>" % _xml_escape(e["loc"]))
        if e.get("lastmod"):
            lines.append("    <lastmod>%s</lastmod>" % e["lastmod"])
        if e.get("changefreq"):
            lines.append("    <changefreq>%s</changefreq>" % e["changefreq"])
        if e.get("priority"):
            lines.append("    <priority>%s</priority>" % e["priority"])
        for hl, href in (e.get("alternates") or {}).items():
            lines.append('    <xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (hl, _xml_escape(href)))
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def _xml_escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def generate_sitemap(store, ids, out_path=None, existing_path=None, post_url=None, site=None, lastmod=None, all_catalog=False):
    site = (site or store.site).rstrip("/")
    records = store.records(ids)
    today = lastmod or datetime.date.today().isoformat()
    new = asset_entries(records, site, lastmod=today)
    if post_url:
        new.append({"loc": post_url, "lastmod": today, "changefreq": "weekly", "priority": "0.9"})
    existing = parse_sitemap(existing_path) if existing_path else []
    merged, stats = merge_entries(existing, new)
    xml = build_sitemap_xml(merged)
    parsed = ET.fromstring(xml.encode("utf-8"))
    count = len(parsed.findall(_q(SITEMAP_NS, "url")))
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(xml)
    return {"xml": xml, "entries": merged, "stats": stats, "xml_url_count": count, "post_url": post_url}
