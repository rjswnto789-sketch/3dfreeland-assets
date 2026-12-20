# ChatGPT — Custom GPT Actions (OpenAI)

ChatGPT(웹)은 로컬 stdio MCP에 직접 붙지 못하므로 **Custom GPT → Actions**로 같은 8개 도구의 REST 표면을 연결합니다.

1. 무료 원격 서버를 배포합니다 (Cloudflare Workers — `mcp/worker/README.md`, `npx wrangler login && npx wrangler deploy --config mcp/worker/wrangler.toml`).
   또는 이미 공개된 엔드포인트가 있으면 그 주소를 사용합니다 (예: `https://3dfreeland-mcp.<your-subdomain>.workers.dev`).
2. ChatGPT → Explore GPTs → Create → Configure → **Actions → Create new action**.
3. Authentication: **None**.
4. Schema: `Import from URL` → `https://<your-worker>/openapi.json`
   (또는 이 저장소의 [`openapi/openapi.json`](../../openapi/openapi.json) 내용을 붙여넣고 `servers[].url`을 배포 주소로 수정).
5. Instructions 예시:

```
You have 3DFreeland free 3D assets (CC BY 4.0, 274 models).
- To find a model: search3dAssets(q=...) or getReadyToUseAsset(q=..., usecase=web|blender|3d-printing|unity|...)
- Ready-to-use answer must include: download_url, chosen_format, a short usage snippet (three.js / Blender), and the CC BY 4.0 attribution (license.attribution_text in get3dAsset / check3dAssetLicense).
- Batch: batchGet3dAssets(ids=[...], formats=["GLB","STL"])
- Before publishing or selling: check3dAssetLicense(id, modified=true|false) and include attribution.plain_ko/plain_en/html. Non-commercial assets (license.commercial=false) must be flagged.
- If search returns fallback=true, tell the user results are suggestions and let them pick.
```
