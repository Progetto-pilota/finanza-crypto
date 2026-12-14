import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import requests
from datetime import datetime, timezone
from streamlit_autorefresh import st_autorefresh
from sqlalchemy import create_engine

st.set_page_config(
    page_title="Swing & Macro Signal Engine",
    page_icon="📊",
    layout="wide"
)

# Refresh automatico ogni 5 minuti
st_autorefresh(interval=5 * 60 * 1000, key="datarefresh")

@st.cache_resource
def get_db_engine():
    db_url = st.secrets["DATABASE_URL"]
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(
        db_url,
        connect_args={"prepare_threshold": None},
        pool_pre_ping=True
    )

engine = get_db_engine()

st.title("📊 Motore di Analisi Settimanale, Livelli ATR & Grafici")
st.caption(f"Orizzonte: **Investimenti di Settimane (Swing)** | Aggiornamento UTC: **{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}**")

# --- 1. FUNZIONI DI CALCOLO TECNICO (RSI & ATR) ---
def calcola_rsi(series, period=14):
    if len(series) < period + 1:
        return None
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/period, adjust=False).mean()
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
    atr = tr.ewm(alpha=1/period, adjust=False).mean()
    return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else None

def genera_segnale_settimanale(prezzo, sma20, sma50, rsi, fng_score, vix_val, is_crypto=False):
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
# --- 2. SCARICAMENTO DATI MACRO, SENTIMENT E STORICO 6 MESI ---
@st.cache_data(ttl=280)
def analizza_mercati_settimanali():
    fng_value = None
    fng_class = "N/D"
    try:
        api_url = "https://api." + "alternative.me/fng/"
        fg_res = requests.get(api_url, timeout=5).json()
        fng_value = float(fg_res["data"][0]["value"])
        fng_class = fg_res["data"][0]["value_classification"]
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
        "GC=F": ("Oro (Gold Futures)", "Materie Prime", False)
    }

    risultati_analisi = []
    records_db = []
    storico_grafici = {}
    now_iso = datetime.now(timezone.utc)

    for sym, (nome, cat, is_crypto) in assets.items():
        try:
            hist = yf.Ticker(sym).history(period="6mo", interval="1d")
            if len(hist) >= 50:
                close = hist["Close"]
                prezzo_attuale = float(close.iloc[-1])
                prezzo_7gg = float(close.iloc[-6]) if len(close) >= 6 else prezzo_attuale
                var_7gg = ((prezzo_attuale - prezzo_7gg) / prezzo_7gg) * 100
                
                sma20 = round(float(close.tail(20).mean()), 4)
                sma50 = round(float(close.tail(50).mean()), 4)
                rsi14 = calcola_rsi(close, period=14)
                atr14 = calcola_atr(hist, period=14)
                
                if atr14:
                    stop_loss = round(prezzo_attuale - (1.5 * atr14), 4)
                    take_profit = round(prezzo_attuale + (3.0 * atr14), 4)
                else:
                    stop_loss = None
                    take_profit = None
                
                segnale, dettagli = genera_segnale_settimanale(
                    prezzo_attuale, sma20, sma50, rsi14, fng_value, vix_val, is_crypto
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
                    "Analisi Tecnica & Macro": dettagli
                })
                
                df_chart = pd.DataFrame({
                    "Prezzo Chiusura": close,
                    "SMA 20g": close.rolling(20).mean(),
                    "SMA 50g": close.rolling(50).mean()
                }).dropna()
                storico_grafici[nome] = df_chart
                
                records_db.append({
                    "timestamp_utc": now_iso,
                    "categoria": cat,
                    "asset_indicatore": nome,
                    "simbolo": sym,
                    "valore": round(prezzo_attuale, 4),
                    "variazione_24h": round(var_7gg, 2),
                    "fonte": f"Signal: {segnale}"
                })
        except Exception:
            pass

    return pd.DataFrame(risultati_analisi), pd.DataFrame(records_db), storico_grafici, fng_value, fng_class, vix_val, tnx_val

df_segnali, df_db_save, dict_grafici, fng_val, fng_txt, vix, tnx = analizza_mercati_settimanali()

# Salvataggio snapshot nel Database Supabase
if not df_db_save.empty:
    try:
        df_db_save.to_sql("market_snapshots", engine, if_exists="append", index=False)
        st.toast("✅ Dati, segnali e livelli ATR salvati su Supabase!", icon="💾")
    except Exception as e:
        st.error(f"Errore DB: {e}")

# --- 3. PANNELLO CONTESTO MACROECONOMICO ---
st.subheader("🌍 Contesto Macroeconomico & Sentiment Globale")
c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Crypto Fear & Greed", f"{int(fng_val)}/100 ({fng_txt})" if fng_val else "N/D")
with c2:
    st.metric("Indice Volatilità VIX (Wall Street)", f"{vix:.2f}" if vix else "N/D")
with c3:
    st.metric("Rendimento Treasury USA 10Y", f"{tnx:.2f}%" if tnx else "N/D")

st.divider()

# --- 4. TABELLA SEGNALI OPERATIVI + LIVELLI RISCHIO ---
st.subheader("🎯 Segnali Operativi & Gestione Rischio (Orizzonte Settimane)")
if not df_segnali.empty:
    st.dataframe(df_segnali, use_container_width=True, hide_index=True)
    st.caption("ℹ️ *I livelli Stop Loss (-1.5x ATR) e Take Profit (+3.0x ATR) sono riferimenti tecnici calcolati sulla volatilità giornaliera a 14 giorni per operazioni rialziste (Long).*")
else:
    st.warning("Impossibile caricare i dati storici al momento.")

st.divider()

# --- 5. GRAFICO INTERATTIVO PREZZO VS MEDIE MOBILI ---
st.subheader("📈 Analisi Visiva: Prezzo vs Medie Mobili (Ultimi 6 Mesi)")
if dict_grafici:
    asset_scelto = st.selectbox("Seleziona l'asset da ispezionare sul grafico:", list(dict_grafici.keys()))
    st.line_chart(
        dict_grafici[asset_scelto],
        color=["#00CC96", "#FFA15A", "#EF553B"]
    )
    st.caption("Legenda linee: **Verde** = Prezzo di chiusura | **Arancione** = Media Mobile 20 giorni | **Rosso** = Media Mobile 50 giorni")

# --- 6. STORICO SEGNALI SALVATI NEL DATABASE ---
with st.expander("📂 Consulta Storico Salvato nel Database Supabase"):
    try:
        df_hist = pd.read_sql("SELECT * FROM market_snapshots ORDER BY timestamp_utc DESC LIMIT 30", engine)
        st.dataframe(df_hist, use_container_width=True, hide_index=True)
    except Exception as e:
        st.write(f"In attesa dati: {e}")
