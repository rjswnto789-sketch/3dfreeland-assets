// 3DFreeland AI Scene Generator — JavaScript engine (browser + Node ESM, no dependencies).
// Mirror of scene_generator/scene_generator.py: identical prompt parsing, catalog selection,
// collision-free layout and procedural environment spec (parity-tested with Node).
//
// Used by the browser page /p/ai-scene-generator.html (Three.js preview + GLTFExporter) and Node tests.
// The page inlines this module (its leading "export " keywords are stripped at build time).

export const VERSION = '1.0.0';
export const SCHEMA = '3dfreeland.scene-generator/1.0';
export const RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main';
export const DEFAULT_CATALOG_URL = RAW_BASE + '/api/v1/assets.json';
export const PACK_BASE = RAW_BASE + '/scene_generator/pack';
export const PACK_INDEX_URL = PACK_BASE + '/pack.json';
export const LICENSE_TEXT = 'CC BY 4.0 — 3DFreeland (최건주)';
export const ATTRIBUTION = '3DFreeland — https://hanpan-rest-arcade.blogspot.com/';
export const PRESET_ORDER = ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior'];

export const PRESETS = {
  'medieval-village': {
    label_ko: '중세 마을', label_en: 'Medieval Village',
    triggers: ['중세 마을', '중세마을', '중세', '마을', 'medieval', 'village', '성채', '성곽', '기사단', 'middle ages'],
    layout: 'ring_village',
    bounds: { shape: 'rect', hx: 22.0, hz: 22.0 },
    env_key: 'day',
    example: '중세 마을, 우물과 대장간, 밤, 나무 4그루',
    picks: [
      { role: 'landmark', terms: ['우물', 'well', '대장간', 'forge', '물레방아', 'waterwheel', '곡물 창고', 'granary'], count: 1, max_dim: 9, strategy: { type: 'center' } },
      { role: 'building', terms: ['오두막', 'shelter', '쉘터', '훈제실', 'smokehouse', '가마', 'kiln', '한옥', 'pavilion', '정자', '대장간', 'forge'], categories: ['architecture'], count: 4, max_dim: 8, strategy: { type: 'ring', ring: 11.5, angles: [-45, 45, 135, 225], jitter_deg: 7 } },
      { role: 'gate', terms: ['대문', 'gate', '돌담', 'wall', '목책', 'palisade'], categories: ['architecture'], count: 1, max_dim: 8, strategy: { type: 'fixed', pos: [0.0, 17.5], rot: 180 } },
      { role: 'torch', terms: ['횃불', 'torch'], count: 2, max_dim: 4, margin: 0.35, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 6.8, rmax: 12.0 }, rot: 'face_center', attempts: 160 } },
      { role: 'campfire', terms: ['모닥불', 'campfire', '화덕', 'hearth'], count: 1, max_dim: 5, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 7.5, rmax: 11.0 }, rot: 'free', attempts: 160 } },
      { role: 'prop', terms: ['상자', 'crate', '항아리', 'jar', '바구니', 'basket', '오크통', 'barrel'], count: 3, max_dim: 4, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 6.5, rmax: 14.0 }, rot: 'cardinal', attempts: 160 } },
      { role: 'tree', terms: ['참나무', 'oak', '올리브', 'olive', '나무', 'tree', '고목', '소나무', '자작나무', '전나무', 'fir', '대나무', 'bamboo', 'pine'], categories: ['nature'], count: 5, max_dim: 6, margin: 0.8, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 13.5, rmax: 20.0 }, rot: 'free', attempts: 200 } },
      { role: 'extras', terms: ['파고라', 'pergola', '아치', 'arch', '창고', 'granary', '오두막', '쉘터', '한옥', 'pavilion'], categories: ['architecture'], count: 2, max_dim: 8, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 14.0, rmax: 19.0 }, rot: 'face_center', attempts: 200 } },
      { role: 'animal', terms: ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], categories: ['nature'], count: 1, max_dim: 3, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 7.0, rmax: 10.0 }, rot: 'free', attempts: 120 } },
    ],
    fillers: [{ role: 'filler', terms: ['가마', 'kiln', '훈제실', 'smokehouse', '물레방아', 'waterwheel', '곡물 창고', 'granary', '장작', '통나무'], categories: ['architecture'], max_dim: 8, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 9.0, rmax: 18.0 }, rot: 'face_center', attempts: 200 } }],
  },
  'future-city': {
    label_ko: '미래 도시', label_en: 'Future City',
    triggers: ['미래 도시', '미래도시', '미래', '도시', '사이버펑크', 'future city', 'future', 'cyberpunk', 'city', 'urban', '빌딩', '스카이라인', '메트로폴리스'],
    layout: 'grid_city',
    bounds: { shape: 'rect', hx: 29.5, hz: 29.5 },
    env_key: 'dusk',
    example: '미래 도시 사이버펑크, 가로등과 충전소, 노을',
    picks: [
      { role: 'tower', terms: ['유리 오피스', 'office', '상가주택', 'mixed-use', '아파트', 'corner', 'townhouse', '빌딩'], categories: ['architecture-urban'], count: 4, min_dim: 9, max_dim: 23, max_height: 30, margin: 0.8, strategy: { type: 'slot', id: 'city_tower', slots: [[13.0, 13.0, 225.0], [-13.0, 13.0, 135.0], [-13.0, -13.0, 45.0], [13.0, -13.0, 315.0]], fallback_region: { type: 'quadrant', gap: 8.0, max: 26.0 } } },
      { role: 'building', terms: ['주택', 'house', '상가', 'mixed-use', 'townhouse', 'paris', 'brownstone', '파빌리온', 'pavilion'], categories: ['architecture-urban'], count: 4, min_dim: 5, max_dim: 12, max_height: 22, margin: 0.6, strategy: { type: 'scatter', region: { type: 'quadrant', gap: 6.8, max: 26.0 }, rot: 'face_center', attempts: 260 } },
      { role: 'streettech', terms: ['충전', 'charging', '주유', 'gas', '버스', 'bus', '지하철', 'subway', 'ATM', 'kiosk', '택배함', 'locker', '자판기', 'vending'], count: 4, max_dim: 8.5, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 5.5, rmax: 13.0 }, rot: 'face_center', attempts: 220 } },
      { role: 'holotech', terms: ['코어', 'core', '터미널', 'terminal', '드론', 'drone', '로봇', 'robot'], count: 2, max_dim: 5, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 5.2, rmax: 9.0 }, rot: 'face_center', attempts: 160 } },
      { role: 'streetlight', terms: ['가로등', 'street light', 'streetlight', 'solar street'], count: 4, max_dim: 4, strategy: { type: 'slot', id: 'city_lights', slots: [[5.6, 13.0, 90.0], [-5.6, -13.0, 270.0], [13.0, -5.6, 0.0], [-13.0, 5.6, 180.0], [5.6, -20.0, 90.0], [-5.6, 20.0, 270.0], [20.0, 5.6, 0.0], [-20.0, -5.6, 180.0]], fallback_region: { type: 'annulus', rmin: 5.0, rmax: 26.0 } } },
      { role: 'park', terms: ['벤치', 'bench', '화분', 'planter', '놀이터', 'playground', '음수대', 'fountain', '태양광', 'solar'], categories: ['architecture'], count: 3, max_dim: 7, strategy: { type: 'scatter', region: { type: 'quadrant', gap: 6.8, max: 27.0 }, rot: 'cardinal', attempts: 240 } },
      { role: 'filler', terms: ['태양광', 'solar', '카포트', 'canopy', '캠핑', 'tent', '벤치', 'bench'], count: 2, max_dim: 7, strategy: { type: 'scatter', region: { type: 'quadrant', gap: 6.8, max: 27.0 }, rot: 'cardinal', attempts: 240 } },
    ],
    fillers: [{ role: 'filler', terms: ['태양광', 'solar', 'canopy', '캠핑', 'tent', '벤치', 'bench', '키오스크', 'kiosk', '자판기'], categories: ['architecture', 'props'], max_dim: 7, strategy: { type: 'scatter', region: { type: 'quadrant', gap: 6.8, max: 27.0 }, rot: 'cardinal', attempts: 240 } }],
  },
  'zombie-survival-map': {
    label_ko: '좀비 생존게임 맵', label_en: 'Zombie Survival Map',
    triggers: ['좀비', '생존', '폐허', '아포칼립스', 'zombie', 'survival', 'apocalypse', '포스트 아포칼립스', '황폐', '생존게임'],
    layout: 'compound',
    bounds: { shape: 'rect', hx: 22.5, hz: 22.5 },
    env_key: 'overcast',
    example: '좀비 생존게임 맵, 폐허가 된 창고와 망루',
    picks: [
      { role: 'watchtower', terms: ['망루', 'watchtower'], categories: ['architecture'], count: 1, max_dim: 8, strategy: { type: 'fixed', pos: [-11.6, -11.6], rot: 45 } },
      { role: 'shelter', terms: ['창고', 'warehouse', '컨테이너', 'container', '부스', 'booth', '캠핑', 'camper', '카라반', 'trailer'], count: 3, max_dim: 20, margin: 0.6, strategy: { type: 'slot', id: 'zombie_shelter', slots: [[7.0, -10.5, 180.0], [-8.0, -11.0, 0.0], [11.5, 3.0, 270.0], [-11.5, 3.5, 90.0], [8.5, 9.5, 225.0]], fallback_region: { type: 'rect', xmin: -12.5, xmax: 12.5, zmin: -12.5, zmax: 12.5 } } },
      { role: 'gate', terms: ['목책', 'palisade', '대문', 'gate', '울타리', 'fence'], categories: ['architecture'], count: 1, max_dim: 8, strategy: { type: 'fixed', pos: [0.0, 13.6], rot: 180 } },
      { role: 'survival', terms: ['상자', 'crate', '보급', 'expedition', '팔레트', 'pallet', '덫', 'trap', '방패', 'shield', '통발', '화살', 'bow', '창', 'spear'], count: 4, max_dim: 4, strategy: { type: 'scatter', region: { type: 'rect', xmin: -12.0, xmax: 12.0, zmin: -12.0, zmax: 10.0 }, rot: 'cardinal', attempts: 240 } },
      { role: 'campfire', terms: ['모닥불', 'campfire', '화덕', 'hearth'], count: 1, max_dim: 4, strategy: { type: 'fixed', pos: [0.0, -1.5], rot: 0 } },
      { role: 'vehicle', terms: ['지게차', 'forklift', '굴삭기', 'excavator', '트럭', 'truck', '재활용', 'recycling', '소터', 'sorter', '랙', 'rack'], count: 3, max_dim: 9, strategy: { type: 'scatter', region: { type: 'rect', xmin: -12.0, xmax: 12.0, zmin: -12.0, zmax: 11.0 }, rot: 'cardinal', attempts: 260 } },
      { role: 'deadtree', terms: ['자작나무', 'birch', '고목', '낙엽', '억새', '바위', 'rock', '석회암', '덤불'], categories: ['nature'], count: 3, max_dim: 7, margin: 0.7, strategy: { type: 'scatter', region: { type: 'outside_rect', xmin: -16.0, xmax: 16.0, zmin: -16.0, zmax: 16.0 }, rot: 'free', attempts: 240 } },
      { role: 'tent', terms: ['텐트', 'tent', '캐노피', 'canopy'], count: 1, max_dim: 5, strategy: { type: 'scatter', region: { type: 'rect', xmin: -11.0, xmax: 11.0, zmin: -11.0, zmax: 9.0 }, rot: 'cardinal', attempts: 200 } },
    ],
    fillers: [{ role: 'filler', terms: ['보급', 'expedition', 'crate', '배낭', 'pack', '침낭', '연료', 'barrel', '통'], max_dim: 4, strategy: { type: 'scatter', region: { type: 'rect', xmin: -12.0, xmax: 12.0, zmin: -12.0, zmax: 11.0 }, rot: 'cardinal', attempts: 200 } }],
  },
  'space-station': {
    label_ko: '우주정거장', label_en: 'Space Station',
    triggers: ['우주정거장', '우주 정거장', '우주', '정거장', '스테이션', 'space station', 'space', 'orbital', 'station', '궤도', '우주선'],
    layout: 'station',
    bounds: { shape: 'circle', r: 15.9 },
    env_key: 'space',
    example: '우주정거장, 동력 코어와 에어록',
    picks: [
      { role: 'core', terms: ['동력 코어', 'power core', '코어', 'core'], categories: ['sci-fi'], count: 1, max_dim: 4, strategy: { type: 'center' } },
      { role: 'airlock', terms: ['에어록', 'airlock', '해치', 'hatch'], categories: ['sci-fi'], count: 1, max_dim: 4, strategy: { type: 'fixed', pos: [14.0, 0.0], rot: 270 } },
      { role: 'module', terms: ['우주', 'orbital', '모듈', 'module', '서버', 'server', '캡슐', 'pod', '의료', 'medbay', '정화', 'scrubber', '발전기', 'generator', '바이오돔', 'biodome', '크레인', 'crane', '프린터', 'printer', '로봇', 'robot', '코일', 'coil', '탐사선', 'lander', '로버', 'rover', '트레드밀', 'treadmill'], categories: ['sci-fi'], count: 8, max_dim: 6, margin: 0.6, strategy: { type: 'ring_auto', ring: 10.4, count: 8, start_deg: 22.5 } },
      { role: 'tech', terms: ['터미널', 'terminal', '스캐너', 'scanner', '반물질', 'antimatter', '극저온', 'cryo', '헬멧', 'helmet', '드론', 'drone'], categories: ['sci-fi'], count: 4, max_dim: 2.5, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 3.8, rmax: 7.4 }, rot: 'free', attempts: 200 } },
      { role: 'crate', terms: ['보급', 'expedition', 'crate', '상자', '컨테이너'], count: 2, max_dim: 3, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 3.0, rmax: 13.5 }, rot: 'cardinal', attempts: 200 } },
    ],
    fillers: [{ role: 'filler', terms: ['orbital', '모듈', 'module', '행성', 'planetary', '실험', '실린더', 'cylinder'], categories: ['sci-fi'], max_dim: 5, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 4.5, rmax: 13.8 }, rot: 'free', attempts: 200 } }],
  },
  'forest-river': {
    label_ko: '숲과 강 자연환경', label_en: 'Forest & River',
    triggers: ['숲과 강', '숲과강', '숲', '강', '자연', '계곡', '호수', 'river', 'forest', 'nature', 'jungle', '정글', '숲속', '냇가', '시냇물', '숲환경', '자연환경'],
    layout: 'nature_river',
    bounds: { shape: 'rect', hx: 27.0, hz: 27.0 },
    forbidden: [{ xmin: -3.0, xmax: 3.0, zmin: -30.0, zmax: 30.0 }],
    env_key: 'day',
    example: '숲과 강이 있는 자연환경, 나무 6그루, 나무다리',
    picks: [
      { role: 'bridge', terms: ['나무다리', 'footbridge', 'bridge', '다리'], categories: ['architecture'], count: 1, max_dim: 6, ignore_forbidden: true, strategy: { type: 'fixed', pos: [0.0, 0.0], rot: 90 } },
      { role: 'raft', terms: ['뗏목', 'raft'], categories: ['game-props'], count: 1, max_dim: 4, ignore_forbidden: true, strategy: { type: 'fixed', pos: [0.8, 8.5], rot: 0 } },
      { role: 'tree', terms: ['참나무', 'oak', '자작나무', 'birch', '대나무', 'bamboo', '소나무', 'pine', '전나무', 'fir', '올리브', 'olive', '나무', 'tree', '고목'], categories: ['nature'], count: 7, max_dim: 5, margin: 1.0, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 5.0, absx_max: 23.0, absz_max: 23.0 }, rot: 'free', attempts: 260 } },
      { role: 'rock', terms: ['바위', 'boulder', 'rock', '암맥', '석회암', '노두'], categories: ['nature'], count: 4, max_dim: 5, margin: 0.6, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.4, absx_max: 23.0, absz_max: 23.0 }, rot: 'free', attempts: 240 } },
      { role: 'plant', terms: ['억새', 'bush', '덤불', '고사리', 'fern', '버섯', 'mushroom', '수정', 'crystal', '징검다리', '물웅덩이', '드리프트', 'driftwood'], categories: ['nature'], count: 4, max_dim: 5, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.2, absx_max: 23.0, absz_max: 23.0 }, rot: 'free', attempts: 240 } },
      { role: 'camp', terms: ['모닥불', 'campfire', '텐트', 'tent', '랜턴', 'lantern', '캠핑', 'camping', '글램핑', 'glamping'], categories: ['props', 'architecture', 'game-props'], count: 2, max_dim: 7, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 5.5, absx_max: 18.0, absz_max: 20.0 }, rot: 'free', attempts: 220 } },
      { role: 'dock', terms: ['선착장', 'dock', 'pier', '부두', '파일론'], categories: ['architecture'], count: 1, max_dim: 9, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.6, absx_max: 8.0, absz_max: 20.0 }, rot: 'cardinal', attempts: 200 } },
      { role: 'fisher', terms: ['통발', 'fish', '낚시', 'trap'], categories: ['game-props'], count: 1, max_dim: 4, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.2, absx_max: 9.0, absz_max: 20.0 }, rot: 'cardinal', attempts: 160 } },
    ],
    fillers: [{ role: 'filler', terms: ['나무', 'tree', '바위', 'rock', '억새', 'bush', '고사리', '자작나무', '대나무'], max_dim: 5, strategy: { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.6, absx_max: 23.0, absz_max: 23.0 }, rot: 'free', attempts: 220 } }],
  },
  'apartment-interior': {
    label_ko: '실사형 아파트 내부', label_en: 'Realistic Apartment Interior',
    triggers: ['아파트', '실내', '인테리어', '거실', '침실', '원룸', '주택 내부', '집 안', 'apartment', 'interior', 'room', 'living room', 'indoor', 'bedroom'],
    layout: 'interior',
    bounds: { shape: 'rect', hx: 5.05, hz: 4.05 },
    env_key: 'interior',
    example: '실사형 아파트 내부 거실과 침실, 소파와 침대, 식탁',
    picks: [
      { role: 'sofa', terms: ['소파', 'sofa', 'couch'], categories: ['furniture'], count: 1, max_dim: 3.2, strategy: { type: 'interior_slot', prefer: [[-1.4, 1.2, 0.0], [-1.2, 0.6, 0.0], [0.6, 1.6, 180.0], [-2.2, -0.4, 90.0]] } },
      { role: 'bed', terms: ['침대', 'bed'], categories: ['furniture'], count: 1, max_dim: 3.0, strategy: { type: 'interior_slot', prefer: [[-3.2, -2.2, 90.0], [3.3, -2.3, 270.0], [-3.0, 0.4, 90.0]] } },
      { role: 'diningtable', terms: ['식탁', 'dining table', '테이블', 'table'], categories: ['furniture'], count: 1, max_dim: 2.6, strategy: { type: 'interior_slot', prefer: [[1.2, -1.9, 0.0], [-0.2, -1.6, 0.0], [2.6, 0.2, 270.0]] } },
      { role: 'diningchair', terms: ['식탁 의자', 'dining chair', '오크 체어', 'oak chair', '체어', 'chair'], categories: ['furniture'], count: 2, max_dim: 1.2, strategy: { type: 'interior_slot', prefer: [[1.2, -0.9, 180.0], [1.2, -2.9, 0.0], [0.2, -1.9, 270.0], [2.2, -1.9, 90.0]] } },
      { role: 'storage', terms: ['옷장', 'wardrobe', '책장', 'bookshelf', 'shelf', '서랍', 'dresser', '찬장', '사이드보드', 'sideboard'], categories: ['furniture'], count: 2, max_dim: 2.6, strategy: { type: 'interior_slot', prefer: [[4.55, -3.0, 270.0], [4.55, 2.6, 270.0], [-4.55, -3.2, 90.0], [3.6, -3.6, 0.0]] } },
      { role: 'kitchen', terms: ['냉장고', 'refrigerator', '인덕션', 'range', '레인지', '후드', '에스프레소', 'espresso', '커피'], count: 2, max_dim: 2.0, strategy: { type: 'interior_slot', prefer: [[-4.55, -3.1, 90.0], [-3.3, -3.62, 0.0], [-2.1, -3.62, 0.0], [4.55, -0.6, 270.0]] } },
      { role: 'laundry', terms: ['세탁기', 'washing', '욕실', 'bathroom', '세면대', 'vanity'], count: 1, max_dim: 1.6, strategy: { type: 'interior_slot', prefer: [[4.55, 3.3, 270.0], [-4.55, 2.6, 90.0], [3.6, 3.55, 180.0]] } },
      { role: 'living', terms: ['모니터', 'monitor', '책상', 'desk', '조명', 'lamp', '공기청정기', 'air purifier', '에어컨', 'air conditioner'], count: 2, max_dim: 2.2, strategy: { type: 'interior_slot', prefer: [[0.6, -3.62, 0.0], [-1.6, -3.2, 0.0], [2.4, 3.55, 180.0], [-4.55, 1.2, 90.0], [-4.55, -0.4, 90.0]] } },
      { role: 'extra', terms: ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade', '라운지', 'lounge', '암체어', 'accent chair'], categories: ['furniture', 'props'], count: 1, max_dim: 2.0, strategy: { type: 'interior_slot', prefer: [[-4.3, 3.2, 90.0], [4.5, 1.4, 270.0], [0.2, -3.6, 0.0]] } },
      { role: 'table', terms: ['커피 테이블', 'coffee table', '테이블', 'table', '조명', 'lamp', '암체어', 'accent chair'], categories: ['furniture'], count: 1, max_dim: 1.8, strategy: { type: 'interior_slot', prefer: [[-0.4, 2.0, 0.0], [0.6, 3.0, 0.0], [-2.4, 2.6, 0.0]] } },
    ],
    fillers: [{ role: 'filler', terms: ['의자', 'chair', '테이블', 'table', '조명', 'lamp', '화분', 'planter', '수납', 'shelf'], max_dim: 1.8, strategy: { type: 'interior_slot', prefer: [] } }],
  },
  'freeform': {
    label_ko: '자유 구성 장면', label_en: 'Freeform Scene',
    triggers: [],
    layout: 'freeform',
    bounds: { shape: 'rect', hx: 18.0, hz: 18.0 },
    env_key: 'day',
    example: '해변에 있는 상자와 벤치',
    picks: [],
    fillers: [{ role: 'filler', terms: ['상자', 'crate', '화분', 'planter', '랜턴', 'lantern', '의자', 'chair', '나무', 'tree', '바위', 'rock'], categories: ['props', 'furniture', 'nature'], max_dim: 4, strategy: { type: 'scatter', region: { type: 'annulus', rmin: 1.5, rmax: 15.0 }, rot: 'cardinal', attempts: 240 } }],
  },
};

