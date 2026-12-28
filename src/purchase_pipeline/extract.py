"""Read ERP and SCM exports without guessing source data types."""
import argparse
import csv
from collections.abc import Iterator
from pathlib import Path

import pandas as pd

from .exports import HEADERS, RAW, columns


def iter_csv(file_path: str | Path, chunk_size: int = 10_000) -> Iterator[pd.DataFrame]:
    """Yield raw string frames. Only empty fields become missing values."""
    path = Path(file_path)
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")
    if path.stem not in HEADERS:
        raise ValueError(f"{path}: unknown export name")
    expected = columns(path.stem)

    # Check record widths before pandas can pad short rows or infer an index.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, [])
            if header != expected:
                raise ValueError(f"{path}: expected header {expected}, got {header}")
            rows = []
            offset = 0
            for row in reader:
                if len(row) != len(header):
                    raise ValueError(
                        f"{path}:{reader.line_num}: expected {len(header)} fields, got {len(row)}"
                    )
                rows.append([value if value else pd.NA for value in row])
                if len(rows) == chunk_size:
                    yield pd.DataFrame(rows, columns=header, dtype="string",
                                       index=range(offset, offset + len(rows)))
                    offset += len(rows)
                    rows = []
            if rows or offset == 0:
                yield pd.DataFrame(rows, columns=header, dtype="string",
                                   index=range(offset, offset + len(rows)))
        except csv.Error as exc:
            raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc


def extract_csv(file_path: str | Path) -> pd.DataFrame:
    """Load one complete export for exploration or small batch processing."""
    return pd.concat(iter_csv(file_path), ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=RAW / "item.csv")
    parser.add_argument("--chunk-size", type=int, default=10_000)
    args = parser.parse_args()
    try:
        if args.path.is_dir():
            total = 0
            for table in HEADERS:
                path = args.path / f"{table}.csv"
                count = sum(len(frame) for frame in iter_csv(path, args.chunk_size))
                print(f"{path.name}: {count:,}")
                total += count
            print(f"Total: {total:,}")
        else:
            frame = extract_csv(args.path)
            print(frame.head().to_string(index=False))
            print(f"Shape: {frame.shape}")
            frame.info(memory_usage="deep")
            print("Missing values:")
            print(frame.isna().sum().to_string())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
