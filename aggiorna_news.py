from datetime import datetime, timedelta
import json
import os
from deep_translator import GoogleTranslator, MyMemoryTranslator
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA"]

def traduci_lista_testi(lista_testi):
    """Traduce una lista di frasi in blocco usando Google o MyMemory come riserva."""
    if not lista_testi:
        return []

    # 1. Prova prima con GoogleTranslator usando la traduzione a blocchi (veloce e meno bloccata)
    try:
        traduttore_g = GoogleTranslator(source="en", target="it")
        risultati = traduttore_g.translate_batch(lista_testi)
        if risultati and risultati[0] != lista_testi[0]:
            return risultati
    except Exception:
        pass

    # 2. Se Google blocca l'IP del server cloud, usa MyMemoryTranslator (molto affidabile su cloud)
    try:
        traduttore_m = MyMemoryTranslator(source="en-GB", target="it-IT")
        return [
            traduttore_m.translate(t[:450]) if t.strip() else ""
            for t in lista_testi
        ]
    except Exception:
        return lista_testi  # Mantiene l'originale solo se entrambi falliscono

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

    titoli_en = [item.get("headline", "") for item in dati]
    riassunti_en = [item.get("summary", "")[:400] for item in dati]

    titoli_it = traduci_lista_testi(titoli_en)
    riassunti_it = traduci_lista_testi(riassunti_en)

    risultati = []
    for i, item in enumerate(dati):
        risultati.append({
            "asset_riferimento": categoria.upper(),
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": titoli_it[i] if i < len(titoli_it) else titoli_en[i],
            "riassunto": (
                riassunti_it[i] if i < len(riassunti_it) else riassunti_en[i]
            ),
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

    titoli_en = [item.get("headline", "") for item in dati]
    riassunti_en = [item.get("summary", "")[:400] for item in dati]

    titoli_it = traduci_lista_testi(titoli_en)
    riassunti_it = traduci_lista_testi(riassunti_en)

    risultati = []
    for i, item in enumerate(dati):
        risultati.append({
            "asset_riferimento": simbolo,
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": titoli_it[i] if i < len(titoli_it) else titoli_en[i],
            "riassunto": (
                riassunti_it[i] if i < len(riassunti_it) else riassunti_en[i]
            ),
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
