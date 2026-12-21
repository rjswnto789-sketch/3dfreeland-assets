#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland MCP 클라이언트 예제 — 외부 AI(Claude Desktop·Cursor·ChatGPT 등)가 호출하는 것과 같은
MCP 도구 `execute_3d_commands`를 stdio JSON-RPC로 실제 호출해 장면을 만들고 GLB/.freeland를 저장합니다.

사용법 (저장소 루트에서):
    python3 examples/command_engine/mcp_client_commands.py
    python3 examples/command_engine/mcp_client_commands.py --project examples/command_engine/projects/primitive-showcase.project.json --out-dir examples/command_engine/results
"""
import os
import sys
import json
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SERVER = os.path.join(REPO, 'mcp', 'python', '3dfreeland_mcp_server.py')
ASSETS = os.path.join(REPO, 'api', 'v1', 'assets.json')
DEFAULT_PROJECT = os.path.join(HERE, 'projects', 'medieval-well-plaza.project.json')


class MCPStdioClient:
    """Minimal MCP stdio client (newline-delimited JSON-RPC 2.0)."""

    def __init__(self, cmd, env=None):
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self._id = 0

    def _send(self, obj):
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + '\n')
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self._id += 1
        mid = self._id
        self._send({'jsonrpc': '2.0', 'id': mid, 'method': method, 'params': params or {}})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError('MCP server closed: ' + (self.proc.stderr.read() or '')[:500])
            try:
                msg = json.loads(line)
            except Exception:
                continue
            if msg.get('id') == mid:
                if 'error' in msg:
                    raise RuntimeError(msg['error'])
                return msg.get('result')

    def notify(self, method, params=None):
        self._send({'jsonrpc': '2.0', 'method': method, 'params': params or {}})

    def initialize(self):
        r = self.request('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': '3dfreeland-example-client', 'version': '1.0.0'}})
        self.notify('notifications/initialized')
        return r

    def call_tool(self, name, arguments):
        r = self.request('tools/call', {'name': name, 'arguments': arguments})
        return r.get('structuredContent') or json.loads(r['content'][0]['text'])

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def main():
    ap = argparse.ArgumentParser(description='3DFreeland MCP execute_3d_commands client example')
    ap.add_argument('--project', default=DEFAULT_PROJECT, help='프로젝트 JSON 경로')
    ap.add_argument('--out-dir', default=os.path.join(HERE, 'results'), help='결과 파일 저장 폴더')
    ap.add_argument('--instruction', default=None, help='자연어 명령 (프로젝트 대신)')
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    env = dict(os.environ, DF_ASSETS_URL=ASSETS, DF_OUTPUT_DIR=args.out_dir)

    client = MCPStdioClient([sys.executable, SERVER], env=env)
    try:
        init = client.initialize()
        print('MCP server:', init['serverInfo']['name'], init['serverInfo']['version'])
        tools = client.request('tools/list')['tools']
        print('tools (%d):' % len(tools), ', '.join(t['name'] for t in tools))

        if args.instruction:
            tool_args = {'instruction': args.instruction, 'output_dir': args.out_dir}
        else:
            with open(os.path.abspath(args.project), encoding='utf-8') as f:
                project = json.load(f)
            tool_args = {'project': project, 'output_dir': args.out_dir}

        out = client.call_tool('execute_3d_commands', tool_args)
        print('execute_3d_commands → ok=%s executed=%s failed=%s entities=%s' % (out.get('ok'), out.get('executed'), out.get('failed'), out.get('entity_count')))
        for r in out.get('results', []):
            if r.get('ok') is False:
                print('  [ERR] #%d %s %s' % (r.get('index', -1), r.get('op'), r.get('error')))
            else:
                detail = r.get('path') or r.get('filename') or ('%s bytes' % r['bytes'] if r.get('bytes') else '')
                print('  [OK ] #%d %-11s %s' % (r.get('index', -1), r.get('op'), detail))
        for o in out.get('outputs', []):
            print('  file:', o.get('path') or o.get('filename'), o.get('bytes'), 'bytes')
        if not out.get('ok'):
            sys.exit(1)
    finally:
        client.close()


if __name__ == '__main__':
    main()
