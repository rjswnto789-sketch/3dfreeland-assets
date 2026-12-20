# HuggingFace Docker Space — 3DFreeland MCP (Streamable HTTP + REST)
# Space 저장소에 이 Dockerfile과 mcp/python/3dfreeland_mcp_server.py 를 함께 올리세요.
FROM python:3.12-slim

WORKDIR /app
COPY 3dfreeland_mcp_server.py /app/3dfreeland_mcp_server.py

ENV DF_ASSETS_URL=https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json \
    PORT=7860

EXPOSE 7860
CMD ["python3", "/app/3dfreeland_mcp_server.py", "--http", "--host", "0.0.0.0", "--port", "7860"]
