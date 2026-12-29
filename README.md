# Arch-QA Gate

> **매장유산 발굴조사 납품물(보고서·유물대장·도면/사진·GIS·층위)을 제출하기 전에 검수하는 도구입니다.**
>
> 1. **왜:** 보고서 표와 유물대장의 제원이 다르거나 개인정보가 가려지지 않은 채 납품되는 실수를 제출 전에 찾습니다.
> 2. **무엇을:** 좌표계·인코딩, 유물번호 중복·결번, 표 제원 불일치, 개인정보, 층위 순환 모순을 검사합니다.
> 3. **어떻게:** Python 표준 라이브러리만 써서 인터넷 없이 동작하고, 원본 파일은 고치지 않습니다. 시험은 합성 예제로 했으며, 실제 발굴보고서로는 아직 검증하지 않았습니다.

### 결과 예시

아래는 `python -m arch_qa_gate.v03 --demo`의 결함 예제(가상 자료)에서 실제로 나온 결과의 일부입니다.

| 구분 | 코드 | 찾은 내용 |
|---|---|---|
| 오류 | `TABLE_METRIC_MISMATCH` | CN-2026-001 잔존고: 대장 12.5cm, 보고서 표 125.0cm |
| 오류 | `STRAT_CYCLE_CONFLICT` | 1호 주거지·2호 수혈·3호 구상유구의 선후 관계가 순환 |
| 오류 | `PRIVACY_MASK_REQUIRED` | 개인정보 2종(주민등록번호, 휴대전화번호) 미마스킹 |
| 경고 | `GIS_LEGACY_BESSEL` | 구측지계(EPSG:5174) 사용, GRS80 변환 권장 |

<!-- 결과 화면 삽입 위치
1. python -m arch_qa_gate.v03 --demo --out arch_qa_report_v0.3.json
2. tests/fixtures/arch_ops_dashboard_v0.3.html 을 브라우저로 열고 위 JSON을 불러온 뒤 화면을 캡처
3. docs/images/dashboard_demo.png 로 저장하고 아래 줄의 주석을 해제
![결함 예제를 검수한 대시보드 화면](docs/images/dashboard_demo.png)
-->

