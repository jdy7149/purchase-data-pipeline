"""재현 가능한 ERP 거래처 원천 CSV를 생성한다."""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

OUTPUT_PATH = Path(__file__).resolve().parents[2] / "data" / "raw" / "customer.csv"
FIELDNAMES = ("CustSeq", "CustName", "LastUserSeq", "LastDateTime")
CUSTOMER_NAMES = (
    "새빛정밀", "가람전자", "온누리금속", "푸른기어", "솔마루산업",
    "다온부품", "한울소재", "은하테크", "별솔기계", "해든전장",
)


def generate_customers(seed: int = 42) -> list[dict[str, int | str]]:
    rng = random.Random(seed)
    start = datetime(2025, 1, 1)
    seconds_in_year = int((datetime(2026, 1, 1) - start).total_seconds())

    customers = []
    for seq, name in enumerate(CUSTOMER_NAMES, start=1):
        updated_at = start + timedelta(seconds=rng.randrange(seconds_in_year))
        customers.append({
            "CustSeq": seq,
            "CustName": name,
            "LastUserSeq": rng.randint(1, 10),
            "LastDateTime": updated_at.strftime("%Y-%m-%d %H:%M:%S"),
        })
    return customers


def write_customer_csv(customers: list[dict[str, int | str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(customers)


if __name__ == "__main__":
    write_customer_csv(generate_customers(), OUTPUT_PATH)
