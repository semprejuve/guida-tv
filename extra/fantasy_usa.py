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
    load_transl_cache,
    looks_italian,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    strip_outlet_suffix,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "fantasy_usa.json"

TRUSTED_FANTASY_DOMAINS = {"espn.com", "cbssports.com", "sports.yahoo.com", "rotowire.com", "fantasypros.com", "rotoballer.com", "nbcsports.com"}
FANTASY_KW_RE = re.compile(r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|rankings?|trade\s+value|buy\s+low|sell\s+high|injury\s+report|questionable|doubtful|lineup|roster|dynasty|ppr|drop|stash)\b", re.I)
BAD_FANTASY_RE = re.compile(
    r"\b(?:best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|promo\s+code|bonus\s+bet|"
    r"same\s+game\s+parlay|draftkings|fanduel\s+promo|dfs\s+lineup|trophysmack|commemorate\s+your|"
    r"championship\s+hardware|sponsored|giveaway|nfl\s+power\s+rankings?)\b",
    re.I,
)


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
    print("🎮 Aggiorno Fantasy USA (no TrophySmack, anteprime vere)...")
    sources = [
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("CBS Fantasy NFL", "🏈 Fantasy NFL", "https://www.cbssports.com/rss/headlines/fantasy-football/", False),
        ("ESPN • NFL", "🏈 Fantasy NFL", "https://www.espn.com/espn/rss/nfl/news", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("GN Fantasy NFL", "🏈 Fantasy NFL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NFL ("start sit" OR waiver OR injury OR rankings OR sleeper OR "buy low") -odds -parlay -trophysmack when:4d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NBA (waiver OR injury OR rankings OR sleeper OR stash) -odds -parlay when:4d') + "&hl=en-US&gl=US&ceid=US:en", True),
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

    cutoff_dt = now - timedelta(days=4)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or (it["_is_gn"] and not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS)):
            continue
        title, _ = strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=360)
        full = f"{title} {desc_c}"
        if BAD_FANTASY_RE.search(full):
            continue
        if not it["_is_gn"] and it["source"] not in ("RotoBaller", "FantasyPros", "CBS Fantasy NFL") and not FANTASY_KW_RE.search(full):
            continue
        low = ascii_fold(full)
        cat = _categorizza(full, it["_cat"])
        score = (0 if it["_is_gn"] else 40) + (18 if re.search(r"\b(?:start\s*(?:/|and)?\s*sit|waiver|rankings?|injury\s+report|sleepers?|trade\s+value)\b", low) else 0) + (20 if len(desc_c) >= 70 else 0)
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"],
            "categoria": cat, "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()), "_score": score,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = t_raw if looks_italian(t_raw) else translate_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw)) else translate_text(d_raw, transl_cache)
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": False, "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": "Tradotta IT",
        })
        if len(translated) >= 65:
            break

    deduped = dedup_translated(translated, sim_thr=0.50, window_days=3)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = deduped[:35]
    enrich_missing_summaries(results, max_fetch=26, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🎮 Salvate {len(results)} notizie Fantasy USA pulite in {OUTPUT_FILE}")
