import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from school_llm import suggest
from school_pipeline import plan_mapping
from backend.school_storage import school_export, snapshot
from backend.agent_api import load_case
from normalize_school import read_table


class StorageTests(unittest.TestCase):
    def test_relational_source_and_persistent_snapshots(self):
        import sqlalchemy as sa
        with TemporaryDirectory() as d, patch.dict(os.environ, {"SCHOOL_DB":f"sqlite:///{d}/db"}):
            cfg = dict(kind="sql", url_env="SCHOOL_DB", school="school-a", batch="batch1", source_view="courses")
            db = sa.create_engine(os.environ["SCHOOL_DB"])
            with db.begin() as connection:
                connection.exec_driver_sql("CREATE TABLE courses (course_id TEXT)")
                connection.exec_driver_sql("INSERT INTO courses VALUES ('001')")
            db.dispose()
            with school_export(cfg) as p:
                self.assertEqual(read_table(p)[1], [{"course_id":"001"}])
            for target in (cfg, {**cfg, "kind":"file", "snapshot_dir":d}):
                case = dict(course_code="CS01",version="batch1",candidates=[])
                self.assertEqual(snapshot(target,"CS01",case),case)
                self.assertEqual(snapshot(target,"CS01",case),case)
                with self.assertRaises(ValueError):
                    snapshot(target,"CS01",{**case,"candidate_pool_complete":True})
                with self.assertRaises(FileNotFoundError):
                    snapshot({**target,"school":"other"},"CS01")
                path = Path(d)/"config.json"
                path.write_text(json.dumps({"snapshots":target}))
                with patch.dict(os.environ, {"SCHOOL_STORAGE_CONFIG":str(path),"AGENT_ALLOW_ACTUAL":"true"}):
                    self.assertEqual(load_case("CS01","actual").version,"batch1")

    def test_protocol_adapters(self):
        req = {"source_headers":["課號"]}
        mapping = {"課程代碼":"課號"}
        def reply(request):
            body = json.loads(request.content)
            self.assertEqual(json.loads(body["messages"][0]["content"]),req)
            payload = json.dumps(mapping)
            if request.url.path == "/messages":
                return httpx.Response(200,json={"content":[{"type":"text","text":payload}]})
            return httpx.Response(200,json={"choices":[{"message":{"content":payload}}]})
        for protocol, path in (("anthropic_messages","messages"),("chat_completions","chat/completions")):
            self.assertEqual(suggest(req,dict(protocol=protocol,endpoint="https://test/"+path,model="mock"),
                                     transport=httpx.MockTransport(reply)), mapping)
        with patch("school_llm.suggest",return_value={"injected":"field"}):
            with self.assertRaises(ValueError):
                plan_mapping(["課號"],{"protocol":"chat_completions"})

    def test_blob_export_and_snapshots(self):
        from unittest.mock import MagicMock
        from azure.core.exceptions import ResourceExistsError
        cfg = dict(kind="azure_blob", school="sandbox", batch="a", source_blob="school.csv")
        contents = {"school.csv": b"course_id\n001\n"}
        def client(config, name):
            fake = MagicMock()
            fake.__enter__.return_value = fake
            def upload(data, overwrite):
                if name in contents and not overwrite:
                    raise ResourceExistsError()
                contents[name] = data
            fake.upload_blob.side_effect = upload
            download = fake.download_blob.return_value
            download.readinto.side_effect = lambda stream: stream.write(contents[name])
            download.readall.side_effect = lambda: contents[name]
            return fake
        with patch("backend.school_storage.blob",side_effect=client):
            with school_export(cfg) as source:
                self.assertEqual(read_table(source)[1], [{"course_id":"001"}])
            case = dict(course_code="CS01",version="a",candidates=[])
            self.assertEqual(snapshot(cfg,"CS01",case),case)
            self.assertEqual(snapshot(cfg,"CS01",case),case)
            self.assertEqual(snapshot(cfg,"CS01"),case)
