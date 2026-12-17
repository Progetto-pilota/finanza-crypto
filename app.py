from datetime import datetime, timezone
import json
from aggiorna_news import genera_json
from motore_analisi import genera_merge_completo, genera_radar_eventi
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
from sqlalchemy import create_engine, text
import streamlit as st
from streamlit_autorefresh import st_autorefresh
import yfinance as yf
from motore_analisi import valuta_chiusura_posizione

st.set_page_config(
    page_title="Swing & Macro Signal Engine", page_icon="📊", layout="wide"
)

st_autorefresh(interval=5 * 60 * 1000, key="datarefresh")

st.markdown(
    """
    <style>
        h1 { font-size: 1.65rem !important; padding-bottom: 0.2rem !important; }
        h2, h3 { font-size: 1.15rem !important; padding-top: 0.3rem !important; }
        [data-testid="stMetricValue"] { font-size: 1.35rem !important; }
        [data-testid="stMetricLabel"] { font-size: 0.85rem !important; }
        .block-container { padding-top: 1.5rem !important; }
    </style>
""",
    unsafe_allow_html=True,
)

@st.cache_resource
def get_db_engine():
    db_url = st.secrets["DATABASE_URL"]
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(
        db_url, connect_args={"prepare_threshold": None}, pool_pre_ping=True
    )

engine = get_db_engine()
@st.cache_data(ttl=290)
def ottieni_dati_news():
    genera_json()
    with open("news_mercati.json", "r", encoding="utf-8") as f:
        return json.load(f)

dati_news = ottieni_dati_news()

st.title("📊 Motore di Analisi Settimanale & Simulatore Trading")
st.caption(
    "Orizzonte: **Settimane (Swing)** | Aggiornamento UTC:"
    f" **{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}** |"
    " Auto-Refresh: **5 min**"
)

def calcola_rsi(series, period=14):
    if len(series) < period + 1:
        return None
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi.iloc[-1]), 2) if not pd.isna(rsi.iloc[-1]) else None

def calcola_atr(hist, period=14):
    if len(hist) < period + 1:
        return None
    high_low = hist["High"] - hist["Low"]
    high_close = np.abs(hist["High"] - hist["Close"].shift())
    low_close = np.abs(hist["Low"] - hist["Close"].shift())
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else None

def genera_segnale_settimanale(
    prezzo, sma20, sma50, rsi, fng_score, vix_val, is_crypto=False
):
    punti = 0
    motivi = []

    if sma20 and sma50:
        if prezzo > sma20 and sma20 > sma50:
            punti += 2
            motivi.append("Trend Rialzista (Prezzo > SMA20 > SMA50)")
        elif prezzo < sma20 and sma20 < sma50:
            punti -= 2
            motivi.append("Trend Ribassista (Prezzo < SMA20 < SMA50)")
        elif prezzo > sma50:
            punti += 1
            motivi.append("Sopra supporto SMA50")
        else:
            punti -= 1
            motivi.append("Sotto resistenza SMA50")

    if rsi is not None:
        if rsi < 32:
            punti += 2
            motivi.append(f"RSI Ipervenduto ({rsi})")
        elif rsi > 68:
            punti -= 2
            motivi.append(f"RSI Ipercomprato ({rsi})")
        elif 45 <= rsi <= 60:
            punti += 1
            motivi.append(f"Momentum Sano (RSI {rsi})")

    if is_crypto and fng_score is not None:
        if fng_score < 25:
            punti += 1
            motivi.append("Paura Estrema Crypto")
        elif fng_score > 75:
            punti -= 1
            motivi.append("Euforia Estrema Crypto")
    elif not is_crypto and vix_val is not None:
        if vix_val > 25:
            punti -= 1
            motivi.append(f"Alta Volatilità (VIX {vix_val:.1f})")
        elif vix_val < 16:
            punti += 1
            motivi.append("Mercati Calmi (VIX Basso)")

    if punti >= 4:
        verdetto = "🟢 FORTE ACQUISTO"
    elif punti >= 2:
        verdetto = "🟡 ACCUMULO GRADUALE"
    elif punti >= -1:
        verdetto = "⚪ NEUTRALE / ATTENDI"
    elif punti >= -3:
        verdetto = "🟠 ALLEGGERIRE / SELL"
    else:
        verdetto = "🔴 FORTE VENDITA"

    return verdetto, " | ".join(motivi) if motivi else "Nessun segnale chiaro"
