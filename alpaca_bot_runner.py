"""
alpaca_bot_runner.py — Motor partilhado 24h entre a Sala de Controlo (UI) e o serviço VPS (main.py).
Guarda o estado e o histórico CSV numa pasta partilhada (OLIMPO_STATE_DIR ou raiz do projeto).
"""
import csv
import json
import os
from pathlib import Path
import pandas as pd


def get_state_dir() -> Path:
    env_dir = os.getenv("OLIMPO_STATE_DIR", "").strip()
    base = Path(env_dir) if env_dir else Path(__file__).resolve().parent
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_state_file() -> Path:
    return get_state_dir() / "alpaca_bot_state.json"


def get_checks_csv_file() -> Path:
    return get_state_dir() / "alpaca_market_checks.csv"


def get_sim_trades_file() -> Path:
    return get_state_dir() / "alpaca_sim_trades.csv"


def get_sim_profiles_file() -> Path:
    return get_state_dir() / "alpaca_sim_profiles.json"


def load_sim_profiles() -> list[dict]:
    path = get_sim_profiles_file()
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def save_sim_profile(cfg: dict) -> None:
    """Guarda ou atualiza a ficha técnica de uma simulação em alpaca_sim_profiles.json."""
    sim_id = cfg.get("sim_id")
    if not sim_id:
        return
    profiles = load_sim_profiles()
    snapshot = {
        "sim_id": sim_id,
        "started_at_utc": cfg.get("started_at_utc", ""),
        "ended_at_utc": cfg.get("ended_at_utc", ""),
        "enabled": bool(cfg.get("enabled", False)),
        "sim_mode": bool(cfg.get("sim_mode", True)),
        "symbol": cfg.get("symbol", ""),
        "timeframe": cfg.get("timeframe", "5m"),
        "strategy": cfg.get("strategy", ""),
        "capital": float(cfg.get("capital", 0.0) or 0.0),
        "interval": int(cfg.get("interval", 60) or 60),
        "p2": int(cfg.get("p2", 5) or 5),
        "p3": int(cfg.get("p3", 13) or 13),
        "p4": int(cfg.get("p4", 21) or 21),
        "p5": int(cfg.get("p5", 55) or 55),
        "p6": int(cfg.get("p6", 144) or 144),
        "sl_pct": float(cfg.get("sl_pct", 0.0) or 0.0),
        "tp_pct": float(cfg.get("tp_pct", 0.0) or 0.0),
        "ts_pct": float(cfg.get("ts_pct", 0.0) or 0.0),
        "min_p2_p3_pct": float(cfg.get("min_p2_p3_pct", 0.15) or 0.0),
        "adx_threshold": float(cfg.get("adx_threshold", 27.0) or 27.0),
        "cooldown_min": float(cfg.get("cooldown_min", 15.0) or 0.0),
        "fee_pct": float(cfg.get("fee_pct", 0.1) or 0.0),
        "slip_pct": float(cfg.get("slip_pct", 0.05) or 0.0),
        "sim_trades_count": int(cfg.get("sim_trades_count", 0) or 0),
        "sim_wins": int(cfg.get("sim_wins", 0) or 0),
        "sim_total_pnl_usd": float(cfg.get("sim_total_pnl_usd", 0.0) or 0.0),
    }
    idx = next((i for i, p in enumerate(profiles) if p.get("sim_id") == sim_id), None)
    if idx is not None:
        profiles[idx] = snapshot
    else:
        profiles.append(snapshot)
    get_sim_profiles_file().write_text(json.dumps(profiles[-50:], indent=2, ensure_ascii=False), encoding="utf-8")


def append_sim_trade_log(row: dict) -> None:
    log_path = get_sim_trades_file()
    fieldnames = [
        "entry_time_utc", "exit_time_utc", "symbol", "strategy",
        "capital", "entry_price", "exit_price", "pnl_pct", "pnl_usd", "exit_reason",
    ]
    file_exists = log_path.exists()
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in fieldnames})


