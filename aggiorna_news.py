from datetime import datetime, timedelta
import json
import os
from urllib.parse import urljoin
import xml.etree.ElementTree as ET
import requests
import streamlit as st

FILE_OUTPUT = "news_mercati.json"
TITOLI_DA_MONITORARE = [
    "AAPL",
    "NVDA",
    "MSFT",
    "TSLA",
    "AMZN",
    "META",
    "GOOGL",
    "GE",
]

# Costruzione sicura degli URL tramite urljoin
BASE_ANSA = "https://" + "www.ansa.it"
BASE_INVESTING = "https://" + "https://investing.com"
BASE_COINTELEGRAPH = "https://" + "https://cointelegraph.com"
BASE_GNEWS = "https://" + "https://google.com"
BASE_FINNHUB = "https://" + "finnhub.io"

FONTI_RSS_ITALIA = {
    "ANSA Economia (IT)": urljoin(
        BASE_ANSA, "/sito/notizie/economia/economia_rss.xml"
    ),
    "Investing.com (IT)": urljoin(BASE_INVESTING, "/rss/news.rss"),
    "Cointelegraph (IT)": urljoin(BASE_COINTELEGRAPH, "/rss"),
    "Aerospazio Avio & GE (IT)": urljoin(
        BASE_GNEWS,
        "/rss/search?q=Avio+spa+OR+%22GE+Aerospace%22&hl=it&gl=IT&ceid=IT:it",
    ),
}

MAPPA_ASSET = {
    "BTC/USD (Bitcoin)": [
        "bitcoin",
        "btc",
        "crypto",
        "cripto",
        "etf",
        "sec",
        "binance",
        "coinbase",
        "halving",
    ],
    "ETH/USD (Ethereum)": ["ethereum", "eth", "vitalik", "defi"],
    "SOL/USD (Solana)": ["solana", "sol"],
    "ORO (Gold)": [
        "gold",
        "oro",
        "bullion",
        "precious metals",
        "safe haven",
        "bene rifugio",
    ],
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
        "dollaro",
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
        "recessione",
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
        "milano",
        "borsa italiana",
    ],
    "GE (GE Aerospace)": [
        "ge aerospace",
        "general electric",
        "larry culp",
        "motori aerei",
        "jet engine",
        "leap",
        "cfm",
    ],
    "AVIO.MI (Avio S.p.A.)": [
        "avio",
        "vega",
        "vega c",
        "ariane",
        "colleferro",
        "lanciatori",
        "propulsione spaziale",
        "esa",
    ],
    "ENI.MI (Eni)": ["eni", "descalzi", "petrolio", "gas naturale"],
    "ISP.MI (Intesa Sanpaolo)": ["intesa sanpaolo", "intesa", "messina"],
    "UCG.MI (UniCredit)": ["unicredit", "orcel"],
    "RACE.MI (Ferrari)": ["ferrari", "vigna", "maranello"],
    "STLAM.MI (Stellantis)": ["stellantis", "elkann", "filosa", "fiat", "jeep"],
    "LDO.MI (Leonardo)": ["leonardo", "cingolani", "difesa", "aerospazio"],
    "ENEL.MI (Enel)": ["enel", "cattaneo", "rinnovabili"],
    "ASML.AS (ASML - Olanda)": ["asml", "litografia", "semiconduttori europa"],
    "SAP.DE (SAP - Germania)": ["sap ", "software aziendale"],
    "MC.PA (LVMH - Francia)": ["lvmh", "arnault", "lusso", "louis vuitton"],
    "AAPL (Apple)": ["apple", "iphone", "mac", "tim cook", "ios"],
    "NVDA (Nvidia)": [
        "nvidia",
        "jensen huang",
        "gpu",
        "ai chip",
        "chip ai",
        "semiconductor",
        "intelligenza artificiale",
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
        "auto elettriche",
    ],
    "AMZN (Amazon)": ["amazon", "aws", "bezos"],
    "META (Meta)": ["meta", "facebook", "instagram", "zuckerberg"],
    "GOOGL (Alphabet)": ["google", "alphabet", "gemini", "youtube"],
}
def valuta_chiusura_posizione(posizione, prezzo_attuale, segnale_tecnico, sentiment_news):
    """
    posizione: dict (es. {'asset': 'BTC', 'tipo': 'LONG', 'prezzo_apertura': 65000, 'qty': 0.1})
    segnale_tecnico: str ('RIALZO', 'RIBASSO', 'NEUTRO')
    sentiment_news: float (da -1.0 a +1.0, calcolato da aggiorna_news.py)
    """
    tipo = posizione['tipo']
    prezzo_ingresso = posizione['prezzo_apertura']
    
    # Calcolo variazione percentuale attuale
    variazione_pct = ((prezzo_attuale - prezzo_ingresso) / prezzo_ingresso) * 100
    if tipo == 'SHORT':
        variazione_pct = -variazione_pct

    # 1. Protezione rigida (Stop Loss / Take Profit)
    if variazione_pct <= -3.0:
        return True, f"Stop Loss raggiunto ({variazione_pct:.2f}%)"
    if variazione_pct >= 6.0:
        return True, f"Take Profit raggiunto ({variazione_pct:.2f}%)"

    # 2. Chiusura intelligente su inversione prevista (Tecnica + News)
    if tipo == 'LONG':
        # Chiudi se i grafici virano al ribasso E le news sono negative (o fortemente negative da sole)
        if (segnale_tecnico == 'RIBASSO' and sentiment_news < -0.1) or sentiment_news <= -0.5:
            return True, "Inversione ribassista prevista da analisi e news"
            
    elif tipo == 'SHORT':
        # Chiudi se i grafici virano al rialzo E le news sono positive
        if (segnale_tecnico == 'RIALZO' and sentiment_news > 0.1) or sentiment_news >= 0.5:
            return True, "Inversione rialzista prevista da analisi e news"

    return False, "Mantieni"


