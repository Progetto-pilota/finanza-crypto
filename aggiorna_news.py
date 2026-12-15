from datetime import datetime, timedelta
import json
import os
from deep_translator import GoogleTranslator
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA"]

def traduci_titoli_veloce(lista_titoli):
    """Traduce tutti i titoli in UNA SOLA chiamata (2 secondi max) senza mai bloccare l'app."""
    if not lista_titoli:
        return []
    try:
        # Unisce i titoli con un a capo per fare 1 sola richiesta invece di 50
        testo_unico = "\n".join(t.replace("\n", " ") for t in lista_titoli)
        tradotto = GoogleTranslator(source="en", target="it").translate(
            testo_unico[:4500]
        )
        risultati = tradotto.split("\n")
        # Se il numero di righe coincide, restituisce i titoli tradotti
        if len(risultati) == len(lista_titoli):
            return risultati
    except Exception:
        pass
    return lista_titoli  # Se Google non risponde subito, restituisce l'originale senza bloccarsi

def ottieni_chiave_api():
    if "FINNHUB_API_KEY" in st.secrets:
        return st.secrets["FINNHUB_API_KEY"].strip()
    return os.environ.get("FINNHUB_API_KEY", "").strip()

def scarica_news_generali(categoria, api_key):
    url = "https://" + "finnhub.io/api/v1/news"
    parametri = {"category": categoria, "token": api_key}
    r = requests.get(url, params=parametri, timeout=10)
    r.raise_for_status()
    dati = r.json()[:15]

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

    r = requests.get(url, params=parametri, timeout=10)
    r.raise_for_status()
    dati = r.json()[:5]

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

            # Traduce i primi 25 titoli in un colpo solo (velocissimo)
            titoli_da_tradurre = [n["titolo"] for n in tutte_le_news[:25]]
            titoli_tradotti = traduci_titoli_veloce(titoli_da_tradurre)
            for i, titolo_it in enumerate(titoli_tradotti):
                tutte_le_news[i]["titolo"] = titolo_it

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
