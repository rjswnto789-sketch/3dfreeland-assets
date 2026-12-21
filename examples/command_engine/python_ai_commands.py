#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland Open 3D Command Engine — 외부 AI 연동 예제 (Python, 표준 라이브러리만).

완성 3D 프로젝트 JSON(명령 시퀀스)을 실제 Command Engine으로 실행해 GLB/OBJ/STL과 .freeland 파일을 만듭니다.

사용법 (저장소 루트에서):
    python3 examples/command_engine/python_ai_commands.py
    python3 examples/command_engine/python_ai_commands.py --project examples/command_engine/projects/primitive-showcase.project.json
    python3 examples/command_engine/python_ai_commands.py --instruction "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기"
    python3 examples/command_engine/python_ai_commands.py --out-dir /tmp/my_scene

같은 명령을 외부 AI 에이전트(Claude/Cursor/ChatGPT…)가 실행하려면:
  - MCP 도구 `execute_3d_commands` (mcp/python/3dfreeland_mcp_server.py 또는 mcp/node/server.mjs)
  - REST `POST /api/v1/commands` (로컬 `--http` 서버)
  - 브라우저 JSON 실행기 https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html (URL ?project= / postMessage)
"""
import os
import sys
import json
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'command_engine'))

import command_engine as ce  # noqa: E402

DEFAULT_PROJECT = os.path.join(HERE, 'projects', 'medieval-well-plaza.project.json')


def _fill_paths(data, out_dir):
    """export/save 명령에 파일 경로가 없으면 out_dir 안에 저장하도록 채웁니다."""
    if not isinstance(data, dict) or not isinstance(data.get('commands'), list):
        return data
    name = str(data.get('name') or '3dfreeland_scene')
    for c in data['commands']:
        if not isinstance(c, dict):
            continue
        op = str(c.get('op') or '').lower()
        if op == 'export' and not c.get('path'):
            fmt = str(c.get('format') or 'glb').lower()
            stem = os.path.splitext(str(c.get('filename') or name))[0]
            c['path'] = os.path.join(out_dir, stem + '.' + fmt)
        if op == 'save' and not c.get('path'):
            nm = str(c.get('name') or name)
            c['path'] = os.path.join(out_dir, ce.slug(nm) + '.freeland')
    return data


def main():
    ap = argparse.ArgumentParser(description='3DFreeland Command Engine — Python AI integration example')
    ap.add_argument('--project', default=None, help='프로젝트 JSON 경로 (기본: projects/medieval-well-plaza.project.json)')
    ap.add_argument('--instruction', default=None, help='자연어 명령 (프로젝트 대신)')
    ap.add_argument('--out-dir', default=os.path.join(HERE, 'results'), help='결과 파일 저장 폴더')
    ap.add_argument('--catalog', default=os.path.join(REPO, 'api', 'v1', 'assets.json'), help='assets.json 경로')
    ap.add_argument('--pack-dir', default=os.path.join(REPO, 'scene_generator', 'pack'), help='씬 LOD 팩 폴더')
    ap.add_argument('--allow-remote', action='store_true', help='팩에 없는 에셋은 GitHub Release에서 내려받기 허용')
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    with open(args.catalog, encoding='utf-8') as f:
        catalog = json.load(f)

    engine = ce.CommandEngine(catalog=catalog, pack_dir=args.pack_dir, output_dir=args.out_dir, allow_remote=args.allow_remote)

    if args.instruction:
        inp = args.instruction
    else:
        project_path = args.project or DEFAULT_PROJECT
        with open(project_path, encoding='utf-8') as f:
            inp = json.load(f)
        _fill_paths(inp, args.out_dir)
        if isinstance(inp, dict) and isinstance(inp.get('commands'), list):
            for c in inp['commands']:
                if isinstance(c, dict) and c.get('op') == 'save':
                    c.setdefault('path', os.path.join(args.out_dir, ce.slug(c.get('name') or inp.get('name') or 'project') + '.freeland'))

    result = engine.run(inp)

    print('3DFreeland Command Engine %s — %s 모드' % (ce.COMMAND_ENGINE_VERSION, result['input_kind']))
    for r in result['results']:
        status = 'OK ' if r.get('ok') else 'ERR'
        msg = r.get('error') if not r.get('ok') else ce.summarize_result(r.get('op'), r)
        print('  [%s] #%d %-11s %s' % (status, r['index'], r.get('op'), msg))
    st = result['state']
    print('엔티티 %d개 (에셋 %d · 기본도형 %d)' % (st['entity_count'], st['assets'], st['primitives']))
    for o in st['outputs']:
        print('  파일: %s (%s bytes)' % (o.get('path') or o.get('filename'), o.get('bytes')))
    if not result['ok']:
        sys.exit(1)


if __name__ == '__main__':
    main()
