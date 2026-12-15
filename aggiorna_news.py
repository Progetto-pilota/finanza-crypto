from datetime import datetime, timedelta
import json
import os
from deep_translator import GoogleTranslator
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA"]

# Inizializza il traduttore Inglese -> Italiano
traduttore = GoogleTranslator(source="en", target="it")

def traduci_testo(testo):
    """Traduce una stringa in italiano gestendo eventuali testi vuoti o errori."""
    if not testo or not testo.strip():
        return ""
    try:
        # Limita a 1500 caratteri per sicurezza e velocità
        return traduttore.translate(testo[:1500])
    except Exception:
        return testo  # Se la traduzione fallisce, mantiene l'originale

def ottieni_chiave_api():
    """Recupera la chiave da st.secrets o dalle variabili d'ambiente."""
    if "FINNHUB_API_KEY" in st.secrets:
        return st.secrets["FINNHUB_API_KEY"].strip()
    return os.environ.get("FINNHUB_API_KEY", "").strip()

def scarica_news_generali(categoria, api_key):
    """Scarica e traduce notizie macro/mercati ('general') o crypto ('crypto')."""
    url = "https://" + "finnhub.io/api/v1/news"
    parametri = {"category": categoria, "token": api_key}
    r = requests.get(url, params=parametri, timeout=10)
    r.raise_for_status()
    dati = r.json()

    risultati = []
    for item in dati[:15]:  # Ultime 15 notizie per categoria per velocizzare la traduzione
        risultati.append({
            "asset_riferimento": categoria.upper(),
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": traduci_testo(item.get("headline", "")),
            "riassunto": traduci_testo(item.get("summary", "")),
        })
    return risultati

def scarica_news_titolo(simbolo, api_key):
    """Scarica e traduce notizie specifiche di un singolo titolo degli ultimi 3 giorni."""
    oggi = datetime.now().strftime("%Y-%m-%d")
    tre_giorni_fa = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    url = "https://" + "finnhub.io/api/v1/company-news"
    parametri = {
        "symbol": simbolo,
        "from": tre_giorni_fa,
        "to": oggi,
        "token": api_key,
    }

    r = requests.get(url, params=parametri, timeout=10)
    r.raise_for_status()
    dati = r.json()

    risultati = []
    for item in dati[:5]:  # Ultime 5 notizie per singolo titolo
        risultati.append({
            "asset_riferimento": simbolo,
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": traduci_testo(item.get("headline", "")),
            "riassunto": traduci_testo(item.get("summary", "")),
        })
    return risultati

def genera_json():
    api_key = ottieni_chiave_api()
    tutte_le_news = []
    errore_rilevato = None

    if not api_key:
        errore_rilevato = "Chiave FINNHUB_API_KEY non trovata nei Secrets!"
    else:
        try:
            tutte_le_news.extend(scarica_news_generali("general", api_key))
            tutte_le_news.extend(scarica_news_generali("crypto", api_key))
            for titolo in TITOLI_DA_MONITORARE:
                tutte_le_news.extend(scarica_news_titolo(titolo, api_key))
        except Exception as e:
            errore_rilevato = f"Errore chiamata Finnhub: {str(e)}"

    contenitore = {
        "ultimo_aggiornamento": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "totale_notizie": len(tutte_le_news),
        "errore": errore_rilevato,
        "notizie": tutte_le_news,
    }

    with open(FILE_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(contenitore, f, ensure_ascii=False, indent=4)
