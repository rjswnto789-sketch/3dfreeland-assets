# 3DFreeland MCP — Vercel 배포 (무료 Hobby)

`mcp/worker/worker.js`의 `handleRequest`를 Vercel Edge Function으로 감싼 구성입니다. 같은 8개 도구·REST·Streamable HTTP(`/mcp`)를 제공합니다.

## 배포

```bash
cd serverless/vercel
npx vercel login      # 브라우저 로그인 (1회)
npx vercel --prod     # 프로젝트 루트를 이 저장소로 지정
# → https://<project>.vercel.app/mcp
```

## 엔드포인트

- `POST https://<project>.vercel.app/mcp` — MCP Streamable HTTP
- `GET  https://<project>.vercel.app/health`
- `GET  https://<project>.vercel.app/openapi.json`
- `GET  https://<project>.vercel.app/api/v1/search?q=...` 등 REST

## 연결 설정

```json
{
  "mcpServers": {
    "3dfreeland-assets": { "type": "http", "url": "https://<project>.vercel.app/mcp" }
  }
}
```

> Edge 런타임은 로컬 파일 접근이 없으므로 `convert/optimize/repair`는 `asset_id`/`url` 입력 시 결과를 base64로 반환하거나 로컬 실행 명령을 돌려줍니다.