export const INTERIOR_SLOTS = [
  [-4.35, -3.62, 0.0], [-2.8, -3.62, 0.0], [-1.25, -3.62, 0.0], [0.35, -3.62, 0.0], [1.9, -3.62, 0.0], [3.45, -3.62, 0.0],
  [-4.35, 3.55, 180.0], [-2.75, 3.55, 180.0], [-1.15, 3.55, 180.0], [3.55, 3.55, 180.0],
  [-4.55, -3.1, 90.0], [-4.55, -1.7, 90.0], [-4.55, -0.3, 90.0], [-4.55, 1.1, 90.0], [-4.55, 2.5, 90.0], [-4.55, 3.45, 90.0],
  [4.55, -3.1, 270.0], [4.55, -1.7, 270.0], [4.55, -0.3, 270.0], [4.55, 1.1, 270.0], [4.55, 2.5, 270.0], [4.55, 3.45, 270.0],
  [-0.4, 2.0, 0.0], [0.8, 2.8, 0.0], [-2.2, 2.4, 0.0],
];

export const KEYWORD_GROUPS = [
  { id: 'well', aliases: ['우물', 'well'], terms: ['우물', 'well'], count: 1, categories: ['architecture'] },
  { id: 'tree', aliases: ['나무', 'tree', '참나무', '소나무', '자작나무', '대나무', '전나무', '올리브', 'pine', 'oak', 'birch', 'bamboo', 'fir', 'olive', '고목'], terms: ['나무', 'tree', '참나무', '소나무', '자작나무', '대나무', '전나무', '올리브', 'pine', 'oak', 'birch', 'bamboo', 'fir', 'olive', '고목'], count: 3, categories: ['nature'] },
  { id: 'rock', aliases: ['바위', '돌', '암석', 'rock', 'boulder', '수정', 'crystal'], terms: ['바위', 'rock', 'boulder', '암맥', '석회암', '수정', 'crystal', '노두'], count: 2, categories: ['nature'] },
  { id: 'torch', aliases: ['횃불', 'torch', '랜턴', 'lantern', '불빛'], terms: ['횃불', 'torch', '랜턴', 'lantern'], count: 2, categories: ['game-props', 'props'] },
  { id: 'campfire', aliases: ['모닥불', 'campfire', '화덕', 'hearth'], terms: ['모닥불', 'campfire', '화덕', 'hearth'], count: 1, categories: ['game-props', 'architecture'] },
  { id: 'crate', aliases: ['상자', 'crate', '보급품', '보급 상자', '짐'], terms: ['상자', 'crate', '보급', 'expedition', '팔레트', 'pallet'], count: 2, categories: ['props', 'game-props', 'architecture'] },
  { id: 'sofa', aliases: ['소파', 'sofa', 'couch'], terms: ['소파', 'sofa', 'couch'], count: 1, categories: ['furniture'] },
  { id: 'bed', aliases: ['침대', 'bed'], terms: ['침대', 'bed'], count: 1, categories: ['furniture'] },
  { id: 'table', aliases: ['테이블', '식탁', '책상', 'table', 'desk'], terms: ['테이블', '식탁', '책상', 'table', 'desk'], count: 1, categories: ['furniture'] },
  { id: 'chair', aliases: ['의자', 'chair'], terms: ['의자', 'chair'], count: 2, categories: ['furniture'] },
  { id: 'shelf', aliases: ['책장', '선반', '옷장', '장식장', 'shelf', 'bookshelf', 'wardrobe', 'cabinet'], terms: ['책장', '선반', '옷장', '장식장', 'shelf', 'bookshelf', 'wardrobe', 'cabinet'], count: 1, categories: ['furniture'] },
  { id: 'lamp', aliases: ['조명', '램프', '스탠드', 'lamp'], terms: ['조명', '램프', 'lamp', 'light'], count: 1 },
  { id: 'fridge', aliases: ['냉장고', 'refrigerator', 'fridge'], terms: ['냉장고', 'refrigerator', 'fridge'], count: 1, categories: ['props'] },
  { id: 'monitor', aliases: ['모니터', 'tv', '텔레비전'], terms: ['모니터', 'monitor', 'tv'], count: 1, categories: ['props', 'furniture'] },
  { id: 'car', aliases: ['자동차', '차량', '트럭', 'car', 'truck', 'vehicle', '카라반', '캠핑카'], terms: ['자동차', '트럭', '차량', 'car', 'truck', 'vehicle', '카라반', 'trailer', '지게차', 'forklift', '굴삭기', 'excavator'], count: 1, categories: ['props', 'sci-fi'] },
  { id: 'streetlight', aliases: ['가로등', 'streetlight', 'street light'], terms: ['가로등', 'street light', 'streetlight', 'solar street'], count: 2, categories: ['architecture'] },
  { id: 'warehouse', aliases: ['창고', 'warehouse', '격납고'], terms: ['창고', 'warehouse', '격납고'], count: 1, categories: ['architecture', 'architecture-urban'] },
  { id: 'tower', aliases: ['망루', '탑', 'watchtower', 'tower'], terms: ['망루', 'watchtower', 'tower', 'clocktower', '시계탑'], count: 1, categories: ['architecture'] },
  { id: 'fence', aliases: ['울타리', '목책', '담장', 'fence', 'palisade', '대문', 'gate'], terms: ['울타리', '목책', '담장', 'fence', 'palisade', 'gate', '대문'], count: 1, categories: ['architecture'] },
  { id: 'bridge', aliases: ['다리', '교량', 'bridge', '징검다리'], terms: ['나무다리', '징검다리', 'footbridge', 'bridge', '교량'], count: 1, categories: ['architecture'] },
  { id: 'tent', aliases: ['텐트', 'tent', '캠핑'], terms: ['텐트', 'tent', '캠핑', 'camping'], count: 1, categories: ['props', 'architecture'] },
  { id: 'crystal', aliases: ['수정', '크리스탈', 'crystal', '보석'], terms: ['수정', 'crystal', '보석'], count: 1, categories: ['nature', 'game-props'] },
  { id: 'robot', aliases: ['로봇', 'robot', '드론', 'drone'], terms: ['로봇', 'robot', '드론', 'drone'], count: 1, categories: ['sci-fi', 'props'] },
  { id: 'server', aliases: ['서버', 'server', '컴퓨터', 'computer'], terms: ['서버', 'server', '컴퓨터'], count: 1, categories: ['sci-fi'] },
  { id: 'power', aliases: ['발전기', 'generator', '배터리', 'battery', '코어', 'core', '반응로'], terms: ['발전기', 'generator', '배터리', 'battery', '코어', 'core', '반응로'], count: 1, categories: ['sci-fi'] },
  { id: 'airlock', aliases: ['에어록', 'airlock', '해치', 'hatch'], terms: ['에어록', 'airlock', '해치', 'hatch'], count: 1, categories: ['sci-fi'] },
  { id: 'barrel', aliases: ['오크통', '배럴', 'barrel', '항아리', 'jar'], terms: ['오크통', '배럴', 'barrel', '항아리', 'jar'], count: 1, categories: ['furniture', 'props'] },
  { id: 'bench', aliases: ['벤치', 'bench'], terms: ['벤치', 'bench'], count: 1, categories: ['architecture', 'furniture'] },
  { id: 'fountain', aliases: ['분수', '음수대', 'fountain'], terms: ['분수', '음수대', 'fountain'], count: 1, categories: ['architecture'] },
  { id: 'vending', aliases: ['자판기', 'vending', '키오스크', 'kiosk'], terms: ['자판기', 'vending', '키오스크', 'kiosk'], count: 1, categories: ['props'] },
  { id: 'horse', aliases: ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], terms: ['말', 'horse', '당나귀', 'donkey', '노새', 'mule'], count: 1, categories: ['nature'] },
  { id: 'piano', aliases: ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade'], terms: ['피아노', 'piano', '러닝머신', 'treadmill', '아케이드', 'arcade'], count: 1, categories: ['props', 'furniture'] },
  { id: 'solar', aliases: ['태양광', 'solar', '패널', 'panel'], terms: ['태양광', 'solar', '패널'], count: 1, categories: ['architecture', 'props'] },
];

