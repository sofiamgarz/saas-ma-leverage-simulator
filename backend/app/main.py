from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .engine import run_sensitivity_grid, simulate_deal
from .models import (
    SensitivityRequest,
    SensitivityResponse,
    SimulationRequest,
    SimulationResponse,
)
from .presets import get_presets

app = FastAPI(
    title="SaaS M&A & Leverage Simulator",
    description=(
        "Cohort retention, pricing uplift, EBITDA rationalization, Term Loan B debt schedule, "
        "and Monte Carlo covenant sensitivity simulator for buy-and-hold software acquisitions."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "saas-ma-leverage-simulator"}


@app.get("/api/presets", response_model=dict[str, SimulationRequest])
def list_presets() -> dict[str, SimulationRequest]:
    return get_presets()


@app.post("/api/simulate", response_model=SimulationResponse)
def simulate(request: SimulationRequest) -> SimulationResponse:
    return simulate_deal(request)


@app.post("/api/sensitivity", response_model=SensitivityResponse)
def sensitivity(request: SensitivityRequest) -> SensitivityResponse:
    return run_sensitivity_grid(request)
