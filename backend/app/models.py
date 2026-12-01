from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TierSpec(BaseModel):
    """Subscription tier configuration."""

    name: str = Field(..., min_length=1)
    initial_subscribers: int = Field(..., ge=0)
    monthly_arpu: float = Field(..., ge=0.0)
    monthly_churn_rate: float = Field(..., ge=0.0, lt=0.5)
    monthly_new_subscribers: int = Field(0, ge=0)
    annual_expansion_rate: float = Field(0.0, ge=-0.2, le=0.5)


class CohortPricingParams(BaseModel):
    """Customer cohort, retention, and monetization levers."""

    tiers: list[TierSpec] = Field(..., min_length=1)
    retention_model: Literal["geometric", "weibull"] = "weibull"
    weibull_shape: float = Field(
        0.85,
        gt=0.2,
        le=2.0,
        description="<1 models declining churn hazard as cohorts mature; 1 equals geometric.",
    )
    free_users_initial: int = Field(0, ge=0)
    free_to_paid_monthly_conversion: float = Field(0.0, ge=0.0, le=0.25)
    arpu_uplift_pct: float = Field(
        0.15,
        ge=-0.3,
        le=1.5,
        description="Total post-acquisition pricing uplift applied linearly over ramp quarters.",
    )
    arpu_ramp_quarters: int = Field(4, ge=1, le=20)


class OperationsParams(BaseModel):
    """Post-acquisition operating model and cost-rationalization parameters."""

    gross_margin_pct: float = Field(0.80, gt=0.1, le=0.98)
    initial_opex_pct_rev: float = Field(0.65, ge=0.05, le=1.5)
    target_opex_pct_rev: float = Field(0.32, ge=0.05, le=1.0)
    opex_ramp_quarters: int = Field(4, ge=1, le=20)
    one_time_restructuring_cost: float = Field(
        2_500_000.0,
        ge=0.0,
        description="Severance, contract exits, and integration spend incurred across Q1-Q2.",
    )
    capex_pct_rev: float = Field(0.03, ge=0.0, le=0.25)
    cash_tax_rate: float = Field(0.24, ge=0.0, le=0.45)


class DebtParams(BaseModel):
    """Acquisition financing, Term Loan B schedule, and maintenance covenants."""

    purchase_ev: float = Field(..., gt=0.0)
    initial_debt: float = Field(..., ge=0.0)
    initial_cash: float = Field(5_000_000.0, ge=0.0)
    sofr_rate: float = Field(0.045, ge=0.0, le=0.20)
    credit_spread_bps: float = Field(450.0, ge=0.0, le=1500.0)
    mandatory_amortization_annual_pct: float = Field(0.05, ge=0.0, le=0.5)
    excess_cash_sweep_pct: float = Field(0.75, ge=0.0, le=1.0)
    min_cash_buffer: float = Field(5_000_000.0, ge=0.0)
    max_net_leverage_covenant: float = Field(4.5, gt=0.5, le=15.0)
    min_dscr_covenant: float = Field(1.25, gt=0.1, le=10.0)
    exit_ebitda_multiple: float = Field(10.0, gt=1.0, le=30.0)


class MonteCarloParams(BaseModel):
    """Stochastic shock parameters for sensitivity simulation."""

    n_paths: int = Field(500, ge=10, le=5000)
    seed: int = Field(42)
    churn_volatility: float = Field(0.008, ge=0.0, le=0.05)
    arpu_uplift_volatility: float = Field(0.06, ge=0.0, le=0.5)
    opex_target_volatility: float = Field(0.03, ge=0.0, le=0.2)
    sofr_volatility: float = Field(0.01, ge=0.0, le=0.05)


class SimulationRequest(BaseModel):
    """Full deal simulation payload."""

    name: str = "Custom SaaS Acquisition"
    horizon_quarters: int = Field(20, ge=4, le=40)
    cohort_pricing: CohortPricingParams
    operations: OperationsParams
    debt: DebtParams
    monte_carlo: MonteCarloParams = Field(default_factory=MonteCarloParams)


class QuarterlyMetrics(BaseModel):
    """Single-quarter P&L, cash flow, and leverage output."""

    quarter: int
    active_paid_subscribers: float
    blended_monthly_arpu: float
    revenue: float
    arr: float
    gross_profit: float
    opex: float
    ebitda: float
    ebitda_margin: float
    ltm_ebitda: float
    restructuring_cost: float
    interest_expense: float
    cash_taxes: float
    capex: float
    free_cash_flow_before_debt: float
    mandatory_amortization: float
    optional_cash_sweep: float
    total_debt_paydown: float
    ending_debt: float
    ending_cash: float
    net_debt: float
    net_debt_to_ebitda: float
    dscr: float
    icr: float
    covenant_breach: bool


class DeterministicSummary(BaseModel):
    """Headline deal returns and credit metrics."""

    initial_equity: float
    entry_ltm_ebitda: float
    entry_ev_to_ebitda: float
    entry_net_leverage: float
    exit_ltm_ebitda: float
    exit_ev: float
    exit_equity_value: float
    moic: float
    irr: float
    ending_net_leverage: float
    min_dscr: float
    any_covenant_breach: bool
    quarters: list[QuarterlyMetrics]


class PercentileSeries(BaseModel):
    """P10 / P50 / P90 quarterly fan-chart trajectory."""

    quarters: list[int]
    p10: list[float]
    p50: list[float]
    p90: list[float]


class MonteCarloSummary(BaseModel):
    """Aggregated Monte Carlo risk and return statistics."""

    n_paths: int
    covenant_breach_probability: float
    irr_p10: float
    irr_p50: float
    irr_p90: float
    moic_p10: float
    moic_p50: float
    moic_p90: float
    ending_leverage_p10: float
    ending_leverage_p50: float
    ending_leverage_p90: float
    revenue_fan: PercentileSeries
    ebitda_fan: PercentileSeries
    net_leverage_fan: PercentileSeries
    cash_fan: PercentileSeries


class SimulationResponse(BaseModel):
    """Combined deterministic + Monte Carlo response."""

    name: str
    deterministic: DeterministicSummary
    monte_carlo: MonteCarloSummary


class SensitivityRequest(BaseModel):
    """2D sensitivity grid request over ARPU uplift vs churn shock."""

    base_case: SimulationRequest
    arpu_uplift_values: list[float] = Field(
        default_factory=lambda: [0.0, 0.08, 0.15, 0.25, 0.35],
        min_length=2,
        max_length=10,
    )
    churn_shock_bps_values: list[float] = Field(
        default_factory=lambda: [-100.0, -50.0, 0.0, 50.0, 100.0],
        min_length=2,
        max_length=10,
    )


class SensitivityCell(BaseModel):
    arpu_uplift_pct: float
    churn_shock_bps: float
    irr: float
    moic: float
    ending_net_leverage: float
    any_covenant_breach: bool


class SensitivityResponse(BaseModel):
    arpu_uplift_values: list[float]
    churn_shock_bps_values: list[float]
    grid: list[list[SensitivityCell]]