def _close_sim_position(cfg: dict, sim_pos: dict, current_price: float, now_utc, reason: str) -> tuple[float, float]:
    """Fecha a posição simulada (descontando taxas e slippage de entrada+saída), regista o trade em CSV e atualiza os totais em cfg."""
    entry_p = float(sim_pos["entry_price"])
    pos_cap = float(sim_pos["capital"])
    fee_pct = float(cfg.get("fee_pct", 0.1) or 0.0)
    slip_pct = float(cfg.get("slip_pct", 0.05) or 0.0)
    gross_pct = (current_price - entry_p) / entry_p * 100.0
    pnl_pct = gross_pct - (2.0 * (fee_pct + slip_pct))
    pnl_usd = pos_cap * (pnl_pct / 100.0)
    append_sim_trade_log({
        "entry_time_utc": sim_pos.get("entry_time_utc", ""),
        "exit_time_utc": now_utc.isoformat(),
        "symbol": cfg["symbol"],
        "strategy": cfg["strategy"],
        "capital": round(pos_cap, 2),
        "entry_price": round(entry_p, 6),
        "exit_price": round(current_price, 6),
        "pnl_pct": round(pnl_pct, 4),
        "pnl_usd": round(pnl_usd, 4),
        "exit_reason": reason,
    })
    cfg["sim_total_pnl_usd"] = round(float(cfg.get("sim_total_pnl_usd", 0.0) or 0.0) + pnl_usd, 4)
    cfg["sim_trades_count"] = int(cfg.get("sim_trades_count", 0) or 0) + 1
    if pnl_usd > 0:
        cfg["sim_wins"] = int(cfg.get("sim_wins", 0) or 0) + 1
    cfg["sim_position"] = None
    cfg["last_exit_utc"] = now_utc.isoformat()
    cfg["last_signal"] = "SELL"
    return pnl_usd, pnl_pct


def read_bot_state() -> dict:
    path = get_state_file()
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def write_bot_state(state: dict) -> None:
    path = get_state_file()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def append_market_check_log(row: dict) -> None:
    log_path = get_checks_csv_file()
    fieldnames = [
        "timestamp_utc", "timestamp_local", "weekday", "hour_utc",
        "symbol", "market_type", "market_open", "timeframe",
        "last_candle_utc", "price", "p2", "p3", "p4", "p5", "p6",
        "signal", "order_action", "notes",
    ]
    file_exists = log_path.exists()
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in fieldnames})


