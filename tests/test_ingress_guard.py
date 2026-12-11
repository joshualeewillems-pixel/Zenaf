"""Ingress boundary guard tests (founder determinations 2026-12-10 §II).

The mechanisms under test live in api/ingress.py:

- the multipart spool bound (a future Starlette that removes or
  renames MultiPartParser.spool_max_size must fail HERE, loudly,
  rather than silently unbounding ingress);
- the pre-parse Content-Length refusal for the ISP PDF route
  (413 before the application — and therefore the parser — runs);
- the in-memory-upload concurrency bound (refusal at saturation,
  never an unbounded queue);
- the governed presence-ingest temp directory (0700, dedicated)
  and its startup sweep (crash recovery for the named staging
  file).

Transport: the middleware and routers are driven through their
ASGI interface directly (the test_archetype_status_routes.py
pattern) — no socket, no httpx dependency. ALL material is
synthetic.
"""

from __future__ import annotations

import asyncio
import stat
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from starlette.formparsers import MultiPartParser

from api import ingress
from api.ingress import (
    PDF_CONTENT_LENGTH_LIMIT,
    SPOOL_MAX_SIZE,
    UploadSizeLimitMiddleware,
    apply_multipart_spool_bound,
    ensure_ingest_temp_dir,
    sweep_ingest_temp_dir,
)
from local_ai.isp_docgen.service import MAX_PDF_BYTES


@pytest.fixture(autouse=True)
def _restore_spool():
    original = MultiPartParser.spool_max_size
    yield
    MultiPartParser.spool_max_size = original
    ingress._UPLOAD_GATE.in_use = 0


# --- ASGI driver ------------------------------------------------------


def _call(app, method: str, path: str, body: bytes = b"", headers=()):
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    messages: list[dict] = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    payload = b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    )
    return status, payload


def _multipart(file_field: str, filename: str, data: bytes,
               fields: dict | None = None,
               boundary: str = "ingress-test-boundary"):
    parts = []
    for name, value in (fields or {}).items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode()
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; '
        f'filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n".encode()
        + data + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    return body, f"multipart/form-data; boundary={boundary}"


# --- 1. The spool bound -----------------------------------------------


def test_spool_attribute_exists_and_bound_applies():
    """The guard: if a future Starlette removes/renames the class
    attribute, this test — not a silent production regression —
    is what fails."""
    assert hasattr(MultiPartParser, "spool_max_size")
    assert apply_multipart_spool_bound() == SPOOL_MAX_SIZE
    assert MultiPartParser.spool_max_size == SPOOL_MAX_SIZE


def test_spool_bound_covers_the_pdf_cap():
    """The threshold must exceed the largest upload the application
    accepts in memory, or accepted uploads would still touch disk."""
    assert SPOOL_MAX_SIZE > MAX_PDF_BYTES


# --- 2. Pre-parse size enforcement ------------------------------------


class _RecordingApp:
    def __init__(self):
        self.called = False

    async def __call__(self, scope, receive, send):
        self.called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


_PDF_PATH_EXAMPLE = "/isp-docgen/projects/proj-1/inputs/pdf"


def test_middleware_refuses_oversize_pdf_before_the_app():
    inner = _RecordingApp()
    app = UploadSizeLimitMiddleware(inner)
    status, payload = _call(
        app, "POST", _PDF_PATH_EXAMPLE,
        headers=[("content-length", str(PDF_CONTENT_LENGTH_LIMIT + 1))],
    )
    assert status == 413
    assert b"25 MB cap" in payload
    assert inner.called is False  # refused before the app/parser ran


def test_middleware_passes_in_limit_and_unregistered_requests():
    inner = _RecordingApp()
    app = UploadSizeLimitMiddleware(inner)
    # At the limit: passes.
    status, _ = _call(
        app, "POST", _PDF_PATH_EXAMPLE,
        headers=[("content-length", str(PDF_CONTENT_LENGTH_LIMIT))],
    )
    assert status == 200 and inner.called is True
    # Unregistered path with a huge declared length: passes (the
    # ingest route's own enforcement governs its 200 MB cap).
    inner.called = False
    status, _ = _call(
        app, "POST", "/ingest/upload",
        headers=[("content-length", str(PDF_CONTENT_LENGTH_LIMIT + 10**9))],
    )
    assert status == 200 and inner.called is True
    # No Content-Length (chunked): passes; service caps remain.
    inner.called = False
    status, _ = _call(app, "POST", _PDF_PATH_EXAMPLE)
    assert status == 200 and inner.called is True
    # Non-POST to the registered path: passes.
    inner.called = False
    status, _ = _call(
        app, "GET", _PDF_PATH_EXAMPLE,
        headers=[("content-length", str(PDF_CONTENT_LENGTH_LIMIT + 1))],
    )
    assert status == 200 and inner.called is True


# --- 3. Concurrency bound ----------------------------------------------


