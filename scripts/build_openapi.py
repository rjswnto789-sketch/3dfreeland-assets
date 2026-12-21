#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate openapi/openapi.json (OpenAPI 3.1.0) for the 3DFreeland MCP server REST surface."""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def q(name, desc, typ='string', required=False, enum=None, **kw):
    schema = {'type': typ}
    if enum:
        schema['enum'] = enum
    schema.update(kw)
    return {'name': name, 'in': 'query', 'required': required, 'description': desc, 'schema': schema}


def body_ref(name):
    return {'required': True, 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/' + name}}}}


def resp(desc, ref):
    return {'description': desc, 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/' + ref}}}}


PATHS = {
    '/health': {'get': {'operationId': 'getHealth', 'tags': ['Discovery'], 'summary': '서버 상태와 에셋 수', 'responses': {'200': resp('OK', 'HealthResponse')}}},
    '/api/v1/tools': {'get': {'operationId': 'listTools', 'tags': ['Discovery'], 'summary': 'MCP 도구 정의(JSON Schema) 목록', 'responses': {'200': resp('도구 목록', 'ToolsResponse')}}},
    '/api/v1/search': {'get': {
        'operationId': 'search3dAssets', 'tags': ['Search'],
        'summary': '자연어·필터로 3D 에셋 검색 (검색 실패 시 유사 대체 모델 자동 제안)',
        'description': '한국어/영어 자연어 쿼리에서 용도·삼각형 상한("5만 트라이 이하" → 50000)·라이선스("CC BY")를 자동 해석합니다. 정확히 일치하는 에셋이 없으면 results는 비고 fallback=true와 suggestions(유사 대체 모델)를 반환합니다.',
        'parameters': [
            q('q', '자연어 검색어. 예: "모바일 게임 주방 가전 5만 트라이 이하 CC BY", "outdoor bbq under 50k triangles"', required=True),
            q('category', '카테고리 한글명 또는 영문 id (가구, 소품, 건축, 건축·도시, 자연, 게임 소품, SF, 캐릭터·동물)'),
            q('license', '라이선스 필터: "CC BY 4.0", "CC BY", "commercial", "CC BY-SA", "CC0"'),
            q('format', '필수 포맷: GLB, GLTF, BLEND, FBX, OBJ, STL, TEXTURE_2K, COMPLETE'),
            q('module_spec', '모듈·파이프라인 규격 필터: web, threejs, unity, unreal, godot, blender, archviz, mobile, vr, 3d-printing, pbr-2k, rigged'),
            q('usecase', '용도 가중치: mobile-game, pc-game, web, vr-ar, archviz, render, 3d-printing'),
            q('max_triangles', '삼각형 수 상한 (정수)', typ='integer', minimum=0),
            q('limit', '최대 결과 수 (기본 6, 최대 30)', typ='integer', minimum=1, maximum=30, default=6),
            q('sort', '정렬', enum=['relevance', 'quality', 'triangles_asc', 'triangles_desc', 'newest']),
        ],
        'responses': {'200': resp('검색 결과(저토큰 간결 형식)', 'SearchResponse'), '400': resp('잘못된 요청', 'ErrorResponse')},
    }},
    '/api/v1/ready': {'get': {
        'operationId': 'getReadyToUseAsset', 'tags': ['Search'],
        'summary': '검색→최적 포맷→직링크→사용 스니펫→출처 표기까지 1회 호출',
        'description': '용도(web/threejs/blender/unity/unreal/godot/archviz/render/3d-printing 등)에 맞는 포맷과 다운로드 URL, three.js·Blender·trimesh·curl 스니펫, CC BY 4.0 출처 표기를 한 번에 반환합니다.',
        'parameters': [
            q('q', '원하는 에셋 설명. 예: "웹 three.js에 넣을 소파", "blender용 와인장"'),
            q('usecase', 'web, threejs, mobile-game, pc-game, unity, unreal, godot, blender, archviz, render, 3d-printing'),
            q('format', '선호 포맷: GLB, STL, FBX, OBJ, BLEND (없으면 용도에 맞춰 자동)'),
            q('license', '라이선스 필터'), q('max_triangles', '삼각형 상한', typ='integer'), q('module_spec', '모듈 규격 필터'),
            q('asset_id', '검색 없이 특정 에셋 id로 바로 받기'),
        ],
        'responses': {'200': resp('바로 쓰는 에셋 응답', 'ReadyResponse'), '400': resp('잘못된 요청', 'ErrorResponse')},
    }},
    '/api/v1/assets/{id}': {'get': {
        'operationId': 'get3dAsset', 'tags': ['Search'], 'summary': '에셋 1종 상세(규격·축·원점·라이선스·파일별 직링크·SHA-256)',
        'parameters': [{'name': 'id', 'in': 'path', 'required': True, 'description': '에셋 id (예: wine-cellar-cabinet-oak)', 'schema': {'type': 'string'}}, q('similar', '1이면 유사 에셋 목록 포함')],
        'responses': {'200': resp('에셋 상세', 'AssetDetail'), '404': resp('에셋 없음', 'ErrorResponse')},
    }},
    '/api/v1/batch': {'post': {
        'operationId': 'batchGet3dAssets', 'tags': ['Search'], 'summary': '여러 에셋 일괄 조회 + 다운로드 매니페스트',
        'requestBody': body_ref('BatchRequest'), 'responses': {'200': resp('일괄 조회 결과·매니페스트', 'BatchResponse')},
    }},
    '/api/v1/license/{id}': {'get': {
        'operationId': 'check3dAssetLicense', 'tags': ['License'], 'summary': '에셋 라이선스 판정 + 출처 표기 문구 생성',
        'parameters': [{'name': 'id', 'in': 'path', 'required': True, 'description': '에셋 id', 'schema': {'type': 'string'}}, q('modified', '1이면 개작(변환·최적화) 사실 고지 문구 추가')],
        'responses': {'200': resp('라이선스 응답', 'LicenseResponse'), '404': resp('에셋 없음', 'ErrorResponse')},
    }},
    '/api/v1/license': {'get': {
        'operationId': 'check3dLicense', 'tags': ['License'], 'summary': '에셋 없이 라이선스 종류로 표기 문구 생성',
        'parameters': [q('license', '라이선스 id (기본 CC BY 4.0)'), q('title', '작품 제목'), q('modified', '1이면 개작 고지 추가')],
        'responses': {'200': resp('라이선스 응답', 'LicenseResponse')},
    }},
    '/api/v1/convert': {'post': {
        'operationId': 'convert3dModel', 'tags': ['Geometry'], 'summary': 'GLB↔OBJ↔STL 변환',
        'description': 'input_path(로컬), url, asset_id 중 하나와 output_format(glb|obj|stl)을 받아 실제 변환합니다. GLB↔OBJ/STL은 Y-up↔Z-up 축을 자동 변환합니다. 원격(Worker) 모드에서 로컬 파일에 접근할 수 없으면 로컬 실행 명령(local_command)을 반환합니다.',
        'requestBody': body_ref('ConvertRequest'), 'responses': {'200': resp('변환 결과(또는 로컬 실행 명령)', 'GeometryResponse')},
    }},
    '/api/v1/optimize': {'post': {
        'operationId': 'optimize3dModel', 'tags': ['Geometry'], 'summary': '용도별 프리셋으로 폴리곤·용량 최적화 (GLB 텍스처 보존)',
        'requestBody': body_ref('OptimizeRequest'), 'responses': {'200': resp('최적화 결과 통계', 'GeometryResponse')},
    }},
    '/api/v1/repair': {'post': {
        'operationId': 'repair3dModel', 'tags': ['Geometry'], 'summary': '메시 진단·복구 (퇴화 삼각형·용접·노멀·감김·바닥 z=0)',
        'requestBody': body_ref('RepairRequest'), 'responses': {'200': resp('진단·복구 보고서', 'GeometryResponse')},
    }},
    '/api/v1/scene': {'post': {
        'operationId': 'generate3dScene', 'tags': ['Scene'], 'summary': '자연어 3D 장면 생성 — 카탈로그 에셋 자동 배치 + 절차적 환경 → 실제 .glb + 배치 매니페스트',
        'description': '6개 프리셋(medieval-village, future-city, zombie-survival-map, space-station, forest-river, apartment-interior)과 자유 키워드 조합을 해석해 에셋을 자동 선정·충돌 회피 배치(바닥 y=0)하고 절차적 지형·도로·담장·강·방을 생성한 뒤 실제 .glb(glTF 2.0)와 배치 매니페스트 .json을 저장합니다. prompt가 필요합니다. 예: {"prompt": "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루", "seed": 42}.',
        'requestBody': body_ref('SceneRequest'),
        'responses': {'200': resp('장면 생성 결과 (GLB 경로·통계·에셋 배치)', 'SceneResponse'), '400': resp('잘못된 요청', 'ErrorResponse')},
    }},
    '/api/v1/commands': {'post': {
        'operationId': 'execute3dCommands', 'tags': ['Command', 'Scene'],
        'summary': 'Open 3D Command Engine — 구조화된 명령 8종(search/create/place/modify/optimize/build_scene/save/export) 또는 자연어 실행',
        'description': ('외부 AI 에이전트가 3DFreeland의 실제 3D 엔진을 JSON 명령으로 직접 조작합니다. 요청 본문은 {commands:[...]}, {project:{name, commands:[...]}}, 또는 {instruction:"자연어 ..."} 중 하나입니다. '
                        '명령: search(카탈로그 검색) · create(기본 도형 box/sphere/cylinder/cone/torus/plane/capsule 또는 카탈로그 에셋) · place(에셋 배치, 위치 생략 시 충돌 회피 자동 배치) · '
                        'modify(위치·회전·스케일·재질/색상) · optimize(장면 전체 기준 삼각형 최적화) · build_scene(자연어 장면 → 에셋+절차적 환경 엔티티) · '
                        'save(.freeland 프로젝트 + Git 커밋 페이로드 + 명시적 동의(consent.agreed=true) 시에만 커뮤니티 제출 JSON) · export(GLb/OBJ/STL). '
                        'export/save는 output_dir(기본 DF_OUTPUT_DIR 또는 임시 폴더)에 실제 파일로 저장됩니다. 자동 게시 없음. 예: {"commands":[{"op":"build_scene","prompt":"해 질 녘 중세 마을, 우물과 대장간, 나무 4그루","seed":42},{"op":"export","format":"glb"},{"op":"save","name":"my-scene"}],"output_dir":"./out"}'),
        'requestBody': body_ref('CommandRequest'),
        'responses': {'200': resp('명령 실행 결과 (명령별 결과·엔티티·출력 파일)', 'CommandResponse'), '400': resp('잘못된 요청', 'ErrorResponse')},
    }},
    '/mcp': {
        'post': {
            'operationId': 'mcpStreamableHttp', 'tags': ['MCP'], 'summary': 'MCP Streamable HTTP (JSON-RPC 2.0)',
            'description': 'MCP JSON-RPC 2.0 메시지(initialize, tools/list, tools/call 등)를 POST합니다. 알림(notifications/*)은 202 Accepted로 응답합니다.',
            'requestBody': {'required': True, 'content': {'application/json': {'schema': {'type': 'object', 'description': 'JSON-RPC 2.0 요청', 'properties': {'jsonrpc': {'const': '2.0'}, 'id': {}, 'method': {'type': 'string'}, 'params': {'type': 'object'}}, 'required': ['jsonrpc', 'method']}}}},
            'responses': {'200': {'description': 'JSON-RPC 2.0 응답', 'content': {'application/json': {'schema': {'type': 'object'}}}}, '202': {'description': '알림 수신(본문 없음)'}, '400': resp('파싱 오류', 'ErrorResponse')},
        },
        'get': {'operationId': 'mcpGetNotAllowed', 'tags': ['MCP'], 'summary': '405 — Streamable HTTP는 POST만 사용', 'responses': {'405': resp('Method Not Allowed', 'ErrorResponse')}},
    },
}

SCHEMAS = {
    'CommandRequest': {'type': 'object', 'properties': {
        'commands': {'type': 'array', 'items': {'type': 'object'}, 'description': '구조화 명령 배열. 예: [{"op":"build_scene","prompt":"중세 마을, 우물과 대장간","seed":42},{"op":"export","format":"glb"}]'},
        'project': {'type': 'object', 'description': '완성 3D 프로젝트 JSON {name, commands:[...]}'},
        'instruction': {'type': 'string', 'description': '자연어 명령 또는 JSON 명령 문자열'},
        'prompt': {'type': 'string', 'description': '자연어 장면 프롬프트 축약 (build_scene + export glb)'},
        'command': {'type': 'object', 'description': '단일 명령 객체'},
        'output_dir': {'type': 'string', 'description': 'export/save 파일 저장 폴더'},
        'emit_files': {'type': 'boolean', 'default': True},
        'return_entities': {'type': 'boolean', 'default': False},
        'include_freeland': {'type': 'boolean', 'default': False},
        'stop_on_error': {'type': 'boolean', 'default': False}},
    },
    'CommandResponse': {'type': 'object', 'properties': {
        'ok': {'type': 'boolean'}, 'executed': {'type': 'integer'}, 'failed': {'type': 'integer'}, 'input_kind': {'type': 'string', 'enum': ['json', 'natural']},
        'schema': {'type': 'string', 'const': '3dfreeland.command-engine/1.0'}, 'engine': {'type': 'object'},
        'results': {'type': 'array', 'items': {'type': 'object'}, 'description': '명령별 결과 (index, op, ok, summary 또는 error)'},
        'entity_count': {'type': 'integer'}, 'assets': {'type': 'integer'}, 'primitives': {'type': 'integer'},
        'scene': {'type': ['object', 'null']}, 'outputs': {'type': 'array', 'items': {'type': 'object'}},
        'last_export': {'type': ['object', 'null']}, 'last_save': {'type': ['object', 'null']},
        'web_page': {'type': 'string'}, 'elapsed_s': {'type': 'number'},
    }},
    'ErrorResponse': {'type': 'object', 'properties': {'error': {'type': 'string'}, 'hint': {'type': 'string'}, 'did_you_mean': {'type': 'array', 'items': {'type': 'string'}}}},
    'HealthResponse': {'type': 'object', 'properties': {'status': {'type': 'string', 'const': 'ok'}, 'name': {'type': 'string'}, 'title': {'type': 'string'}, 'version': {'type': 'string'}, 'mcp_protocol': {'type': 'string'}, 'transports': {'type': 'array', 'items': {'type': 'string'}}, 'assets': {'type': 'integer'}, 'data_url': {'type': 'string'}, 'time': {'type': 'string'}}},
    'ToolDef': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'title': {'type': 'string'}, 'description': {'type': 'string'}, 'inputSchema': {'type': 'object'}, 'annotations': {'type': 'object'}}},
    'ToolsResponse': {'type': 'object', 'properties': {'tools': {'type': 'array', 'items': {'$ref': '#/components/schemas/ToolDef'}}}},
    'AssetSummary': {'type': 'object', 'description': '저토큰 간결 에셋 요약', 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string', 'description': '한국어 제목'}, 'name_en': {'type': 'string'}, 'category': {'type': 'string'},
        'triangles': {'type': ['integer', 'null']}, 'dim_m': {'type': 'array', 'items': {'type': 'number'}, 'minItems': 3, 'maxItems': 3, 'description': '[X(width), Y(depth), Z(height)] meter'},
        'quality': {'type': 'integer', 'description': '품질 점수 0~100'}, 'formats': {'type': 'array', 'items': {'type': 'string'}},
        'license': {'type': 'string'}, 'usecases': {'type': 'array', 'items': {'type': 'string'}}, 'glb': {'type': ['string', 'null'], 'description': '웹 GLB 직링크'}, 'page': {'type': ['string', 'null'], 'description': '에셋 페이지'},
        'match': {'type': 'array', 'items': {'type': 'string'}, 'description': '일치한 검색 토큰'}, 'suggested_because': {'type': 'string'},
    }},
    'SearchResponse': {'type': 'object', 'properties': {
        'query': {'type': 'string'}, 'count': {'type': 'integer'}, 'total_matches': {'type': 'integer'},
        'results': {'type': 'array', 'items': {'$ref': '#/components/schemas/AssetSummary'}},
        'filters': {'type': 'object'}, 'parsed_max_triangles': {'type': 'integer'}, 'parsed_usecase': {'type': 'array', 'items': {'type': 'string'}},
        'fallback': {'type': 'boolean'}, 'suggestions': {'type': 'array', 'items': {'$ref': '#/components/schemas/AssetSummary'}},
        'did_you_mean': {'type': 'object', 'additionalProperties': {'type': 'string'}}, 'corrected_query': {'type': 'string'},
        'relaxed': {'type': 'object'}, 'hint': {'type': 'string'},
    }},
    'AssetFile': {'type': 'object', 'properties': {'format': {'type': 'string'}, 'filename': {'type': 'string'}, 'bytes': {'type': ['integer', 'null']}, 'sha256': {'type': ['string', 'null']}, 'url': {'type': 'string'}, 'description': {'type': 'string'}}},
    'AssetDetail': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'}, 'name_en': {'type': 'string'}, 'category': {'type': 'object'},
        'license': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'url': {'type': 'string'}, 'commercial': {'type': 'boolean'}, 'redistribution': {'type': ['boolean', 'null']}, 'attribution': {'type': 'string'}}},
        'specs': {'type': 'object', 'properties': {'dimensions_m': {'type': 'object', 'properties': {'x': {'type': 'number'}, 'y': {'type': 'number'}, 'z': {'type': 'number'}}}, 'units': {'type': 'string'}, 'axes': {'type': 'string'}, 'origin': {'type': 'string'}, 'triangles': {'type': ['integer', 'null']}, 'vertices': {'type': ['integer', 'null']}, 'meshes': {'type': ['integer', 'null']}, 'objects': {'type': ['integer', 'null']}, 'materials': {'type': ['integer', 'null']}, 'texture_resolution': {'type': ['string', 'null']}, 'texture_sets_count': {'type': ['integer', 'null']}, 'texture_sets': {'type': 'array', 'items': {'type': 'string'}}, 'rigged': {'type': 'boolean'}, 'animations': {'type': 'array'}, 'web_glb_bytes': {'type': ['integer', 'null']}}},
        'quality': {'type': 'object'}, 'usecases': {'type': 'array', 'items': {'type': 'string'}}, 'usecase_scores': {'type': 'object'}, 'formats': {'type': 'object'},
        'download': {'type': 'object', 'properties': {'page_url': {'type': ['string', 'null']}, 'web_glb_url': {'type': ['string', 'null']}, 'preview_image_url': {'type': ['string', 'null']}, 'viewer_url': {'type': ['string', 'null']}, 'release_tag': {'type': ['string', 'null']}, 'release_url': {'type': ['string', 'null']}, 'files': {'type': 'array', 'items': {'$ref': '#/components/schemas/AssetFile'}}}},
        'tags': {'type': 'array', 'items': {'type': 'string'}}, 'description_ko': {'type': 'string'}, 'description_en': {'type': 'string'}, 'attribution_text': {'type': 'string'}, 'updated_at': {'type': ['string', 'null']}, 'similar': {'type': 'array', 'items': {'$ref': '#/components/schemas/AssetSummary'}},
    }},
    'ReadyResponse': {'type': 'object', 'properties': {
        'asset': {'$ref': '#/components/schemas/AssetSummary'}, 'chosen_format': {'type': 'string'}, 'download_url': {'type': 'string'}, 'download_kind': {'type': 'string', 'enum': ['web_glb', 'release', 'release_complete', 'page']},
        'sha256': {'type': ['string', 'null']}, 'bytes': {'type': ['integer', 'null']}, 'filename': {'type': ['string', 'null']}, 'usecase': {'type': ['string', 'null']}, 'format_note': {'type': ['string', 'null']},
        'alternatives': {'type': 'array', 'items': {'type': 'object', 'properties': {'url': {'type': 'string'}, 'kind': {'type': 'string'}, 'label': {'type': 'string'}, 'format': {'type': 'string'}, 'bytes': {'type': 'integer'}, 'sha256': {'type': 'string'}}}},
        'license': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'url': {'type': 'string'}, 'commercial': {'type': 'boolean'}, 'attribution_text': {'type': 'string'}}},
        'usage_snippets': {'type': 'object', 'properties': {'threejs': {'type': 'string'}, 'blender': {'type': 'string'}, 'python_trimesh': {'type': 'string'}, 'curl': {'type': 'string'}, 'slicer': {'type': 'string'}, 'attribution': {'type': 'string'}}},
        'specs': {'type': 'object'}, 'next_options': {'type': 'array', 'items': {'type': 'string'}}, 'ready': {'type': 'boolean'}, 'fallback': {'type': 'boolean'}, 'warning': {'type': 'string'}, 'search_meta': {'type': 'object'},
    }},
    'BatchRequest': {'type': 'object', 'properties': {
        'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': '에셋 id 목록 (최대 60)'}, 'query': {'type': 'string', 'description': 'ids 대신 검색어로 상위 N개 일괄 조회'},
        'limit': {'type': 'integer', 'default': 5}, 'formats': {'type': 'array', 'items': {'type': 'string'}, 'description': '받을 포맷 목록. 기본 ["GLB"]'},
        'category': {'type': 'string'}, 'license': {'type': 'string'}, 'usecase': {'type': 'string'}, 'max_triangles': {'type': 'integer'}, 'module_spec': {'type': 'string'}, 'include_sha256': {'type': 'boolean', 'default': True},
    }},
    'BatchResponse': {'type': 'object', 'properties': {
        'count': {'type': 'integer'}, 'items': {'type': 'array', 'items': {'$ref': '#/components/schemas/AssetSummary'}},
        'download_manifest': {'type': 'object', 'properties': {'generated_at': {'type': 'string'}, 'file_count': {'type': 'integer'}, 'total_bytes': {'type': 'integer'}, 'license': {'type': 'string'}, 'attribution_required': {'type': 'boolean'}, 'files': {'type': 'array', 'items': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'format': {'type': 'string'}, 'filename': {'type': 'string'}, 'url': {'type': 'string'}, 'bytes': {'type': 'integer'}, 'sha256': {'type': 'string'}}}}}},
        'not_found': {'type': 'array', 'items': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'did_you_mean': {'type': 'array', 'items': {'type': 'string'}}}}}, 'query': {'type': 'object'},
    }},
    'LicenseResponse': {'type': 'object', 'properties': {
        'asset_id': {'type': ['string', 'null']}, 'title': {'type': 'string'}, 'title_en': {'type': 'string'}, 'author': {'type': 'string'}, 'source_url': {'type': 'string'},
        'license': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'name': {'type': 'string'}, 'url': {'type': 'string'}, 'commercial': {'type': 'boolean'}, 'redistribution': {'type': ['boolean', 'null']}, 'share_alike': {'type': ['boolean', 'null']}, 'attribution_required': {'type': 'boolean'}, 'rights_verified': {'type': ['boolean', 'null']}, 'share_alike_notice': {'type': 'string'}}},
        'use_case': {'type': 'string'}, 'allowed': {'type': 'object', 'properties': {'commercial_use': {'type': 'boolean'}, 'redistribution': {'type': 'boolean'}, 'modify': {'type': 'boolean'}, 'commercial_summary': {'type': 'string'}}},
        'obligations': {'type': 'array', 'items': {'type': 'string'}}, 'restrictions': {'type': 'array', 'items': {'type': 'string'}},
        'attribution': {'type': 'object', 'properties': {'plain_ko': {'type': 'string'}, 'plain_en': {'type': 'string'}, 'html': {'type': 'string'}, 'markdown': {'type': 'string'}, 'short_credit': {'type': 'string'}, 'modified_notice': {'type': 'string'}, 'include_in_readme': {'type': 'boolean'}}},
        'modified': {'type': 'boolean'}, 'notes': {'type': 'array', 'items': {'type': 'string'}},
    }},
    'ConvertRequest': {'type': 'object', 'required': ['output_format'], 'properties': {
        'input_path': {'type': 'string', 'description': '로컬 파일 경로 (.glb/.obj/.stl)'}, 'url': {'type': 'string', 'description': '원격 모델 직링크'}, 'asset_id': {'type': 'string', 'description': '3DFreeland 에셋 id'},
        'input_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']}, 'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']}, 'output_path': {'type': 'string'}, 'include_mtl': {'type': 'boolean', 'default': True}, 'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
    }},
    'OptimizeRequest': {'type': 'object', 'properties': {
        'input_path': {'type': 'string'}, 'url': {'type': 'string'}, 'asset_id': {'type': 'string'},
        'preset': {'type': 'string', 'enum': ['mobile-game', 'web', 'vr-ar', 'pc-game', 'archviz', 'render', '3d-printing'], 'description': 'mobile-game 1.5만 · web 3만 · vr-ar 4.5만 · pc-game 8만 · archviz 50% · render 70% · 3d-printing 용접만'},
        'target_triangles': {'type': 'integer', 'minimum': 100}, 'ratio': {'type': 'number', 'exclusiveMinimum': 0, 'exclusiveMaximum': 1},
        'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']}, 'output_path': {'type': 'string'}, 'keep_textures': {'type': 'boolean', 'default': True}, 'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
    }},
    'RepairRequest': {'type': 'object', 'properties': {
        'input_path': {'type': 'string'}, 'url': {'type': 'string'}, 'asset_id': {'type': 'string'}, 'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']}, 'output_path': {'type': 'string'},
        'floor_to_zero': {'type': 'boolean', 'default': True}, 'center_xy': {'type': 'boolean', 'default': False}, 'recompute_normals': {'type': 'boolean', 'default': False}, 'weld': {'type': 'boolean', 'default': True}, 'fix_winding': {'type': 'boolean', 'default': True}, 'remove_degenerate': {'type': 'boolean', 'default': True}, 'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
    }},
    'SceneRequest': {'type': 'object', 'properties': {
        'prompt': {'type': 'string', 'description': '자연어 장면 설명 (한/영). 예: "중세 마을, 우물과 대장간, 밤, 나무 4그루"'},
        'preset': {'type': 'string', 'enum': ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior', 'freeform']},
        'seed': {'type': 'integer', 'minimum': 0}, 'max_assets': {'type': 'integer', 'minimum': 4, 'maximum': 36, 'default': 18},
        'output_path': {'type': 'string'}, 'manifest_path': {'type': 'string'}, 'include_glb': {'type': 'boolean', 'default': True},
        'include_manifest': {'type': 'boolean', 'default': False}, 'only_pack': {'type': 'boolean', 'default': True}, 'mode': {'type': 'string', 'enum': ['auto', 'plan_only'], 'default': 'auto'},
    }, 'required': ['prompt']},
    'SceneResponse': {'type': 'object', 'properties': {
        'ok': {'type': 'boolean'}, 'executed': {'type': 'boolean'}, 'prompt': {'type': 'string'}, 'preset': {'type': 'object'}, 'seed': {'type': 'integer'},
        'parsed': {'type': 'object'}, 'stats': {'type': 'object'}, 'assets': {'type': 'array', 'items': {'type': 'object'}},
        'environment': {'type': 'object'}, 'glb': {'type': ['object', 'null'], 'description': 'output_path·bytes·sha256·assets_embedded·assets_missing'}, 'manifest_path': {'type': 'string'},
        'web_page': {'type': 'string'}, 'license': {'type': 'string'}, 'attribution': {'type': 'string'}, 'error': {'type': 'string'},
    }},
    'GeometryResponse': {'type': 'object', 'properties': {
        'ok': {'type': 'boolean'}, 'executed': {'type': 'boolean'}, 'output_path': {'type': 'string'}, 'output_base64': {'type': 'string', 'description': '원격 모드에서 반환되는 결과 파일'}, 'filename': {'type': 'string'}, 'output_mtl_path': {'type': ['string', 'null']},
        'input_format': {'type': 'string'}, 'output_format': {'type': 'string'}, 'bytes_in': {'type': 'integer'}, 'bytes_out': {'type': 'integer'}, 'triangles_in': {'type': ['integer', 'null']}, 'triangles_out': {'type': ['integer', 'null']}, 'dimensions_m': {'type': ['object', 'null']}, 'z_min': {'type': ['number', 'null']},
        'stats': {'type': 'object', 'description': 'optimize 전후 통계 (before_tris, after_tris, reduction_pct, textures_preserved 등)'}, 'diagnosis_and_repair': {'type': 'object', 'description': 'repair 전후 진단·복구 보고서'}, 'notes': {'type': 'array', 'items': {'type': 'string'}}, 'local_command': {'type': 'string'}, 'params': {'type': 'object'}, 'error': {'type': 'string'},
    }},
}

