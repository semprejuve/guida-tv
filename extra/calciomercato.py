import concurrent.futures
import json
import os
import re
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
    ascii_fold,
    clean_desc,
    dedup_translated,
    enrich_missing_summaries,
    extract_rss_items,
    http_get,
    http_text,
    is_italia_news,
    load_transl_cache,
    looks_italian,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    strip_outlet_suffix,
    translate_text,
    write_json_atomic,
)

OUTPUT_FILE = "calciomercato.json"

MERCATO_KEEP_RE = re.compile(
    r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|prestit[oi]|rinnov[oi]|"
    r"ufficial[ei]|firma\w*|contratto|offerta|clausola|rescission\w*|svincolat[oa]|here\s+we\s+go|"
    r"affare\s+fatto|visite\s+mediche|done\s+deal|transfer|signing|scambio|prolunga\w*|mirino|interesse|contatti|pole)\b",
    re.I,
)
# Blocca spam, articoli di bilancio fine anno e clickbait senza sostanza
MERCATO_SKIP_RE = re.compile(
    r"(?:懂球帝|howl\.link|cittaceleste|👇👇|\bsulla\s+situazione\s+#|\b(?:espuls[oa]|espulsione|cartellino\s+rosso|"
    r"pagelle|cronaca\s+(?:della\s+)?partita|risultato\s+finale|highlights|formazioni\s+ufficiali|"
    r"probabili\s+formazioni|moviola|conferenza\s+stampa\s+post|infortunio\s+muscolare|instagram|facebook|"
    r"tiktok|reels?|iscriviti\s+al\s+canale|lancia\s+la\s+bomba|l['’]originale.*torna\s+su\s+sky|"
    r"calciomercato\s+live\s*:|tutte\s+le\s+notizie\s+di\s+giornata|we\s+have\s+to\s+mention|riepilogo\s+ft|ft\s+recap|"
    r"top\s+\d+\s+degli?\s+acquisti|storie\s+di\s+calciomercato|faces?\s+questions\s+over|affronta\s+domande|"
    r"drops?\s+(?:massive|dream|exciting)|teases?\s+potential|season-defining|che\s+definir[àa]\s+la\s+stagione|"
    r"new\s+summer\s+transfer\s+may\s+be\s+on|prepared\s+to\s+pay|pronti\s+a\s+pagare|"
    r"grande\s+giocatore|top\s+player|colpo\s+a\s+sorpresa|mister\s*x|nome\s+a\s+sorpresa|dream\s+\w+\s+transfer|"
    r"uno\s+da\s+tenere\s+d['’]occhio|one\s+to\s+watch|rumoured\s+.*transfer\s+target)\b)",
    re.I,
)
MERCATO_OFFICIAL_RE = re.compile(
    r"(?:\bhere\s+we\s+go\b|\bdone\s+deal\b|\baffare\s+fatto\b|\bcomunicato\s+ufficiale\b|\b[èe]\s+ufficiale\b|"
    r"\bufficiale\s*:|\bha\s+firmato\b|\bfirma\s+ufficiale\b|(?<!offerta\s)(?<!proposta\s)(?<!richiesta\s)(?<!bid\s)(?<!offer\s)\bufficiale\b)",
    re.I,
)
_SERIE_A_CLUBS_RE = re.compile(
    r"\b(?:serie\s*a|juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|"
    r"udinese|genoa|cagliari|verona|lecce|empoli|venezia|monza|sassuolo|pisa|cremonese)\b",
    re.I,
)
_SERIE_B_CLUBS_RE = re.compile(
    r"\b(?:serie\s*b(?:kt)?|palermo|sampdoria|spezia|modena|bari|brescia|cesena|"
    r"catanzaro|salernitana|frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol)\b",
    re.I,
)
_KNOWN_CLUBS_RE = re.compile(
    r"\b(napoli|juventus|juve|inter|milan|roma|lazio|atalanta|bologna|fiorentina|torino|como|parma|genoa|"
    r"cagliari|udinese|verona|lecce|pisa|sampdoria|mantova|monza|palermo|bari|modena|spezia|sassuolo|venezia|empoli|"
    r"arsenal|man\s*utd|manchester\s+united|man\s*city|manchester\s+city|liverpool|chelsea|tottenham|spurs|everton|"
    r"newcastle|sunderland|aston\s+villa|west\s+ham|brighton|real\s+madrid|barcellona|barcelona|atletico\s+madrid|"
    r"valencia|sevilla|psg|bayern|dortmund|benfica|porto|sporting|besiktas|galatasaray|fenerbahce|corinthians|flamengo)\b",
    re.I,
)