const TIME_NIGHT = ['밤', '야간', '야밤', '자정', '어두운', '어둠', 'night', 'midnight', 'dark'];
const TIME_DUSK = ['노을', '석양', '저녁', '해질녘', '해 질 녘', '해질 녘', '해넘이', '저녁노을', '황혼', '일몰', 'dusk', 'sunset', 'evening', 'twilight'];
const TIME_DAY = ['낮', '아침', '대낮', 'day', 'morning', 'noon'];
const WEATHER_RAIN = ['비 오는', '비오는', '소나기', '폭우', 'rain', 'rainy', 'storm'];
const WEATHER_SNOW = ['눈 오는', '눈오는', '눈이 오', '겨울', 'snow', 'snowy', 'winter'];
const WEATHER_FOG = ['안개', '연무', '자욱', 'fog', 'mist', 'foggy'];
const BIOME_SAND = ['사막', '모래', '해변', '바닷가', 'desert', 'sand', 'beach'];
const BIOME_SNOW = ['눈', '설원', '겨울', 'snow', 'winter'];
const SCALE_LARGE = ['크게', '대형', '넓게', '광활', 'large', 'big', 'wide', 'huge'];
const SCALE_SMALL = ['작게', '소형', '아담', 'compact', 'small', 'tiny'];
const DENSITY_DENSE = ['조밀', '빽빽', '밀집', 'dense', 'crowded'];
const DENSITY_SPARSE = ['여유', '한적', 'sparse', 'quiet'];

