# Arch-QA Gate v0.3 릴리스 체크리스트 (`feat/arch-qa-v0.3`)

최종 갱신: 2026-12-19 (KST)
범위: #81 Phase 2 — 표 파싱 모듈화·5천건 벤치마크 CI·QGIS 공식 저장소 심사 규격·대시보드 JSON 호환·릴리스 체크리스트.
입력 반영: Muse 1 `qgis_plugin_listing_kr_en.md`·`overseas_method_kr_spec.md`(seq 82/85), Muse 2 라이선스 감사·HWPX 마스킹 기준표(seq 83/87), 면접 Q&A(seq 88). 모두 Google Drive `Arch-QA_Project_Materials` 및 Pachat seq 87·88에서 확인.

## 1. 구현 산출물과 검증 명령

| 항목 | 산출물 | 검증 |
|---|---|---|
| HWPX `<hp:tbl>` 표 파서 분리 | `arch_qa_gate/hwpx_table.py` | `pytest tests/test_v03.py -k hwpx_table` |
| Grid Spatial Hashing 분리 | `arch_qa_gate/spatial_hash.py` | `pytest tests/test_v03.py -k grid_spatial` |
| v0.3 엔진·CLI (`--benchmark`, `--demo --json --out`, `--bundle --json`) | `arch_qa_gate/v03.py`, `arch_qa_gate_v0.3.py` | `python arch_qa_gate_v0.3.py --benchmark`, `python arch_qa_gate_v0.3.py --test` |
| GitHub Actions `pytest` + `--benchmark`(<1000 ms) | `.github/workflows/ci.yml` | `feat/arch-qa-v0.3` push/PR 시 자동 실행 |
| 대시보드 드래그앤드롭 호환 회귀 | `tests/test_dashboard_compat.py`, `tests/dashboard_parser_runner.cjs`, `tests/fixtures/arch_ops_dashboard_v0.3.html`, `tests/fixtures/arch_qa_report_v0.3.json` | `pytest tests/test_dashboard_compat.py` (실제 HTML의 `loadJsonPayload`·`renderQA`를 Node 가짜 DOM에서 실행) |
| QGIS 공식 패키지 | `qgis_arch_qa_mvp/` (`metadata.txt`, `LICENSE`, `icon.png` 64×64, `icon_24.png` 24×24, `__init__.py`, `arch_qa_plugin.py`, `README.md`, `CHANGELOG.md`) | `pytest tests/test_qgis_arch_qa_mvp.py` |
| 태그 푸시 ZIP 자동 릴리스 | `.github/workflows/release-qgis-plugin.yml`, `tools/build_qgis_zip.py` | `python tools/build_qgis_zip.py` |
| HWPX 개인정보 마스킹 게이트 | `arch_qa_gate/privacy_audit.py`, `tests/test_privacy_audit.py` | `pytest tests/test_privacy_audit.py` |
| 제3자 자산 목록 | `THIRD_PARTY_LICENSES.md` | 패키징 시 ZIP에 동봉 |

로컬 실행 기준: `flake8` 0건, `pytest` 전 테스트 통과, `--benchmark` 1초 미만(최종 수치는 이 문서 말미 "최종 검증 기록"). GitHub Actions는 원격 push를 하지 않았으므로 **워크플로우 파일 작성·로컬 동등 명령 검증까지** 완료이고 원격 실행은 미검증이다.

## 2. Muse 1 metadata 문안 반영 (QGIS 공식 저장소)

`qgis_arch_qa_mvp/metadata.txt`에 Muse 1 제안본을 반영했다. 영문이 기본 노출 문안이며 국문은 `README.md`에 병기할 수 있다.

- `name=Arch-QA Gate Korea`
- `qgisMinimumVersion=3.28`, `qgisMaximumVersion=3.99`
- `version=0.3.0`
- `category=Vector`, `icon=icon.png`, `experimental=True`, `deprecated=False`
- `tags=archaeology,korea,qa,harris-matrix,crs,epsg5179,hwpx,reproducibility`
- `description`: 한국 매장유산 납품물 품질 게이트 — GIS·유물대장·HWPX 보고서 표·Harris Matrix 층위·개인정보 마스킹을 무의존성으로 검수 (영문 문안 반영)
- `about`: GIS(Bessel·인코딩·위경도 반전·근접 중복), 유물대장(중복·결번·고아/누락 미디어), HWPX(개인정보·표 제원·미인용 유물), Harris Matrix 순환 탐지, JSON 대시보드, SHA-256 manifest·CITATION.cff, 망분리 PC 동작 (영문 문안 반영)
- `changelog`: 0.3.0(`TABLE_METRIC_MISMATCH`, 5,000건 벤치마크 <1s, 오프라인 대시보드 JSON, 개인정보 마스킹 게이트) + 0.2.0 스캐폴딩
- 국문 `description`: "한국 매장유산 납품물 품질 게이트: GIS·유물대장·HWPX 보고서 표·Harris Matrix 층위·개인정보 마스킹을 무의존성으로 한 번에 검수합니다."
- 국문 `about`: Muse 1 `qgis_plugin_listing_kr_en.md` 36–49행 문안을 `README.md`에 반영.

