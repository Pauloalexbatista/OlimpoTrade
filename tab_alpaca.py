"""
Tab Alpaca — Deploy & Monitor Paper Trading no OlimpoTrade.
"""
import streamlit as st
import pandas as pd


def render():
    # CSS compacto estilo Sala de Controlo (métricas e espaçamentos mais pequenos)
    st.markdown("""<style>
    div[data-testid="stMetric"] { padding: 4px 8px !important; }
    div[data-testid="stMetric"] label { font-size: 0.72rem !important; }
    div[data-testid="stMetricValue"] { font-size: 1.05rem !important; }
    div[data-testid="stMetricDelta"] { font-size: 0.70rem !important; }
    </style>""", unsafe_allow_html=True)

    # ── Barra de topo compacta: Título + Ligação Automática ─────────────────────
    col_title, col_status, col_btn = st.columns([2.0, 3.0, 1.0])
    with col_title:
        st.markdown("#### 🎛️ Sala de Controlo — Alpaca")
    with col_btn:
        test_btn = st.button("🔄 Atualizar", use_container_width=True)

    # Liga automaticamente à Alpaca ao abrir (não perde após F5)
    try:
        from alpaca_connector import test_connection
        if test_btn or not st.session_state.get("alpaca_connected"):
            ok, msg = test_connection()
            st.session_state.alpaca_connected = bool(ok)
            st.session_state.alpaca_status_msg = msg
        with col_status:
            if st.session_state.get("alpaca_connected"):
                st.success(st.session_state.get("alpaca_status_msg", "Ligado"))
            else:
                st.error(st.session_state.get("alpaca_status_msg", "Desligado"))
    except ImportError:
        with col_status:
            st.error("❌ alpaca_connector.py não encontrado.")
        return

    if not st.session_state.get("alpaca_connected"):
        st.info("Verifica as chaves `ALPACA_API_KEY` / `ALPACA_SECRET_KEY` nas variáveis de ambiente.")
        _show_env_help()
        return

    from alpaca_connector import get_account, get_positions, get_orders, get_market_clock, SYMBOL_MAP
    from alpaca_bot_runner import read_bot_state, write_bot_state

    # ── Faixa única compacta: Mercados + Conta ─────────────────────────────────
    _render_compact_status_bar(get_market_clock, get_account)

    # ── Controlo do Bot Automático (1 linha) ───────────────────────────────────
    all_syms = list(SYMBOL_MAP.keys())
    default_i = all_syms.index("SPY") if "SPY" in all_syms else 0
    strategies = [
        "🦎 Camaleão ADX (3 Mercados — Lateral + Tendência)",
        "SMA Cruzamento (Curta/Longa)",
        "🎯 Reversão à Média (Bollinger + RSI)",
        "Lagarta (Todas as Linhas)",
        "Linha Solitária",
        "Média Camadas (Duas Linhas)",
        "Cérebro de Consenso (IA)",
    ]
    interval_options = [10, 30, 60, 120, 300, 600, 900, 1800, 3600]

    col_b1, col_b2, col_b3, col_b4, col_b5, col_b6 = st.columns([1.0, 2.0, 0.85, 0.75, 0.9, 0.9])
    with col_b1:
        bot_symbol = st.selectbox("Ativo", all_syms, index=default_i, key="alpaca_bot_sym")
    with col_b2:
        bot_strategy = st.selectbox("Estratégia", strategies, key="alpaca_bot_strategy")
    with col_b3:
        bot_capital = st.number_input("Capital ($)", min_value=10.0, max_value=10000.0,
                                      value=100.0, step=10.0, key="alpaca_bot_capital")
    with col_b4:
        interval_sec = st.selectbox(
            "Ciclo",
            options=interval_options,
            index=2,
            format_func=lambda x: f"{x}s" if x < 60 else f"{x//60}m" if x < 3600 else "1h",
            key="alpaca_interval",
        )

    p2 = int(st.session_state.get("tg_p2", 5))
    p3 = int(st.session_state.get("tg_p3", 13))
    p4 = int(st.session_state.get("tg_p4", 21))
    p5 = int(st.session_state.get("tg_p5", 55))
    p6 = int(st.session_state.get("tg_p6", 144))
    sl_pct = float(st.session_state.get("tg_sl_pct", 1.2) or 0.0) if st.session_state.get("tg_sl_pct_active", True) else 0.0
    tp_pct = float(st.session_state.get("tg_tp_pct", 1.5) or 0.0) if st.session_state.get("tg_tp_pct_active", True) else 0.0
    ts_pct = float(st.session_state.get("tg_ts_pct", 1.0) or 0.0) if st.session_state.get("tg_ts_pct_active", True) else 0.0
    min_p2_p3_pct = float(st.session_state.get("tg_min_p2_p3_pct", 0.15) or 0.0)
    fee_pct = float(st.session_state.get("fee_pct_val", 0.1) or 0.0)
    slip_pct = float(st.session_state.get("slippage_pct_val", 0.05) or 0.0)

    bot_state = read_bot_state()
    is_bot_running = bool(bot_state.get("enabled", False))
    if "alpaca_bot_log" not in st.session_state:
        st.session_state.alpaca_bot_log = []

    sim_mode = st.checkbox(
        "🧪 Modo Simulação Local (guarda entrada/saída e calcula P&L sem enviar ordens à Alpaca)",
        value=bool(bot_state.get("sim_mode", True)),
        key="alpaca_sim_mode",
        disabled=is_bot_running,
    )

    with col_b5:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        if st.button("▶️ Iniciar", type="primary", use_container_width=True, disabled=is_bot_running):
            from alpaca_bot_runner import save_sim_profile
            now_utc_iso = pd.Timestamp.now(tz="UTC").isoformat()
            sim_id = f"SIM-{pd.Timestamp.now(tz='UTC').strftime('%Y%m%d-%H%M%S')}"
            new_state = {
                "sim_id": sim_id,
                "started_at_utc": now_utc_iso,
                "ended_at_utc": "",
                "enabled": True,
                "sim_mode": bool(sim_mode),
                "symbol": bot_symbol,
                "timeframe": "5m",
                "strategy": bot_strategy,
                "capital": float(bot_capital),
                "p2": int(p2), "p3": int(p3), "p4": int(p4),
                "p5": int(p5), "p6": int(p6),
                "sl_pct": float(sl_pct),
                "tp_pct": float(tp_pct),
                "ts_pct": float(ts_pct),
                "fee_pct": float(fee_pct),
                "slip_pct": float(slip_pct),
                "cooldown_min": 15.0,
                "adx_threshold": 27.0,
                "min_p2_p3_pct": float(min_p2_p3_pct),
                "interval": int(interval_sec),
                "last_signal": None,
                "sim_position": None,
                "sim_total_pnl_usd": float(bot_state.get("sim_total_pnl_usd", 0.0) or 0.0),
                "sim_trades_count": int(bot_state.get("sim_trades_count", 0) or 0),
                "sim_wins": int(bot_state.get("sim_wins", 0) or 0),
            }
            write_bot_state(new_state)
            save_sim_profile(new_state)
            st.rerun()
    with col_b6:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        if st.button("⏹️ Parar", use_container_width=True, disabled=not is_bot_running):
            from alpaca_bot_runner import save_sim_profile
            bot_state["enabled"] = False
            bot_state["ended_at_utc"] = pd.Timestamp.now(tz="UTC").isoformat()
            write_bot_state(bot_state)
            save_sim_profile(bot_state)
            st.rerun()

    st.caption(
        f"🧬 Centro de Comando: **P2={p2} · P3={p3} · P4={p4} · P5={p5} · P6={p6} · "
        f"SL={sl_pct:.2f}% · TP={tp_pct:.2f}% · TS={ts_pct:.2f}% · P2-P3={min_p2_p3_pct:.2f}% · "
        f"Taxa={fee_pct:.2f}% · Slip={slip_pct:.2f}%**"
    )
    _render_sim_spec_sheet(bot_state)

    # Estado persistente do Bot 24h na VPS (mantém-se ligado mesmo com PC desligado!)
    from alpaca_bot_runner import get_checks_csv_file, get_sim_trades_file
    is_sim_mode = bool(bot_state.get("sim_mode", sim_mode))
    checks_csv = get_checks_csv_file()
    df_checks_all = _load_checks_df(checks_csv)

    if is_bot_running:
        from streamlit_autorefresh import st_autorefresh

        interval = int(bot_state.get("interval", 60))
        st_autorefresh(interval=interval * 1000, key="alpaca_autorefresh")
        last_msg = bot_state.get("last_message", "A aguardar próximo ciclo na VPS...")
        mode_tag = "🧪 SIMULAÇÃO LOCAL (sem ordens na corretora)" if is_sim_mode else "🌐 ALPACA PAPER/LIVE API"
        sim_pnl = float(bot_state.get("sim_total_pnl_usd", 0.0) or 0.0)
        sim_cnt = int(bot_state.get("sim_trades_count", 0) or 0)
        sim_wins = int(bot_state.get("sim_wins", 0) or 0)
        wr_txt = f" ({(sim_wins / sim_cnt * 100):.0f}% win)" if sim_cnt > 0 else ""
        sim_pos = bot_state.get("sim_position")
        last_px = bot_state.get("last_price")
        pos_badge = (
            f"🟢 Posição aberta @ &#36;{float(sim_pos['entry_price']):,.2f}"
            if sim_pos
            else "⚪ Sem posição aberta (a aguardar sinal BUY)"
        )
        px_txt = f"&#36;{float(last_px):,.2f}" if last_px else "—"

        # Heartbeat real: verifica há quanto tempo foi o último ciclo
        age_sec, last_run_str = _compute_heartbeat(bot_state, df_checks_all)
        stale_limit = max(interval * 3, 180)
        is_alive = age_sec is not None and age_sec <= stale_limit
        if is_alive:
            bg, bd, bar, fg, sub_fg = "#ecfdf5", "#a7f3d0", "#10b981", "#065f46", "#047857"
            status_title = f"🟢 BOT ON — A CORRER NA VPS (há {_format_age(age_sec)})"
        else:
            bg, bd, bar, fg, sub_fg = "#fffbeb", "#fde68a", "#f59e0b", "#92400e", "#b45309"
            age_txt = f"há {_format_age(age_sec)}" if age_sec is not None else "sem registo de ciclos"
            status_title = f"🟡 BOT ATIVADO MAS SEM RESPOSTA ({age_txt}) — verifica o serviço na VPS"

        st.markdown(
            f"""
            <div style="background:{bg};border:1px solid {bd};border-left:6px solid {bar};
                        border-radius:10px;padding:12px 16px;margin-bottom:12px;color:{fg};font-size:0.9rem;">
                <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:center;">
                    <div>
                        <span style="font-weight:700;font-size:1rem;">{status_title}</span>
                        &nbsp;|&nbsp; <b>{mode_tag}</b>
                        &nbsp;|&nbsp; Ativo: <b>{bot_state.get('symbol')}</b>
                        &nbsp;|&nbsp; Estratégia: <b>{bot_state.get('strategy')}</b>
                    </div>
                    <div style="font-weight:600;">
                        Preço atual: {px_txt} &nbsp;|&nbsp; {pos_badge}
                    </div>
                </div>
                <div style="margin-top:6px;font-size:0.84rem;color:{sub_fg};">
                    Capital/ordem: <b>&#36;{float(bot_state.get('capital', 100)):.0f}</b>
                    &nbsp;·&nbsp; Ciclo: <b>{interval}s</b>
                    &nbsp;·&nbsp; Último ciclo UTC: <b>{last_run_str}</b>
                    &nbsp;·&nbsp; Trades SIM: <b>{sim_cnt}</b>{wr_txt} (P&amp;L fechado: <b>{sim_pnl:+.2f}&#36;</b>)
                    &nbsp;·&nbsp; Último evento: <code>{last_msg}</code>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        bot_symbol = bot_state.get("symbol", bot_symbol)
    else:
        st.markdown(
            """
            <div style="background:#fef2f2;border:1px solid #fecaca;border-left:6px solid #ef4444;
                        border-radius:10px;padding:10px 16px;margin-bottom:12px;color:#991b1b;font-size:0.9rem;">
                <b>🔴 BOT OFF (Parado)</b> — Configura o ativo, estratégia e clica em <b>▶️ Iniciar</b> para ativar a monitorização 24h na VPS.
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Ecrã Principal 50% / 50%: Gráfico ao Vivo + Saúde & Curva P&L ──────────
    sim_csv = get_sim_trades_file()
    df_sim_all = _load_sim_trades_df(sim_csv)

    col_chart, col_moves = st.columns([1.05, 1.0])
    with col_chart:
        _render_live_chart(bot_symbol, p2, p3, p4, p5, p6, bot_state=bot_state)
    with col_moves:
        _render_health_and_pnl_panel(df_checks_all, df_sim_all, bot_state)

    # ── Rodapé compacto: Posições | Trades Fechados | Eventos & Verificações ───
    col_pos, col_ord, col_log = st.columns([0.9, 1.15, 1.15])
    with col_pos:
        st.markdown("**📊 Posição Atual (Simulação)**" if is_sim_mode else "**📊 Posições Abertas (Alpaca)**")
        if is_sim_mode:
            sim_pos = bot_state.get("sim_position")
            if sim_pos:
                entry_p = float(sim_pos["entry_price"])
                cur_p = float(bot_state.get("last_price") or entry_p)
                cap_p = float(sim_pos.get("capital", 100.0))
                pnl_pct = (cur_p - entry_p) / entry_p * 100.0 if entry_p > 0 else 0.0
                pnl_usd = cap_p * (pnl_pct / 100.0)
                df_sim_pos = pd.DataFrame([{
                    "Ativo": sim_pos.get("symbol", bot_symbol),
                    "Entrada ($)": round(entry_p, 2),
                    "Atual ($)": round(cur_p, 2),
                    "Capital ($)": round(cap_p, 2),
                    "P&L ($)": f"{pnl_usd:+.2f}$",
                    "P&L (%)": f"{pnl_pct:+.2f}%",
                }])
                st.dataframe(df_sim_pos, use_container_width=True, height=130, hide_index=True)
            else:
                st.caption("⚪ Sem posição simulada aberta de momento.")
        else:
            try:
                positions = get_positions()
                if positions:
                    df_pos = pd.DataFrame(positions)
                    df_pos["unrealized_plpc"] = df_pos["unrealized_plpc"].map(lambda x: f"{x:.2f}%")
                    df_pos["unrealized_pl"] = df_pos["unrealized_pl"].map(lambda x: f"${x:+.2f}")
                    df_pos.columns = ["Símbolo", "Qty", "Entrada", "Atual", "P&L ($)", "P&L (%)", "Dir."]
                    st.dataframe(df_pos, use_container_width=True, height=150, hide_index=True)
                else:
                    st.caption("Nenhuma posição aberta.")
            except Exception as e:
                st.error(f"Erro: {e}")

    with col_ord:
        h_ord1, h_ord2 = st.columns([2.2, 1.0])
        h_ord1.markdown("**🧾 Trades Simulados Fechados**" if is_sim_mode else "**📋 Ordens Recentes (Ativo Atual)**")
        if is_sim_mode:
            if sim_csv.exists() and not df_sim_all.empty:
                with h_ord2:
                    st.download_button(
                        "⬇️ CSV",
                        data=sim_csv.read_bytes(),
                        file_name="alpaca_sim_trades.csv",
                        mime="text/csv",
                        use_container_width=True,
                        key="dl_sim_trades_footer",
                    )
                df_show_sim = _format_sim_trades_table(df_sim_all)
                st.dataframe(df_show_sim.tail(15).iloc[::-1], use_container_width=True, height=230, hide_index=True)
            else:
                st.caption("Ainda sem trades simulados fechados (aguardar BUY → SELL/SL).")
        else:
            try:
                target_sym = SYMBOL_MAP.get(bot_symbol, bot_symbol).replace("/", "")
                orders_open = [o for o in get_orders(status="open", limit=10) if o.get("symbol", "").replace("/", "") == target_sym]
                orders_closed = [o for o in get_orders(status="closed", limit=10) if o.get("symbol", "").replace("/", "") == target_sym]
                if orders_open:
                    st.dataframe(pd.DataFrame(orders_open)[["symbol", "side", "qty", "status"]], use_container_width=True, height=100, hide_index=True)
                if orders_closed:
                    st.dataframe(pd.DataFrame(orders_closed)[["symbol", "side", "qty", "filled_avg_price", "status"]], use_container_width=True, height=150, hide_index=True)
                if not orders_open and not orders_closed:
                    st.caption(f"Sem ordens recentes na Alpaca para {bot_symbol}.")
            except Exception as e:
                st.error(f"Erro: {e}")

    with col_log:
        h_log1, h_log2 = st.columns([2.2, 1.0])
        h_log1.markdown("**📋 Eventos & Verificações**")
        if checks_csv.exists():
            with h_log2:
                st.download_button(
                    "⬇️ CSV",
                    data=checks_csv.read_bytes(),
                    file_name="alpaca_market_checks.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="dl_checks_footer",
                )
        if not df_checks_all.empty and "order_action" in df_checks_all.columns:
            view_mode = st.radio(
                "Filtro",
                ["🎯 Só Eventos (BUY/SELL/SL/Erro)", "🕒 Todas as Verificações"],
                horizontal=True,
                label_visibility="collapsed",
                key="alpaca_checks_filter",
            )
            if view_mode.startswith("🎯"):
                df_ev = df_checks_all[df_checks_all["order_action"].fillna("NONE") != "NONE"].tail(20).iloc[::-1]
                if df_ev.empty:
                    st.caption("Sem compras, vendas ou erros registados ainda.")
                else:
                    cols_ev = [c for c in ["timestamp_local", "symbol", "price", "order_action", "notes"] if c in df_ev.columns]
                    df_ev_disp = df_ev[cols_ev].copy()
                    df_ev_disp.columns = [
                        {"timestamp_local": "Data/Hora", "symbol": "Ativo", "price": "Preço ($)", "order_action": "Ação", "notes": "Notas"}.get(c, c)
                        for c in df_ev_disp.columns
                    ]
                    st.dataframe(df_ev_disp, use_container_width=True, height=200, hide_index=True)
            else:
                cols_all = [c for c in ["timestamp_local", "symbol", "price", "signal", "order_action"] if c in df_checks_all.columns]
                df_all_disp = df_checks_all[cols_all].tail(30).iloc[::-1].copy()
                df_all_disp.columns = [
                    {"timestamp_local": "Data/Hora", "symbol": "Ativo", "price": "Preço ($)", "signal": "Sinal", "order_action": "Ação"}.get(c, c)
                    for c in df_all_disp.columns
                ]
                st.dataframe(df_all_disp, use_container_width=True, height=200, hide_index=True)
        elif st.session_state.alpaca_bot_log:
            for entry in reversed(st.session_state.alpaca_bot_log[-8:]):
                st.caption(entry)
        else:
            st.caption("Sem registos ainda (bot em monitorização).")


def _render_compact_status_bar(get_market_clock, get_account):
    """Faixa única compacta com estado dos mercados e saldo da conta."""
    us_txt = "—"
    ny_txt = "—"
    try:
        clk = get_market_clock()
        us_open = clk["is_open"]
        us_txt = "🟢 ABERTO" if us_open else "🔴 FECHADO"
        ny_txt = clk["timestamp"].strftime("%H:%M NY")
    except Exception:
        pass

    cash_txt = eq_txt = bp_txt = mode_txt = "—"
    try:
        acc = get_account()
        cash_txt = f"${acc['cash']:,.2f}"
        eq_txt = f"${acc['equity']:,.2f}"
        bp_txt = f"${acc['buying_power']:,.2f}"
        mode_txt = "📄 PAPER" if acc["paper"] else "🔴 LIVE"
    except Exception as e:
        st.error(f"Erro ao obter conta: {e}")

    c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
    c1.metric("Bolsa EUA", us_txt)
    c2.metric("Cripto 24/7", "🟢 ABERTO")
    c3.metric("Nova Iorque", ny_txt)
    c4.metric("Saldo (Cash)", cash_txt)
    c5.metric("Equity", eq_txt)
    c6.metric("Buying Power", bp_txt)
    c7.metric("Modo", mode_txt)


def _render_live_chart(symbol: str, p2: int, p3: int, p4: int, p5: int, p6: int, bot_state: dict = None):
    """Gráfico candlestick + médias P2..P6 em tempo real (metade esquerda da Sala de Controlo)."""
    import plotly.graph_objects as go

    st.markdown(f"**📈 Gráfico ao Vivo — {symbol} (5m)**")
    df = st.session_state.get("alpaca_last_df")
    last_run_token = (bot_state or {}).get("last_run_utc")
    needs_fetch = (
        df is None
        or df.empty
        or st.session_state.get("alpaca_last_symbol") != symbol
        or (last_run_token and st.session_state.get("alpaca_last_chart_token") != last_run_token)
    )
    if needs_fetch:
        try:
            from alpaca_connector import get_ohlcv
            df_fetch = get_ohlcv(symbol, timeframe="5m", limit=max(p6 * 2, 120))
            if df_fetch is not None and not df_fetch.empty:
                df_fetch["P2"] = df_fetch["close"].rolling(p2).mean()
                df_fetch["P3"] = df_fetch["close"].rolling(p3).mean()
                df_fetch["P4"] = df_fetch["close"].rolling(p4).mean()
                df_fetch["P5"] = df_fetch["close"].rolling(p5).mean()
                df_fetch["P6"] = df_fetch["close"].rolling(p6).mean()
                df = df_fetch.tail(100)
                st.session_state["alpaca_last_df"] = df
                st.session_state["alpaca_last_symbol"] = symbol
                st.session_state["alpaca_last_chart_token"] = last_run_token
        except Exception as e:
            st.caption(f"A aguardar dados para o gráfico: {e}")
            return

    if df is None or df.empty:
        st.info("Inicia o bot para construir o gráfico em tempo real.")
        return

    df_plot = df.tail(100)
    fig = go.Figure()
    if all(c in df_plot.columns for c in ("open", "high", "low", "close")):
        fig.add_trace(go.Candlestick(
            x=df_plot.index,
            open=df_plot["open"],
            high=df_plot["high"],
            low=df_plot["low"],
            close=df_plot["close"],
            name=symbol,
            increasing_line_color="#10b981",
            decreasing_line_color="#ef4444",
        ))
    else:
        fig.add_trace(go.Scatter(x=df_plot.index, y=df_plot["close"], name=symbol, line=dict(color="#60a5fa", width=2)))

    ma_styles = [
        ("P2", f"P2 ({p2})", "#3b82f6", 1.5),
        ("P3", f"P3 ({p3})", "#f59e0b", 1.5),
        ("P4", f"P4 ({p4})", "#ec4899", 1.5),
        ("P5", f"P5 ({p5})", "#8b5cf6", 1.5),
        ("P6", f"P6 ({p6})", "#10b981", 1.8),
    ]
    for col_name, label, color, width in ma_styles:
        if col_name in df_plot.columns:
            fig.add_trace(go.Scatter(
                x=df_plot.index,
                y=df_plot[col_name],
                name=label,
                line=dict(color=color, width=width),
                opacity=0.85,
            ))

    sim_pos = (bot_state or {}).get("sim_position")
    if sim_pos and sim_pos.get("entry_price"):
        ep = float(sim_pos["entry_price"])
        fig.add_hline(
            y=ep,
            line_dash="dash",
            line_color="#22c55e",
            annotation_text=f"Entrada SIM @ ${ep:,.2f}",
            annotation_position="top left",
            annotation_font_color="#22c55e",
        )

    fig.update_layout(
        height=310,
        margin=dict(l=8, r=8, t=10, b=10),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(size=10)),
        template="plotly_dark",
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
    )
    st.plotly_chart(fig, use_container_width=True)