def test_gate_refuses_at_saturation_before_the_app_and_recovers():
    inner = _RecordingApp()
    app = UploadSizeLimitMiddleware(inner)
    gate = ingress._UPLOAD_GATE
    bound = ingress._upload_concurrency()
    for _ in range(bound):
        assert gate.try_acquire() is True
    assert gate.try_acquire() is False
    # Saturated: a registered POST is refused 503 and the
    # application (and therefore the parser) never runs.
    status, payload = _call(app, "POST", _PDF_PATH_EXAMPLE)
    assert status == 503
    assert b"Too many uploads" in payload
    assert inner.called is False
    # Saturation also refuses the transcribe path (gated, though
    # it carries no size limit).
    status, _ = _call(app, "POST", "/api/transcribe")
    assert status == 503
    assert inner.called is False
    # Unregistered paths are NOT gated.
    status, _ = _call(app, "POST", "/some/other/route")
    assert status == 200 and inner.called is True
    # After a release the gate admits again.
    gate.release()
    inner.called = False
    status, _ = _call(app, "POST", _PDF_PATH_EXAMPLE)
    assert status == 200 and inner.called is True
    # The completed request released its slot on the way out.
    assert gate.in_use == bound - 1


def test_gate_releases_after_the_request_completes():
    inner = _RecordingApp()
    app = UploadSizeLimitMiddleware(inner)
    status, _ = _call(app, "POST", _PDF_PATH_EXAMPLE)
    assert status == 200
    assert ingress._UPLOAD_GATE.in_use == 0


def test_transcribe_path_has_no_size_limit():
    """No Content-Length, however large, 413s the transcribe
    path: no limit is established for it and none is invented."""
    inner = _RecordingApp()
    app = UploadSizeLimitMiddleware(inner)
    status, _ = _call(
        app, "POST", "/api/transcribe",
        headers=[("content-length", str(PDF_CONTENT_LENGTH_LIMIT + 10**9))],
    )
    assert status == 200 and inner.called is True


def test_upload_concurrency_default_is_bounded_and_sane():
    n = ingress._upload_concurrency()
    assert 1 <= n <= 8  # a small bound, per the memory arithmetic


# --- 4. Governed ingest temp storage ------------------------------------


@pytest.fixture()
def _tmp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    return tmp_path


def test_ingest_temp_dir_is_dedicated_and_0700(_tmp_root):
    directory = ensure_ingest_temp_dir()
    assert directory == _tmp_root / ingress.INGEST_TEMP_DIR_NAME
    assert directory.is_dir()
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700


def test_sweep_removes_orphans_and_only_from_the_dedicated_dir(_tmp_root):
    directory = ensure_ingest_temp_dir()
    orphan = directory / "tmpab12cd.json"
    orphan.write_bytes(b"synthetic orphan")
    outside = _tmp_root / "not-ours.txt"
    outside.write_bytes(b"leave me")
    assert sweep_ingest_temp_dir() == 1
    assert list(directory.iterdir()) == []
    assert outside.exists()  # the sweep never reaches outside its dir


def test_sweep_on_missing_dir_is_zero(_tmp_root):
    assert sweep_ingest_temp_dir() == 0


# --- Route integration: ingest staging lives in the governed dir -------


def test_ingest_route_stages_in_governed_dir_and_unlinks(_tmp_root, monkeypatch):
    from api.routes import ingest_routes
    from api.routes.identity_routes import require_installation_owner
    from local_ai.presence_ingest.schema import ImportSession

    observed: dict = {}

    class _FakeService:
        def start_import(self, path, filename):
            observed["path"] = Path(path)
            observed["existed_during_import"] = Path(path).exists()
            return ImportSession(
                session_id="synthetic", source="test", file_name=filename)

    monkeypatch.setattr(ingest_routes, "_service", lambda: _FakeService())

    app = FastAPI()
    app.include_router(ingest_routes.router)
    app.dependency_overrides[require_installation_owner] = lambda: {"id": "owner"}

    body, content_type = _multipart(
        "file", "export.json", b'{"synthetic": true}')
    status, _payload = _call(
        app, "POST", "/ingest/upload", body=body,
        headers=[("content-type", content_type),
                 ("content-length", str(len(body)))],
    )
    assert status == 200
    assert observed["existed_during_import"] is True
    # Staged inside the governed directory — not the shared temp root.
    assert observed["path"].parent == ensure_ingest_temp_dir()
    # The finally unlink ran: nothing remains after completion.
    assert list(ensure_ingest_temp_dir().iterdir()) == []


def test_pdf_route_round_trip_small_upload(monkeypatch):
    """The real PDF route, with the service stubbed: a small upload
    completes end to end; nothing about the route's own behaviour
    changes."""
    from api.routes import isp_docgen_routes
    from api.routes.auth_routes import get_current_user

    captured: dict = {}

    class _FakeSvc:
        def add_input_pdf(self, user_id, project_id, **kwargs):
            captured.update(kwargs)
            captured["user_id"] = user_id
            return {"id": "input-1", "status": "washed"}

    monkeypatch.setattr(isp_docgen_routes, "_svc", lambda: _FakeSvc())

    app = FastAPI()
    app.include_router(isp_docgen_routes.router)
    app.dependency_overrides[get_current_user] = lambda: {"id": "founder-1"}

    body, content_type = _multipart(
        "file", "doc.pdf", b"%PDF-1.4 synthetic",
        fields={"input_type": "isp"})
    status, _payload = _call(
        app, "POST", "/isp-docgen/projects/p1/inputs/pdf", body=body,
        headers=[("content-type", content_type),
                 ("content-length", str(len(body)))],
    )
    assert status == 201
    assert captured["data"] == b"%PDF-1.4 synthetic"
    assert captured["user_id"] == "founder-1"