@st.cache_data(ttl=280)
def analizza_mercati_settimanali():
    fng_value = None
    fng_class = "N/D"
    try:
        api_url = "https://api." + "alternative.me/fng/"
        fg_res = requests.get(api_url, timeout=5).json()
        fng_value = float(fg_res["data"][0]["value"])
        mappa_fng = {
            "Extreme Fear": "Paura Estrema",
            "Fear": "Paura",
            "Neutral": "Neutrale",
            "Greed": "Avidità",
            "Extreme Greed": "Avidità Estrema",
        }
        raw_class = fg_res["data"][0]["value_classification"]
        fng_class = mappa_fng.get(raw_class, raw_class)
    except Exception:
        pass

    vix_val = None
    tnx_val = None
    try:
        vix_hist = yf.Ticker("^VIX").history(period="5d")
        if not vix_hist.empty:
            vix_val = float(vix_hist["Close"].iloc[-1])
        tnx_hist = yf.Ticker("^TNX").history(period="5d")
        if not tnx_hist.empty:
            tnx_val = float(tnx_hist["Close"].iloc[-1])
    except Exception:
        pass

    assets = {
        "BTC-USD": ("Bitcoin (BTC/USD)", "Crypto", True),
        "ETH-USD": ("Ethereum (ETH/USD)", "Crypto", True),
        "SOL-USD": ("Solana (SOL/USD)", "Crypto", True),
        "^GSPC": ("S&P 500 (USA)", "Indici Azionari", False),
        "FTSEMIB.MI": ("FTSE MIB (Italia)", "Indici Azionari", False),
        "EURUSD=X": ("Cambio EUR/USD", "Valute", False),
        "GC=F": ("Oro (Gold Futures)", "Materie Prime", False),
        "GE": ("GE Aerospace (GE)", "Aerospace & Difesa", False),
        "AVIO.MI": ("Avio S.p.A. (AVIO.MI)", "Aerospace & Difesa", False),
        "ENI.MI": ("Eni (ENI.MI)", "Azioni Italia", False),
        "ISP.MI": ("Intesa Sanpaolo (ISP.MI)", "Azioni Italia", False),
        "UCG.MI": ("UniCredit (UCG.MI)", "Azioni Italia", False),
        "RACE.MI": ("Ferrari (RACE.MI)", "Azioni Italia", False),
        "STLAM.MI": ("Stellantis (STLAM.MI)", "Azioni Italia", False),
        "LDO.MI": ("Leonardo (LDO.MI)", "Azioni Italia", False),
        "ASML.AS": ("ASML (ASML.AS)", "Azioni Europa", False),
        "SAP.DE": ("SAP (SAP.DE)", "Azioni Europa", False),
        "MC.PA": ("LVMH (MC.PA)", "Azioni Europa", False),
        "AAPL": ("Apple (AAPL)", "Azioni USA", False),
        "NVDA": ("Nvidia (NVDA)", "Azioni USA", False),
        "MSFT": ("Microsoft (MSFT)", "Azioni USA", False),
        "TSLA": ("Tesla (TSLA)", "Azioni USA", False),
        "AMZN": ("Amazon (AMZN)", "Azioni USA", False),
        "META": ("Meta (META)", "Azioni USA", False),
        "GOOGL": ("Alphabet / Google (GOOGL)", "Azioni USA", False),
    }

    risultati_analisi = []
    records_db = []
    storico_grafici = {}
    storico_candele = {}
    now_iso = datetime.now(timezone.utc)
    for sym, (nome, cat, is_crypto) in assets.items():
        try:
            hist = yf.Ticker(sym).history(period="6mo", interval="1d")
            if len(hist) >= 50:
                close = hist["Close"]
                prezzo_attuale = float(close.iloc[-1])
                prezzo_7gg = (
                    float(close.iloc[-6]) if len(close) >= 6 else prezzo_attuale
                )
                var_7gg = ((prezzo_attuale - prezzo_7gg) / prezzo_7gg) * 100

                sma20 = round(float(close.tail(20).mean()), 4)
                sma50 = round(float(close.tail(50).mean()), 4)
                rsi14 = calcola_rsi(close, period=14)
                atr14 = calcola_atr(hist, period=14)

                stop_loss = (
                    round(prezzo_attuale - (1.5 * atr14), 4) if atr14 else None
                )
                take_profit = (
                    round(prezzo_attuale + (3.0 * atr14), 4) if atr14 else None
                )

                segnale, dettagli = genera_segnale_settimanale(
                    prezzo_attuale,
                    sma20,
                    sma50,
                    rsi14,
                    fng_value,
                    vix_val,
                    is_crypto,
                )

                risultati_analisi.append({
                    "Categoria": cat,
                    "Asset": nome,
                    "Prezzo Attuale": round(prezzo_attuale, 4),
                    "Var. 7g": f"{var_7gg:+.2f}%",
                    "SMA 20g": sma20,
                    "SMA 50g": sma50,
                    "RSI (14g)": rsi14,
                    "Stop Loss (Rif. Long)": stop_loss,
                    "Take Profit (Rif. Long)": take_profit,
                    "Segnale Settimanale": segnale,
                    "Analisi Tecnica & Macro": dettagli,
                })

                storico_grafici[nome] = pd.DataFrame({
                    "Prezzo Chiusura": close,
                    "SMA 20g": close.rolling(20).mean(),
                    "SMA 50g": close.rolling(50).mean(),
                }).dropna()
                storico_candele[nome] = hist[
                    ["Open", "High", "Low", "Close"]
                ].tail(45)

                records_db.append({
                    "timestamp_utc": now_iso,
                    "categoria": cat,
                    "asset_indicatore": nome,
                    "simbolo": sym,
                    "valore": round(prezzo_attuale, 4),
                    "variazione_24h": round(var_7gg, 2),
                    "fonte": f"Signal: {segnale}",
                })
        except Exception:
            pass

    return (
        pd.DataFrame(risultati_analisi),
        pd.DataFrame(records_db),
        storico_grafici,
        storico_candele,
        fng_value,
        fng_class,
        vix_val,
        tnx_val,
    )

