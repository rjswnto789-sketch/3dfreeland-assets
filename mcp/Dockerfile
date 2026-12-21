# 3DFreeland MCP server — Python stdlib-only image (no pip install needed)
FROM python:3.12-slim

# MCP Registry ownership verification (must match server.json "name")
LABEL io.modelcontextprotocol.server.name="io.github.rjswnto789-sketch/3dfreeland-assets"

WORKDIR /app
COPY mcp/python/3dfreeland_mcp_server.py /app/3dfreeland_mcp_server.py
COPY command_engine/command_engine.py /app/command_engine/command_engine.py
COPY scene_generator/scene_generator.py /app/scene_generator/scene_generator.py
COPY scene_generator/pack/pack.json /app/scene_generator/pack/pack.json

ENV DF_ASSETS_URL=https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json \
    DF_OUTPUT_DIR=/data
VOLUME ["/data"]
EXPOSE 8787

# stdio (MCP clients):  docker run --rm -i 3dfreeland-mcp
# HTTP (REST + MCP):    docker run --rm -p 8787:8787 3dfreeland-mcp --http --host 0.0.0.0 --port 8787
ENTRYPOINT ["python3", "/app/3dfreeland_mcp_server.py"]
