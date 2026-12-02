"""Local, schema-only mapping proposal and validated conversion of school exports."""
import argparse
import csv
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from build_demo_case import COLUMNS
from recommend_teachers import TERMS

ALIASES = {
    "term_code": ["semester", "term"], "serial": ["section_id", "開課序號"],
    "course_code": ["course_id", "課號"], "course_name": ["course_title", "課名"],
    "department_name": ["department", "系所"], "course_attribute": ["requirement"],
    "degree_level": ["program_level"], "teaching_language_raw": ["language"],
    "emi": ["emi_flag"], "instructor_name": ["teacher", "教師姓名"],
    "count": ["teacher_count"], "status": ["offering_status"],
}


def propose_mapping(headers):
    """Agent tool: inspect headers only; ambiguous fields stay unresolved."""
    fields = {}
    for target, internal in COLUMNS.items():
        aliases = {x.casefold() for x in [target, internal, *ALIASES[internal]]}
        matches = [name for name in headers if name.strip().casefold() in aliases]
        fields[target] = matches[0] if len(matches) == 1 else None
    return {"version": 1, "columns": fields, "values": {}}


def read_table(path):
    if path.suffix.lower() == ".json":
        records = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(records, list) or not records or not isinstance(records[0], dict):
            raise ValueError("JSON 必須為非空的授課紀錄物件陣列")
        headers = list(records[0])
        for i, row in enumerate(records, 1):
            if not isinstance(row, dict) or row.keys() != records[0].keys():
                raise ValueError(f"第 {i} 筆 JSON 欄位不一致")
    elif path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            records = list(reader)
        if any(None in row or None in row.values() for row in records):
            raise ValueError("CSV 列長與標頭不一致")
    else:
        raise ValueError("請提供 UTF-8 CSV 或 JSON 匯出")
    if not records or not headers or len(set(headers)) != len(headers):
        raise ValueError("需要非空資料與唯一欄名")
    return headers, records


def normalize(source, plan, output):
    headers, records = read_table(source)
    fields = plan["columns"]
    values = plan.get("values", {})
    if (plan.get("version") != 1 or set(fields) != set(COLUMNS)
            or any(name not in headers for name in fields.values())
            or len(set(fields.values())) != len(fields) or set(values) - set(fields)):
        raise ValueError("映射不完整、來源欄重複或與來源格式不符")
    if output.resolve() == source.resolve():
        raise ValueError("輸出與來源須使用不同路徑")
    eligible = 0
    seen = set()
    temp = None
    try:
        with NamedTemporaryFile("w", dir=output.parent, newline="", encoding="utf-8",
                                delete=False) as stream:
            temp = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=COLUMNS)
            writer.writeheader()
            for i, record in enumerate(records, 1):
                row = {}
                for target, name in fields.items():
                    value = record[name]
                    if isinstance(value, (dict, list)):
                        raise ValueError(f"第 {i} 筆 {target} 需為純量")
                    raw = "" if value is None else str(value).strip()
                    row[target] = values.get(target, {}).get(raw, raw)
                    if not isinstance(row[target], str):
                        raise ValueError(f"第 {i} 筆 {target} 對應結果必須為文字")
                key = row["學年學期"], row["課程流水號"]
                if (key in seen or key[0] not in TERMS or not key[1]
                        or not all(row[col] for col in ('課程代碼','課程名稱','開課系所名稱','課程屬性','所屬學制名稱','開課狀態'))
                        or not row["授課教師人數"].isascii() or not row["授課教師人數"].isdigit()
                        or row["是否為EMI課程"] not in ("是","否","","未知")
                        or (row["授課教師人數"] == "1" and not row["授課教師"])):
                    raise ValueError(f"第 {i} 筆：請檢查學期、流水號唯一性、必填欄及代碼映射")
                if (row["開課系所名稱"] == "資訊工程學系" and row["課程屬性"] == "必修"
                        and row["所屬學制名稱"] == "學士班" and row["開課狀態"] == "正常"
                        and row["授課教師人數"] == "1"):
                    eligible += 1
                seen.add(key)
                writer.writerow(row)
        if not eligible:
            raise ValueError("沒有現行推薦支援的正常單師、資工學士班必修課；請核對校方代碼與範圍")
        os.replace(temp, output)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    return len(seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("propose").add_argument("source", type=Path)
    apply = sub.add_parser("apply")
    for name in ("source", "mapping", "output"):
        apply.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.action == "propose":
        print(json.dumps(propose_mapping(read_table(args.source)[0]), ensure_ascii=False, indent=2))
    else:
        if args.mapping.resolve() == args.output.resolve():
            parser.error("輸出與映射檔需使用不同路徑")
        print(f"已轉換 {normalize(args.source, json.loads(args.mapping.read_text()), args.output)} 筆")
