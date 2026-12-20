# MCP Registry 자동 배포 워크플로 (수동 설치 필요)

GitHub 연결(GitHub App)에 `workflows` 권한이 없어 이 저장소는 `.github/workflows/` 파일을 직접 푸시할 수 없습니다.
아래 한 번만 저장소 관리자가 설치하면 공식 MCP Registry(registry.modelcontextprotocol.io)에 자동 등록됩니다.

1. GitHub 웹 → 이 저장소 → **Add file → Create new file** → 경로 `.github/workflows/publish-mcp-registry.yml`
2. 이 폴더의 [`publish-mcp-registry.yml`](publish-mcp-registry.yml) 내용을 그대로 붙여넣기 → Commit
3. **Settings → Actions → General** 에서 Actions 허용(기본 허용), **Settings → Code and automation → Actions → Workflow permissions** 는 기본값이면 됨(워크플로가 `permissions:`를 자체 선언)
4. 저장소 **Actions** 탭 → *Publish to MCP Registry (OCI · GHCR)* → **Run workflow** (또는 `git tag v2.0.0 && git push origin v2.0.0`)

동작 내용:
- Python/Node 테스트 실행
- `mcp/Dockerfile`(라벨 `io.modelcontextprotocol.server.name=io.github.rjswnto789-sketch/3dfreeland-assets`)을 빌드해 `ghcr.io/rjswnto789-sketch/3dfreeland-mcp:2.0.0` 로 푸시 (GITHUB_TOKEN, packages: write)
- `mcp-publisher`(v1.8.41, cosign 검증) `login github-oidc` → `publish` → 레지스트리 이름 `io.github.rjswnto789-sketch/3dfreeland-assets`

> Docker Hub/PyPI/npm 로그인이 필요 없고, `server.json`·`Dockerfile` 라벨·워크플로 세 파일이 서로 맞도록 이미 준비되어 있습니다.
