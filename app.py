import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import requests
from datetime import datetime, timezone
from streamlit_autorefresh import st_autorefresh
from sqlalchemy import create_engine

st.set_page_config(
    page_title="Global Financial & Signal Engine",
    page_icon="📈",
    layout="wide"
)

# Refresh automatico ogni 60 secondi
st_autorefresh(interval=60 * 1000, key="datarefresh")

@st.cache_resource
def get_db_engine():
    db_url = st.secrets["DATABASE_URL"]
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(db_url)

engine = get_db_engine()

st.title("📈 Motore di Analisi Finanziaria & Segnali Operativi")
st.caption(f"Ultimo aggiornamento UTC: **{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}**")

# --- 1. RACCOLTA E SALVATAGGIO DATI ---
def fetch_and_save_data():
    tickers = {
        "BTC-USD": ("Bitcoin (BTC/USD)", "Prezzi & Mercati"),
        "ETH-USD": ("Ethereum (ETH/USD)", "Prezzi & Mercati"),
        "EURUSD=X": ("Cambio EUR/USD", "Prezzi & Mercati"),
        "^GSPC": ("S&P 500", "Prezzi & Mercati"),
        "FTSEMIB.MI": ("FTSE MIB", "Prezzi & Mercati"),
        "^TNX": ("Rendimento Treasury USA 10Y (%)", "Indicatori Macro")
    }
    
    records = []
    now_iso = datetime.now(timezone.utc)
    
    for symbol, (name, category) in tickers.items():
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="2d")
            if not hist.empty:
                current_price = float(hist["Close"].iloc[-1])
                prev_price = float(hist["Close"].iloc[0]) if len(hist) > 1 else current_price
                change_pct = ((current_price - prev_price) / prev_price) * 100 if prev_price != 0 else 0.0
                
                records.append({
                    "timestamp_utc": now_iso,
                    "categoria": category,
                    "asset_indicatore": name,
                    "simbolo": symbol,
                    "valore": round(current_price, 4),
                    "variazione_24h": round(change_pct, 2),
                    "fonte": "Yahoo Finance"
                })
        except Exception:
            pass
            
    try:
        fg_res = requests.get("https://alternative.me", timeout=5).json()
        fg_value = float(fg_res["data"][0]["value"])
        fg_class = fg_res["data"][0]["value_classification"]
        records.append({
            "timestamp_utc": now_iso,
            "categoria": "Notizie & Sentiment",
            "asset_indicatore": f"Crypto Fear & Greed ({fg_class})",
            "simbolo": "FNG-INDEX",
            "valore": fg_value,
            "variazione_24h": 0.0,
            "fonte": "Alternative.me API"
        })
    except Exception:
        pass

    df_new = pd.DataFrame(records)
    if not df_new.empty:
        try:
            df_new.to_sql("market_snapshots", engine, if_exists="append", index=False)
            st.toast("✅ Dati salvati nel database!", icon="💾")
        except Exception as e:
            st.error(f"Errore salvataggio DB: {e}")
    return df_new

# --- 2. FUNZIONI DI CALCOLO TECNICO ---
def calcola_rsi(series, period=14):
    if len(series) < period + 1:
        return None
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi.iloc[-1]), 2) if not pd.isna(rsi.iloc[-1]) else None

def genera_segnale(prezzo, sma20, rsi, fng_score):
    punti = 0
    motivi = []
    
    # Valutazione RSI
    if rsi is not None:
        if rsi < 30:
            punti += 2
            motivi.append("RSI Ipervenduto (<30)")
        elif rsi > 70:
            punti -= 2
            motivi.append("RSI Ipercomprato (>70)")
            
    # Valutazione Trend (SMA 20)
    if sma20 is not None:
        if prezzo > sma20:
            punti += 1
            motivi.append("Sopra Media Mobile")
        else:
            punti -= 1
            motivi.append("Sotto Media Mobile")
            
    # Valutazione Sentiment Globale
    if fng_score is not None:
        if fng_score < 25:
            punti += 1
            motivi.append("Paura Estrema (Opportunità)")
        elif fng_score > 75:
            punti -= 1
            motivi.append("Euforia Estrema (Rischio)")
            
    if punti >= 3:
        verdetto = "🟢 FORTE ACQUISTO"
    elif punti >= 1:
        verdetto = "🟡 ACCUMULO / BUY"
    elif punti == 0:
        verdetto = "⚪ NEUTRALE / ATTENDI"
    elif punti >= -2:
        verdetto = "🟠 ALLEGGERIRE / SELL"
    else:
        verdetto = "🔴 FORTE VENDITA"
        
    return verdetto, ", ".join(motivi) if motivi else "Dati in fase di accumulo"

# Esegue raccolta
df_live = fetch_and_save_data()

# --- 3. ANALISI DALLO STORICO DEL DATABASE ---
st.header("🧠 Segnali Operativi Calcolati dal Database")

try:
    # Legge le ultime 500 rilevazioni dal database
    query = "SELECT * FROM market_snapshots ORDER BY timestamp_utc ASC LIMIT 500"
    df_db = pd.read_sql(query, engine)
    
    if not df_db.empty:
        # Recupera l'ultimo valore Fear & Greed disponibile
        fng_rows = df_db[df_db["simbolo"] == "FNG-INDEX"]
        ultimo_fng = float(fng_rows["valore"].iloc[-1]) if not fng_rows.empty else None
        
        analisi_risultati = []
        asset_da_analizzare = df_db[df_db["categoria"] == "Prezzi & Mercati"]["simbolo"].unique()
        
        for sym in asset_da_analizzare:
            df_asset = df_db[df_db["simbolo"] == sym].sort_values("timestamp_utc")
            nome_asset = df_asset["asset_indicatore"].iloc[-1]
            prezzi = df_asset["valore"]
            prezzo_attuale = float(prezzi.iloc[-1])
            n_rilevazioni = len(prezzi)
            
            # Calcola SMA 20 (o media disponibile se meno di 20 punti)
            sma20 = round(float(prezzi.tail(20).mean()), 4) if n_rilevazioni >= 5 else None
            rsi14 = calcola_rsi(prezzi, period=14)
            
            segnale, dettagli = genera_segnale(prezzo_attuale, sma20, rsi14, ultimo_fng)
            
            analisi_risultati.append({
                "Asset": nome_asset,
                "Ticker": sym,
                "Prezzo Attuale": prezzo_attuale,
                "SMA (20 ril.)": sma20 if sma20 else "In attesa (min 5)",
                "RSI (14 ril.)": rsi14 if rsi14 else f"In attesa ({n_rilevazioni}/15)",
                "Rilevazioni DB": n_rilevazioni,
                "Segnale Operativo": segnale,
                "Motivazione Tecnica": dettagli
            })
            
        df_segnali = pd.DataFrame(analisi_risultati)
        st.dataframe(df_segnali, use_container_width=True, hide_index=True)
    else:
        st.info("Nessun dato storico presente. Lascia aperta la pagina per accumulare rilevazioni.")
except Exception as e:
    st.error(f"Errore durante l'analisi del database: {e}")

# --- 4. TABELLA LIVE GREZZA ---
with st.expander("Visualizza Rilevazione Grezza Appena Salvata"):
    st.dataframe(df_live, use_container_width=True, hide_index=True)
