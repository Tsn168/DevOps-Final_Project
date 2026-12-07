"""Business metrics exposed on /metrics (README §10.2)."""

from prometheus_client import Gauge

# Live equity in the virtual quote currency (USDT). Refreshed on every ledger
# change and right before /metrics is scraped, so the gauge is never stale.
portfolio_equity_usd = Gauge(
    "atb_portfolio_equity_usd",
    "Portfolio equity: free cash + mark-to-market value of all positions",
)
