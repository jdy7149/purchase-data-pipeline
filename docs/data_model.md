# 구매발주부터 납품까지의 데이터 모델

[11개 테이블 ERD](erd.md)

## 범위와 업무 규칙

가상 데이터 생성기가 발주 확정과 납품 생성 등 원천 시스템의 동작을 모사한다. 파이프라인은 별도로 추출된 ERP와 SCM CSV를 읽어 검증·적재하고 두 시스템의 기록을 대조한다.

구매자가 발주를 확정하면 ERP가 SCM 발주 데이터를 자동 생성한다. 구매자는 거래처에 납품할 수량을 예약하고, 거래처는 예약 수량을 나누어 납품할 수 있다. 모델의 범위는 납품 생성까지다. 입고, 검사, 정산은 제외한다.

- 같은 발주에 같은 품목을 여러 번 등록할 수 있다. 발주 상세는 품목 코드 대신 발주번호와 상세 순번으로 구분한다.
- 발주가 확정된 상태에서는 수정과 삭제가 불가능하다. 확정된 발주만 납품예약과 납품의 대상이 된다.
- 납품예약에도 확정 단계가 있다. 후속 문서가 등록되면 미확정 상태여도 선행 문서의 확정을 취소할 수 없다.
- 발주 상세 하나를 여러 예약으로, 예약 하나를 여러 납품으로 나눌 수 있다.

## 엔터티와 한 행의 의미

발주, 납품예약, 납품은 각각 헤더와 상세로 구성한다. 아래 키는 연습용 논리 모델의 제안이다. 특히 CSV 초안에서 예약 한 행을 뜻하던 `ReqSeq` 대신 예약 문서 번호 `DelvReqSeq`를 사용하고, 상세 순번 `DelvReqSerl`을 추가한다.

| 분류 | 엔터티 | 한 행의 의미 | 업무 식별자 |
| --- | --- | --- | --- |
| 기준 | customer | 거래처 한 곳 | CustSeq |
| 기준 | item | 품목 한 종류 | ItemSeq |
| 거래 | purchase_order | 거래처와 발주일이 지정된 발주 문서 한 건 | POSeq |
| 거래 | purchase_order_detail | 발주서에서 품목, 발주수량, 단가를 지정한 한 줄 | POSeq, POSerl |
| 거래 | delivery_request | 납품예약 문서 한 건 | DelvReqSeq |
| 거래 | delivery_request_detail | 발주 상세 하나에 배정한 예약수량 한 건 | DelvReqSeq, DelvReqSerl |
| 거래 | scm_delivery | SCM 납품 문서 한 건 | DelvSeq |
| 거래 | scm_delivery_detail | SCM에 등록된 분할 납품 한 줄 | DelvSeq, DelvSerl |
| 거래 | delivery | ERP 납품 문서 한 건 | DelvSeq |
| 거래 | delivery_detail | ERP에 반영된 납품 한 줄 | DelvSeq, DelvSerl |
| 거래 | delivery_progress | 발주 상세와 ERP 납품 상세의 연결 한 건 | ToSeq, ToSerl |
| 파생 | scm_order | SCM에 전달한 유효 발주 상세 한 줄 | POSeq, POSerl |
| 파생 | delivery_report | 발주 상세별 누적 납품수량과 잔량 한 건 | POSeq, POSerl |

실무에서는 확정 시점에 SCM 발주를 저장한다. 연습용 모델의 scm_order는 유효한 발주 상세로 계산한 예상 목록이다. 두 방식 모두 원천은 ERP 발주다.

## 관계와 참조 키

예약과 SCM 납품 상세는 선행 상세 키를 직접 보관한다. ERP 납품 상세는 진행 테이블로 발주 상세와 연결한다. 후속 한 행이 선행 여러 행을 합산하는 경우는 범위에서 제외한다.

