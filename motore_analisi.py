from datetime import datetime
import json
import pandas as pd
import requests

PAROLE_POSITIVE = [
    "gains",
    "surge",
    "rally",
    "soars",
    "bull",
    "growth",
    "profit",
    "beat",
    "approval",
    "cut rates",
    "ease",
    "guadagna",
    "rialzo",
    "crescita",
    "utile",
    "approvato",
    "taglio",
    "calo dei rendimenti",
    "promuove",
]

PAROLE_NEGATIVE = [
    "falls",
    "drop",
    "plunge",
    "bear",
    "loss",
    "hit",
    "inflation",
    "recession",
    "tariff",
    "fear",
    "crash",
    "calo",
    "perdita",
    "crollo",
    "inflazione",
    "recessione",
    "dazi",
    "paura",
    "ribasso",
    "modeste",
]

MAPPA_RICERCA = {
    "Bitcoin (BTC/USD)": ["btc", "bitcoin", "crypto", "sec", "etf"],
    "Ethereum (ETH/USD)": ["eth", "ethereum", "crypto", "defi"],
    "Solana (SOL/USD)": ["sol", "solana", "crypto"],
    "S&P 500 (USA)": [
        "s&p",
        "wall street",
        "nasdaq",
        "usa",
        "fed",
        "inflation",
        "inflazione",
        "yields",
        "rendimenti",
    ],
    "FTSE MIB (Italia)": [
        "ftse mib",
        "italia",
        "italy",
        "bce",
        "lagarde",
        "eni",
        "intesa",
        "unicredit",
    ],
    "Cambio EUR/USD": [
        "eur/usd",
        "euro",
        "dollar",
        "fed",
        "bce",
        "tassi",
        "rates",
        "yields",
        "rendimenti",
    ],
    "Oro (Gold Futures)": [
        "oro",
        "gold",
        "yields",
        "rendimenti",
        "inflation",
        "inflazione",
    ],
}

def traduci_driver_veloce(lista_frasi):
    """Traduce in blocco solo le 7 Notizie Driver della tabella in 1 secondo."""
    if not lista_frasi:
        return []
    try:
        blocco = " ||| ".join(f.replace("\n", " ") for f in lista_frasi)
        url = "https://" + "https://googleapis.com"
        parametri = {
            "client": "gtx",
            "sl": "en",
            "tl": "it",
            "dt": "t",
            "q": blocco[:3000],
        }
        r = requests.get(url, params=parametri, timeout=3)
        if r.status_code == 200:
            dati = r.json()
            testo_tradotto = "".join(pezzo[0] for pezzo in dati[0] if pezzo[0])
            risultati = [p.strip() for p in testo_tradotto.split(" ||| ")]
            if len(risultati) == len(lista_frasi):
                return risultati
    except Exception:
        pass
    return lista_frasi