# Token mai validi come nome proprio di un calciatore nella verifica anti-clickbait
_NON_PLAYER_CAPS = {
    "fabrizio", "romano", "gianluca", "di", "marzio", "nicolò", "nicolo", "schira", "matteo", "moretto",
    "pedullà", "pedulla", "alfredo", "x", "twitter", "here", "we", "go", "done", "deal", "breaking", "exclusive",
    "esclusiva", "ufficiale", "calciomercato", "mercato", "transfer", "transfers", "news", "update", "report", "reports",
    "january", "gennaio", "summer", "estate", "winter", "inverno", "premier", "league", "serie", "laliga", "bundesliga",
    "ligue", "arsenal", "chelsea", "liverpool", "everton", "tottenham", "spurs", "real", "madrid", "barcelona", "barcellona",
    "valencia", "man", "utd", "united", "city", "bayern", "munich", "monaco", "psg", "newcastle", "sunderland",
    "juventus", "juve", "inter", "milan", "napoli", "roma", "lazio", "atalanta", "bologna", "fiorentina", "torino",
    "como", "parma", "genoa", "cagliari", "udinese", "verona", "lecce", "pisa", "sampdoria", "mantova", "monza",
    "palermo", "bari", "modena", "spezia", "sassuolo", "venezia", "empoli", "corinthians", "besiktas", "galatasaray",
    "italy", "italia", "spain", "england", "france", "germany", "brazil", "prepared", "pay", "pronti", "pagare",
    "confirms", "conferma", "reveals", "rivela", "insists", "insiste", "faces", "questions", "affronta", "domande",
    "new", "nuovo", "agreement", "accordo", "signing", "firmare", "firma", "loan", "prestito", "official", "ci", "siamo",
    "potrebbe", "esserci", "il", "la", "le", "lo", "gli", "un", "una", "per", "con", "su", "del", "della", "dei", "dopo",
    "the", "and", "for", "with", "from", "about", "after", "over", "fans", "club", "star", "target", "move", "plan",
    "serious", "january", "contract", "contratto", "offerta", "offer", "villa", "stuart", "natale", "christmas", "dream",
    "notizie", "aggiornamento", "tutto", "confermato", "punto", "sul", "mercoledì", "giovedì", "domani", "oggi",
}
_NOISY_INSIDER_TOKENS = {
    "fabrizio", "romano", "nicolo", "schira", "gianluca", "marzio", "nicoschira", "matteo", "moretto",
    "conferma", "aggiornamento", "rivela", "annuncia", "notizie", "trasferimento", "transfer", "news",
    "update", "esclusiva", "here", "go",
}


def _match_mercato_insider(url, source, title, desc):
    txt = f"{url} {source} {title} {desc}".lower()
    if "gianlucadimarzio.com" in (url or "").lower() or re.search(r"\b(?:gianluca\s+di\s+marzio|di\s+marzio)\b", txt):
        return "Gianluca Di Marzio"
    if "nicoloschira.com" in (url or "").lower() or re.search(r"\b(?:nicol[oò]\s+schira|nicoschira|\bschira\b)\b", txt):
        return "Nicolò Schira"
    if re.search(r"\b(?:matteo\s+moretto|mattemoretto|\bmoretto\b)\b", txt):
        return "Matteo Moretto"
    if re.search(r"\b(?:fabrizio\s+romano|here\s+we\s+go)\b", txt):
        return "Fabrizio Romano"
    return None


def _clean_mercato_title(t):
    s = re.sub(r"^[⁉️🇵🇱👀✍🏻📲🚨💣🔥\s]+", "", t or "").strip()
    s = re.sub(r"\s*(?:📲|✍🏻|:)?\s*@(?:NicoSchira|FabrizioRomano|MatteMoretto|DiMarzio).*$", "", s, flags=re.I).strip()
    s = re.sub(r"#([A-Za-zÀ-ÿ0-9_]+)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip(" -–—:•")


def _has_specific_player(title, desc=""):
    """Regola dura anti-clickbait: deve comparire almeno 1 cognome/nome proprio reale oltre a club e insider."""
    def _extract_names(txt):
        words = re.findall(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’-]{2,}\b", txt or "")
        return [w for w in words if ascii_fold(w) not in _NON_PLAYER_CAPS and w.lower() not in _NON_PLAYER_CAPS]

    if _extract_names(title):
        return True
    # Tollera nome solo nel riassunto se c'è "here we go" / "ufficiale" e riassunto vero
    if desc and len(desc) >= 40 and _extract_names(desc):
        return True
    return False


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
    }]
    if not words:
        return None
    return (club, words[0])


