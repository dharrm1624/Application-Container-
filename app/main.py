"""FastAPI Calculator API and Web UI service."""

from __future__ import annotations

import asyncio
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.evaluator import AngleMode, ExpressionEvaluationError, evaluate_expression

EXECUTION_TIMEOUT_SECONDS = 2.0
START_TIME = time.monotonic()
CONTAINER_ID = socket.gethostname()
_EXECUTOR = ThreadPoolExecutor(max_workers=4)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_INDEX = BASE_DIR / "static" / "index.html"


def _detect_runtime() -> str:
    env_runtime = os.environ.get("APP_RUNTIME", "").strip().lower()
    if env_runtime in ("docker", "local"):
        return env_runtime
    if Path("/.dockerenv").exists():
        return "docker"
    return "local"


RUNTIME_MODE = _detect_runtime()

app = FastAPI(
    title="Calculator Web & Compute API",
    version="1.0.0",
    description="Lightweight, cross-platform AST-based calculator backend and UI.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CalculateRequest(BaseModel):
    """Request payload for /calculate."""

    expression: str = Field(..., min_length=1, max_length=500, examples=["2 + 3 * (4 - 1)"])
    angle_mode: AngleMode = Field(default="rad", description="Trigonometric angle unit: 'rad' or 'deg'")


class CalculateResponse(BaseModel):
    """Response payload for /calculate."""

    expression: str
    result: int | float
    execution_time_ms: float
    container_id: str


class HealthResponse(BaseModel):
    """Response payload for /health."""

    status: str
    runtime: str
    container_id: str
    uptime_seconds: float


@app.get("/", include_in_schema=False)
async def serve_ui() -> FileResponse:
    """Serve the single-file calculator web UI."""
    if not STATIC_INDEX.is_file():
        raise HTTPException(status_code=404, detail="UI file not found.")
    return FileResponse(STATIC_INDEX, media_type="text/html")


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health, runtime mode, hostname, and uptime."""
    uptime = round(time.monotonic() - START_TIME, 3)
    return HealthResponse(
        status="ok",
        runtime=RUNTIME_MODE,
        container_id=CONTAINER_ID,
        uptime_seconds=uptime,
    )


@app.post("/calculate", response_model=CalculateResponse)
async def calculate(payload: CalculateRequest) -> CalculateResponse:
    """Safely evaluate a mathematical expression with a cross-platform timeout."""
    started = time.perf_counter()
    loop = asyncio.get_running_loop()

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(
                _EXECUTOR, evaluate_expression, payload.expression, payload.angle_mode
            ),
            timeout=EXECUTION_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Expression evaluation timed out after {EXECUTION_TIMEOUT_SECONDS:.1f}s.",
        ) from exc
    except ExpressionEvaluationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    return CalculateResponse(
        expression=payload.expression,
        result=result,
        execution_time_ms=elapsed_ms,
        container_id=CONTAINER_ID,
    )
