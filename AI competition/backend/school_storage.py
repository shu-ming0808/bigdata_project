"""Deployment-selected stores for authorized school exports and immutable course snapshots."""
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


def config():
    return json.loads(Path(os.environ["SCHOOL_STORAGE_CONFIG"]).read_text(encoding="utf-8"))


def key(cfg, course):
    parts = [cfg["school"], cfg["batch"], course]
    if not all(isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", x) for x in parts):
        raise ValueError("Invalid school, batch or course identifier")
    return "/".join(parts)


def blob(cfg, name):
    from azure.storage.blob import BlobServiceClient
    service = BlobServiceClient.from_connection_string(os.environ[cfg["connection_env"]])
    return service.get_blob_client(container=cfg["container"], blob=name)


def engine(cfg):
    from sqlalchemy import create_engine
    return create_engine(os.environ[cfg["url_env"]], pool_pre_ping=True)


@contextmanager
def school_export(cfg):
    """Materialize configured data; a model never supplies the SQL or storage location."""
    if cfg["kind"] == "file":
        yield Path(cfg["source"])
        return
    with TemporaryDirectory() as directory:
        if cfg["kind"] == "azure_blob":
            name = cfg["source_blob"]
            dest = Path(directory) / ("offerings" + Path(name).suffix.lower())
            if dest.suffix not in {".json", ".csv"}:
                raise ValueError("Blob must contain CSV or JSON")
            with dest.open("wb") as out, blob(cfg, name) as client:
                client.download_blob().readinto(out)
        elif cfg["kind"] == "sql":
            import csv
            import sqlalchemy as sa
            db = engine(cfg)
            dest = Path(directory) / "offerings.csv"
            try:
                with db.connect() as conn, dest.open("w", newline="", encoding="utf-8") as out:
                    table = sa.Table(cfg["source_view"], sa.MetaData(), schema=cfg.get("schema"),
                                     autoload_with=conn)
                    rows = conn.execute(sa.select(table))
                    writer = csv.writer(out)
                    writer.writerow(rows.keys())
                    writer.writerows(rows)
            finally:
                db.dispose()
        else:
            raise ValueError("Unknown storage kind")
        yield dest


def snapshot(cfg, course, payload=None):
    """Read an existing batch, or publish once; retries must carry identical content."""
    name = key(cfg, course)
    if payload is not None:
        from backend.models import CourseCase
        case = CourseCase.model_validate(payload)
        if case.course_code != course or case.version != cfg["batch"]:
            raise ValueError("Snapshot course or batch mismatch")
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    if cfg["kind"] == "azure_blob":
        from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
        with blob(cfg, f"snapshots/{name}.json") as client:
            if payload is not None:
                try:
                    client.upload_blob(body.encode(), overwrite=False)
                    return payload
                except ResourceExistsError:
                    pass
            try:
                stored = client.download_blob().readall()
            except ResourceNotFoundError as exc:
                raise FileNotFoundError(name) from exc
    elif cfg["kind"] == "sql":
        import sqlalchemy as sa
        db = engine(cfg)
        from sqlalchemy.dialects.mysql import LONGTEXT
        payload_type = sa.Text().with_variant(LONGTEXT(), "mysql", "mariadb")
        table = sa.Table("school_course_snapshots", sa.MetaData(), sa.Column("snapshot_key", sa.String(244), primary_key=True),
                         sa.Column("payload", payload_type, nullable=False), schema=cfg.get("schema"))
        try:
            if payload is not None:
                table.create(db, checkfirst=True)
                try:
                    with db.begin() as conn:
                        conn.execute(table.insert().values(snapshot_key=name, payload=body))
                    return payload
                except sa.exc.IntegrityError:
                    pass
            with db.connect() as conn:
                stored = conn.execute(sa.select(table.c.payload).where(table.c.snapshot_key == name)).scalar_one_or_none()
                if stored is None:
                    raise FileNotFoundError(name)
        finally:
            db.dispose()
    elif cfg["kind"] == "file":
        from tempfile import NamedTemporaryFile
        path = Path(cfg["snapshot_dir"]) / (name + ".json")
        if payload is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as out:
                tmp = Path(out.name)
                try:
                    out.write(body.encode())
                    out.flush()
                    os.link(tmp, path)
                except FileExistsError:
                    pass
                finally:
                    tmp.unlink()
        stored = path.read_bytes()
    else:
        raise ValueError("Unknown storage kind")
    result = json.loads(stored)
    if result.get("course_code") != course or result.get("version") != cfg["batch"]:
        raise ValueError("Stored snapshot metadata mismatch")
    if payload is not None and result != payload:
        raise ValueError("Different snapshot already exists; publish a new batch")
    return result
