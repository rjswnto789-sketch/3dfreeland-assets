# 3dfreeland — JavaScript / TypeScript SDK

3DFreeland 무료 3D 에셋(274종 · CC BY 4.0) 검색·바로쓰기·일괄 다운로드·라이선스 표기와
GLB/OBJ/STL 변환·최적화·복구를 제공하는 **zero dependency** JS/TS SDK입니다. (Node 18+, ESM, TypeScript 타입 선언 `index.d.ts` 포함)

## 설치 / 사용

```bash
npm install ./sdk/js        # 또는 저장소 클론 후 상대 경로 import
```

```js
import { Client } from '3dfreeland';   // 로컬 체크아웃이면 './sdk/js/index.mjs'

const df = new Client();               // 기본: GitHub raw assets.json · new Client({ dataUrl: './assets.json' })

// 검색
const r = await df.search('모바일 게임 주방 가전 5만 트라이 이하 CC BY', { limit: 3 });
console.log(r.count, r.results.map((a) => a.id));
console.log(r.results[0].name, r.results[0].triangles, r.results[0].license);

// 바로 쓰기
const ready = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
console.log(ready.download_url, ready.usage_snippets.threejs);

// 상세 · 일괄 · 라이선스
const asset = await df.get('wine-cellar-cabinet-oak');
const batch = await df.batch({ query: '의자', limit: 2, formats: ['GLB', 'STL'] });
const lic = await df.license('wine-cellar-cabinet-oak', { modified: true });

// 다운로드 + SHA-256 검증
const out = await df.download('wine-cellar-cabinet-oak', 'GLB', './wine-cellar.glb');

// 로컬 3D 변환·최적화·복구 (GLB 텍스처 보존)
await df.convert('model.glb', 'obj', { output_path: 'model.obj' });
await df.optimize('model.glb', { preset: 'web', output_path: 'model_web.glb' });
await df.repair('model.glb', { output_path: 'model_fixed.glb' });
```

### TypeScript

```ts
import { Client, type SearchResponse, type ReadyResponse } from '3dfreeland';
const df = new Client();
const res: SearchResponse = await df.search('등대', { limit: 3 });
const ready: ReadyResponse = await df.ready('3D 프린팅할 등대', { usecase: '3d-printing' });
```

### CLI

```bash
node sdk/js/cli.mjs doctor
node sdk/js/cli.mjs search "등대" --limit 3
node sdk/js/cli.mjs ready "웹 three.js에 넣을 소파" --usecase web
node sdk/js/cli.mjs repair model.glb -o model_fixed.glb
node sdk/js/cli.mjs optimize model.glb --preset web -o model_web.glb
node sdk/js/cli.mjs convert model.glb --to obj -o model.obj
```

### 로우 레벨

- `core.mjs` — 플랫폼 중립 `DFCore` (Cloudflare Workers·브라우저에서도 사용, `io: { hasFs: false }`면 변환 결과를 base64로 반환)
- `geometry.mjs` — GLB/OBJ/STL 파서·라이터, 디시메이션, 용접, 진단/복구 (`repairBytes`, `optimizeBytes`, `convertBytes`, `analyzeParts`, `writeGlbFromParts`, …)
- `MCPHttpClient` — `df.mcpHttp('https://.../mcp')` 로 원격 MCP 서버 호출

### 테스트

```bash
cd sdk/js && npm test        # node --test test/*.test.mjs (8 tests)
```

## 라이선스

코드: MIT (`LICENSE-CODE`) · 에셋: CC BY 4.0 등 개별 라이선스 (`LICENSE-ASSETS.md`).
