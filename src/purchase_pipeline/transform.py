"""Convert source fields to core types without floating point round trips."""
import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from .exports import columns

SEOUL = ZoneInfo("Asia/Seoul")
NULLABLE = {"Spec", "DueDate", "LastUserSeq", "IsStopped", "IsConfirmed"}
ALIASES = {"LastUserSeq": "source_updated_by", "LastDateTime": "source_updated_at"}


def target_columns(table):
    return [ALIASES.get(name, re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower())
            for name in columns(table)]


def parse_value(field, value):
    if value is None or not value.strip():
        if field in NULLABLE:
            return None
        raise ValueError("REQUIRED")
    if field.endswith(("Seq", "Serl")):
        if not re.fullmatch(r"[0-9]+", value) or int(value) > 2147483647:
            raise ValueError("INVALID_INTEGER")
        return int(value)
    if field.startswith("Is"):
        if value not in ("0", "1"):
            raise ValueError("INVALID_FLAG")
        return value == "1"
    if field in ("Amount", "Price", "Qty", "Quantity"):
        if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError("INVALID_DECIMAL")
        number = Decimal(value)
        whole, scale = (28, 10) if field == "Amount" else (14, 5)
        if number.adjusted() >= whole or -number.as_tuple().exponent > scale:
            raise ValueError("NUMERIC_RANGE")
        if field in ("Qty", "Quantity") and number <= 0:
            raise ValueError("INVALID_QUANTITY")
        return number
    if field.endswith("Date") or field == "LastDateTime":
        try:
            if field == "LastDateTime":
                return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=SEOUL)
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("INVALID_DATE") from exc
    return value