def genera_merge_completo(df_segnali, dati_news):
    """Fonde i segnali tecnici di Streamlit con il sentiment delle notizie in tempo reale."""
    if df_segnali.empty:
        return pd.DataFrame()

    notizie = dati_news.get("notizie", [])
    righe_merge = []
    driver_grezzi = []

    for _, row in df_segnali.iterrows():
        asset = row["Asset"]
        segnale_tecnico = row["Segnale Settimanale"]
        rsi = row["RSI (14g)"]

        chiavi = MAPPA_RICERCA.get(asset, [asset.lower()])
        score_news = 0
        news_collegate = 0
        ultima_news = "Nessuna notizia specifica recente"

        for n in notizie:
            testo = (
                f"{n.get('asset_riferimento', '')} {n.get('titolo', '')}"
                f" {n.get('riassunto', '')}"
            ).lower()
            if any(k in testo for k in chiavi):
                news_collegate += 1
                if news_collegate == 1:
                    ultima_news = n.get("titolo", "")

                pos = sum(1 for p in PAROLE_POSITIVE if p in testo)
                neg = sum(1 for p in PAROLE_NEGATIVE if p in testo)
                if pos > neg:
                    score_news += 1
                elif neg > pos:
                    score_news -= 1

        score_news = max(-2, min(2, score_news))
        driver_grezzi.append(ultima_news)

        is_tech_buy = (
            "ACQUISTO" in segnale_tecnico
            or "ACCUMULO" in segnale_tecnico
            or (rsi is not None and rsi < 30)
        )
        is_tech_sell = (
            "VENDITA" in segnale_tecnico or "ALLEGGERIRE" in segnale_tecnico
        )

        if is_tech_buy and score_news > 0:
            riferimento_merge = "🟢 FORTE LONG (Tecnico + News Allineati)"
        elif is_tech_buy and score_news < 0:
            riferimento_merge = "⚠️ CAUTELA (Tecnico Rialzista ma News Negative)"
        elif is_tech_sell and score_news < 0:
            riferimento_merge = "🔴 FORTE SHORT / SELL (Debolezza Confermata)"
        elif is_tech_sell and score_news > 0:
            riferimento_merge = "🟡 POSSIBILE RIMBALZO NEWS (Trend Debole)"
        elif score_news >= 2:
            riferimento_merge = "🟢 SPINTA DA NEWS POSITIVE"
        elif score_news <= -2:
            riferimento_merge = "🟠 PRESSIONE DA NEWS NEGATIVE"
        else:
            riferimento_merge = "⚪ NEUTRALE / ATTENDI CONFLUENZA"

        righe_merge.append({
            "Asset": asset,
            "Prezzo": row["Prezzo Attuale"],
            "RSI": rsi,
            "Segnale Streamlit": segnale_tecnico,
            "Sentiment News": f"{score_news:+d} ({news_collegate} news)",
            "🎯 Riferimento Merge (5m)": riferimento_merge,
            "Notizia Driver": ultima_news,
        })

    # Traduce in blocco SOLO le 7 Notizie Driver della tabella
    driver_tradotti = traduci_driver_veloce(driver_grezzi)
    for i, testo_it in enumerate(driver_tradotti):
        righe_merge[i]["Notizia Driver"] = (
            testo_it[:75] + "..." if len(testo_it) > 75 else testo_it
        )

    return pd.DataFrame(righe_merge)


# Dizionario dei pattern di movimento forte (Inglese + Italiano)
PATTERN_RADAR = {
    "🚀 BREAKOUT / RALLY (Forte Rialzo)": [
        "breakout", "rally", "surge", "soars", "all-time high", "ath", "skyrockets",
        "bull run", "rottura", "volano", "volata", "esplode", "massimi storici", "corsa"
    ],
    "⚡ SHORT SQUEEZE (Rialzo Esplosivo da Coperture)": [
        "short squeeze", "squeeze", "short interest", "ricoperture", "compressione"
    ],
    "💣 SELL-OFF / CRASH (Forte Ribasso)": [
        "sell-off", "selloff", "crash", "plunge", "tumbles", "capitulation", "collapse",
        "crollo", "crolla", "ondata di vendite", "panico", "capitolazione", "picchiata"
    ],
    "🔥 CATALYST IMMINENTE (Evento Chiave)": [
        "earnings", "trimestrale", "fed", "bce", "fda", "approval", "approvazione",
        "sec", "etf", "merger", "acquisizione", "guidance", "tassi", "inflazione", "powell", "lagarde"
    ]
}

def genera_radar_eventi(dati_news):
    """Scansiona le notizie in tempo reale e raggruppa i titoli per tipologia di movimento forte."""
    notizie = dati_news.get("notizie", [])
    radar = {categoria: [] for categoria in PATTERN_RADAR.keys()}

    for n in notizie:
        testo = f"{n.get('titolo', '')} {n.get('riassunto', '')}".lower()
        asset = n.get("asset_riferimento", "Mercato Generale")
        titolo = n.get("titolo", "")

        for categoria, parole_chiave in PATTERN_RADAR.items():
            if any(p in testo for p in parole_chiave):
                # Evita di inserire due volte lo stesso titolo nella stessa categoria
                voce = f"**[{asset}]** {titolo}"
                if voce not in radar[categoria]:
                    radar[categoria].append(voce)

    return radar