def _fetch_optional_x_posts(cutoff_dt):
    """Opzionale: legge i post diretti da X API v2 SOLO se il secret X_BEARER_TOKEN è configurato."""
    token = os.getenv("X_BEARER_TOKEN", "").strip()
    if not token:
        return []
    handles = [
        ("FabrizioRomano", "Fabrizio Romano"),
        ("DiMarzio", "Gianluca Di Marzio"),
        ("MatteMoretto", "Matteo Moretto"),
        ("NicoSchira", "Nicolò Schira"),
    ]
    out = []
    headers = {"Authorization": f"Bearer {token}"}
    for handle, display in handles:
        try:
            r_u = http_get(f"https://api.x.com/2/users/by/username/{handle}", headers=headers, timeout=8)
            if r_u is None or r_u.status_code != 200:
                continue
            uid = (r_u.json().get("data") or {}).get("id")
            if not uid:
                continue
            r_t = http_get(
                f"https://api.x.com/2/users/{uid}/tweets?max_results=10&exclude=retweets,replies&tweet.fields=created_at,text",
                headers=headers,
                timeout=8,
            )
            if r_t is None or r_t.status_code != 200:
                continue
            for tw in (r_t.json().get("data") or []):
                txt = re.sub(r"\s*https://t\.co/\w+\s*", " ", tw.get("text") or "").strip()
                dt = parse_pubdate(tw.get("created_at"))
                if not txt or dt is None or dt < cutoff_dt:
                    continue
                out.append({
                    "title": txt[:200],
                    "desc": txt,
                    "url": f"https://x.com/{handle}/status/{tw['id']}",
                    "pub": tw.get("created_at"),
                    "source": f"{display} (X)",
                    "_orig_src": display,
                    "_is_gn": False,
                    "_from_x": True,
                })
        except Exception:
            continue
    return out


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    cutoff_dt, future_limit = now - timedelta(days=7), now + timedelta(days=1)
    print("🔁 Aggiorno Calciomercato (Di Marzio, Schira, Romano, Moretto — anti-clickbait)...")
    sources = [
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False, True),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com (calciomercato OR ufficiale OR accordo OR prestito OR contratto OR rinnovo) -"LIVE:" when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Moretto", "https://news.google.com/rss/search?q=" + quote_plus('"Matteo Moretto" (calciomercato OR mercato OR accordo OR ufficiale OR prestito OR rinnovo OR fichaje OR transfer) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR trattativa OR prestito) -cittaceleste when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Fabrizio Romano EN", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" ("here we go" OR "done deal" OR exclusive OR agrees OR signs OR bid) -caughtoffside -footballtransfers -givemesport -empireofthekop -livescore when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True, False),
    ]
    raw_items = _fetch_optional_x_posts(cutoff_dt)
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(http_text, u, None, 12, imp): (src, is_gn) for src, u, is_gn, imp in sources}
    done, _ = concurrent.futures.wait(futs, timeout=28)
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
        if MERCATO_SKIP_RE.search(f"{raw_t} {url} {it.get('source', '')}"):
            continue
        title, _ = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        title = _clean_mercato_title(title)
        if len(title) < 18:
            continue
        insider = _match_mercato_insider(url, it.get("source", "") or it.get("_orig_src", ""), raw_t, desc)
        dt = parse_pubdate(it.get("pub"))
        if not insider or dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, insider, max_len=340)
        full_txt = f"{title} {desc_c}"
        if not MERCATO_KEEP_RE.search(full_txt):
            continue
        # BLOCCO ANTI-CLICKBAIT: scarta titoli vaghi senza nome esplicito del calciatore!
        if not _has_specific_player(title, desc_c):
            continue

        is_it = looks_italian(title, url=url, source=it.get("source", ""))
        is_official = bool(MERCATO_OFFICIAL_RE.search(full_txt) and not re.search(r"\bofferta\s+ufficiale\b|\bproposta\s+ufficiale\b|\brichiesta\s+ufficiale\b", full_txt, re.I))
        has_serie_a = bool(_SERIE_A_CLUBS_RE.search(full_txt))
        has_serie_b = bool(_SERIE_B_CLUBS_RE.search(full_txt))
        cat = "✅ Ufficiale" if is_official else ("🇮🇹 Serie A" if has_serie_a else ("🇮🇹 Serie B" if has_serie_b else "🌍 Estero & Altri"))
        is_it_flag = has_serie_a or has_serie_b or is_italia_news(title, strict=True)
        score = (80 if it.get("_from_x") else (65 if not it.get("_is_gn") else 0)) + (25 if len(desc_c) >= 60 else 0) + (20 if cat == "✅ Ufficiale" else 0) + (15 if is_it else 0)
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": f"{insider} (X)" if it.get("_from_x") else insider,
            "insider": insider, "categoria": cat, "italia": is_it_flag,
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_is_it_orig": is_it,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        translated.append(item)

    deduped = dedup_translated(translated, sim_thr=0.40, window_days=4, sig_fn=lambda x: _extract_topic_sig(x["titolo"]))
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in deduped[:35]]
    enrich_missing_summaries(results, max_fetch=26, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🔁 Salvate {len(results)} notizie Calciomercato pulite (zero clickbait) in {OUTPUT_FILE}")
