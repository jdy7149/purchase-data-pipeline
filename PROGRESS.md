# 학습 기록

## Chapter 1 — 개발 환경 (진행 중)

- 이전 실습에서 Python 3.10.12와 pip를 확인했다. 당시 저장소 루트에 가상환경이 생성되어 있었다.
- 2026-12-22 재클론 후 저장소 루트에 가상환경이 없는 것을 확인했다.
- Assignment 1-2 완료 — 루트의 기존 가상환경 파일을 정리했다. `.venv/bin/activate` 실행 후 Python과 pip가 모두 `.venv/bin/`에서 실행되는 것을 확인했다.
- Assignment 1-3 완료 — `*.pyc`가 루트와 하위 폴더의 바이트코드를 제외하고 `main.py`는 추적 가능함을 확인했다. 나머지 제외 규칙도 통과했다.
- Assignment 1-4 실습 완료 — .venv에서 pandas 2.3.3 import 성공. requirements.txt의 6개 버전이 pip freeze와 일치하고 pip check 통과. 파일은 Git에 추가 가능한 미추적 상태다.
- Assignment 1-5 시작 — 저장소 밖의 새 Python 3.10 가상환경에서 requirements.txt로 설치 후 버전 목록, 의존성, pandas import를 검증한다.
- 1-5 개념 확인 — .venv/pyvenv.cfg에서 Python 3.10.12를 확인했다. 이 파일은 Git에서 제외되며 requirements.txt에는 Python 버전이 없다.
- 1-5 재현성 검증 통과 — tmp/purchase-test-venv에서 Python 3.10.12, pandas 2.3.3 import, pip check 통과. 두 환경의 pip freeze가 requirements.txt와 일치했다. 테스트 환경이 저장소 안에 있어 첫 커밋 전 정리가 필요하다.
- 1-6 진행 중 — 저장소 내 테스트 환경 정리와 디렉터리 구조를 확인했다. 영문 README.md를 작성하고 기존 .venv에서 의존성 검사와 pandas 버전 확인을 완료했다.
- 1-6 중간 점검 — CSV와 가상환경 제외 규칙 통과. 루트에만 .gitkeep이 있고 main에 첫 커밋이 없다. 빈 디렉터리별 유지 파일과 커밋 확인이 남았다.
- 1-6 첫 커밋 cb89f98 확인 — sql/과 tests/ 유지 및 제외 규칙 통과. data/.gitkeep만 커밋되어 raw/와 processed/는 클론 시 누락된다. 두 하위 폴더에 각각 유지 파일을 추가하고 후속 커밋이 필요하다.