def _render_open_markets_panel(get_market_clock):
    """Renderiza o quadro de estado dos mercados (Ações/ETFs EUA vs Cripto 24/7)."""
    from alpaca_connector import SYMBOL_MAP
    st.markdown("---")
    st.markdown("### 🌍 Quadro de Mercados Abertos")
    try:
        clk = get_market_clock()
        us_open = clk["is_open"]
        ts_ny = clk["timestamp"].strftime("%Y-%m-%d %H:%M NY")
        next_open = clk["next_open"].strftime("%d/%m %H:%M NY")
        next_close = clk["next_close"].strftime("%d/%m %H:%M NY")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("🇺🇸 Bolsa EUA (NYSE/NASDAQ)", "🟢 ABERTO" if us_open else "🔴 FECHADO")
        m2.metric("🪙 Cripto (Alpaca 24/7)", "🟢 ABERTO 24/7")
        m3.metric("🕒 Hora Nova Iorque", ts_ny)
        m4.metric("📅 Próxima Sessão EUA", f"Fecha {next_close}" if us_open else f"Abre {next_open}")

        rows = []
        for olimpo_sym, alpaca_sym in SYMBOL_MAP.items():
            is_crypto = "/" in alpaca_sym
            rows.append({
                "Ativo": olimpo_sym,
                "Mercado": "🪙 Cripto (24/7)" if is_crypto else "🇺🇸 Ações / ETFs EUA",
                "Estado Atual": "🟢 Aberto" if (is_crypto or us_open) else "🔴 Fechado",
                "Horário": "24h / 7 dias" if is_crypto else "09:30–16:00 NY (14:30–21:00 UTC)",
            })
        with st.expander("📋 Ver estado de todos os ativos disponíveis", expanded=False):
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    except Exception as e:
        st.warning(f"⚠️ Não foi possível consultar o relógio de mercado da Alpaca: {e}")


