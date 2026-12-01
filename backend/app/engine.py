from __future__ import annotations

import math

import numpy as np

from .models import (
    DeterministicSummary,
    MonteCarloSummary,
    PercentileSeries,
    QuarterlyMetrics,
    SensitivityCell,
    SensitivityRequest,
    SensitivityResponse,
    SimulationRequest,
    SimulationResponse,
)


def _quarterly_survival_rate(
    monthly_churn: float,
    quarter_idx: int,
    model: str,
    weibull_shape: float,
) -> float:
    """Return 3-month retention fraction for a cohort in quarter `quarter_idx` (1-indexed)."""
    c = float(np.clip(monthly_churn, 0.0, 0.95))
    if c <= 0.0:
        return 1.0
    if model == "geometric" or abs(weibull_shape - 1.0) < 1e-9:
        return (1.0 - c) ** 3

    # Discrete Weibull hazard matched at month 1: S(t) = exp(-lambda * t^k)
    # where exp(-lambda) = 1 - c => lambda = -ln(1 - c)
    lam = -math.log(1.0 - c)
    t_prev = max(0, (quarter_idx - 1) * 3)
    t_curr = quarter_idx * 3
    s_prev = math.exp(-lam * (t_prev**weibull_shape))
    s_curr = math.exp(-lam * (t_curr**weibull_shape))
    return float(np.clip(s_curr / max(s_prev, 1e-12), 0.0, 1.0))


def _initial_annualized_ebitda(req: SimulationRequest) -> float:
    """Estimate entry LTM EBITDA from T=0 subscriber base and pre-acquisition cost structure."""
    cp = req.cohort_pricing
    ops = req.operations
    monthly_rev = sum(t.initial_subscribers * t.monthly_arpu for t in cp.tiers)
    annual_rev = monthly_rev * 12.0
    ebitda_margin = ops.gross_margin_pct - ops.initial_opex_pct_rev
    return annual_rev * ebitda_margin


