from datetime import datetime, timedelta
import json
import requests

# INCOLLA QUI LA TUA API KEY DI FINNHUB
API_KEY = "dcgk7fpr01qjuu3mc060dcgk7fpr01qjuu3mc06g"
FILE_OUTPUT = "news_mercati.json"

# Titoli principali da monitorare (puoi aggiungerne altri come "AMZN", "META", "GOOGL")
TITOLI_DA_MONITORARE = ["AAPL", "NVDA", "MSFT", "TSLA"]


def scarica_news_generali(categoria):
    """Scarica notizie macro/mercati ('general') o crypto ('crypto')."""
    url = f"https://finnhub.io{categoria}&token={API_KEY}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        dati = r.json()

        risultati = []
        for item in dati[:20]:  # Ultime 20 notizie per categoria
            risultati.append({
                "asset_riferimento": categoria.upper(),
                "data": datetime.fromtimestamp(
                    item.get("datetime", 0)
                ).strftime("%Y-%m-%d %H:%M"),
                "fonte": item.get("source"),
                "titolo": item.get("headline"),
                "riassunto": item.get("summary"),
            })
        return risultati
    except Exception as e:
        print(f"Errore download {categoria}: {e}")
        return []


def scarica_news_titolo(simbolo):
    """Scarica notizie specifiche di un singolo titolo degli ultimi 3 giorni."""
    oggi = datetime.now().strftime("%Y-%m-%d")
    tre_giorni_fa = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d")
    url = f"https://finnhub.io{simbolo}&from={tre_giorni_fa}&to={oggi}&token={API_KEY}"

    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        dati = r.json()

        risultati = []
        for item in dati[:8]:  # Ultime 8 notizie per singolo titolo
            risultati.append({
                "asset_riferimento": simbolo,
                "data": datetime.fromtimestamp(
                    item.get("datetime", 0)
                ).strftime("%Y-%m-%d %H:%M"),
                "fonte": item.get("source"),
                "titolo": item.get("headline"),
                "riassunto": item.get("summary"),
            })
        return risultati
    except Exception as e:
        print(f"Errore download titolo {simbolo}: {e}")
        return []


def genera_json():
    print("Raccolta notizie da Finnhub in corso...")
    tutte_le_news = []

    # 1. Scarica Macro/Indici/Forex e Crypto
    tutte_le_news.extend(scarica_news_generali("general"))
    tutte_le_news.extend(scarica_news_generali("crypto"))

    # 2. Scarica News specifiche per i singoli titoli
    for titolo in TITOLI_DA_MONITORARE:
        tutte_le_news.extend(scarica_news_titolo(titolo))

    # 3. Salva tutto nel file JSON
    contenitore = {
        "ultimo_aggiornamento": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "totale_notizie": len(tutte_le_news),
        "notizie": tutte_le_news,
    }

    with open(FILE_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(contenitore, f, ensure_ascii=False, indent=4)

    print(
        f"Completato! Salvate {contenitore['totale_notizie']} notizie in"
        f" '{FILE_OUTPUT}'."
    )


if __name__ == "__main__":
    genera_json()