### 민호 확정 대기 (제출 전 필수)

| metadata 키 | 현재 값 | 처리 |
|---|---|---|
| `email` | `REPLACE_WITH_OWNER_EMAIL` | 민호 실제 연락처로 교체 |
| `repository` | `https://github.com/REPLACE_WITH_OWNER/arch-qa-gate` | 실제 GitHub 저장소 URL |
| `tracker` | `https://github.com/REPLACE_WITH_OWNER/arch-qa-gate/issues` | 실제 이슈 URL |
| `homepage` | `https://github.com/REPLACE_WITH_OWNER/arch-qa-gate` | 실제 홈페이지 URL |

`python tools/build_qgis_zip.py --strict`와 `release-qgis-plugin` 워크플로우는 placeholders가 남아 있으면 릴리스 빌드를 실패시킨다. `example.com`·`example` 주소를 그대로 제출하면 안 된다.

### 스크린샷 3컷 촬영 가이드 (Muse 1)

공통: QGIS 3.34 LTR 이상, 1920×1080, 밝은 테마, 합성 데모 데이터(`arch_qa_report_v0.3.json` 결함 제출물)만 사용. 실제 유적 좌표·실명·지번 금지. 각 PNG 파일명 `screenshot_1_menu.png` 형식.

1. `screenshot_1_menu.png` — **메뉴 진입**: 플러그인 메뉴(또는 툴바 아이콘)가 펼쳐진 QGIS 메인 창. 배경 레이어는 데모 유적 분포 1개만.
2. `screenshot_2_report.png` — **결함 리포트**: 검수 결과 대화상자/패널에 `TABLE_METRIC_MISMATCH`, `GIS_LEGACY_BESSEL`, `PII_RRN` 등 대표 코드가 보이도록 스크롤 조정.
3. `screenshot_3_harris.png` — **Harris Matrix 검증**: `STRAT_CYCLE_CONFLICT` 검출 결과와 유구 관계도(표토층 → 1호_주거지 → 2호_수혈 → 생토층, 순환 경고)를 함께 표시.

### `TABLE_METRIC_MISMATCH` 문구 검수 결과

- 현행은 **잔존고 단일 제원**만 비교한다(대장 `잔존고_cm` ↔ HWPX 표 `잔존고` 열, 허용 오차 0.05 cm).
- v0.3 모듈화본 문구: `HWPX 표 제원 불일치({유물번호}, 잔존고): 대장 {x}cm vs 보고서 표 {y}cm.` — Muse 1 제안대로 제원명 `잔존고`를 포함해 향후 제원 확장 시 구분 가능하게 했다.
- 확장 보류: 구경·저경·기벽두께는 추정/복원치 표기(`( )`, 추정, 복원, ≈, ±) 분리와 mm→cm 단위 환산 규칙을 먼저 정한 뒤 추가한다. 현재 파서는 `estimated` 플래그만 내부 제공하고 ERROR 대신 WARNING 분리는 후속이다.
- 출처: Muse 1 `qgis_plugin_listing_kr_en.md` 80–99행.

## 3. Muse 2 라이선스 감사 반영

결정(Muse 2 seq 87):

| 대상 | 라이선스 | 구현 |
|---|---|---|
| 코어 엔진 `arch_qa_gate` | **MIT 유지** | `pyproject.toml` `license = {text = "MIT"}` |
| QGIS 플러그인 래퍼 `qgis_arch_qa_mvp` | **GPL-3.0-or-later** | `LICENSE`에 GPL-3.0 전문, `__init__.py`·`arch_qa_plugin.py` 헤더, `metadata.txt` 문안 |
| 오프라인 대시보드 HTML | MIT | 코드 변경 없음 |
| 플러그인 ZIP에 동봉된 코어 사본 | GPL-3.0-or-later 배포본으로 취급 | `tools/build_qgis_zip.py`가 `qgis_arch_qa_mvp/arch_qa_gate/`로 동봉, 업스트림 MIT 표기는 유지 |

