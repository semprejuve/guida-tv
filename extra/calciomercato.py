import concurrent.futures
import re
from collections import defaultdict
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
    ascii_fold,
    clean_desc,
    dedup_translated,
    detect_lang,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    load_transl_cache,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    should_translate,
    strip_outlet_suffix,
    translate_text,
    write_json_atomic,
)

OUTPUT_FILE = "calciomercato.json"

MERCATO_KEEP_RE = re.compile(
    r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|prestit[oi]|rinnov[oi]|"
    r"ufficial[ei]|firma\w*|contratto|offerta|clausola|rescission\w*|svincolat[oa]|here\s+we\s+go|"
    r"affare\s+fatto|visite\s+mediche|done\s+deal|scambio|prolunga\w*|mirino|interesse|contatti|propost[oa]|"
    r"diritto\s+di\s+riscatto|obbligo\s+di\s+riscatto|titolo\s+definitivo|milioni|m€|€|transfer|signing)\b",
    re.I,
)
MERCATO_CONCRETE_BONUS_RE = re.compile(
    r"(?:€|\bmilioni\b|\bm€\b|\bprestito\b|\bdiritto\s+di\s+riscatto\b|\bobbligo\b|\btitolo\s+definitivo\b|"
    r"\boffert[ao]\b|\bpropost[ao]\b|\bclausola\b|\brinnovo\b|\baccordo\b|\bufficiale\b|\bvisite\s+mediche\b|"
    r"\bcontatti\b|\bfirma\b|\bhere\s+we\s+go\b|\bdone\s+deal\b)",
    re.I,
)
MERCATO_SKIP_RE = re.compile(
    r"(?:懂球帝|howl\.link|cittaceleste|👇👇|\bsulla\s+situazione\s+#|\b(?:chi\s+[èe]\s+[A-Z]|"
    r"pura,\s*straordinaria\s+follia|il\s+mercato\s+[èe]\s+pura|espuls[oa]|espulsione|cartellino\s+rosso|"
    r"pagelle|cronaca\s+(?:della\s+)?partita|risultato\s+finale|highlights|formazioni\s+ufficiali|"
    r"probabili\s+formazioni|moviola|conferenza\s+stampa\s+post|infortunio\s+muscolare|instagram|facebook|"
    r"tiktok|reels?|iscriviti\s+al\s+canale|lancia\s+la\s+bomba|l['’]originale.*torna\s+su\s+sky|"
    r"calciomercato\s+live\s*:|tutte\s+le\s+notizie\s+di\s+giornata|top\s+\d+\s+degli?\s+acquisti|"
    r"storie\s+di\s+calciomercato|lancia\s+l['’]ultimatum|oroscopo|podcast|tabellone\s+mercato|"
    r"diretta\s+testuale|live\s+calciomercato|voto\s+al\s+mercato|fantacalcio|"
    r"partnership\s+commerciale|sponsor\b|official\s+.*?partner|canali\s+ufficiali|motivo\s+di\s+orgoglio|"
    r"formula\s*1|\bf1\b|motogp|ferrari|aston\s+martin|leclerc|verstappen|hamilton|antonelli|bagnaia|"
    r"infortunio\s+[a-z]+,\s*il\s+comunicato\s+ufficiale)\b)",
    re.I,
)
MERCATO_OFFICIAL_RE = re.compile(
    r"(?:\bcomunicato\s+ufficiale\b|\b[èe]\s+ufficiale\b|\bufficiale\s*:|\bha\s+firmato\b|"
    r"\bfirma\s+ufficiale\b|\bcontratto\s+depositato\b|\bannuncio\s+ufficiale\b|"
    r"(?<!offerta\s)(?<!proposta\s)(?<!richiesta\s)(?<!nota\s)\bufficiale\b)",
    re.I,
)
_NOT_YET_OFFICIAL_RE = re.compile(
    r"\b(?:offerta|proposta|richiesta|nota|contatti)\s+ufficial[ei]\b|\b(?:vicin[oa]|verso|attes[oa]|manca|arriva)\s+[^.]{0,25}\b(?:annuncio\s+)?ufficiale\b",
    re.I,
)
_SERIE_A_CLUBS_RE = re.compile(
    r"\b(?:serie\s*a|juve(?!\s+stabia)|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|"
    r"calcio\s+como|como\b|parma|udinese|genoa|cagliari|verona|lecce|empoli|venezia|monza|sassuolo|pisa|cremonese)\b",
    re.I,
)
_SERIE_B_CLUBS_RE = re.compile(
    r"\b(?:serie\s*b(?:kt)?|palermo|sampdoria|spezia|modena|bari|brescia|cesena|avellino|"
    r"catanzaro|salernitana|frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol)\b",
    re.I,
)
_KNOWN_CLUBS_RE = re.compile(
    r"\b(napoli|juventus|juve(?!\s+stabia)|inter|milan|roma|lazio|atalanta|bologna|fiorentina|torino|como|parma|genoa|"
    r"cagliari|udinese|verona|lecce|pisa|sampdoria|mantova|monza|palermo|bari|modena|spezia|sassuolo|venezia|empoli|"
    r"arsenal|man\s*utd|manchester\s+united|man\s*city|manchester\s+city|liverpool|chelsea|tottenham|spurs|everton|"
    r"newcastle|sunderland|aston\s+villa|west\s+ham|brighton|real\s+madrid|barcellona|barcelona|atletico\s+madrid|"
    r"valencia|sevilla|psg|bayern|dortmund|benfica|porto|sporting|besiktas|galatasaray|fenerbahce|corinthians|flamengo|palmeiras)\b",
    re.I,
)

