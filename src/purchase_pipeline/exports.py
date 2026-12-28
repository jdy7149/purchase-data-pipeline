"""Shared ERP and SCM source file contracts."""
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
HEADERS = {
    "customer": "CustSeq CustName",
    "item": "ItemSeq ItemName ItemNo Spec IsActive",
    "purchase_order": "POSeq CustSeq PODate IsConfirmed",
    "purchase_order_detail": "POSeq POSerl ItemSeq Quantity Price Amount DueDate IsStopped",
    "delivery_request": "DelvReqSeq CustSeq DelvReqDate IsConfirmed",
    "delivery_request_detail": "DelvReqSeq DelvReqSerl ItemSeq Price Quantity Amount IsStopped POSeq POSerl",
    "scm_delivery": "DelvSeq DelvDate CustSeq",
    "scm_delivery_detail": "DelvSeq DelvSerl ItemSeq Price Quantity Amount DelvReqSeq DelvReqSerl",
    "delivery": "DelvSeq DelvDate CustSeq",
    "delivery_detail": "DelvSeq DelvSerl ItemSeq Price Quantity Amount",
    "delivery_progress": "FromSeq FromSerl ToSeq ToSerl Qty",
}


def columns(table: str) -> list[str]:
    return HEADERS[table].split() + ["LastUserSeq", "LastDateTime"]
