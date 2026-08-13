"""Skill management for Hermes Agent.

Lists installed skills by scanning ``$HERMES_HOME/skills`` (each skill has a
SKILL.md with YAML frontmatter). Also exposes a "market" endpoint that returns
the bundled manifest so the UI can show what's available to install.
"""
import os
import re
import shutil
import uuid
import json
from typing import Optional

import yaml
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel

from auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


# --- Chinese text (build-time) ---------------------------------------------
# Skill SKILL.md files are authored in English. Chinese text (description_zh /
# zh_summary) is written into each SKILL.md frontmatter at build time by the
# assistant, so the UI shows Chinese without any runtime LLM call. A per-skill
# .zh_cache.json may additionally hold a full-body translation (content_zh) as
# a fallback, but no LLM is invoked at request time.

def _zh_cache_path(skill_dir: str) -> str:
    return os.path.join(skill_dir, ".zh_cache.json")


def _load_zh_cache(skill_dir: str) -> dict:
    p = _zh_cache_path(skill_dir)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_zh_cache(skill_dir: str, data: dict):
    try:
        with open(_zh_cache_path(skill_dir), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


HERMES_HOME = os.getenv("HERMES_HOME", r"E:\hermes-data\.hermes")
SKILLS_DIR = os.path.join(HERMES_HOME, "skills")
MANIFEST = os.path.join(SKILLS_DIR, ".bundled_manifest")

# Categories used by the market view.
CATEGORY_MAP = {
    "research": "研究",
    "software-development": "软件开发",
    "productivity": "效率",
    "media": "媒体",
    "devops": "运维",
    "note-taking": "笔记",
    "github": "GitHub",
    "creative": "创意",
    "data-science": "数据科学",
    "mcp": "MCP",
    "email": "邮件",
    "social-media": "社交媒体",
    "gaming": "游戏",
    "smart-home": "智能家居",
    "domain": "领域",
    "red-teaming": "安全",
    "diagramming": "图表",
    "mlops": "MLOps",
    "dogfood": "内部",
    "apple": "Apple",
    "yuanbao": "元宝",
    "inference-sh": "推理",
    "autonomous-ai-agents": "自主智能体",
}

# Categories that typically depend on external network services / SaaS APIs.
# Skills in these categories are considered online-only unless SKILL.md explicitly
# declares ``offline: true`` (or ``requires_network: false``).
ONLINE_CATEGORIES = {
    "github",
    "email",
    "social-media",
    "mcp",
    "media",
    "mlops",
    "research",
    "autonomous-ai-agents",
}

# Additional keywords that strongly indicate reliance on external SaaS/APIs.
# Used for mixed categories (e.g. productivity, creative) where some skills are
# local and others are online services.
ONLINE_KEYWORDS = [
    "airtable",
    "google workspace",
    "gmail",
    "google drive",
    "google docs",
    "linear",
    "notion",
    "teams meeting",
    "slack",
    "discord",
    "twitter",
    "x.com",
    "spotify",
    "youtube",
    "suno",
    "baoyu",
    "touchdesigner",
    "openstreetmap",
    "osrm",
    "arxiv",
    "blogwatcher",
    "polymarket",
    "huggingface hub",
    "native mcp",
    "claude-code",
    "codex",
    "opencode",
]


def _parse_skill_md(path: str, category: str = "uncategorized"):
    """Parse a SKILL.md file's frontmatter (YAML) and return metadata."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not m:
        return None
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except Exception:
        meta = {}

    # Determine whether this skill works without external network access.
    # Explicit frontmatter declarations take precedence.
    offline = meta.get("offline")
    requires_network = meta.get("requires_network")
    if offline is True or requires_network is False:
        is_offline = True
    elif offline is False or requires_network is True:
        is_offline = False
    else:
        # Fall back to category + keyword inference.
        text = f"{meta.get('name', '')} {meta.get('description', '')}".lower()
        has_online_keyword = any(kw in text for kw in ONLINE_KEYWORDS)
        is_offline = (category not in ONLINE_CATEGORIES) and not has_online_keyword

    return {
        "name": meta.get("name", os.path.basename(os.path.dirname(path))),
        "description": meta.get("description", ""),
        "description_zh": meta.get("description_zh", ""),
        "zh_summary": meta.get("zh_summary", ""),
        "version": meta.get("version"),
        "author": meta.get("author"),
        "license": meta.get("license"),
        "platforms": meta.get("platforms"),
        "tags": (meta.get("metadata", {}) or {}).get("hermes", {}).get("tags", []),
        "offline": is_offline,
    }


def _scan_installed():
    """Walk the skills directory and collect metadata for each skill."""
    if not os.path.isdir(SKILLS_DIR):
        return []
    skills = []
    for root, dirs, files in os.walk(SKILLS_DIR):
        # Skip hidden dirs and nested categories at depth > 2 from SKILLS_DIR
        rel = os.path.relpath(root, SKILLS_DIR)
        depth = 0 if rel == "." else len(rel.split(os.sep))
        if depth > 2:
            dirs[:] = []
            continue
        if "SKILL.md" in files:
            # Determine category based on the relative path
            parts = rel.split(os.sep)
            category = parts[0] if len(parts) > 1 else "uncategorized"
            meta = _parse_skill_md(os.path.join(root, "SKILL.md"), category=category)
            if meta:
                meta["category"] = CATEGORY_MAP.get(category, category)
                meta["path"] = rel
                meta["installed"] = True
                skills.append(meta)
    return skills


@router.get("/api/skills")
def list_skills(offline_only: bool = True):
    """List installed skills.

    By default (``offline_only=true``) only skills that do not require external
    network access are returned. This is suitable for intranet deployments.
    Set ``offline_only=false`` to include all installed skills.
    """
    skills = _scan_installed()
    if offline_only:
        skills = [s for s in skills if s.get("offline")]
    return {"skills": skills, "total": len(skills)}


@router.get("/api/skills/{category}/{name}")
def get_skill_detail(category: str, name: str = ""):
    """Return full metadata plus the SKILL.md body for a single installed skill.

    ``name`` may be empty when the skill lives directly under ``category``
    (depth-1 layout). The body is the raw markdown after the YAML frontmatter.
    """
    base = os.path.normpath(SKILLS_DIR)
    if name:
        target = os.path.normpath(os.path.join(SKILLS_DIR, category, name))
    else:
        target = os.path.normpath(os.path.join(SKILLS_DIR, category))
    # Guard against path traversal.
    if not (target == base or target.startswith(base + os.sep)):
        raise HTTPException(status_code=400, detail="非法路径")
    skill_md = os.path.join(target, "SKILL.md")
    if not os.path.isfile(skill_md):
        raise HTTPException(status_code=404, detail="技能不存在")

    meta = _parse_skill_md(skill_md, category=category) or {}
    try:
        with open(skill_md, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception:
        raise HTTPException(status_code=500, detail="读取技能文件失败")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.DOTALL)
    body = m.group(2) if m else raw
    meta["content"] = body

    # Chinese text is sourced from the SKILL.md frontmatter (description_zh /
    # zh_summary) written at build time — no runtime LLM call. As a fallback we
    # also surface any previously cached full-body translation.
    meta["description_zh"] = meta.get("description_zh") or ""
    meta["zh_summary"] = meta.get("zh_summary") or ""
    cache = _load_zh_cache(target)
    if cache.get("content_zh"):
        meta["content_zh"] = cache.get("content_zh")

    return meta


@router.get("/api/skills/market")
def skills_market():
    """Return the bundled manifest as a 'market' catalog."""
    market = []
    if os.path.exists(MANIFEST):
        with open(MANIFEST, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or ":" not in line:
                    continue
                name, h = line.split(":", 1)
                market.append({"name": name, "hash": h})
    installed = {s["name"] for s in _scan_installed()}
    for m in market:
        m["installed"] = m["name"] in installed
    return {"market": market, "total": len(market)}


class SkillUploadMeta(BaseModel):
    category: str = "custom"
    name: Optional[str] = None


@router.post("/api/skills/upload")
async def upload_skill(
    file: UploadFile = File(...),
    category: str = "custom",
):
    """Upload a skill as a .zip or .md file and install it under SKILLS_DIR/<category>/."""
    filename = file.filename or "skill.zip"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".zip", ".md", ".txt"):
        raise HTTPException(status_code=400, detail="仅支持 .zip / .md 文件")

    import tempfile

    os.makedirs(SKILLS_DIR, exist_ok=True)
    tmp_dir = tempfile.mkdtemp()
    try:
        tmp_path = os.path.join(tmp_dir, filename)
        with open(tmp_path, "wb") as out:
            content = await file.read()
            out.write(content)

        target_dir = os.path.join(SKILLS_DIR, category)
        os.makedirs(target_dir, exist_ok=True)

        if ext == ".zip":
            import zipfile

            with zipfile.ZipFile(tmp_path, "r") as zf:
                zf.extractall(target_dir)
            # Try to detect the skill folder name
            extracted = [
                d for d in os.listdir(target_dir)
                if os.path.isdir(os.path.join(target_dir, d))
            ]
            skill_name = extracted[0] if extracted else category
        else:
            # Single .md file → treat as SKILL.md inside a folder named by first line or filename
            skill_name = os.path.splitext(filename)[0]
            skill_dir = os.path.join(target_dir, skill_name)
            os.makedirs(skill_dir, exist_ok=True)
            shutil.move(tmp_path, os.path.join(skill_dir, "SKILL.md"))

        return {"ok": True, "name": skill_name, "path": f"{category}/{skill_name}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"上传失败: {e}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _delete_skill_dir(category: str, name: str = ""):
    """Remove a skill directory under ``$HERMES_HOME/skills``.

    Supports two directory layouts:
    - ``{SKILLS_DIR}/{category}/{name}``  (nested skill)
    - ``{SKILLS_DIR}/{category}``         (category is the skill folder itself)
    """
    nested = os.path.join(SKILLS_DIR, category, name)
    flat = os.path.join(SKILLS_DIR, category)
    # Prefer the nested path when it exists and ``name`` is non-empty.
    target = nested if name and os.path.isdir(nested) else flat
    if not os.path.isdir(target):
        raise HTTPException(status_code=404, detail="技能不存在")
    try:
        shutil.rmtree(target)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除技能目录失败: {e}")
    if os.path.isdir(target):
        raise HTTPException(status_code=500, detail="删除后目录仍然存在，可能是权限问题")
    return {"ok": True}


@router.delete("/api/skills/{category}/{name}")
def delete_skill(category: str, name: str):
    return _delete_skill_dir(category, name)


@router.delete("/api/skills/{category}")
def delete_skill_flat(category: str):
    # Handles skills whose folder is directly under ``skills/`` and whose
    # ``path`` therefore has no ``name`` segment (e.g. ``dogfood``).
    return _delete_skill_dir(category, "")
