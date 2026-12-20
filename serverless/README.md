# 무료 원격 호스팅 배포 구성

stdio 로컬 서버(Python/Node)는 로그인 없이 바로 동작합니다. 아래는 **공개 URL**로 원격 MCP(`POST /mcp`) + REST(`/api/v1/*`)를 열고 싶을 때 쓰는 무료 호스팅 구성입니다. 모두 계정 로그인만 필요하고 비용은 0원입니다.

| 호스팅 | 폴더 | 배포 명령 | 무료 조건 | 상태 |
| --- | --- | --- | --- | --- |
| Cloudflare Workers | [`../mcp/worker`](../mcp/worker) | `npx wrangler login && npx wrangler deploy --config mcp/worker/wrangler.toml` | 100k req/day | 구성·테스트 완료 (배포는 Cloudflare 로그인 필요) |
| Vercel (Edge) | [`vercel`](vercel) | `cd serverless/vercel && npx vercel login && npx vercel --prod` | Hobby | 구성 완료 (배포는 Vercel 로그인 필요) |
| HuggingFace Docker Space | [`huggingface-space`](huggingface-space) | Space 생성 후 `Dockerfile` + `3dfreeland_mcp_server.py` 업로드 | CPU Basic 무료 | 구성 완료 (HF 로그인 필요) |
| GitHub Pages (정적 문서·OpenAPI) | [`../docs`](../docs) | `main` 브랜치 `/docs` → Settings → Pages | 무료 | 배포됨 — https://rjswnto789-sketch.github.io/3dfreeland-assets/ |
| Docker (self-host) | [`../mcp/Dockerfile`](../mcp/Dockerfile) | `docker build -f mcp/Dockerfile -t 3dfreeland-mcp . && docker run --rm -p 8787:8787 3dfreeland-mcp --http --host 0.0.0.0 --port 8787` | 무료 | 동작 |

> 원격(Worker/Vercel/Edge) 런타임은 로컬 파일시스템이 없으므로 `convert_3d_model` / `optimize_3d_model` / `repair_3d_model`은 `asset_id`나 `url`을 받아 결과를 `output_base64`로 반환하거나, 입력이 없으면 로컬 실행 명령(`local_command`)을 반환합니다. 로컬 파일을 직접 변환하려면 stdio 서버 또는 로컬 `--http` 서버를 쓰세요.
