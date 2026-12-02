import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build_demo_case import build
from normalize_school import normalize, propose_mapping, read_table


class SchoolImportTests(unittest.TestCase):
    def test_two_formats_reach_full_candidate_snapshot(self):
        row = dict(term="2024-F", section_id="001", course_id="CS01", course_title="資料結構",
                   department="CS", requirement="R", program_level="UG", language="EN",
                   emi_flag="Y", teacher="示例教師", teacher_count="1", offering_status="OK")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for ext in ("csv", "json"):
                source = root / f"school.{ext}"
                if ext == "json":
                    source.write_text(json.dumps([row]))
                else:
                    with source.open("w", newline="") as file:
                        writer = csv.DictWriter(file, fieldnames=row)
                        writer.writeheader()
                        writer.writerow(row)
                plan = propose_mapping(read_table(source)[0])
                plan["values"] = {"學年學期": {"2024-F": "1131"}, "開課系所名稱": {"CS": "資訊工程學系"},
                                  "課程屬性": {"R": "必修"}, "所屬學制名稱": {"UG": "學士班"},
                                  "授課語言": {"EN": "英語"}, "是否為EMI課程": {"Y": "是"},
                                  "開課狀態": {"OK": "正常"}}
                dest = root / "normalized.csv"
                self.assertEqual(normalize(source, plan, dest), 1)
                case = build(dest, "CS01", full_pool=True, version="school-a-01")
                self.assertEqual(case["version"], "school-a-01")
                self.assertTrue(case["candidate_pool_complete"])
                evidence = case["candidates"][0]["evidence"][0]
                self.assertEqual((evidence["id"], evidence["language"], evidence["emi"]), ("1131-001","英語","是"))
            previous = dest.read_bytes()
            source.write_text(json.dumps([row, row]))
            with self.assertRaises(ValueError):
                normalize(source, plan, dest)
            self.assertEqual(dest.read_bytes(), previous)
            self.assertIsNone(propose_mapping(["課號","course_id"])["columns"]["課程代碼"])
