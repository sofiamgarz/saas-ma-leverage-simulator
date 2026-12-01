# SaaS M&A & Leverage Simulator

A full-stack financial modeling and Monte Carlo risk simulator for **buy-and-hold SaaS acquisitions**. Models subscriber cohort survival (geometric and Weibull hazard curves), multi-tier pricing uplift, post-acquisition OpEx rationalization, Term Loan B debt schedules with excess cash-flow sweeps, and credit covenant stress testing.

## Architecture

```text
├── backend/
│   ├── app/
│   │   ├── models.py     # Pydantic v2 schemas for cohorts, pricing, ops, debt & Monte Carlo
│   │   ├── engine.py     # Quarterly cohort/P&L/TLB cash-sweep engine & Monte Carlo runner
│   │   ├── presets.py    # 3 realistic European software M&A archetypes
│   │   └── main.py       # FastAPI REST endpoints (/simulate, /sensitivity, /presets, /health)
│   ├── tests/            # Accounting identity, monotonicity, covenant & API test suite
│   └── Dockerfile
├── frontend/             # React 19 + TypeScript + Vite dashboard with custom SVG fan charts
└── docker-compose.yml
```

## Financial Model Highlights

- **Cohort Survival:** Supports constant monthly churn (geometric) and maturing-cohort Weibull retention $S(t) = \exp(-\lambda t^k)$ calibrated at month 1 so $S(1) = 1 - c$.
- **Monetization & Margin Expansion:** Linear quarterly ramps for post-acquisition ARPU optimization and OpEx-to-revenue rationalization, plus upfront restructuring charges (60% Q1 / 40% Q2).
- **Term Loan B Debt Waterfall:** Tracks floating interest ($\text{SOFR} + \text{spread}$), cash taxes, CapEx, mandatory amortization, and excess cash-flow sweep above a minimum liquidity buffer while enforcing non-negative debt balances.
- **Credit & Risk Analytics:** Evaluates rolling LTM Net Debt / EBITDA, DSCR, ICR, and covenant breach probability across $N$ reproducible Monte Carlo paths (`np.random.default_rng`) over churn, ARPU uplift, OpEx target, and SOFR shocks.

## Sample Preset Outputs (5-Year Horizon, 500 Monte Carlo Paths)

| Archetype | Entry EV/EBITDA | Entry Net Lev. | Exit LTM EBITDA | Ending Net Lev. | Base MOIC | Base IRR (P10–P90) | Breach Prob. |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Distressed Consumer App Turnaround** | 11.89x | 3.70x | $82.1M | -2.10x (Net Cash) | 10.24x | 59.2% (53.7%–65.1%) | 0.0% |
| **Mature B2B Collaboration SaaS** | 11.40x | 3.95x | $89.8M | -1.45x (Net Cash) | 6.57x | 45.7% (37.5%–53.9%) | 0.0% |
| **High-Leverage Aggressive Rollup** | 8.94x | 4.60x | $32.2M | -0.69x (Net Cash) | 4.59x | 35.6% (22.7%–50.3%) | 2.4% |

## Quickstart

### Local Development
```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

### Docker Compose
```bash
docker compose up --build
```

### Tests & Linting
```bash
pytest -v
ruff check backend
```
