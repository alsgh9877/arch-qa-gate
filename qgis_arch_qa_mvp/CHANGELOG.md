# Changelog

## 0.3.1 (2026-12-21)

- 플러그인에 남아 있던 영문 오류 문구를 한국어로 번역
- PyQt6 `exec()` 대화상자 호환
- 코어 엔진은 0.3.0과 동일

## 0.3.0 (2026-12-19)

- HWPX `<hp:tbl>` 표 제원(잔존고) 교차 검증 `TABLE_METRIC_MISMATCH` 추가
- HWPX 개인정보 마스킹 게이트 `PRIVACY_MASK_REQUIRED` 추가(토지소유자 성명·지번 주소·개인 이메일·메타데이터 잔존 실명)
- 유물 5,000건 / 유적 1,000건 벤치마크 1초 이내(Grid Spatial Hashing)
- 망분리 대시보드(`arch_ops_dashboard_v0.3.html`) 호환 JSON 출력
- `qgisMaximumVersion=3.99`, GPL-3.0-or-later `LICENSE`, `icon.png`(64×64)·`icon_24.png`(24×24) 공식 심사 규격
- 태그 푸시 시 심사 규격 ZIP 자동 릴리스 워크플로우

## 0.2.0

- QGIS 플러그인 스캐폴딩 및 무의존성 QA 코어 연동
