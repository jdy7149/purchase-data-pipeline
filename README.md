# ERP·SCM 구매 데이터 파이프라인

[![Pipeline checks](https://github.com/jdy7149/purchase-data-pipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/jdy7149/purchase-data-pipeline/actions/workflows/ci.yml)

ERP 구매·SCM 업무를 담당하면서 발주부터 협력사 납품까지의 과정을 접했습니다. 이 과정에서 기록되는 데이터가 분석에 쓰이기까지 어떤 단계를 거치는지 알아보려고, 실제 업무 절차를 단순화해 AI와 함께 ETL 파이프라인을 만들어 봤습니다.

## 직접 한 일과 AI 활용 범위

저는 발주 확정, 납품예약, 분할납품 같은 업무 규칙을 정리하고 각 단계에서 어떤 데이터를 기록하는지 설명했습니다. 이를 바탕으로 **코드 작성과 테스트, 실행 환경 구성은 대부분 AI에 맡겼습니다.**

이번 프로젝트를 통해 ETL 파이프라인이 여러 시스템에서 데이터를 모으고 가공해 분석에 쓸 수 있도록 저장하는 역할을 한다는 점을 개략적으로 이해했습니다.

## 데이터 흐름

실제 회사 데이터 대신 가상 CSV를 사용합니다. 한 발주를 여러 번 나누어 납품할 수 있어, ERP와 SCM에 기록된 납품수량과 금액을 발주 상세별로 합산해 비교합니다.

```mermaid
flowchart TD
    A["가상 구매 데이터 생성"] --> B["ERP · 발주, 납품, 진행 연결 CSV"]
    A --> C["SCM · 납품예약, 납품 CSV"]
    B --> D["Python · CSV 읽기, 자료형 변환, 검증"]
    C --> D
    D -->|정상| E["PostgreSQL · 표준 테이블"]
    D -->|오류 또는 참조 누락| F["오류 격리 및 처리 보류"]
    E --> G{"발주 상세별 대사 및 품질 검사"}
    F --> G
    G -->|통과| H["구매 실적 데이터 마트 갱신"]
    G -->|검토 필요| I["기존 데이터 마트 유지"]
```

[실행 방법](docs/runbook.md) · [데이터 모델](docs/data_model.md) · [ERD](docs/erd.md)