export const ENVIRONMENTS = {
  day: { sky: '#b8d7ee', fog: '#cfe2f0', fog_near: 40.0, fog_far: 140.0, sun: '#fff2d8', sun_intensity: 1.15, sun_pos: [18.0, 30.0, 16.0], hemi_sky: '#dbe9ff', hemi_ground: '#6d7a62', hemi_intensity: 0.72, exposure: 1.0, weather: 'clear' },
  dusk: { sky: '#e9905e', fog: '#e7a075', fog_near: 34.0, fog_far: 130.0, sun: '#ffd0a0', sun_intensity: 1.05, sun_pos: [-24.0, 12.0, 10.0], hemi_sky: '#ffd9b8', hemi_ground: '#3a3346', hemi_intensity: 0.55, exposure: 1.0, weather: 'clear' },
  overcast: { sky: '#8f9aa3', fog: '#a4adb3', fog_near: 22.0, fog_far: 95.0, sun: '#dfe6ea', sun_intensity: 0.8, sun_pos: [12.0, 28.0, -14.0], hemi_sky: '#c8d1d6', hemi_ground: '#4a4d47', hemi_intensity: 0.8, exposure: 1.0, weather: 'fog' },
  space: { sky: '#05070f', fog: '#05070f', fog_near: 46.0, fog_far: 160.0, sun: '#fff6e8', sun_intensity: 1.6, sun_pos: [20.0, 26.0, -8.0], hemi_sky: '#8fb4d9', hemi_ground: '#141820', hemi_intensity: 0.45, exposure: 1.1, weather: 'clear' },
  interior: { sky: '#dfe7ee', fog: '#e3e9ee', fog_near: 20.0, fog_far: 80.0, sun: '#fff0d8', sun_intensity: 1.0, sun_pos: [-6.0, 9.0, -9.0], hemi_sky: '#fff6ea', hemi_ground: '#8a7a6a', hemi_intensity: 0.95, exposure: 1.05, weather: 'clear' },
};
const NIGHT_OVERRIDE = { sky: '#0c1424', fog: '#0c1424', fog_near: 26.0, fog_far: 115.0, sun: '#9db4ff', sun_intensity: 0.55, hemi_sky: '#324a6e', hemi_ground: '#141a20', hemi_intensity: 0.42, exposure: 1.05 };

export const STOP_WORDS = new Set('게임 게임용 장면 장면을 장면으로 만들어줘 만들어 생성해줘 생성해 구성해줘 구성 배치해줘 배치 좀 하나 몇개 제발 부탁 please make create generate scene build with and the a an of in on to for at by 있는 어울리는 스타일 스타일의 느낌 분위기 분위기의'.split(' '));