| 부모 | 자식 | 자식이 보관하는 외래 키 |
| --- | --- | --- |
| customer | purchase_order | CustSeq |
| item | purchase_order_detail | ItemSeq |
| purchase_order | purchase_order_detail | POSeq |
| customer | delivery_request | CustSeq |
| item | delivery_request_detail | ItemSeq |
| delivery_request | delivery_request_detail | DelvReqSeq |
| delivery | delivery_detail | DelvSeq |
| customer | delivery | CustSeq |
| item | delivery_detail | ItemSeq |
| purchase_order_detail | delivery_progress | FromSeq, FromSerl |
| delivery_detail | delivery_progress | ToSeq, ToSerl |
| purchase_order_detail | delivery_request_detail | POSeq, POSerl |
| scm_delivery | scm_delivery_detail | DelvSeq |
| delivery_request_detail | scm_delivery_detail | DelvReqSeq, DelvReqSerl |
| customer | scm_delivery | CustSeq |
| item | scm_delivery_detail | ItemSeq |

각 관계에서 자식 한 행은 부모 한 행을 참조한다. 부모 한 행에는 여러 자식이 연결될 수 있다. 예약이 없는 발주 상세나 납품이 없는 예약 상세도 유효하다. SCM에서는 상세 간 참조를 따라 원천 발주를 찾는다. ERP 진행 연결은 아래 대사 기준을 따른다.

## 분할 납품과 중복 판정 예시

발주 상세 (1001, 1)의 발주수량은 1,000개다. 두 예약에 각각 600개와 400개를 배정했다.

| 예약 상세 | 예약수량 | 연결된 납품 상세와 수량 | 누적 납품수량 |
| --- | ---: | --- | ---: |
| (20, 1) | 600 | (31, 1) 300개, (32, 1) 300개 | 600 |
| (21, 1) | 400 | 없음 | 0 |

두 납품은 예약과 수량이 같아도 납품 상세 키가 달라 각각 집계한다. 이미 생성된 ERP 납품에서 같은 상세 키를 다시 읽으면 수량을 중복 가산하지 않는다. 이 규칙은 원천의 납품 키가 재실행 시에도 유지된다는 전제에 따른다.

예약수량은 납품 실적에 포함하지 않는다. 이 예시에서는 ERP 납품수량을 발주 상세 단위로 합산한 뒤 발주 상세에 LEFT JOIN한다. 납품이 없으면 0으로 처리한다. 예시의 누적 납품은 600개, 미납품은 400개, 납품률은 60%다.

## SCM 납품과 ERP 납품 생성

실무에서는 ERP 납품 생성 화면에서 SCM 납품 데이터를 기반으로 ERP 납품 문서를 생성한다. 이때 ERP 납품번호(`DelvSeq`)를 채번한다.

### 시스템 간 대사 기준 초안

- 두 시스템의 납품 상세 키는 서로 독립적이다. SCM 납품은 납품예약 상세를 거쳐 발주 상세로 연결된다. ERP 납품은 발주와의 진행 연결을 따른다. ERP 납품이 예약 키를 보유한다고 가정하지 않는다.
- 동일한 기준 시각까지 각 시스템의 납품수량을 (POSeq, POSerl)별로 먼저 합산한다. 양쪽 집계 결과를 FULL OUTER JOIN하여 한쪽에만 존재하는 건도 확인한다.
- SCM 600개, ERP 300개라면 차이는 300개다. 두 수량을 합산하지 않는다. 허용 지연 시간 내에는 대기 상태로 두고 후속 적재 때 재검증한다. 허용 시간은 추후 결정한다.
- 합계가 같아도 개별 납품의 누락과 중복이 상쇄될 수 있다. 건별 대사에는 별도의 원천 키 매핑이 필요하다.

### 진행 연결과 중복 확인

실무에서는 ERP 발주와 ERP 납품을 진행관리 테이블로 연결한다. 이 연결을 SCM 납품의 처리 여부 확인에도 사용했는지는 확인되지 않았다.

발주와 납품의 연결을 따라가면 발주별 누적 납품수량을 계산할 수 있다. 하지만 같은 예약에서 300개씩 두 번 납품했다면 발주번호와 수량만으로는 어느 SCM 납품을 처리했는지 구별할 수 없다.

