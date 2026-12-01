from __future__ import annotations

import math

from app.engine import run_deterministic, run_monte_carlo, run_sensitivity_grid
from app.models import SensitivityRequest
from app.presets import get_presets


def test_cash_and_debt_accounting_identities() -> None:
    preset = get_presets()["b2b_collaboration"]
    res = run_deterministic(preset)

    prev_cash = preset.debt.initial_cash
    prev_debt = preset.debt.initial_debt

    for q in res.quarters:
        assert q.ending_debt >= 0.0
        assert math.isclose(
            q.ending_debt, max(0.0, prev_debt - q.total_debt_paydown), abs_tol=0.05
        )
        assert math.isclose(
            q.ending_cash,
            prev_cash + q.free_cash_flow_before_debt - q.total_debt_paydown,
            abs_tol=0.05,
        )
        assert math.isclose(q.net_debt, q.ending_debt - q.ending_cash, abs_tol=0.05)
        assert math.isclose(
            q.total_debt_paydown,
            q.mandatory_amortization + q.optional_cash_sweep,
            abs_tol=0.05,
        )
        prev_cash = q.ending_cash
        prev_debt = q.ending_debt


def test_higher_churn_lowers_irr_and_increases_leverage() -> None:
    preset = get_presets()["consumer_turnaround"]
    base = run_deterministic(preset, churn_shift=0.0)
    stressed = run_deterministic(preset, churn_shift=0.015)

    assert stressed.irr < base.irr
    assert stressed.moic < base.moic
    assert stressed.ending_net_leverage > base.ending_net_leverage


def test_higher_arpu_uplift_improves_returns() -> None:
    preset = get_presets()["consumer_turnaround"]
    low = run_deterministic(preset, arpu_uplift_override=0.0)
    high = run_deterministic(preset, arpu_uplift_override=0.30)

    assert high.irr > low.irr
    assert high.exit_ltm_ebitda > low.exit_ltm_ebitda


def test_covenant_breach_detection_under_extreme_stress() -> None:
    preset = get_presets()["aggressive_rollup"]
    stressed = preset.model_copy(deep=True)
    stressed.debt.initial_debt = 130_000_000.0
    stressed.debt.max_net_leverage_covenant = 3.0

    res = run_deterministic(stressed, churn_shift=0.03)
    assert res.any_covenant_breach is True


def test_monte_carlo_reproducibility_and_percentile_ordering() -> None:
    preset = get_presets()["b2b_collaboration"]
    preset.monte_carlo.n_paths = 120
    preset.monte_carlo.seed = 1234

    mc1 = run_monte_carlo(preset)
    mc2 = run_monte_carlo(preset)

    assert mc1.irr_p50 == mc2.irr_p50
    assert mc1.covenant_breach_probability == mc2.covenant_breach_probability
    assert mc1.irr_p10 <= mc1.irr_p50 <= mc1.irr_p90
    assert mc1.moic_p10 <= mc1.moic_p50 <= mc1.moic_p90
    assert 0.0 <= mc1.covenant_breach_probability <= 1.0


def test_sensitivity_grid_shape_and_monotonicity() -> None:
    preset = get_presets()["consumer_turnaround"]
    req = SensitivityRequest(
        base_case=preset,
        arpu_uplift_values=[0.0, 0.15, 0.30],
        churn_shock_bps_values=[-50.0, 0.0, 50.0],
    )
    out = run_sensitivity_grid(req)
    assert len(out.grid) == 3
    assert all(len(row) == 3 for row in out.grid)
    # Within the zero-churn row, higher ARPU uplift should strictly raise IRR
    mid_row = out.grid[1]
    assert mid_row[0].irr < mid_row[1].irr < mid_row[2].irr