(
    df_segnali,
    df_db_save,
    dict_grafici,
    dict_candele,
    fng_val,
    fng_txt,
    vix,
    tnx,
) = analizza_mercati_settimanali()

if not df_db_save.empty:
    try:
        df_db_save.to_sql(
            "market_snapshots", engine, if_exists="append", index=False
        )
        st.toast("✅ Dati, segnali e livelli ATR salvati su Supabase!", icon="💾")
    except Exception as e:
        st.error(f"Errore DB: {e}")

st.subheader("🌍 Contesto Macroeconomico & Sentiment Globale")
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric(
        "Crypto Fear & Greed",
        f"{int(fng_val)}/100 ({fng_txt})" if fng_val else "N/D",
    )
with c2:
    st.metric(
        "Indice Volatilità VIX (Wall Street)", f"{vix:.2f}" if vix else "N/D"
    )
with c3:
    st.metric("Rendimento Treasury USA 10Y", f"{tnx:.2f}%" if tnx else "N/D")
with c4:
    st.metric(
        "Notizie Analizzate (Live)",
        f"{dati_news.get('totale_notizie', 0)} articoli",
    )

st.divider()

if dati_news.get("errore"):
    st.error(dati_news["errore"])

st.subheader(
    "🧠 Calcolatore Merge: Tecnico Streamlit + News Live (Aggiornamento ogni 5"
    " min)"
)
df_merge = genera_merge_completo(df_segnali, dati_news)
if not df_merge.empty:
    st.dataframe(df_merge, use_container_width=True, hide_index=True)
    with st.expander(
        "📝 Leggi le Postille e Motivazioni complete di tutti i segnali di"
        " oggi",
        expanded=False,
    ):
        for _, r_m in df_merge.iterrows():
            st.markdown(
                f"• **{r_m['Asset']}** → {r_m.get('Postilla Operativa', r_m.get('Notizia Driver', ''))}"
            )