연습용 설계에서는 분할 납품마다 고유하고 재실행해도 유지되는 SCM 납품 상세 키를 가정한다. 실제 ERP의 중복 방지 방식은 미확인으로 남긴다.

## 2-3A 발주 속성 설계 초안

실무에서는 확정과 중단의 적용 단위를 설정할 수 있었다. 이 프로젝트는 사용자가 경험한 일반적인 구성에 따라 문서 단위로 확정하고 상세별로 중단한다. 같은 발주에서 일부 품목만 중단할 수 있다.

아래는 원천 CSV를 파싱하고 검증한 뒤 PostgreSQL에 적재할 발주 테이블이다. 원천 발주번호를 유지하고 날짜 문자열은 DATE로 변환한다. 미확정 발주와 확정 여부가 누락된 발주도 보존한다. SCM 대상 선정은 별도 단계다.

| 테이블 | 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- | --- |
| purchase_order | po_seq | INTEGER | 아니요 | 원천 발주번호 PK |
| purchase_order | cust_seq | INTEGER | 아니요 | 거래처번호 |
| purchase_order | po_date | DATE | 아니요 | 발주일 |
| purchase_order | is_confirmed | BOOLEAN | 예 | 확정 여부, 누락 시 NULL |
| purchase_order | source_updated_at | TIMESTAMPTZ | 아니요 | 원천 LastDateTime |
| purchase_order | source_updated_by | INTEGER | 예 | 원천 LastUserSeq, 선택 수집 |
| purchase_order | loaded_at | TIMESTAMPTZ | 아니요 | 적재 시각 |
| purchase_order_detail | po_seq | INTEGER | 아니요 | 발주 헤더 참조, 복합 PK |
| purchase_order_detail | po_serl | INTEGER | 아니요 | 발주 내 순번, 복합 PK |
| purchase_order_detail | item_seq | INTEGER | 아니요 | 품목번호 |
| purchase_order_detail | quantity | NUMERIC(19,5) | 아니요 | 발주수량 |
| purchase_order_detail | price | NUMERIC(19,5) | 아니요 | 단가 |
| purchase_order_detail | amount | NUMERIC(38,10) | 아니요 | ERP CSV 원천 발주금액 |
| purchase_order_detail | due_date | DATE | 예 | 납기일 |
| purchase_order_detail | is_stopped | BOOLEAN | 예 | 상세 중단 여부, 기본값 FALSE 초안 |
| purchase_order_detail | source_updated_at | TIMESTAMPTZ | 아니요 | 원천 LastDateTime |
| purchase_order_detail | source_updated_by | INTEGER | 예 | 원천 LastUserSeq, 선택 수집 |
| purchase_order_detail | loaded_at | TIMESTAMPTZ | 아니요 | 적재 시각 |

### 적재와 파생 규칙

- 실무의 DECIMAL(19,5) 범위를 기준으로 수량과 단가에 정수부 14자리, 소수부 5자리를 배정한다. 두 값의 곱은 정수부 28자리, 소수부 10자리까지 보존한다. 통화별 반올림은 별도 업무 규칙으로 정한다.
- CSV의 Amount를 amount로 보존한다. 검증 시 quantity × price를 calculated_amount로 계산하고 같은 반올림 기준에서 비교한다. 차이가 있으면 원천값과 계산값을 오류 기록에 함께 남긴다.
- is_confirmed는 TRUE(확정), FALSE(미확정), NULL(정보 없음)을 구분한다. 빈 값에는 FALSE 기본값을 적용하지 않는다. 잘못된 상태 코드는 검증 오류로 구분한다.
- SCM 추출 시 상태 조건은 is_confirmed IS TRUE AND is_stopped IS FALSE로 제안한다. 중단 여부 누락 시 기본값을 적용할지는 미정이다.

### 발주 변경 추적과 물리 삭제

실무에서는 최초 등록 시에도 LastUserSeq와 LastDateTime을 기록한다. 상세 수정 시 해당 상세와 헤더의 수정 시각이 함께 갱신된다. 헤더만 수정하면 상세의 수정 시각은 유지된다. 따라서 헤더 시각만으로 어느 상세가 변경됐는지 판별할 수 없다.

