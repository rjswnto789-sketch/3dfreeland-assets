"""3DFreeland Python SDK — free 3D assets (CC BY 4.0) search, ready-to-use download,
license attribution, and local GLB/OBJ/STL convert / optimize / repair.

Usage:
    from dfreeland import Client
    df = Client()
    hit = df.search("모바일 게임 주방 가전 5만 트라이 이하", limit=3)
    ready = df.ready("웹 three.js에 넣을 소파", usecase="web")
    print(ready["download_url"], ready["usage_snippets"]["threejs"])
"""
from .client import Client, Asset, SearchResult, MCPHttpClient, SDK_VERSION, DEFAULT_RAW_BASE

__all__ = ["Client", "Asset", "SearchResult", "MCPHttpClient", "SDK_VERSION", "DEFAULT_RAW_BASE"]
__version__ = SDK_VERSION