st.divider()

with st.container(border=True):
    st.subheader("📡 Radar Movimenti Forti & Catalyst in Tempo Reale")
    radar_dati = genera_radar_eventi(dati_news)
    r1, r2 = st.columns(2)
    with r1:
        st.success(
            f"🚀 **BREAKOUT / RALLY ({len(radar_dati['🚀 BREAKOUT / RALLY (Forte Rialzo)'])} segnalazioni)**"
        )
        for item in radar_dati["🚀 BREAKOUT / RALLY (Forte Rialzo)"][:4]:
            st.markdown(f"• {item}")
        if not radar_dati["🚀 BREAKOUT / RALLY (Forte Rialzo)"]:
            st.caption("Nessun breakout o rally rilevato nelle ultime news.")

        st.info(
            f"⚡ **SHORT SQUEEZE ({len(radar_dati['⚡ SHORT SQUEEZE (Rialzo Esplosivo da Coperture)'])} segnalazioni)**"
        )
        for item in radar_dati[
            "⚡ SHORT SQUEEZE (Rialzo Esplosivo da Coperture)"
        ][:4]:
            st.markdown(f"• {item}")
        if not radar_dati[
            "⚡ SHORT SQUEEZE (Rialzo Esplosivo da Coperture)"
        ]:
            st.caption("Nessuno squeeze attivo rilevato.")

    with r2:
        st.error(
            f"💣 **SELL-OFF / CRASH ({len(radar_dati['💣 SELL-OFF / CRASH (Forte Ribasso)'])} segnalazioni)**"
        )
        for item in radar_dati["💣 SELL-OFF / CRASH (Forte Ribasso)"][:4]:
            st.markdown(f"• {item}")
        if not radar_dati["💣 SELL-OFF / CRASH (Forte Ribasso)"]:
            st.caption("Nessun sell-off o crollo rilevato.")

        st.warning(
            f"🔥 **CATALYST IMMINENTE ({len(radar_dati['🔥 CATALYST IMMINENTE (Evento Chiave)'])} segnalazioni)**"
        )
        for item in radar_dati["🔥 CATALYST IMMINENTE (Evento Chiave)"][:4]:
            st.markdown(f"• {item}")
        if not radar_dati["🔥 CATALYST IMMINENTE (Evento Chiave)"]:
            st.caption("Nessun catalyst imminente rilevato.")
col_sx, col_dx = st.columns([1.65, 1.35])

