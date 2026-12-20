# 3DFreeland MCP — Cloudflare Workers (무료 플랜) 배포

`worker.js`는 Cloudflare Workers 무료 플랜에서 동작하는 원격 **Streamable HTTP MCP 서버**입니다.
Node·Python 서버와 같은 8개 도구를 제공합니다 (원격이므로 `convert/optimize/repair`는 `asset_id`/`url` 입력 시 결과를 base64로 반환하거나 로컬 실행 명령을 돌려줍니다).

## 엔드포인트

| 경로 | 용도 |
| --- | --- |
| `POST /mcp` | MCP Streamable HTTP (JSON-RPC 2.0) — Cursor·Cline·Claude 등 원격 MCP 클라이언트 |
| `GET /health` | 상태·에셋 수 |
| `GET /openapi.json` | OpenAPI 3.1 (ChatGPT Custom GPT Actions용) |
| `GET /api/v1/search?q=` · `/ready?q=` · `/assets/{id}` · `/license/{id}` · `/tools` | REST 보조 API |
| `POST /api/v1/batch` · `/convert` · `/optimize` · `/repair` | REST 도구 호출 |

## 배포 (계정 로그인 필요 — 무료)

```bash
# 저장소 루트에서
npx wrangler login          # 브라우저에서 Cloudflare 계정 로그인 (1회)
npx wrangler deploy --config mcp/worker/wrangler.toml
# → https://3dfreeland-mcp.<your-subdomain>.workers.dev/mcp
```

또는 Cloudflare 대시보드 → Workers & Pages → Create Worker → `worker.js` 내용 붙여넣기 → Deploy.
`wrangler.toml`의 `main`은 `mcp/worker/` 기준이므로 `cd mcp/worker && npx wrangler deploy` 도 가능합니다 (그 경우 `worker.js`의 `../../sdk/js/core.mjs` import가 함께 번들됩니다).

## 배포 후 연결

```json
{
  "mcpServers": {
    "3dfreeland-assets": { "type": "http", "url": "https://3dfreeland-mcp.<your-subdomain>.workers.dev/mcp" }
  }
}
```

ChatGPT Custom GPT → Actions에 `https://3dfreeland-mcp.<your-subdomain>.workers.dev/openapi.json` 을 붙이면 됩니다.