def compute_signal_for_df(
    df: pd.DataFrame,
    strategy: str,
    p2: int,
    p3: int,
    p4: int,
    p5: int,
    p6: int,
    min_p2_p3_pct: float = 0.15,
):
    """Calcula médias P2..P6 e devolve 'BUY', 'SELL' ou None."""
    df["P2"] = df["close"].rolling(p2).mean()
    df["P3"] = df["close"].rolling(p3).mean()
    df["P4"] = df["close"].rolling(p4).mean()
    df["P5"] = df["close"].rolling(p5).mean()
    df["P6"] = df["close"].rolling(p6).mean()

    last = df.iloc[-1]
    prev = df.iloc[-2]
    current_price = float(last["close"])
    signal = None

    if "Camaleão" in strategy:
        from strategy import StrategyFactory as _SF
        _df_s = df.copy()
        if "high" not in _df_s.columns:
            _df_s["high"] = _df_s["close"]
        if "low" not in _df_s.columns:
            _df_s["low"] = _df_s["close"]
        _cam_strat = _SF.get_strategy({
            "STRATEGY_TYPE": "CAMALEAO_ADX",
            "ADX_THRESHOLD": 27.0,
            "SHORT_WINDOW": p2,
            "P3_WINDOW": p3,
            "LONG_WINDOW": p4,
            "MIN_P2_P3_PCT": float(min_p2_p3_pct or 0.15),
        })
        _res_cam = _cam_strat.generate_signal(_df_s)
        if _res_cam.get("action") in ("BUY", "SELL"):
            signal = _res_cam["action"]
    elif "Reversão à Média" in strategy or "Bollinger" in strategy:
        bb_mid = float(df["close"].iloc[-20:].mean())
        bb_std = float(df["close"].iloc[-20:].std())
        bb_low = bb_mid - 2.0 * bb_std
        bb_high = bb_mid + 2.0 * bb_std
        delta = df["close"].diff()
        gain = delta.clip(lower=0).rolling(14).mean().iloc[-1]
        loss = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
        rsi_val = 100.0 - (100.0 / (1.0 + (gain / loss))) if loss and loss > 0 else 50.0
        if current_price <= bb_low * 1.002 and rsi_val <= 35.0:
            signal = "BUY"
        elif current_price >= bb_high or rsi_val >= 65.0 or (current_price >= bb_mid and rsi_val >= 55.0):
            signal = "SELL"
    elif "Lagarta" in strategy or "Linha Solitária" in strategy:
        if prev["P2"] <= prev["P4"] and last["P2"] > last["P4"]:
            signal = "BUY"
        elif prev["P2"] >= prev["P4"] and last["P2"] < last["P4"]:
            signal = "SELL"
    elif "Camadas" in strategy:
        if prev["P2"] <= prev["P3"] and last["P2"] > last["P3"] and last["P4"] > last["P5"]:
            signal = "BUY"
        elif prev["P2"] >= prev["P3"] and last["P2"] < last["P3"] and last["P4"] < last["P5"]:
            signal = "SELL"
    elif "Cérebro" in strategy or "IA" in strategy:
        if last["P2"] > last["P3"] > last["P4"] > last["P5"]:
            signal = "BUY"
        elif last["P2"] < last["P3"] < last["P4"] < last["P5"]:
            signal = "SELL"
    else:
        if prev["P2"] <= prev["P4"] and last["P2"] > last["P4"]:
            signal = "BUY"
        elif prev["P2"] >= prev["P4"] and last["P2"] < last["P4"]:
            signal = "SELL"

    return signal