// ---------------------------------------------------------------------------
// Deterministic RNG + hashing (mirror of the Python engine)
// ---------------------------------------------------------------------------
export function hash32(text) {
  let h = 2166136261;
  const s = String(text);
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    h ^= c & 0xff; h = Math.imul(h, 16777619) >>> 0;
    h ^= (c >>> 8) & 0xff; h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

export class RNG {
  constructor(seed) { this.a = seed >>> 0; }
  next() {
    this.a = (this.a + 0x6D2B79F5) >>> 0;
    const a = this.a;
    let t = Math.imul(a ^ (a >>> 15), 1 | a) >>> 0;
    const u = Math.imul(t ^ (t >>> 7), 61 | t) >>> 0;
    let s = (t + u) >>> 0;
    s = (s ^ t) >>> 0;
    s = (s ^ (s >>> 14)) >>> 0;
    return s / 4294967296.0;
  }
  int(n) { return n > 0 ? Math.floor(this.next() * n) % n : 0; }
  choice(seq) { return seq.length ? seq[this.int(seq.length)] : undefined; }
}

export function r3(v) { return Math.floor((Number(v) * 1000.0) + 0.5) / 1000.0; }
function deg(rad) { return rad * 180.0 / Math.PI; }

// ---------------------------------------------------------------------------
// Prompt parsing
// ---------------------------------------------------------------------------
function stripParticle(tok) {
  const sufs = ['에서는', '으로는', '에서', '으로', '까지', '부터', '에게', '한테', '처럼', '보다', '이랑', '하고', '을', '를', '이', '가', '은', '는', '의', '에', '로', '와', '과', '도', '만'];
  for (const suf of sufs) {
    if (tok.length > suf.length + 1 && tok.endsWith(suf)) return tok.slice(0, tok.length - suf.length);
  }
  return tok;
}

function tokensOf(text) {
  const low = String(text).toLowerCase();
  const toks = low.match(/[a-z0-9]+|[가-힣]+/g) || [];
  const out = [];
  for (const t of toks) {
    out.push(t);
    const stripped = stripParticle(t);
    if (stripped !== t && stripped) out.push(stripped);
  }
  return out;
}

function hasTerm(low, tokSet, words) {
  for (const w of words) {
    if (w.length <= 1) { if (tokSet.has(w)) return true; }
    else if (low.includes(w)) return true;
  }
  return false;
}

function escapeRegExp(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

export function termHit(term, doc) {
  const tl = String(term).toLowerCase().trim();
  if (!tl) return false;
  if (/^[a-z0-9 .\-]+$/.test(tl)) {
    return new RegExp('(?:^|[^a-z0-9])' + escapeRegExp(tl) + '(?:$|[^a-z0-9])').test(doc);
  }
  return doc.includes(tl);
}

export function parsePrompt(prompt, options = {}) {
  const p0 = (prompt || '').trim();
  const low = p0.toLowerCase();
  const tokens = tokensOf(p0);
  const tokSet = new Set(tokens);

  let presetId = null;
  if (options.preset && PRESETS[options.preset]) presetId = options.preset;
  else {
    let bestScore = 0;
    for (const pid of PRESET_ORDER) {
      const p = PRESETS[pid];
      let s = 0;
      for (const t of p.triggers) {
        if (t.length <= 1) { if (tokSet.has(t)) s += 2; }
        else if (low.includes(t)) s += t.length + 2;
      }
      if (s > bestScore) { bestScore = s; presetId = pid; }
    }
    if (!presetId) presetId = 'freeform';
  }

  let time = null;
  if (hasTerm(low, tokSet, TIME_NIGHT)) time = 'night';
  else if (hasTerm(low, tokSet, TIME_DUSK)) time = 'dusk';
  else if (hasTerm(low, tokSet, TIME_DAY)) time = 'day';

  let weather = null;
  if (hasTerm(low, tokSet, WEATHER_RAIN)) weather = 'rain';
  else if (hasTerm(low, tokSet, WEATHER_SNOW)) weather = 'snow';
  else if (hasTerm(low, tokSet, WEATHER_FOG)) weather = 'fog';

  const scale = hasTerm(low, tokSet, SCALE_LARGE) ? 'large' : (hasTerm(low, tokSet, SCALE_SMALL) ? 'small' : 'normal');
  const density = hasTerm(low, tokSet, DENSITY_DENSE) ? 'dense' : (hasTerm(low, tokSet, DENSITY_SPARSE) ? 'sparse' : 'normal');

  let biome = null;
  if (hasTerm(low, tokSet, BIOME_SAND)) biome = 'sand';
  else if (hasTerm(low, tokSet, BIOME_SNOW)) biome = 'snow';

  const keywords = [];
  for (const g of KEYWORD_GROUPS) {
    let hitAlias = null;
    for (const al of g.aliases) {
      if (al.length <= 1) { if (tokSet.has(al)) { hitAlias = al; break; } }
      else if (low.includes(al)) { hitAlias = al; break; }
    }
    if (!hitAlias) continue;
    let cnt = g.count;
    let m = low.match(new RegExp(escapeRegExp(hitAlias) + '[^0-9]{0,4}(\\d+)\\s*(?:개|그루|채|동|대|벌|장|그릇)'));
    if (!m) m = low.match(new RegExp('(\\d+)\\s*(?:개|그루|채|동|대|벌|장|그릇)\\s*' + escapeRegExp(hitAlias)));
    if (m) { try { cnt = Math.max(1, Math.min(12, parseInt(m[1], 10))); } catch (e) {} }
    keywords.push({ id: g.id, alias: hitAlias, terms: g.terms, count: cnt, categories: g.categories || null });
  }

  const seed = (options.seed !== undefined && options.seed !== null) ? (Number(options.seed) >>> 0) : (hash32(p0 + '|' + presetId) >>> 0);
  let maxAssets = parseInt(options.max_assets || 18, 10);
  if (density === 'dense') maxAssets += 4;
  else if (density === 'sparse') maxAssets -= 4;
  maxAssets = Math.max(4, Math.min(36, maxAssets));

  return {
    prompt: p0, preset: presetId, keywords,
    modifiers: { time, weather, scale, density, biome },
    seed, max_assets: maxAssets, only_pack: !!options.only_pack,
  };
}

// ---------------------------------------------------------------------------
// Catalog
// ---------------------------------------------------------------------------
export function compactCatalog(catalog, packIndex = {}, onlyPack = false) {
  const out = [];
  for (const a of (catalog.assets || [])) {
    const sp = a.specs || {};
    const dm = sp.dimensions_m || {};
    const dl = a.download || {};
    const cat = a.category || {};
    const titles = a.titles || {};
    const pack = packIndex[a.id] || null;
    if (onlyPack && !pack) continue;
    const tags = (a.tags || []).join(' ');
    const doc = [a.id.replace(/-/g, ' '), a.id, titles.ko || '', titles.en || '', tags, cat.ko || '', cat.en || '', cat.id || ''].join(' ').toLowerCase();
    out.push({
      id: a.id, title: titles.ko || a.id, title_en: titles.en || '', cat: cat.id || '', cat_ko: cat.ko || '',
      dims: { x: Number(dm.x || 0), y: Number(dm.y || 0), z: Number(dm.z || 0) },
      triangles: parseInt(sp.triangles || 0, 10), quality: parseInt((a.quality || {}).score || 0, 10),
      web_glb: dl.web_glb_url || '', page_url: dl.page_url || '', preview_url: (a.preview || {}).image_url || '',
      license: (a.license || {}).id || 'CC BY 4.0', pack, doc,
    });
  }
  return out;
}

// ---------------------------------------------------------------------------
// Placement engine (mirror)
// ---------------------------------------------------------------------------
function rotHalf(w, d, rotDeg) {
  const rad = rotDeg * Math.PI / 180.0;
  const c = Math.abs(Math.cos(rad)); const s = Math.abs(Math.sin(rad));
  return [(c * w + s * d) / 2.0, (s * w + c * d) / 2.0];
}

function newState(plan, preset) {
  return {
    rng: new RNG(((plan.seed ^ 0x9E3779B9) >>> 0)),
    bounds: preset.bounds,
    forbidden: preset.forbidden || [],
    placed: [], selected: new Set(), cursors: {},
  };
}

function fits(state, x, z, hw, hd, margin, ignoreForbidden) {
  const b = state.bounds;
  if (b.shape === 'rect') {
    if (Math.abs(x) + hw > b.hx + 0.02 || Math.abs(z) + hd > b.hz + 0.02) return false;
  } else {
    if (Math.hypot(x, z) + Math.max(hw, hd) > b.r) return false;
  }
  if (!ignoreForbidden) {
    for (const f of state.forbidden) {
      if (x + hw + margin > f.xmin && x - hw - margin < f.xmax && z + hd + margin > f.zmin && z - hd - margin < f.zmax) return false;
    }
  }
  for (const p of state.placed) {
    if (Math.abs(x - p.x) < hw + p.hw + margin && Math.abs(z - p.z) < hd + p.hd + margin) return false;
  }
  return true;
}

function sampleRegion(region, rng) {
  const t = region.type;
  if (t === 'annulus') {
    const a = rng.next() * Math.PI * 2.0;
    const r0 = region.rmin, r1 = region.rmax;
    const r = Math.sqrt(r0 * r0 + rng.next() * (r1 * r1 - r0 * r0));
    return [r * Math.cos(a), r * Math.sin(a)];
  }
  if (t === 'rect') {
    const x = region.xmin + rng.next() * (region.xmax - region.xmin);
    const z = region.zmin + rng.next() * (region.zmax - region.zmin);
    return [x, z];
  }
  if (t === 'band_x_abs') {
    const side = rng.next() < 0.5 ? -1.0 : 1.0;
    const x = side * (region.absx_min + rng.next() * (region.absx_max - region.absx_min));
    const z = (rng.next() * 2.0 - 1.0) * region.absz_max;
    return [x, z];
  }
  if (t === 'quadrant') {
    const gap = region.gap, mx = region.max;
    const sx = rng.next() < 0.5 ? -1.0 : 1.0;
    const sz = rng.next() < 0.5 ? -1.0 : 1.0;
    const x = sx * (gap + rng.next() * (mx - gap));
    const z = sz * (gap + rng.next() * (mx - gap));
    return [x, z];
  }
  if (t === 'outside_rect') {
    const hx = region._hx || 22.5, hz = region._hz || 22.5;
    for (let k = 0; k < 60; k++) {
      const x = (rng.next() * 2.0 - 1.0) * hx;
      const z = (rng.next() * 2.0 - 1.0) * hz;
      if (x <= region.xmin || x >= region.xmax || z <= region.zmin || z >= region.zmax) return [x, z];
    }
    return [hx * 0.95, hz * 0.95];
  }
  const a = rng.next() * Math.PI * 2.0;
  const r = Math.sqrt(rng.next()) * 12.0;
  return [r * Math.cos(a), r * Math.sin(a)];
}

function rotFor(mode, x, z, rng) {
  if (mode === 'cardinal') return rng.choice([0.0, 90.0, 180.0, 270.0]);
  if (mode === 'free') return rng.next() * 360.0;
  if (mode === 'face_center') return deg(Math.atan2(-x, -z));
  return 0.0;
}

function commit(state, asset, role, x, z, rot) {
  const w = asset.dims.x, d = asset.dims.y;
  const [hw, hd] = rotHalf(w, d, rot);
  state.placed.push({ id: asset.id, role, x, z, rot, hw, hd, asset });
  state.selected.add(asset.id);
}

function tryPlace(state, asset, role, strat, margin, ignoreForbidden) {
  const t = strat.type;
  const w = asset.dims.x, d = asset.dims.y;
  const rng = state.rng;
  let cand = [];
  if (t === 'center') {
    cand = [[0.0, 0.0, strat.rot || 0.0]];
    for (let k = 1; k < 8; k++) {
      const ang = k * 60.0;
      cand.push([Math.cos(ang * Math.PI / 180) * k * 0.9, Math.sin(ang * Math.PI / 180) * k * 0.9, strat.rot || 0.0]);
    }
  } else if (t === 'fixed') {
    cand = [[Number(strat.pos[0]), Number(strat.pos[1]), Number(strat.rot || 0.0)]];
  } else if (t === 'ring') {
    const key = 'ring:' + role + ':' + strat.ring;
    const idx = state.cursors[key] || 0;
    const angles = strat.angles;
    let a = angles[idx % angles.length];
    const jit = strat.jitter_deg || 0.0;
    if (jit) a += (rng.next() * 2.0 - 1.0) * jit;
    const r = strat.ring;
    const rad = a * Math.PI / 180;
    const x = Math.sin(rad) * r; const z = Math.cos(rad) * r;
    const yaw = deg(Math.atan2(-x, -z));
    state.cursors[key] = idx + 1;
    cand = [[x, z, yaw]];
  } else if (t === 'ring_auto') {
    const key = 'ring_auto:' + role;
    const idx = state.cursors[key] || 0;
    const n = Math.trunc(strat.count);
    const a = (strat.start_deg || 0.0) + idx * (360.0 / n);
    const rad = a * Math.PI / 180;
    const r = strat.ring;
    const x = Math.sin(rad) * r; const z = Math.cos(rad) * r;
    const yaw = deg(Math.atan2(-x, -z));
    state.cursors[key] = idx + 1;
    cand = [[x, z, yaw]];
  } else if (t === 'scatter') {
    const region = strat.region;
    const rotMode = strat.rot || 'cardinal';
    const attempts = Math.trunc(strat.attempts || 220);
    if (region.type === 'outside_rect' && !region._hx) { region._hx = state.bounds.hx || 20.0; region._hz = state.bounds.hz || 20.0; }
    for (let k = 0; k < attempts; k++) {
      const [x, z] = sampleRegion(region, rng);
      const rot = rotFor(rotMode, x, z, rng);
      cand.push([x, z, rot]);
    }
  } else if (t === 'slot') {
    const key = 'slot:' + (strat.id || role);
    const slots = strat.slots;
    const idx = state.cursors[key] || 0;
    for (let k = 0; k < slots.length; k++) {
      const s = slots[(idx + k) % slots.length];
      cand.push([Number(s[0]), Number(s[1]), Number(s[2])]);
    }
    const fb = strat.fallback_region;
    if (fb) {
      for (let k = 0; k < 120; k++) {
        const [x, z] = sampleRegion(fb, rng);
        const rot = rotFor('cardinal', x, z, rng);
        cand.push([x, z, rot]);
      }
    }
    state.cursors[key] = idx + 1;
  } else if (t === 'interior_slot') {
    const prefer = strat.prefer || [];
    const key = 'slot:interior';
    const idx = state.cursors[key] || 0;
    for (const v of prefer) cand.push([Number(v[0]), Number(v[1]), Number(v[2])]);
    for (let k = 0; k < INTERIOR_SLOTS.length; k++) {
      const s = INTERIOR_SLOTS[(idx + k) % INTERIOR_SLOTS.length];
      cand.push([Number(s[0]), Number(s[1]), Number(s[2])]);
    }
    for (let k = 0; k < 120; k++) {
      const x = -3.4 + rng.next() * 6.8;
      const z = -2.4 + rng.next() * 4.8;
      const rot = rng.choice([0.0, 90.0, 180.0, 270.0]);
      cand.push([x, z, rot]);
    }
    state.cursors[key] = idx + 1;
  } else {
    return false;
  }

  for (const [x, z, rot] of cand) {
    const [hw, hd] = rotHalf(w, d, rot);
    if (fits(state, x, z, hw, hd, margin, ignoreForbidden)) {
      commit(state, asset, role, x, z, rot);
      return true;
    }
  }
  return false;
}

function scoreAsset(a, pick, kwBonus) {
  const terms = pick.terms || [];
  const doc = a.doc;
  let score = 0.0;
  const nt = terms.length;
  for (let i = 0; i < nt; i++) {
    const tl = String(terms[i]).toLowerCase();
    if (termHit(tl, doc)) {
      score += (nt - i) * 1.0 + 3.0;
      if (a.id.includes(tl)) score += 0.6;
    }
  }
  if (terms.length && score === 0.0) return 0.0;
  const cats = pick.categories;
  if (cats && cats.length) {
    if (!cats.includes(a.cat)) return 0.0;
    score += 1.6;
  }
  score += a.quality * 0.02;
  if (a.pack) score += 2.4;
  score += kwBonus * 0.5;
  return score;
}

function runPick(plan, preset, assets, state, pick, count, kwBonus = 0.0) {
  if (count <= 0) return 0;
  const maxDim = pick.max_dim || 40.0;
  const maxHeight = pick.max_height || (plan.preset !== 'future-city' ? 12.0 : 32.0);
  let margin = pick.margin !== undefined ? pick.margin : 0.45;
  const ignoreForbidden = !!pick.ignore_forbidden;
  const strat = pick.strategy;
  if (plan.modifiers.scale === 'large' && pick.role !== 'fence' && pick.role !== 'gate' && pick.role !== 'bridge') margin = Math.max(0.35, margin * 1.1);
  const cands = [];
  for (const a of assets) {
    if (state.selected.has(a.id)) continue;
    if (a.dims.x <= 0 || a.dims.y <= 0) continue;
    if (Math.max(a.dims.x, a.dims.y) > maxDim || a.dims.z > maxHeight) continue;
    if (pick.min_dim && Math.max(a.dims.x, a.dims.y) < pick.min_dim) continue;
    if (!a.web_glb && !a.pack) continue;
    const sc = scoreAsset(a, pick, kwBonus);
    if (sc <= 0) continue;
    cands.push([-sc, -a.quality, a.id, a]);
  }
  cands.sort((x, y) => (x[0] - y[0]) || (x[1] - y[1]) || (x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0));
  let placedN = 0;
  for (const [, , , a] of cands) {
    if (placedN >= count) break;
    if (state.placed.length >= plan.max_assets) break;
    if (tryPlace(state, a, pick.role, strat, margin, ignoreForbidden)) placedN++;
  }
  return placedN;
}

function keywordPick(plan, kw) {
  const pid = plan.preset;
  let strat, maxDim;
  if (pid === 'apartment-interior') { strat = { type: 'interior_slot', prefer: [] }; maxDim = 3.0; }
  else if (pid === 'space-station') { strat = { type: 'scatter', region: { type: 'annulus', rmin: 3.6, rmax: 13.8 }, rot: 'free', attempts: 200 }; maxDim = 6.0; }
  else if (pid === 'forest-river') { strat = { type: 'scatter', region: { type: 'band_x_abs', absx_min: 4.4, absx_max: 23.0, absz_max: 23.0 }, rot: 'free', attempts: 220 }; maxDim = 6.0; }
  else if (pid === 'future-city') { strat = { type: 'scatter', region: { type: 'annulus', rmin: 5.6, rmax: 26.0 }, rot: 'face_center', attempts: 220 }; maxDim = 10.0; }
  else if (pid === 'zombie-survival-map') { strat = { type: 'scatter', region: { type: 'rect', xmin: -12.5, xmax: 12.5, zmin: -12.5, zmax: 11.5 }, rot: 'cardinal', attempts: 220 }; maxDim = 7.0; }
  else if (pid === 'medieval-village') { strat = { type: 'scatter', region: { type: 'annulus', rmin: 6.5, rmax: 19.0 }, rot: 'face_center', attempts: 220 }; maxDim = 8.0; }
  else { strat = { type: 'scatter', region: { type: 'annulus', rmin: 1.5, rmax: 15.0 }, rot: 'cardinal', attempts: 240 }; maxDim = 8.0; }
  const kp = {
    role: 'kw-' + kw.id, terms: kw.terms, count: kw.count, max_dim: maxDim, strategy: strat,
    ignore_forbidden: kw.id === 'bridge',
  };
  if (kw.categories && kw.categories.length) kp.categories = kw.categories;
  return kp;
}

function runSelection(plan, preset, assets, state) {
  const kws = plan.keywords;
  const kwTotal = kws.reduce((s, k) => s + k.count, 0);
  const maxAssets = plan.max_assets;
  const kwReserve = kws.length ? Math.min(kwTotal, Math.max(2, Math.floor(maxAssets / 3))) : 0;
  const presetBudget = Math.max(1, maxAssets - kwReserve);
  for (const pick of (preset.picks || [])) {
    if (state.placed.length >= presetBudget) break;
    const cnt = Math.trunc(pick.count || 1);
    const allowed = Math.min(cnt, presetBudget - state.placed.length);
    runPick(plan, preset, assets, state, pick, allowed);
  }
  for (const kw of kws) {
    if (state.placed.length >= maxAssets) break;
    const kp = keywordPick(plan, kw);
    const allowed = Math.min(kw.count, maxAssets - state.placed.length);
    runPick(plan, preset, assets, state, kp, allowed, 1.0);
  }
  for (const fp of (preset.fillers || [])) {
    if (state.placed.length >= maxAssets) break;
    runPick(plan, preset, assets, state, fp, maxAssets - state.placed.length);
  }
}

function buildEnv(plan, preset) {
  const env = Object.assign({}, ENVIRONMENTS[preset.env_key || 'day']);
  const mods = plan.modifiers;
  if (mods.time === 'night' && plan.preset !== 'space') {
    Object.assign(env, NIGHT_OVERRIDE);
    env.fog_near = plan.preset !== 'apartment-interior' ? 30.0 : 18.0;
  } else if (mods.time === 'dusk' && ['medieval-village', 'forest-river', 'zombie-survival-map', 'freeform'].includes(plan.preset)) {
    Object.assign(env, { sky: '#e9905e', fog: '#e7a075', sun: '#ffd0a0', sun_intensity: 1.0, sun_pos: [-24.0, 12.0, 10.0] });
  }
  if (mods.weather === 'rain' && plan.preset !== 'space-station') {
    env.sky = mods.time !== 'night' ? '#5f6c78' : '#101826';
    env.fog = mods.time !== 'night' ? '#6d7a86' : '#141c2c';
    env.sun_intensity = Math.min(env.sun_intensity, 0.6);
    env.weather = 'rain';
  } else if (mods.weather === 'snow' && plan.preset !== 'space-station') {
    env.sky = '#cfdbe6'; env.fog = '#d8e2ea'; env.sun = '#eef4ff'; env.weather = 'snow';
  } else if (mods.weather === 'fog' && plan.preset !== 'space-station') {
    env.fog_near = 12.0; env.fog_far = 55.0; env.weather = 'fog';
  }
  env.time = mods.time || (plan.preset === 'space-station' ? 'night' : 'day');
  env.biome = mods.biome;
  return env;
}

// ---------------------------------------------------------------------------
// Procedural geometry builders (identical lists to the Python engine)
// ---------------------------------------------------------------------------
function PBox(P, name, size, pos, color, rot = 0.0, material = 'standard') {
  P.push({ name, shape: 'box', size: [r3(size[0]), r3(size[1]), r3(size[2])], pos: [r3(pos[0]), r3(pos[1]), r3(pos[2])], rot_y: r3(rot), color, material });
}
function PCyl(P, name, radius, height, pos, color, rot = 0.0, material = 'standard', segments = 20) {
  P.push({ name, shape: 'cylinder', radius: r3(radius), height: r3(height), pos: [r3(pos[0]), r3(pos[1]), r3(pos[2])], rot_y: r3(rot), color, material, segments: Math.trunc(segments) });
}

function procMedieval() {
  const P = [];
  PBox(P, 'Ground_Grass', [44, 0.5, 44], [0, -0.25, 0], '#6f9a52');
  PCyl(P, 'Plaza_Cobblestone', 6.2, 0.08, [0, 0.02, 0], '#a9a291', 0, 'standard', 32);
  const roads = [[0, 14, 0], [0, -14, 0], [14, 0, 90], [-14, 0, 90]];
  roads.forEach(([dx, dz, rot], i) => {
    const size = rot === 0 ? [3.6, 0.06, 15.4] : [15.4, 0.06, 3.6];
    PBox(P, 'Road_Dirt_' + (i + 1), size, [dx, 0.015, dz], '#b08a5e');
  });
  const wc = '#8d8a82';
  for (const sgn of [-1, 1]) {
    const z = sgn * 21.7; const tag = sgn < 0 ? 'N' : 'S';
    for (const sx of [-1, 1]) PBox(P, 'Wall_' + tag + '_' + (sx < 0 ? 'W' : 'E'), [19.6, 1.15, 0.6], [sx * 12.0, 0.575, z], wc);
    const x = sgn * 21.7; const tag2 = sgn < 0 ? 'W' : 'E';
    for (const sz of [-1, 1]) PBox(P, 'Wall_' + tag2 + '_' + (sz < 0 ? 'N' : 'S'), [0.6, 1.15, 19.6], [x, 0.575, sz * 12.0], wc);
  }
  return P;
}

function procCity() {
  const P = [];
  PBox(P, 'Ground_Asphalt', [60, 0.5, 60], [0, -0.25, 0], '#34383d');
  PBox(P, 'Road_Main_X', [60, 0.04, 7], [0, 0.02, 0], '#1f2226');
  PBox(P, 'Road_Main_Z', [7, 0.04, 60], [0, 0.02, 0], '#1f2226');
  let n = 0;
  for (let k = -7; k <= 7; k++) {
    if (Math.abs(k) <= 1) continue;
    n++; PBox(P, 'Lane_X_' + String(n).padStart(2, '0'), [1.7, 0.02, 0.16], [k * 4.0, 0.045, 0], '#e9e3c6');
  }
  n = 0;
  for (let k = -7; k <= 7; k++) {
    if (Math.abs(k) <= 1) continue;
    n++; PBox(P, 'Lane_Z_' + String(n).padStart(2, '0'), [0.16, 0.02, 1.7], [0, 0.045, k * 4.0], '#e9e3c6');
  }
  [[0, 5.6, 0], [0, -5.6, 0], [5.6, 0, 90], [-5.6, 0, 90]].forEach(([ox, oz, rot], i) => {
    for (let j = 0; j < 5; j++) {
      const t = (j - 2) * 1.15;
      if (rot === 0) PBox(P, 'Crosswalk_' + i + '_' + j, [0.55, 0.02, 2.2], [t, 0.05, oz], '#e9e3c6');
      else PBox(P, 'Crosswalk_' + i + '_' + j, [2.2, 0.02, 0.55], [ox, 0.05, t], '#e9e3c6');
    }
  });
  PBox(P, 'Sidewalk_N', [60, 0.1, 1.3], [0, 0.05, -4.3], '#78818a');
  PBox(P, 'Sidewalk_S', [60, 0.1, 1.3], [0, 0.05, 4.3], '#78818a');
  PBox(P, 'Sidewalk_W', [1.3, 0.1, 60], [-4.3, 0.05, 0], '#78818a');
  PBox(P, 'Sidewalk_E', [1.3, 0.1, 60], [4.3, 0.05, 0], '#78818a');
  return P;
}

function procZombie() {
  const P = [];
  PBox(P, 'Ground_Dirt', [46, 0.5, 46], [0, -0.25, 0], '#585c46');
  PBox(P, 'Compound_Gravel', [29.0, 0.06, 29.0], [0, 0.02, 0], '#6b6650');
  PBox(P, 'Road_Cracked', [6.4, 0.05, 30], [0, 0.02, -8], '#3d3d3b');
  const cracks = [[-1.2, -16, 3.2, 12], [0.8, -11, 2.6, -18], [-0.5, -5, 2.4, 8], [1.1, 1.5, 2.8, -10], [0.0, 6, 2.2, 14]];
  cracks.forEach(([cx, cz, ln, rot], i) => PBox(P, 'Road_Crack_' + (i + 1), [ln, 0.02, 0.14], [cx, 0.05, cz], '#1d1d1c', rot));
  let idx = 0;
  const steps = Math.round(30.0 / 1.25) + 1;
  for (let si = 0; si < steps; si++) {
    const t = -15.0 + si * 1.25;
    for (let side = 0; side < 4; side++) {
      let x, z;
      if (side === 0) { x = t; z = -15.0; }
      else if (side === 1) { if (Math.abs(t) < 3.2) continue; x = t; z = 15.0; }
      else if (side === 2) { if (Math.abs(Math.abs(t) - 15.0) < 1e-6) continue; x = -15.0; z = t; }
      else { if (Math.abs(Math.abs(t) - 15.0) < 1e-6) continue; x = 15.0; z = t; }
      idx++;
      PCyl(P, 'Palisade_Post_' + String(idx).padStart(3, '0'), 0.17, 2.3, [x, 1.15, z], '#6b4b2f', 0, 'standard', 8);
    }
  }
  PBox(P, 'Palisade_Rail_North', [30, 0.16, 0.16], [0, 1.15, -15], '#5a3e27');
  PBox(P, 'Palisade_Rail_South_W', [11.8, 0.16, 0.16], [-9.1, 1.15, 15], '#5a3e27');
  PBox(P, 'Palisade_Rail_South_E', [11.8, 0.16, 0.16], [9.1, 1.15, 15], '#5a3e27');
  PBox(P, 'Palisade_Rail_West', [0.16, 0.16, 30], [-15, 1.15, 0], '#5a3e27');
  PBox(P, 'Palisade_Rail_East', [0.16, 0.16, 30], [15, 1.15, 0], '#5a3e27');
  PCyl(P, 'Spawn_Pad', 1.1, 0.05, [0, 0.03, -20], '#c0392b', 0, 'standard', 24);
  return P;
}

function procStation() {
  const P = [];
  PCyl(P, 'Platform_Deck', 16.0, 0.5, [0, -0.25, 0], '#2c343d', 0, 'standard', 48);
  PCyl(P, 'Hub_Glow_Ring', 4.55, 0.05, [0, 0.025, 0], '#2fd6c8', 0, 'emissive', 40);
  PCyl(P, 'Hub_Core_Deck', 4.15, 0.06, [0, 0.03, 0], '#39424c', 0, 'standard', 40);
  PBox(P, 'Walkway_N', [0.7, 0.04, 11.4], [0, 0.02, -9.8], '#3f4a55');
  PBox(P, 'Walkway_S', [0.7, 0.04, 11.4], [0, 0.02, 9.8], '#3f4a55');
  PBox(P, 'Walkway_W', [11.4, 0.04, 0.7], [-9.8, 0.02, 0], '#3f4a55');
  PBox(P, 'Walkway_E', [11.4, 0.04, 0.7], [9.8, 0.02, 0], '#3f4a55');
  for (let i = 0; i < 16; i++) {
    if (i === 0 || i === 1 || i === 15) continue;
    const a = i * 22.5;
    const rad = a * Math.PI / 180;
    const x = Math.sin(rad) * 15.75; const z = Math.cos(rad) * 15.75;
    PBox(P, 'Bulkhead_' + String(i).padStart(2, '0'), [5.4, 1.5, 0.4], [x, 0.9, z], '#3f4a55', a);
  }
  PCyl(P, 'Spawn_Pad', 1.2, 0.05, [0, 0.03, -13.2], '#2fd6c8', 0, 'emissive', 24);
  return P;
}

function procForest() {
  const P = [];
  PBox(P, 'Ground_Grass', [56, 0.5, 56], [0, -0.25, 0], '#5f7f48');
  PBox(P, 'River_Bed', [5.2, 0.12, 56], [0, -0.10, 0], '#3a4a3f');
  PBox(P, 'River_Water', [4.6, 0.06, 56], [0, 0.0, 0], '#3f8fbf', 0, 'water');
  PBox(P, 'River_Bank_W', [0.85, 0.14, 56], [-2.75, 0.02, 0], '#8f8a7a');
  PBox(P, 'River_Bank_E', [0.85, 0.14, 56], [2.75, 0.02, 0], '#8f8a7a');
  for (let i = 0; i < 5; i++) PCyl(P, 'Stepping_Stone_' + (i + 1), 0.46, 0.2, [-2.0 + i * 1.0, 0.05, 12.0], '#7a7a78', 0, 'standard', 12);
  PBox(P, 'Path_East', [17.5, 0.04, 1.8], [11.5, 0.02, 0], '#9c8455');
  PBox(P, 'Path_West', [19.0, 0.04, 1.8], [-11.9, 0.02, 0], '#9c8455');
  PCyl(P, 'Clearing_East', 4.4, 0.045, [13.0, 0.02, 0], '#8a7449', 0, 'standard', 28);
  return P;
}

function procInterior() {
  const P = [];
  PBox(P, 'Floor_Slab', [10.8, 0.25, 8.8], [0, -0.165, 0], '#7e6446');
  const cols = ['#b98f5f', '#ad8253'];
  for (let i = 0; i < 8; i++) PBox(P, 'Floor_Plank_' + (i + 1), [10.6, 0.04, 1.0], [0, -0.02, -3.57 + i * 1.02], cols[i % 2]);
  PBox(P, 'Wall_N_Bottom', [10.8, 1.0, 0.18], [0, 0.5, -4.29], '#e9e4da');
  PBox(P, 'Wall_N_Top', [10.8, 0.7, 0.18], [0, 2.35, -4.29], '#e9e4da');
  PBox(P, 'Wall_N_Seg_W', [2.2, 1.0, 0.18], [-4.3, 1.5, -4.29], '#e9e4da');
  PBox(P, 'Wall_N_Seg_C', [3.2, 1.0, 0.18], [0.0, 1.5, -4.29], '#e9e4da');
  PBox(P, 'Wall_N_Seg_E', [2.2, 1.0, 0.18], [4.3, 1.5, -4.29], '#e9e4da');
  PBox(P, 'Wall_S_Left', [6.5, 2.7, 0.18], [-2.15, 1.35, 4.29], '#e9e4da');
  PBox(P, 'Wall_S_Right', [3.3, 2.7, 0.18], [3.75, 1.35, 4.29], '#e9e4da');
  PBox(P, 'Wall_S_Header', [1.0, 0.6, 0.18], [1.6, 2.4, 4.29], '#e9e4da');
  PBox(P, 'Wall_W', [0.18, 2.7, 8.58], [-5.29, 1.35, 0], '#e9e4da');
  PBox(P, 'Wall_E_Bottom', [0.18, 1.0, 8.58], [5.29, 0.5, 0], '#e9e4da');
  PBox(P, 'Wall_E_Top', [0.18, 0.7, 8.58], [5.29, 2.35, 0], '#e9e4da');
  PBox(P, 'Wall_E_Seg_N', [0.18, 1.0, 2.09], [5.29, 1.5, -3.245], '#e9e4da');
  PBox(P, 'Wall_E_Seg_S', [0.18, 1.0, 4.89], [5.29, 1.5, 1.845], '#e9e4da');
  PBox(P, 'Window_N_W', [1.6, 1.0, 0.05], [-2.4, 1.5, -4.29], '#bfe0f0', 0, 'glass');
  PBox(P, 'Window_N_E', [1.6, 1.0, 0.05], [2.4, 1.5, -4.29], '#bfe0f0', 0, 'glass');
  PBox(P, 'Window_E', [0.05, 1.0, 1.6], [5.29, 1.5, -1.4], '#bfe0f0', 0, 'glass');
  PBox(P, 'Door_Frame_L', [0.09, 2.1, 0.24], [1.06, 1.05, 4.29], '#6b4f3a');
  PBox(P, 'Door_Frame_R', [0.09, 2.1, 0.24], [2.14, 1.05, 4.29], '#6b4f3a');
  PBox(P, 'Door_Frame_T', [1.17, 0.09, 0.24], [1.6, 2.145, 4.29], '#6b4f3a');
  PBox(P, 'Baseboard_N', [10.4, 0.1, 0.04], [0, 0.05, -4.18], '#d5cdbf');
  PBox(P, 'Baseboard_S_W', [6.3, 0.1, 0.04], [-2.25, 0.05, 4.18], '#d5cdbf');
  PBox(P, 'Baseboard_S_E', [3.2, 0.1, 0.04], [3.8, 0.05, 4.18], '#d5cdbf');
  PBox(P, 'Baseboard_W', [0.04, 0.1, 8.3], [-5.18, 0.05, 0], '#d5cdbf');
  PBox(P, 'Baseboard_E', [0.04, 0.1, 8.3], [5.18, 0.05, 0], '#d5cdbf');
  PBox(P, 'Rug_Living', [3.4, 0.02, 2.4], [0.4, 0.01, 0.6], '#7d5b4e');
  return P;
}

function procFreeform(plan) {
  const P = [];
  let ground = '#6f9a52';
  if (plan.modifiers.biome === 'snow') ground = '#dfe8ee';
  else if (plan.modifiers.biome === 'sand') ground = '#c9b481';
  PBox(P, 'Ground', [40, 0.5, 40], [0, -0.25, 0], ground);
  PBox(P, 'Path', [40, 0.04, 2.4], [0, 0.02, 0], '#9c8455');
  let n = 0;
  for (let i = -2; i <= 2; i++) {
    const pts = [[i * 8.0, -19.2], [i * 8.0, 19.2], [-19.2, i * 8.0], [19.2, i * 8.0]];
    for (const [x, z] of pts) {
      n++; PBox(P, 'Border_Stone_' + String(n).padStart(2, '0'), [1.6, 0.5, 0.9], [x, 0.25, z], '#8f8a7a');
    }
  }
  return P;
}

const PROC_BUILDERS = {
  'medieval-village': () => procMedieval(),
  'future-city': () => procCity(),
  'zombie-survival-map': () => procZombie(),
  'space-station': () => procStation(),
  'forest-river': () => procForest(),
  'apartment-interior': () => procInterior(),
  'freeform': (plan) => procFreeform(plan),
};

function procTriangles(p) {
  return p.shape === 'box' ? 12 : Math.trunc(p.segments || 16) * 4;
}

function nowIso() { return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'); }

// ---------------------------------------------------------------------------
// Main entry: prompt + catalog -> scene manifest (identical data model to Python)
// ---------------------------------------------------------------------------
export function generateScenePlan(prompt, catalog, options = {}) {
  const packIndex = options.pack_index || {};
  const onlyPack = !!options.only_pack;
  const plan = parsePrompt(prompt, options);
  const preset = PRESETS[plan.preset];
  const assets = compactCatalog(catalog, packIndex, onlyPack);
  const state = newState(plan, preset);
  runSelection(plan, preset, assets, state);

  let scaleFactor = 1.0;
  if (plan.modifiers.scale === 'large') scaleFactor = 1.15;
  else if (plan.modifiers.scale === 'small') scaleFactor = 0.85;

  const placedAssets = [];
  let triPack = 0, triCatalog = 0;
  for (const p of state.placed) {
    const a = p.asset;
    const pack = a.pack;
    triCatalog += a.triangles;
    triPack += pack && pack.triangles ? pack.triangles : a.triangles;
    placedAssets.push({
      id: a.id, title: a.title, title_en: a.title_en, role: p.role, category: a.cat,
      position: [r3(p.x), 0.0, r3(p.z)], rotation_y_deg: r3(p.rot), scale: r3(scaleFactor),
      footprint_m: [r3(a.dims.x), r3(a.dims.y)], height_m: r3(a.dims.z),
      dimensions_m: { x: a.dims.x, y: a.dims.y, z: a.dims.z },
      catalog_triangles: a.triangles, quality: a.quality, license: a.license,
      page_url: a.page_url, preview_url: a.preview_url,
      pack: pack ? { file: pack.file || ('scene_generator/pack/' + a.id + '.glb'), bytes: pack.bytes, triangles: pack.triangles } : null,
      geometry_source: pack ? 'pack' : 'catalog-web-glb',
    });
  }
  const proc = PROC_BUILDERS[plan.preset](plan);
  const env = buildEnv(plan, preset);

  const xs = [], ys = [], zs = [];
  for (const a of placedAssets) {
    const rr = Math.max(a.footprint_m[0], a.footprint_m[1]) / 2.0;
    xs.push(a.position[0] - rr, a.position[0] + rr);
    zs.push(a.position[2] - rr, a.position[2] + rr);
    ys.push(a.position[1] + a.height_m * (a.scale || 1.0));
  }
  for (const p of proc) {
    let hx, hy, hz;
    if (p.shape === 'box') { hx = p.size[0] / 2.0; hy = p.size[1] / 2.0; hz = p.size[2] / 2.0; }
    else { hx = hz = (p.radius || 0.0); hy = (p.height || 0.0) / 2.0; }
    const ry = Math.abs(p.rot_y || 0.0) % 180.0;
    if (ry > 45.0 && ry < 135.0) { const tx = hx; hx = hz; hz = tx; }
    xs.push(p.pos[0] - hx, p.pos[0] + hx);
    zs.push(p.pos[2] - hz, p.pos[2] + hz);
    ys.push(p.pos[1] + hy);
  }
  const bounds = (xs.length && zs.length) ? {
    min: [r3(Math.min(...xs)), r3(Math.min(0.0, ...ys)), r3(Math.min(...zs))],
    max: [r3(Math.max(...xs)), r3(Math.max(...ys)), r3(Math.max(...zs))],
  } : null;

  const procTris = proc.reduce((s, p) => s + procTriangles(p), 0);
  const manifest = {
    schema: SCHEMA,
    generated_at: nowIso(),
    engine: { name: '3DFreeland Scene Generator', version: VERSION, runtime: 'browser' },
    prompt: plan.prompt,
    preset: { id: plan.preset, label: preset.label_ko, label_en: preset.label_en, layout: preset.layout },
    parsed: {
      keywords: plan.keywords.map(k => ({ id: k.id, alias: k.alias, count: k.count, terms: k.terms })),
      modifiers: plan.modifiers,
    },
    seed: plan.seed,
    coordinate_system: { up: '+Y', forward: '+Z', unit: 'meter', floor_plane: 'y=0 (glTF Y-up; equals Blender z=0)', rotation: 'rotation_y_deg around +Y' },
    environment: env,
    assets: placedAssets,
    procedural: proc,
    stats: {
      asset_count: placedAssets.length, procedural_count: proc.length,
      triangles_estimate: triPack + procTris, catalog_triangles: triCatalog, procedural_triangles: procTris,
      bounds,
    },
    attribution: ATTRIBUTION,
    license: LICENSE_TEXT,
  };
  return { manifest, plan };
}