def individua_titoli_collegati(titolo, riassunto, asset_base):
    testo_completo = f"{titolo} {riassunto}".lower()
    collegati = []

    if asset_base not in ["GENERAL", "CRYPTO"] and not asset_base.endswith(
        "(IT)"
    ):
        collegati.append(asset_base)

    for asset, parole_chiave in MAPPA_ASSET.items():
        if any(parola in testo_completo for parola in parole_chiave):
            if not any(asset.startswith(c) for c in collegati):
                collegati.append(asset)

    return ", ".join(collegati) if collegati else "Mercato Generale"


def ottieni_chiave_api():
    if "FINNHUB_API_KEY" in st.secrets:
        return st.secrets["FINNHUB_API_KEY"].strip()
    return os.environ.get("FINNHUB_API_KEY", "").strip()


def scarica_news_generali(categoria, api_key):
    url = urljoin(BASE_FINNHUB, "/api/v1/news")
    parametri = {"category": categoria, "token": api_key}
    r = requests.get(url, params=parametri, timeout=6)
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
    oggi = datetime.now().strftime("%Y-%m-%d")
    tre_giorni_fa = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    url = urljoin(BASE_FINNHUB, "/api/v1/company-news")
    parametri = {
        "symbol": simbolo,
        "from": tre_giorni_fa,
        "to": oggi,
        "token": api_key,
    }

    r = requests.get(url, params=parametri, timeout=6)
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


def scarica_rss_italiani():
    notizie_it = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    for nome_fonte, url in FONTI_RSS_ITALIA.items():
        try:
            r = requests.get(url, headers=headers, timeout=6)
            if r.status_code == 200:
                radice = ET.fromstring(r.content)
                for item in radice.findall(".//item")[:10]:
                    titolo = item.findtext("title", "").strip()
                    riassunto = item.findtext("description", "").strip()
                    data_pub = item.findtext("pubDate", "")[:22]
                    if titolo:
                        notizie_it.append({
                            "asset_riferimento": individua_titoli_collegati(
                                titolo, riassunto, nome_fonte
                            ),
                            "data": data_pub,
                            "fonte": nome_fonte,
                            "titolo": titolo,
                            "riassunto": riassunto[:300],
                        })
        except Exception:
            pass
    return notizie_it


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

    tutte_le_news.extend(scarica_rss_italiani())

    contenitore = {
        "ultimo_aggiornamento": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "totale_notizie": len(tutte_le_news),
        "errore": errore_rilevato,
        "notizie": tutte_le_news,
    }

    with open(FILE_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(contenitore, f, ensure_ascii=False, indent=4)
