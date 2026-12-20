# 3DFreeland Assets — 에셋 라이선스 안내 (LICENSE-ASSETS)

이 문서는 3DFreeland 저장소·GitHub Releases·MCP/SDK를 통해 배포되는 **3D 에셋**의 라이선스 조건을 정리한 것입니다.
짧은 라이선스 고지는 [`LICENSE`](LICENSE)에 있습니다. (저장소의 MCP 서버·SDK·문서 **코드**는 별도로 MIT — [`LICENSE-CODE`](LICENSE-CODE).)

- 저작자·제작자: **최건주 (3DFreeland)**
- 기준 데이터: [`api/v1/assets.json`](https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json) 의 각 에셋 `license` 필드 (에셋마다 다를 수 있음)
- 라이선스 자동 판정·표기 문구: MCP 도구 `check_3d_license(asset_id="…")` · SDK `Client().license(asset_id="…")`

---

## 1. 기본 라이선스 — CC BY 4.0 (대부분)

**Creative Commons Attribution 4.0 International** — <https://creativecommons.org/licenses/by/4.0/>
(법적 전문: <https://creativecommons.org/licenses/by/4.0/legalcode.ko>)

### 허용 (출처 표시 조건으로)

| 용도 | 허용 여부 |
| --- | --- |
| 상업적 이용 (게임, 영상·광고, 웹·앱, 상품, 건축 시각화, 3D 프린팅 판매 등) | ✅ 가능 |
| 복제·재배포·공유 | ✅ 가능 |
| 개작·변형·변환·최적화·리메시·리텍스처 | ✅ 가능 |
| 별도 허락·구매·로열티 | ❌ 필요 없음 |

### 의무 사항

1. **저작자 표시** — 적절한 저작자(최건주 · 3DFreeland)를 명시
2. **라이선스 링크** — CC BY 4.0 라이선스 URL 포함
3. **출처 링크** — 에셋 페이지(`https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/{id}`) 또는 GitHub Release URL
4. **변경 표시** — 변환·최적화·편집 등 **변경을 했다면 그 사실을 표시** (예: "Modified from the original.")
5. **고지 유지** — 원본에 포함된 저작권·라이선스 고지를 제거하지 않음

### 금지 사항

- 저작자·라이선스가 이용을 보증·후원한다고 암시하는 표시
- 추가 법적 조건이나 기술적 조치(DRM 등)로 다른 사람의 허용된 이용을 제한하는 행위
- (상표권·초상권 등은 라이선스에서 허락되지 않으며 별도 확인 필요)

### 표기 예시

```
평문 : "대형 원목 와인 셀러 & 진열장" by 최건주 (3DFreeland) — CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) · source: https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/wine-cellar-cabinet-oak
영문 : "Large Oak Wine Cellar Cabinet & Glass-Door Wine Display" by 최건주 (3DFreeland) is licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Source: https://…/model/wine-cellar-cabinet-oak. Changes were made to the original.
HTML : <a href="출처URL">"에셋 제목"</a> by 최건주 (3DFreeland) is licensed under <a href="https://creativecommons.org/licenses/by/4.0/" rel="license">CC BY 4.0</a>. Source: <a href="출처URL">출처URL</a>
```

> 위 문구는 `check_3d_license` / `df.license()` 가 개별 에셋의 제목·저작자·출처·개작 여부(`modified=true`)를 반영해 자동 생성합니다.

---

## 2. 특수 라이선스 에셋 (자동 판정 주의)

`assets.json` 의 `license.id` 가 CC BY 4.0 이 아닌 에셋이 일부 있습니다. 도구·SDK는 `license.commercial`·`license.redistribution`·`license.rightsVerified` 를 그대로 돌려주고, **비상업(commercial=false) 에셋은 상업 이용 불가 경고**를 냅니다.

| `license.id` | 대표 에셋 | 상업 이용 | 재배포 | 조건 |
| --- | --- | --- | --- | --- |
| `CC BY-SA 4.0 + ODbL 1.0` | `hp-paris-eiffel-300m` (파리 에펠탑 디오라마) | ✅ | ✅ | **동일 조건 변경 허락(ShareAlike)** — 개작물도 CC BY-SA 4.0로 배포. 지도 데이터 © OpenStreetMap 기여자, ODbL 1.0 고지 필수 (<https://www.openstreetmap.org/copyright>) |
| `참고 이미지 기반 재구성` · `참고 이미지 기반 3D 재구성` · `사진 참고 3D 재구성` | `hp-forest-ronin` 등 13종 | ❌ 불가 | ❌ 불가 | 사용자 제공 참고 이미지·사진을 바탕으로 재구성한 에셋으로 **비상업·재배포 제한**, 상업 이용 전 권리자(참고 자료 권리자 포함) 별도 허락 필요. `license.attribution` 의 추가 고지 유지 |

- 정확한 목록은 아래 명령으로 확인할 수 있습니다.

```bash
curl -fsSL https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json \
  | python3 -c "import json,sys; d=json.load(sys.stdin); [print(a['id'], '|', a['license']['id'], '| commercial:', a['license']['commercial'], '| restribution:', a['license']['redistribution']) for a in d['assets'] if a['license']['id'] != 'CC BY 4.0']"
```

- 비상업 에셋은 `check_3d_license` 결과의 `restrictions` 에 경고가 포함되며, `allowed.commercial_use` 가 `false` 입니다. 상업 프로젝트에는 반드시 CC BY 4.0 에셋을 선택하세요.

---

## 3. 에셋에 포함된 제3자 요소

- **텍스처·재질**: 3DFreeland가 직접 제작(Blender 절차적/베이킹)했으며 별도 외부 텍스처 라이브러리를 포함하지 않습니다.
- **OpenStreetMap 지도 데이터**: 해당 에셋(에펠탑 디오라마)에 한해 ODbL 1.0 조건이 함께 적용됩니다.
- **폰트·상표·로고**: 에셋에 포함된 상표·브랜드 표기(예: 차량·간판)는 해당 권리자의 상표이며 라이선스에 포함되지 않습니다. 상업 사용 시 상황에 맞게 확인하세요.

---

## 4. 소프트웨어(코드)와의 구분

- `mcp/` · `sdk/` · `scripts/` · `openapi/` · `ai-configs/` · `examples/` · `docs/` 의 **코드·문서**는 MIT License — [`LICENSE-CODE`](LICENSE-CODE)
- `catalog/` · `api/v1/` 메타데이터·GitHub Releases의 3D 파일 등 **에셋**은 이 문서와 [`LICENSE`](LICENSE) 적용
- `api/v1/assets.json` 자체(메타데이터)는 자유롭게 재사용 가능하나, 에셋 이용 시 개별 라이선스 표기를 따라야 합니다.

---

## 5. 문의 · 정정

라이선스나 출처 표기에 대해 궁금한 점 또는 정정 요청은 3DFreeland 페이지 <https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html> 로 연락할 수 있습니다. 오류가 의심될 경우 사용 전에 확인하는 것을 권장합니다.
