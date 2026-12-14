"""Rebuild the course-screening input for the language-switch pathway study."""
import argparse
from pathlib import Path

import pandas as pd

from analyze_switch_paths import OUT
from english_taught_analysis import DEFAULT_MYSQL, SELECTED, frame


MANIFEST = OUT / "study_courses.csv"
FIELDS = ["department", "course_code", "course_name", "first_english_term", "stable_credit"]


def matching_histories(offerings):
    for (_, code), history in offerings.groupby(["opening", "course_code"]):
        if (not code or code.startswith("LN") or history.course_name.nunique() != 1
                or not history.attr.str.contains("必修").all() or not history.degree.eq("學士班").all()
                or not history.lang.isin(["英語", "國語"]).all() or not history.lang.eq("英語").any()):
            continue
        first_english = history.loc[history.lang.eq("英語"), "term_code"].min()
        same_season = history[history.term_code.str.endswith(first_english[-1])]
        before = same_season[same_season.term_code.lt(first_english)]
        after = same_season[same_season.term_code.ge(first_english)]
        if (before.term_code.nunique() >= 2 and after.term_code.nunique() >= 2
                and before.lang.eq("國語").all() and after.lang.eq("英語").all()):
            yield history, before, after, first_english


def build_manifest(offerings, count_grades):
    histories = list(matching_histories(offerings))
    ids = sorted({int(offering_id) for history, *_ in histories for offering_id in history.offering_id})
    if not ids:
        return pd.DataFrame(columns=FIELDS)
    grades = count_grades(ids).set_index("offering_id")
    grades.index = grades.index.astype(int)
    grades = grades.apply(pd.to_numeric, errors="coerce")
    rows = []
    for history, before, after, first_english in histories:
        before = before.join(grades, on="offering_id")
        after = after.join(grades, on="offering_id")
        if any(side.n.sum() < 30 or side.loc[side.n.gt(0), "term_code"].nunique() < 2
               for side in (before, after)):
            continue
        credit_columns = ["min_credits", "max_credits"]
        credits = history.join(grades, on="offering_id")[credit_columns].stack().unique()
        rows.append(dict(department=history.department.iloc[0], course_code=history.course_code.iloc[0],
                         course_name=history.course_name.iloc[0], first_english_term=first_english,
                         stable_credit=len(credits) == 1))
    return pd.DataFrame(rows, columns=FIELDS).sort_values(["department", "course_code"]).reset_index(drop=True)


def get_offerings():
    return frame(DEFAULT_MYSQL, "codex-local", "ncu_course_flow_1150012", """
        SELECT o.offering_id, o.term_code, o.course_code, o.course_name,
               o.department_code AS opening, o.department_name AS department,
               o.course_attribute_raw AS attr, o.teaching_language_raw AS lang,
               r.degree_level_name AS degree
        FROM course_offerings o JOIN course_offering_raw r ON r.offering_row_id = o.offering_id
        WHERE o.term_code BETWEEN '1051' AND '1151'
          AND o.offering_status_raw = '正常'
    """).fillna("").astype({"offering_id": int})


def count_numeric_grades(ids):
    offering_ids = ",".join(map(str, ids))
    selected = ",".join(f"'{value}'" for value in sorted(SELECTED))
    return frame(DEFAULT_MYSQL, "codex-local", "ncu_course_flow_1150012", f"""
        SELECT offering_id, COUNT(*) AS n, MIN(credits) AS min_credits, MAX(credits) AS max_credits
        FROM (
            SELECT DISTINCT er.offering_id, er.student_key,
                CAST(TRIM(r.grade) AS DECIMAL(10,3)) AS score,
                CAST(NULLIF(TRIM(r.credits), '') AS DECIMAL(10,3)) AS credits
            FROM enrollment_records er
            JOIN student_course_grade_raw r ON r.grade_row_id = er.source_grade_row_id
            JOIN student_terms st ON st.student_key = er.student_key AND st.term_code = er.term_code
            WHERE er.term_code BETWEEN '1051' AND '1142'
              AND er.offering_id IN ({offering_ids})
              AND st.degree_type_name = '大學'
              AND TRIM(r.allocation_result) IN ({selected})
              AND TRIM(r.grade) REGEXP '^[0-9]+([.][0-9]+)?$'
              AND CAST(TRIM(r.grade) AS DECIMAL(10,3)) BETWEEN 0 AND 100
        ) AS audited
        GROUP BY offering_id
    """)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=MANIFEST)
    options = parser.parse_args()
    result = build_manifest(get_offerings(), count_numeric_grades)
    if result.empty:
        raise ValueError("No courses met the screening requirements")
    output = options.output
    if output.exists():
        previous = pd.read_csv(output, dtype=str)[FIELDS].sort_values(
            ["department", "course_code"]).reset_index(drop=True)
        if not result.astype(str).equals(previous):
            raise ValueError("The rebuilt manifest differs. Use --output to write a separate comparison copy.")
        print(f"Verified {len(result)} candidate courses against the existing manifest.", flush=True)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(output, index=False, encoding="utf-8-sig")
        print(f"Wrote {len(result)} candidate courses.", flush=True)


if __name__ == "__main__":
    main()