연습용 모델은 원천 수정 시각과 파이프라인 적재 시각을 별도로 보존한다. 수정자 번호는 선택 수집으로 제안한다.

원천에서 물리 삭제된 행은 수정 시각 기반 증분 CSV에 나타나지 않는다. 상세 삭제 시 헤더 시각이 갱신되는지는 미확인이다. Chapter 9에서는 동일 범위의 완전한 원천 키 목록을 주기적으로 대조하는 방식을 검토한다. 추출 실패나 필터 변경을 삭제로 오인하지 않도록 누락 키는 검증 전까지 삭제 후보로만 관리한다.

## 2-3B 납품예약 속성 설계

한 예약에 여러 발주의 상세를 묶을 수 있다. 모든 상세의 발주 거래처는 예약 헤더의 거래처와 같아야 한다. 발주번호와 순번은 예약 상세에 보관한다. 자료형과 NULL 정책은 발주 모델에 맞춘 제안이다.

### delivery_request

| 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- |
| delv_req_seq | INTEGER | 아니요 | 원천 예약번호 PK |
| cust_seq | INTEGER | 아니요 | 거래처 FK |
| delv_req_date | DATE | 아니요 | 납품예약 헤더 등록일 |
| is_confirmed | BOOLEAN | 예 | 예약 확정 여부, 누락 시 NULL |

### delivery_request_detail

| 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- |
| delv_req_seq | INTEGER | 아니요 | 예약 헤더 FK, 복합 PK |
| delv_req_serl | INTEGER | 아니요 | 예약 내 순번, 복합 PK |
| item_seq | INTEGER | 아니요 | 예약 원천 품목 FK |
| price | NUMERIC(19,5) | 아니요 | 예약 단가 |
| quantity | NUMERIC(19,5) | 아니요 | 예약수량 |
| amount | NUMERIC(38,10) | 아니요 | 예약 원천 금액 |
| is_stopped | BOOLEAN | 예 | 상세 중단 여부, 누락 시 NULL |
| po_seq | INTEGER | 아니요 | 발주번호, 복합 FK |
| po_serl | INTEGER | 아니요 | 발주순번, 복합 FK |

### 두 테이블의 공통 메타데이터

| 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미 |
| --- | --- | --- | --- |
| source_updated_at | TIMESTAMPTZ | 아니요 | 각 원천 행의 LastDateTime |
| source_updated_by | INTEGER | 예 | 각 원천 행의 LastUserSeq, 선택 수집 |
| loaded_at | TIMESTAMPTZ | 아니요 | 해당 행의 PostgreSQL 적재 시각 |

### 검증 사례

예약 상세에서 (po_seq, po_serl)로 발주 상세를 찾고 발주 헤더의 cust_seq를 예약 헤더와 비교한다. 발주 1001과 1002가 모두 거래처 10이면 거래처 10의 예약에 함께 담을 수 있다. 거래처 20의 발주가 섞이면 해당 상세와 양쪽 거래처 번호를 기록한다. 참조할 발주가 없는 경우는 거래처 불일치와 구분한다.

예약의 item_seq와 amount는 원천값을 보존한다. 발주 상세의 품목과 예약 품목을 비교하고 예약수량과 예약 단가의 곱을 예약 금액과 대조한다.

### 예약 단가와 추가 예약 가능수량

발주 화면에서 납품예약 화면으로 이동할 때 가져온 단가와 수량은 예약 단계에서 수정할 수 있다. 발주와 예약의 단가 차이만으로 오류를 판정하지 않는다. 예약금액 검증에는 예약 단가와 예약수량을 사용한다.

예약별 납품 실적이 없는 예시에서 발주수량 1,000개 중 정상 예약은 확정 300개와 미확정 200개다. 중단된 예약 100개는 제외하므로 추가 예약 가능수량은 1,000 − 300 − 200 = 500개다. 발주 상세별로 집계하며, 일부 납품 후 중단된 예약의 기납품수량 처리와 중단 여부가 NULL인 경우는 별도 확인이 필요하다.

