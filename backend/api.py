"""Admin API (FastAPI) for private features: website management, imports, forensic investigations,
outreach approval, pipeline runs and audit logs.

Security: PBKDF2 password hash (ADMIN_PASSWORD_HASH), HMAC-signed HttpOnly SameSite=Strict session
cookie (SESSION_SECRET), per-IP rate limiting (stricter on login), Origin check on state-changing
requests, upload size limits, strict input validation, audit log for every privileged action and
security headers. Bind to localhost or put behind TLS; it is not needed for the public dashboard.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .db import open_db
from .settings import load_settings, load_websites, save_websites, validate_domain, WebsiteConfig

PBKDF2_ITERATIONS = 100_000  # Cloudflare Workers' PBKDF2 maximum, so the same hash works there
COOKIE = "bis_session"
SESSION_TTL = 8 * 3600
MAX_UPLOAD = 50 * 1024 * 1024


# ---------------------------------------------------------------------------------- crypto
def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    if len(password) < 12:
        raise ValueError("use an admin password of at least 12 characters")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        plain = os.environ.get("ADMIN_PASSWORD")
        return bool(plain) and hmac.compare_digest(
            hashlib.sha256(password.encode()).digest(), hashlib.sha256(plain.encode()).digest()
        )
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, it, salt, want = stored.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), int(it))
            return hmac.compare_digest(dk, base64.b64decode(want))
        except (ValueError, TypeError):
            return False
    if stored.startswith("sha256:"):
        return hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(), stored[7:].lower())
    return False


def _secret() -> bytes:
    s = os.environ.get("SESSION_SECRET", "")
    if len(s) < 32:
        raise HTTPException(503, "SESSION_SECRET (>=32 chars) is not configured")
    return s.encode()


def make_session(now: int | None = None) -> str:
    now = now or int(time.time())
    payload = (
        base64.urlsafe_b64encode(json.dumps({"sub": "admin", "iat": now, "exp": now + SESSION_TTL}).encode())
        .decode()
        .rstrip("=")
    )
    sig = base64.urlsafe_b64encode(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{payload}.{sig}"


def check_session(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    payload, sig = token.rsplit(".", 1)
    want = base64.urlsafe_b64encode(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    if not hmac.compare_digest(sig, want):
        return False
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except ValueError:
        return False
    return data.get("sub") == "admin" and data.get("exp", 0) > time.time()


# ------------------------------------------------------------------------------- rate limits
class RateLimiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


limiter = RateLimiter()
app = FastAPI(title="Backlink Intelligence Agent - Admin API", version="0.1.0", docs_url=None, redoc_url=None)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    ip = _ip(request)
    if not limiter.allow(f"all:{ip}", 120, 60):
        return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        allowed = {o.strip() for o in os.environ.get("ADMIN_ALLOWED_ORIGINS", "").split(",") if o.strip()}
        host_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin and origin != host_origin and origin not in allowed:
            return JSONResponse({"detail": "cross-origin request rejected"}, status_code=403)
        length = int(request.headers.get("content-length") or 0)
        if length > MAX_UPLOAD + 1024 * 1024:
            return JSONResponse({"detail": "request too large"}, status_code=413)
    resp: Response = await call_next(request)
    resp.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        }
    )
    return resp


def get_db():
    settings = load_settings()
    db = open_db(settings, demo=os.environ.get("BIS_DEMO") == "1")
    db.sync_websites(load_websites())
    try:
        yield db
    finally:
        db.close()


def require_admin(request: Request) -> str:
    if not check_session(request.cookies.get(COOKIE)):
        raise HTTPException(401, "authentication required")
    return "admin"


# -------------------------------------------------------------------------------- schemas
class LoginBody(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class WebsiteBody(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    domain: str = Field(max_length=253)
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="general", pattern=r"^[a-z0-9_]{1,40}$")
    competitors: list[str] = Field(default_factory=list, max_length=20)
    keywords: list[str] = Field(default_factory=list, max_length=50)
    topics: list[str] = Field(default_factory=list, max_length=50)
    ymyl: bool = False

    @field_validator("domain")
    @classmethod
    def _domain(cls, v):
        return validate_domain(v)

    @field_validator("competitors")
    @classmethod
    def _comps(cls, v):
        return [validate_domain(c) for c in v]


class InvestigateBody(BaseModel):
    domain: str = Field(max_length=253)
    website_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    offline: bool = False

    @field_validator("domain")
    @classmethod
    def _domain(cls, v):
        return validate_domain(v)


# -------------------------------------------------------------------------------- routes
@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/login")
def login(body: LoginBody, request: Request, response: Response, db=Depends(get_db)):
    ip = _ip(request)
    if not limiter.allow(f"login:{ip}", 5, 900):
        db.audit("anonymous", "login.rate_limited", None, ip)
        raise HTTPException(429, "too many login attempts; try again later")
    if not verify_password(body.password, os.environ.get("ADMIN_PASSWORD_HASH")):
        db.audit("anonymous", "login.failed", None, ip)
        raise HTTPException(401, "invalid credentials")
    secure = request.url.scheme == "https" or os.environ.get("COOKIE_SECURE", "1") == "1"
    response.set_cookie(COOKIE, make_session(), max_age=SESSION_TTL, httponly=True, secure=secure, samesite="strict")
    db.audit("admin", "login.success", None, ip)
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/websites")
def list_websites(_=Depends(require_admin)):
    return [s.to_dict() for s in load_websites()]


@app.post("/api/websites")
def add_website(body: WebsiteBody, request: Request, actor=Depends(require_admin), db=Depends(get_db)):
    sites = load_websites()
    if any(s.id == body.id or s.domain == body.domain for s in sites):
        raise HTTPException(409, "website already exists")
    site = WebsiteConfig.from_dict({**body.model_dump(), "brand_terms": [body.name, body.domain]})
    save_websites(sites + [site])
    db.audit(actor, "website.add", site.to_dict(), _ip(request))
    return site.to_dict()


@app.delete("/api/websites/{site_id}")
def remove_website(site_id: str, request: Request, actor=Depends(require_admin), db=Depends(get_db)):
    sites = load_websites()
    keep = [s for s in sites if s.id != site_id]
    if len(keep) == len(sites):
        raise HTTPException(404, "not found")
    save_websites(keep)
    db.audit(actor, "website.remove", {"id": site_id}, _ip(request))
    return {"removed": site_id}


@app.post("/api/import/{kind}")
async def import_file(
    kind: str,
    request: Request,
    file: UploadFile = File(...),
    website: str | None = Form(None),
    vendor: str | None = Form(None),
    competitor: str | None = Form(None),
    domain: str | None = Form(None),
    as_of: str | None = Form(None),
    actor=Depends(require_admin),
    db=Depends(get_db),
):
    if kind not in ("gsc", "gsc-performance", "backlinks", "metrics", "urls"):
        raise HTTPException(400, "unknown import kind")
    if vendor and vendor not in ("ahrefs", "moz", "semrush"):
        raise HTTPException(400, "unknown vendor")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "file too large")
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise HTTPException(400, "binary files are not accepted")
    from .cli import build_parser

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "upload.csv"
        path.write_bytes(data)
        argv = ["import", kind, str(path)]
        for flag, val in (
            ("--website", website),
            ("--vendor", vendor),
            ("--competitor", competitor),
            ("--domain", domain),
            ("--as-of", as_of),
        ):
            if val:
                argv += [flag, val]
        if os.environ.get("BIS_DEMO") == "1":
            raise HTTPException(400, "imports are disabled in demo mode")
        args = build_parser().parse_args(argv)
        args.json, args.demo, args.verbose = True, False, False
        import contextlib
        import io

        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                args.func(args)
        except SystemExit as exc:
            raise HTTPException(400, str(exc)) from exc
    db.audit(actor, f"api.import.{kind}", {"filename": file.filename}, _ip(request))
    return json.loads(buf.getvalue())


@app.post("/api/forensics/investigate")
def forensics(body: InvestigateBody, request: Request, actor=Depends(require_admin), db=Depends(get_db)):
    from .export import export
    from .forensics.engine import investigate
    from .http import PoliteClient

    settings = load_settings()
    client = None if body.offline else PoliteClient(settings, db)
    try:
        inv = investigate(db, client, body.domain, website_id=body.website_id, enrich=not body.offline, settings=settings)
    finally:
        if client:
            client.close()
    export(db, settings)
    db.audit(actor, "forensics.investigate", {"domain": body.domain}, _ip(request))
    inv.pop("_flagged_domains", None)
    return inv


@app.get("/api/outreach")
def outreach_list(_=Depends(require_admin), db=Depends(get_db)):
    from .agents.outreach import to_json

    return to_json(db.q("SELECT * FROM outreach_drafts ORDER BY created_at DESC"))


@app.post("/api/outreach/{draft_id}/{action}")
def outreach_action(draft_id: str, action: str, request: Request, actor=Depends(require_admin), db=Depends(get_db)):
    from .agents.outreach import set_status

    status = {"approve": "approved", "reject": "rejected", "mark-sent": "sent_manually"}.get(action)
    if not status:
        raise HTTPException(400, "unknown action")
    try:
        ok = set_status(db, draft_id, status, actor)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not ok:
        raise HTTPException(404, "not found")
    return {"id": draft_id, "status": status, "note": "Nothing is sent automatically."}


_running = threading.Lock()


@app.post("/api/run/{kind}")
def run_pipeline(kind: str, background: BackgroundTasks, request: Request, actor=Depends(require_admin), db=Depends(get_db)):
    if kind not in ("daily", "weekly", "monthly"):
        raise HTTPException(400, "unknown pipeline")
    if _running.locked():
        raise HTTPException(409, "a pipeline is already running")

    def job():
        from .http import PoliteClient
        from .pipeline import run

        with _running:
            settings = load_settings()
            jdb = open_db(settings, demo=os.environ.get("BIS_DEMO") == "1")
            client = PoliteClient(settings, jdb)
            try:
                run(jdb, client, settings, kind)
            finally:
                client.close()
                jdb.close()

    background.add_task(job)
    db.audit(actor, f"pipeline.{kind}.start", None, _ip(request))
    return {"started": kind}


@app.get("/api/audit")
def audit(limit: int = 200, _=Depends(require_admin), db=Depends(get_db)):
    return [dict(r) for r in db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (max(1, min(limit, 1000)),))]
