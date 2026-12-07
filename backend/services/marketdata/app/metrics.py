from prometheus_client import Counter, Histogram

exchange_fetch_errors = Counter(
    "atb_exchange_fetch_errors_total",
    "Number of exchange fetch operations that failed after retries",
    ("operation",),
)
exchange_fetch_duration = Histogram(
    "atb_exchange_fetch_duration_seconds",
    "Duration of exchange fetch operations",
    ("operation",),
)
