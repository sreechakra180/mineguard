"""
MineGuard Mobile — Backend Entry Point
FastAPI server: WebSocket gateway + REST API + Dashboard serving
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from database.db import init_db
from gateway.ws_server import router as ws_router
from api.routes import router as api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("mineguard")

DASHBOARD_DIR = Path(__file__).parent.parent / "dashboard"


from gateway.node_simulator import run_telemetry_simulator

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("\U0001f680 MineGuard backend starting up...")
    await init_db()
    logger.info("\u2705 Database initialized")
    # Simulator is DISABLED — dashboard only shows real connected devices.
    # To re-enable for demos: uncomment the two lines below.
    # sim_task = asyncio.create_task(run_telemetry_simulator())
    yield
    # if sim_task: sim_task.cancel()
    logger.info("\U0001f6d1 MineGuard backend shutting down...")


app = FastAPI(
    title="MineGuard Mobile API",
    description="Distributed Ground Deformation Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.responses import FileResponse

# WebSocket endpoints (phone nodes + dashboard)
app.include_router(ws_router)

# REST API endpoints
app.include_router(api_router, prefix="/api")

# Convenience HTML Page Routes
@app.get("/")
@app.get("/dashboard")
@app.get("/dashboard.html")
async def get_dashboard():
    return FileResponse(DASHBOARD_DIR / "dashboard.html")

@app.get("/hero")
@app.get("/hero.html")
async def get_hero():
    return FileResponse(DASHBOARD_DIR / "hero.html")

@app.get("/mobile")
@app.get("/mobile.html")
async def get_mobile():
    return FileResponse(DASHBOARD_DIR / "mobile.html")

# Serve dashboard as static files
if DASHBOARD_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DASHBOARD_DIR), html=True), name="dashboard")


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info",
    )
