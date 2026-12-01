export interface PercentileSeries {
  quarters: number[];
  p10: number[];
  p50: number[];
  p90: number[];
}

export interface QuarterlyMetrics {
  quarter: number;
  revenue: number;
  ebitda: number;
  ebitda_margin: number;
  ending_debt: number;
  ending_cash: number;
  net_debt_to_ebitda: number;
  dscr: number;
  covenant_breach: boolean;
}

export interface SimulationResponse {
  name: string;
  deterministic: {
    initial_equity: number;
    entry_ev_to_ebitda: number;
    entry_net_leverage: number;
    exit_ltm_ebitda: number;
    exit_equity_value: number;
    moic: number;
    irr: number;
    ending_net_leverage: number;
    min_dscr: number;
    any_covenant_breach: boolean;
    quarters: QuarterlyMetrics[];
  };
  monte_carlo: {
    n_paths: number;
    covenant_breach_probability: number;
    irr_p10: number;
    irr_p50: number;
    irr_p90: number;
    moic_p10: number;
    moic_p50: number;
    moic_p90: number;
    net_leverage_fan: PercentileSeries;
    ebitda_fan: PercentileSeries;
  };
}

export interface PresetConfig {
  name: string;
  horizon_quarters: number;
  cohort_pricing: {
    tiers: Array<{
      name: string;
      initial_subscribers: number;
      monthly_arpu: number;
      monthly_churn_rate: number;
      monthly_new_subscribers: number;
      annual_expansion_rate: number;
    }>;
    retention_model: "geometric" | "weibull";
    weibull_shape: number;
    free_users_initial: number;
    free_to_paid_monthly_conversion: number;
    arpu_uplift_pct: number;
    arpu_ramp_quarters: number;
  };
  operations: {
    gross_margin_pct: number;
    initial_opex_pct_rev: number;
    target_opex_pct_rev: number;
    opex_ramp_quarters: number;
    one_time_restructuring_cost: number;
    capex_pct_rev: number;
    cash_tax_rate: number;
  };
  debt: {
    purchase_ev: number;
    initial_debt: number;
    initial_cash: number;
    sofr_rate: number;
    credit_spread_bps: number;
    mandatory_amortization_annual_pct: number;
    excess_cash_sweep_pct: number;
    min_cash_buffer: number;
    max_net_leverage_covenant: number;
    min_dscr_covenant: number;
    exit_ebitda_multiple: number;
  };
  monte_carlo: {
    n_paths: number;
    seed: number;
    churn_volatility: number;
    arpu_uplift_volatility: number;
    opex_target_volatility: number;
    sofr_volatility: number;
  };
}
