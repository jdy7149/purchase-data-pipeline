# ERP·SCM 구매 데이터 ERD

[컬럼 정의와 검증 규칙](data_model.md) · [프로젝트 개요](../README.md)

두 시스템의 납품을 발주 상세 단위로 비교한다. SCM은 예약 상세를 거쳐 발주 상세를 찾고, ERP는 진행 연결을 사용한다. 양쪽의 delv_seq는 독립적으로 채번되므로 서로 직접 조인하지 않는다.

## 전체 관계

```mermaid
erDiagram
    customer ||..o{ purchase_order : "CustSeq"
    item ||..o{ purchase_order_detail : "ItemSeq"
    purchase_order ||--o{ purchase_order_detail : "POSeq"
    customer ||..o{ delivery_request : "CustSeq"
    item ||..o{ delivery_request_detail : "ItemSeq"
    delivery_request ||--o{ delivery_request_detail : "DelvReqSeq"
    delivery ||--o{ delivery_detail : "DelvSeq"
    customer ||..o{ delivery : "CustSeq"
    item ||..o{ delivery_detail : "ItemSeq"
    purchase_order_detail ||..o{ delivery_progress : "FromSeq, FromSerl"
    delivery_detail ||--o| delivery_progress : "ToSeq, ToSerl"
    purchase_order_detail ||..o{ delivery_request_detail : "POSeq, POSerl"
    scm_delivery ||--o{ scm_delivery_detail : "DelvSeq"
    delivery_request_detail ||..o{ scm_delivery_detail : "DelvReqSeq, DelvReqSerl"
    customer ||..o{ scm_delivery : "CustSeq"
    item ||..o{ scm_delivery_detail : "ItemSeq"
```

실선은 부모 키가 자식의 기본키에 포함되는 관계다. 점선은 그 외의 참조다. ERP 납품 상세에는 진행 연결이 최대 한 건이다. 연결이 없으면 대사 전에 누락 여부를 점검한다.

## 업무 컬럼과 키

PK가 여러 열에 표시되면 함께 하나의 기본키를 구성한다. 공통 적재 메타데이터와 기준정보의 삭제 감지 컬럼은 생략했다. FK는 논리적 참조를 나타낸다.

```mermaid
erDiagram
    customer {
        integer cust_seq PK
        text cust_name
    }
    purchase_order {
        integer po_seq PK
        integer cust_seq FK
        date po_date
        boolean is_confirmed
    }
    item {
        integer item_seq PK
        text item_name
        text item_no UK
        text spec
        boolean is_active
    }
    purchase_order_detail {
        integer po_seq PK, FK
        integer po_serl PK
        integer item_seq FK
        numeric quantity
        numeric price
        numeric amount
        date due_date
        boolean is_stopped
    }
    delivery_request {
        integer delv_req_seq PK
        integer cust_seq FK
        date delv_req_date
        boolean is_confirmed
    }
    delivery_request_detail {
        integer delv_req_seq PK, FK
        integer delv_req_serl PK
        integer item_seq FK
        numeric price
        numeric quantity
        numeric amount
        boolean is_stopped
        integer po_seq FK
        integer po_serl FK
    }
    delivery {
        integer delv_seq PK
        date delv_date
        integer cust_seq FK
    }
    delivery_detail {
        integer delv_seq PK, FK
        integer delv_serl PK
        integer item_seq FK
        numeric price
        numeric quantity
        numeric amount
    }
    delivery_progress {
        integer from_seq FK
        integer from_serl FK
        integer to_seq PK, FK
        integer to_serl PK, FK
        numeric qty
    }
    scm_delivery {
        integer delv_seq PK
        date delv_date
        integer cust_seq FK
    }
    scm_delivery_detail {
        integer delv_seq PK, FK
        integer delv_serl PK
        integer item_seq FK
        numeric price
        numeric quantity
        numeric amount
        integer delv_req_seq FK
        integer delv_req_serl FK
    }
    purchase_order ||--o{ purchase_order_detail : "POSeq"
    delivery_request ||--o{ delivery_request_detail : "DelvReqSeq"
    delivery ||--o{ delivery_detail : "DelvSeq"
    purchase_order_detail ||..o{ delivery_progress : "FromSeq, FromSerl"
    delivery_detail ||--o| delivery_progress : "ToSeq, ToSerl"
    purchase_order_detail ||..o{ delivery_request_detail : "POSeq, POSerl"
    scm_delivery ||--o{ scm_delivery_detail : "DelvSeq"
    delivery_request_detail ||..o{ scm_delivery_detail : "DelvReqSeq, DelvReqSerl"
```

## 주요 설계 결정

- 진행 연결의 기본키는 (to_seq, to_serl)로 제안한다. 같은 발주 상세에서 여러 번 납품할 수 있으므로 (from_seq, from_serl)은 반복을 허용한다.
- 네 문서 헤더의 cust_seq는 거래처별 집계와 문서 간 거래처 검증에 사용한다.
