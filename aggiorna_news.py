from datetime import datetime, timedelta
import json
import os
from deep_translator import GoogleTranslator
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "META", "GOOGL"]

MAPPA_ASSET = {
    "BTC/USD (Bitcoin)": [
        "bitcoin",
        "btc",
        "crypto",
        "etf",
        "sec",
        "binance",
        "coinbase",
        "halving",
    ],
    "ETH/USD (Ethereum)": ["ethereum", "eth", "vitalik", "defi"],
    "SOL/USD (Solana)": ["solana", "sol"],
    "ORO (Gold)": ["gold", "oro", "bullion", "precious metals", "safe haven"],
    "EUR/USD & Tassi": [
        "fed",
        "powell",
        "bce",
        "lagarde",
        "inflation",
        "inflazione",
        "yields",
        "rendimenti",
        "rates",
        "tassi",
        "dollar",
        "euro",
    ],
    "S&P 500 (USA)": [
        "s&p",
        "wall street",
        "nasdaq",
        "dow",
        "us stocks",
        "economy",
        "recession",
        "gdp",
        "pil",
        "tariff",
        "dazi",
    ],
    "FTSE MIB (Italia)": [
        "italy",
        "italia",
        "ftse mib",
        "piazza affari",
        "eni",
        "intesa",
        "unicredit",
        "ferrari",
        "stellantis",
    ],
    "AAPL (Apple)": ["apple", "iphone", "mac", "tim cook", "ios"],
    "NVDA (Nvidia)": [
        "nvidia",
        "jensen huang",
        "gpu",
        "ai chip",
        "chip ai",
        "semiconductor",
    ],
    "MSFT (Microsoft)": [
        "microsoft",
        "azure",
        "openai",
        "satya nadella",
        "windows",
    ],
    "TSLA (Tesla)": [
        "tesla",
        "elon musk",
        "cybertruck",
        "ev",
        "electric vehicle",
    ],
    "AMZN (Amazon)": ["amazon", "aws", "bezos"],
    "META (Meta)": ["meta", "facebook", "instagram", "zuckerberg"],
    "GOOGL (Alphabet)": ["google", "alphabet", "gemini", "youtube"],
    "GM (General Motors)": ["general motors", "gm ", "barra", "reuss"],
    "PFE (Pfizer)": ["pfizer", "pharma", "vaccine", "fda"],
}

def individua_titoli_collegati(titolo, riassunto, asset_base):
    """Analizza il testo e restituisce i titoli/asset a cui la notizia fa riferimento."""
    testo_completo = f"{titolo} {riassunto}".lower()
    collegati = []

    if asset_base not in ["GENERAL", "CRYPTO"]:
        collegati.append(asset_base)

    for asset, parole_chiave in MAPPA_ASSET.items():
        if any(parola in testo_completo for parola in parole_chiave):
            if not any(asset.startswith(c) for c in collegati):
                collegati.append(asset)

    return ", ".join(collegati) if collegati else "Mercato Generale"

def ottieni_chiave_api():
    """Recupera la chiave da st.secrets o dalle variabili d'ambiente."""
    if "FINNHUB_API_KEY" in st.secrets:
        return st.secrets["FINNHUB_API_KEY"].strip()
    return os.environ.get("FINNHUB_API_KEY", "").strip()

def scarica_news_generali(categoria, api_key):
    """Scarica notizie macro/mercati ('general') o crypto ('crypto')."""
    dominio = "finnhub" + ".io"
    url = f"https://{dominio}/api/v1/news"
    parametri = {"category": categoria, "token": api_key}
    r = requests.get(url, params=parametri, timeout=5)
    r.raise_for_status()
    dati = r.json()[:10]

    risultati = []
    for item in dati:
        titolo_orig = item.get("headline", "")
        riassunto_orig = item.get("summary", "")
        risultati.append({
            "asset_riferimento": individua_titoli_collegati(
                titolo_orig, riassunto_orig, categoria.upper()
            ),
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": titolo_orig,
            "riassunto": riassunto_orig,
        })
    return risultati

def scarica_news_titolo(simbolo, api_key):
    """Scarica notizie specifiche di un singolo titolo degli ultimi 3 giorni."""
    oggi = datetime.now().strftime("%Y-%m-%d")
    tre_giorni_fa = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    dominio = "finnhub" + ".io"
    url = f"https://{dominio}/api/v1/company-news"
    parametri = {
        "symbol": simbolo,
        "from": tre_giorni_fa,
        "to": oggi,
        "token": api_key,
    }

    r = requests.get(url, params=parametri, timeout=5)
    r.raise_for_status()
    dati = r.json()[:3]

    risultati = []
    for item in dati:
        titolo_orig = item.get("headline", "")
        riassunto_orig = item.get("summary", "")
        risultati.append({
            "asset_riferimento": individua_titoli_collegati(
                titolo_orig, riassunto_orig, simbolo
            ),
            "data": datetime.fromtimestamp(item.get("datetime", 0)).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "fonte": item.get("source"),
            "titolo": titolo_orig,
            "riassunto": riassunto_orig,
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

            # Traduce a pacchetti di 10 titoli (max ~1500 caratteri: veloce e senza errori)
            traduttore = GoogleTranslator(source="en", target="it")
            for start in range(0, len(tutte_le_news), 10):
                fetta = tutte_le_news[start : start + 10]
                testo_unito = "\n".join(
                    n["titolo"].replace("\n", " ")[:150] for n in fetta
                )
                try:
                    tradotto = traduttore.translate(testo_unito)
                    if tradotto:
                        righe = tradotto.split("\n")
                        if len(righe) == len(fetta):
                            for idx, t in enumerate(righe):
                                if t.strip():
                                    tutte_le_news[start + idx]["titolo"] = (
                                        t.strip()
                                    )
                except Exception:
                    pass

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
