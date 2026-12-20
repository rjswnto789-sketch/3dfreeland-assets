# dfreeland — 3DFreeland Python SDK

3DFreeland 무료 3D 에셋(274종 · CC BY 4.0) 검색·바로쓰기·일괄 다운로드·라이선스 표기와
GLB/OBJ/STL 변환·최적화·복구를 제공하는 **표준 라이브러리 전용(zero dependency)** Python SDK입니다. (Python 3.9+)

## 설치

```bash
pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"
# 로컬 체크아웃에서: pip install ./sdk/python
```

## 사용

```python
from dfreeland import Client

df = Client()   # 기본: GitHub raw assets.json · Client('/path/to/assets.json') 로 오프라인 사용 가능

# 1) 검색 (한/영 자연어 + 필터 + 실패 시 자동 대체 제안)
r = df.search("모바일 게임 주방 가전 5만 트라이 이하 CC BY", limit=3)
print(r.count, [a.id for a in r.results])
print(r.results[0].name, r.results[0].triangles, r.results[0].license)

# 2) 에셋 상세
a = df.get("wine-cellar-cabinet-oak")
print(a.specs.dimensions_m, a.download.files[0].url, a.attribution_text)

# 3) 바로 쓰는 에셋 — 검색→최적 포맷→직링크→스니펫→출처 표기 1회
ready = df.ready("웹 three.js에 넣을 소파", usecase="web")
print(ready.download_url)
print(ready.usage_snippets["threejs"])

# 4) 일괄 + 다운로드 매니페스트
b = df.batch(query="의자", limit=2, formats=["GLB", "STL"])
print(b.count, b.download_manifest.file_count, b.download_manifest.total_bytes)

# 5) 라이선스 + 출처 표기 문구
lic = df.license(asset_id="wine-cellar-cabinet-oak", modified=True)
print(lic.license.commercial, lic.attribution.plain_en)

# 6) 다운로드 + SHA-256 검증
out = df.download("wine-cellar-cabinet-oak", format="GLB", output_path="./wine-cellar.glb")
print(out["verified"], out["path"])

# 7) 로컬 3D 변환·최적화·복구 (GLB 텍스처 보존)
df.convert("model.glb", "obj", output_path="model.obj")
df.optimize("model.glb", preset="web", output_path="model_web.glb")
df.repair("model.glb", output_path="model_fixed.glb")          # 바닥 z=0, 퇴화 제거, 용접, 노멀/감김
```

### CLI

```bash
3dfreeland search "등대" --format STL --limit 3
3dfreeland get wine-cellar-cabinet-oak
3dfreeland ready "웹 three.js에 넣을 소파" --usecase web
3dfreeland license wine-cellar-cabinet-oak --modified
3dfreeland download wine-cellar-cabinet-oak --format GLB -o ./model.glb
3dfreeland convert model.glb --to obj -o model.obj
3dfreeland optimize model.glb --preset web -o model_web.glb
3dfreeland repair model.glb -o model_fixed.glb
3dfreeland tools
3dfreeland doctor
```

### 주요 메서드

| 메서드 | 설명 |
| --- | --- |
| `search(query, category=, license=, format=, module_spec=, usecase=, max_triangles=, limit=, sort=)` | `SearchResult(results, count, fallback, suggestions, did_you_mean, …)` |
| `get(asset_id, include_similar=False)` | 상세 `Asset` (specs, download.files, license, attribution_text) |
| `ready(query, usecase=, format=, asset_id=)` | `chosen_format`, `download_url`, `usage_snippets`, `license.attribution_text`, `warning` |
| `batch(ids=, query=, limit=, formats=, …)` | `items`, `download_manifest`, `not_found` |
| `license(asset_id=, modified=False, use_case=)` | `license`, `allowed`, `obligations`, `restrictions`, `attribution` |
| `download(asset_id, format='GLB', output_path=)` | 파일 저장 + SHA-256 검증 |
| `convert / optimize / repair(...)` | 로컬 3D 처리 (원본 유지, 새 파일 저장) |
| `tools()`, `call_tool(name, args)` | MCP 서버와 같은 도구 정의/직접 호출 |
| `Client.mcp_http(url)` | MCP Streamable HTTP 원격 클라이언트 (`initialize`, `list_tools`, `call_tool`) |

## 라이선스

- 코드: MIT (저장소 루트 `LICENSE-CODE`) · 에셋: CC BY 4.0 등 개별 라이선스 (`LICENSE-ASSETS.md`) — 출처 표기는 `license()` 가 자동 생성합니다.
- 서버 데이터: <https://github.com/rjswnto789-sketch/3dfreeland-assets>
- 문서: <https://rjswnto789-sketch.github.io/3dfreeland-assets/>
