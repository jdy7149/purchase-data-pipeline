"""합성 품목 마스터."""
from random import Random


def generate_items(seed: int = 42) -> list[dict]:
    rng = Random(seed)
    names = ("고정 볼트", "육각 너트", "와셔", "브래킷", "커넥터")
    return [
        {
            "ItemSeq": seq,
            "ItemName": name,
            "ItemNo": f"{seq:06d}",
            "Spec": f"{size} mm" if size else "",
            "IsActive": int(seq % 10 != 0),
            "LastUserSeq": rng.randint(1, 10),
            "LastDateTime": f"2025-01-01 09:{seq:02d}:00",
        }
        for seq, (name, size) in enumerate(
            ((name, size) for name in names for size in (4, 6, 8, 10, None)), 1
        )
    ]
