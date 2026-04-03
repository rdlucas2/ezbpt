from __future__ import annotations

import httpx
import asyncio
import io, os, tarfile, zipfile, shutil, subprocess, tempfile
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Literal, Union

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field
import yaml
import copier

# -----------------
# GitHub OAuth2
# -----------------

GITHUB_CLIENT_ID = os.environ.get("GITHUB_CLIENT_ID", "")
GITHUB_CLIENT_SECRET = os.environ.get("GITHUB_CLIENT_SECRET", "")
GITHUB_REDIRECT_URI = os.environ.get("GITHUB_REDIRECT_URI", "")


class GithubExchangeIn(BaseModel):
    code: str
    code_verifier: Optional[str] = None
    redirect_uri: Optional[str] = None


class GithubExchangeOut(BaseModel):
    access_token: str
    token_type: str
    scope: str
    user: Dict[str, Any]


# -----------------
# GitHub Publish
# -----------------

DEFAULT_GIT_USER = os.environ.get("DEFAULT_GIT_USER", "Boilerplate Bot")
DEFAULT_GIT_EMAIL = os.environ.get("DEFAULT_GIT_EMAIL", "noreply@boilerplate.local")

MAX_ZIP_SIZE = 50 * 1024 * 1024  # 50 MB
MAX_FILES = 10000


class PublishGeneratePayload(BaseModel):
    template: str
    answers: Dict[str, Any] = Field(default_factory=dict)
    project_dir_name: Optional[str] = None
    defaults: bool = True
    trust_template: bool = True  # you can force False if you like


class PublishRequest(BaseModel):
    repo_name: str = Field(..., description="Target repository name")
    description: Optional[str] = None
    private: bool = True
    owner: Optional[str] = Field(
        None, description="Org or user login; if omitted, use authenticated user"
    )
    default_branch: str = "main"
    add_actions: bool = True
    # One of:
    generate: Optional[PublishGeneratePayload] = (
        None  # server will generate then publish
    )
    # OR provide a ZIP via multipart; see endpoint below


class PublishResponse(BaseModel):
    html_url: str
    clone_url: str
    pushed_ref: str


def _safe_extract_zip(zip_bytes: bytes, dest: Path):
    if len(zip_bytes) > MAX_ZIP_SIZE:
        raise HTTPException(400, "Archive too large")
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        if len(names) > MAX_FILES:
            raise HTTPException(400, "Too many files in archive")
        for n in names:
            p = Path(n)
            if p.is_absolute() or any(part == ".." for part in p.parts):
                raise HTTPException(400, "Unsafe path in archive")
        zf.extractall(dest)


