from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.db import Base, make_engine, make_session_factory
from app.domain.models import OrderResult, OrderSide, OrderStatus, RejectReason, RiskRules
from app.store import OrderStore, RiskRulesStore

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


@pytest.fixture
def sessions():
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    yield make_session_factory(engine)
    engine.dispose()


def filled(order_id: str, created_at: datetime = T0, symbol: str = "BTC/USDT") -> OrderResult:
    return OrderResult(
        id=order_id,
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=Decimal("0.01"),
        status=OrderStatus.FILLED,
        fill_price=Decimal("97250.12345678"),
        fee=Decimal("0.97250123"),
        notional=Decimal("972.50123457"),
        stop_loss_price=Decimal("92387.61728394"),
        signal_id="sig-1",
        created_at=created_at,
    )


def test_order_round_trip_keeps_amounts_and_timezone(sessions):
    store = OrderStore(sessions)

    saved = store.add(filled("o1"))

    assert saved.quantity == Decimal("0.01000000")
    assert store.get("o1") == saved
    assert saved.fill_price == Decimal("97250.12345678")
    assert saved.created_at == T0
    assert saved.created_at.tzinfo is not None


def test_rejected_order_round_trip(sessions):
    store = OrderStore(sessions)
    rejected = OrderResult(
        id="o2",
        symbol="ETH/USDT",
        side=OrderSide.SELL,
        quantity=Decimal("1"),
        status=OrderStatus.REJECTED,
        reject_reason=RejectReason.INSUFFICIENT_POSITION,
        reject_detail="holding 0 ETH/USDT, tried to sell 1",
        created_at=T0,
    )

    saved = store.add(rejected)

    assert store.get("o2") == saved
    assert saved.reject_reason is RejectReason.INSUFFICIENT_POSITION
    assert saved.fill_price is None


def test_list_newest_first_with_filters(sessions):
    store = OrderStore(sessions)
    store.add(filled("old", T0))
    store.add(filled("new", T0 + timedelta(minutes=1)))
    store.add(filled("eth", T0 + timedelta(minutes=2), symbol="ETH/USDT"))

    assert [o.id for o in store.list()] == ["eth", "new", "old"]
    assert [o.id for o in store.list(symbol="BTC/USDT", limit=1)] == ["new"]
    assert store.list(status=OrderStatus.REJECTED) == []
    assert store.get("missing") is None


def test_ping(sessions, tmp_path):
    assert OrderStore(sessions).ping()

    unreachable = make_engine(f"sqlite:///{tmp_path}/no-such-dir/trading.db")
    assert not OrderStore(make_session_factory(unreachable)).ping()


def test_risk_rules_seed_get_set(sessions):
    store = RiskRulesStore(sessions)
    assert store.get() == RiskRules()  # nothing stored yet

    store.seed()
    store.set(RiskRules(max_position_pct=Decimal("12.5"), stop_loss_pct=Decimal("3"), max_open_orders=2))
    store.seed()  # does not overwrite

    rules = RiskRulesStore(sessions).get()
    assert rules == RiskRules(max_position_pct=Decimal("12.5"), stop_loss_pct=Decimal("3"), max_open_orders=2)
    assert str(rules.max_position_pct) == "12.5"
    assert str(rules.stop_loss_pct) == "3"
