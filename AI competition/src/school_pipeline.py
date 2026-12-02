"""School ingestion, with independently configured schema mapper and input/output stores."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.school_storage import config, school_export, snapshot
from build_demo_case import build, COLUMNS
from normalize_school import normalize, propose_mapping, read_table


def plan_mapping(headers, mapper):
    draft = propose_mapping(headers)
    if mapper is None:
        return draft
    # Deployment-owned executable bridges any hosted API or local inference runtime.
    request = {"task": "Map target columns to exact source headers. Use null for uncertain matches. Return a JSON object keyed by target column.",
               "source_headers": headers, "suggested_columns": draft["columns"]}
    if "protocol" in mapper:
        from school_llm import suggest
        columns = suggest(request, mapper)
    else:
        argv = mapper["command"]
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ValueError("Mapper command must be an argument array")
        env = {"PATH": os.defpath, **{k: os.environ[k] for k in mapper.get("pass_env", [])}}
        run = subprocess.run(argv, input=json.dumps(request), text=True, capture_output=True,
                             check=True, timeout=mapper.get("timeout_seconds", 60), env=env)
        columns = json.loads(run.stdout)
    if not isinstance(columns, dict) or set(columns) != set(COLUMNS):
        raise ValueError("Invalid target columns")
    used = [v for v in columns.values() if v is not None]
    if any(v not in headers for v in used) or len(set(used)) != len(used):
        raise ValueError("Invalid or duplicate source header")
    return {**draft, "columns": columns}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("propose")
    publish = sub.add_parser("publish")
    publish.add_argument("mapping", type=Path)
    publish.add_argument("course")
    args = parser.parse_args()
    cfg = config()
    with school_export(cfg["input"]) as source:
        if args.action == "propose":
            print(json.dumps(plan_mapping(read_table(source)[0], cfg.get("mapper")), ensure_ascii=False, indent=2))
        else:
            with TemporaryDirectory() as directory:
                standard = Path(directory) / "offerings.csv"
                normalize(source, json.loads(args.mapping.read_text()), standard)
                target = cfg["snapshots"]
                case = build(standard, args.course, full_pool=True, version=target["batch"])
                snapshot(target, args.course, case)
                print(f"Published {args.course}: {len(case['candidates'])} candidates")
