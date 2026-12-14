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

# Refresh automatico ogni 5 minuti (ideale per swing trading senza intasare il DB)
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

st.title("📊 Motore di Analisi Settimanale & Macroeconomica")
st.caption(f"Orizzonte: **Investimenti di Settimane (Swing)** | Aggiornamento UTC: **{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}**")

# --- 1. FUNZIONI DI CALCOLO TECNICO SU BASE GIORNALIERA ---
def calcola_rsi(series, period=14):
    if len(series) < period + 1:
        return None
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi.iloc[-1]), 2) if not pd.isna(rsi.iloc[-1]) else None

def genera_segnale_settimanale(prezzo, sma20, sma50, rsi, fng_score, vix_val, is_crypto=False):
    punti = 0
    motivi = []
    
    # 1. Analisi Trend di Medio Periodo (SMA 20 e SMA 50 giorni)
    if sma20 and sma50:
        if prezzo > sma20 and sma20 > sma50:
            punti += 2
            motivi.append("Trend Settimanale Rialzista (Prezzo > SMA20 > SMA50)")
        elif prezzo < sma20 and sma20 < sma50:
            punti -= 2
            motivi.append("Trend Settimanale Ribassista (Prezzo < SMA20 < SMA50)")
        elif prezzo > sma50:
            punti += 1
            motivi.append("Sopra supporto SMA50")
        else:
            punti -= 1
            motivi.append("Sotto resistenza SMA50")
            
    # 2. Analisi Ciclo RSI (14 giorni)
    if rsi is not None:
        if rsi < 32:
            punti += 2
            motivi.append(f"RSI Ipervenduto ({rsi}) - Zona Rimbalzo")
        elif rsi > 68:
            punti -= 2
            motivi.append(f"RSI Ipercomprato ({rsi}) - Rischio Storno")
        elif 45 <= rsi <= 60:
            punti += 1
            motivi.append(f"Momentum Sano (RSI {rsi})")
            
    # 3. Filtro Sentiment & Rischio Macro
    if is_crypto and fng_score is not None:
        if fng_score < 25:
            punti += 1
            motivi.append("Paura Estrema Crypto (Accumulo)")
        elif fng_score > 75:
            punti -= 1
            motivi.append("Euforia Estrema Crypto (Cautela)")
    elif not is_crypto and vix_val is not None:
        if vix_val > 25:
            punti -= 1
            motivi.append(f"Alta Volatilità Mercati (VIX {vix_val:.1f})")
        elif vix_val < 16:
            punti += 1
            motivi.append("Mercati Calmi (VIX Basso)")

    # Verdetto Finale
    if punti >= 4:
        verdetto = "🟢 FORTE ACQUISTO (Swing)"
    elif punti >= 2:
        verdetto = "🟡 ACCUMULO GRADUALE"
    elif punti >= -1:
        verdetto = "⚪ NEUTRALE / ATTENDI"
    elif punti >= -3:
        verdetto = "🟠 ALLEGGERIRE / PRENDI PROFITTO"
    else:
        verdetto = "🔴 FORTE VENDITA / DIFESA"
        
    return verdetto, " | ".join(motivi) if motivi else "Nessun segnale chiaro"

# --- 2. SCARICAMENTO DATI MACRO, SENTIMENT E STORICO 6 MESI ---
@st.cache_data(ttl=280)
def analizza_mercati_settimanali():
    # Recupero Sentiment Crypto
    fng_value = None
    fng_class = "N/D"
    try:
        fg_res = requests.get("https://alternative.me", timeout=5).json()
        fng_value = float(fg_res["data"][0]["value"])
        fng_class = fg_res["data"][0]["value_classification"]
    except Exception:
        pass

    # Recupero VIX (Indice Paura Wall Street) e Treasury 10Y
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
    now_iso = datetime.now(timezone.utc)

    for sym, (nome, cat, is_crypto) in assets.items():
        try:
            # Scarica 6 mesi di candele giornaliere reali
            hist = yf.Ticker(sym).history(period="6mo", interval="1d")
            if len(hist) >= 50:
                close = hist["Close"]
                prezzo_attuale = float(close.iloc[-1])
                prezzo_7gg = float(close.iloc[-6]) if len(close) >= 6 else prezzo_attuale
                var_7gg = ((prezzo_attuale - prezzo_7gg) / prezzo_7gg) * 100
                
                sma20 = round(float(close.tail(20).mean()), 4)
                sma50 = round(float(close.tail(50).mean()), 4)
                rsi14 = calcola_rsi(close, period=14)
                
                segnale, dettagli = genera_segnale_settimanale(
                    prezzo_attuale, sma20, sma50, rsi14, fng_value, vix_val, is_crypto
                )
                
                risultati_analisi.append({
                    "Categoria": cat,
                    "Asset": nome,
                    "Prezzo Attuale": round(prezzo_attuale, 4),
                    "Var. 7 Giorni": f"{var_7gg:+.2f}%",
                    "SMA 20g": sma20,
                    "SMA 50g": sma50,
                    "RSI (14g)": rsi14,
                    "Segnale Settimanale": segnale,
                    "Analisi Tecnica & Macro": dettagli
                })
                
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

    return pd.DataFrame(risultati_analisi), pd.DataFrame(records_db), fng_value, fng_class, vix_val, tnx_val

df_segnali, df_db_save, fng_val, fng_txt, vix, tnx = analizza_mercati_settimanali()

# Salvataggio snapshot nel Database Supabase
if not df_db_save.empty:
    try:
        df_db_save.to_sql("market_snapshots", engine, if_exists="append", index=False)
        st.toast("✅ Analisi settimanale salvata su Supabase!", icon="💾")
    except Exception as e:
        st.error(f"Errore DB: {e}")

# --- 3. PANNELLO CONTESTO MACROECONOMICO ---
st.subheader("🌍 Contesto Macroeconomico & Sentiment Globale")
c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Crypto Fear & Greed", f"{int(fng_val)}/100 ({fng_txt})" if fng_val else "N/D")
with c2:
    st.metric("Indice Volatilità VIX (Wall Street)", f"{vix:.2f}" if vix else "N/D", help="Sopra 25 indica alta paura sui mercati azionari")
with c3:
    st.metric("Rendimento Treasury USA 10Y", f"{tnx:.2f}%" if tnx else "N/D", help="Tassi alti frenano azioni e crypto")

st.divider()

# --- 4. TABELLA SEGNALI OPERATIVI SETTIMANALI ---
st.subheader("🎯 Segnali Operativi (Orizzonte Settimane)")
if not df_segnali.empty:
    st.dataframe(df_segnali, use_container_width=True, hide_index=True)
else:
    st.warning("Impossibile caricare i dati storici al momento.")

# --- 5. STORICO SEGNALI SALVATI NEL DATABASE ---
with st.expander("📂 Consulta Storico Salvato nel Database Supabase"):
    try:
        df_hist = pd.read_sql("SELECT * FROM market_snapshots ORDER BY timestamp_utc DESC LIMIT 30", engine)
        st.dataframe(df_hist, use_container_width=True, hide_index=True)
    except Exception as e:
        st.write(f"In attesa dati: {e}")
