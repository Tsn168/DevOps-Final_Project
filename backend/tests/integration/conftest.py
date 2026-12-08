"""Shared harness for the cross-service integration tests.

Each service is started as its own ``uvicorn`` subprocess and the tests talk to
it over real HTTP, exactly like Jenkins does against ``docker compose up``.
They must run out-of-process because every service is packaged as ``app`` --
importing two of them into one interpreter would collide.

Only the *exchange* is faked (``fake_exchange_app.py``): everything else is the
real service, its real database and its real HTTP parsing.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest

BACKEND = Path(__file__).resolve().parents[2]
SERVICES = BACKEND / "services"
HERE = Path(__file__).resolve().parent

STARTUP_TIMEOUT_SECONDS = 45.0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_health(base_url: str, process: subprocess.Popen[bytes], log_path: Path) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"{base_url} exited with code {process.returncode}:\n{log_path.read_text()[-4000:]}"
            )
        try:
            if httpx.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"{base_url} did not become healthy:\n{log_path.read_text()[-4000:]}")


@contextmanager
def run_process(
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    name: str,
    log_dir: Path,
) -> Iterator[str]:
    """Runs a command until ``/health`` answers; yields its base URL."""
    port = free_port()
    full_env = {**os.environ, "PYTHONPATH": str(cwd), "PORT": str(port), **env}
    full_args = [arg.format(port=port) for arg in args]
    log_path = log_dir / f"{name}.log"
    log_file = log_path.open("wb")
    process = subprocess.Popen(
        [sys.executable, *full_args],
        cwd=cwd,
        env=full_env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_health(base_url, process, log_path)
        yield base_url
    finally:
        process.terminate()
        try:
            
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            process.kill()
            process.wait(timeout=5)
        log_file.close()


def service_args(module: str = "app.main:app") -> list[str]:
    return ["-m", "uvicorn", module, "--host", "127.0.0.1", "--port", "{port}", "--log-level", "warning"]


@pytest.fixture(scope="session")
def log_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("integration-logs")


@pytest.fixture(scope="session")
def db_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("integration-db")


@pytest.fixture(scope="session")
def market_data(log_dir: Path, db_dir: Path) -> Iterator[str]:
    """Market Data with a deterministic fake exchange (26 candles: 25 x 100, then 110)."""
    with run_process(
        ["-m", "fake_exchange_app"],
        cwd=HERE,
        env={
            "MARKETDATA_DATABASE_URL": f"sqlite+aiosqlite:///{db_dir / 'marketdata.db'}",
            "MARKETDATA_SYMBOLS": "BTC/USDT,ETH/USDT",
            "MARKETDATA_POLL_INTERVAL_SECONDS": "0.5",
            "MARKETDATA_REQUEST_TIMEOUT_SECONDS": "2",
            "MARKETDATA_RETRIES": "0",
            "PYTHONPATH": f"{HERE}{os.pathsep}{SERVICES / 'marketdata'}",
        },
        name="marketdata",
        log_dir=log_dir,
    ) as url:
        # The poller stores the price a moment after startup; Trading needs it.
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if httpx.get(f"{url}/prices/BTC/USDT", timeout=1.0).status_code == 200:
                break
            time.sleep(0.2)
        yield url


@pytest.fixture(scope="session")
def portfolio(log_dir: Path, db_dir: Path, market_data: str) -> Iterator[str]:
    with run_process(
        service_args(),
        cwd=SERVICES / "portfolio",
        env={
            "PORTFOLIO_DATABASE_URL": f"sqlite:///{db_dir / 'portfolio.db'}",
            "PORTFOLIO_MARKET_DATA_URL": market_data,
            "PORTFOLIO_HTTP_RETRIES": "1",
        },
        name="portfolio",
        log_dir=log_dir,
    ) as url:
        yield url


@pytest.fixture(scope="session")
def trading(log_dir: Path, db_dir: Path, market_data: str, portfolio: str) -> Iterator[str]:
    with run_process(
        service_args(),
        cwd=SERVICES / "trading",
        env={
            "TRADING_DATABASE_URL": f"sqlite:///{db_dir / 'trading.db'}",
            "TRADING_MARKET_DATA_URL": market_data,
            "TRADING_PORTFOLIO_URL": portfolio,
            "TRADING_RABBITMQ_URL": "",
            "TRADING_HTTP_RETRIES": "1",
        },
        name="trading",
        log_dir=log_dir,
    ) as url:
        yield url


@pytest.fixture(scope="session")
def strategy(log_dir: Path, db_dir: Path, market_data: str, trading: str) -> Iterator[str]:
    with run_process(
        service_args(),
        cwd=SERVICES / "strategy",
        env={
            "STRATEGY_DATABASE_URL": f"sqlite:///{db_dir / 'strategy.db'}",
            "STRATEGY_MARKET_DATA_URL": market_data,
            "STRATEGY_TRADING_URL": trading,
            "STRATEGY_START_SCHEDULER": "false",
            "STRATEGY_RABBITMQ_URL": "",
            "STRATEGY_HTTP_RETRIES": "1",
        },
        name="strategy",
        log_dir=log_dir,
    ) as url:
        yield url
