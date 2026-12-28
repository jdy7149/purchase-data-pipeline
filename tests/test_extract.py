import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from purchase_pipeline.exports import columns
from purchase_pipeline.extract import extract_csv, iter_csv
from purchase_pipeline.generate_data import generate_exports


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_item_numbers_and_missing_specs(self):
        generate_exports(self.root, orders=2)
        frame = extract_csv(self.root / "item.csv")
        self.assertEqual(frame.shape, (25, 7))
        self.assertEqual(frame.loc[0, "ItemNo"], "000001")
        self.assertEqual(frame.loc[0, "ItemName"], "고정 볼트")
        self.assertEqual(frame["Spec"].isna().sum(), 5)

    def test_all_exports_across_chunks(self):
        generate_exports(self.root, orders=3, errors=True)
        paths = list(self.root.glob("*.csv"))
        self.assertEqual(len(paths), 11)
        for path in paths:
            with self.subTest(table=path.stem):
                expected = pd.read_csv(path, dtype="string", encoding="utf-8-sig",
                                       keep_default_na=False, na_values=[""])
                pd.testing.assert_frame_equal(pd.concat(iter_csv(path, 3)), expected)

    def test_preserve_decimal_and_literal_na(self):
        path = self.root / "delivery_detail.csv"
        amount = "1234567890123456789012345678.0123456789"
        path.write_text(",".join(columns(path.stem)) + "\n"
                        f"1,1,2,0.12345,10,{amount},NA,2026-01-01 12:00:00\n")
        row = extract_csv(path).iloc[0]
        self.assertEqual(row.Amount, amount)
        self.assertEqual(row.LastUserSeq, "NA")

    def test_header_only(self):
        path = self.root / "customer.csv"
        path.write_text(",".join(columns(path.stem)) + "\n")
        self.assertEqual(extract_csv(path).shape, (0, 4))

    def test_reject_malformed_files(self):
        path = self.root / "customer.csv"
        header = ",".join(columns(path.stem)) + "\n"
        for data in ("", "bad,header", header + "1,2", header + "1,2,3,4,5", header + '"open'):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "customer.csv"):
                path.write_text(data)
                extract_csv(path)
