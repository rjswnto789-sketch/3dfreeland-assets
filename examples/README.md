# 3DFreeland 활용 예제

| 예제 | 설명 | 실행 |
| --- | --- | --- |
| [`python_quickstart.py`](python_quickstart.py) | Python SDK로 검색→바로쓰기→일괄→라이선스→변환·복구·최적화 | `python3 examples/python_quickstart.py` |
| [`js_quickstart.mjs`](js_quickstart.mjs) | JS/TS SDK 동일 흐름 (Node 18+) | `node examples/js_quickstart.mjs` |
| [`threejs_viewer.html`](threejs_viewer.html) | 검색·용도 필터로 3DFreeland 에셋을 찾아 three.js로 바로 로드하는 단일 HTML 뷰어 (CC BY 4.0 크레딧 자동 표시) | 브라우저로 열기 (인터넷 필요). `?id=wine-cellar-cabinet-oak` 로 바로 열기 가능 |
| [`blender_import.py`](blender_import.py) | 에셋 id로 GitHub Releases 원본을 받아 Blender에 임포트하고 출처 표기 출력 | `blender --background --python examples/blender_import.py -- wine-cellar-cabinet-oak glb` |

## 한 줄 요약

```python
# Python
from dfreeland import Client
df = Client()
ready = df.ready('웹 three.js에 넣을 소파', usecase='web')
print(ready.download_url, ready.usage_snippets['threejs'])
```

```js
// JavaScript / TypeScript
import { Client } from '3dfreeland';
const df = new Client();
const ready = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
console.log(ready.download_url, ready.usage_snippets.threejs);
```

```bash
# MCP 서버 (stdio) — Claude Desktop / Cursor / Cline 등
python3 3dfreeland_mcp_server.py
# MCP 서버 (Streamable HTTP + REST)
python3 3dfreeland_mcp_server.py --http --port 8787
```

모든 에셋은 **CC BY 4.0** — 사용 시 아래 형태의 출처 표기를 포함하세요 (도구 `check_3d_license`가 자동 생성).

```
"<에셋 제목>" by 최건주 (3DFreeland) — CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) · source: <에셋 페이지>
```