def run_alpaca_paper_cycle(cfg: dict) -> tuple:
    """Executa 1 ciclo completo do bot Alpaca (usado pelo serviço 24h em main.py)."""
    from alpaca_connector import get_ohlcv, SYMBOL_MAP, get_market_clock, place_order, close_position, get_positions

    symbol = cfg["symbol"]
    p2, p3, p4, p5, p6 = int(cfg["p2"]), int(cfg["p3"]), int(cfg["p4"]), int(cfg["p5"]), int(cfg["p6"])
    capital = float(cfg["capital"])
    strategy = cfg["strategy"]
    min_p2_p3 = float(cfg.get("min_p2_p3_pct", 0.15))
    last_signal = cfg.get("last_signal")

    now_utc = pd.Timestamp.now(tz="UTC")
    now_local = pd.Timestamp.now()
    now_str = now_local.strftime("%H:%M:%S")
    alpaca_sym = SYMBOL_MAP.get(symbol, symbol.replace("/USDT", "/USD"))
    is_crypto = "/" in alpaca_sym
    market_type = "CRYPTO" if is_crypto else "US_STOCK"
    try:
        market_open = True if is_crypto else bool(get_market_clock()["is_open"])
    except Exception:
        market_open = is_crypto

    df = get_ohlcv(symbol, timeframe="5m", limit=max(p6 * 2, 100))
    if df is None or df.empty or len(df) < p6:
        msg = f"[{now_str}] ⚠️ Dados insuficientes para {symbol} ({len(df) if df is not None else 0} velas)"
        append_market_check_log({
            "timestamp_utc": now_utc.isoformat(),
            "timestamp_local": now_local.strftime("%Y-%m-%d %H:%M:%S"),
            "weekday": now_utc.strftime("%A"),
            "hour_utc": now_utc.hour,
            "symbol": symbol,
            "market_type": market_type,
            "market_open": market_open,
            "timeframe": "5m",
            "signal": "HOLD",
            "order_action": "NONE",
            "notes": msg,
        })
        return None, {"status": "warn", "message": msg}

    signal = compute_signal_for_df(df, strategy, p2, p3, p4, p5, p6, min_p2_p3)
    last = df.iloc[-1]
    current_price = float(last["close"])
    sim_mode = cfg.get("sim_mode", True)
    sl_pct = float(cfg.get("sl_pct", 0.0) or 0.0)
    tp_pct = float(cfg.get("tp_pct", 1.0) or 0.0)
    ts_pct = float(cfg.get("ts_pct", 0.0) or 0.0)
    fee_pct = float(cfg.get("fee_pct", 0.1) or 0.0)
    slip_pct = float(cfg.get("slip_pct", 0.05) or 0.0)
    cooldown_min = float(cfg.get("cooldown_min", 15.0) or 0.0)
    order_action = "NONE"
    notes = f"Monitorizado (ultimo sinal: {last_signal or 'nenhum'})"

    if sim_mode:
        sim_pos = cfg.get("sim_position")
        # Verificar Stop Loss, Take Profit e Trailing Stop em posição simulada aberta
        if sim_pos:
            entry_p = float(sim_pos["entry_price"])
            highest_p = max(float(sim_pos.get("highest_price") or entry_p), current_price)
            sim_pos["highest_price"] = round(highest_p, 6)
            unrealized_pct = (current_price - entry_p) / entry_p * 100.0
            drop_from_peak_pct = (highest_p - current_price) / highest_p * 100.0 if highest_p > 0 else 0.0
            if sl_pct > 0 and unrealized_pct <= -sl_pct:
                pnl_usd, pnl_pct = _close_sim_position(cfg, sim_pos, current_price, now_utc, "STOP_LOSS")
                order_action = "SIM_SL"
                notes = f"[{now_str}] 🛑 [SIM] STOP LOSS {symbol} @ ${current_price:.2f} | P&L líq.: {pnl_usd:+.2f}$ ({pnl_pct:+.2f}%)"
                sim_pos = None
            elif tp_pct > 0 and unrealized_pct >= tp_pct:
                pnl_usd, pnl_pct = _close_sim_position(cfg, sim_pos, current_price, now_utc, "TAKE_PROFIT")
                order_action = "SIM_TP"
                notes = f"[{now_str}] 🎯 [SIM] TAKE PROFIT {symbol} @ ${current_price:.2f} | P&L líq.: {pnl_usd:+.2f}$ ({pnl_pct:+.2f}%)"
                sim_pos = None
            elif ts_pct > 0 and unrealized_pct > 0 and drop_from_peak_pct >= ts_pct:
                pnl_usd, pnl_pct = _close_sim_position(cfg, sim_pos, current_price, now_utc, "TRAILING_STOP")
                order_action = "SIM_TS"
                notes = f"[{now_str}] 🛡️ [SIM] TRAILING STOP {symbol} @ ${current_price:.2f} (pico ${highest_p:.2f}) | P&L líq.: {pnl_usd:+.2f}$ ({pnl_pct:+.2f}%)"
                sim_pos = None

        if order_action == "NONE" and signal and signal != last_signal:
            if signal == "BUY":
                in_cooldown = False
                if cooldown_min > 0 and cfg.get("last_exit_utc"):
                    try:
                        elapsed_min = (now_utc - pd.Timestamp(cfg["last_exit_utc"])).total_seconds() / 60.0
                        in_cooldown = elapsed_min < cooldown_min
                    except Exception:
                        in_cooldown = False
                if not sim_pos and not in_cooldown:
                    cfg["sim_position"] = {
                        "symbol": symbol,
                        "entry_price": round(current_price, 6),
                        "highest_price": round(current_price, 6),
                        "capital": round(capital, 2),
                        "qty": round(capital / current_price, 8) if current_price > 0 else 0.0,
                        "entry_time_utc": now_utc.isoformat(),
                    }
                    order_action = "SIM_BUY"
                    notes = f"[{now_str}] 🟢 [SIM] BUY {symbol} ${capital:.2f} @ ${current_price:.2f}"
                    cfg["last_signal"] = "BUY"
                elif in_cooldown:
                    notes = f"[{now_str}] ⏳ [SIM] BUY em cooldown ({cooldown_min:.0f}m após saída)"
                else:
                    notes = f"[{now_str}] 🟡 [SIM] BUY ignorado (posição já aberta @ ${float(sim_pos['entry_price']):.2f})"
                    cfg["last_signal"] = "BUY"
            else:
                if sim_pos:
                    pnl_usd, pnl_pct = _close_sim_position(cfg, sim_pos, current_price, now_utc, "SELL")
                    order_action = "SIM_SELL"
                    notes = f"[{now_str}] 🔴 [SIM] SELL {symbol} @ ${current_price:.2f} | P&L líq.: {pnl_usd:+.2f}$ ({pnl_pct:+.2f}%)"
                else:
                    order_action = "SELL_NO_POS"
                    notes = f"[{now_str}] ⚪ [SIM] Sinal SELL mas sem posição aberta."
                cfg["last_signal"] = "SELL"
        elif order_action == "NONE" and sim_pos:
            entry_p = float(sim_pos["entry_price"])
            pos_cap = float(sim_pos["capital"])
            pnl_pct = (current_price - entry_p) / entry_p * 100.0 - (2.0 * (fee_pct + slip_pct))
            pnl_usd = pos_cap * (pnl_pct / 100.0)
            notes = f"[SIM] Aberta @ ${entry_p:.2f} | P&L líq.: {pnl_usd:+.2f}$ ({pnl_pct:+.2f}%)"
    elif signal and signal != last_signal:
        try:
            if signal == "BUY":
                result = place_order(symbol, "buy", qty=None, notional=capital)
                notes = f"[{now_str}] 🟢 BUY {symbol} ~${capital:.0f} @ ${current_price:.2f} | ID: {result['id'][:8]}..."
                order_action = "BUY_SUBMITTED"
            else:
                positions = get_positions()
                has_pos = any(p["symbol"] == alpaca_sym for p in positions)
                if has_pos:
                    close_position(symbol)
                    notes = f"[{now_str}] 🔴 SELL/CLOSE {symbol} @ ${current_price:.2f}"
                    order_action = "CLOSE_SUBMITTED"
                else:
                    notes = f"[{now_str}] ⚪ Sinal SELL mas sem posição aberta."
                    order_action = "SELL_NO_POS"
            cfg["last_signal"] = signal
        except Exception as e:
            notes = f"[{now_str}] ❌ Erro ao executar ordem: {e}"
            order_action = "ORDER_ERROR"
            if "40010001" in str(e) or "not allowed" in str(e).lower():
                cfg["last_signal"] = signal

    cfg["last_run_utc"] = now_utc.isoformat()
    cfg["last_price"] = round(current_price, 6)
    cfg["last_message"] = notes
    write_bot_state(cfg)
    save_sim_profile(cfg)

    append_market_check_log({
        "timestamp_utc": now_utc.isoformat(),
        "timestamp_local": now_local.strftime("%Y-%m-%d %H:%M:%S"),
        "weekday": now_utc.strftime("%A"),
        "hour_utc": now_utc.hour,
        "symbol": symbol,
        "market_type": market_type,
        "market_open": market_open,
        "timeframe": "5m",
        "last_candle_utc": str(df.index[-1]),
        "price": round(current_price, 6),
        "p2": round(float(last["P2"]), 6) if pd.notna(last["P2"]) else "",
        "p3": round(float(last["P3"]), 6) if pd.notna(last["P3"]) else "",
        "p4": round(float(last["P4"]), 6) if pd.notna(last["P4"]) else "",
        "p5": round(float(last["P5"]), 6) if pd.notna(last["P5"]) else "",
        "p6": round(float(last["P6"]), 6) if pd.notna(last["P6"]) else "",
        "signal": signal or "HOLD",
        "order_action": order_action,
        "notes": notes,
    })

    return df, {"status": "ok", "signal": signal, "price": current_price, "message": notes}