def run_deterministic(
    req: SimulationRequest,
    *,
    churn_shift: float = 0.0,
    arpu_uplift_override: float | None = None,
    opex_target_override: float | None = None,
    sofr_override: float | None = None,
) -> DeterministicSummary:
    """Run deterministic quarterly cohort, P&L, cash flow, and Term Loan B debt schedule."""
    cp = req.cohort_pricing
    ops = req.operations
    debt_p = req.debt
    n_q = req.horizon_quarters

    arpu_uplift = cp.arpu_uplift_pct if arpu_uplift_override is None else arpu_uplift_override
    target_opex = ops.target_opex_pct_rev if opex_target_override is None else opex_target_override
    sofr = debt_p.sofr_rate if sofr_override is None else sofr_override
    annual_interest_rate = max(0.0, sofr + debt_p.credit_spread_bps / 10_000.0)
    quarterly_interest_rate = annual_interest_rate / 4.0

    entry_ltm_ebitda = _initial_annualized_ebitda(req)
    initial_q_ebitda = entry_ltm_ebitda / 4.0
    rolling_ebitda: list[float] = [initial_q_ebitda] * 4

    # State variables per tier
    subs = [float(t.initial_subscribers) for t in cp.tiers]
    free_pool = float(cp.free_users_initial)

    debt_bal = float(debt_p.initial_debt)
    cash_bal = float(debt_p.initial_cash)
    scheduled_q_amort = debt_p.initial_debt * (debt_p.mandatory_amortization_annual_pct / 4.0)

    quarters_out: list[QuarterlyMetrics] = []

    for q in range(1, n_q + 1):
        # 1. Price uplift ramp (linear over arpu_ramp_quarters)
        uplift_progress = min(1.0, q / float(cp.arpu_ramp_quarters))
        price_multiplier = max(0.1, 1.0 + arpu_uplift * uplift_progress)

        # 2. Free-to-paid conversion distributed to the lowest-priced paid tier
        converted_paid = free_pool * (1.0 - (1.0 - cp.free_to_paid_monthly_conversion) ** 3)
        free_pool = max(0.0, free_pool - converted_paid)
        lowest_paid_idx = min(range(len(cp.tiers)), key=lambda i: cp.tiers[i].monthly_arpu)

        q_revenue = 0.0
        total_subs = 0.0

        for i, tier in enumerate(cp.tiers):
            eff_churn = float(np.clip(tier.monthly_churn_rate + churn_shift, 0.0, 0.60))
            survival = _quarterly_survival_rate(
                eff_churn, q, cp.retention_model, cp.weibull_shape
            )
            new_q_subs = tier.monthly_new_subscribers * 3.0
            if i == lowest_paid_idx:
                new_q_subs += converted_paid

            # Average active subscribers during quarter for revenue recognition
            start_s = subs[i]
            end_s = start_s * survival + new_q_subs * (0.5 + 0.5 * survival)
            avg_s = 0.5 * (start_s + end_s)
            subs[i] = max(0.0, end_s)

            expansion_mult = (1.0 + tier.annual_expansion_rate) ** (q / 4.0)
            eff_arpu = tier.monthly_arpu * price_multiplier * expansion_mult
            q_revenue += avg_s * eff_arpu * 3.0
            total_subs += subs[i]

        blended_arpu = (q_revenue / 3.0 / total_subs) if total_subs > 1e-6 else 0.0
        arr = q_revenue * 4.0

        # 3. Operating cost rationalization ramp
        opex_progress = min(1.0, q / float(ops.opex_ramp_quarters))
        opex_pct = (
            ops.initial_opex_pct_rev
            + (target_opex - ops.initial_opex_pct_rev) * opex_progress
        )
        gross_profit = q_revenue * ops.gross_margin_pct
        opex = q_revenue * opex_pct
        ebitda = gross_profit - opex
        ebitda_margin = (ebitda / q_revenue) if q_revenue > 1e-6 else 0.0

        rolling_ebitda.append(ebitda)
        if len(rolling_ebitda) > 4:
            rolling_ebitda.pop(0)
        ltm_ebitda = sum(rolling_ebitda)

        # Restructuring spend recognized 60% in Q1, 40% in Q2
        if q == 1:
            restructuring = ops.one_time_restructuring_cost * 0.60
        elif q == 2:
            restructuring = ops.one_time_restructuring_cost * 0.40
        else:
            restructuring = 0.0

        # 4. Interest, taxes, CapEx, and cash flow available for debt service (CFADS)
        interest = debt_bal * quarterly_interest_rate
        capex = q_revenue * ops.capex_pct_rev
        ebt = ebitda - restructuring - interest - capex
        cash_taxes = max(0.0, ebt) * ops.cash_tax_rate
        fcf_before_debt = ebitda - restructuring - interest - cash_taxes - capex

        # 5. Debt amortization & excess cash flow sweep (never drives debt < 0)
        mandatory_amort = min(debt_bal, scheduled_q_amort)
        cash_after_mandatory = cash_bal + fcf_before_debt - mandatory_amort
        excess_cash = max(0.0, cash_after_mandatory - debt_p.min_cash_buffer)
        remaining_debt_after_mandatory = debt_bal - mandatory_amort
        optional_sweep = min(
            remaining_debt_after_mandatory,
            excess_cash * debt_p.excess_cash_sweep_pct,
        )
        total_paydown = mandatory_amort + optional_sweep

        debt_bal = max(0.0, debt_bal - total_paydown)
        cash_bal = cash_bal + fcf_before_debt - total_paydown
        net_debt = debt_bal - cash_bal

        # 6. Credit ratios & maintenance covenants
        if ltm_ebitda > 1e-6:
            net_leverage = net_debt / ltm_ebitda
        else:
            net_leverage = 99.0 if net_debt > 0 else 0.0

        debt_service = interest + mandatory_amort
        cfads = ebitda - cash_taxes - capex
        dscr = (cfads / debt_service) if debt_service > 1e-6 else 99.0
        icr = (ebitda / interest) if interest > 1e-6 else 99.0

        breach = (
            (net_leverage > debt_p.max_net_leverage_covenant)
            or (debt_service > 1e-6 and dscr < debt_p.min_dscr_covenant)
            or (cash_bal < 0.0)
        )

        quarters_out.append(
            QuarterlyMetrics(
                quarter=q,
                active_paid_subscribers=round(total_subs, 2),
                blended_monthly_arpu=round(blended_arpu, 4),
                revenue=round(q_revenue, 2),
                arr=round(arr, 2),
                gross_profit=round(gross_profit, 2),
                opex=round(opex, 2),
                ebitda=round(ebitda, 2),
                ebitda_margin=round(ebitda_margin, 6),
                ltm_ebitda=round(ltm_ebitda, 2),
                restructuring_cost=round(restructuring, 2),
                interest_expense=round(interest, 2),
                cash_taxes=round(cash_taxes, 2),
                capex=round(capex, 2),
                free_cash_flow_before_debt=round(fcf_before_debt, 2),
                mandatory_amortization=round(mandatory_amort, 2),
                optional_cash_sweep=round(optional_sweep, 2),
                total_debt_paydown=round(total_paydown, 2),
                ending_debt=round(debt_bal, 2),
                ending_cash=round(cash_bal, 2),
                net_debt=round(net_debt, 2),
                net_debt_to_ebitda=round(net_leverage, 4),
                dscr=round(min(dscr, 99.0), 4),
                icr=round(min(icr, 99.0), 4),
                covenant_breach=breach,
            )
        )

    initial_equity = max(1.0, debt_p.purchase_ev - debt_p.initial_debt + debt_p.initial_cash)
    last = quarters_out[-1]
    exit_ev = max(0.0, last.ltm_ebitda) * debt_p.exit_ebitda_multiple
    exit_equity = max(0.0, exit_ev - last.net_debt)
    moic = exit_equity / initial_equity
    years = n_q / 4.0
    irr = (moic ** (1.0 / years) - 1.0) if moic > 0.0 else -1.0

    entry_net_debt = debt_p.initial_debt - debt_p.initial_cash
    entry_ev_mult = (debt_p.purchase_ev / entry_ltm_ebitda) if entry_ltm_ebitda > 1e-6 else 99.0
    entry_net_lev = (entry_net_debt / entry_ltm_ebitda) if entry_ltm_ebitda > 1e-6 else 99.0

    return DeterministicSummary(
        initial_equity=round(initial_equity, 2),
        entry_ltm_ebitda=round(entry_ltm_ebitda, 2),
        entry_ev_to_ebitda=round(entry_ev_mult, 4),
        entry_net_leverage=round(entry_net_lev, 4),
        exit_ltm_ebitda=round(last.ltm_ebitda, 2),
        exit_ev=round(exit_ev, 2),
        exit_equity_value=round(exit_equity, 2),
        moic=round(moic, 4),
        irr=round(irr, 6),
        ending_net_leverage=round(last.net_debt_to_ebitda, 4),
        min_dscr=round(min(qm.dscr for qm in quarters_out), 4),
        any_covenant_breach=any(qm.covenant_breach for qm in quarters_out),
        quarters=quarters_out,
    )


