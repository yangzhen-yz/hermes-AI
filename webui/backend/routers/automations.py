"""Automation (cron) task management.

Reads and writes Hermes Agent's cron jobs file located at
``$HERMES_HOME/cron/jobs.json``. This gives the webui a real management UI
for scheduled tasks while keeping a single source of truth with Hermes.
"""
import json
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])

HERMES_HOME = os.getenv("HERMES_HOME", r"E:\hermes-data\.hermes")
CRON_FILE = os.path.join(HERMES_HOME, "cron", "jobs.json")


def _now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()


def _load_jobs():
    if not os.path.exists(CRON_FILE):
        return {"jobs": []}
    try:
        with open(CRON_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"jobs": []}


def _save_jobs(data):
    os.makedirs(os.path.dirname(CRON_FILE), exist_ok=True)
    with open(CRON_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _compute_next_run(expr: str) -> Optional[str]:
    # Best-effort: for daily/hourly we can compute; for complex cron we leave null.
    parts = expr.strip().split()
    if len(parts) != 5:
        return None
    try:
        minute, hour, dom, month, dow = parts
        now = datetime.now(timezone(timedelta(hours=8)))
        if minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow == "*":
            nxt = now.replace(
                minute=int(minute), hour=int(hour), second=0, microsecond=0
            )
            if nxt <= now:
                nxt += timedelta(days=1)
            return nxt.isoformat()
    except Exception:
        return None
    return None


class CronSchedule(BaseModel):
    kind: str = "cron"
    expr: str
    display: Optional[str] = None


class AutomationCreate(BaseModel):
    name: str
    prompt: str
    schedule_expr: str
    model: Optional[str] = None
    provider: Optional[str] = None
    enabled: bool = True
    skill: Optional[str] = None


class AutomationUpdate(BaseModel):
    name: Optional[str] = None
    prompt: Optional[str] = None
    schedule_expr: Optional[str] = None
    model: Optional[str] = None
    enabled: Optional[bool] = None
    skill: Optional[str] = None


@router.get("/api/automations")
def list_automations():
    data = _load_jobs()
    jobs = data.get("jobs", [])
    return {"jobs": jobs, "total": len(jobs)}


@router.get("/api/automations/{job_id}")
def get_automation(job_id: str):
    data = _load_jobs()
    for job in data.get("jobs", []):
        if job.get("id") == job_id:
            return job
    raise HTTPException(status_code=404, detail="任务不存在")


@router.post("/api/automations")
def create_automation(payload: AutomationCreate):
    data = _load_jobs()
    job = {
        "id": uuid.uuid4().hex[:12],
        "name": payload.name,
        "prompt": payload.prompt,
        "skills": [],
        "skill": payload.skill,
        "model": payload.model,
        "provider": payload.provider,
        "base_url": None,
        "script": None,
        "no_agent": False,
        "context_from": None,
        "schedule": {
            "kind": "cron",
            "expr": payload.schedule_expr,
            "display": payload.schedule_expr,
        },
        "schedule_display": payload.schedule_expr,
        "repeat": {"times": None, "completed": 0},
        "enabled": payload.enabled,
        "state": "scheduled",
        "paused_at": None,
        "paused_reason": None,
        "created_at": _now_iso(),
        "next_run_at": _compute_next_run(payload.schedule_expr),
        "last_run_at": None,
        "last_status": None,
        "last_error": None,
        "last_delivery_error": None,
        "deliver": None,
        "origin": "webui",
        "enabled_toolsets": [],
        "workdir": None,
        "profile": None,
    }
    data.setdefault("jobs", []).append(job)
    _save_jobs(data)
    return job


@router.put("/api/automations/{job_id}")
def update_automation(job_id: str, payload: AutomationUpdate):
    data = _load_jobs()
    for job in data.get("jobs", []):
        if job.get("id") == job_id:
            if payload.name is not None:
                job["name"] = payload.name
            if payload.prompt is not None:
                job["prompt"] = payload.prompt
            if payload.schedule_expr is not None:
                job["schedule"] = {
                    "kind": "cron",
                    "expr": payload.schedule_expr,
                    "display": payload.schedule_expr,
                }
                job["schedule_display"] = payload.schedule_expr
                job["next_run_at"] = _compute_next_run(payload.schedule_expr)
            if payload.model is not None:
                job["model"] = payload.model
            if payload.enabled is not None:
                job["enabled"] = payload.enabled
            if payload.skill is not None:
                job["skill"] = payload.skill
            _save_jobs(data)
            return job
    raise HTTPException(status_code=404, detail="任务不存在")


@router.delete("/api/automations/{job_id}")
def delete_automation(job_id: str):
    data = _load_jobs()
    jobs = data.get("jobs", [])
    for i, job in enumerate(jobs):
        if job.get("id") == job_id:
            jobs.pop(i)
            _save_jobs(data)
            return {"ok": True}
    raise HTTPException(status_code=404, detail="任务不存在")


@router.post("/api/automations/{job_id}/toggle")
def toggle_automation(job_id: str):
    data = _load_jobs()
    for job in data.get("jobs", []):
        if job.get("id") == job_id:
            job["enabled"] = not job.get("enabled", False)
            _save_jobs(data)
            return job
    raise HTTPException(status_code=404, detail="任务不存在")
