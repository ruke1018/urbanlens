# 01. 공공데이터 Zero-Key 수집 및 실전 Data Quality 함정 해결 기록

> **Category**: `learning/python/` & Data Quality Engineering  
> **Phase**: PHASE 2–3 (Data Discovery & Data Quality)

## Question
API 키 없이 서울 열린데이터광장 대용량 CSV/ZIP과 오픈 공간데이터(GeoJSON/OSM)를 자동 수집·통합할 때, 단순 튜토리얼에서는 보이지 않는 어떤 실제 데이터 품질 함정이 발생하며 이를 어떻게 코드로 예방해야 하는가?

## Concept
실무 데이터 파이프라인에서 가장 위험한 결함은 **예외(Exception)를 일으키지 않고 조용히 데이터를 오염시키는 Silent Data Corruption**이다. 대표적으로 CSV 후행 콤마로 인한 컬럼 밀림, 숫자 코드의 부동소수점(`float64`) 변환에 의한 조인 키 파괴, 무료 지오코더의 행정구역 중심점 폴백, 그리고 시점 불일치(Future Feature Leakage)와 취소 계약(Target Leakage)이 있다.

## Why it matters
UrbanLens는 `PNU_19`(필지고유번호), `legal_dong_code_10`, `admin_dong_code_8`을 기준으로 매매·전월세·공시지가·생활인구·상권·침수흔적도를 결합한다. 앞단에서 단 하나의 키나 좌표, 시점이 조용히 오염되면 이후 모든 공간 분석(MAUP), 통계 회귀, ML 예측과 리스크 등급이 허상이 된다.

## Experiment
4개 파일럿 자치구(`마포·성동·강서·관악`) 실데이터(매매 64,544건, 전월세 332,741건, 공시지가 309,085건+, 생활인구 2026-07 ZIP, 침수흔적도 2022–2025 SHP, OSM 11,255건)를 실제 파이프라인으로 수집·검증하면서 발생한 5가지 실전 장애를 추적했다.

1. **서울시 생활인구(`OA-14991`) CSV 후행 콤마 컬럼 밀림**:
   - 초기 적재 시 74개 행정동 × 744시간 = 55,056행이어야 할 데이터가 단 **45행**만 추출됨.
   - 원시 바이트 확인 결과 헤더(32열)와 달리 데이터 행 끝에 후행 콤마(33열)가 존재해, `pandas.read_csv()`가 0번 열(`기준일ID`)을 자동으로 인덱스로 흡수하고 모든 열을 왼쪽으로 1칸씩 밀어버림(`행정동코드` 자리에 `총생활인구수`가 들어옴).
2. **동일 기관(`data.seoul.go.kr`) 내 인코딩 혼재**:
   - `OA-21275`(매매)·`OA-15818`(아파트)는 `cp949`, `OA-14991`(생활인구)과 `OA-21276`(전월세 일부 연도)은 `UTF-8 BOM(utf-8-sig, 0xef 0xbb 0xbf)`으로 섞여 `UnicodeDecodeError` 발생.
3. **지번 코드 `float64` 변환에 의한 `PNU` 파괴**:
   - `본번`/`부번`을 기본 타입 추론으로 읽으면 결측 포함 시 `421`이 `421.0`으로 변환되어 주소·`PNU_19` 매칭이 전면 실패.
4. **Nominatim 지오코더의 조용한 동 중심점 폴백**:
   - 마포구 연립·다세대 실제 지번 5건 테스트 시 Nominatim은 에러를 내지 않고 모두 동일한 법정동 중심점(`37.55586, 126.90087`, `addresstype=quarter`)을 반환.
5. **시점 누수(DQ11) 및 취소계약 타깃 누수(DQ12)**:
   - 매매 원천에 취소 계약(`취소일` 존재) **3,151건(5.8%)**이 혼입되어 있었고, 2025–2026 공시지가만 적재했을 때 2024년 매매 14,659건이 미래 시점(2025년) 공시지가를 참조하는 Temporal Leakage가 DQ 자동 테스트에서 즉시 포착됨.

## Result
- `pd.read_csv(..., dtype=str, index_col=False)` + 바이트 헤더 기반 `_detect_csv_encoding()` 도입 → 생활인구 **45행 → 55,056행(74동 × 31일 × 24시간, 정확도 100%)** 복원.
- `OA-1180` 2024년 공시지가 추가 및 엄격한 Point-in-Time 조인(`ref_year <= deal_year`) 적용 → 미래 시점 누수 **14,659건 → 0건** 해소.
- 취소계약 3,151건·중복 451건·구 경계 이탈 좌표 2건 제거 후 `pytest` 6개 불변식 테스트 전부 통과(`critical_unresolved = 0`).

## What I learned
- **"에러 없이 돌아갔다 = 데이터가 맞다"는 완전히 거짓이다.** 행 수 기대치 검증(`74 × 744 = 55,056`), 좌표 경계 내부 검증(`ST_Within`), `ref_year <= deal_year` 불변식 테스트처럼 **도메인 기반 Assertion**을 코드에 박아 두어야 Silent Corruption을 잡을 수 있다.
- 공공 포털 HTML/CSV는 같은 포털 내에서도 연도별·데이터셋별로 인코딩과 컬럼명(`임대면적` vs `임대면적(㎡)`, `지번구분` vs `지번구분코드`, `토지코드`)이 달라지므로 방어적 스키마 검사(Schema Guard)가 필수다.

## How it affected the project
- `src/ingestion/download_zero_key.py`에 자동 인코딩 감지, `index_col=False`, `<tr>` 단위 파싱, Exponential Backoff Retry를 반영했다.
- `src/quality/dq_checks.py`와 `tests/test_data_quality.py`에 13대 DQ 검사 및 DuckDB SQL 실행 검증을 자동화해 PHASE 4–9 전체의 신뢰 기반을 확보했다.