- **GPL-3.0-or-later 선택 이유**: MIT는 GPLv2/v3 모두 호환되지만 Apache-2.0은 GPLv3와만 호환되고 GPLv2와 충돌한다. 기존 자산에 Apache가 섞일 가능성을 고려하면 GPL-2.0-only는 위험하고 GPL-3.0-or-later가 안전하다.
- **분리 경계**: 코어는 `qgis`/`PyQt`를 import하지 않고, 플러그인은 `arch_qa_gate`를 직접 import하지 않는다. 플러그인은 `python -m arch_qa_gate.v03 --bundle ... --json` **CLI + JSON**으로만 통신한다. `tools/build_qgis_zip.py`와 `tests/test_qgis_arch_qa_mvp.py`가 이 경계를 CI에서 검사한다.
- **듀얼 라이선스 보류**: 외부 기여 유입 시 CLA 없이는 상용 재배포가 막히므로 현재는 단일 라이선스(MIT 코어 + GPL-3.0-or-later 플러그인) 유지. 기여를 받기 시작하면 DCO부터 도입.
- **제3자 자산**: `THIRD_PARTY_LICENSES.md`에 목록화. `rcarbon`(GPL) 코드는 복사하지 않으며 Muse 1 스펙대로 IntCal20 곡선 데이터 + 골든 테스트 대조만 후속 검토. IntCal20 데이터 이용 조건은 **미확인** 항목으로 남긴다.
- **체크리스트 항목**: ZIP 내 `LICENSE`(확장자 없음)·`metadata.txt`·`__init__.py` 존재, 코어 QGIS import 금지 CI 검사, 예제·스크린샷 실명·지번·실좌표 없음, metadata `email`·`repository`·`tracker` 민호 확정값 필요.
- 출처: Minho Muse Dev seq 87 (`docs/license_compliance_audit.md`는 Muse 2 작업공간 원본).

## 4. Muse 2 HWPX 개인정보 마스킹 기준 반영

질의 3종(토지소유자 성명·지번 주소·조사원 이메일) 모두 등급 A 필수 항목으로 추가했다.

| 등급 | 항목 | 구현 코드 |
|---|---|---|
| A 필수 | 주민등록번호 | `PII_RRN` |
| A 필수 | 휴대전화번호 | `PII_PHONE` |
| A 필수 | 토지소유자 성명(라벨 뒤 성명) | `PII_LAND_OWNER_NAME` — 역사 인물·국유/공유/미상 예외 사전 |
| A 필수 | 지번 주소 | `PII_LAND_LOT_ADDRESS` — 동·리 단위만 허용, 번지 또는 미마스킹 값 검출 |
| A 필수 | 개인 이메일 | `PII_EMAIL` — 기관 대표 generic 메일(`contact@…` 등, 비무료 도메인) 예외, 이름 포함 업무 메일·무료 메일은 검출 |
| A 필수 | HWPX 메타데이터·미리보기·ZIP 주석 잔존 PII/실명 | `PII_METADATA_LEAK` — `Contents/section*.xml` 외 모든 XML/HPF/TXT + ZIP comment 스캔 |
| A 필수 | A등급 미마스킹 차단 | `PRIVACY_MASK_REQUIRED` — A등급 검출 시 ERROR 추가, 승인 기록(`approved=True`) 없이는 차단 |
| B 검토 | 조사원/작성자/담당자 성명(본문) | `PII_WORKER_NAME` (WARNING) |

- 원칙: **원본 무수정**, 배포본에만 마스킹 적용. 마스킹 로그·리포트 메시지에는 원문 개인정보를 넣지 않고 건수·코드만 남긴다.
- **회귀 케이스 5종** (`tests/test_privacy_audit.py`):
  1. `test_case1_owner_name_and_lot_address_together` — 성명+지번 동시 검출 + 로그 비노출
  2. `test_case2_personal_email_flagged_but_institutional_mail_exempt` — 개인 메일 검출, 기관 대표 메일 예외, 이름 포함 업무 메일 검출
  3. `test_case3_real_name_only_in_hwpx_metadata_is_caught` — 본문 깨끗하고 `Contents/content.hpf`에만 실명 → `PII_METADATA_LEAK`
  4. `test_case4_historical_figure_is_not_false_positive` — 역사 인물(`정약용`) 예외
  5. `test_case5_masked_values_and_approval_unblock` — 마스킹(`홍**`, `***`)·승인 기록 시 차단 해제