with col_dx:
    with st.container(border=True):
        st.subheader("🎮 Simulatore & Portafoglio Virtuale")
        if not df_segnali.empty:
            sim_asset = st.selectbox(
                "Scegli Asset:", df_segnali["Asset"].tolist(), key="sim_asset"
            )
            riga_asset = df_segnali[df_segnali["Asset"] == sim_asset].iloc[0]
            prezzo_ingresso = float(riga_asset["Prezzo Attuale"])
            sl_tecnico = float(riga_asset["Stop Loss (Rif. Long)"])
            tp_tecnico = float(riga_asset["Take Profit (Rif. Long)"])

            c_dir, c_cap = st.columns(2)
            with c_dir:
                direzione = st.radio(
                    "Operazione:",
                    ["Long", "Short"],
                    format_func=lambda x: (
                        "🟢 Acquisto (Long)"
                        if x == "Long"
                        else "🔴 Vendita (Short)"
                    ),
                )
            with c_cap:
                capitale = st.number_input(
                    "Capitale (€/$):", min_value=10.0, value=1000.0, step=100.0
                )
                leva = st.slider("Leva:", min_value=1, max_value=10, value=1)

            with st.expander("⚙️ Imposta Commissioni & Spese Broker (%)"):
                f1, f2 = st.columns(2)
                with f1:
                    comm_tot_pct = st.number_input(
                        "Comm. + Spread (A/R %):",
                        min_value=0.0,
                        max_value=5.0,
                        value=0.20,
                        step=0.05,
                    )
                with f2:
                    overnight_pct = st.number_input(
                        "Costo Leva/Short (% al giorno):",
                        min_value=0.0,
                        max_value=1.0,
                        value=0.02,
                        step=0.01,
                    )

            esposizione = capitale * leva
            quantita = esposizione / prezzo_ingresso
            spese_comm_stimate = esposizione * (comm_tot_pct / 100.0)
            costo_giornaliero = (
                (esposizione * (overnight_pct / 100.0))
                if (leva > 1 or direzione == "Short")
                else 0.0
            )

            distanza_sl = abs(prezzo_ingresso - sl_tecnico)
            distanza_tp = abs(tp_tecnico - prezzo_ingresso)

            if direzione == "Short":
                sl_finale = round(prezzo_ingresso + distanza_sl, 4)
                tp_finale = round(prezzo_ingresso - distanza_tp, 4)
            else:
                sl_finale = sl_tecnico
                tp_finale = tp_tecnico

            st.markdown(
                f"**Prezzo:** `{prezzo_ingresso}` | **Valore Reale:**"
                f" `{esposizione:.0f} €/$` | **Q.tà:** `{quantita:.4f}`"
            )
            st.caption(
                f"💸 **Spese Broker Stimate:** `{spese_comm_stimate:.2f} €/$`"
                f" (Comm. {comm_tot_pct}%) + `{costo_giornaliero:.2f} €/g`"
                " (Overnight)"
            )

            m1, m2 = st.columns(2)
            with m1:
                st.error(f"🛑 **SL:** `{sl_finale}`")
            with m2:
                st.success(f"🎯 **TP:** `{tp_finale}`")

            if st.button(
                "💾 Apri Posizione Simulata Reale",
                type="primary",
                use_container_width=True,
            ):
                try:
                    nuovo_trade = pd.DataFrame([{
                        "asset": sim_asset,
                        "direzione": direzione,
                        "capitale": float(capitale),
                        "leva": int(leva),
                        "prezzo_ingresso": float(prezzo_ingresso),
                        "stop_loss": float(sl_finale),
                        "take_profit": float(tp_finale),
                        "stato": "APERTA",
                    }])
                    nuovo_trade.to_sql(
                        "simulated_trades",
                        engine,
                        if_exists="append",
                        index=False,
                    )
                    st.toast("✅ Posizione salvata su Supabase!", icon="🚀")
                    st.rerun()
                except Exception as e:
                    st.error(f"Errore salvataggio: {e}")

            st.divider()
            st.markdown("#### 💼 Le mie Posizioni Simulate Aperte")
            try:
                df_trades = pd.read_sql(
                    "SELECT * FROM simulated_trades WHERE stato = 'APERTA'"
                    " ORDER BY created_at DESC",
                    engine,
                )
                if not df_trades.empty:
                    mappa_prezzi = dict(
                        zip(df_segnali["Asset"], df_segnali["Prezzo Attuale"])
                    )
                    ora_attuale = datetime.now(timezone.utc)

                    for _, tr in df_trades.iterrows():
                        p_att = float(
                            mappa_prezzi.get(
                                tr["asset"], tr["prezzo_ingresso"]
                            )
                        )
                        p_ing = float(tr["prezzo_ingresso"])
                        cap_tr = float(tr["capitale"])
                        leva_tr = int(tr["leva"])
                        esp_tr = cap_tr * leva_tr
                        q_tr = esp_tr / p_ing

                        giorni_aperta = 0
                        if pd.notnull(tr.get("created_at")):
                            dt_apertura = pd.to_datetime(
                                tr["created_at"], utc=True
                            )
                            giorni_aperta = max(
                                0, (ora_attuale - dt_apertura).days
                            )

                        spese_comm = esp_tr * (comm_tot_pct / 100.0)
                        spese_swap = (
                            (esp_tr * (overnight_pct / 100.0) * giorni_aperta)
                            if (leva_tr > 1 or tr["direzione"] == "Short")
                            else 0.0
                        )
                        spese_totali = spese_comm + spese_swap

                        if tr["direzione"] == "Long":
                            pnl_lordo = (p_att - p_ing) * q_tr
                            colpito_tp = p_att >= float(tr["take_profit"])
                            colpito_sl = p_att <= float(tr["stop_loss"])
                        else:
                            pnl_lordo = (p_ing - p_att) * q_tr
                            colpito_tp = p_att <= float(tr["take_profit"])
                            colpito_sl = p_att >= float(tr["stop_loss"])

                        pnl_netto = pnl_lordo - spese_totali
                        pnl_pct = (pnl_netto / cap_tr) * 100
                        badge = (
                            "🎯 TARGET!"
                            if colpito_tp
                            else (
                                "🛑 STOP LOSS!" if colpito_sl else "⏳ IN CORSO"
                            )
                        )

                        with st.container(border=True):
                            st.markdown(
                                f"**{tr['asset']}** ({tr['direzione']}"
                                f" {leva_tr}x) — `{badge}`"
                            )
                            st.caption(
                                f"Ingresso: `{p_ing}` → Attuale: `{p_att}` |"
                                f" Valore: `{esp_tr:.0f} €/$`"
                            )
                            st.caption(
                                f"Lordo: `{pnl_lordo:+.2f}` | Spese Broker:"
                                f" `-{spese_totali:.2f} €/$` ({giorni_aperta}gg)"
                            )

                            if pnl_netto >= 0:
                                st.success(
                                    f"Netto Reale: **+{pnl_netto:.2f} €/$"
                                    f" ({pnl_pct:+.2f}%)**"
                                )
                            else:
                                st.error(
                                    f"Netto Reale: **{pnl_netto:.2f} €/$"
                                    f" ({pnl_pct:+.2f}%)**"
                                )

                            if tr["asset"] in dict_candele:
                                with st.expander(
                                    f"🕯️ Grafico a Candele & SL/TP ({tr['asset']})"
                                ):
                                    df_c = dict_candele[tr["asset"]]
                                    fig = go.Figure(
                                        data=[
                                            go.Candlestick(
                                                x=df_c.index,
                                                open=df_c["Open"],
                                                high=df_c["High"],
                                                low=df_c["Low"],
                                                close=df_c["Close"],
                                                name=tr["asset"],
                                            )
                                        ]
                                    )
                                    fig.add_hline(
                                        y=p_ing,
                                        line_dash="dash",
                                        line_color="#38BDF8",
                                        annotation_text=f"Ingresso: {p_ing}",
                                    )
                                    fig.add_hline(
                                        y=float(tr["stop_loss"]),
                                        line_dash="dot",
                                        line_color="#EF4444",
                                        annotation_text=f"SL: {tr['stop_loss']}",
                                    )
                                    fig.add_hline(
                                        y=float(tr["take_profit"]),
                                        line_dash="dot",
                                        line_color="#10B981",
                                        annotation_text=f"TP: {tr['take_profit']}",
                                    )
                                    fig.update_layout(
                                        height=260,
                                        margin=dict(l=5, r=5, t=20, b=5),
                                        xaxis_rangeslider_visible=False,
                                        template="plotly_dark",
                                    )
                                    st.plotly_chart(
                                        fig,
                                        use_container_width=True,
                                        key=f"chart_{tr['id']}",
                                    )

                            if st.button(
                                "Chiudi Posizione", key=f"close_{tr['id']}"
                            ):
                                with engine.begin() as conn:
                                    conn.execute(
                                        text(
                                            "UPDATE simulated_trades SET stato"
                                            " = 'CHIUSA' WHERE id = :id"
                                        ),
                                        {"id": int(tr["id"])},
                                    )
                                st.rerun()
                else:
                    st.info("Nessuna posizione aperta.")
            except Exception as e:
                st.warning(f"Errore lettura posizioni: {e}")
