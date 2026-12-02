"""Build a local CE2005 snapshot from the 115-0012 course offerings export."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from recommend_teachers import HERE, TERMS, rank_teachers

COLUMNS = {
    "學年學期": "term_code", "課程流水號": "serial", "課程代碼": "course_code",
    "課程名稱": "course_name", "開課系所名稱": "department_name", "課程屬性": "course_attribute",
    "所屬學制名稱": "degree_level", "授課語言": "teaching_language_raw",
    "是否為EMI課程": "emi", "授課教師": "instructor_name", "授課教師人數": "count",
    "開課狀態": "status",
}
SCORES = {"同課經驗": "same_course_points", "正式 EMI": "formal_emi_points",
          "英語授課": "english_teaching_points", "相關課程": "related_course_points",
          "新近性": "overall_recency_points"}


def build(path, course_code="CE2005", show_names=False, full_pool=False, version="115-0012-csv"):
    rows = pd.read_csv(path, usecols=list(COLUMNS), dtype=str, keep_default_na=False).rename(columns=COLUMNS)
    rows = rows.apply(lambda col: col.str.strip())
    rows = rows.loc[rows.term_code.isin(TERMS) & rows.serial.ne("")]
    rows = rows.loc[~rows.duplicated(["term_code", "serial"], keep=False)]
    rows = rows.loc[rows.status.eq("正常") & rows["count"].eq("1") & rows.instructor_name.ne("")].copy()
    rows["formal_emi_status"] = rows.emi.map({"是": "yes", "否": "no"}).fillna("unknown")
    rows["offering_id"] = rows.term_code + "-" + rows.serial
    with TemporaryDirectory() as tmp:
        args = argparse.Namespace(required_only=True, course_code=course_code, output_dir=Path(tmp))
        top = rank_teachers(args, rows, include_all=full_pool)
    candidates = []
    for c in top:
        history = rows.loc[rows.department_name.eq("資訊工程學系") & rows.instructor_name.eq(c["instructor_name"])]
        history = history.assign(same=history.course_code.eq(args.course_code)).sort_values(
            ["same", "term_code", "serial"], ascending=[False, False, True])
        evidence = [{"id": r.offering_id, "term": r.term_code, "course_code": r.course_code, "course": f"{r.course_code} {r.course_name}",
                     "language": r.teaching_language_raw or "未知", "emi": r.emi if r.emi in ("是", "否") else "未知"}
                    for r in history.itertuples()]
        candidates.append({"id": f"R{c['rank']}", "name": c["instructor_name"] if show_names else f"候選教師 {c['rank']}",
                           "scores": {k: c[v] for k,v in SCORES.items()}, "evidence": evidence})
    return {"course_code": args.course_code, "version": version, "candidates": candidates,
            "candidate_pool_complete": full_pool}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("offerings", type=Path)
    parser.add_argument("--course-code", default="CE2005")
    parser.add_argument("--show-names", action="store_true", help="僅限授權本機展示真實教師姓名")
    parser.add_argument("--all-required", action="store_true")
    parser.add_argument("--full-pool", action="store_true", help="Agent/SMAA 完整候選池，另存 outputs/agent，不覆寫既有前三名")
    parser.add_argument("--output-dir", type=Path, help="候選快照輸出目錄，可依學校與批次隔離")
    parser.add_argument("--version", default="115-0012-csv", help="學校與來源批次標記")
    options = parser.parse_args()
    codes = [options.course_code]
    if options.all_required:
        raw = pd.read_csv(options.offerings, usecols=list(COLUMNS), dtype=str, keep_default_na=False).rename(columns=COLUMNS)
        raw = raw.apply(lambda col: col.str.strip())
        codes = sorted(raw.loc[raw.department_name.eq("資訊工程學系") & raw.course_attribute.eq("必修") &
            raw.degree_level.eq("學士班") & raw.status.eq("正常") & raw["count"].eq("1") &
            raw.term_code.isin(TERMS), "course_code"].unique())
    for code in codes:
        if not code.isalnum():
            raise ValueError("課號必須為英數字")
        case = build(options.offerings, code, options.show_names, options.full_pool, options.version)
        folder = "agent" if options.full_pool else "demo"
        dest = (options.output_dir or HERE / "outputs" / folder) / f"{code}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.with_suffix(".tmp").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        dest.with_suffix(".tmp").replace(dest)
        print(f"{code}: {len(case['candidates'])} 位真實紀錄候選（姓名顯示={options.show_names}）")
