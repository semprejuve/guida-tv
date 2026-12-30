import concurrent.futures
import re
from collections import defaultdict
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

TRUSTED_FANTASY_DOMAINS = {
    "rotowire.com", "fantasypros.com", "fftoday.com", "rotoballer.com",
    "espn.com", "cbssports.com", "sports.yahoo.com", "nbcsports.com",
}
FANTASY_KW_RE = re.compile(
    r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|rankings?|trade\s+value|buy\s+low|sell\s+high|"
    r"injury\s+report|questionable|doubtful|lineup|roster|dynasty|ppr|drop|stash|projections?|out\s+\d)\b",
    re.I,
)
BAD_FANTASY_RE = re.compile(
    r"\b(?:best\s+bets?|parlay|prop\s+bets?|props?\b|picks?\s+and\s+predictions?|odds\b|promo\s+code|bonus\s+bet|"
    r"same\s+game\s+parlay|draftkings|fanduel\s+promo|dfs\s+picks?|dfs\s+lineup|heat\s+map|premium\s+content|"
    r"trophysmack|commemorate\s+your|championship\s+hardware|sponsored|giveaway|nfl\s+power\s+rankings?|"
    r"anytime\s+touchdown|first\s+td|expert\s+league\s+recap|who\s+should\s+i\s+start\s+for\s+week)\b",
    re.I,
)

_LEAGUE_CAPS = {"🏈 Fantasy NFL": 14, "🏀 Fantasy NBA": 10, "⚾ Fantasy MLB": 6, "🏒 Fantasy NHL": 6, "🎓 Fantasy CFB": 2}
_SOURCE_CAPS = {"RotoBaller": 5}


def _categorizza(txt, feed_cat=""):
    if feed_cat:
        return feed_cat
    low = ascii_fold(txt)
    if re.search(r"\b(?:nba|basketball|\bpg\b|\bsg\b|\bsf\b|\bpf\b|rebounds?|assists?|three-?pointer|points\s+league)\b", low):
        return "🏀 Fantasy NBA"
    if re.search(r"\b(?:mlb|baseball|pitcher|batter|homer|home\s+run|innings?|bullpen|shortstop|outfielder|closer)\b", low):
        return "⚾ Fantasy MLB"
    if re.search(r"\b(?:nhl|hockey|goalie|skater|power\s*play|hat\s+trick|defenseman)\b", low):
        return "🏒 Fantasy NHL"
    if re.search(r"\b(?:cfb|college\s+football|ncaa|heisman|bowl)\b", low):
        return "🎓 Fantasy CFB"
    return "🏈 Fantasy NFL"


def _is_listicle_spam(title):
    # Blocca titoli con 5+ giocatori separati da virgole tipo "Start: A, B, C, D, E, F"
    return title.count(",") >= 4


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🎮 Aggiorno Fantasy USA (RotoWire, FantasyPros, FFToday, CBS, ESPN — bilanciato e no spam)...")
    sources = [
        # Feed diretti verticali di alto livello
        ("RotoWire • NFL", "🏈 Fantasy NFL", "https://www.rotowire.com/rss/news.php?sport=NFL", False),
        ("RotoWire • NBA", "🏀 Fantasy NBA", "https://www.rotowire.com/rss/news.php?sport=NBA", False),
        ("RotoWire • MLB", "⚾ Fantasy MLB", "https://www.rotowire.com/rss/news.php?sport=MLB", False),
        ("RotoWire • NHL", "🏒 Fantasy NHL", "https://www.rotowire.com/rss/news.php?sport=NHL", False),
        ("FFToday", "🏈 Fantasy NFL", "https://www.fftoday.com/rss/news.xml", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("CBS Fantasy NFL", "🏈 Fantasy NFL", "https://www.cbssports.com/rss/headlines/fantasy-football/", False),
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy basketball (waiver OR injury OR rankings OR trade OR stash) -odds -parlay -premium when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NHL", "🏒 Fantasy NHL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy hockey (waiver OR injury OR rankings OR goalie) -odds -parlay -dfs -premium when:7d') + "&hl=en-US&gl=US&ceid=US:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=34)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"], it["_cat"], it["_is_gn"] = ((it["source"] or src) if is_gn else src), cat, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=5)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or (it["_is_gn"] and not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS)):
            continue
        title, _ = strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=350)
        full = f"{title} {desc_c}"
        if BAD_FANTASY_RE.search(full) or _is_listicle_spam(title):
            continue
        if not it["_is_gn"] and not it["source"].startswith(("RotoWire", "FFToday", "RotoBaller", "FantasyPros", "CBS Fantasy")) and not FANTASY_KW_RE.search(full):
            continue
        low = ascii_fold(full)
        cat = _categorizza(full, it["_cat"])
        is_quality_src = it["source"].startswith(("RotoWire", "FantasyPros", "FFToday", "CBS Fantasy"))
        score = (0 if it["_is_gn"] else 45) + (20 if is_quality_src else 0) + (18 if re.search(r"\b(?:injury|waiver|rankings?|projections?|start\s*(?:/|and)?\s*sit|trade\s+value)\b", low) else 0) + (20 if len(desc_c) >= 65 else 0)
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
            "ts": item["ts"], "lingua": "Tradotta IT", "_score": item["_score"],
        })
        if len(translated) >= 95:
            break

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=4)
    picked, cat_counts, src_counts = [], defaultdict(int), defaultdict(int)
    for it in deduped:
        cat = it["categoria"]
        src_base = it["fonte"].split(" •")[0]
        if cat_counts[cat] >= _LEAGUE_CAPS.get(cat, 6):
            continue
        if src_base in _SOURCE_CAPS and src_counts[src_base] >= _SOURCE_CAPS[src_base]:
            continue
        cat_counts[cat] += 1
        src_counts[src_base] += 1
        picked.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked) >= 35:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked, max_fetch=26, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(picked), "notizie": picked})
    print(f"🎮 Salvate {len(picked)} notizie Fantasy USA bilanciate in {OUTPUT_FILE}")