def _git(cmd: list[str], cwd: Path):
    try:
        subprocess.run(
            cmd,
            cwd=str(cwd),
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as e:
        raise HTTPException(
            400, f"git error: {' '.join(cmd)}\n{e.stderr.decode('utf-8', 'ignore')}"
        )


async def _github_create_repo(
    token: str,
    repo_name: str,
    private: bool,
    description: Optional[str],
    owner: Optional[str],
) -> dict:
    # POST /user/repos or /orgs/{org}/repos
    url = (
        f"https://api.github.com/user/repos"
        if not owner
        else f"https://api.github.com/orgs/{owner}/repos"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {"name": repo_name, "private": private, "description": description or ""}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise HTTPException(400, f"GitHub repo create failed: {resp.text}")
        return resp.json()


def _initial_commit_and_push(
    repo_dir: Path, token: str, repo_full_name: str, branch: str, user: str, email: str
):
    # init repo, add, commit, add remote, push
    _git(["git", "init"], repo_dir)
    _git(["git", "config", "user.name", user], repo_dir)
    _git(["git", "config", "user.email", email], repo_dir)
    _git(["git", "add", "."], repo_dir)
    _git(["git", "branch", "-M", branch], repo_dir)
    # commit can fail if nothing to commit; tolerate
    try:
        _git(["git", "commit", "-m", "chore: initial commit"], repo_dir)
    except HTTPException:
        pass
    remote_url = f"https://x-access-token:{token}@github.com/{repo_full_name}.git"
    _git(["git", "remote", "add", "origin", remote_url], repo_dir)
    _git(["git", "push", "-u", "origin", branch], repo_dir)


# -----------------
# Settings
# -----------------

TEMPLATE_ROOT = Path(
    os.environ.get("TEMPLATE_ROOT", Path(__file__).parent / "templates")
).resolve()
ALLOWED_TEMPLATES_CACHE: Optional[List[str]] = None


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child_resolved = child.resolve()
        parent_resolved = parent.resolve()
        return (
            parent_resolved == child_resolved
            or parent_resolved in child_resolved.parents
        )
    except FileNotFoundError:
        # If path doesn't exist yet, resolve() may still work; keep conservative
        return False


def _list_templates() -> List[str]:
    global ALLOWED_TEMPLATES_CACHE
    if ALLOWED_TEMPLATES_CACHE is not None:
        return ALLOWED_TEMPLATES_CACHE
    if not TEMPLATE_ROOT.exists():
        return []
    names: List[str] = []
    for entry in TEMPLATE_ROOT.iterdir():
        if entry.is_dir() and (entry / "copier.yml").exists():
            names.append(entry.name)
    ALLOWED_TEMPLATES_CACHE = sorted(names)
    return ALLOWED_TEMPLATES_CACHE


# -----------------
# Pydantic models
# -----------------


class GenerateRequest(BaseModel):
    template: str = Field(
        ...,
        description="Template folder name under TEMPLATE_ROOT (e.g., 'python_click')",
    )
    answers: Dict[str, Any] = Field(
        default_factory=dict, description="Key/value answers for copier.yml questions"
    )
    project_dir_name: Optional[str] = Field(
        default=None,
        description="Optional directory name for the generated project inside the ZIP; defaults to template name",
    )
    defaults: bool = Field(
        default=True,
        description="If true, accept template defaults for unspecified answers (non-interactive)",
    )
    trust_template: bool = Field(
        default=True,
        description="Run Copier in trusted/unsafe mode to allow template tasks/migrations",
    )


class TemplateQuestion(BaseModel):
    key: str
    type: str
    help: Optional[str] = None
    default: Any = None
    choices: Optional[Dict[str, Any]] = None


# -----------------
# App setup
# -----------------

app = FastAPI(title="Copier Template Generator", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -----------------
# Helpers
# -----------------


def _get_template_dir(name: str) -> Path:
    candidate = (TEMPLATE_ROOT / name).resolve()
    if not _is_subpath(candidate, TEMPLATE_ROOT):
        raise HTTPException(status_code=400, detail="Invalid template path")
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"Template not found: {name}")
    if (
        not (candidate / "copier.yml").exists()
        and not (candidate / "copier.yaml").exists()
    ):
        raise HTTPException(
            status_code=404, detail=f"copier.yml[a] not found in template: {name}"
        )
    return candidate


def _read_copier_questions(template_dir: Path) -> List[TemplateQuestion]:
    # Support copier.yml or copier.yaml
    cfg_path = template_dir / "copier.yml"
    if not cfg_path.exists():
        cfg_path = template_dir / "copier.yaml"
    if not cfg_path.exists():
        raise HTTPException(status_code=404, detail="copier.yml[a] not found")

    try:
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Failed to parse {cfg_path.name}: {exc}"
        )

    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        # Defensive: top-level must be a mapping
        raise HTTPException(
            status_code=400,
            detail=f"{cfg_path.name} must be a YAML mapping at the top level",
        )

    # Some templates nest questions under a 'questions' key
    data = raw.get("questions") if isinstance(raw.get("questions"), dict) else raw

    # Reserved copier keys we should ignore at top level
    reserved_keys = {
        "questions",
        "_min_copier_version",
        "_tasks",
        "_exclude",
        "_migrations",
        "_answers_file",
        "_skip_if_exists",
        "_envops",
        "_message_after_copy",
        "_secret_questions",
        "_subdirectory",
    }

    questions: List[TemplateQuestion] = []
    for key, val in data.items():
        # Skip reserved or private keys
        print(key)
        print(val)
        if isinstance(key, str) and (key.startswith("_") or key in reserved_keys):
            continue

        if isinstance(val, dict):
            # Full form
            qtype = str(val.get("type", "str"))
            choices = val.get("choices")
            default = val.get("default")
            help_text = val.get("help") or val.get("description")

            # Normalize choices: allow list or dict
            if isinstance(choices, list):
                # e.g. ["a", "b"] -> {"a": "a", "b": "b"}
                choices = {str(c): c for c in choices}
            elif not isinstance(choices, dict):
                choices = None

            questions.append(
                TemplateQuestion(key=key, type=qtype, help=help_text, default=default, choices=choices)  # type: ignore[arg-type]
            )
        else:
            # Short form: scalar default → infer type
            default = val
            if isinstance(default, bool):
                qtype = "bool"
            elif isinstance(default, int):
                qtype = "int"
            else:
                qtype = "str"
            questions.append(
                TemplateQuestion(
                    key=key, type=qtype, help=None, default=default, choices=None
                )
            )

    return questions


def _remove_workflows(repo_dir: Path):
    wf_dir = repo_dir / ".github" / "workflows"
    if wf_dir.exists():
        shutil.rmtree(wf_dir)
        # Clean up .github dir if now empty
        github_dir = repo_dir / ".github"
        if github_dir.exists() and not any(github_dir.iterdir()):
            github_dir.rmdir()


# -----------------
# Routes
# -----------------


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/templates", response_model=List[str])
def list_templates():
    return _list_templates()


@app.get("/templates/{name}/questions", response_model=List[TemplateQuestion])
def get_template_questions(name: str):
    tdir = _get_template_dir(name)
    return _read_copier_questions(tdir)


@app.post("/generate")
def generate(req: GenerateRequest):
    template_dir = _get_template_dir(req.template)

    # Create a temp workspace, run Copier, zip results, stream back
    with tempfile.TemporaryDirectory(prefix="copier_gen_") as tmpdir:
        dst_root = Path(tmpdir) / (req.project_dir_name or req.template)
        dst_root.parent.mkdir(parents=True, exist_ok=True)

        try:
            copier.run_copy(
                src_path=str(template_dir),
                dst_path=str(dst_root),
                data=req.answers,
                defaults=req.defaults,
                unsafe=req.trust_template,
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Generation failed: {exc}")

        # Create ZIP archive in-memory
        archive_base = Path(tmpdir) / (req.project_dir_name or req.template)
        zip_path = shutil.make_archive(str(archive_base), "zip", root_dir=dst_root)
        zip_bytes = Path(zip_path).read_bytes()
        filename = f"{(req.project_dir_name or req.template)}.zip"
        return StreamingResponse(
            io.BytesIO(zip_bytes),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


@app.post("/auth/github/exchange", response_model=GithubExchangeOut)
async def github_exchange(payload: GithubExchangeIn):
    if not GITHUB_CLIENT_ID or not GITHUB_CLIENT_SECRET:
        raise HTTPException(
            status_code=500, detail="GitHub OAuth not configured on server"
        )

    token_url = "https://github.com/login/oauth/access_token"
    data = {
        "client_id": GITHUB_CLIENT_ID,
        "client_secret": GITHUB_CLIENT_SECRET,
        "code": payload.code,
    }
    if payload.code_verifier:
        data["code_verifier"] = payload.code_verifier
    if payload.redirect_uri or GITHUB_REDIRECT_URI:
        data["redirect_uri"] = payload.redirect_uri or GITHUB_REDIRECT_URI

    headers = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        tresp = await client.post(token_url, data=data, headers=headers)
        if tresp.status_code >= 400:
            raise HTTPException(
                status_code=400, detail=f"Token exchange failed: {tresp.text}"
            )
        tjson = tresp.json()
        access_token = tjson.get("access_token")
        token_type = tjson.get("token_type", "bearer")
        scope = tjson.get("scope", "")
        if not access_token:
            raise HTTPException(
                status_code=400, detail=f"No access token in response: {tjson}"
            )

        uresp = await client.get(
            "https://api.github.com/user",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if uresp.status_code >= 400:
            raise HTTPException(
                status_code=400, detail=f"User fetch failed: {uresp.text}"
            )
        user = uresp.json()

    return GithubExchangeOut(
        access_token=access_token, token_type=token_type, scope=scope, user=user
    )


@app.post("/publish", response_model=PublishResponse)
async def publish_from_zip(
    repo_name: str = Form(...),
    private: bool = Form(True),
    description: Optional[str] = Form(None),
    owner: Optional[str] = Form(None),
    default_branch: str = Form("main"),
    add_actions: bool = Form(True),
    zip_file: UploadFile = File(...),
    x_github_token: Optional[str] = Header(None, alias="X-GitHub-Token"),
):
    print(x_github_token)
    if not x_github_token:
        raise HTTPException(401, "Missing X-GitHub-Token header")
    blob = await zip_file.read()
    with tempfile.TemporaryDirectory(prefix="publish_") as tmp:
        work = Path(tmp, "repo")
        _safe_extract_zip(blob, work)

        if not add_actions:
            _remove_workflows(work)

        repo_info = await _github_create_repo(
            x_github_token, repo_name, private, description, owner
        )
        await asyncio.sleep(2)  # wait for GitHub to register the new repo
        _initial_commit_and_push(
            work,
            x_github_token,
            repo_info["full_name"],
            default_branch,
            DEFAULT_GIT_USER,
            DEFAULT_GIT_EMAIL,
        )
        return PublishResponse(
            html_url=repo_info["html_url"],
            clone_url=repo_info["clone_url"],
            pushed_ref=f"refs/heads/{default_branch}",
        )


@app.post("/publish/generate", response_model=PublishResponse)
async def publish_from_generate(
    req: PublishRequest,
    x_github_token: Optional[str] = Header(None, convert_underscores=False, alias="X-GitHub-Token"),
):
    if not x_github_token:
        raise HTTPException(401, "Missing X-GitHub-Token header")
    if not req.generate:
        raise HTTPException(400, "Missing 'generate' payload")

    # Reuse your existing copier generation logic (unsafe=False if you want)
    with tempfile.TemporaryDirectory(prefix="publish_gen_") as tmp:
        gen_dst = Path(tmp, req.generate.project_dir_name or req.repo_name)
        gen_dst.parent.mkdir(parents=True, exist_ok=True)

        try:
            copier.run_copy(
                src_path=str(_get_template_dir(req.generate.template)),
                dst_path=str(gen_dst),
                data=req.generate.answers,
                defaults=req.generate.defaults,
                unsafe=req.generate.trust_template,
                overwrite=True,
                force=True,
            )
        except Exception as exc:
            raise HTTPException(400, f"Generation failed: {exc}")

        if not req.add_actions:
            _remove_workflows(gen_dst)

        # Create GitHub repo
        repo_info = await _github_create_repo(
            x_github_token, req.repo_name, req.private, req.description, req.owner
        )
        repo_full_name = repo_info["full_name"]

        await asyncio.sleep(2)  # wait for GitHub to register the new repo
        _initial_commit_and_push(
            gen_dst,
            x_github_token,
            repo_full_name,
            req.default_branch,
            DEFAULT_GIT_USER,
            DEFAULT_GIT_EMAIL,
        )

        return PublishResponse(
            html_url=repo_info["html_url"],
            clone_url=repo_info["clone_url"],
            pushed_ref=f"refs/heads/{req.default_branch}",
        )


@app.get("/github/orgs")
async def list_github_orgs(
    x_github_token: str | None = Header(None, convert_underscores=False, alias="X-GitHub-Token")
):
    
    if not x_github_token:
        raise HTTPException(401, "Missing X-GitHub-Token header")
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {x_github_token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get("https://api.github.com/user/orgs", headers=headers)
        if resp.status_code >= 400:
            raise HTTPException(resp.status_code, resp.text)
        # return minimal fields we care about
        orgs = [
            {"login": o["login"], "avatar_url": o.get("avatar_url")}
            for o in resp.json()
        ]
        return orgs