- C등급 별도 축(미공개 유적 정확 좌표, 첨부 이미지 EXIF, 주석·변경추적)은 코어 검수 범위 밖이며 릴리스 전 수동 점검 항목으로 남긴다.
- 출처: Minho Muse Dev seq 87 (`docs/hwpx_masking_criteria.md`는 Muse 2 작업공간 원본).

## 5. QGIS 공식 심사 규격 체크리스트

- [x] ZIP 최상위 폴더 `qgis_arch_qa_mvp/`
- [x] `metadata.txt`: `name`, `qgisMinimumVersion=3.28`, `qgisMaximumVersion=3.99`, `description`, `about`, `version=0.3.0`, `author`, `category=Vector`, `tags`, `icon=icon.png`, `changelog`, `experimental=True`, `deprecated=False`
- [x] `LICENSE`(확장자 없음): GNU GPL v3 전문, 플러그인은 GPL-3.0-or-later
- [x] `__init__.py` `classFactory(iface)` 진입점
- [x] `icon.png` 64×64 및 `icon_24.png` 24×24 (stdlib 생성 `tools/build_qgis_icon.py`)
- [x] `arch_qa_plugin.py` 메뉴·툴바 액션, 폴더 선택, PASS/FAIL 메시지, headless `run_headless()`
- [x] 플러그인↔코어 CLI+JSON 경계(직접 import 금지) CI 검사
- [x] `THIRD_PARTY_LICENSES.md` 동봉
- [x] 태그 푸시(`v*`/`qgis-v*`) 시 버전 일치 확인 → lint/test/benchmark → `--strict` ZIP 빌드 → `SHA256SUMS.txt` → GitHub Release 생성
- [ ] 민호 확정: `email`·`repository`·`tracker`·`homepage` 실제 값 입력 후 확정 커밋
- [ ] GitHub 원격 push 및 태그 생성(현재 격리 로컬 커밋만 수행, push 안 함)
- [ ] QGIS 실기기(3.34 LTR 권장)에서 GUI 설치·실행·스크린샷 3컷 촬영 — 현재 PyQGIS 미설치로 headless 검증만 수행
- [ ] `plugins.qgis.org` 심사 제출 및 결과 기록

## 6. 태그 릴리스 절차

```powershell
# 1) metadata.txt의 REPLACE_WITH_* 4개 값을 민호 확정값으로 교체
# 2) 로컬 검증
python -m pytest
python arch_qa_gate_v0.3.py --benchmark
python tools/build_qgis_zip.py --strict --out dist/qgis_arch_qa_mvp-0.3.0.zip
# 3) 커밋 후 원격 push 및 태그 생성(민호 승인 필요)
git push origin feat/arch-qa-v0.3
git tag v0.3.0
git push origin v0.3.0
```

태그 푸시 시 `.github/workflows/release-qgis-plugin.yml`이 실행되어 `qgis_arch_qa_mvp-0.3.0.zip`과 `SHA256SUMS.txt`를 GitHub Release 자산으로 게시한다. 생성된 ZIP을 QGIS 공식 저장소 플러그인 업로드 양식에 사용한다.

## 7. 최종 검증 기록

- 기준 파일: `G:\내 드라이브\Arch-QA_Project_Materials\{arch_qa_gate_v0.3.py, arch_qa_report_v0.3.json, arch_ops_dashboard_v0.3.html}` 확인(2026-12-19). 대시보드 HTML과 기준 리포트 JSON은 `tests/fixtures/`에 동결 복사하여 회귀 테스트에 사용.
- 로컬 테스트/린트/벤치마크 최종 출력은 마지막 커밋 전 아래에 추가 기록.
- 2026-12-19 KST 최종 로컬 검증: `flake8` 0건, `pytest` 105건 전부 통과(대시보드 실파서 Node 호환·프라이버시 회귀 5종·QGIS 공식 패키지·워크플로 검사 포함), `arch_qa_gate_v0.3.py --benchmark` 197.13 ms (`under_1s=true`, 5,000 유물/1,000 유적), 공식 규격 ZIP 22개 항목·57,707 bytes·SHA-256 `946d1fc1432f39c01ace0a3688287d3dfa8be4df428bc51c2a3eb22c74126ef7`(placeholder 4개 남음, `--strict` 릴리스 빌드 차단 확인).
