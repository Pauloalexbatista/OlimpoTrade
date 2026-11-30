"""
xray_engine.py — Motor de Radiografia Histórica por Picos & Vales (Ciclos ZigZag).
Identifica ciclos lucrativos LONG (fundo -> topo) e SHORT (topo -> fundo) com ganho >= min_profit_pct,
fotografa todas as variáveis nesses pontos e mede quais separam lucro de ruído (50/50).
"""
import numpy as np
import pandas as pd


def detect_profitable_cycles(df: pd.DataFrame, min_profit_pct: float = 1.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Deteta ciclos alternados de Picos e Vales (ZigZag) na série `close`/`price`.
    Cada reversão >= min_profit_pct confirma o extremo anterior e regista o ciclo.
    Devolve (df_long_cycles, df_short_cycles).
    """
    price_col = "close" if "close" in df.columns else "price"
    prices = df[price_col].astype(float).tolist()
    n = len(prices)
    if n < 10:
        return pd.DataFrame(), pd.DataFrame()

    thr = float(min_profit_pct) / 100.0
    pivots = []  # lista de dicts: {"idx": int, "price": float, "type": "LOW" | "HIGH"}

    # Encontrar direção inicial
    trend = 0  # 1 = a subir, -1 = a descer
    ext_idx = 0
    ext_price = prices[0]

    for i in range(1, n):
        p = prices[i]
        if trend == 0:
            if p >= ext_price * (1.0 + thr):
                pivots.append({"idx": ext_idx, "price": ext_price, "type": "LOW"})
                trend = 1
                ext_idx, ext_price = i, p
            elif p <= ext_price * (1.0 - thr):
                pivots.append({"idx": ext_idx, "price": ext_price, "type": "HIGH"})
                trend = -1
                ext_idx, ext_price = i, p
            elif p < ext_price:
                # Atualiza possível fundo inicial antes de confirmar subida
                pass
        elif trend == 1:
            if p > ext_price:
                ext_idx, ext_price = i, p
            elif p <= ext_price * (1.0 - thr):
                pivots.append({"idx": ext_idx, "price": ext_price, "type": "HIGH"})
                trend = -1
                ext_idx, ext_price = i, p
        elif trend == -1:
            if p < ext_price:
                ext_idx, ext_price = i, p
            elif p >= ext_price * (1.0 + thr):
                pivots.append({"idx": ext_idx, "price": ext_price, "type": "LOW"})
                trend = 1
                ext_idx, ext_price = i, p

    # Fechar com o último extremo se tiver movimento suficiente
    if pivots:
        last_p = pivots[-1]
        if trend == 1 and (ext_price - last_p["price"]) / last_p["price"] >= thr:
            pivots.append({"idx": ext_idx, "price": ext_price, "type": "HIGH"})
        elif trend == -1 and (last_p["price"] - ext_price) / last_p["price"] >= thr:
            pivots.append({"idx": ext_idx, "price": ext_price, "type": "LOW"})

    long_rows = []
    short_rows = []
    idx_labels = df.index.tolist()

    for k in range(len(pivots) - 1):
        a, b = pivots[k], pivots[k + 1]
        i0, i1 = a["idx"], b["idx"]
        p0, p1 = a["price"], b["price"]
        if a["type"] == "LOW" and b["type"] == "HIGH":
            gain_pct = (p1 - p0) / p0 * 100.0
            if gain_pct >= min_profit_pct:
                seg = prices[i0 : i1 + 1]
                mae_pct = (min(seg) - p0) / p0 * 100.0  # recuo máximo após entrada
                long_rows.append({
                    "idx_entry": i0,
                    "idx_exit": i1,
                    "time_entry": str(idx_labels[i0]),
                    "time_exit": str(idx_labels[i1]),
                    "price_entry": round(p0, 4),
                    "price_exit": round(p1, 4),
                    "profit_pct": round(gain_pct, 2),
                    "mae_pct": round(mae_pct, 2),
                    "candles": i1 - i0,
                })
        elif a["type"] == "HIGH" and b["type"] == "LOW":
            gain_pct = (p0 - p1) / p0 * 100.0
            if gain_pct >= min_profit_pct:
                seg = prices[i0 : i1 + 1]
                mae_pct = (p0 - max(seg)) / p0 * 100.0
                short_rows.append({
                    "idx_entry": i0,
                    "idx_exit": i1,
                    "time_entry": str(idx_labels[i0]),
                    "time_exit": str(idx_labels[i1]),
                    "price_entry": round(p0, 4),
                    "price_exit": round(p1, 4),
                    "profit_pct": round(gain_pct, 2),
                    "mae_pct": round(mae_pct, 2),
                    "candles": i1 - i0,
                })

    return pd.DataFrame(long_rows), pd.DataFrame(short_rows)


def compute_all_variables(
    df: pd.DataFrame,
    p2: int = 5,
    p3: int = 13,
    p4: int = 21,
    p5: int = 55,
    p6: int = 144,
) -> pd.DataFrame:
    """Calcula todas as variáveis técnicas usadas nas estratégias do OlimpoTrade."""
    out = df.copy()
    if "close" not in out.columns and "price" in out.columns:
        out["close"] = out["price"]
    close = out["close"].astype(float)
    high = out["high"].astype(float) if "high" in out.columns else close
    low = out["low"].astype(float) if "low" in out.columns else close
    vol = out["volume"].astype(float) if "volume" in out.columns else pd.Series(1.0, index=out.index)

    out[f"sma_{p2}"] = close.rolling(p2).mean()
    out[f"sma_{p3}"] = close.rolling(p3).mean()
    out[f"sma_{p4}"] = close.rolling(p4).mean()
    out[f"sma_{p5}"] = close.rolling(p5).mean()
    out[f"sma_{p6}"] = close.rolling(p6).mean()

    smas = [f"sma_{p2}", f"sma_{p3}", f"sma_{p4}", f"sma_{p5}", f"sma_{p6}"]
    avg_sma = out[smas].mean(axis=1)
    out["Stretching (%)"] = out[smas].sub(avg_sma, axis=0).abs().mean(axis=1).div(avg_sma + 1e-9).mul(100.0)
    out["Compressão Mola (%)"] = out[smas].std(axis=1).div(avg_sma + 1e-9).mul(100.0)
    out["Sep P2-P3 (%)"] = (out[f"sma_{p2}"] - out[f"sma_{p3}"]).abs().div(out[f"sma_{p3}"] + 1e-9).mul(100.0)
    out["Disp. P2-P6 (%)"] = (out[f"sma_{p2}"] - out[f"sma_{p6}"]).div(out[f"sma_{p6}"] + 1e-9).mul(100.0)
    out["Velocidade (%)"] = out[f"sma_{p2}"].pct_change() * 100.0
    out["Aceleração"] = out["Velocidade (%)"].diff()

    # RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / (loss + 1e-9)
    out["RSI (14)"] = 100.0 - (100.0 / (1.0 + rs))

    # Bollinger Position % (0% = banda inferior, 100% = banda superior)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    out["BB Pos (%)"] = ((close - (bb_mid - 2.0 * bb_std)) / (4.0 * bb_std + 1e-9)) * 100.0

    # MACD Histograma (%)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_sig = macd_line.ewm(span=9, adjust=False).mean()
    out["MACD Hist (%)"] = ((macd_line - macd_sig) / (close + 1e-9)) * 100.0

    # ATR %
    tr = np.maximum(high - low, np.maximum((high - close.shift()).abs(), (low - close.shift()).abs()))
    out["ATR (%)"] = (tr.rolling(14).mean() / (close + 1e-9)) * 100.0

    # Volume Ratio
    vol_ma = vol.rolling(20).mean()
    out["Vol Ratio (x)"] = np.where(vol_ma > 0, vol / (vol_ma + 1e-9), 1.0)

    # ADX(14)
    try:
        import ta
        out["ADX (14)"] = ta.trend.ADXIndicator(high=high, low=low, close=close, window=14).adx()
    except Exception:
        out["ADX (14)"] = 20.0

    # 5 novas variáveis estruturais e de price-action
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    out["Dist. SMA50 (%)"] = ((close - sma50) / (sma50 + 1e-9)) * 100.0
    out["Dist. SMA200 (%)"] = ((close - sma200) / (sma200 + 1e-9)) * 100.0
    out["EMA9 vs EMA21 (%)"] = ((ema9 - ema21) / (ema21 + 1e-9)) * 100.0
    if "open" in out.columns:
        op = out["open"].astype(float)
        out["Corpo Vela (%)"] = ((close - op) / (op + 1e-9)) * 100.0
    else:
        out["Corpo Vela (%)"] = close.pct_change() * 100.0
    low24 = low.rolling(24).min()
    high24 = high.rolling(24).max()
    out["Range 24v (%)"] = ((close - low24) / (high24 - low24 + 1e-9)) * 100.0

    return out


VAR_COLUMNS = [
    "RSI (14)",
    "BB Pos (%)",
    "Range 24v (%)",
    "ADX (14)",
    "MACD Hist (%)",
    "Sep P2-P3 (%)",
    "Disp. P2-P6 (%)",
    "Dist. SMA50 (%)",
    "Dist. SMA200 (%)",
    "EMA9 vs EMA21 (%)",
    "Stretching (%)",
    "Compressão Mola (%)",
    "Velocidade (%)",
    "Aceleração",
    "Corpo Vela (%)",
    "ATR (%)",
    "Vol Ratio (x)",
]


def analyze_cycle_sl_tp_ts(df_vars: pd.DataFrame, cycles_df: pd.DataFrame) -> dict:
    """Calcula estatísticas de SL, TP, TS e Duração a partir de todos os ciclos detetados."""
    if cycles_df.empty or df_vars.empty:
        return {}
    idxs = [int(i) for i in cycles_df["idx_entry"].tolist() if 0 <= int(i) < len(df_vars)]
    atr_med = float(df_vars.iloc[idxs]["ATR (%)"].median()) if (idxs and "ATR (%)" in df_vars.columns) else 0.75
    if pd.isna(atr_med) or atr_med <= 0:
        atr_med = 0.75
    profits = cycles_df["profit_pct"].astype(float)
    candles = cycles_df["candles"].astype(float)
    sl_sug = round(max(2.0, min(6.0, atr_med * 3.2)), 2)
    tp_med = round(float(profits.median()), 2)
    tp_p75 = round(float(np.percentile(profits, 75)), 2)
    tp_sug = round(max(3.5, tp_med * 1.3), 2)
    ts_sug = round(max(1.2, sl_sug * 0.6), 2)
    return {
        "atr_med": round(atr_med, 3),
        "sl_sug": sl_sug,
        "tp_med": tp_med,
        "tp_p75": tp_p75,
        "tp_sug": tp_sug,
        "ts_sug": ts_sug,
        "rr_ratio": round(tp_sug / sl_sug, 2) if sl_sug > 0 else 0.0,
        "dur_med": int(candles.median()),
        "dur_p80": int(np.percentile(candles, 80)),
    }


def analyze_xray_rules(df_vars: pd.DataFrame, cycles_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compara a distribuição de cada variável nos pontos de entrada dos ciclos lucrativos
    contra a distribuição global do mercado (baseline), calculando a Faixa 80% [P10, P90]
    e o poder de separação (Lift) para distinguir Regras Fortes de Ruído (50/50).
    """
    if cycles_df.empty or df_vars.empty:
        return pd.DataFrame()

    entry_idxs = [int(i) for i in cycles_df["idx_entry"].tolist() if 0 <= int(i) < len(df_vars)]
    if not entry_idxs:
        return pd.DataFrame()

    df_entries = df_vars.iloc[entry_idxs]
    rows = []

    for col in VAR_COLUMNS:
        if col not in df_vars.columns:
            continue
        s_all = df_vars[col].dropna()
        s_ent = df_entries[col].dropna()
        if len(s_ent) < 3 or len(s_all) < 20:
            continue

        p10, p20, p50, p80, p90 = np.percentile(s_ent, [10, 20, 50, 80, 90])
        mkt_p50 = float(np.median(s_all))

        # % das entradas na faixa [p10, p90] (~80%) vs % do mercado nessa mesma faixa
        ent_in_band = float(((s_ent >= p10) & (s_ent <= p90)).mean() * 100.0)
        mkt_in_band = float(((s_all >= p10) & (s_all <= p90)).mean() * 100.0)
        lift = ent_in_band - mkt_in_band

        if lift >= 20.0:
            verdict = "🔥 Regra Forte"
        elif lift >= 10.0:
            verdict = "🟡 Útil"
        else:
            verdict = "⚪ Ruído (50/50)"

        rows.append({
            "Variável": col,
            "Mediana Lucro": round(float(p50), 3),
            "Mediana Mercado": round(mkt_p50, 3),
            "Faixa 80% (Mín)": round(float(p10), 3),
            "Faixa 80% (Máx)": round(float(p90), 3),
            "Faixa 60% (Mín)": round(float(p20), 3),
            "Faixa 60% (Máx)": round(float(p80), 3),
            "% nos Lucros": round(ent_in_band, 1),
            "% no Mercado": round(mkt_in_band, 1),
            "Separação (Lift)": round(lift, 1),
            "Veredicto": verdict,
        })

    df_res = pd.DataFrame(rows)
    if not df_res.empty:
        df_res = df_res.sort_values("Separação (Lift)", ascending=False).reset_index(drop=True)
    return df_res
