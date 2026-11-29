import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg import OperationalError

from babysense.config import Settings
from babysense.db.repository import (
    bridge_status,
    initialize_database,
    latest_reading,
    readings_between,
)


SETTINGS = Settings.from_env()
PACKAGE_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Jinja2Templates(directory=str(PACKAGE_ROOT / "web/templates"))

app = FastAPI(title="BabySense", version="0.1.0")
app.mount(
    "/static",
    StaticFiles(directory=str(PACKAGE_ROOT / "web/static")),
    name="static",
)


@asynccontextmanager
async def lifespan(application: FastAPI):
    if SETTINGS.database_url:
        await initialize_database(SETTINGS.database_url)
    yield


app.router.lifespan_context = lifespan


def serialize_reading(reading: dict | None) -> dict | None:
    if reading is None:
        return None
    serialized = dict(reading)
    for key, value in serialized.items():
        if isinstance(value, datetime):
            serialized[key] = value.isoformat()
    return serialized


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    host = request.url.hostname
    return TEMPLATES.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "hls_url": f"http://{host}:8888/camera/index.m3u8",
            "webrtc_url": f"http://{host}:8889/camera",
            "camera_configured": bool(SETTINGS.tapo_rtsp_url),
        },
    )


@app.get("/api/health")
async def health() -> dict:
    if not SETTINGS.database_url:
        return {"status": "degraded", "database": "not_configured"}
    try:
        await latest_reading(SETTINGS.database_url)
        return {"status": "ok", "database": "connected"}
    except OperationalError as error:
        return {"status": "degraded", "database": "unavailable", "error": str(error)}


@app.get("/api/status")
async def status() -> dict:
    if not SETTINGS.database_url:
        return {"configured": False, "ble_connected": False}
    try:
        value = await bridge_status(SETTINGS.database_url)
        return serialize_reading(value) or {
            "ble_connected": False,
            "last_successful_read": None,
            "last_error": None,
            "updated_at": None,
        }
    except OperationalError as error:
        return {"ble_connected": False, "database_error": str(error)}


@app.get("/api/readings/latest")
async def latest() -> dict:
    if not SETTINGS.database_url:
        return {}
    return serialize_reading(await latest_reading(SETTINGS.database_url)) or {}


@app.get("/api/readings")
async def readings(
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=5000, ge=1, le=50000),
) -> dict:
    if not SETTINGS.database_url:
        return {"items": [], "count": 0}
    end = end or datetime.now(timezone.utc)
    start = start or end - timedelta(hours=1)
    items = await readings_between(
        SETTINGS.database_url,
        start,
        end,
        limit,
    )
    return {"items": [serialize_reading(item) for item in items], "count": len(items)}


@app.get("/api/events")
async def events() -> StreamingResponse:
    async def stream():
        while True:
            try:
                reading = await latest_reading(SETTINGS.database_url)
                status_value = await bridge_status(SETTINGS.database_url)
                payload = {
                    "reading": serialize_reading(reading),
                    "status": serialize_reading(status_value),
                }
                yield f"data: {json.dumps(payload)}\n\n"
            except (OperationalError, OSError):
                yield 'data: {"reading":null,"status":{"database_error":"unavailable"}}\n\n'
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.websocket("/api/live")
async def live(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            reading = await latest_reading(SETTINGS.database_url)
            status_value = await bridge_status(SETTINGS.database_url)
            await websocket.send_json(
                {
                    "reading": serialize_reading(reading),
                    "status": serialize_reading(status_value),
                }
            )
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        return