with col_sx:
    st.subheader("🎯 Segnali Operativi & Gestione Rischio")
    if not df_segnali.empty:
        candidati_buy = df_segnali[
            df_segnali["Segnale Settimanale"].str.contains("ACQUISTO|ACCUMULO")
            | (df_segnali["RSI (14g)"] < 30)
        ].sort_values(by="RSI (14g)", ascending=True)

        candidati_sell = df_segnali[
            df_segnali["Segnale Settimanale"].str.contains(
                "VENDITA|ALLEGGERIRE"
            )
        ].sort_values(by="RSI (14g)", ascending=False)

        box1, box2 = st.columns(2)
        with box1:
            st.info("🔍 **Riferimenti Tecnici Rialzisti (Top 2):**")
            for _, row in candidati_buy.head(2).iterrows():
                st.write(
                    f"• **{row['Asset']}** (`{row['Prezzo Attuale']}`) → RSI:"
                    f" `{row['RSI (14g)']}` | TP:"
                    f" `{row['Take Profit (Rif. Long)']}`"
                )
        with box2:
            st.warning("⚠️ **Riferimenti Tecnici di Debolezza (Top 2):**")
            for _, row in candidati_sell.head(2).iterrows():
                st.write(
                    f"• **{row['Asset']}** (`{row['Prezzo Attuale']}`) →"
                    f" {row['Segnale Settimanale']}"
                )

        st.dataframe(df_segnali, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("📈 Analisi Visiva: Prezzo vs Medie Mobili (Ultimi 6 Mesi)")
    if dict_grafici:
        asset_scelto = st.selectbox(
            "Seleziona l'asset da ispezionare sul grafico:",
            list(dict_grafici.keys()),
        )
        st.line_chart(
            dict_grafici[asset_scelto], color=["#00CC96", "#FFA15A", "#EF553B"]
        )

    with st.expander("📂 Consulta Storico Salvato nel Database Supabase"):
        try:
            df_hist = pd.read_sql(
                "SELECT * FROM market_snapshots ORDER BY timestamp_utc DESC"
                " LIMIT 30",
                engine,
            )
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
        except Exception as e:
            st.write(f"In attesa dati: {e}")

st.divider()
st.subheader(
    "📰 Feed Notizie Live & Riferimenti Titoli"
    f" ({dati_news.get('totale_notizie', 0)} articoli)"
)
tutte_news = dati_news.get("notizie", [])
if tutte_news:
    opzioni_filtro = ["Tutte"] + sorted(
        list(set(n["asset_riferimento"] for n in tutte_news))
    )
    filtro_scelto = st.selectbox(
        "Filtra notizie per Titolo / Asset di riferimento:", opzioni_filtro
    )
    news_filtrate = (
        tutte_news
        if filtro_scelto == "Tutte"
        else [n for n in tutte_news if n["asset_riferimento"] == filtro_scelto]
    )
    with st.container(height=400):
        for n in news_filtrate:
            st.markdown(
                f"**`[{n['asset_riferimento']}]`** {n['titolo']} *({n['data']}"
                f" - {n.get('fonte', '')})*"
            )

# Esempio di controllo automatico al ricaricamento / tick di Streamlit
posizioni_rimaste = []

for pos in st.session_state.get("posizioni_aperte", []):
    asset = pos["asset"]
    prezzo_live = prezzi_correnti[asset]
    segnale = segnali_tecnici[asset]       # Output di motore_analisi.py
    sentiment = punteggi_news[asset]       # Output di aggiorna_news.py

    deve_chiudere, motivo = valuta_chiusura_posizione(pos, prezzo_live, segnale, sentiment)

    if deve_chiudere:
        pos["prezzo_chiusura"] = prezzo_live
        pos["motivo"] = motivo
        st.session_state.storico_operazioni.append(pos)
        st.toast(f"Chiusa posizione {pos['tipo']} su {asset}: {motivo}")
    else:
        posizioni_rimaste.append(pos)

st.session_state.posizioni_aperte = posizioni_rimaste