def _percentiles(matrix: np.ndarray, quarters: list[int]) -> PercentileSeries:
    p10, p50, p90 = np.percentile(matrix, [10, 50, 90], axis=0)
    return PercentileSeries(
        quarters=quarters,
        p10=[round(float(v), 4) for v in p10],
        p50=[round(float(v), 4) for v in p50],
        p90=[round(float(v), 4) for v in p90],
    )


def run_monte_carlo(req: SimulationRequest) -> MonteCarloSummary:
    """Run Monte Carlo shock paths over churn, pricing uplift, OpEx target, and SOFR."""
    mc = req.monte_carlo
    rng = np.random.default_rng(mc.seed)
    n_paths = mc.n_paths
    n_q = req.horizon_quarters

    churn_shocks = rng.normal(0.0, mc.churn_volatility, size=n_paths)
    arpu_draws = rng.normal(
        req.cohort_pricing.arpu_uplift_pct, mc.arpu_uplift_volatility, size=n_paths
    )
    opex_draws = np.clip(
        rng.normal(req.operations.target_opex_pct_rev, mc.opex_target_volatility, size=n_paths),
        0.05,
        0.95,
    )
    sofr_draws = np.clip(
        rng.normal(req.debt.sofr_rate, mc.sofr_volatility, size=n_paths),
        0.0,
        0.20,
    )

    rev_mat = np.zeros((n_paths, n_q), dtype=np.float64)
    ebitda_mat = np.zeros((n_paths, n_q), dtype=np.float64)
    lev_mat = np.zeros((n_paths, n_q), dtype=np.float64)
    cash_mat = np.zeros((n_paths, n_q), dtype=np.float64)

    irrs = np.zeros(n_paths, dtype=np.float64)
    moics = np.zeros(n_paths, dtype=np.float64)
    end_levs = np.zeros(n_paths, dtype=np.float64)
    breaches = 0

    for i in range(n_paths):
        res = run_deterministic(
            req,
            churn_shift=float(churn_shocks[i]),
            arpu_uplift_override=float(arpu_draws[i]),
            opex_target_override=float(opex_draws[i]),
            sofr_override=float(sofr_draws[i]),
        )
        irrs[i] = res.irr
        moics[i] = res.moic
        end_levs[i] = res.ending_net_leverage
        if res.any_covenant_breach:
            breaches += 1

        for j, qm in enumerate(res.quarters):
            rev_mat[i, j] = qm.revenue
            ebitda_mat[i, j] = qm.ebitda
            lev_mat[i, j] = qm.net_debt_to_ebitda
            cash_mat[i, j] = qm.ending_cash

    q_axis = list(range(1, n_q + 1))
    irr_p10, irr_p50, irr_p90 = np.percentile(irrs, [10, 50, 90])
    moic_p10, moic_p50, moic_p90 = np.percentile(moics, [10, 50, 90])
    lev_p10, lev_p50, lev_p90 = np.percentile(end_levs, [10, 50, 90])

    return MonteCarloSummary(
        n_paths=n_paths,
        covenant_breach_probability=round(breaches / n_paths, 4),
        irr_p10=round(float(irr_p10), 6),
        irr_p50=round(float(irr_p50), 6),
        irr_p90=round(float(irr_p90), 6),
        moic_p10=round(float(moic_p10), 4),
        moic_p50=round(float(moic_p50), 4),
        moic_p90=round(float(moic_p90), 4),
        ending_leverage_p10=round(float(lev_p10), 4),
        ending_leverage_p50=round(float(lev_p50), 4),
        ending_leverage_p90=round(float(lev_p90), 4),
        revenue_fan=_percentiles(rev_mat, q_axis),
        ebitda_fan=_percentiles(ebitda_mat, q_axis),
        net_leverage_fan=_percentiles(lev_mat, q_axis),
        cash_fan=_percentiles(cash_mat, q_axis),
    )


