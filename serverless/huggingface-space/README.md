---
title: 3DFreeland MCP Server
emoji: 🧊
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# 3DFreeland MCP Server — HuggingFace Docker Space

무료 Docker Space로 3DFreeland MCP 서버(8개 도구, Streamable HTTP `/mcp` + REST `/api/v1/*`)를 호스팅합니다.

## 배포 (무료, HuggingFace 로그인 필요)

1. https://huggingface.co/new-space → Space 이름 `3dfreeland-mcp` · SDK **Docker** · Template **Blank** · Public 생성
2. Space 저장소에 아래 두 파일을 업로드:
   - 이 폴더의 `Dockerfile`
   - 저장소의 `mcp/python/3dfreeland_mcp_server.py` (같은 이름으로 루트에)
3. Space가 빌드되면:
   - `https://<username>-3dfreeland-mcp.hf.space/health`
   - `https://<username>-3dfreeland-mcp.hf.space/mcp` (POST, MCP Streamable HTTP)
   - `https://<username>-3dfreeland-mcp.hf.space/openapi.json`

## 연결

```json
{ "mcpServers": { "3dfreeland-assets": { "type": "http", "url": "https://<username>-3dfreeland-mcp.hf.space/mcp" } } }
```

> Space는 공개(public) 인터넷에 열리므로 파일 쓰기 경로(convert 출력 등)는 Space의 임시 파일시스템에만 저장됩니다. 로컬 변환이 필요하면 stdio 서버를 권장합니다.
