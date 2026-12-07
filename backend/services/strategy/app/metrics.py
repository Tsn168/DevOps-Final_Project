"""Business metrics exposed on /metrics (README §10.2)."""

from prometheus_client import Counter

signals_total = Counter(
    "atb_signals_total",
    "Signals produced by the strategy engine",
    ["signal"],
)