[한국어 안내](#한국어-안내) · [사람이 한 일 / AI가 한 일](#이-프로젝트에서-사람이-한-일--ai가-한-일)

---

Read-only pre-delivery quality gate for Korean archaeological excavation deliverables
(매장유산 발굴조사 납품물 사전 검수). `arch_qa_gate` is a dependency-free Python core
(Python standard library only, Python 3.10+) that inspects an excavation deliverable bundle
before it is submitted to a public institution. `qgis_arch_qa_mvp` is the QGIS plugin
wrapper for the same core.

The core checks GIS layers, the artifact registry and media files, HWPX report text and
tables (including privacy masking), and Harris Matrix stratigraphy, then writes reports as
JSON, Markdown/HTML, and a dashboard-compatible JSON payload.

## What it checks (v0.3)

- **GIS**: missing `.prj`, legacy Bessel CRS (`EPSG:5174`) warning, non-Korean-standard CRS
  (supported: `EPSG:5179`, `EPSG:5185`–`5188`, `EPSG:4326`), missing `.cpg`, declared UTF-8 `.cpg`
  with non-UTF-8 `.dbf` bytes (CP949/EUC-KR mismatch), swapped latitude/longitude,
  out-of-bounds coordinates, and near-duplicate sites via grid spatial hashing.
- **Artifact registry and media**: duplicate or empty artifact IDs, sequence gaps, invalid
  measurement values, media file-naming rule violations, missing media files, and orphan
  media files.
- **HWPX reports**: unmasked personal data — resident registration number, mobile phone
  number, personal e-mail, land-owner name and address, lot-number address, and PII or real names that
  remain only in HWPX metadata/preview/ZIP comments (`PRIVACY_MASK_REQUIRED` gate) —
  required sections (`조사개요`, `유구`, `유물`), `<hp:tbl>` table measurement cross-check
  against the registry (`TABLE_METRIC_MISMATCH`, `잔존고`/`기고`/`구경`/`저경`, mm or cm, 0.05 cm tolerance), and
  artifacts registered but not cited in the report body.
- **Stratigraphy (Harris Matrix)**: cycle detection (`STRAT_CYCLE_CONFLICT`) and a
  topologically sorted stratigraphic order.
- **Reproducibility**: a SHA-256 manifest of every file in the bundle and a `CITATION.cff`
  entry included in the report payload.
- **Not checked is reported**: a missing stratigraphy file, an unknown stratigraphy header, or
  registry measurements that no report table covers are reported instead of passing silently.
- **Output**: JSON compatible with the offline dashboard `arch_ops_dashboard_v0.3.html`
  (not served by this repository; a reference copy used for compatibility tests is in
  `tests/fixtures/`).

## Installation

```bash
python -m pip install -e .
```

The core has no third-party runtime dependencies. Development tools (`pytest`, `flake8`)
are listed in `requirements-dev.txt`:

```bash
python -m pip install -r requirements-dev.txt
```

## Usage

### Legacy modular CLI (`arch-qa-gate` / `python -m arch_qa_gate`)

```bash
arch-qa-gate gis points.csv [--epsg 5179] [--max-gap METRES] [--out DIR]
arch-qa-gate registry registry.csv report.csv [--require-region] [--out DIR]
arch-qa-gate hwpx report.hwpx [more.hwpx ...] [--require 유구,출토유물,도면,도판] [--out DIR]
arch-qa-gate harris matrix.json [--out DIR]
arch-qa-gate demo [--out DIR]
```

- `gis` reads a point CSV with `x`/`y` (or `lon`/`lat`) columns.
- `registry` reconciles an artifact registry CSV against the artifact table extracted from a
  report CSV.
- `hwpx` scans `.hwpx`/`.txt` documents (or folders of them) for required terms, leftover
  placeholders, and drawing-number continuity.
- `harris` reads a Harris Matrix from JSON (`layers`/`edges`) or a CSV edge list.
- With `--out DIR`, every command writes `*.json`, `*.md`, and `*.html` reports. The exit
  code is non-zero when the report has a fatal finding.

### v0.3 bundle CLI

```bash
python -m arch_qa_gate.v03 --bundle path/to/bundle --json --out arch_qa_report_v0.3.json
python arch_qa_gate_v0.3.py --bundle path/to/bundle --author "기관명" --json --out arch_qa_report_v0.3.json

python -m arch_qa_gate.v03 --demo --out arch_qa_report_v0.3.json
python arch_qa_gate_v0.3.py --benchmark   # 5,000 artifacts / 1,000 sites, < 1000 ms gate
python arch_qa_gate_v0.3.py --test        # built-in self-test
```

`arch_qa_gate_v0.3.py` is a drop-in wrapper that delegates to `arch_qa_gate.v03`. The
`--json` flag is accepted for CLI parity; machine-readable modes always emit the dashboard
compatible payload. The `--bundle` command exits 0 only when every report passes (no
`ERROR` findings).

Expected bundle layout:

```text
<bundle>/
  gis/                   Shapefiles (.shp/.shx/.dbf/.prj/.cpg) and sites.geojson
  artifact_registry.csv  Artifact registry (유물번호, 잔존고_cm; optional 기고_cm, 구경_cm, 저경_cm)
  media/                 Drawing and photo files referenced by the registry
  report.hwpx            HWPX excavation report
  stratigraphy.csv       Harris Matrix edges (상위유구, 하위유구)
```

## QGIS plugin (`qgis_arch_qa_mvp` 0.3.2)

The plugin targets QGIS 3.28–3.99 and calls the core only across a CLI + JSON boundary (the
core does not import QGIS, and the plugin does not import the core directly). It checks a
selected deliverable folder and shows the PASS/FAIL result with ERROR and WARNING counts.

1. Download `qgis_arch_qa_mvp-0.3.2.zip` from the
   [v0.3.2 release](https://github.com/alsgh9877/arch-qa-gate/releases/tag/v0.3.2) and
   install it in QGIS via *Plugins ▸ Manage and Install Plugins ▸ Install from ZIP*.
2. Run *Plugins ▸ Arch-QA Gate Korea ▸ 매장유산 납품물 검수 실행* and choose the bundle
   folder.
3. For the detailed JSON report, run the bundle CLI above, then open the JSON in
   `arch_ops_dashboard_v0.3.html` on an offline PC.

The plugin needs a Python 3.10+ interpreter; it tries to locate one automatically, and
`ARCH_QA_PYTHON` (or `QGIS_PYTHON`) can point to a specific executable. No additional
packages or internet connection are required. See `qgis_arch_qa_mvp/README.md` and
`qgis_arch_qa_mvp/CHANGELOG.md` for details.

## Repository layout

```text
arch_qa_gate/            Core engine (standard library only)
arch_qa_gate_v0.3.py     v0.3 command-line wrapper
qgis_arch_qa_mvp/        QGIS plugin 0.3.2 (GPL-3.0-or-later)
qgis_plugin_mvp/         Earlier QGIS plugin scaffold (0.1.0)
tests/                   pytest suite and dashboard compatibility fixtures
tools/                   QGIS ZIP builder, icon builder, localization verification
integrations/            Optional profiles/adapters (submission-document-checker,
                         universal-data-reconciler)
docs/                    Release checklist
```

## Development and testing

```bash
python -m pytest
python -m flake8 arch_qa_gate tests tools integrations qgis_plugin_mvp qgis_arch_qa_mvp arch_qa_gate_v0.3.py
python arch_qa_gate_v0.3.py --benchmark
python tools/build_qgis_zip.py --out dist/qgis_arch_qa_mvp-0.3.0.zip
```

GitHub Actions (`ci.yml`) runs lint, `pytest`, the 5,000-artifact / 1,000-site benchmark
gate (< 1000 ms), and the QGIS plugin ZIP build on Python 3.10 and 3.12. Pushing a `v*` or
`qgis-v*` tag runs `release-qgis-plugin.yml`, which verifies the tag matches
`qgis_arch_qa_mvp/metadata.txt`, builds the official-spec ZIP, writes `SHA256SUMS.txt`, and
publishes a GitHub Release.

## Releases

- **v0.3.2** (2026-12-29) — Fixes false errors on valid southern and island coordinates
  (EPSG:5185–5188, and EPSG:5179 up to Dokdo), compares more HWPX measurements, and no longer
  counts in-text figure citations as duplicates. 실제 발굴보고서 HWPX 제원표로는 아직 검증하지 않음 (not yet verified on
  measurement tables of real excavation reports).
- **v0.3.1** (2026-12-21) — QGIS plugin 0.3.1: Korean UI error messages and PyQt6 dialog
  compatibility. Core engine unchanged from 0.3.0.
- **v0.3.0** (2026-12-19) — HWPX `<hp:tbl>` measurement cross-check
  (`TABLE_METRIC_MISMATCH`), privacy masking gate (`PRIVACY_MASK_REQUIRED`), 5,000-artifact
  benchmark under 1 second, offline dashboard JSON, QGIS plugin 0.3.0.

## License

- Core engine `arch_qa_gate` and the offline dashboard HTML: **MIT** (see `LICENSE`).
- QGIS plugin package `qgis_arch_qa_mvp`: **GPL-3.0-or-later** (see
  `qgis_arch_qa_mvp/LICENSE`). When the plugin ZIP bundles a copy of the core, that bundled
  copy is distributed under GPL-3.0-or-later; the upstream core repository remains MIT.
- Third-party components and referenced (non-bundled) assets: `THIRD_PARTY_LICENSES.md`.

## 한국어 안내

Arch-QA Gate는 매장유산 발굴조사 납품물(보고서 HWPX, 유물대장 CSV, 미디어 파일, GIS
레이어, 층위 관계)을 공공기관 제출 전에 검수하는 사전 품질 게이트입니다. 코어 엔진
`arch_qa_gate`는 Python 표준 라이브러리만 사용하므로 망분리 관공서 PC에서도 동작합니다.

- **GIS**: 구측지계(Bessel/EPSG:5174) 경고, `.prj`/`.cpg` 누락, 한국 표준 좌표계
  (EPSG:5179/5185~5188/4326) 불일치, CP949/UTF-8 인코딩 불일치, 위·경도 반전, 범위 이탈,
  근접 중복 유적
- **유물대장·미디어**: 유물번호 중복·누락·결번, 제원값 오류, 파일명 규칙 위반, 누락·고아
  미디어 파일
- **HWPX 보고서**: 미마스킹 개인정보(주민등록번호·휴대전화번호·개인 이메일·토지소유자
  성명·지번 주소·메타데이터 잔존 실명), 필수 목차(`조사개요`, `유구`, `유물`),
  `<hp:tbl>` 표의 잔존고·기고·구경·저경(mm/cm)과 유물대장 교차 검증(`TABLE_METRIC_MISMATCH`), 본문 미인용
  유물
- **좌표 한계**: 5185~5188에서 X·Y를 바꾼 위치도 육지이면(예: 순천, 제주) 뒤바뀜을 알 수 없어 통과합니다.
  5186으로 적은 서해 먼 섬과 울릉도·독도는 오류 대신 원점 확인 경고로 알립니다.
- **검증 한계**: 실제 발굴보고서 HWPX 제원표로는 아직 검증하지 않음.
- **층위(Harris Matrix)**: 순환 모순(`STRAT_CYCLE_CONFLICT`) 탐지 및 위상 정렬 순서 제공
- **재현성**: 묶음 내 모든 파일의 SHA-256 매니페스트와 `CITATION.cff` 생성
- **결과물**: 망분리 대시보드(`arch_ops_dashboard_v0.3.html`)에서 읽는 JSON 리포트.
  QGIS 플러그인(`qgis_arch_qa_mvp` 0.3.2)은 CLI + JSON 경계로 코어를 호출합니다.

## 이 프로젝트에서 사람이 한 일 / AI가 한 일

개발 수준을 과장하지 않기 위해 역할을 구분합니다.

| 구분 | 내용 |
|---|---|
| 저자(사람)가 한 일 | 문제 정의와 기획(납품 전에 어떤 결함을 잡아야 하는지), 검사 항목과 오류·경고 구분 결정, 교차검증 지적의 수용·기각, 공개 범위와 배포 결정 |
| AI와 협업한 일 | 코드 구현의 대부분(Python, QGIS 플러그인), 테스트 코드 작성(OpenCode, Claude Code), 코드 검토와 문서 초안 |
| 아직 못 한 일 | 실제 발굴보고서 HWPX로 하는 검증, 여러 기관 서식에 대한 확인 |

저자가 설명하는 판단 기준:

- **제원 허용 오차 0.05cm:** 제원을 소수 첫째 자리(0.1cm)까지 적는 것을 전제로, 반올림 차이는 넘기고 실제로 다른 값만 잡기 위한 기준입니다.
- **잔존고와 기고의 분리:** 깨진 유물의 남은 높이와 완형의 높이는 뜻이 다르므로 서로 대조하지 않습니다.
- **층위 순환은 오류:** A가 B보다 늦고 B가 A보다 늦을 수는 없으므로, 경고가 아니라 오류로 처리합니다.