def _append_market_check_log(row: dict):
    """Delega para alpaca_bot_runner para gravar sempre em OLIMPO_STATE_DIR."""
    from alpaca_bot_runner import append_market_check_log
    append_market_check_log(row)


def _load_checks_df(checks_csv) -> pd.DataFrame:
    if not checks_csv.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(checks_csv)
        if not df.empty and "timestamp_utc" in df.columns:
            df["_ts"] = pd.to_datetime(df["timestamp_utc"], utc=True, errors="coerce")
        return df
    except Exception:
        return pd.DataFrame()


def _load_sim_trades_df(sim_csv) -> pd.DataFrame:
    if not sim_csv.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(sim_csv)
        if not df.empty:
            if "entry_time_utc" in df.columns:
                df["_entry_ts"] = pd.to_datetime(df["entry_time_utc"], utc=True, errors="coerce")
            if "exit_time_utc" in df.columns:
                df["_exit_ts"] = pd.to_datetime(df["exit_time_utc"], utc=True, errors="coerce")
        return df
    except Exception:
        return pd.DataFrame()


def _format_age(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m {s % 60}s"
    h = s // 3600
    m = (s % 3600) // 60
    return f"{h}h {m}m"


def _compute_heartbeat(bot_state: dict, df_checks: pd.DataFrame):
    """Devolve (idade_em_segundos, texto_timestamp_utc) do último ciclo conhecido."""
    last_dt = None
    raw_run = bot_state.get("last_run_utc")
    if raw_run:
        last_dt = pd.to_datetime(raw_run, utc=True, errors="coerce")
    if (last_dt is None or pd.isna(last_dt)) and not df_checks.empty and "_ts" in df_checks.columns:
        valid_ts = df_checks["_ts"].dropna()
        if not valid_ts.empty:
            last_dt = valid_ts.iloc[-1]
    if last_dt is None or pd.isna(last_dt):
        return None, "—"
    now_utc = pd.Timestamp.now(tz="UTC")
    age_sec = (now_utc - last_dt).total_seconds()
    return age_sec, last_dt.strftime("%d/%m %H:%M:%S")


def _render_sim_spec_sheet(bot_state: dict):
    """Renderiza a Ficha Técnica da Simulação com o nome e valor guardado de todas as variáveis."""
    from alpaca_bot_runner import load_sim_profiles

    profiles = load_sim_profiles()
    active_sim_id = bot_state.get("sim_id")
    options = []
    by_id = {}
    for p in reversed(profiles):
        sid = p.get("sim_id")
        if sid and sid not in by_id:
            by_id[sid] = p
            options.append(sid)
    if active_sim_id and active_sim_id not in by_id and bot_state:
        by_id[active_sim_id] = bot_state
        options.insert(0, active_sim_id)
    if not options and bot_state:
        fallback_id = "ATUAL (sem ID)"
        by_id[fallback_id] = bot_state
        options = [fallback_id]

    if not options:
        return

    with st.expander("🪪 Ficha da Simulação (Nome e Valor Guardado de Todas as Variáveis)", expanded=False):
        sel_col, dl_col = st.columns([3.0, 1.0])
        with sel_col:
            selected_id = st.selectbox(
                "Selecionar Simulação",
                options=options,
                index=0,
                format_func=lambda sid: (
                    f"{sid} — {by_id[sid].get('symbol', '?')} | "
                    f"{str(by_id[sid].get('started_at_utc', ''))[:16].replace('T', ' ')} | "
                    f"{by_id[sid].get('sim_trades_count', 0)} trades ({float(by_id[sid].get('sim_total_pnl_usd', 0.0) or 0.0):+.2f}$)"
                ),
                key="alpaca_spec_sheet_select",
            )
        spec = by_id[selected_id]
        rows = [
            ("Identificação", "ID da Simulação", "sim_id", spec.get("sim_id", "—")),
            ("Identificação", "Início (UTC)", "started_at_utc", spec.get("started_at_utc", "—")),
            ("Identificação", "Fim (UTC)", "ended_at_utc", spec.get("ended_at_utc") or "Em curso"),
            ("Identificação", "Modo Simulação Local", "sim_mode", spec.get("sim_mode", True)),
            ("Mercado", "Ativo", "symbol", spec.get("symbol", "—")),
            ("Mercado", "Timeframe", "timeframe", spec.get("timeframe", "5m")),
            ("Mercado", "Ciclo de Verificação (s)", "interval", spec.get("interval", 60)),
            ("Mercado", "Capital por Trade ($)", "capital", spec.get("capital", 100.0)),
            ("Estratégia", "Modelo de Decisão", "strategy", spec.get("strategy", "—")),
            ("Estratégia", "Média Muito Rápida (P2)", "p2", spec.get("p2", 5)),
            ("Estratégia", "Média Rápida (P3)", "p3", spec.get("p3", 13)),
            ("Estratégia", "Média Média (P4)", "p4", spec.get("p4", 21)),
            ("Estratégia", "Média Lenta (P5)", "p5", spec.get("p5", 55)),
            ("Estratégia", "Média Âncora (P6)", "p6", spec.get("p6", 144)),
            ("Estratégia", "Limiar ADX Tendência", "adx_threshold", spec.get("adx_threshold", 27.0)),
            ("Proteção & Filtros", "Stop Loss (%)", "sl_pct", spec.get("sl_pct", 0.0)),
            ("Proteção & Filtros", "Take Profit (%)", "tp_pct", spec.get("tp_pct", 0.0)),
            ("Proteção & Filtros", "Trailing Stop (%)", "ts_pct", spec.get("ts_pct", 0.0)),
            ("Proteção & Filtros", "Anti-Serrilha P2-P3 (%)", "min_p2_p3_pct", spec.get("min_p2_p3_pct", 0.15)),
            ("Proteção & Filtros", "Cooldown pós-saída (min)", "cooldown_min", spec.get("cooldown_min", 15.0)),
            ("Custos", "Taxa por Lado (%)", "fee_pct", spec.get("fee_pct", 0.1)),
            ("Custos", "Slippage por Lado (%)", "slip_pct", spec.get("slip_pct", 0.05)),
            ("Resultado", "Trades Fechados", "sim_trades_count", spec.get("sim_trades_count", 0)),
            ("Resultado", "Trades Vencedores", "sim_wins", spec.get("sim_wins", 0)),
            ("Resultado", "PnL Líquido Acumulado ($)", "sim_total_pnl_usd", round(float(spec.get("sim_total_pnl_usd", 0.0) or 0.0), 4)),
        ]
        df_spec = pd.DataFrame(rows, columns=["Categoria", "Nome da Variável", "Chave", "Valor Guardado"])
        df_spec["Valor Guardado"] = df_spec["Valor Guardado"].astype(str)
        with dl_col:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            st.download_button(
                "⬇️ Exportar Ficha CSV",
                data=df_spec.to_csv(index=False).encode("utf-8"),
                file_name=f"ficha_{selected_id}.csv",
                mime="text/csv",
                use_container_width=True,
                key="dl_sim_spec_sheet_csv",
            )
        st.dataframe(df_spec, use_container_width=True, height=340, hide_index=True)


def _format_sim_trades_table(df_sim: pd.DataFrame) -> pd.DataFrame:
    df_t = df_sim.copy()
    if "_entry_ts" in df_t.columns and "_exit_ts" in df_t.columns:
        dur_min = (df_t["_exit_ts"] - df_t["_entry_ts"]).dt.total_seconds() / 60.0
        df_t["Duração"] = dur_min.map(lambda x: f"{x:.0f}m" if pd.notna(x) else "—")
    else:
        df_t["Duração"] = "—"
    if "_exit_ts" in df_t.columns:
        df_t["Saída (UTC)"] = df_t["_exit_ts"].dt.strftime("%d/%m %H:%M")
    else:
        df_t["Saída (UTC)"] = df_t.get("exit_time_utc", "")
    df_t["Entrada ($)"] = df_t["entry_price"].map(lambda x: round(float(x), 2))
    df_t["Saída ($)"] = df_t["exit_price"].map(lambda x: round(float(x), 2))
    df_t["P&L ($)"] = df_t["pnl_usd"].map(lambda x: f"{float(x):+.2f}$")
    df_t["P&L (%)"] = df_t["pnl_pct"].map(lambda x: f"{float(x):+.2f}%")
    df_t["Motivo"] = df_t.get("exit_reason", "")
    cols = [c for c in ["Saída (UTC)", "Duração", "Entrada ($)", "Saída ($)", "P&L ($)", "P&L (%)", "Motivo"] if c in df_t.columns]
    return df_t[cols]


def _render_health_and_pnl_panel(df_checks: pd.DataFrame, df_sim: pd.DataFrame, bot_state: dict):
    """Painel direito: Saúde 24h do robô + Curva de Capital / P&L Simulado."""
    import plotly.graph_objects as go

    st.markdown("**🩺 Saúde 24h & Performance Simulada**")

    # Métricas das últimas 24h a partir de alpaca_market_checks.csv
    cycles_24h = buys_24h = sells_24h = errs_24h = 0
    total_checks = len(df_checks)
    if not df_checks.empty and "_ts" in df_checks.columns:
        cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)
        df_24 = df_checks[df_checks["_ts"] >= cutoff]
        cycles_24h = len(df_24)
        if "order_action" in df_24.columns:
            buys_24h = int((df_24["order_action"] == "SIM_BUY").sum())
            sells_24h = int(df_24["order_action"].isin(["SIM_SELL", "SIM_SL"]).sum())
            errs_24h = int((df_24["order_action"] == "ORDER_ERROR").sum())

    if df_sim.empty:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Ciclos (24h)", cycles_24h, delta=f"{total_checks} total")
        m2.metric("Entradas (24h)", buys_24h)
        m3.metric("Saídas (24h)", sells_24h)
        m4.metric("Erros (24h)", errs_24h)
        st.info("Ainda sem trades simulados fechados. Assim que ocorrer um ciclo `BUY → SELL/SL`, a curva de P&L aparecerá aqui.")
        return

    pnl_series = df_sim["pnl_usd"].astype(float)
    cum_pnl = pnl_series.cumsum()
    total_pnl = float(pnl_series.sum())
    wins = int((pnl_series > 0).sum())
    n_trades = len(df_sim)
    wr = (wins / n_trades * 100.0) if n_trades else 0.0
    avg_dur = "—"
    if "_entry_ts" in df_sim.columns and "_exit_ts" in df_sim.columns:
        d_m = (df_sim["_exit_ts"] - df_sim["_entry_ts"]).dt.total_seconds() / 60.0
        if d_m.notna().any():
            avg_dur = f"{d_m.mean():.0f}m"

    pnl_color = "#16a34a" if total_pnl >= 0 else "#dc2626"
    st.markdown(
        f"""
        <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin-bottom:8px;">
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">Ciclos 24h</div>
                <div style="font-size:0.95rem;font-weight:700;color:#0f172a;">{cycles_24h} <span style="font-size:0.7rem;font-weight:500;color:#64748b;">({total_checks})</span></div>
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">24h B / S / Err</div>
                <div style="font-size:0.95rem;font-weight:700;color:#0f172a;">{buys_24h} / {sells_24h} / {errs_24h}</div>
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">Trades SIM</div>
                <div style="font-size:0.95rem;font-weight:700;color:#0f172a;">{n_trades}</div>
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">Win Rate</div>
                <div style="font-size:0.95rem;font-weight:700;color:#0f172a;">{wr:.0f}% <span style="font-size:0.7rem;font-weight:500;color:#64748b;">({wins}W/{n_trades-wins}L)</span></div>
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">P&amp;L Acum.</div>
                <div style="font-size:0.95rem;font-weight:700;color:{pnl_color};">{total_pnl:+.2f}$</div>
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;">
                <div style="font-size:0.68rem;color:#64748b;">Duração Méd.</div>
                <div style="font-size:0.95rem;font-weight:700;color:#0f172a;">{avg_dur}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    x_vals = list(range(1, n_trades + 1))
    marker_colors = ["#10b981" if v > 0 else "#ef4444" for v in pnl_series]
    hover_txt = [
        f"Trade #{i}<br>P&L: {v:+.2f}$ ({pct:+.2f}%)<br>Acum: {c:+.2f}$"
        for i, v, pct, c in zip(x_vals, pnl_series, df_sim["pnl_pct"].astype(float), cum_pnl)
    ]

    fig = go.Figure()
    fig.add_hline(y=0, line_dash="dot", line_color="#64748b", line_width=1)
    fig.add_trace(go.Scatter(
        x=x_vals,
        y=cum_pnl,
        mode="lines+markers",
        name="P&L Acumulado ($)",
        line=dict(color="#38bdf8", width=2.5),
        marker=dict(color=marker_colors, size=9, line=dict(color="#0f172a", width=1)),
        text=hover_txt,
        hoverinfo="text",
    ))
    fig.update_layout(
        height=245,
        margin=dict(l=8, r=8, t=12, b=8),
        xaxis=dict(title="Trade #", dtick=1),
        yaxis=dict(title="P&L ($)"),
        template="plotly_dark",
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True, key="alpaca_pnl_curve_chart")


def _run_bot_cycle(place_order, close_position, get_positions):
    """Executa um ciclo de decisão do bot: lê dados, calcula sinal, executa ordem se necessário."""
    import time
    import pandas as pd
    import numpy as np

    cfg = st.session_state.alpaca_bot_config
    symbol   = cfg["symbol"]
    p2, p3, p4, p5, p6 = cfg["p2"], cfg["p3"], cfg["p4"], cfg["p5"], cfg["p6"]
    sl_pct   = cfg["sl_pct"]
    capital  = cfg["capital"]
    strategy = cfg["strategy"]
    now_str  = pd.Timestamp.now().strftime("%H:%M:%S")

    try:
        from alpaca_connector import get_ohlcv, SYMBOL_MAP, get_market_clock
        now_utc = pd.Timestamp.now(tz="UTC")
        now_local = pd.Timestamp.now()
        alpaca_sym = SYMBOL_MAP.get(symbol, symbol.replace("/USDT", "/USD"))
        is_crypto = "/" in alpaca_sym
        market_type = "CRYPTO" if is_crypto else "US_STOCK"
        try:
            market_open = True if is_crypto else bool(get_market_clock()["is_open"])
        except Exception:
            market_open = is_crypto

        df = get_ohlcv(symbol, timeframe="5m", limit=max(p6 * 2, 100))

        if df is None or df.empty or len(df) < p6:
            msg = f"[{now_str}] ⚠️ Dados insuficientes para {symbol} ({len(df) if df is not None else 0} velas, precisa de {p6})"
            st.session_state.alpaca_bot_log.append(msg)
            st.warning(msg)
            _append_market_check_log({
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
            return

        # Calcular as 6 médias e sinal partilhado com alpaca_bot_runner
        from alpaca_bot_runner import compute_signal_for_df
        min_p2_p3 = float(st.session_state.get("tg_min_p2_p3_pct", 0.15) or 0.15)
        signal = compute_signal_for_df(df, strategy, p2, p3, p4, p5, p6, min_p2_p3)
        st.session_state["alpaca_last_df"] = df.tail(120).copy()
        st.session_state["alpaca_last_symbol"] = symbol
        last = df.iloc[-1]
        current_price = float(last["close"])

        last_signal = cfg.get("last_signal")

        # Painel de estado
        col_info1, col_info2, col_info3, col_info4, col_info5, col_info6, col_info7 = st.columns(7)
        col_info1.metric("Preço", f"${current_price:.2f}")
        col_info2.metric(f"P2({p2})", f"${last['P2']:.2f}")
        col_info3.metric(f"P3({p3})", f"${last['P3']:.2f}")
        col_info4.metric(f"P4({p4})", f"${last['P4']:.2f}")
        col_info5.metric(f"P5({p5})", f"${last['P5']:.2f}")
        col_info6.metric(f"P6({p6})", f"${last['P6']:.2f}")
        col_info7.metric("Sinal", signal or "—", delta="NOVO" if signal and signal != last_signal else None)

        order_action = "NONE"
        notes = f"Monitorizado (ultimo sinal: {last_signal or 'nenhum'})"

        if signal and signal != last_signal:
            try:
                if signal == "BUY":
                    result = place_order(symbol, "buy", qty=None, notional=capital)
                    msg = f"[{now_str}] 🟢 BUY {symbol} ~${capital:.0f} @ ${current_price:.2f} | ID: {result['id'][:8]}..."
                    order_action = "BUY_SUBMITTED"
                else:
                    positions = get_positions()
                    has_pos = any(p["symbol"] == SYMBOL_MAP.get(symbol, symbol) for p in positions)
                    if has_pos:
                        close_position(symbol)
                        msg = f"[{now_str}] 🔴 SELL/CLOSE {symbol} @ ${current_price:.2f}"
                        order_action = "CLOSE_SUBMITTED"
                    else:
                        msg = f"[{now_str}] ⚪ Sinal SELL mas sem posição aberta."
                        order_action = "SELL_NO_POS"

                notes = msg
                st.session_state.alpaca_bot_log.append(msg)
                st.session_state.alpaca_bot_config["last_signal"] = signal
                st.toast(msg)
            except Exception as e:
                err = f"[{now_str}] ❌ Erro ao executar ordem: {e}"
                notes = err
                order_action = "ORDER_ERROR"
                st.session_state.alpaca_bot_log.append(err)
                st.error(err)
        else:
            st.info(f"[{now_str}] 👀 A monitorizar {symbol} — sem novo sinal (último: {last_signal or 'nenhum'})")

        _append_market_check_log({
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

    except Exception as e:
        err = f"[{now_str}] ❌ Erro no ciclo do bot: {e}"
        st.session_state.alpaca_bot_log.append(err)
        st.error(err)


def _show_env_help():
    with st.expander("📖 Como configurar as chaves Alpaca"):
        st.markdown("""
1. Vai a [app.alpaca.markets](https://app.alpaca.markets) → confirma que estás em **Paper Trading**
2. Menu lateral → **API Keys** → **Generate New Key**
3. Copia o **Key ID** e o **Secret Key**
4. Abre o ficheiro `.env` na pasta do projeto e preenche:
```
ALPACA_API_KEY=PKXXXXXXXXXXXXXXXX
ALPACA_SECRET_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
ALPACA_PAPER=true
```
5. Guarda o ficheiro e clica em **Testar Ligação** aqui.
        """)
