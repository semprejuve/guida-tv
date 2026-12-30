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
    jaccard,
    load_transl_cache,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    strip_outlet_suffix,
    title_tokens,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "fantasy_usa.json"

TRUSTED_FANTASY_DOMAINS = {"espn.com", "cbssports.com", "sports.yahoo.com", "rotowire.com", "fantasypros.com", "rotoballer.com", "nbcsports.com"}
FANTASY_KW_RE = re.compile(r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|rankings?|trade\s+value|buy\s+low|sell\s+high|injury\s+report|questionable|doubtful|lineup|roster|dynasty|ppr|drop|stash)\b", re.I)
BETTING_SPAM_RE = re.compile(r"\b(?:best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|promo\s+code|bonus\s+bet|same\s+game\s+parlay|draftkings|fanduel\s+promo|dfs\s+lineup)\b", re.I)


def _categorizza(txt, feed_cat=""):
    if feed_cat:
        return feed_cat
    low = ascii_fold(txt)
    if re.search(r"\b(?:nfl|football|quarterback|\bqb\b|\brb\b|\bwr\b|\bte\b|\bppr\b|tight\s+end|wide\s+receiver|running\s+back|touchdown)\b", low):
        return "🏈 Fantasy NFL"
    if re.search(r"\b(?:nba|basketball|\bpg\b|\bsg\b|\bsf\b|\bpf\b|rebounds?|assists?|three-?pointer|points\s+league)\b", low):
        return "🏀 Fantasy NBA"
    if re.search(r"\b(?:mlb|baseball|pitcher|batter|homer|home\s+run|innings?|bullpen|shortstop|outfielder|closer)\b", low):
        return "⚾ Fantasy MLB"
    if re.search(r"\b(?:nhl|hockey|goalie|skater|power\s*play|hat\s+trick|defenseman)\b", low):
        return "🏒 Fantasy NHL"
    if re.search(r"\b(?:cfb|college\s+football|ncaa|heisman|bowl)\b", low):
        return "🎓 Fantasy CFB"
    return "🏈 Fantasy NFL"


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🎮 Aggiorno Fantasy USA...")
    sources = [
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("CBS Fantasy NFL", "🏈 Fantasy NFL", "https://www.cbssports.com/rss/headlines/fantasy-football/", False),
        ("ESPN • NFL", "🏈 Fantasy NFL", "https://www.espn.com/espn/rss/nfl/news", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("GN Fantasy NFL", "🏈 Fantasy NFL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NFL ("start sit" OR waiver OR injury OR rankings OR sleeper OR "buy low") -odds -parlay when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NBA (waiver OR injury OR rankings OR sleeper OR stash) -odds -parlay when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=9)
    futs = {ex.submit(http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=30)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"], it["_cat"], it["_is_gn"] = ((it["source"] or src) if is_gn else src), cat, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=7)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or (it["_is_gn"] and not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS)):
            continue
        title, _ = strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=360)
        if BETTING_SPAM_RE.search(title) or (not it["_is_gn"] and it["source"] not in ("RotoBaller", "FantasyPros", "CBS Fantasy NFL") and not FANTASY_KW_RE.search(f"{title} {desc_c}")):
            continue
        low = ascii_fold(f"{title} {desc_c}")
        cat = _categorizza(f"{title} {desc_c}", it["_cat"])
        score = (0 if it["_is_gn"] else 35) + (18 if re.search(r"\b(?:start\s*(?:/|and)?\s*sit|waiver|rankings?|injury\s+report|sleepers?|trade\s+value)\b", low) else 0) + (20 if len(desc_c) >= 70 else 0)
        candidates.append({"_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"], "categoria": cat, "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_score": score, "_toks": title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    picked, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(jaccard(item["_toks"], ot) >= 0.55 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        picked.append(item)
        if len(picked) >= 45:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    results = []
    for item in picked:
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = translate_text(t_raw, transl_cache)
        tr_d = translate_text(d_raw, transl_cache) if d_raw else ""
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d, "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"], "italia": False, "data_str": item["data_str"], "ora_str": item["ora_str"], "ts": item["ts"], "lingua": "Tradotta IT"})
    enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🎮 Salvate {len(results)} notizie Fantasy USA in {OUTPUT_FILE}")
