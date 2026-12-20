"""Central configuration for the 3DFreeland automation toolkit."""
import os

DEFAULT_SITE = "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site"
DEFAULT_BLOG = "https://hanpan-rest-arcade.blogspot.com"
DEFAULT_REPO = "https://github.com/rjswnto789-sketch/3dfreeland-assets"
DEFAULT_RAW = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
LICENSE_ID = "CC BY 4.0"
AUTHOR = "최건주 (3DFreeland)"
ATTRIBUTION = "3DFreeland"

# Toolkit lives in <repo>/tools/automation/
TOOLKIT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR_DEFAULT = os.path.dirname(os.path.dirname(TOOLKIT_DIR))
CATALOG_DEFAULT = os.path.join(REPO_DIR_DEFAULT, "catalog", "assets.json")
API_DEFAULT = os.path.join(REPO_DIR_DEFAULT, "api", "v1", "assets.json")

# catalog category key -> standard category triple (id / ko / en)
CATEGORY_MAP = {
    "furniture": {"id": "furniture", "ko": "가구", "en": "Furniture"},
    "props": {"id": "props", "ko": "소품", "en": "Props & Objects"},
    "arch": {"id": "architecture", "ko": "건축", "en": "Architecture"},
    "architecture": {"id": "architecture", "ko": "건축", "en": "Architecture"},
    "architecture-urban": {"id": "architecture-urban", "ko": "건축·도시", "en": "Architecture & Urban"},
    "nature": {"id": "nature", "ko": "자연", "en": "Nature"},
    "game-props": {"id": "game-props", "ko": "게임 소품", "en": "Game Props"},
    "sci-fi": {"id": "sci-fi", "ko": "SF", "en": "Sci-Fi"},
    "characters": {"id": "characters", "ko": "캐릭터·동물", "en": "Characters & Animals"},
}

CATEGORY_BY_KO = {}
for _c in CATEGORY_MAP.values():
    CATEGORY_BY_KO.setdefault(_c["ko"], _c)
CATEGORY_BY_ID = {}
for _c in CATEGORY_MAP.values():
    CATEGORY_BY_ID.setdefault(_c["id"], _c)

TOOL_URLS = {
    "doctor": DEFAULT_BLOG + "/p/3d-model-doctor.html",
    "optimizer": DEFAULT_BLOG + "/p/3d-model-optimizer.html",
    "git": DEFAULT_BLOG + "/p/3d-model-git.html",
    "agent": DEFAULT_BLOG + "/p/ai-agent-asset-network.html",
    "hub": DEFAULT_BLOG + "/p/ai-3d-hub.html",
    "converter": DEFAULT_BLOG + "/p/3d-converter.html",
    "studio": DEFAULT_BLOG + "/p/3d-studio.html",
}

# Earlier SEO posts, newest last (used by the FAQ "이전 팩은 어디에서 보나요?")
RELATED_POSTS = [
    ("무료 3D 도구 5종 가이드", DEFAULT_BLOG + "/2026/12/free-online-3d-tools-guide.html"),
    ("3차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/3d-10-cc-by-40.html"),
    ("4·5차 20종 팩", DEFAULT_BLOG + "/2026/12/3d-20-cnc-aed-x-cc-by-40.html"),
    ("6차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/3d-10-cc-by-40_0280653590.html"),
    ("7차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/3d-10-icu-atm-cc-by-40.html"),
    ("8차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/3d-10-x-ev-cc-by-40.html"),
    ("9차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/3d-10-cbct-cc-by-40.html"),
    ("10차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/mri-3d-10-mri-cc-by-40.html"),
    ("11차 신규 10종 팩", DEFAULT_BLOG + "/2026/12/cnc-3d-10-cnc-cc-by-40.html"),
]

# Fonts tried in order for the X collage (Korean glyphs required)
FONT_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    os.path.join(REPO_DIR_DEFAULT, "..", "..", "work", "fonts", "Pretendard-Bold.otf"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

PBR_MAPS = ["base_color", "normal", "roughness", "metallic", "ao"]
DEFAULT_VIEWS = (
    ("Hero", "미리보기", (1100, 770)),
    ("Detail", None, (1060, 742)),
    ("Side", "반대 각도", (1060, 742)),
    ("Top", "상단", (1060, 742)),
)
METALS = {
    "brass", "brass_brushed", "steel_brushed", "alu_brushed", "alu", "chrome",
    "copper", "iron", "forgediron", "gun", "zinc", "gold", "silver", "bronze",
    "tungsten", "tin", "patina",
}


def category_info(key_or_ko, fallback_ko=None):
    """Return a standard category dict {id, ko, en}."""
    if isinstance(key_or_ko, dict):
        return {
            "id": key_or_ko.get("id") or CATEGORY_BY_KO.get(key_or_ko.get("ko", ""), {}).get("id", "props"),
            "ko": key_or_ko.get("ko") or key_or_ko.get("id", "소품"),
            "en": key_or_ko.get("en") or CATEGORY_BY_KO.get(key_or_ko.get("ko", ""), {}).get("en", "Props & Objects"),
        }
    if key_or_ko in CATEGORY_MAP:
        return dict(CATEGORY_MAP[key_or_ko])
    if key_or_ko in CATEGORY_BY_KO:
        return dict(CATEGORY_BY_KO[key_or_ko])
    if key_or_ko in CATEGORY_BY_ID:
        return dict(CATEGORY_BY_ID[key_or_ko])
    if fallback_ko in CATEGORY_BY_KO:
        return dict(CATEGORY_BY_KO[fallback_ko])
    ko = fallback_ko or key_or_ko or "소품"
    return {"id": "props", "ko": ko, "en": "Props & Objects"}
