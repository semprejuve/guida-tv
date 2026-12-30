import concurrent.futures
import re
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
    ascii_fold,
    clean_desc,
    dedup_translated,
    enrich_missing_summaries,
    extract_rss_items,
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
    r"affare\s+fatto|visite\s+mediche|done\s+deal|transfer|signing|scambio|prolunga\w*)\b",
    re.I,
)
MERCATO_SKIP_RE = re.compile(
    r"(?:懂球帝|howl\.link|cittaceleste|👇👇|\bsulla\s+situazione\s+#|\b(?:espuls[oa]|espulsione|cartellino\s+rosso|"
    r"pagelle|cronaca\s+(?:della\s+)?partita|risultato\s+finale|highlights|formazioni\s+ufficiali|"
    r"probabili\s+formazioni|moviola|conferenza\s+stampa\s+post|infortunio\s+muscolare|instagram|facebook|"
    r"tiktok|reels?|iscriviti\s+al\s+canale|lancia\s+la\s+bomba|l['’]originale.*torna\s+su\s+sky|"
    r"calciomercato\s+live\s*:|tutte\s+le\s+notizie\s+di\s+giornata|we\s+have\s+to\s+mention|riepilogo\s+ft|ft\s+recap)\b)",
    re.I,
)
MERCATO_OFFICIAL_RE = re.compile(
    r"(?:\bhere\s+we\s+go\b|\bdone\s+deal\b|\baffare\s+fatto\b|\bcomunicato\s+ufficiale\b|\b[èe]\s+ufficiale\b|"
    r"\bufficiale\s*:|\bha\s+firmato\b|\bfirma\s+ufficiale\b|(?<!offerta\s)(?<!proposta\s)(?<!richiesta\s)(?<!bid\s)(?<!offer\s)\bufficiale\b)",
    re.I,
)
_SERIE_B_CLUBS_RE = re.compile(
    r"\b(?:serie\s*b(?:kt)?|palermo|sampdoria|sassuolo|pisa|spezia|cremonese|modena|bari|brescia|cesena|"
    r"catanzaro|salernitana|frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza)\b",
    re.I,
)
_NOISY_INSIDER_TOKENS = {
    "fabrizio", "romano", "nicolo", "schira", "gianluca", "marzio", "nicoschira", "conferma", "aggiornamento",
    "rivela", "annuncia", "notizie", "trasferimento", "transfer", "news", "update", "esclusiva", "here", "go",
}
_KNOWN_CLUBS_RE = re.compile(
    r"\b(napoli|juventus|juve|inter|milan|roma|lazio|atalanta|bologna|fiorentina|torino|como|parma|genoa|"
    r"cagliari|udinese|verona|lecce|pisa|sampdoria|mantova|arsenal|man\s*utd|manchester\s+united|liverpool|"
    r"chelsea|tottenham|everton|real\s+madrid|barcellona|valencia|newcastle|corinthians)\b",
    re.I,
)


def _match_mercato_insider(url, source, title, desc):
    txt = f"{url} {source} {title} {desc}".lower()
    if "gianlucadimarzio.com" in (url or "").lower() or re.search(r"\b(?:gianluca\s+di\s+marzio|di\s+marzio)\b", txt):
        return "Gianluca Di Marzio"
    if "nicoloschira.com" in (url or "").lower() or re.search(r"\b(?:nicol[oò]\s+schira|nicoschira|\bschira\b)\b", txt):
        return "Nicolò Schira"
    if re.search(r"\b(?:fabrizio\s+romano|here\s+we\s+go)\b", txt):
        return "Fabrizio Romano"
    return None


def _clean_mercato_title(t):
    s = re.sub(r"^[⁉️🇵🇱👀✍🏻📲🚨💣🔥\s]+", "", t or "").strip()
    s = re.sub(r"\s*(?:📲|✍🏻|:)?\s*@NicoSchira.*$", "", s, flags=re.I).strip()
    s = re.sub(r"#([A-Za-zÀ-ÿ0-9_]+)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip(" -–—:•")


def _extract_topic_sig(title_it):
    low = ascii_fold(title_it)
    m_club = _KNOWN_CLUBS_RE.search(low)
    club = re.sub(r"\s+", "", m_club.group(1)).replace("juventus", "juve").replace("manchesterunited", "manutd") if m_club else ""
    if not club:
        return None
    words = [w for w in re.findall(r"[a-z]{4,}", low) if w not in _NOISY_INSIDER_TOKENS and w != club and w not in {
        "serie", "accord", "accordo", "prestito", "contratto", "offerta", "visite", "mediche", "gennaio", "estate",
        "stagione", "futuro", "fatta", "definito", "dettagli", "burocratici", "pronto", "pronti", "possibilita",
        "scambio", "squadra", "calciatore", "attaccante", "centrocampista", "mercato", "calciomercato", "ritorno",
    }]
    if not words:
        return None
    # firma compatta club + nome principale (es. "napoli:andre", "genoa:lucca")
    return (club, words[0])


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🔁 Aggiorno Calciomercato (Di Marzio, Schira, Romano — dedup pulito)...")
    sources = [
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False, True),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com (calciomercato OR ufficiale OR accordo OR prestito OR contratto OR rinnovo) -"LIVE:" when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR trattativa OR prestito) -cittaceleste when:7d') + "&hl=it&gl=IT&ceid=IT:it", True, False),
        ("GN Fabrizio Romano EN", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" ("here we go" OR "done deal" OR exclusive OR signing OR transfer) -caughtoffside -footballtransfers -givemesport when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True, False),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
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

    cutoff_dt, future_limit = now - timedelta(days=7), now + timedelta(days=1)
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
        is_it = looks_italian(title)
        cat = "✅ Ufficiale" if (MERCATO_OFFICIAL_RE.search(full_txt) and not re.search(r"\bofferta\s+ufficiale\b|\bproposta\s+ufficiale\b|\brichiesta\s+ufficiale\b", full_txt, re.I)) else ("🇮🇹 Serie A" if re.search(r"\b(?:juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|udinese|genoa|cagliari|verona|lecce|serie\s*a)\b", full_txt, re.I) else ("🇮🇹 Serie B" if _SERIE_B_CLUBS_RE.search(full_txt) else "🌍 Estero & Altri"))
        score = (0 if it.get("_is_gn") else 65) + (25 if len(desc_c) >= 60 else 0) + (15 if cat == "✅ Ufficiale" else 0)
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": insider, "insider": insider, "categoria": cat,
            "italia": cat in ("🇮🇹 Serie A", "🇮🇹 Serie B", "✅ Ufficiale") and is_italia_news(full_txt),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_is_it_orig": is_it,
        })

    # Preferisce sempre RSS diretto (Di Marzio con vera anteprima!) e ufficialità
    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated = []
    seen_u = set()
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

    # Dedup post-traduzione + dedup per stessa coppia (club, parola chiave giocatore)
    deduped = dedup_translated(translated, sim_thr=0.40, window_days=4)
    final_list, seen_topics = [], set()
    for it in deduped:
        sig = _extract_topic_sig(it["titolo"])
        if sig and sig in seen_topics:
            continue
        if sig:
            seen_topics.add(sig)
        final_list.append({k: v for k, v in it.items() if not k.startswith("_")})

    final_list.sort(key=lambda x: x["ts"], reverse=True)
    results = final_list[:35]
    enrich_missing_summaries(results, max_fetch=26, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🔁 Salvate {len(results)} notizie Calciomercato pulite in {OUTPUT_FILE}")