## 2-3C SCM 납품 속성 설계

SCM과 ERP에서 각각 DelvSeq를 사용한다. 두 번호의 값이 같아도 같은 문서라는 의미는 없다. 자료형과 NULL 정책은 발주 및 예약 모델을 따른 제안이다.

| 테이블 | 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- | --- |
| scm_delivery | delv_seq | INTEGER | 아니요 | SCM 납품번호 PK |
| scm_delivery | delv_date | DATE | 아니요 | SCM 납품일 |
| scm_delivery | cust_seq | INTEGER | 아니요 | 거래처 FK |
| scm_delivery_detail | delv_seq | INTEGER | 아니요 | SCM 헤더 FK, 복합 PK |
| scm_delivery_detail | delv_serl | INTEGER | 아니요 | 납품 순번, 복합 PK |
| scm_delivery_detail | item_seq | INTEGER | 아니요 | 품목 FK |
| scm_delivery_detail | price | NUMERIC(19,5) | 아니요 | SCM 단가 |
| scm_delivery_detail | quantity | NUMERIC(19,5) | 아니요 | SCM 납품수량 |
| scm_delivery_detail | amount | NUMERIC(38,10) | 아니요 | SCM 원천 금액 |
| scm_delivery_detail | delv_req_seq | INTEGER | 아니요 | 예약번호, 복합 FK |
| scm_delivery_detail | delv_req_serl | INTEGER | 아니요 | 예약 순번, 복합 FK |

헤더와 상세 각각에 source_updated_at과 loaded_at을 TIMESTAMPTZ NOT NULL로, source_updated_by를 INTEGER NULL로 둔다.

### 프로젝트 가정과 남은 결정

- 실무에서는 구매와 외주 납품을 구분했다. 프로젝트에서는 구매만 다룬다. 문서를 분할하거나 합치지 않는다고 가정하면 SCM 납품 한 건에 ERP 납품은 반영 전 0건, 반영 후 1건이다.
- ERP 생성 시 수량과 단가를 유지하는 규칙은 실무 기억을 바탕으로 한 가정이다. 상세별 비교에는 상세 대응 키가 필요하다. 헤더의 1:1 관계만으로 같은 순번을 보장할 수 없다.
- ERP 진행 연결은 별도 delivery_progress CSV로 수집한다.

### 대사 범위 제안

실무에서 SCM 납품과 ERP 납품을 직접 연결한 방식은 미확인이다. ERP 진행 테이블의 발주–납품 관계만으로는 개별 SCM 납품을 식별할 수 없다. 첫 단계에서는 발주 상세별 수량 차이를 보고하고 개별 납품의 누락 여부는 판정하지 않는다. 건별 대사는 신뢰할 수 있는 연결 키가 제공될 때 확장한다.

## 2-3C ERP 납품과 진행 연결

헤더는 납품 문서당 한 행으로 설계한다. 초안에서 헤더에도 포함된 delv_serl은 상세 순번으로 해석해 상세에만 두는 안을 제안한다. 다른 문서 헤더와 동일하게 거래처 번호만 업무 참조 키로 둔다.

| 테이블 | 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- | --- |
| delivery | delv_seq | INTEGER | 아니요 | ERP 납품번호 PK |
| delivery | delv_date | DATE | 아니요 | ERP 납품일 |
| delivery | cust_seq | INTEGER | 아니요 | 거래처 FK |
| delivery_detail | delv_seq | INTEGER | 아니요 | 헤더 FK, 복합 PK |
| delivery_detail | delv_serl | INTEGER | 아니요 | 납품 순번, 복합 PK |
| delivery_detail | item_seq | INTEGER | 아니요 | 품목 FK |
| delivery_detail | price | NUMERIC(19,5) | 아니요 | 단가 |
| delivery_detail | quantity | NUMERIC(19,5) | 아니요 | ERP 납품수량 |
| delivery_detail | amount | NUMERIC(38,10) | 아니요 | ERP 원천 금액 |
| delivery_progress | from_seq | INTEGER | 아니요 | 발주번호 |
| delivery_progress | from_serl | INTEGER | 아니요 | 발주 순번 |
| delivery_progress | to_seq | INTEGER | 아니요 | ERP 납품번호, 복합 PK 및 FK |
| delivery_progress | to_serl | INTEGER | 아니요 | ERP 납품 순번, 복합 PK 및 FK |
| delivery_progress | qty | NUMERIC(19,5) | 아니요 | 해당 연결에 배정된 수량 |

