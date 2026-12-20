#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sync the single source of truth MCP server into its distribution copies.

  mcp/python/3dfreeland_mcp_server.py  (canonical)
    -> sdk/python/3dfreeland/_server.py      (Python SDK core)
    -> api/v1/3dfreeland_mcp_server.py       (raw GitHub single-file download path)

Run from repo root:  python3 scripts/sync_core.py
"""
import os, shutil, hashlib, sys, json, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'mcp', 'python', '3dfreeland_mcp_server.py')
COPIES = [os.path.join(ROOT, 'sdk', 'python', 'dfreeland', '_server.py'),
          os.path.join(ROOT, 'api', 'v1', '3dfreeland_mcp_server.py')]


def main():
    raw = open(SRC, 'rb').read()
    sha = hashlib.sha256(raw).hexdigest()
    text = raw.decode('utf-8')
    for dst in COPIES:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        header = '# AUTO-GENERATED from mcp/python/3dfreeland_mcp_server.py by scripts/sync_core.py — do not edit here.\n'
        with open(dst, 'wb') as f:
            f.write(header.encode('utf-8') + raw)
        print('synced', os.path.relpath(dst, ROOT), len(raw), 'bytes')
    print('source sha256', sha)


if __name__ == '__main__':
    main()