_NON_PLAYER_CAPS = {
    "fabrizio", "romano", "gianluca", "di", "marzio", "nicolò", "nicolo", "schira", "matteo", "moretto",
    "alfredo", "pedullà", "pedulla", "tuttomercatoweb", "tmw", "gazzetta", "sport", "sky", "calciomercato",
    "corriere", "tuttosport", "sportmediaset", "mercato", "ufficiale", "esclusiva", "here", "we", "go",
    "serie", "juventus", "juve", "stabia", "inter", "milan", "napoli", "roma", "lazio", "atalanta", "bologna",
    "fiorentina", "torino", "como", "parma", "genoa", "cagliari", "udinese", "verona", "lecce", "pisa",
    "sampdoria", "mantova", "monza", "palermo", "bari", "modena", "spezia", "sassuolo", "venezia", "empoli",
    "avellino", "besiktas", "galatasaray", "fenerbahce", "newcastle", "arsenal", "chelsea", "liverpool",
    "everton", "tottenham", "real", "madrid", "barcellona", "valencia", "psg", "bayern", "palmeiras",
    "flamengo", "corinthians", "gennaio", "giugno", "estate", "inverno", "premier", "league", "laliga",
    "bundesliga", "ligue", "italia", "turchia", "brasile", "contratto", "offerta", "prestito", "rinnovo",
    "accordo", "cessione", "acquisto", "scambio", "trattativa", "talento", "attaccante", "centrocampista",
    "difensore", "portiere", "punta", "esterno", "tutto", "ultime", "punto", "rumors",
}
_NOISY_INSIDER_TOKENS = {
    "fabrizio", "romano", "nicolo", "schira", "gianluca", "marzio", "nicoschira", "matteo", "moretto",
    "alfredo", "pedulla", "tmw", "tuttomercatoweb", "gazzetta", "dello", "sport", "sky", "conferma",
    "aggiornamento", "rivela", "annuncia", "notizie", "esclusiva", "here", "go", "calciomercato", "mercato",
}

_TIER1_INSIDERS = (
    "Gianluca Di Marzio",
    "Fabrizio Romano",
    "Matteo Moretto",
    "Nicolò Schira",
    "Alfredo Pedullà",
    "Sky Sport Calciomercato",
)


def _match_mercato_source(url, source, title, desc):
    txt = f"{url} {source} {title} {desc}".lower()
    u = (url or "").lower()
    if "gianlucadimarzio.com" in u or re.search(r"\b(?:gianluca\s+di\s+marzio|di\s+marzio)\b", txt):
        return "Gianluca Di Marzio"
    if "nicoloschira.com" in u or re.search(r"\b(?:nicol[oò]\s+schira|nicoschira|\bschira\b)\b", txt):
        return "Nicolò Schira"
    if re.search(r"\b(?:matteo\s+moretto|mattemoretto|\bmoretto\b)\b", txt):
        return "Matteo Moretto"
    if re.search(r"\b(?:fabrizio\s+romano|here\s+we\s+go)\b", txt):
        return "Fabrizio Romano"
    if "alfredopedulla.com" in u or "pedull" in txt:
        return "Alfredo Pedullà"
    if "sport.sky.it" in u or "sky sport" in txt:
        return "Sky Sport Calciomercato"
    if "gazzetta.it" in u or "gazzetta dello sport" in txt:
        return "La Gazzetta dello Sport"
    if "tuttomercatoweb.com" in u or "tuttomercatoweb" in txt or "tmw" in source.lower():
        return "TuttoMercatoWeb"
    if "calciomercato.com" in u or "calciomercato.com" in txt:
        return "Calciomercato.com"
    if "corrieredellosport.it" in u or "corriere dello sport" in txt:
        return "Corriere dello Sport"
    if "sportmediaset" in u or "sportmediaset" in txt:
        return "SportMediaset"
    if "tuttosport.com" in u or "tuttosport" in txt:
        return "Tuttosport"
    return None