세 테이블에 source_updated_at과 loaded_at은 TIMESTAMPTZ NOT NULL, source_updated_by는 INTEGER NULL로 둔다. 자료형과 NULL 정책은 프로젝트 제안이다.

### 진행수량 검증과 집계

- 같은 발주 상세와 납품 상세의 연결은 한 번만 허용한다. 기존의 합산 납품 제외 가정에서는 (to_seq, to_serl)도 유일해야 한다. 네 키의 조합만으로는 서로 다른 발주가 같은 납품 상세에 연결되는 것을 막지 못한다.
- ERP 납품 상세를 기준으로 연결 누락과 중복을 먼저 찾는다. 연결이 하나면 qty와 quantity를 대조한다. 불일치 건은 양쪽 수량을 보존해 별도 보고한다.
- 검증된 연결의 qty를 (from_seq, from_serl)별로 합산해 SCM 수량과 비교한다. 같은 실적을 나타내는 quantity와 qty를 더하지 않는다.

## 2-3D 거래처와 품목 기준정보

표준 적재 테이블에는 원천 식별자당 최신 상태 한 행을 보관한다. 이름과 품번은 발주나 납품의 참조 키로 사용하지 않는다. 자료형과 NULL 정책은 초안이다.

| 테이블 | 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미와 제약 |
| --- | --- | --- | --- | --- |
| customer | cust_seq | INTEGER | 아니요 | 원천 거래처 식별자 PK |
| customer | cust_name | TEXT | 아니요 | 거래처명, 동명 허용 |
| item | item_seq | INTEGER | 아니요 | 원천 품목 식별자 PK |
| item | item_name | TEXT | 아니요 | 품목명 |
| item | item_no | TEXT | 아니요 | 품번 UNIQUE, 앞자리 0과 구분자 보존 |
| item | spec | TEXT | 예 | 자유 입력 규격 |
| item | is_active | BOOLEAN | 아니요 | 품목 사용 여부 |

### 두 테이블의 공통 메타데이터

| 컬럼 | PostgreSQL 자료형 | NULL 허용 | 의미 |
| --- | --- | --- | --- |
| source_updated_at | TIMESTAMPTZ | 아니요 | 원천 최종 수정 시각 |
| source_updated_by | INTEGER | 예 | 원천 최종 수정자 번호 |
| loaded_at | TIMESTAMPTZ | 아니요 | PostgreSQL 적재 시각 |
| is_deleted | BOOLEAN | 아니요 | 원천 삭제 확인 여부, 기본값 FALSE |
| deletion_detected_at | TIMESTAMPTZ | 예 | 원천에서 삭제된 사실을 확인한 시각 |

- 품번은 CSV를 읽을 때부터 문자열로 취급한다. 품번은 유일하며 다른 테이블에서는 item_seq로 품목을 참조한다.
- 실무의 품목 상태를 프로젝트에서는 사용 가능(TRUE)과 사용 중지(FALSE)로 단순화한다. 사용 중지와 원천 삭제는 별도로 관리하며 과거 발주 이력은 유지한다.
- 삭제가 확인돼도 과거 실적과의 연결을 유지한다. 증분 파일에 없다는 이유만으로 삭제 처리하지 않는다. 삭제 감지 시각은 실제 삭제 시각과 다를 수 있다.
- 기존 CSV 초안의 IsUse는 거래처의 업무상 사용 여부다. 현재 제안한 컬럼만으로는 거래처 사용 중지를 판별할 수 없다. 이 규칙이 필요하면 원천에 별도 상태를 포함한다.