SPEC = {
    'openapi': '3.1.0',
    'info': {
        'title': '3DFreeland AI Agent Asset Network API',
        'version': '2.2.0',
        'summary': '무료 3D 에셋 284종 검색·바로쓰기·일괄 다운로드·변환·최적화·복구·라이선스·자연어 3D 장면 생성·Open 3D Command Engine(명령 8종) API (MCP 10 도구의 REST/HTTP 표면)',
        'description': ('3DFreeland(3D 프리랜드)의 무료 3D 에셋 네트워크 API입니다. 모든 에셋은 CC BY 4.0 등 공개 라이선스이며 로그인 없이 다운로드할 수 있습니다.\n\n'
                        '- 이 명세는 MCP 서버의 REST 엔드포인트(`/api/v1/*`)와 MCP Streamable HTTP(`POST /mcp`)를 설명합니다.\n'
                        '- ChatGPT Custom GPT → Actions에 이 OpenAPI를 붙이면 MCP 도구(REST 표면)를 그대로 호출할 수 있습니다. 자연어 3D 장면 생성은 `POST /api/v1/scene`, 외부 AI의 3D 엔진 명령 실행은 `POST /api/v1/commands`를 쓰세요.\n'
                        '- 로컬 실행: `python3 3dfreeland_mcp_server.py --http --port 8787` 또는 `node mcp/node/server.mjs --http --port 8787`\n'
                        '- 원격 배포: `mcp/worker/wrangler.toml` (Cloudflare Workers 무료) — servers의 worker URL을 배포 도메인으로 바꿔 쓰세요.\n'
                        '- 정적 데이터: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json'),
        'contact': {'name': '3DFreeland — 최건주', 'url': 'https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html'},
        'license': {'name': 'CC BY 4.0 (assets) / MIT (code)', 'url': 'https://creativecommons.org/licenses/by/4.0/'},
    },
    'servers': [
        {'url': 'http://127.0.0.1:8787', 'description': '로컬 MCP HTTP 서버 (Python `--http` 또는 Node `--http`)'},
        {'url': 'https://3dfreeland-mcp.example.workers.dev', 'description': 'Cloudflare Worker 배포 후 실제 서브도메인으로 교체'},
    ],
    'tags': [
        {'name': 'Discovery', 'description': '상태·도구·보조 정보'}, {'name': 'Search', 'description': '검색·상세·바로쓰기·일괄 조회'},
        {'name': 'Scene', 'description': '자연어 3D 장면 생성(에셋 자동 배치 + 절차적 환경 → GLB)'},
        {'name': 'Command', 'description': 'Open 3D Command Engine — 구조화된 명령 8종(search/create/place/modify/optimize/build_scene/save/export)'},
        {'name': 'Geometry', 'description': 'GLB/OBJ/STL 변환·최적화·복구'}, {'name': 'License', 'description': '라이선스 판정·출처 표기 문구'},
        {'name': 'MCP', 'description': 'MCP Streamable HTTP (JSON-RPC 2.0)'},
    ],
    'paths': PATHS,
    'components': {'schemas': SCHEMAS},
    'x-mcp-endpoint': '/mcp',
    'x-3dfreeland-data': 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json',
}

if __name__ == '__main__':
    out = os.path.join(ROOT, 'openapi', 'openapi.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(SPEC, f, ensure_ascii=False, indent=1)
    print('openapi', out, os.path.getsize(out), 'bytes · paths', len(PATHS), '· schemas', len(SCHEMAS))
