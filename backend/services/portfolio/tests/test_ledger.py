"""Unit tests for the PnL math (README §7: unit tests for the PnL calculation)."""

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app import repository
from app.models import Position
from app.schemas import TradeRequest

START = Decimal("10000")


def record(session: Session, **fields: Any) -> repository.RecordedTrade:
    body = TradeRequest.model_validate(
        {
            "order_id": "ord-1",
            "symbol": "BTC/USDT",
            "side": "BUY",
            "quantity": "0.01",
            "price": "100",
            "fee": "0",
            **fields,
        }
    )
    return repository.record_trade(session, body, START)


def position(session: Session, symbol: str = "BTC/USDT") -> Position:
    stored = session.get(Position, symbol)
    assert stored is not None
    session.refresh(stored)
    return stored


def cash(session: Session) -> Decimal:
    return repository.ensure_account(session, START).cash


def test_average_entry_price_across_two_buys(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")
    record(session, order_id="b", quantity="3", price="200", fee="0")

    held = position(session)
    assert held.quantity == Decimal("4.00000000")
    # (1*100 + 3*200) / 4 = 175 — weighted, not a plain mean of the prices.
    assert held.avg_entry_price == Decimal("175.00000000")


def test_buy_cash_and_fee_handling(session: Session):
    repository.ensure_account(session, START)
    record(session, quantity="0.01", price="10000", fee="1.5")

    # 10000 - (0.01 * 10000) - 1.5
    assert cash(session) == Decimal("9898.50000000")


def test_sell_realized_pnl_and_cash(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")
    record(session, order_id="b", side="SELL", quantity="0.5", price="130", fee="1")

    # (130 - 100) * 0.5 - 1 = 14
    assert position(session).realized_pnl == Decimal("14.00000000")
    # 10000 - 100 + (0.5 * 130) - 1 = 9964
    assert cash(session) == Decimal("9964.00000000")
    assert position(session).quantity == Decimal("0.50000000")


def test_selling_everything_flattens_the_position_and_resets_the_entry(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")
    record(session, order_id="b", side="SELL", quantity="1", price="110", fee="0")

    held = position(session)
    assert held.quantity == Decimal("0.00000000")
    assert held.avg_entry_price == Decimal("0.00000000")
    assert held.realized_pnl == Decimal("10.00000000")
    # A flat position is not an open position.
    assert repository.list_positions(session) == []


def test_sell_exceeding_holdings_is_rejected(session: Session):
    record(session, order_id="a", quantity="0.01", price="100", fee="0")

    with pytest.raises(repository.SellExceedsHoldings) as excinfo:
        record(session, order_id="b", side="SELL", quantity="0.02", price="100", fee="0")

    assert "only 0.01000000 held" in str(excinfo.value)
    assert position(session).quantity == Decimal("0.01000000")  # untouched


def test_sell_of_an_unheld_symbol_is_rejected(session: Session):
    with pytest.raises(repository.SellExceedsHoldings):
        record(session, order_id="a", symbol="ETH/USDT", side="SELL", quantity="1", price="100", fee="0")


def test_recording_the_same_order_id_twice_is_a_no_op(session: Session):
    first = record(session, order_id="dup", quantity="1", price="100", fee="0")
    second = record(session, order_id="dup", quantity="1", price="100", fee="0")

    assert first.created is True
    assert second.created is False
    assert second.trade.id == first.trade.id
    assert position(session).quantity == Decimal("1.00000000")
    assert repository.count_trades(session) == 1


def test_equity_and_unrealized_use_the_mark_price(session: Session):
    record(session, order_id="a", quantity="2", price="100", fee="0")
    positions = repository.list_positions(session)
    marks = {"BTC/USDT": Decimal("120")}
    account = repository.ensure_account(session, START)

    assert repository.equity(account.cash, positions, marks) == Decimal("10040.00000000")
    assert repository.unrealized_total(positions, marks) == Decimal("40.00000000")


def test_equity_of_an_empty_portfolio_is_the_cash(session: Session):
    account = repository.ensure_account(session, START)
    assert repository.equity(account.cash, [], {}) == Decimal("10000.00000000")
    assert repository.unrealized_total([], {}) == Decimal("0.00000000")


def test_win_rate_is_zero_without_closed_trades(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")
    assert repository.win_rate(session) == 0.0


def test_win_rate_counts_only_profitable_sells(session: Session):
    record(session, order_id="a", quantity="2", price="100", fee="0")
    record(session, order_id="b", side="SELL", quantity="1", price="120", fee="0")  # +20 -> win
    assert repository.win_rate(session) == 100.0

    record(session, order_id="c", side="SELL", quantity="1", price="90", fee="0")  # -10 -> loss
    assert repository.win_rate(session) == 50.0


def test_win_rate_treats_a_fee_heavy_sell_as_a_loss(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")
    record(session, order_id="b", side="SELL", quantity="1", price="101", fee="2")  # 1 - 2 = -1
    assert repository.win_rate(session) == 0.0


def test_reset_restores_the_starting_balance_and_clears_the_ledger(session: Session):
    record(session, order_id="a", quantity="1", price="100", fee="0")

    account = repository.reset_portfolio(session, START)

    assert account.cash == START
    assert repository.count_trades(session) == 0
    assert repository.list_positions(session) == []


def test_ensure_account_is_idempotent(session: Session):
    first = repository.ensure_account(session, START)
    second = repository.ensure_account(session, START)
    assert first.id == second.id == 1
    assert second.cash == START


def test_amounts_never_lose_precision_to_float(session: Session):
    # 0.1 + 0.2 is 0.30000000000000004 in float; Decimal must stay exact.
    record(session, order_id="a", quantity="0.1", price="0.1", fee="0")
    record(session, order_id="b", quantity="0.2", price="0.1", fee="0")

    held = position(session)
    assert held.quantity == Decimal("0.30000000")
    assert cash(session) == Decimal("9999.97000000")
