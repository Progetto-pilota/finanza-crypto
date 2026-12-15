from datetime import datetime, timedelta
import json
import os
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA"]

def traduci_veloce(testo):
    """Traduce un testo con limite massimo di 3 secondi: impossibile che si blocchi."""
    if not testo or not testo.strip():
        return ""
    try:
        url = "https://googleapis.com"
        parametri = {
            "client": "gtx",
            "sl": "en",
            "tl": "it",
            "dt": "t",
            "q": testo[:500],
        }
        r = requests.get(url, params=parametri, timeout=3)
        if r.status_code == 200:
            dati = r.json()
            return "".join(pezzo[0] for pezzo in dati[0] if pezzo[0])
    except Exception:
        pass
    return testo

def ottieni_chiave_api():
    if "FINNHUB_API_KEY" in st.secrets:
        return st.secrets["FINNHUB_API_KEY"].strip()
    return os.environ.get("FINNHUB_API_KEY", "").strip()

def scarica_news_generali(categoria, api_key):
    url = "https://" + "finnhub.io/api/v1/news"
    parametri = {"category": categoria, "token": api_key}
    r = requests.get(url, params=parametri, timeout=5)
    r.raise_for_status()
    dati = r.json()[:10]  # Prime 10 notizie per velocità massima

    risultati = []
    for item in dati:
        risultati.append({
            "asset_riferimento": categoria.upper(),
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": item.get("headline", ""),
            "riassunto": item.get("summary", ""),
        })
    return risultati

def scarica_news_titolo(simbolo, api_key):
    oggi = datetime.now().strftime("%Y-%m-%d")
    tre_giorni_fa = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    url = "https://" + "finnhub.io/api/v1/company-news"
    parametri = {
        "symbol": simbolo,
        "from": tre_giorni_fa,
        "to": oggi,
        "token": api_key,
    }

    r = requests.get(url, params=parametri, timeout=5)
    r.raise_for_status()
    dati = r.json()[:3]  # Prime 3 notizie per singolo titolo

    risultati = []
    for item in dati:
        risultati.append({
            "asset_riferimento": simbolo,
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": item.get("headline", ""),
            "riassunto": item.get("summary", ""),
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

            # Traduce in blocco i primi 15 titoli con timeout rigido di 3 secondi
            blocco = " ||| ".join(n["titolo"] for n in tutte_le_news[:15])
            blocco_it = traduci_veloce(blocco)
            titoli_it = blocco_it.split(" ||| ")
            if len(titoli_it) == len(tutte_le_news[:15]):
                for i, t in enumerate(titoli_it):
                    tutte_le_news[i]["titolo"] = t.strip()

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

