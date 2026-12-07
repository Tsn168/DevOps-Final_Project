"""Business metrics exposed on /metrics (README §10.2)."""

from prometheus_client import Counter

notifications_total = Counter(
    "atb_notifications_sent_total",
    "Notifications handled by the service",
    ["status"],
)
