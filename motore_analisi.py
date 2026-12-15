from datetime import datetime
import json

PAROLE_POSITIVE = [
    "gains", "surge", "rally", "soars", "bull", "growth", "profit", "beat",
    "approval", "cut rates", "ease", "guadagna", "rialzo", "crescita",
    "utile", "approvato", "taglio", "calo dei rendimenti", "promuove"
]

PAROLE_NEGATIVE = [
    "falls", "drop", "plunge", "bear", "loss", "hit", "inflation", "recession",
    "tariff", "fear", "crash", "calo", "perdita", "crollo", "inflazione",
    "recessione", "dazi", "paura", "ribasso", "modeste"
]

def calcola_sentiment_asset(nome_asset, lista_notizie):
    """Filtra le news dell'asset e calcola un punteggio sentiment da -2 a +2."""
    punteggio = 0
    news_trovate = 0
    titolo_chiave = ""

    # Estrae la parola chiave principale (es. "BTC", "ORO", "S&P", "FTSE", "EUR")
    chiave_ricerca = nome_asset.split("/")[0].split(" ")[0].lower()

    for n in lista_notizie:
        asset_ref = n.get("asset_riferimento", "").lower()
        testo = f"{n.get('titolo', '')} {n.get('riassunto', '')}".lower()

        if chiave_ricerca in asset_ref or chiave_ricerca in testo:
            news_trovate += 1
            if not titolo_chiave:
                titolo_chiave = n.get("titolo", "")

            pos = sum(1 for p in PAROLE_POSITIVE if p in testo)
            neg = sum(1 for p in PAROLE_NEGATIVE if p in testo)
            if pos > neg:
                punteggio += 1
            elif neg > pos:
                punteggio -= 1

    # Limita il punteggio tra -2 e +2
    punteggio_finale = max(-2, min(2, punteggio))
    return punteggio_finale, news_trovate, titolo_chiave

def genera_analisi_merge(dati_tecnici_streamlit, file_news="news_mercati.json"):
    """
    Fonde i dati tecnici di Streamlit con il JSON delle news.
    dati_tecnici_streamlit deve essere una lista di dizionari:
    [{'asset': 'BTC/USD', 'prezzo': 45752, 'sma20': 48000, 'rsi': 25.5}, ...]
    """
    try:
        with open(file_news, "r", encoding="utf-8") as f:
            dati_news = json.load(f)
        notizie = dati_news.get("notizie", [])
    except Exception:
        notizie = []

    risultati_merge = []

    for item in dati_tecnici_streamlit:
        asset = item["asset"]
        rsi = item["rsi"]
        prezzo = item["prezzo"]
        sma20 = item["sma20"]

        # 1. Calcolo Punteggio Tecnico (-3 a +3)
        score_tecnico = 0
        if rsi < 30:
            score_tecnico += 2
        elif rsi > 70:
            score_tecnico -= 2
        elif rsi < 42:
            score_tecnico -= 1

        score_tecnico += 1 if prezzo > sma20 else -1

        # 2. Calcolo Punteggio News (-2 a +2)
        score_news, num_news, ultima_news = calcola_sentiment_asset(asset, notizie)

        # 3. Merge Totale e Verdetto Operativo
        totale = score_tecnico + score_news

        if score_tecnico > 0 and score_news < 0:
            verdetto = "⚠️ DIVERGENZA (Tecnico OK ma News negative)"
        elif score_tecnico < 0 and score_news > 0:
            verdetto = "⚠️ RIMBALZO NEWS (Trend debole ma News positive)"
        elif totale >= 2:
            verdetto = "🟢 FORTE LONG / CONFLUENZA RIALZISTA"
        elif totale <= -2:
            verdetto = "🔴 FORTE SELL / ALLEGGERIRE"
        else:
            verdetto = "⚪ NEUTRALE / ATTENDERE"

        risultati_merge.append({
            "Asset": asset,
            "RSI": round(rsi, 1),
            "Score Tecnico": f"{score_tecnico:+d}",
            "Score News": f"{score_news:+d} ({num_news} news)",
            "Riferimento Merge": verdetto,
            "Driver Principale": ultima_news[:65] + "..." if ultima_news else "Nessuna news specifica"
        })

    return {
        "ora_analisi": datetime.now().strftime("%H:%M:%S"),
        "tabella": risultati_merge
    }

