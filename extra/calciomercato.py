import concurrent.futures
import re
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
    ascii_fold,
    clean_desc,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    jaccard,
    load_transl_cache,
    looks_italian,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    strip_outlet_suffix,
    title_tokens,
    translate_text,
    write_json_atomic,
)

OUTPUT_FILE = "calciomercato.json"

MERCATO_KEEP_RE = re.compile(r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|prestit[oi]|rinnov[oi]|ufficial[ei]|firma\w*|contratto|offerta|clausola|rescission\w*|svincolat[oa]|here\s+we\s+go|affare\s+fatto|visite\s+mediche|done\s+deal|transfer|signing|scambio)\b", re.I)
MERCATO_SKIP_RE = re.compile(r"\b(?:espuls[oa]|espulsione|cartellino\s+rosso|pagelle|cronaca\s+(?:della\s+)?partita|risultato\s+finale|highlights|formazioni\s+ufficiali|probabili\s+formazioni|moviola|conferenza\s+stampa\s+post|infortunio\s+muscolare|instagram|facebook|tiktok|reels?|iscriviti\s+al\s+canale)\b", re.I)
MERCATO_OFFICIAL_RE = re.compile(r"(?:\bhere\s+we\s+go\b|\bdone\s+deal\b|\baffare\s+fatto\b|\bcomunicato\s+ufficiale\b|\b[èe]\s+ufficiale\b|\bufficiale\s*:|\bha\s+firmato\b|\bfirma\s+ufficiale\b|(?<!offerta\s)(?<!proposta\s)(?<!richiesta\s)(?<!bid\s)(?<!offer\s)\bufficiale\b)", re.I)
_SERIE_B_CLUBS_RE = re.compile(r"\b(?:serie\s*b(?:kt)?|palermo|sampdoria|sassuolo|pisa|spezia|cremonese|modena|bari|brescia|cesena|catanzaro|salernitana|frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza)\b", re.I)


def _match_mercato_insider(url, source, title, desc):
    txt = f"{url} {source} {title} {desc}".lower()
    if "gianlucadimarzio.com" in (url or "").lower() or re.search(r"\b(?:gianluca\s+di\s+marzio|di\s+marzio)\b", txt):
        return "Gianluca Di Marzio"
    if "nicoloschira.com" in (url or "").lower() or re.search(r"\b(?:nicol[oò]\s+schira|nicoschira|\bschira\b)\b", txt):
        return "Nicolò Schira"
    if re.search(r"\b(?:fabrizio\s+romano|here\s+we\s+go)\b", txt):
        return "Fabrizio Romano"
    return None


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🔁 Aggiorno Calciomercato (Di Marzio, Schira, Romano)...")
    sources = [
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com (calciomercato OR ufficiale OR accordo OR prestito OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Schira EN", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira") (deal OR contract OR done OR signing OR transfer) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR trattativa OR prestito) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Fabrizio Romano EN", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" ("here we go" OR "done deal" OR exclusive OR signing OR transfer OR contract) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(http_text, u, None, 10, False): (src, is_gn) for src, u, is_gn in sources}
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
        title, _ = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        insider = _match_mercato_insider(url, it.get("source", "") or it.get("_orig_src", ""), title, desc)
        dt = parse_pubdate(it.get("pub"))
        if not insider or dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, insider, max_len=340)
        full_txt = f"{title} {desc_c}"
        if MERCATO_SKIP_RE.search(full_txt) or not MERCATO_KEEP_RE.search(full_txt):
            continue
        is_it = looks_italian(title)
        cat = "✅ Ufficiale" if (MERCATO_OFFICIAL_RE.search(full_txt) and not re.search(r"\bofferta\s+ufficiale\b|\bproposta\s+ufficiale\b|\brichiesta\s+ufficiale\b", full_txt, re.I)) else ("🇮🇹 Serie A" if re.search(r"\b(?:juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|udinese|genoa|cagliari|verona|lecce|serie\s*a)\b", full_txt, re.I) else ("🇮🇹 Serie B" if _SERIE_B_CLUBS_RE.search(full_txt) else "🌍 Estero & Altri"))
        candidates.append({"titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url, "fonte": insider, "insider": insider, "categoria": cat, "italia": cat in ("🇮🇹 Serie A", "🇮🇹 Serie B", "✅ Ufficiale") and is_italia_news(full_txt), "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_is_it_orig": is_it, "_toks": title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: x["ts"], reverse=True)
    results, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 2 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})
    results = results[:45]
    enrich_missing_summaries(results, max_fetch=18, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🔁 Salvate {len(results)} notizie Calciomercato in {OUTPUT_FILE}")
