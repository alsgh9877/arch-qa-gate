# Arch-QA Gate Korea — QGIS Plugin (`qgis_arch_qa_mvp`)

한국 매장유산 발굴조사 납품물을 공공기관 제출 전에 검수하는 QGIS 3.28–3.99 플러그인입니다.
코어 엔진 `arch_qa_gate`(v0.3.0)은 외부 패키지 의존성이 없으며, 플러그인은 **CLI + JSON 경계**로만 코어를 호출합니다.

## 플러그인 소개 (국문 문안)

- **description**: 한국 매장유산 납품물 품질 게이트: GIS·유물대장·HWPX 보고서 표·Harris Matrix 층위·개인정보 마스킹을 무의존성으로 한 번에 검수합니다.
- **about**: Arch-QA Gate Korea는 공공기관 제출 전 발굴조사 납품물 묶음을 검수합니다. GIS(구측지계 Bessel, CP949/UTF-8 인코딩 불일치, 위·경도 반전, 근접 중복 유적), 유물대장(번호 중복·결번, 고아·누락 미디어 파일), HWPX 보고서(미마스킹 개인정보, 유물 제원 표와 대장의 교차 검증, 본문 미인용 유물), 층위(Harris Matrix 순환 탐지)를 검사하고, 결과를 망분리 대시보드용 JSON으로 내보냅니다. 묶음마다 SHA-256 매니페스트와 CITATION.cff를 생성합니다. 코어에 외부 의존성이 없어 망분리 관공서 PC에서도 동작합니다. EPSG:5179/5186, HWPX 표, 유물번호 체계 같은 한국 납품 관행을 1급으로 다루고, 층위 검수는 국제 표준인 Harris Matrix 방식을 따릅니다.

## 주요 검수 항목

- **GIS**: 구측지계(Bessel/EPSG:5174) 경고, PRJ 누락, 한국 표준 좌표계(EPSG:5179/5186/4326) 불일치, CP949/UTF-8 인코딩 불일치, 위·경도 반전, 근접 중복 유적(Grid Spatial Hashing).
- **유물대장·미디어**: 유물번호 중복·결번, 파일명 규칙 위반, 누락·고아 미디어 파일.
- **HWPX 보고서**: `<hp:tbl>` 표의 잔존고(cm) 제원을 유물대장과 교차 검증(`TABLE_METRIC_MISMATCH`), 개인정보 마스킹 게이트(`PRIVACY_MASK_REQUIRED`), 필수 목차·본문 미인용 유물.
- **층위(Harris Matrix)**: 순환 모순(`STRAT_CYCLE_CONFLICT`) 탐지 및 위상 정렬 순서 제공.
- **재현성**: 묶음 내 모든 파일의 SHA-256 매니페스트와 `CITATION.cff` 생성.

## 검증 범위

- 시험은 합성 예제로만 했습니다. **실제 발굴보고서 HWPX 제원표로는 아직 검증하지 않음**.

## 설치 및 사용

1. QGIS에서 `플러그인 > 플러그인 관리 및 설치 > ZIP에서 설치`로 `qgis_arch_qa_mvp-0.3.2.zip`을 설치합니다.
2. 메뉴 `플러그인 > Arch-QA Gate Korea > 매장유산 납품물 검수 실행`을 클릭하고 검수할 납품물 폴더를 선택합니다.
3. 판정(PASS/FAIL)과 ERROR·WARNING 요약이 표시됩니다. 상세 JSON은 CLI로 생성할 수 있습니다.

```bash
python -m arch_qa_gate.v03 --bundle <납품물_폴더> --json --out arch_qa_report_v0.3.json
```

생성된 JSON은 망분리 PC의 브라우저에서 `arch_ops_dashboard_v0.3.html`에 드래그앤드롭하여 확인할 수 있습니다.

### 플러그인의 Python 인터프리터

QGIS 내장 콘솔에서 CLI를 실행하기 위해 Python 3.10+ 인터프리터가 필요합니다.
자동 탐색이 실패하면 환경 변수 `ARCH_QA_PYTHON`(또는 `QGIS_PYTHON`)에 Python 실행 파일 경로를 지정하세요.
코어는 Python 표준 라이브러리만 사용하므로 추가 패키지 설치나 인터넷 연결이 필요 없습니다.

## 라이선스

- 이 QGIS 플러그인 패키지(`qgis_arch_qa_mvp`)와 동봉된 코어 사본: **GPL-3.0-or-later** (`LICENSE` 참조).
- 업스트림 코어 엔진 `arch_qa_gate` 원본 저장소와 오프라인 대시보드 HTML: **MIT**.
- 제3자 자산 목록: `THIRD_PARTY_LICENSES.md`.

## metadata 확정 필요 값 (제출 전 필수)

`metadata.txt`의 아래 값은 민호 확정 전까지 placeholder입니다. 확정 후 채워야 `plugins.qgis.org`에 제출할 수 있습니다.

- `email` (`REPLACE_WITH_OWNER_EMAIL`)
- `repository`, `tracker`, `homepage` (`https://github.com/REPLACE_WITH_OWNER/arch-qa-gate`)

## 공식 저장소 등록 문안·스크린샷 가이드

`docs/release_checklist.md`의 Muse 1 문안 반영 절과 스크린샷 3컷(메뉴 진입 / 결함 리포트 / Harris Matrix 검증) 가이드를 참고하세요.
