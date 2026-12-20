#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland AI Scene Generator — natural language -> 3DFreeland catalog assets + procedural environment -> real GLB.

Pure Python 3.9+ (standard library only). Single-file so the MCP server can also load it from GitHub raw.

Pipeline
  1. parse_prompt()      free natural-language (ko/en) -> preset, keywords, modifiers, seed
  2. select + layout     catalog search (api/v1/assets.json) -> collision-free placements sized from real specs
  3. procedural          ground / roads / plaza / walls / river / platform / room ... from shared presets
  4. manifest + GLB      emits a placement manifest (.json) and a real binary glTF 2.0 (.glb) scene

The JS twin (scene_generator/scene_generator.mjs) reproduces parse/select/layout/procedural identically
(parity-tested) and runs inside the browser page /p/ai-scene-generator.html with Three.js.

CLI
  python3 scene_generator/scene_generator.py "중세 마을, 우물과 대장간, 밤" --out scene.glb --manifest scene.json
"""
import sys, os, re, json, math, struct, hashlib, datetime, tempfile, urllib.request

VERSION = '1.0.0'
SCHEMA = '3dfreeland.scene-generator/1.0'
RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main'
DEFAULT_CATALOG_URL = RAW_BASE + '/api/v1/assets.json'
PACK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pack')
PACK_RAW_BASE = RAW_BASE + '/scene_generator/pack'
LICENSE_TEXT = 'CC BY 4.0 — 3DFreeland (최건주)'
ATTRIBUTION = '3DFreeland — https://hanpan-rest-arcade.blogspot.com/'
PRESET_ORDER = ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior']

# ---------------------------------------------------------------------------
# Deterministic RNG (mulberry32 — same bit-exact twin in scene_generator.mjs)
# ---------------------------------------------------------------------------
def hash32(text):
    h = 2166136261
    for ch in str(text):
        h ^= ord(ch) & 0xff
        if ord(ch) > 0xff:
            h ^= (ord(ch) >> 8) & 0xff
            h = (h * 16777619) & 0xffffffff
        h = (h * 16777619) & 0xffffffff
    return h & 0xffffffff


def hash32_js(text):
    """FNV-1a over UTF-16 code units (identical to the JS implementation)."""
    h = 2166136261
    for ch in str(text):
        c = ord(ch)
        if c > 0xFFFF:
            c -= 0x10000
            for u in (0xD800 + (c >> 10), 0xDC00 + (c & 0x3FF)):
                h ^= u & 0xff
                h = (h * 16777619) & 0xffffffff
                h ^= (u >> 8) & 0xff
                h = (h * 16777619) & 0xffffffff
        else:
            h ^= c & 0xff
            h = (h * 16777619) & 0xffffffff
            h ^= (c >> 8) & 0xff
            h = (h * 16777619) & 0xffffffff
    return h & 0xffffffff


class RNG:
    """mulberry32 — bit-identical to the JS twin."""
    def __init__(self, seed):
        self.a = seed & 0xffffffff

    def next(self):
        self.a = (self.a + 0x6D2B79F5) & 0xffffffff
        a = self.a
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xffffffff
        u = ((t ^ (t >> 7)) * (61 | t)) & 0xffffffff
        s = (t + u) & 0xffffffff
        s = (s ^ t) & 0xffffffff
        s = (s ^ (s >> 14)) & 0xffffffff
        return s / 4294967296.0

    def int(self, n):
        return int(self.next() * n) % n if n > 0 else 0

    def choice(self, seq):
        return seq[int(self.next() * len(seq)) % len(seq)] if seq else None

    def range(self, a, b):
        return a + (b - a) * self.next()


def r3(v):
    """Round half-up to 3 decimals (identical in JS: Math.round(v*1000)/1000)."""
    return math.floor(float(v) * 1000.0 + 0.5) / 1000.0


def _deg(rad):
    return rad * 180.0 / math.pi


def _norm_deg(d):
    d = d % 360.0
    return d


def _quat_y(deg):
    a = math.radians(deg) / 2.0
    return [0.0, r5(math.sin(a)), 0.0, r5(math.cos(a))]


def r5(v):
    return math.floor(float(v) * 100000.0 + 0.5) / 100000.0


# ---------------------------------------------------------------------------
# Presets (shared data — mirrored in scene_generator.mjs)
# ---------------------------------------------------------------------------
PRESETS = {
    'medieval-village': {
        'label_ko': '중세 마을', 'label_en': 'Medieval Village',
        'triggers': ['중세 마을', '중세마을', '중세', '마을', 'medieval', 'village', '성채', '성곽', '기사단', 'middle ages'],
        'layout': 'ring_village',
        'bounds': {'shape': 'rect', 'hx': 22.0, 'hz': 22.0},
        'env_key': 'day',
        'picks': [
            {'role': 'landmark', 'terms': ['우물', 'well', '대장간', 'forge', '물레방아', 'waterwheel', '곡물 창고', 'granary'], 'count': 1, 'max_dim': 9, 'strategy': {'type': 'center'}},
            {'role': 'building', 'terms': ['오두막', 'shelter', '쉘터', '훈제실', 'smokehouse', '가마', 'kiln', '한옥', 'pavilion', '정자', '대장간', 'forge'], 'categories': ['architecture'], 'count': 4, 'max_dim': 8, 'strategy': {'type': 'ring', 'ring': 11.5, 'angles': [-45, 45, 135, 225], 'jitter_deg': 7}},
            {'role': 'gate', 'terms': ['대문', 'gate', '돌담', 'wall', '목책', 'palisade'], 'categories': ['architecture'], 'count': 1, 'max_dim': 8, 'strategy': {'type': 'fixed', 'pos': [0.0, 17.5], 'rot': 180}},
            {'role': 'torch', 'terms': ['횃불', 'torch'], 'count': 2, 'max_dim': 4, 'margin': 0.35, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 6.8, 'rmax': 12.0}, 'rot': 'face_center', 'attempts': 160}},
            {'role': 'campfire', 'terms': ['모닥불', 'campfire', '화덕', 'hearth'], 'count': 1, 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 7.5, 'rmax': 11.0}, 'rot': 'free', 'attempts': 160}},
            {'role': 'prop', 'terms': ['상자', 'crate', '항아리', 'jar', '바구니', 'basket', '오크통', 'barrel'], 'count': 3, 'max_dim': 4, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 6.5, 'rmax': 14.0}, 'rot': 'cardinal', 'attempts': 160}},
            {'role': 'tree', 'terms': ['참나무', 'oak', '올리브', 'olive', '나무', 'tree', '고목', '소나무', '자작나무', '전나무', 'fir', '대나무', 'bamboo', '소나무', 'pine'], 'categories': ['nature'], 'count': 5, 'max_dim': 6, 'margin': 0.8, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 13.5, 'rmax': 20.0}, 'rot': 'free', 'attempts': 200}},
            {'role': 'extras', 'terms': ['파고라', 'pergola', '아치', 'arch', '창고', 'granary', '오두막', '쉘터', '한옥', 'pavilion'], 'categories': ['architecture'], 'count': 2, 'max_dim': 8, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 14.0, 'rmax': 19.0}, 'rot': 'face_center', 'attempts': 200}},
            {'role': 'animal', 'terms': ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], 'categories': ['nature'], 'count': 1, 'max_dim': 3, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 7.0, 'rmax': 10.0}, 'rot': 'free', 'attempts': 120}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['가마', 'kiln', '훈제실', 'smokehouse', '물레방아', 'waterwheel', '곡물 창고', 'granary', '장작', '통나무'], 'categories': ['architecture'], 'max_dim': 8, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 9.0, 'rmax': 18.0}, 'rot': 'face_center', 'attempts': 200}}],
    },
    'future-city': {
        'label_ko': '미래 도시', 'label_en': 'Future City',
        'triggers': ['미래 도시', '미래도시', '미래', '도시', '사이버펑크', 'future city', 'future', 'cyberpunk', 'city', 'urban', '빌딩', '스카이라인', '메트로폴리스'],
        'layout': 'grid_city',
        'bounds': {'shape': 'rect', 'hx': 29.5, 'hz': 29.5},
        'env_key': 'dusk',
        'picks': [
            {'role': 'tower', 'terms': ['유리 오피스', 'office', '상가주택', 'mixed-use', '아파트', 'corner', 'townhouse', '빌딩'], 'categories': ['architecture-urban'], 'count': 4, 'min_dim': 9, 'max_dim': 23, 'max_height': 30, 'margin': 0.8, 'strategy': {'type': 'slot', 'id': 'city_tower', 'slots': [[13.0, 13.0, 225.0], [-13.0, 13.0, 135.0], [-13.0, -13.0, 45.0], [13.0, -13.0, 315.0]], 'fallback_region': {'type': 'quadrant', 'gap': 8.0, 'max': 26.0}}},
            {'role': 'building', 'terms': ['주택', 'house', '상가', 'mixed-use', 'townhouse', 'paris', 'brownstone', '파빌리온', 'pavilion'], 'categories': ['architecture-urban'], 'count': 4, 'min_dim': 5, 'max_dim': 12, 'max_height': 22, 'margin': 0.6, 'strategy': {'type': 'scatter', 'region': {'type': 'quadrant', 'gap': 6.8, 'max': 26.0}, 'rot': 'face_center', 'attempts': 260}},
            {'role': 'streettech', 'terms': ['충전', 'charging', '주유', 'gas', '버스', 'bus', '지하철', 'subway', 'ATM', 'kiosk', '택배함', 'locker', '자판기', 'vending'], 'count': 4, 'max_dim': 8.5, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 5.5, 'rmax': 13.0}, 'rot': 'face_center', 'attempts': 220}},
            {'role': 'holotech', 'terms': ['코어', 'core', '터미널', 'terminal', '드론', 'drone', '로봇', 'robot'], 'count': 2, 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 5.2, 'rmax': 9.0}, 'rot': 'face_center', 'attempts': 160}},
            {'role': 'streetlight', 'terms': ['가로등', 'street light', 'streetlight', 'solar street'], 'count': 4, 'max_dim': 4, 'strategy': {'type': 'slot', 'id': 'city_lights', 'slots': [[5.6, 13.0, 90.0], [-5.6, -13.0, 270.0], [13.0, -5.6, 0.0], [-13.0, 5.6, 180.0], [5.6, -20.0, 90.0], [-5.6, 20.0, 270.0], [20.0, 5.6, 0.0], [-20.0, -5.6, 180.0]], 'fallback_region': {'type': 'annulus', 'rmin': 5.0, 'rmax': 26.0}}},
            {'role': 'park', 'terms': ['벤치', 'bench', '화분', 'planter', '놀이터', 'playground', '음수대', 'fountain', '태양광', 'solar'], 'categories': ['architecture'], 'count': 3, 'max_dim': 7, 'strategy': {'type': 'scatter', 'region': {'type': 'quadrant', 'gap': 6.8, 'max': 27.0}, 'rot': 'cardinal', 'attempts': 240}},
            {'role': 'filler', 'terms': ['태양광', 'solar', '카포트', 'canopy', '캠핑', 'tent', '벤치', 'bench'], 'count': 2, 'max_dim': 7, 'strategy': {'type': 'scatter', 'region': {'type': 'quadrant', 'gap': 6.8, 'max': 27.0}, 'rot': 'cardinal', 'attempts': 240}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['태양광', 'solar', 'canopy', '캠핑', 'tent', '벤치', 'bench', '키오스크', 'kiosk', '자판기'], 'categories': ['architecture', 'props'], 'max_dim': 7, 'strategy': {'type': 'scatter', 'region': {'type': 'quadrant', 'gap': 6.8, 'max': 27.0}, 'rot': 'cardinal', 'attempts': 240}}],
    },
    'zombie-survival-map': {
        'label_ko': '좀비 생존게임 맵', 'label_en': 'Zombie Survival Map',
        'triggers': ['좀비', '생존', '폐허', '아포칼립스', 'zombie', 'survival', 'apocalypse', '포스트 아포칼립스', '황폐', '생존게임'],
        'layout': 'compound',
        'bounds': {'shape': 'rect', 'hx': 22.5, 'hz': 22.5},
        'env_key': 'overcast',
        'picks': [
            {'role': 'watchtower', 'terms': ['망루', 'watchtower'], 'categories': ['architecture'], 'count': 1, 'max_dim': 8, 'strategy': {'type': 'fixed', 'pos': [-11.6, -11.6], 'rot': 45}},
            {'role': 'shelter', 'terms': ['창고', 'warehouse', '컨테이너', 'container', '부스', 'booth', '캠핑', 'camper', '카라반', 'trailer'], 'count': 3, 'max_dim': 20, 'margin': 0.6, 'strategy': {'type': 'slot', 'id': 'zombie_shelter', 'slots': [[7.0, -10.5, 180.0], [-8.0, -11.0, 0.0], [11.5, 3.0, 270.0], [-11.5, 3.5, 90.0], [8.5, 9.5, 225.0]], 'fallback_region': {'type': 'rect', 'xmin': -12.5, 'xmax': 12.5, 'zmin': -12.5, 'zmax': 12.5}}},
            {'role': 'gate', 'terms': ['목책', 'palisade', '대문', 'gate', '울타리', 'fence'], 'categories': ['architecture'], 'count': 1, 'max_dim': 8, 'strategy': {'type': 'fixed', 'pos': [0.0, 13.6], 'rot': 180}},
            {'role': 'survival', 'terms': ['상자', 'crate', '보급', 'expedition', '팔레트', 'pallet', '덫', 'trap', '방패', 'shield', '통발', '화살', 'bow', '창', 'spear'], 'count': 4, 'max_dim': 4, 'strategy': {'type': 'scatter', 'region': {'type': 'rect', 'xmin': -12.0, 'xmax': 12.0, 'zmin': -12.0, 'zmax': 10.0}, 'rot': 'cardinal', 'attempts': 240}},
            {'role': 'campfire', 'terms': ['모닥불', 'campfire', '화덕', 'hearth'], 'count': 1, 'max_dim': 4, 'strategy': {'type': 'fixed', 'pos': [0.0, -1.5], 'rot': 0}},
            {'role': 'vehicle', 'terms': ['지게차', 'forklift', '굴삭기', 'excavator', '트럭', 'truck', '재활용', 'recycling', '소터', 'sorter', '랙', 'rack'], 'count': 3, 'max_dim': 9, 'strategy': {'type': 'scatter', 'region': {'type': 'rect', 'xmin': -12.0, 'xmax': 12.0, 'zmin': -12.0, 'zmax': 11.0}, 'rot': 'cardinal', 'attempts': 260}},
            {'role': 'deadtree', 'terms': ['자작나무', 'birch', '고목', '낙엽', '억새', '바위', 'rock', '석회암', '덤불'], 'categories': ['nature'], 'count': 3, 'max_dim': 7, 'margin': 0.7, 'strategy': {'type': 'scatter', 'region': {'type': 'outside_rect', 'xmin': -16.0, 'xmax': 16.0, 'zmin': -16.0, 'zmax': 16.0}, 'rot': 'free', 'attempts': 240}},
            {'role': 'tent', 'terms': ['텐트', 'tent', '캐노피', 'canopy'], 'count': 1, 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'rect', 'xmin': -11.0, 'xmax': 11.0, 'zmin': -11.0, 'zmax': 9.0}, 'rot': 'cardinal', 'attempts': 200}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['보급', 'expedition', 'crate', '배낭', 'pack', '침낭', '연료', 'barrel', '통'], 'max_dim': 4, 'strategy': {'type': 'scatter', 'region': {'type': 'rect', 'xmin': -12.0, 'xmax': 12.0, 'zmin': -12.0, 'zmax': 11.0}, 'rot': 'cardinal', 'attempts': 200}}],
    },
    'space-station': {
        'label_ko': '우주정거장', 'label_en': 'Space Station',
        'triggers': ['우주정거장', '우주 정거장', '우주', '정거장', '스테이션', 'space station', 'space', 'orbital', 'station', '궤도', '우주선'],
        'layout': 'station',
        'bounds': {'shape': 'circle', 'r': 15.9},
        'env_key': 'space',
        'picks': [
            {'role': 'core', 'terms': ['동력 코어', 'power core', '코어', 'core'], 'categories': ['sci-fi'], 'count': 1, 'max_dim': 4, 'strategy': {'type': 'center'}},
            {'role': 'airlock', 'terms': ['에어록', 'airlock', '해치', 'hatch'], 'categories': ['sci-fi'], 'count': 1, 'max_dim': 4, 'strategy': {'type': 'fixed', 'pos': [14.0, 0.0], 'rot': 270}},
            {'role': 'module', 'terms': ['우주', 'orbital', '모듈', 'module', '서버', 'server', '캡슐', 'pod', '의료', 'medbay', '정화', 'scrubber', '발전기', 'generator', '바이오돔', 'biodome', '크레인', 'crane', '프린터', 'printer', '로봇', 'robot', '코일', 'coil', '탐사선', 'lander', '로버', 'rover', '트레드밀', 'treadmill'], 'categories': ['sci-fi'], 'count': 8, 'max_dim': 6, 'margin': 0.6, 'strategy': {'type': 'ring_auto', 'ring': 10.4, 'count': 8, 'start_deg': 22.5}},
            {'role': 'tech', 'terms': ['터미널', 'terminal', '스캐너', 'scanner', '반물질', 'antimatter', '극저온', 'cryo', '헬멧', 'helmet', '드론', 'drone'], 'categories': ['sci-fi'], 'count': 4, 'max_dim': 2.5, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 3.8, 'rmax': 7.4}, 'rot': 'free', 'attempts': 200}},
            {'role': 'crate', 'terms': ['보급', 'expedition', 'crate', '상자', '컨테이너'], 'count': 2, 'max_dim': 3, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 3.0, 'rmax': 13.5}, 'rot': 'cardinal', 'attempts': 200}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['orbital', '모듈', 'module', '행성', 'planetary', '실험', '실린더', 'cylinder'], 'categories': ['sci-fi'], 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 4.5, 'rmax': 13.8}, 'rot': 'free', 'attempts': 200}}],
    },
    'forest-river': {
        'label_ko': '숲과 강 자연환경', 'label_en': 'Forest & River',
        'triggers': ['숲과 강', '숲과강', '숲', '강', '자연', '계곡', '호수', 'river', 'forest', 'nature', 'jungle', '정글', '숲속', '냇가', '시냇물', '숲환경', '자연환경'],
        'layout': 'nature_river',
        'bounds': {'shape': 'rect', 'hx': 27.0, 'hz': 27.0},
        'forbidden': [{'xmin': -3.0, 'xmax': 3.0, 'zmin': -30.0, 'zmax': 30.0}],
        'env_key': 'day',
        'picks': [
            {'role': 'bridge', 'terms': ['나무다리', 'footbridge', 'bridge', '다리'], 'categories': ['architecture'], 'count': 1, 'max_dim': 6, 'ignore_forbidden': True, 'strategy': {'type': 'fixed', 'pos': [0.0, 0.0], 'rot': 90}},
            {'role': 'raft', 'terms': ['뗏목', 'raft'], 'categories': ['game-props'], 'count': 1, 'max_dim': 4, 'ignore_forbidden': True, 'strategy': {'type': 'fixed', 'pos': [0.8, 8.5], 'rot': 0}},
            {'role': 'tree', 'terms': ['참나무', 'oak', '자작나무', 'birch', '대나무', 'bamboo', '소나무', 'pine', '전나무', 'fir', '올리브', 'olive', '나무', 'tree', '고목'], 'categories': ['nature'], 'count': 7, 'max_dim': 5, 'margin': 1.0, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 5.0, 'absx_max': 23.0, 'absz_max': 23.0}, 'rot': 'free', 'attempts': 260}},
            {'role': 'rock', 'terms': ['바위', 'boulder', 'rock', '암맥', '석회암', '노두'], 'categories': ['nature'], 'count': 4, 'max_dim': 5, 'margin': 0.6, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.4, 'absx_max': 23.0, 'absz_max': 23.0}, 'rot': 'free', 'attempts': 240}},
            {'role': 'plant', 'terms': ['억새', 'bush', '덤불', '고사리', 'fern', '버섯', 'mushroom', '수정', 'crystal', '징검다리', '물웅덩이', '드리프트', 'driftwood'], 'categories': ['nature'], 'count': 4, 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.2, 'absx_max': 23.0, 'absz_max': 23.0}, 'rot': 'free', 'attempts': 240}},
            {'role': 'camp', 'terms': ['모닥불', 'campfire', '텐트', 'tent', '랜턴', 'lantern', '캠핑', 'camping', '글램핑', 'glamping'], 'categories': ['props', 'architecture', 'game-props'], 'count': 2, 'max_dim': 7, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 5.5, 'absx_max': 18.0, 'absz_max': 20.0}, 'rot': 'free', 'attempts': 220}},
            {'role': 'dock', 'terms': ['선착장', 'dock', 'pier', '부두', '파일론'], 'categories': ['architecture'], 'count': 1, 'max_dim': 9, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.6, 'absx_max': 8.0, 'absz_max': 20.0}, 'rot': 'cardinal', 'attempts': 200}},
            {'role': 'fisher', 'terms': ['통발', 'fish', '낚시', 'trap'], 'categories': ['game-props'], 'count': 1, 'max_dim': 4, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.2, 'absx_max': 9.0, 'absz_max': 20.0}, 'rot': 'cardinal', 'attempts': 160}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['나무', 'tree', '바위', 'rock', '억새', 'bush', '고사리', '자작나무', '대나무'], 'max_dim': 5, 'strategy': {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.6, 'absx_max': 23.0, 'absz_max': 23.0}, 'rot': 'free', 'attempts': 220}}],
    },
    'apartment-interior': {
        'label_ko': '실사형 아파트 내부', 'label_en': 'Realistic Apartment Interior',
        'triggers': ['아파트', '실내', '인테리어', '거실', '침실', '원룸', '주택 내부', '집 안', 'apartment', 'interior', 'room', 'living room', 'indoor', 'bedroom'],
        'layout': 'interior',
        'bounds': {'shape': 'rect', 'hx': 5.05, 'hz': 4.05},
        'env_key': 'interior',
        'picks': [
            {'role': 'sofa', 'terms': ['소파', 'sofa', 'couch'], 'categories': ['furniture'], 'count': 1, 'max_dim': 3.2, 'strategy': {'type': 'interior_slot', 'prefer': [[-1.4, 1.2, 0.0], [-1.2, 0.6, 0.0], [0.6, 1.6, 180.0], [-2.2, -0.4, 90.0]]}},
            {'role': 'bed', 'terms': ['침대', 'bed'], 'categories': ['furniture'], 'count': 1, 'max_dim': 3.0, 'strategy': {'type': 'interior_slot', 'prefer': [[-3.2, -2.2, 90.0], [3.3, -2.3, 270.0], [-3.0, 0.4, 90.0]]}},
            {'role': 'diningtable', 'terms': ['식탁', 'dining table', '테이블', 'table'], 'categories': ['furniture'], 'count': 1, 'max_dim': 2.6, 'strategy': {'type': 'interior_slot', 'prefer': [[1.2, -1.9, 0.0], [-0.2, -1.6, 0.0], [2.6, 0.2, 270.0]]}},
            {'role': 'diningchair', 'terms': ['식탁 의자', 'dining chair', '오크 체어', 'oak chair', '체어', 'chair'], 'categories': ['furniture'], 'count': 2, 'max_dim': 1.2, 'strategy': {'type': 'interior_slot', 'prefer': [[1.2, -0.9, 180.0], [1.2, -2.9, 0.0], [0.2, -1.9, 270.0], [2.2, -1.9, 90.0]]}},
            {'role': 'storage', 'terms': ['옷장', 'wardrobe', '책장', 'bookshelf', 'shelf', '서랍', 'dresser', '찬장', '사이드보드', 'sideboard'], 'categories': ['furniture'], 'count': 2, 'max_dim': 2.6, 'strategy': {'type': 'interior_slot', 'prefer': [[4.55, -3.0, 270.0], [4.55, 2.6, 270.0], [-4.55, -3.2, 90.0], [3.6, -3.6, 0.0]]}},
            {'role': 'kitchen', 'terms': ['냉장고', 'refrigerator', '인덕션', 'range', '레인지', '후드', '에스프레소', 'espresso', '커피'], 'count': 2, 'max_dim': 2.0, 'strategy': {'type': 'interior_slot', 'prefer': [[-4.55, -3.1, 90.0], [-3.3, -3.62, 0.0], [-2.1, -3.62, 0.0], [4.55, -0.6, 270.0]]}},
            {'role': 'laundry', 'terms': ['세탁기', 'washing', '욕실', 'bathroom', '세면대', 'vanity'], 'count': 1, 'max_dim': 1.6, 'strategy': {'type': 'interior_slot', 'prefer': [[4.55, 3.3, 270.0], [-4.55, 2.6, 90.0], [3.6, 3.55, 180.0]]}},
            {'role': 'living', 'terms': ['모니터', 'monitor', '책상', 'desk', '조명', 'lamp', '공기청정기', 'air purifier', '에어컨', 'air conditioner'], 'count': 2, 'max_dim': 2.2, 'strategy': {'type': 'interior_slot', 'prefer': [[0.6, -3.62, 0.0], [-1.6, -3.2, 0.0], [2.4, 3.55, 180.0], [-4.55, 1.2, 90.0], [-4.55, -0.4, 90.0]]}},
            {'role': 'extra', 'terms': ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade', '라운지', 'lounge', '암체어', 'accent chair'], 'categories': ['furniture', 'props'], 'count': 1, 'max_dim': 2.0, 'strategy': {'type': 'interior_slot', 'prefer': [[-4.3, 3.2, 90.0], [4.5, 1.4, 270.0], [0.2, -3.6, 0.0]]}},
            {'role': 'table', 'terms': ['커피 테이블', 'coffee table', '테이블', 'table', '조명', 'lamp', '암체어', 'accent chair'], 'categories': ['furniture'], 'count': 1, 'max_dim': 1.8, 'strategy': {'type': 'interior_slot', 'prefer': [[-0.4, 2.0, 0.0], [0.6, 3.0, 0.0], [-2.4, 2.6, 0.0]]}},
        ],
        'fillers': [{'role': 'filler', 'terms': ['의자', 'chair', '테이블', 'table', '조명', 'lamp', '화분', 'planter', '수납', 'shelf'], 'max_dim': 1.8, 'strategy': {'type': 'interior_slot', 'prefer': []}}],
    },
    'freeform': {
        'label_ko': '자유 구성 장면', 'label_en': 'Freeform Scene',
        'triggers': [],
        'layout': 'freeform',
        'bounds': {'shape': 'rect', 'hx': 18.0, 'hz': 18.0},
        'env_key': 'day',
        'picks': [],
        'fillers': [{'role': 'filler', 'terms': ['상자', 'crate', '화분', 'planter', '랜턴', 'lantern', '의자', 'chair', '나무', 'tree', '바위', 'rock'], 'categories': ['props', 'furniture', 'nature'], 'max_dim': 4, 'strategy': {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 1.5, 'rmax': 15.0}, 'rot': 'cardinal', 'attempts': 240}}],
    },
}

# Interior wall slots: [x, z, yaw] — north wall yaw 0 (faces +Z), east 270, south 180, west 90
INTERIOR_SLOTS = [
    [-4.35, -3.62, 0.0], [-2.8, -3.62, 0.0], [-1.25, -3.62, 0.0], [0.35, -3.62, 0.0], [1.9, -3.62, 0.0], [3.45, -3.62, 0.0],
    [-4.35, 3.55, 180.0], [-2.75, 3.55, 180.0], [-1.15, 3.55, 180.0], [3.55, 3.55, 180.0],
    [-4.55, -3.1, 90.0], [-4.55, -1.7, 90.0], [-4.55, -0.3, 90.0], [-4.55, 1.1, 90.0], [-4.55, 2.5, 90.0], [-4.55, 3.45, 90.0],
    [4.55, -3.1, 270.0], [4.55, -1.7, 270.0], [4.55, -0.3, 270.0], [4.55, 1.1, 270.0], [4.55, 2.5, 270.0], [4.55, 3.45, 270.0],
    [-0.4, 2.0, 0.0], [0.8, 2.8, 0.0], [-2.2, 2.4, 0.0],
]

# Keyword groups for free natural-language extras (aliases -> catalog search terms)
KEYWORD_GROUPS = [
    {'id': 'well', 'aliases': ['우물', 'well'], 'terms': ['우물', 'well'], 'count': 1, 'categories': ['architecture']},
    {'id': 'tree', 'aliases': ['나무', 'tree', '참나무', '소나무', '자작나무', '대나무', '전나무', '올리브', 'pine', 'oak', 'birch', 'bamboo', 'fir', 'olive', '고목'], 'terms': ['나무', 'tree', '참나무', '소나무', '자작나무', '대나무', '전나무', '올리브', 'pine', 'oak', 'birch', 'bamboo', 'fir', 'olive', '고목'], 'count': 3, 'categories': ['nature']},
    {'id': 'rock', 'aliases': ['바위', '돌', '암석', 'rock', 'boulder', '수정', 'crystal'], 'terms': ['바위', 'rock', 'boulder', '암맥', '석회암', '수정', 'crystal', '노두'], 'count': 2, 'categories': ['nature']},
    {'id': 'torch', 'aliases': ['횃불', 'torch', '랜턴', 'lantern', '불빛'], 'terms': ['횃불', 'torch', '랜턴', 'lantern'], 'count': 2, 'categories': ['game-props', 'props']},
    {'id': 'campfire', 'aliases': ['모닥불', 'campfire', '화덕', 'hearth'], 'terms': ['모닥불', 'campfire', '화덕', 'hearth'], 'count': 1, 'categories': ['game-props', 'architecture']},
    {'id': 'crate', 'aliases': ['상자', 'crate', '보급품', '보급 상자', '짐'], 'terms': ['상자', 'crate', '보급', 'expedition', '팔레트', 'pallet'], 'count': 2, 'categories': ['props', 'game-props', 'architecture']},
    {'id': 'sofa', 'aliases': ['소파', 'sofa', 'couch'], 'terms': ['소파', 'sofa', 'couch'], 'count': 1, 'categories': ['furniture']},
    {'id': 'bed', 'aliases': ['침대', 'bed'], 'terms': ['침대', 'bed'], 'count': 1, 'categories': ['furniture']},
    {'id': 'table', 'aliases': ['테이블', '식탁', '책상', 'table', 'desk'], 'terms': ['테이블', '식탁', '책상', 'table', 'desk'], 'count': 1, 'categories': ['furniture']},
    {'id': 'chair', 'aliases': ['의자', 'chair'], 'terms': ['의자', 'chair'], 'count': 2, 'categories': ['furniture']},
    {'id': 'shelf', 'aliases': ['책장', '선반', '옷장', '장식장', 'shelf', 'bookshelf', 'wardrobe', 'cabinet'], 'terms': ['책장', '선반', '옷장', '장식장', 'shelf', 'bookshelf', 'wardrobe', 'cabinet'], 'count': 1, 'categories': ['furniture']},
    {'id': 'lamp', 'aliases': ['조명', '램프', '스탠드', 'lamp'], 'terms': ['조명', '램프', 'lamp', 'light'], 'count': 1},
    {'id': 'fridge', 'aliases': ['냉장고', 'refrigerator', 'fridge'], 'terms': ['냉장고', 'refrigerator', 'fridge'], 'count': 1, 'categories': ['props']},
    {'id': 'monitor', 'aliases': ['모니터', 'tv', '텔레비전'], 'terms': ['모니터', 'monitor', 'tv'], 'count': 1, 'categories': ['props', 'furniture']},
    {'id': 'car', 'aliases': ['자동차', '차량', '트럭', 'car', 'truck', 'vehicle', '카라반', '캠핑카'], 'terms': ['자동차', '트럭', '차량', 'car', 'truck', 'vehicle', '카라반', 'trailer', '지게차', 'forklift', '굴삭기', 'excavator'], 'count': 1, 'categories': ['props', 'sci-fi']},
    {'id': 'streetlight', 'aliases': ['가로등', 'streetlight', 'street light'], 'terms': ['가로등', 'street light', 'streetlight', 'solar street'], 'count': 2, 'categories': ['architecture']},
    {'id': 'warehouse', 'aliases': ['창고', 'warehouse', '격납고'], 'terms': ['창고', 'warehouse', '격납고'], 'count': 1, 'categories': ['architecture', 'architecture-urban']},
    {'id': 'tower', 'aliases': ['망루', '탑', 'watchtower', 'tower'], 'terms': ['망루', 'watchtower', 'tower', 'clocktower', '시계탑'], 'count': 1, 'categories': ['architecture']},
    {'id': 'fence', 'aliases': ['울타리', '목책', '담장', 'fence', 'palisade', '대문', 'gate'], 'terms': ['울타리', '목책', '담장', 'fence', 'palisade', 'gate', '대문'], 'count': 1, 'categories': ['architecture']},
    {'id': 'bridge', 'aliases': ['다리', '교량', 'bridge', '징검다리'], 'terms': ['나무다리', '징검다리', 'footbridge', 'bridge', '교량'], 'count': 1, 'categories': ['architecture']},
    {'id': 'tent', 'aliases': ['텐트', 'tent', '캠핑'], 'terms': ['텐트', 'tent', '캠핑', 'camping'], 'count': 1, 'categories': ['props', 'architecture']},
    {'id': 'crystal', 'aliases': ['수정', '크리스탈', 'crystal', '보석'], 'terms': ['수정', 'crystal', '보석'], 'count': 1, 'categories': ['nature', 'game-props']},
    {'id': 'robot', 'aliases': ['로봇', 'robot', '드론', 'drone'], 'terms': ['로봇', 'robot', '드론', 'drone'], 'count': 1, 'categories': ['sci-fi', 'props']},
    {'id': 'server', 'aliases': ['서버', 'server', '컴퓨터', 'computer'], 'terms': ['서버', 'server', '컴퓨터'], 'count': 1, 'categories': ['sci-fi']},
    {'id': 'power', 'aliases': ['발전기', 'generator', '배터리', 'battery', '코어', 'core', '반응로'], 'terms': ['발전기', 'generator', '배터리', 'battery', '코어', 'core', '반응로'], 'count': 1, 'categories': ['sci-fi']},
    {'id': 'airlock', 'aliases': ['에어록', 'airlock', '해치', 'hatch'], 'terms': ['에어록', 'airlock', '해치', 'hatch'], 'count': 1, 'categories': ['sci-fi']},
    {'id': 'barrel', 'aliases': ['오크통', '배럴', 'barrel', '항아리', 'jar'], 'terms': ['오크통', '배럴', 'barrel', '항아리', 'jar'], 'count': 1, 'categories': ['furniture', 'props']},
    {'id': 'bench', 'aliases': ['벤치', 'bench'], 'terms': ['벤치', 'bench'], 'count': 1, 'categories': ['architecture', 'furniture']},
    {'id': 'fountain', 'aliases': ['분수', '음수대', 'fountain'], 'terms': ['분수', '음수대', 'fountain'], 'count': 1, 'categories': ['architecture']},
    {'id': 'vending', 'aliases': ['자판기', 'vending', '키오스크', 'kiosk'], 'terms': ['자판기', 'vending', '키오스크', 'kiosk'], 'count': 1, 'categories': ['props']},
    {'id': 'horse', 'aliases': ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], 'terms': ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], 'count': 1, 'categories': ['nature']},
    {'id': 'piano', 'aliases': ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade'], 'terms': ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade'], 'count': 1, 'categories': ['props', 'furniture']},
    {'id': 'solar', 'aliases': ['태양광', 'solar', '패널', 'panel'], 'terms': ['태양광', 'solar', '패널'], 'count': 1, 'categories': ['architecture', 'props']},
]

TIME_NIGHT = ['밤', '야간', '야밤', '자정', '어두운', '어둠', 'night', 'midnight', 'dark']
TIME_DUSK = ['노을', '석양', '저녁', '해질녘', '해 질 녘', '해질 녘', '해넘이', '저녁노을', '황혼', '일몰', 'dusk', 'sunset', 'evening', 'twilight']
TIME_DAY = ['낮', '아침', '대낮', 'day', 'morning', 'noon']
WEATHER_RAIN = ['비 오는', '비오는', '소나기', '폭우', 'rain', 'rainy', 'storm']
WEATHER_SNOW = ['눈 오는', '눈오는', '눈이 오', '겨울', 'snow', 'snowy', 'winter']
WEATHER_FOG = ['안개', '연무', '자욱', 'fog', 'mist', 'foggy']
BIOME_SAND = ['사막', '모래', '해변', '바닷가', 'desert', 'sand', 'beach']
BIOME_SNOW = ['눈', '설원', '겨울', 'snow', 'winter']
SCALE_LARGE = ['크게', '대형', '넓게', '광활', 'large', 'big', 'wide', 'huge']
SCALE_SMALL = ['작게', '소형', '아담', 'compact', 'small', 'tiny']
DENSITY_DENSE = ['조밀', '빽빽', '밀집', 'dense', 'crowded']
DENSITY_SPARSE = ['여유', '한적', 'sparse', 'quiet']

ENVIRONMENTS = {
    'day': {'sky': '#b8d7ee', 'fog': '#cfe2f0', 'fog_near': 40.0, 'fog_far': 140.0, 'sun': '#fff2d8', 'sun_intensity': 1.15, 'sun_pos': [18.0, 30.0, 16.0], 'hemi_sky': '#dbe9ff', 'hemi_ground': '#6d7a62', 'hemi_intensity': 0.72, 'exposure': 1.0, 'weather': 'clear'},
    'dusk': {'sky': '#e9905e', 'fog': '#e7a075', 'fog_near': 34.0, 'fog_far': 130.0, 'sun': '#ffd0a0', 'sun_intensity': 1.05, 'sun_pos': [-24.0, 12.0, 10.0], 'hemi_sky': '#ffd9b8', 'hemi_ground': '#3a3346', 'hemi_intensity': 0.55, 'exposure': 1.0, 'weather': 'clear'},
    'overcast': {'sky': '#8f9aa3', 'fog': '#a4adb3', 'fog_near': 22.0, 'fog_far': 95.0, 'sun': '#dfe6ea', 'sun_intensity': 0.8, 'sun_pos': [12.0, 28.0, -14.0], 'hemi_sky': '#c8d1d6', 'hemi_ground': '#4a4d47', 'hemi_intensity': 0.8, 'exposure': 1.0, 'weather': 'fog'},
    'space': {'sky': '#05070f', 'fog': '#05070f', 'fog_near': 46.0, 'fog_far': 160.0, 'sun': '#fff6e8', 'sun_intensity': 1.6, 'sun_pos': [20.0, 26.0, -8.0], 'hemi_sky': '#8fb4d9', 'hemi_ground': '#141820', 'hemi_intensity': 0.45, 'exposure': 1.1, 'weather': 'clear'},
    'interior': {'sky': '#dfe7ee', 'fog': '#e3e9ee', 'fog_near': 20.0, 'fog_far': 80.0, 'sun': '#fff0d8', 'sun_intensity': 1.0, 'sun_pos': [-6.0, 9.0, -9.0], 'hemi_sky': '#fff6ea', 'hemi_ground': '#8a7a6a', 'hemi_intensity': 0.95, 'exposure': 1.05, 'weather': 'clear'},
}
NIGHT_OVERRIDE = {'sky': '#0c1424', 'fog': '#0c1424', 'fog_near': 26.0, 'fog_far': 115.0, 'sun': '#9db4ff', 'sun_intensity': 0.55, 'hemi_sky': '#324a6e', 'hemi_ground': '#141a20', 'hemi_intensity': 0.42, 'exposure': 1.05}

STOP_WORDS = set('''게임 게임용 장면 장면을 장면으로 만들어줘 만들어 생성해줘 생성해 구성해줘 구성 배치해줘 배치 좀 하나 몇개 제발 부탁 please make create generate scene build with and the a an of in on to for at by 있는 어울리는 스타일 스타일의 느낌 분위기 분위기의'''.split())


def _tokens_of(text):
    low = text.lower()
    toks = re.findall(r'[a-z0-9]+|[가-힣]+', low)
    out = []
    for t in toks:
        out.append(t)
        stripped = _strip_particle(t)
        if stripped != t and stripped:
            out.append(stripped)
    return out


def _strip_particle(tok):
    for suf in ('에서는', '으로는', '에서', '으로', '까지', '부터', '에게', '한테', '처럼', '보다', '이랑', '하고', '을', '를', '이', '가', '은', '는', '의', '에', '로', '와', '과', '도', '만'):
        if len(tok) > len(suf) + 1 and tok.endswith(suf):
            return tok[:-len(suf)]
    return tok


def _has_term(low, tokens, words):
    for w in words:
        if len(w) <= 1:
            if w in tokens:
                return True
        elif w in low:
            return True
    return False


def parse_prompt(prompt, options=None):
    options = options or {}
    prompt = (prompt or '').strip()
    low = prompt.lower()
    tokens = _tokens_of(prompt)
    tok_set = set(tokens)

    # ---- preset detection ----
    preset_id = None
    if options.get('preset') and options['preset'] in PRESETS:
        preset_id = options['preset']
    else:
        best_score = 0
        for pid in PRESET_ORDER:
            p = PRESETS[pid]
            s = 0
            for t in p['triggers']:
                if len(t) <= 1:
                    if t in tok_set:
                        s += 2
                elif t in low:
                    s += len(t) + 2
            if s > best_score:
                best_score = s
                preset_id = pid
        if not preset_id:
            preset_id = 'freeform'

    # ---- modifiers ----
    time = None
    if _has_term(low, tok_set, TIME_NIGHT):
        time = 'night'
    elif _has_term(low, tok_set, TIME_DUSK):
        time = 'dusk'
    elif _has_term(low, tok_set, TIME_DAY):
        time = 'day'

    weather = None
    if _has_term(low, tok_set, WEATHER_RAIN):
        weather = 'rain'
    elif _has_term(low, tok_set, WEATHER_SNOW):
        weather = 'snow'
    elif _has_term(low, tok_set, WEATHER_FOG):
        weather = 'fog'

    scale = 'large' if _has_term(low, tok_set, SCALE_LARGE) else ('small' if _has_term(low, tok_set, SCALE_SMALL) else 'normal')
    density = 'dense' if _has_term(low, tok_set, DENSITY_DENSE) else ('sparse' if _has_term(low, tok_set, DENSITY_SPARSE) else 'normal')

    biome = None
    if _has_term(low, tok_set, BIOME_SAND):
        biome = 'sand'
    elif _has_term(low, tok_set, BIOME_SNOW):
        biome = 'snow'

    # ---- keyword groups ----
    keywords = []
    for g in KEYWORD_GROUPS:
        hit_alias = None
        for al in g['aliases']:
            if len(al) <= 1:
                if al in tok_set:
                    hit_alias = al
                    break
            elif al in low:
                hit_alias = al
                break
        if not hit_alias:
            continue
        cnt = g['count']
        m = re.search(re.escape(hit_alias) + r'[^0-9]{0,4}(\d+)\s*(?:개|그루|채|동|대|벌|장|그릇)', low)
        if not m:
            m = re.search(r'(\d+)\s*(?:개|그루|채|동|대|벌|장|그릇)\s*' + re.escape(hit_alias), low)
        if m:
            try:
                cnt = max(1, min(12, int(m.group(1))))
            except Exception:
                pass
        keywords.append({'id': g['id'], 'alias': hit_alias, 'terms': g['terms'], 'count': cnt, 'categories': g.get('categories')})

    # ---- seed ----
    if options.get('seed') is not None:
        seed = int(options['seed']) & 0xffffffff
    else:
        seed = hash32_js(prompt + '|' + preset_id) & 0xffffffff

    # ---- asset budget ----
    max_assets = int(options.get('max_assets') or 18)
    if density == 'dense':
        max_assets += 4
    elif density == 'sparse':
        max_assets -= 4
    max_assets = max(4, min(36, max_assets))

    return {
        'prompt': prompt,
        'preset': preset_id,
        'keywords': keywords,
        'modifiers': {'time': time, 'weather': weather, 'scale': scale, 'density': density, 'biome': biome},
        'seed': seed,
        'max_assets': max_assets,
        'only_pack': bool(options.get('only_pack', False)),
    }


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------
def load_catalog(src=None, timeout=45):
    src = src or DEFAULT_CATALOG_URL
    if os.path.exists(str(src)):
        with open(src, encoding='utf-8') as f:
            return json.load(f)
    req = urllib.request.Request(src, headers={'User-Agent': '3DFreeland-SceneGenerator/%s' % VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def load_pack_index(pack_dir=None):
    p = os.path.join(pack_dir or PACK_DIR, 'pack.json')
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict) and 'assets' in d:
            return {a['id']: a for a in d['assets']}
        if isinstance(d, list):
            return {a['id']: a for a in d}
    except Exception:
        pass
    return {}


def compact_catalog(catalog, pack_index=None, only_pack=False):
    pack_index = pack_index or {}
    out = []
    for a in catalog.get('assets', []):
        sp = a.get('specs') or {}
        dm = sp.get('dimensions_m') or {}
        dl = a.get('download') or {}
        cat = a.get('category') or {}
        titles = a.get('titles') or {}
        pack = pack_index.get(a['id'])
        if only_pack and not pack:
            continue
        tags = ' '.join(a.get('tags') or [])
        doc = ' '.join([
            a['id'].replace('-', ' '), a['id'], titles.get('ko') or '', titles.get('en') or '',
            tags, cat.get('ko') or '', cat.get('en') or '', cat.get('id') or '',
        ]).lower()
        out.append({
            'id': a['id'],
            'title': titles.get('ko') or a['id'],
            'title_en': titles.get('en') or '',
            'cat': cat.get('id') or '',
            'cat_ko': cat.get('ko') or '',
            'dims': {'x': float(dm.get('x') or 0.0), 'y': float(dm.get('y') or 0.0), 'z': float(dm.get('z') or 0.0)},
            'triangles': int(sp.get('triangles') or 0),
            'quality': int((a.get('quality') or {}).get('score') or 0),
            'web_glb': dl.get('web_glb_url') or '',
            'page_url': dl.get('page_url') or '',
            'preview_url': (a.get('preview') or {}).get('image_url') or '',
            'license': (a.get('license') or {}).get('id') or 'CC BY 4.0',
            'pack': pack,
            'doc': doc,
        })
    return out


# ---------------------------------------------------------------------------
# Placement engine (mirrors the JS twin)
# ---------------------------------------------------------------------------
def _rot_half(w, d, rot_deg):
    rad = math.radians(rot_deg)
    c = abs(math.cos(rad)); s = abs(math.sin(rad))
    return ((c * w + s * d) / 2.0, (s * w + c * d) / 2.0)


def _new_state(plan, preset):
    return {
        'rng': RNG((plan['seed'] ^ 0x9E3779B9) & 0xffffffff),
        'bounds': preset['bounds'],
        'forbidden': preset.get('forbidden', []),
        'placed': [],
        'selected': set(),
        'cursors': {},
        'area': preset['bounds'].get('hx') or preset['bounds'].get('r') or 20.0,
    }


def _fits(state, x, z, hw, hd, margin, ignore_forbidden=False):
    b = state['bounds']
    if b['shape'] == 'rect':
        if abs(x) + hw > b['hx'] + 0.02 or abs(z) + hd > b['hz'] + 0.02:
            return False
    else:
        if math.hypot(x, z) + max(hw, hd) > b['r']:
            return False
    if not ignore_forbidden:
        for f in state['forbidden']:
            if (x + hw + margin > f['xmin'] and x - hw - margin < f['xmax'] and
                    z + hd + margin > f['zmin'] and z - hd - margin < f['zmax']):
                return False
    for p in state['placed']:
        if abs(x - p['x']) < hw + p['hw'] + margin and abs(z - p['z']) < hd + p['hd'] + margin:
            return False
    return True


def _sample_region(region, rng, bounds):
    t = region['type']
    if t == 'annulus':
        a = rng.next() * math.pi * 2.0
        r0, r1 = region['rmin'], region['rmax']
        r = math.sqrt(r0 * r0 + rng.next() * (r1 * r1 - r0 * r0))
        return (r * math.cos(a), r * math.sin(a))
    if t == 'rect':
        x = region['xmin'] + rng.next() * (region['xmax'] - region['xmin'])
        z = region['zmin'] + rng.next() * (region['zmax'] - region['zmin'])
        return (x, z)
    if t == 'band_x_abs':
        side = -1.0 if rng.next() < 0.5 else 1.0
        x = side * (region['absx_min'] + rng.next() * (region['absx_max'] - region['absx_min']))
        z = (rng.next() * 2.0 - 1.0) * region['absz_max']
        return (x, z)
    if t == 'quadrant':
        gap, mx = region['gap'], region['max']
        sx = -1.0 if rng.next() < 0.5 else 1.0
        sz = -1.0 if rng.next() < 0.5 else 1.0
        x = sx * (gap + rng.next() * (mx - gap))
        z = sz * (gap + rng.next() * (mx - gap))
        return (x, z)
    if t == 'outside_rect':
        hx = bounds.get('hx') or 20.0
        hz = bounds.get('hz') or 20.0
        ex0, ex1, ez0, ez1 = region['xmin'], region['xmax'], region['zmin'], region['zmax']
        for _ in range(60):
            x = (rng.next() * 2.0 - 1.0) * hx
            z = (rng.next() * 2.0 - 1.0) * hz
            if x <= ex0 or x >= ex1 or z <= ez0 or z >= ez1:
                return (x, z)
        return (hx * 0.95, hz * 0.95)
    # fallback
    a = rng.next() * math.pi * 2.0
    r = math.sqrt(rng.next()) * 12.0
    return (r * math.cos(a), r * math.sin(a))


def _rot_for(mode, x, z, rng):
    if mode == 'cardinal':
        return rng.choice([0.0, 90.0, 180.0, 270.0])
    if mode == 'free':
        return rng.next() * 360.0
    if mode == 'face_center':
        return _deg(math.atan2(-x, -z))
    return 0.0


def _commit(state, asset, role, x, z, rot):
    w, d = asset['dims']['x'], asset['dims']['y']
    hw, hd = _rot_half(w, d, rot)
    state['placed'].append({
        'id': asset['id'], 'role': role, 'x': x, 'z': z, 'rot': rot,
        'hw': hw, 'hd': hd, 'asset': asset,
    })
    state['selected'].add(asset['id'])


def _try_place(state, asset, role, strat, margin, ignore_forbidden):
    t = strat['type']
    w, d = asset['dims']['x'], asset['dims']['y']
    rng = state['rng']
    cand = []
    if t == 'center':
        cand = [(0.0, 0.0, strat.get('rot', 0.0))]
        # tiny deterministic spiral fallback
        for k in range(1, 8):
            ang = k * 60.0
            cand.append((math.cos(math.radians(ang)) * k * 0.9, math.sin(math.radians(ang)) * k * 0.9, strat.get('rot', 0.0)))
    elif t == 'fixed':
        cand = [(float(strat['pos'][0]), float(strat['pos'][1]), float(strat.get('rot', 0.0)))]
    elif t == 'ring':
        key = 'ring:%s:%s' % (role, strat.get('ring'))
        idx = state['cursors'].get(key, 0)
        angles = strat['angles']
        a = angles[idx % len(angles)]
        jit = strat.get('jitter_deg', 0.0)
        if jit:
            a += (rng.next() * 2.0 - 1.0) * jit
        r = strat['ring']
        rad = math.radians(a)
        x = math.sin(rad) * r
        z = math.cos(rad) * r
        yaw = _deg(math.atan2(-x, -z))
        state['cursors'][key] = idx + 1
        cand = [(x, z, yaw)]
    elif t == 'ring_auto':
        key = 'ring_auto:%s' % role
        idx = state['cursors'].get(key, 0)
        n = int(strat['count'])
        a = strat.get('start_deg', 0.0) + idx * (360.0 / n)
        rad = math.radians(a)
        r = strat['ring']
        x = math.sin(rad) * r
        z = math.cos(rad) * r
        yaw = _deg(math.atan2(-x, -z))
        state['cursors'][key] = idx + 1
        cand = [(x, z, yaw)]
    elif t == 'scatter':
        region = strat['region']
        rot_mode = strat.get('rot', 'cardinal')
        attempts = int(strat.get('attempts', 220))
        for _ in range(attempts):
            x, z = _sample_region(region, rng, state['bounds'])
            rot = _rot_for(rot_mode, x, z, rng)
            cand.append((x, z, rot))
    elif t == 'slot':
        key = 'slot:%s' % strat.get('id', role)
        slots = strat['slots']
        idx = state['cursors'].get(key, 0)
        for k in range(len(slots)):
            s = slots[(idx + k) % len(slots)]
            cand.append((float(s[0]), float(s[1]), float(s[2])))
        fb = strat.get('fallback_region')
        if fb:
            for _ in range(120):
                x, z = _sample_region(fb, rng, state['bounds'])
                rot = _rot_for('cardinal', x, z, rng)
                cand.append((x, z, rot))
        state['cursors'][key] = idx + 1
    elif t == 'interior_slot':
        prefer = strat.get('prefer') or []
        key = 'slot:interior'
        idx = state['cursors'].get(key, 0)
        for v in prefer:
            cand.append((float(v[0]), float(v[1]), float(v[2])))
        for k in range(len(INTERIOR_SLOTS)):
            s = INTERIOR_SLOTS[(idx + k) % len(INTERIOR_SLOTS)]
            cand.append((float(s[0]), float(s[1]), float(s[2])))
        # inside-the-room scatter fallback
        for _ in range(120):
            x = -3.4 + rng.next() * 6.8
            z = -2.4 + rng.next() * 4.8
            rot = rng.choice([0.0, 90.0, 180.0, 270.0])
            cand.append((x, z, rot))
        state['cursors'][key] = idx + 1
    else:
        return False

    if strat.get('search_radius'):
        extra = []
        for (x, z, rot) in cand[:1]:
            r = strat['search_radius']
            for ring in range(1, 5):
                for k in range(8):
                    a = k * (math.pi / 4.0) + ring * 0.35
                    extra.append((x + math.cos(a) * r * ring, z + math.sin(a) * r * ring, rot))
        cand = cand + extra

    for (x, z, rot) in cand:
        hw, hd = _rot_half(w, d, rot)
        if _fits(state, x, z, hw, hd, margin, ignore_forbidden):
            _commit(state, asset, role, x, z, rot)
            return True
    return False


def _term_hit(term, doc):
    tl = term.lower().strip()
    if not tl:
        return False
    if re.match(r'^[a-z0-9 .\-]+$', tl):
        # ASCII term: require word boundaries (avoids 'well' in 'inkwell', 'hatch' in 'thatch', 'tree' in 'street')
        if re.search(r'(?:^|[^a-z0-9])' + re.escape(tl) + r'(?:$|[^a-z0-9])', doc):
            return True
        return False
    return tl in doc


def _score_asset(a, pick, kw_bonus):
    terms = pick.get('terms') or []
    doc = a['doc']
    score = 0.0
    nt = len(terms)
    for i, t in enumerate(terms):
        tl = t.lower()
        if _term_hit(tl, doc):
            score += (nt - i) * 1.0 + 3.0
            if tl in a['id']:
                score += 0.6
    if terms and score == 0.0:
        return 0.0
    cats = pick.get('categories')
    if cats:
        if a['cat'] not in cats:
            return 0.0
        score += 1.6
    score += a['quality'] * 0.02
    if a['pack']:
        score += 2.4
    score += kw_bonus * 0.5
    return score


def _run_pick(plan, preset, assets, state, pick, count, kw_bonus=0.0):
    if count <= 0:
        return 0
    max_dim = pick.get('max_dim', 40.0)
    max_height = pick.get('max_height', 12.0 if plan['preset'] != 'future-city' else 32.0)
    margin = pick.get('margin', 0.45)
    ignore_forbidden = bool(pick.get('ignore_forbidden'))
    strat = pick['strategy']
    if plan['modifiers'].get('scale') == 'large' and pick.get('role') not in ('fence', 'gate', 'bridge'):
        margin = max(0.35, margin * 1.1)
    cands = []
    for a in assets:
        if a['id'] in state['selected']:
            continue
        if a['dims']['x'] <= 0 or a['dims']['y'] <= 0:
            continue
        if max(a['dims']['x'], a['dims']['y']) > max_dim or a['dims']['z'] > max_height:
            continue
        if pick.get('min_dim') and max(a['dims']['x'], a['dims']['y']) < pick['min_dim']:
            continue
        if not a['web_glb'] and not a['pack']:
            continue
        sc = _score_asset(a, pick, kw_bonus)
        if sc <= 0:
            continue
        cands.append((-sc, -a['quality'], a['id'], a))
    cands.sort(key=lambda t: (t[0], t[1], t[2]))
    placed_n = 0
    for _, _, _, a in cands:
        if placed_n >= count:
            break
        if len(state['placed']) >= plan['max_assets']:
            break
        if _try_place(state, a, pick['role'], strat, margin, ignore_forbidden):
            placed_n += 1
    return placed_n


def _keyword_pick(plan, kw):
    pid = plan['preset']
    if pid == 'apartment-interior':
        strat = {'type': 'interior_slot', 'prefer': []}
        max_dim = 3.0
    elif pid == 'space-station':
        strat = {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 3.6, 'rmax': 13.8}, 'rot': 'free', 'attempts': 200}
        max_dim = 6.0
    elif pid == 'forest-river':
        strat = {'type': 'scatter', 'region': {'type': 'band_x_abs', 'absx_min': 4.4, 'absx_max': 23.0, 'absz_max': 23.0}, 'rot': 'free', 'attempts': 220}
        max_dim = 6.0
    elif pid == 'future-city':
        strat = {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 5.6, 'rmax': 26.0}, 'rot': 'face_center', 'attempts': 220}
        max_dim = 10.0
    elif pid == 'zombie-survival-map':
        strat = {'type': 'scatter', 'region': {'type': 'rect', 'xmin': -12.5, 'xmax': 12.5, 'zmin': -12.5, 'zmax': 11.5}, 'rot': 'cardinal', 'attempts': 220}
        max_dim = 7.0
    elif pid == 'medieval-village':
        strat = {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 6.5, 'rmax': 19.0}, 'rot': 'face_center', 'attempts': 220}
        max_dim = 8.0
    else:
        strat = {'type': 'scatter', 'region': {'type': 'annulus', 'rmin': 1.5, 'rmax': 15.0}, 'rot': 'cardinal', 'attempts': 240}
        max_dim = 8.0
    ignore_forbidden = kw['id'] in ('bridge',) or pid == 'forest-river' and kw['id'] in ('bridge', 'raft')
    kp = {
        'role': 'kw-' + kw['id'],
        'terms': kw['terms'],
        'count': kw['count'],
        'max_dim': max_dim,
        'strategy': strat,
        'ignore_forbidden': ignore_forbidden,
    }
    if kw.get('categories'):
        kp['categories'] = kw['categories']
    return kp


def _run_selection(plan, preset, assets, state):
    kws = plan['keywords']
    kw_total = sum(k['count'] for k in kws)
    max_assets = plan['max_assets']
    kw_reserve = min(kw_total, max(2, max_assets // 3)) if kws else 0
    preset_budget = max(1, max_assets - kw_reserve)
    # 1) preset picks
    for pick in preset.get('picks', []):
        if len(state['placed']) >= preset_budget:
            break
        cnt = int(pick.get('count', 1))
        allowed = min(cnt, preset_budget - len(state['placed']))
        _run_pick(plan, preset, assets, state, pick, allowed)
    # 2) explicit prompt keywords
    for kw in kws:
        if len(state['placed']) >= max_assets:
            break
        kp = _keyword_pick(plan, kw)
        allowed = min(kw['count'], max_assets - len(state['placed']))
        _run_pick(plan, preset, assets, state, kp, allowed, kw_bonus=1.0)
    # 3) fillers
    for fp in preset.get('fillers', []):
        if len(state['placed']) >= max_assets:
            break
        _run_pick(plan, preset, assets, state, fp, max_assets - len(state['placed']))


def _build_env(plan, preset):
    env = dict(ENVIRONMENTS[preset.get('env_key', 'day')])
    mods = plan['modifiers']
    if mods.get('time') == 'night' and plan['preset'] not in ('space',):
        env.update(NIGHT_OVERRIDE)
        env['fog_near'] = 30.0 if plan['preset'] != 'apartment-interior' else 18.0
    elif mods.get('time') == 'dusk' and plan['preset'] in ('medieval-village', 'forest-river', 'zombie-survival-map', 'freeform'):
        env.update({'sky': '#e9905e', 'fog': '#e7a075', 'sun': '#ffd0a0', 'sun_intensity': 1.0, 'sun_pos': [-24.0, 12.0, 10.0]})
    if mods.get('weather') == 'rain' and plan['preset'] != 'space-station':
        env['sky'] = '#5f6c78' if mods.get('time') != 'night' else '#101826'
        env['fog'] = '#6d7a86' if mods.get('time') != 'night' else '#141c2c'
        env['sun_intensity'] = min(env['sun_intensity'], 0.6)
        env['weather'] = 'rain'
    elif mods.get('weather') == 'snow' and plan['preset'] != 'space-station':
        env['sky'] = '#cfdbe6'
        env['fog'] = '#d8e2ea'
        env['sun'] = '#eef4ff'
        env['weather'] = 'snow'
    elif mods.get('weather') == 'fog' and plan['preset'] != 'space-station':
        env['fog_near'] = 12.0
        env['fog_far'] = 55.0
        env['weather'] = 'fog'
    env['time'] = mods.get('time') or ('night' if plan['preset'] == 'space-station' else 'day')
    env['biome'] = mods.get('biome')
    return env


# ---------------------------------------------------------------------------
# Procedural geometry builders (deterministic)
# ---------------------------------------------------------------------------
def _P_box(P, name, size, pos, color, rot=0.0, material='standard'):
    P.append({'name': name, 'shape': 'box', 'size': [r3(size[0]), r3(size[1]), r3(size[2])],
              'pos': [r3(pos[0]), r3(pos[1]), r3(pos[2])], 'rot_y': r3(rot), 'color': color, 'material': material})


def _P_cyl(P, name, radius, height, pos, color, rot=0.0, material='standard', segments=20):
    P.append({'name': name, 'shape': 'cylinder', 'radius': r3(radius), 'height': r3(height),
              'pos': [r3(pos[0]), r3(pos[1]), r3(pos[2])], 'rot_y': r3(rot), 'color': color,
              'material': material, 'segments': int(segments)})


def _proc_medieval(plan, state):
    P = []
    _P_box(P, 'Ground_Grass', [44, 0.5, 44], [0, -0.25, 0], '#6f9a52')
    _P_cyl(P, 'Plaza_Cobblestone', 6.2, 0.08, [0, 0.02, 0], '#a9a291', segments=32)
    for i, (dx, dz, rot) in enumerate([(0, 14, 0), (0, -14, 0), (14, 0, 90), (-14, 0, 90)]):
        size = [3.6, 0.06, 15.4] if rot == 0 else [15.4, 0.06, 3.6]
        _P_box(P, 'Road_Dirt_%d' % (i + 1), size, [dx, 0.015, dz], '#b08a5e')
    wc = '#8d8a82'
    for sgn in (-1, 1):
        z = sgn * 21.7
        tag = 'N' if sgn < 0 else 'S'
        for sx in (-1, 1):
            _P_box(P, 'Wall_%s_%s' % (tag, 'W' if sx < 0 else 'E'), [19.6, 1.15, 0.6], [sx * 12.0, 0.575, z], wc)
        x = sgn * 21.7
        tag = 'W' if sgn < 0 else 'E'
        for sz in (-1, 1):
            _P_box(P, 'Wall_%s_%s' % (tag, 'N' if sz < 0 else 'S'), [0.6, 1.15, 19.6], [x, 0.575, sz * 12.0], wc)
    return P


def _proc_city(plan, state):
    P = []
    _P_box(P, 'Ground_Asphalt', [60, 0.5, 60], [0, -0.25, 0], '#34383d')
    _P_box(P, 'Road_Main_X', [60, 0.04, 7], [0, 0.02, 0], '#1f2226')
    _P_box(P, 'Road_Main_Z', [7, 0.04, 60], [0, 0.02, 0], '#1f2226')
    n = 0
    for k in range(-7, 8):
        if abs(k) <= 1:
            continue
        n += 1
        _P_box(P, 'Lane_X_%02d' % n, [1.7, 0.02, 0.16], [k * 4.0, 0.045, 0], '#e9e3c6')
    n = 0
    for k in range(-7, 8):
        if abs(k) <= 1:
            continue
        n += 1
        _P_box(P, 'Lane_Z_%02d' % n, [0.16, 0.02, 1.7], [0, 0.045, k * 4.0], '#e9e3c6')
    for i, (ox, oz, rot) in enumerate([(0, 5.6, 0), (0, -5.6, 0), (5.6, 0, 90), (-5.6, 0, 90)]):
        for j in range(5):
            t = (j - 2) * 1.15
            if rot == 0:
                _P_box(P, 'Crosswalk_%d_%d' % (i, j), [0.55, 0.02, 2.2], [t, 0.05, oz], '#e9e3c6')
            else:
                _P_box(P, 'Crosswalk_%d_%d' % (i, j), [2.2, 0.02, 0.55], [ox, 0.05, t], '#e9e3c6')
    _P_box(P, 'Sidewalk_N', [60, 0.1, 1.3], [0, 0.05, -4.3], '#78818a')
    _P_box(P, 'Sidewalk_S', [60, 0.1, 1.3], [0, 0.05, 4.3], '#78818a')
    _P_box(P, 'Sidewalk_W', [1.3, 0.1, 60], [-4.3, 0.05, 0], '#78818a')
    _P_box(P, 'Sidewalk_E', [1.3, 0.1, 60], [4.3, 0.05, 0], '#78818a')
    return P


def _proc_zombie(plan, state):
    P = []
    _P_box(P, 'Ground_Dirt', [46, 0.5, 46], [0, -0.25, 0], '#585c46')
    _P_box(P, 'Compound_Gravel', [29.0, 0.06, 29.0], [0, 0.02, 0], '#6b6650')
    _P_box(P, 'Road_Cracked', [6.4, 0.05, 30], [0, 0.02, -8], '#3d3d3b')
    for i, (cx, cz, ln, rot) in enumerate([(-1.2, -16, 3.2, 12), (0.8, -11, 2.6, -18), (-0.5, -5, 2.4, 8), (1.1, 1.5, 2.8, -10), (0.0, 6, 2.2, 14)]):
        _P_box(P, 'Road_Crack_%d' % (i + 1), [ln, 0.02, 0.14], [cx, 0.05, cz], '#1d1d1c', rot=rot)
    idx = 0
    steps = int(round(30.0 / 1.25)) + 1
    for si in range(steps):
        t = -15.0 + si * 1.25
        for side in range(4):
            if side == 0:
                x, z = t, -15.0
            elif side == 1:
                if abs(t) < 3.2:
                    continue
                x, z = t, 15.0
            elif side == 2:
                if abs(abs(t) - 15.0) < 1e-6:
                    continue
                x, z = -15.0, t
            else:
                if abs(abs(t) - 15.0) < 1e-6:
                    continue
                x, z = 15.0, t
            idx += 1
            _P_cyl(P, 'Palisade_Post_%03d' % idx, 0.17, 2.3, [x, 1.15, z], '#6b4b2f', segments=8)
    _P_box(P, 'Palisade_Rail_North', [30, 0.16, 0.16], [0, 1.15, -15], '#5a3e27')
    _P_box(P, 'Palisade_Rail_South_W', [11.8, 0.16, 0.16], [-9.1, 1.15, 15], '#5a3e27')
    _P_box(P, 'Palisade_Rail_South_E', [11.8, 0.16, 0.16], [9.1, 1.15, 15], '#5a3e27')
    _P_box(P, 'Palisade_Rail_West', [0.16, 0.16, 30], [-15, 1.15, 0], '#5a3e27')
    _P_box(P, 'Palisade_Rail_East', [0.16, 0.16, 30], [15, 1.15, 0], '#5a3e27')
    _P_cyl(P, 'Spawn_Pad', 1.1, 0.05, [0, 0.03, -20], '#c0392b', segments=24)
    return P


def _proc_station(plan, state):
    P = []
    _P_cyl(P, 'Platform_Deck', 16.0, 0.5, [0, -0.25, 0], '#2c343d', segments=48)
    _P_cyl(P, 'Hub_Glow_Ring', 4.55, 0.05, [0, 0.025, 0], '#2fd6c8', material='emissive', segments=40)
    _P_cyl(P, 'Hub_Core_Deck', 4.15, 0.06, [0, 0.03, 0], '#39424c', segments=40)
    _P_box(P, 'Walkway_N', [0.7, 0.04, 11.4], [0, 0.02, -9.8], '#3f4a55')
    _P_box(P, 'Walkway_S', [0.7, 0.04, 11.4], [0, 0.02, 9.8], '#3f4a55')
    _P_box(P, 'Walkway_W', [11.4, 0.04, 0.7], [-9.8, 0.02, 0], '#3f4a55')
    _P_box(P, 'Walkway_E', [11.4, 0.04, 0.7], [9.8, 0.02, 0], '#3f4a55')
    for i in range(16):
        if i in (0, 1, 15):
            continue
        a = i * 22.5
        rad = math.radians(a)
        x = math.sin(rad) * 15.75
        z = math.cos(rad) * 15.75
        _P_box(P, 'Bulkhead_%02d' % i, [5.4, 1.5, 0.4], [x, 0.9, z], '#3f4a55', rot=a)
    _P_cyl(P, 'Spawn_Pad', 1.2, 0.05, [0, 0.03, -13.2], '#2fd6c8', material='emissive', segments=24)
    return P


def _proc_forest(plan, state):
    P = []
    _P_box(P, 'Ground_Grass', [56, 0.5, 56], [0, -0.25, 0], '#5f7f48')
    _P_box(P, 'River_Bed', [5.2, 0.12, 56], [0, -0.10, 0], '#3a4a3f')
    _P_box(P, 'River_Water', [4.6, 0.06, 56], [0, 0.0, 0], '#3f8fbf', material='water')
    _P_box(P, 'River_Bank_W', [0.85, 0.14, 56], [-2.75, 0.02, 0], '#8f8a7a')
    _P_box(P, 'River_Bank_E', [0.85, 0.14, 56], [2.75, 0.02, 0], '#8f8a7a')
    for i in range(5):
        _P_cyl(P, 'Stepping_Stone_%d' % (i + 1), 0.46, 0.2, [-2.0 + i * 1.0, 0.05, 12.0], '#7a7a78', segments=12)
    _P_box(P, 'Path_East', [17.5, 0.04, 1.8], [11.5, 0.02, 0], '#9c8455')
    _P_box(P, 'Path_West', [19.0, 0.04, 1.8], [-11.9, 0.02, 0], '#9c8455')
    _P_cyl(P, 'Clearing_East', 4.4, 0.045, [13.0, 0.02, 0], '#8a7449', segments=28)
    return P


def _proc_interior(plan, state):
    P = []
    _P_box(P, 'Floor_Slab', [10.8, 0.25, 8.8], [0, -0.165, 0], '#7e6446')
    cols = ['#b98f5f', '#ad8253']
    for i in range(8):
        _P_box(P, 'Floor_Plank_%d' % (i + 1), [10.6, 0.04, 1.0], [0, -0.02, -3.57 + i * 1.02], cols[i % 2])
    _P_box(P, 'Wall_N_Bottom', [10.8, 1.0, 0.18], [0, 0.5, -4.29], '#e9e4da')
    _P_box(P, 'Wall_N_Top', [10.8, 0.7, 0.18], [0, 2.35, -4.29], '#e9e4da')
    _P_box(P, 'Wall_N_Seg_W', [2.2, 1.0, 0.18], [-4.3, 1.5, -4.29], '#e9e4da')
    _P_box(P, 'Wall_N_Seg_C', [3.2, 1.0, 0.18], [0.0, 1.5, -4.29], '#e9e4da')
    _P_box(P, 'Wall_N_Seg_E', [2.2, 1.0, 0.18], [4.3, 1.5, -4.29], '#e9e4da')
    _P_box(P, 'Wall_S_Left', [6.5, 2.7, 0.18], [-2.15, 1.35, 4.29], '#e9e4da')
    _P_box(P, 'Wall_S_Right', [3.3, 2.7, 0.18], [3.75, 1.35, 4.29], '#e9e4da')
    _P_box(P, 'Wall_S_Header', [1.0, 0.6, 0.18], [1.6, 2.4, 4.29], '#e9e4da')
    _P_box(P, 'Wall_W', [0.18, 2.7, 8.58], [-5.29, 1.35, 0], '#e9e4da')
    _P_box(P, 'Wall_E_Bottom', [0.18, 1.0, 8.58], [5.29, 0.5, 0], '#e9e4da')
    _P_box(P, 'Wall_E_Top', [0.18, 0.7, 8.58], [5.29, 2.35, 0], '#e9e4da')
    _P_box(P, 'Wall_E_Seg_N', [0.18, 1.0, 2.09], [5.29, 1.5, -3.245], '#e9e4da')
    _P_box(P, 'Wall_E_Seg_S', [0.18, 1.0, 4.89], [5.29, 1.5, 1.845], '#e9e4da')
    _P_box(P, 'Window_N_W', [1.6, 1.0, 0.05], [-2.4, 1.5, -4.29], '#bfe0f0', material='glass')
    _P_box(P, 'Window_N_E', [1.6, 1.0, 0.05], [2.4, 1.5, -4.29], '#bfe0f0', material='glass')
    _P_box(P, 'Window_E', [0.05, 1.0, 1.6], [5.29, 1.5, -1.4], '#bfe0f0', material='glass')
    _P_box(P, 'Door_Frame_L', [0.09, 2.1, 0.24], [1.06, 1.05, 4.29], '#6b4f3a')
    _P_box(P, 'Door_Frame_R', [0.09, 2.1, 0.24], [2.14, 1.05, 4.29], '#6b4f3a')
    _P_box(P, 'Door_Frame_T', [1.17, 0.09, 0.24], [1.6, 2.145, 4.29], '#6b4f3a')
    _P_box(P, 'Baseboard_N', [10.4, 0.1, 0.04], [0, 0.05, -4.18], '#d5cdbf')
    _P_box(P, 'Baseboard_S_W', [6.3, 0.1, 0.04], [-2.25, 0.05, 4.18], '#d5cdbf')
    _P_box(P, 'Baseboard_S_E', [3.2, 0.1, 0.04], [3.8, 0.05, 4.18], '#d5cdbf')
    _P_box(P, 'Baseboard_W', [0.04, 0.1, 8.3], [-5.18, 0.05, 0], '#d5cdbf')
    _P_box(P, 'Baseboard_E', [0.04, 0.1, 8.3], [5.18, 0.05, 0], '#d5cdbf')
    _P_box(P, 'Rug_Living', [3.4, 0.02, 2.4], [0.4, 0.01, 0.6], '#7d5b4e')
    return P


def _proc_freeform(plan, state):
    P = []
    ground = '#6f9a52'
    if plan['modifiers'].get('biome') == 'snow':
        ground = '#dfe8ee'
    elif plan['modifiers'].get('biome') == 'sand':
        ground = '#c9b481'
    _P_box(P, 'Ground', [40, 0.5, 40], [0, -0.25, 0], ground)
    _P_box(P, 'Path', [40, 0.04, 2.4], [0, 0.02, 0], '#9c8455')
    n = 0
    for i in range(-2, 3):
        for (x, z) in [(i * 8.0, -19.2), (i * 8.0, 19.2), (-19.2, i * 8.0), (19.2, i * 8.0)]:
            n += 1
            _P_box(P, 'Border_Stone_%02d' % n, [1.6, 0.5, 0.9], [x, 0.25, z], '#8f8a7a')
    return P


_PROC_BUILDERS = {
    'medieval-village': _proc_medieval,
    'future-city': _proc_city,
    'zombie-survival-map': _proc_zombie,
    'space-station': _proc_station,
    'forest-river': _proc_forest,
    'apartment-interior': _proc_interior,
    'freeform': _proc_freeform,
}


def _proc_triangles(p):
    if p['shape'] == 'box':
        return 12
    return int(p.get('segments', 16)) * 4


# ---------------------------------------------------------------------------
# Scene generation (manifest)
# ---------------------------------------------------------------------------
def generate_scene(prompt, options=None, catalog=None, pack_index=None, include_glb=False,
                   pack_dir=None, pack_loader=None, catalog_src=None):
    options = dict(options or {})
    if catalog is None:
        catalog = load_catalog(options.get('catalog_path') or catalog_src or DEFAULT_CATALOG_URL)
    if pack_index is None:
        pack_index = load_pack_index(pack_dir)
    only_pack = bool(options.get('only_pack', False))
    plan = parse_prompt(prompt, options)
    preset = PRESETS[plan['preset']]
    assets = compact_catalog(catalog, pack_index, only_pack=only_pack)
    state = _new_state(plan, preset)
    _run_selection(plan, preset, assets, state)

    # scale modifier: small templates scale down props a bit (kept in manifest; geometry scale)
    scale_factor = 1.0
    if plan['modifiers'].get('scale') == 'large':
        scale_factor = 1.15
    elif plan['modifiers'].get('scale') == 'small':
        scale_factor = 0.85

    placed_assets = []
    tri_pack = 0
    tri_catalog = 0
    for p in state['placed']:
        a = p['asset']
        pack = a['pack']
        tri_catalog += a['triangles']
        tri_pack += (pack.get('triangles') if pack else a['triangles'])
        placed_assets.append({
            'id': a['id'], 'title': a['title'], 'title_en': a['title_en'], 'role': p['role'],
            'category': a['cat'], 'position': [r3(p['x']), 0.0, r3(p['z'])], 'rotation_y_deg': r3(p['rot']),
            'scale': r3(scale_factor), 'footprint_m': [r3(a['dims']['x']), r3(a['dims']['y'])], 'height_m': r3(a['dims']['z']),
            'dimensions_m': {'x': a['dims']['x'], 'y': a['dims']['y'], 'z': a['dims']['z']},
            'catalog_triangles': a['triangles'], 'quality': a['quality'], 'license': a['license'],
            'page_url': a['page_url'], 'preview_url': a['preview_url'],
            'pack': ({'file': 'scene_generator/pack/%s.glb' % a['id'], 'bytes': pack.get('bytes'), 'triangles': pack.get('triangles')} if pack else None),
            'geometry_source': ('pack' if pack else 'catalog-web-glb'),
        })
    proc = _PROC_BUILDERS[plan['preset']](plan, state)
    env = _build_env(plan, preset)

    xs, ys, zs = [], [], []
    for a in placed_assets:
        rr = max(a['footprint_m'][0], a['footprint_m'][1]) / 2.0
        xs += [a['position'][0] - rr, a['position'][0] + rr]
        zs += [a['position'][2] - rr, a['position'][2] + rr]
        ys.append(a['position'][1] + a['height_m'] * a.get('scale', 1.0))
    for p in proc:
        if p.get('shape') == 'box':
            hx, hy, hz = p['size'][0] / 2.0, p['size'][1] / 2.0, p['size'][2] / 2.0
        else:
            hx = hz = p.get('radius', 0.0)
            hy = p.get('height', 0.0) / 2.0
        ry = abs(float(p.get('rot_y') or 0.0)) % 180.0
        if 45.0 < ry < 135.0:
            hx, hz = hz, hx
        xs += [p['pos'][0] - hx, p['pos'][0] + hx]
        zs += [p['pos'][2] - hz, p['pos'][2] + hz]
        ys.append(p['pos'][1] + hy)
    bounds = {
        'min': [r3(min(xs)), r3(min(0.0, min(ys))), r3(min(zs))],
        'max': [r3(max(xs)), r3(max(ys)), r3(max(zs))],
    } if xs and zs else None

    proc_tris = sum(_proc_triangles(p) for p in proc)
    manifest = {
        'schema': SCHEMA,
        'generated_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'engine': {'name': '3DFreeland Scene Generator', 'version': VERSION},
        'prompt': plan['prompt'],
        'preset': {'id': plan['preset'], 'label': preset['label_ko'], 'label_en': preset['label_en'], 'layout': preset['layout']},
        'parsed': {
            'keywords': [{'id': k['id'], 'alias': k['alias'], 'count': k['count'], 'terms': k['terms']} for k in plan['keywords']],
            'modifiers': plan['modifiers'],
        },
        'seed': plan['seed'],
        'coordinate_system': {'up': '+Y', 'forward': '+Z', 'unit': 'meter', 'floor_plane': 'y=0 (glTF Y-up; equals Blender z=0)', 'rotation': 'rotation_y_deg around +Y'},
        'environment': env,
        'assets': placed_assets,
        'procedural': proc,
        'stats': {
            'asset_count': len(placed_assets),
            'procedural_count': len(proc),
            'triangles_estimate': tri_pack + proc_tris,
            'catalog_triangles': tri_catalog,
            'procedural_triangles': proc_tris,
            'bounds': bounds,
        },
        'attribution': ATTRIBUTION,
        'license': LICENSE_TEXT,
    }
    result = {'manifest': manifest, 'glb': None, 'glb_info': None}
    if include_glb:
        loader = pack_loader or (lambda aid: default_pack_loader(aid, pack_dir))
        glb, info = write_scene_glb(manifest, loader, allow_remote=bool(options.get('allow_remote_assets', True)), catalog_catalog=catalog)
        result['glb'] = glb
        result['glb_info'] = info
    return result


# ---------------------------------------------------------------------------
# Pack loader
# ---------------------------------------------------------------------------
def default_pack_loader(asset_id, pack_dir=None, allow_remote=True, cache_dir=None):
    pd = pack_dir or PACK_DIR
    p = os.path.join(pd, asset_id + '.glb')
    if os.path.exists(p):
        with open(p, 'rb') as f:
            return f.read()
    if allow_remote:
        cd = cache_dir or os.path.join(tempfile.gettempdir(), 'df_scene_pack_cache')
        os.makedirs(cd, exist_ok=True)
        cp = os.path.join(cd, asset_id + '.glb')
        if os.path.exists(cp):
            with open(cp, 'rb') as f:
                return f.read()
        try:
            url = PACK_RAW_BASE + '/' + asset_id + '.glb'
            req = urllib.request.Request(url, headers={'User-Agent': '3DFreeland-SceneGenerator/%s' % VERSION})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            if data[:4] == b'glTF':
                with open(cp, 'wb') as f:
                    f.write(data)
                return data
        except Exception:
            return None
    return None


# ---------------------------------------------------------------------------
# Minimal GLB reader / writer + merger (glTF 2.0 binary)
# ---------------------------------------------------------------------------
def parse_glb_bytes(data):
    if len(data) < 20 or data[:4] != b'glTF':
        raise ValueError('not a GLB file')
    version, length = struct.unpack('<II', data[4:12])
    off = 12
    gltf = None
    binb = b''
    while off + 8 <= len(data):
        clen, ctype = struct.unpack('<II', data[off:off + 8])
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode('utf-8'))
        elif ctype == 0x004E4942:
            binb = chunk
    if gltf is None:
        raise ValueError('GLB has no JSON chunk')
    return gltf, binb


def build_glb_bytes(gltf, binb):
    jb = json.dumps(gltf, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    jb += b' ' * ((4 - len(jb) % 4) % 4)
    binb = bytes(binb) + b'\x00' * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(binb)
    out = bytearray()
    out += struct.pack('<4sII', b'glTF', 2, total)
    out += struct.pack('<II', len(jb), 0x4E4F534A) + jb
    if len(binb) > 0:
        out += struct.pack('<II', len(binb), 0x004E4942) + binb
    return bytes(out)


def _hex_rgb(h):
    h = h.lstrip('#')
    return [round(int(h[i:i + 2], 16) / 255.0, 4) for i in (0, 2, 4)]


def _box_arrays(sx, sy, sz):
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    faces = [
        ((1, 0, 0), (hx, -hy, hz), (0, 0, -sz), (0, sy, 0)),
        ((-1, 0, 0), (-hx, -hy, -hz), (0, 0, sz), (0, sy, 0)),
        ((0, 1, 0), (-hx, hy, hz), (sx, 0, 0), (0, 0, -sz)),
        ((0, -1, 0), (-hx, -hy, -hz), (sx, 0, 0), (0, 0, sz)),
        ((0, 0, 1), (-hx, -hy, hz), (sx, 0, 0), (0, sy, 0)),
        ((0, 0, -1), (hx, -hy, -hz), (-sx, 0, 0), (0, sy, 0)),
    ]
    pos, nrm, idx = [], [], []
    for fi, (n, p0, du, dv) in enumerate(faces):
        base = fi * 4
        for (a, b) in ((0, 0), (1, 0), (1, 1), (0, 1)):
            pos.append((p0[0] + du[0] * a + dv[0] * b, p0[1] + du[1] * a + dv[1] * b, p0[2] + du[2] * a + dv[2] * b))
            nrm.append(n)
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return pos, nrm, idx


def _cyl_arrays(radius, height, seg):
    h = height / 2.0
    pos, nrm, idx = [], [], []
    for i in range(seg):
        a = 2.0 * math.pi * i / seg
        x, z = math.cos(a) * radius, math.sin(a) * radius
        pos.append((x, -h, z)); nrm.append((math.cos(a), 0.0, math.sin(a)))
        pos.append((x, h, z)); nrm.append((math.cos(a), 0.0, math.sin(a)))
    for i in range(seg):
        j = (i + 1) % seg
        b0, t0 = 2 * i, 2 * i + 1
        b1, t1 = 2 * j, 2 * j + 1
        idx += [b0, t1, b1, b0, t0, t1]
    # caps
    top_c = len(pos)
    pos.append((0.0, h, 0.0)); nrm.append((0.0, 1.0, 0.0))
    top_ring = len(pos)
    for i in range(seg):
        a = 2.0 * math.pi * i / seg
        pos.append((math.cos(a) * radius, h, math.sin(a) * radius)); nrm.append((0.0, 1.0, 0.0))
    for i in range(seg):
        j = (i + 1) % seg
        idx += [top_c, top_ring + j, top_ring + i]
    bot_c = len(pos)
    pos.append((0.0, -h, 0.0)); nrm.append((0.0, -1.0, 0.0))
    bot_ring = len(pos)
    for i in range(seg):
        a = 2.0 * math.pi * i / seg
        pos.append((math.cos(a) * radius, -h, math.sin(a) * radius)); nrm.append((0.0, -1.0, 0.0))
    for i in range(seg):
        j = (i + 1) % seg
        idx += [bot_c, bot_ring + i, bot_ring + j]
    return pos, nrm, idx


class SceneGlbBuilder:
    def __init__(self, name='3DFreeland Scene'):
        self.gltf = {
            'asset': {'version': '2.0', 'generator': '3DFreeland Scene Generator %s' % VERSION},
            'scene': 0,
            'scenes': [{'name': name, 'nodes': []}],
            'nodes': [], 'meshes': [], 'materials': [], 'accessors': [], 'bufferViews': [],
            'buffers': [{'byteLength': 0}],
        }
        self.bin = bytearray()
        self.mat_cache = {}
        self.extensions_used = set()
        self.missing_assets = []

    # -- low level ---------------------------------------------------------
    def _add_bv(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        bv = {'buffer': 0, 'byteOffset': off, 'byteLength': len(data)}
        if target is not None:
            bv['target'] = target
        self.gltf['bufferViews'].append(bv)
        return len(self.gltf['bufferViews']) - 1

    def _add_accessor(self, arr, comp_type, typ, count, minmax=None, target=None):
        import array as _array
        if comp_type == 5126:
            data = _array.array('f', arr).tobytes()
        elif comp_type == 5123:
            data = _array.array('H', arr).tobytes()
        elif comp_type == 5125:
            data = _array.array('I', arr).tobytes()
        else:
            data = bytes(arr)
        bv = self._add_bv(data, target)
        acc = {'bufferView': bv, 'componentType': comp_type, 'count': count, 'type': typ}
        if minmax:
            acc['min'], acc['max'] = minmax
        self.gltf['accessors'].append(acc)
        return len(self.gltf['accessors']) - 1

    def _material_for(self, color, material):
        key = (color.lower(), material)
        if key in self.mat_cache:
            return self.mat_cache[key]
        rgb = _hex_rgb(color)
        name = 'M_%s_%s' % (material, color.lstrip('#').upper())
        if material == 'emissive':
            mat = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': rgb + [1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.5},
                   'emissiveFactor': rgb}
        elif material == 'water':
            mat = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': rgb + [1.0], 'metallicFactor': 0.05, 'roughnessFactor': 0.12}}
        elif material == 'glass':
            mat = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': rgb + [0.45], 'metallicFactor': 0.0, 'roughnessFactor': 0.05},
                   'alphaMode': 'BLEND', 'doubleSided': True}
        else:
            mat = {'name': name, 'pbrMetallicRoughness': {'baseColorFactor': rgb + [1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.9}}
        self.gltf['materials'].append(mat)
        self.mat_cache[key] = len(self.gltf['materials']) - 1
        return self.mat_cache[key]

    # -- procedural --------------------------------------------------------
    def add_procedural(self, item):
        if item['shape'] == 'box':
            pos, nrm, idx = _box_arrays(*item['size'])
        else:
            pos, nrm, idx = _cyl_arrays(item['radius'], item['height'], int(item.get('segments', 20)))
        pflat = [r5(c) for xyz in pos for c in xyz]
        nflat = [r5(c) for xyz in nrm for c in xyz]
        xs = [p[0] for p in pos]; ys = [p[1] for p in pos]; zs = [p[2] for p in pos]
        acc_pos = self._add_accessor(pflat, 5126, 'VEC3', len(pos), [[r5(min(xs)), r5(min(ys)), r5(min(zs))], [r5(max(xs)), r5(max(ys)), r5(max(zs))]], 34962)
        acc_nrm = self._add_accessor(nflat, 5126, 'VEC3', len(nrm), None, 34962)
        if len(pos) < 65536:
            acc_idx = self._add_accessor(idx, 5123, 'SCALAR', len(idx), None, 34963)
        else:
            acc_idx = self._add_accessor(idx, 5125, 'SCALAR', len(idx), None, 34963)
        mat = self._material_for(item['color'], item.get('material', 'standard'))
        self.gltf['meshes'].append({'name': item['name'], 'primitives': [{
            'attributes': {'POSITION': acc_pos, 'NORMAL': acc_nrm}, 'indices': acc_idx, 'material': mat, 'mode': 4,
        }]})
        mesh_idx = len(self.gltf['meshes']) - 1
        node = {'name': item['name'], 'mesh': mesh_idx,
                'translation': [float(item['pos'][0]), float(item['pos'][1]), float(item['pos'][2])]}
        if item.get('rot_y'):
            node['rotation'] = _quat_y(item['rot_y'])
        self.gltf['nodes'].append(node)
        self.gltf['scenes'][0]['nodes'].append(len(self.gltf['nodes']) - 1)

    # -- asset merge -------------------------------------------------------
    def add_asset_glb(self, data, placement):
        src_gltf, src_bin = parse_glb_bytes(data)
        for ext in src_gltf.get('extensionsUsed', []) or []:
            self.extensions_used.add(ext)
        base_off = len(self.bin)
        self.bin += src_bin
        while len(self.bin) % 4:
            self.bin.append(0)

        bv_base = len(self.gltf['bufferViews'])
        for bv in src_gltf.get('bufferViews', []):
            nb = dict(bv)
            nb['buffer'] = 0
            nb['byteOffset'] = int(bv.get('byteOffset', 0)) + base_off
            self.gltf['bufferViews'].append(nb)

        acc_base = len(self.gltf['accessors'])
        for a in src_gltf.get('accessors', []):
            na = json.loads(json.dumps(a))
            if 'bufferView' in na:
                na['bufferView'] = na['bufferView'] + bv_base
            self.gltf['accessors'].append(na)

        img_base = len(self.gltf.get('images', []))
        if src_gltf.get('images'):
            self.gltf.setdefault('images', [])
            for im in src_gltf['images']:
                ni = json.loads(json.dumps(im))
                if 'bufferView' in ni:
                    ni['bufferView'] = ni['bufferView'] + bv_base
                self.gltf['images'].append(ni)

        smp_base = len(self.gltf.get('samplers', []))
        if src_gltf.get('samplers'):
            self.gltf.setdefault('samplers', [])
            self.gltf['samplers'].extend(json.loads(json.dumps(src_gltf['samplers'])))

        if src_gltf.get('textures'):
            self.gltf.setdefault('textures', [])
            for t in src_gltf['textures']:
                nt = json.loads(json.dumps(t))
                if 'source' in nt and isinstance(nt['source'], int):
                    nt['source'] += img_base
                if 'sampler' in nt and isinstance(nt['sampler'], int):
                    nt['sampler'] += smp_base
                self.gltf['textures'].append(nt)

        mat_base = len(self.gltf.get('materials', []))
        if src_gltf.get('materials'):
            self.gltf.setdefault('materials', [])
            for m in src_gltf['materials']:
                nm = json.loads(json.dumps(m))
                if isinstance(nm.get('name'), str):
                    nm['name'] = placement['asset_id'] + '__' + nm['name']
                self.gltf['materials'].append(nm)

        mesh_base = len(self.gltf.get('meshes', []))
        for me in src_gltf.get('meshes', []):
            nme = json.loads(json.dumps(me))
            for pr in nme.get('primitives', []):
                attrs = pr.get('attributes', {})
                for k in list(attrs.keys()):
                    if isinstance(attrs[k], int):
                        attrs[k] += acc_base
                if 'indices' in pr and isinstance(pr['indices'], int):
                    pr['indices'] += acc_base
                if 'material' in pr and isinstance(pr['material'], int):
                    pr['material'] += mat_base
                pr.pop('targets', None)
            self.gltf['meshes'].append(nme)

        node_base = len(self.gltf['nodes'])
        for nd in src_gltf.get('nodes', []):
            nnd = json.loads(json.dumps(nd))
            if 'mesh' in nnd and isinstance(nnd['mesh'], int):
                nnd['mesh'] += mesh_base
            if 'children' in nnd:
                nnd['children'] = [c + node_base for c in nnd['children']]
            nnd.pop('skin', None)
            nnd.pop('camera', None)
            self.gltf['nodes'].append(nnd)
        src_scene = (src_gltf.get('scenes') or [{}])[src_gltf.get('scene', 0) or 0]
        roots = [r + node_base for r in (src_scene.get('nodes') or [])]
        group = {
            'name': 'Asset__%s__%s' % (placement['role'], placement['asset_id']),
            'children': roots,
            'translation': [float(placement['position'][0]), 0.0, float(placement['position'][2])],
            'rotation': _quat_y(placement['rotation_y_deg']),
            'scale': [float(placement['scale']), float(placement['scale']), float(placement['scale'])],
            'extras': {
                'asset_id': placement['asset_id'], 'role': placement['role'], 'title': placement['title'],
                'license': placement['license'], 'source': placement['page_url'], 'attribution': ATTRIBUTION,
            },
        }
        self.gltf['nodes'].append(group)
        self.gltf['scenes'][0]['nodes'].append(len(self.gltf['nodes']) - 1)

    def finish(self, extras=None):
        g = self.gltf
        if self.extensions_used:
            g['extensionsUsed'] = sorted(self.extensions_used)
        if not g.get('images'):
            g.pop('images', None)
        if not g.get('textures'):
            g.pop('textures', None)
        if not g.get('samplers'):
            g.pop('samplers', None)
        if extras:
            g['scenes'][0]['extras'] = extras
        self.bin = bytes(self.bin) + b'\x00' * ((4 - len(self.bin) % 4) % 4)
        g['buffers'][0]['byteLength'] = len(self.bin)
        return build_glb_bytes(g, self.bin)


def write_scene_glb(manifest, pack_loader=None, allow_remote=True, catalog_catalog=None):
    b = SceneGlbBuilder('3DFreeland_Scene_%s' % manifest['preset']['id'])
    for item in manifest['procedural']:
        b.add_procedural(item)
    missing = []
    embedded = 0
    for a in manifest['assets']:
        data = None
        if pack_loader:
            try:
                data = pack_loader(a['id'])
            except Exception:
                data = None
        if data is None:
            missing.append(a['id'])
            continue
        try:
            b.add_asset_glb(data, {
                'asset_id': a['id'], 'role': a['role'], 'title': a['title'], 'license': a['license'],
                'page_url': a['page_url'], 'position': a['position'], 'rotation_y_deg': a['rotation_y_deg'], 'scale': a['scale'],
            })
            embedded += 1
        except Exception as e:
            missing.append(a['id'])
    if missing:
        b.missing_assets = missing
    glb = b.finish(extras={
        'prompt': manifest['prompt'], 'preset': manifest['preset']['id'], 'seed': manifest['seed'],
        'license': manifest['license'], 'attribution': manifest['attribution'],
        'assets_embedded': embedded, 'assets_missing': missing,
        'schema': manifest['schema'], 'engine': manifest['engine']['version'],
    })
    info = {
        'bytes': len(glb), 'sha256': hashlib.sha256(glb).hexdigest(), 'magic': glb[:4].decode('ascii'),
        'version': 2, 'assets_embedded': embedded, 'assets_missing': missing,
        'procedural_count': len(manifest['procedural']),
        'nodes': len(b.gltf['nodes']), 'meshes': len(b.gltf['meshes']), 'materials': len(b.gltf['materials']),
        'images': len(b.gltf.get('images', [])), 'textures': len(b.gltf.get('textures', [])),
    }
    return glb, info


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli():
    import argparse
    ap = argparse.ArgumentParser(description='3DFreeland AI Scene Generator (natural language -> GLB scene)')
    ap.add_argument('prompt', help='자연어 장면 설명 (예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루")')
    ap.add_argument('--preset', choices=list(PRESETS.keys()))
    ap.add_argument('--seed', type=int)
    ap.add_argument('--max-assets', type=int, default=18)
    ap.add_argument('--out', help='출력 .glb 경로')
    ap.add_argument('--manifest', help='출력 배치 매니페스트 .json 경로')
    ap.add_argument('--catalog', help='assets.json 경로 또는 URL')
    ap.add_argument('--pack-dir', help='pack 디렉터리 (기본 scene_generator/pack)')
    ap.add_argument('--no-glb', action='store_true')
    a = ap.parse_args()
    res = generate_scene(a.prompt, {'preset': a.preset, 'seed': a.seed, 'max_assets': a.max_assets, 'allow_remote_assets': False},
                         include_glb=not a.no_glb, pack_dir=a.pack_dir, catalog_src=a.catalog)
    m = res['manifest']
    print('preset:', m['preset']['id'], '| assets:', m['stats']['asset_count'], '| procedural:', m['stats']['procedural_count'], '| seed:', m['seed'])
    for x in m['assets']:
        print('  -', x['role'], x['id'], x['position'], x['rotation_y_deg'])
    if a.out and res['glb'] is not None:
        with open(a.out, 'wb') as f:
            f.write(res['glb'])
        print('GLB written:', a.out, res['glb_info'])
    if a.manifest:
        with open(a.manifest, 'w', encoding='utf-8') as f:
            json.dump(m, f, ensure_ascii=False, indent=2)
        print('manifest written:', a.manifest)


if __name__ == '__main__':
    _cli()