def _clean_mercato_title(t):
    s = re.sub(r"^[⁉️🇵🇱👀✍🏻📲🚨💣🔥💰\s]+", "", t or "").strip()
    s = re.sub(r"\s*(?:📲|✍🏻|:)?\s*@(?:NicoSchira|FabrizioRomano|MatteMoretto|DiMarzio).*$", "", s, flags=re.I).strip()
    s = re.sub(r"#([A-Za-zÀ-ÿ0-9_]+)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip(" -–—:•")


def _has_specific_player(title):
    words = re.findall(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{2,}\b", title or "")
    return any(ascii_fold(w) not in _NON_PLAYER_CAPS and w.lower() not in _NON_PLAYER_CAPS for w in words)


def _extract_topic_sig(title_it):
    low = ascii_fold(title_it)
    m_club = _KNOWN_CLUBS_RE.search(low)
    club = re.sub(r"\s+", "", m_club.group(1)).replace("juventus", "juve").replace("manchesterunited", "manutd").replace("manchestercity", "mancity").replace("spurs", "tottenham") if m_club else ""
    if not club:
        return None
    words = [w for w in re.findall(r"[a-z]{4,}", low) if w not in _NOISY_INSIDER_TOKENS and w != club and w not in {
        "serie", "accord", "accordo", "prestito", "contratto", "offerta", "visite", "mediche", "gennaio", "estate",
        "stagione", "futuro", "fatta", "definito", "dettagli", "burocratici", "pronto", "pronti", "possibilita",
        "scambio", "squadra", "calciatore", "attaccante", "centrocampista", "difensore", "mercato", "calciomercato",
        "ritorno", "trattativa", "trattative", "rinnovo", "prolungare", "contatti", "interesse", "cercare", "trovare",
        "milioni", "diritto", "riscatto", "obbligo", "titolo", "definitivo", "proposto", "proposta", "cessione", "stabia",
    }]
    if not words:
        return None
    return (club, words[0])


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    cutoff_dt, future_limit = now - timedelta(days=7), now + timedelta(days=1)
    print("🔁 Aggiorno Calciomercato (Romano, Moretto, Pedullà, Di Marzio, Schira garantiti + TMW/CdS/SportMediaset puliti)...")
    sources = [
        ("Alfredo Pedullà", "https://www.alfredopedulla.com/feed/", False, True),
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False, True),
        ("Sky Sport Calciomercato", "https://sport.sky.it/rss/sport_calciomercato.xml", False, True),
        ("La Gazzetta dello Sport", "https://www.gazzetta.it/rss/calciomercato.xml", False, True),
        ("TuttoMercatoWeb", "https://www.tuttomercatoweb.com/rss/", False, False),
        ("Corriere dello Sport", "https://www.corrieredellosport.it/rss/", False, False),
        ("SportMediaset", "https://www.sportmediaset.mediaset.it/rss", False, False),
        ("Tuttosport • Serie B", "https://www.tuttosport.com/rss/calcio/serie-b", False, False),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR prestito OR offerta OR milioni OR rinnovo) -cittaceleste when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Moretto", "https://news.google.com/rss/search?q=" + quote_plus('"Matteo Moretto" (calciomercato OR mercato OR accordo OR ufficiale OR prestito OR rinnovo OR offerta OR milioni) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Pedullà", "https://news.google.com/rss/search?q=" + quote_plus('(site:alfredopedulla.com OR "Alfredo Pedullà") (calciomercato OR accordo OR ufficiale OR prestito OR offerta OR milioni OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo OR milioni) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com (milioni OR prestito OR offerta OR accordo OR contratto OR rinnovo OR ufficiale) -"chi è" -"LIVE:" when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Calciomercato.com", "https://news.google.com/rss/search?q=" + quote_plus('site:calciomercato.com (ufficiale OR accordo OR prestito OR offerta OR milioni OR rinnovo OR cessione OR firma) when:6d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 12, imp): (src, is_gn) for src, u, is_gn, imp in sources}
    done, _ = concurrent.futures.wait(futs, timeout=36)
    for fut in done:
        src, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_orig_src"], it["_is_gn"] = src, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url or re.search(r"(?:instagram\.com|facebook\.com|tiktok\.com)/", url, re.I):
            continue
        if re.search(r"/(?:formula1|motogp|attualit)/", url, re.I):
            continue
        if MERCATO_SKIP_RE.search(f"{raw_t} {desc} {url} {it.get('source', '')}"):
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        title = _clean_mercato_title(title)
        if len(title) < 18:
            continue
        src_lbl = _match_mercato_source(url, it.get("source", "") or it.get("_orig_src", ""), raw_t, desc)
        dt = parse_pubdate(it.get("pub"))
        if not src_lbl or dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, tail or it.get("source", "") or src_lbl, max_len=340)
        full_txt = f"{title} {desc_c}"
        if not MERCATO_KEEP_RE.search(full_txt):
            continue
        if not _has_specific_player(title):
            continue

        lang = detect_lang(title, url=url, source=src_lbl)
        is_official = bool(MERCATO_OFFICIAL_RE.search(title) and not _NOT_YET_OFFICIAL_RE.search(title))
        has_serie_b = bool(_SERIE_B_CLUBS_RE.search(full_txt))
        has_serie_a = bool(_SERIE_A_CLUBS_RE.search(full_txt))
        cat = "✅ Ufficiale" if is_official else ("🇮🇹 Serie A" if has_serie_a else ("🇮🇹 Serie B" if has_serie_b else "🌍 Estero & Altri"))
        is_it_flag = has_serie_a or has_serie_b or is_italia_news(title, strict=True)
        tier_pts = 75 if src_lbl in _TIER1_INSIDERS else 0
        direct_pts = 35 if not it.get("_is_gn") else 0
        score = (
            tier_pts
            + direct_pts
            + (28 if MERCATO_CONCRETE_BONUS_RE.search(full_txt) else 0)
            + (22 if len(desc_c) >= 60 else 0)
            + (20 if cat == "✅ Ufficiale" else 0)
            + (8 if lang == "it" else 0)
        )
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": src_lbl, "insider": src_lbl, "categoria": cat, "italia": is_it_flag,
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "lingua": "IT" if lang == "it" else ("EN" if lang == "en" else "Tradotta IT"),
            "_score": score, "_is_it_orig": (lang == "it"), "_lang": lang,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        if not item.get("_is_it_orig"):
            orig_t = item["titolo"]
            tr_t = translate_text(orig_t, transl_cache, url=item["url"], source=item["fonte"])
            if tr_t != orig_t:
                item["titolo_orig"] = orig_t
                item["titolo"] = tr_t
                item["lingua"] = "Tradotta IT"
            else:
                item["lingua"] = "EN" if item["_lang"] == "en" else "IT"
        if item["riassunto"] and should_translate(item["riassunto"], url=item["url"], source=item["fonte"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache, url=item["url"], source=item["fonte"])
        translated.append(item)

    deduped = dedup_translated(translated, sim_thr=0.40, window_days=4, sig_fn=lambda x: _extract_topic_sig(x["titolo"]))

    picked, seen_picked, src_counts = [], set(), defaultdict(int)
    for insider in _TIER1_INSIDERS:
        tier_items = [it for it in deduped if it["fonte"] == insider]
        for it in tier_items[:8]:
            if it["url"] not in seen_picked:
                seen_picked.add(it["url"])
                picked.append(it)
                src_counts[it["fonte"]] += 1

    for it in deduped:
        if len(picked) >= 60:
            break
        if it["url"] in seen_picked:
            continue
        max_s = 10 if it["fonte"] in _TIER1_INSIDERS else 7
        if src_counts[it["fonte"]] >= max_s:
            continue
        seen_picked.add(it["url"])
        src_counts[it["fonte"]] += 1
        picked.append(it)

    picked.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in picked]
    enrich_missing_summaries(results, max_fetch=38, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🔁 Salvate {len(results)} notizie Calciomercato in {OUTPUT_FILE}")
