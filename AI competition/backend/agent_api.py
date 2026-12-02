"""Bounded evidence and questionnaire workflows; language-model chat is retired."""
import asyncio
import json
import os
import re
from pathlib import Path
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from backend.smaa import SMAAOptions, analyze
from backend.integrated_scoring import IntegrationWeights

ROOT = Path(__file__).resolve().parents[1]

def evidence_excerpt(candidate, code):
    latest = sorted(candidate.evidence, key=lambda e: (e.term, e.id), reverse=True)
    return sorted(latest, key=lambda e: e.course_code != code)[:5]


def load_research_report(case, source, *, optional=False):
    from backend.research_fit import candidate_fingerprint
    directory = ROOT / ("outputs/research_fit" if source == "actual" else "public_demo/research_fit")
    path = directory / "cases" / f"{case.course_code}.json"
    if not path.is_file():
        if optional:
            return None
        raise HTTPException(404, "尚無研究契合度報告；請先執行 build_research_fit.py。")
    report = json.loads(path.read_text(encoding="utf-8"))
    if ((report.get("course_code"), report.get("version")) != (case.course_code, case.version)
            or report.get("candidate_fingerprint") != candidate_fingerprint(case)):
        if optional:
            return None
        raise HTTPException(422, "研究報告與候選版本不同，請重建報告。")
    if (len(report["candidates"]) != len(case.candidates) or
            {r["candidate_id"] for r in report["candidates"]} != {c.id for c in case.candidates}):
        if optional:
            return None
        raise HTTPException(422, "研究報告與目前候選池不同，請重建報告。")
    return report


def load_case(code: str, source: str):
    # No paths, SQL, URLs, or provider selection may be supplied by the model.
    from backend.models import CourseCase
    if source == "actual":
        if os.getenv("AGENT_ALLOW_ACTUAL", "false").lower() != "true":
            raise HTTPException(403, "真實資料入口預設關閉；僅限授權本機啟用 AGENT_ALLOW_ACTUAL=true。")
        if os.getenv("SCHOOL_STORAGE_CONFIG"):
            from backend.school_storage import config, snapshot
            try:
                return CourseCase.model_validate(snapshot(config()["snapshots"], code))
            except FileNotFoundError:
                raise HTTPException(404, "查無指定學校與批次的候選快照。") from None
        directory = ROOT / "outputs/agent"
    else:
        directory = ROOT / "public_demo/agent_cases"
    path = directory / f"{code}.json"
    if not path.is_file():
        raise HTTPException(404, "查無完整候選快照；公開課號為 DEMO101、DEMO201、DEMO301、DEMO401。")
    case = CourseCase.model_validate_json(path.read_text(encoding="utf-8"))
    if case.course_code != code:
        raise HTTPException(422, "快照課號不符。")
    return case


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_code: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{1,31}$")
    data_source: Literal["synthetic", "actual"] = "synthetic"
    candidate_ids: list[str] = Field(default_factory=list, max_length=3)
    include_smaa: bool = False
    smaa: SMAAOptions = Field(default_factory=SMAAOptions)


class IntegratedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_code: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{1,31}$")
    data_source: Literal["synthetic", "actual"] = "synthetic"
    weights: IntegrationWeights = Field(default_factory=IntegrationWeights)


def register_agent_routes(app):
    gate = asyncio.Semaphore(1)

    @app.post("/api/assistant/integrated")
    async def integrated(request: IntegratedRequest):
        from backend.integrated_scoring import integrated_recommendation
        case = load_case(request.course_code, request.data_source)
        try:
            async with gate:
                return await asyncio.to_thread(integrated_recommendation, case, request.data_source,
                                               weights=request.weights)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @app.get("/api/agent/status")
    async def status():
        return {"mode": "rules", "llm_enabled": False, "scenarios": ["evidence", "questionnaire"],
                "actual_enabled": os.getenv("AGENT_ALLOW_ACTUAL", "false").lower() == "true"}

    @app.post("/api/agent/chat")
    async def retired_chat():
        raise HTTPException(410, "已取消語言模型問答；請使用推薦證據或問卷量化情境。")

    @app.post("/api/assistant/evidence")
    async def evidence(request: EvidenceRequest):
        from backend.decision_support import evidence_analysis
        case = load_case(request.course_code, request.data_source)
        try:
            async with gate:
                return await asyncio.to_thread(evidence_analysis, case, request.candidate_ids,
                                               request.include_smaa, request.smaa)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @app.get("/api/assistant/questionnaire/{code}")
    async def questionnaire(code: str, source: Literal["synthetic", "actual"] = "synthetic"):
        from backend.decision_support import questionnaire_analysis
        if not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,31}", code):
            raise HTTPException(422, "課號格式不符。")
        case = load_case(code, source)
        return questionnaire_analysis(case, source)

    @app.post("/api/courses/{code}/smaa")
    async def smaa(code: str, options: SMAAOptions, source: Literal["synthetic", "actual"] = "synthetic"):
        if not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,31}", code):
            raise HTTPException(422, "課號格式不符。")
        try:
            async with gate:
                return await asyncio.to_thread(analyze, load_case(code, source), options)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @app.post("/api/courses/{code}/research-fit")
    async def research_fit(code: str, options: SMAAOptions, source: Literal["synthetic", "actual"] = "synthetic"):
        from backend.research_fit import compare
        if not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,31}", code):
            raise HTTPException(422, "課號格式不符。")
        case = load_case(code, source)
        try:
            async with gate:
                return await asyncio.to_thread(compare, case, load_research_report(case, source), options)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
