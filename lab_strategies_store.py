"""
lab_strategies_store.py — Gestão de estratégias base do Lab Matemático (`lab_strategies.json`)
e recolha paginada de histórico multi-ano (com cache em `market_data.sqlite`).
"""
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

from market_database import MarketDatabase

BASE_DIR = Path(__file__).resolve().parent
_STATE_ENV = os.getenv("OLIMPO_STATE_DIR", "").strip()
STATE_DIR = Path(_STATE_ENV) if _STATE_ENV else BASE_DIR
STATE_DIR.mkdir(parents=True, exist_ok=True)
LAB_STRATEGIES_FILE = STATE_DIR / "lab_strategies.json"
LAB_MARKET_DB_PATH = str(STATE_DIR / "market_data.sqlite")

TOP_10_COINS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
    "BNB/USDT",
    "XRP/USDT",
    "DOGE/USDT",
    "ADA/USDT",
    "AVAX/USDT",
    "LINK/USDT",
    "DOT/USDT",
]


def load_lab_strategies() -> list:
    """Lê todas as estratégias base guardadas pelo Lab Matemático."""
    try:
        if LAB_STRATEGIES_FILE.exists():
            data = json.loads(LAB_STRATEGIES_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def save_lab_strategy(strategy_entry: dict) -> list:
    """Guarda ou atualiza uma estratégia base pelo seu nome único."""
    strategies = load_lab_strategies()
    name = strategy_entry.get("name", "").strip()
    if not name:
        raise ValueError("A estratégia precisa de um nome.")
    strategies = [s for s in strategies if s.get("name") != name]
    strategies.insert(0, strategy_entry)
    LAB_STRATEGIES_FILE.write_text(
        json.dumps(strategies, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return strategies


def delete_lab_strategy(name: str) -> list:
    """Remove uma estratégia guardada pelo nome."""
    strategies = [s for s in load_lab_strategies() if s.get("name") != name]
    LAB_STRATEGIES_FILE.write_text(
        json.dumps(strategies, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return strategies


def _tf_to_ms(timeframe: str) -> int:
    units = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
    unit = timeframe[-1].lower()
    val = int(timeframe[:-1])
    return val * units.get(unit, 3_600_000)


def fetch_historical_range(
    symbol: str,
    timeframe: str,
    start_dt: datetime,
    end_dt: datetime,
    progress_cb=None,
) -> pd.DataFrame:
    """
    Obtém velas OHLCV da Binance para o intervalo [start_dt, end_dt] com paginação
    e cache incremental em `market_data.sqlite`.
    """
    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=timezone.utc)

    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = int(end_dt.timestamp() * 1000)
    step_ms = _tf_to_ms(timeframe)

    db = MarketDatabase(db_path=LAB_MARKET_DB_PATH)
    conn = sqlite3.connect(db.db_path)
    df_cached = pd.read_sql_query(
        """
        SELECT timestamp, open, high, low, close, volume
        FROM ohlcv
        WHERE symbol = ? AND timeframe = ? AND timestamp >= ? AND timestamp <= ?
        ORDER BY timestamp ASC
        """,
        conn,
        params=(symbol, timeframe, start_ms, end_ms),
    )
    conn.close()

    expected_candles = max(1, (end_ms - start_ms) // step_ms)
    # Se já temos >= 95% das velas esperadas em cache, devolvemos logo
    if len(df_cached) >= expected_candles * 0.95:
        df_cached["datetime"] = pd.to_datetime(df_cached["timestamp"], unit="ms")
        df_cached.set_index("datetime", inplace=True)
        return df_cached

    import ccxt
    exchange = ccxt.binance({"enableRateLimit": True})

    cursor_ms = start_ms
    if not df_cached.empty:
        cached_min = int(df_cached["timestamp"].min())
        cached_max = int(df_cached["timestamp"].max())
        # Se o início já está coberto, continuamos a partir do fim em cache
        if cached_min <= start_ms + step_ms * 5:
            cursor_ms = cached_max + step_ms

    batch_rows = []
    max_iters = 150
    iters = 0
    while cursor_ms < end_ms and iters < max_iters:
        iters += 1
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe, since=cursor_ms, limit=1000)
        if not ohlcv:
            break
        filtered = [r for r in ohlcv if r[0] <= end_ms]
        if filtered:
            batch_rows.extend(filtered)
        last_ts = ohlcv[-1][0]
        if last_ts <= cursor_ms:
            break
        cursor_ms = last_ts + step_ms
        if progress_cb:
            pct = min(0.95, (cursor_ms - start_ms) / max(1, end_ms - start_ms))
            progress_cb(pct, len(batch_rows))
        if last_ts >= end_ms:
            break
        time.sleep(0.12)

    if batch_rows:
        df_new = pd.DataFrame(batch_rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df_new = df_new.drop_duplicates(subset=["timestamp"])
        db.upsert_data(symbol, timeframe, df_new)

    conn = sqlite3.connect(db.db_path)
    df_final = pd.read_sql_query(
        """
        SELECT timestamp, open, high, low, close, volume
        FROM ohlcv
        WHERE symbol = ? AND timeframe = ? AND timestamp >= ? AND timestamp <= ?
        ORDER BY timestamp ASC
        """,
        conn,
        params=(symbol, timeframe, start_ms, end_ms),
    )
    conn.close()
    if not df_final.empty:
        df_final["datetime"] = pd.to_datetime(df_final["timestamp"], unit="ms")
        df_final.set_index("datetime", inplace=True)
    return df_final