def simulate_deal(req: SimulationRequest) -> SimulationResponse:
    """Execute full deterministic projection and Monte Carlo sensitivity analysis."""
    det = run_deterministic(req)
    mc = run_monte_carlo(req)
    return SimulationResponse(name=req.name, deterministic=det, monte_carlo=mc)


def run_sensitivity_grid(req: SensitivityRequest) -> SensitivityResponse:
    """Evaluate a 2D grid of ARPU uplift vs. monthly churn shocks."""
    grid: list[list[SensitivityCell]] = []
    for churn_bps in req.churn_shock_bps_values:
        row: list[SensitivityCell] = []
        churn_shift = churn_bps / 10_000.0
        for uplift in req.arpu_uplift_values:
            det = run_deterministic(
                req.base_case,
                churn_shift=churn_shift,
                arpu_uplift_override=uplift,
            )
            row.append(
                SensitivityCell(
                    arpu_uplift_pct=uplift,
                    churn_shock_bps=churn_bps,
                    irr=det.irr,
                    moic=det.moic,
                    ending_net_leverage=det.ending_net_leverage,
                    any_covenant_breach=det.any_covenant_breach,
                )
            )
        grid.append(row)
    return SensitivityResponse(
        arpu_uplift_values=req.arpu_uplift_values,
        churn_shock_bps_values=req.churn_shock_bps_values,
        grid=grid,
    )
