
import streamlit as st
import pandas as pd
import yfinance as yf
import requests
from datetime import datetime, timezone
from streamlit_autorefresh import st_autorefresh
from sqlalchemy import create_engine

st.set_page_config(
    page_title="Global Financial & Macro Aggregator",
    page_icon="📊",
    layout="wide"
)

# Refresh automatico ogni 60 secondi
st_autorefresh(interval=60 * 1000, key="datarefresh")

# Connessione al Database PostgreSQL (Supabase)
@st.cache_resource
def get_db_engine():
    db_url = st.secrets["DATABASE_URL"]
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(db_url)

engine = get_db_engine()

st.title("📊 Aggregatore Dati Finanziari + Auto-Save Database")
st.caption(f"Ultimo aggiornamento UTC: **{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}**")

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
    
    # Salvataggio automatico su Supabase
    if not df_new.empty:
        try:
            df_new.to_sql("market_snapshots", engine, if_exists="append", index=False)
            st.toast("✅ Dati salvati nel database!", icon="💾")
        except Exception as e:
            st.error(f"Errore salvataggio DB: {e}")
            
    return df_new

# Esegue la raccolta e il salvataggio ad ogni ciclo
df_live = fetch_and_save_data()

# Visualizzazione dati in tempo reale
st.subheader("Rilevazione Attuale (Appena salvata nel DB)")
st.dataframe(df_live, use_container_width=True, hide_index=True)

# Lettura storico dal Database per verifica
st.subheader("Ultimi 20 record salvati nel Mega Database")
try:
    df_history = pd.read_sql("SELECT * FROM market_snapshots ORDER BY timestamp_utc DESC LIMIT 20", engine)
    st.dataframe(df_history, use_container_width=True, hide_index=True)
except Exception as e:
    st.warning(f"In attesa dei primi dati dal DB: {e}")
