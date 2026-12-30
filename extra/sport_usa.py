import concurrent.futures
import re
from collections import defaultdict
from datetime import timedelta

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
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "sport_usa.json"

TRUSTED_USA_DOMAINS = {
    "nytimes.com", "espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com",
    "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "oasport.it", "sportsnet.ca",
    "hoopsrumors.com", "theguardian.com",
}
BAD_USA_RE = re.compile(
    r"(?:/betting/news/.*(?:bonus|promo|odds|picks|best-bet)|"
    r"\b(?:codic[ei]\s+sconto|promo\s+code|bonus\s+code|betting\s+promo\w*|sportsbooks?|coupon|black\s+friday|"
    r"paywall|abbonati\s+ora|best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|betting\s+guide|"
    r"bonus\s+bets?|same\s+game\s+parlay|draftkings|fanduel|betmgm|caesars|fanatics|hard\s+rock\s+bet|"
    r"dfs\s+lineup|get\s+almost\s+\$|\$\d[,\d]*\s+in\s+bonus|use\s+.*code|"
    r"game\s+chat|open\s+thread|game\s+thread|rooting\s+guide|reacts\s+survey|madden\s+\d+|"
    r"uniforms?:|ranking\s+the\s+best\s+looks|influencer\s+friend|wife\s+shares|girlfriend|drinking\s+game|"
    r"bell\s+ringer|duval\s+dispatch|hot\s+take:|pre-snap\s+reads|finding\s+food|social\s+media\s+erupts|"
    r"claps?\s+back|trash\s+talk|torched\s+by\s+(?:nba\s+)?fans|hilarious\s+response|how\s+to\s+watch|tv\s+channel|"
    r"live\s+updates?:|power\s+rankings?\s+roundup|fantasy|waiver|ppr|dfs)\b)",
    re.I,
)
USA_QUALITY_BOOST_RE = re.compile(
    r"\b(?:playoff|clinches?|standings|bowl|world\s+juniors?|trade|injury|takeaways|breakdown|mvp|all-star|extension|signed|hired|fired)\b",
    re.I,
)
_TIER_USA = {"The Athletic": 40, "Hoops Rumors": 30, "Sportsnet CA": 28, "ESPN": 28, "ProFootballTalk": 25, "The Guardian": 25}
_LEAGUE_CAPS = {"🏈 NFL": 14, "🏀 NBA": 14, "🏒 NHL": 8, "⚾ MLB": 6, "🎓 NCAA": 6}


def _categorizza(title, desc, url=""):
    u = (url or "").lower()
    if "/tennis/" in u or "/soccer/" in u or "/golf/" in u or "/cfl/" in u:
        return None
    if "/nfl/" in u or "/profootballtalk/" in u:
        return "🏈 NFL"
    if "/nba/" in u or "hoopsrumors.com" in u:
        return "🏀 NBA"
    if "/nhl/" in u or "/hockey/" in u:
        return "🏒 NHL"
    if "/mlb/" in u:
        return "⚾ MLB"
    if "/college-football/" in u or "/ncaa-mens-football/" in u or "/college-basketball/" in u:
        return "🎓 NCAA"
    low = ascii_fold(f"{title} {desc}")
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|giants|bears|saints|raiders|colts|browns|jaguars|seahawks|dolphins|patriots|commanders|rams|cardinals)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|76ers|raptors|wizards|thunder|spurs|blazers|nets|pistons|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|world\s+juniors?|bruins|rangers|maple\s+leafs|oilers|florida\s+panthers|canucks|flames|kraken|sabres)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets|padres|cubs)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|fiesta\s+bowl|cotton\s+bowl|gator\s+bowl|rose\s+bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return None


def _event_cap_key(item):
    """Evita 10 articoli sullo stesso blockbuster trade o sullo stesso infortunio!"""
    low = ascii_fold(f"{item.get('titolo_orig') or ''} {item.get('titolo') or ''}")
    for key in (
        "anthony davis", "draymond green", "stephen curry", "steph curry", "luka doncic", "victor wembanyama",
        "geno smith", "drake maye", "j.j. mccarthy", "malik willis", "kyle monangai", "jonathan kuminga",
        "demar derozan", "eli manning", "aaron rodgers", "tyler linderbaum", "josiah trotter", "brian branch",
    ):
        if key in low:
            return key
    return None


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🇺🇸 Aggiorno Sport USA (The Athletic, ESPN, Hoops Rumors, CBS, Sportsnet — zero junk)...")
    rss_usa = [
        ("The Athletic • NFL", "https://www.nytimes.com/athletic/rss/nfl/", "🏈 NFL"),
        ("The Athletic • NBA", "https://www.nytimes.com/athletic/rss/nba/", "🏀 NBA"),
        ("The Athletic • MLB", "https://www.nytimes.com/athletic/rss/mlb/", "⚾ MLB"),
        ("The Athletic • NHL", "https://www.nytimes.com/athletic/rss/nhl/", "🏒 NHL"),
        ("Hoops Rumors", "https://www.hoopsrumors.com/feed", "🏀 NBA"),
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("ESPN • NFL", "https://www.espn.com/espn/rss/nfl/news", "🏈 NFL"),
        ("ESPN • NBA", "https://www.espn.com/espn/rss/nba/news", "🏀 NBA"),
        ("ESPN • NHL", "https://www.espn.com/espn/rss/nhl/news", "🏒 NHL"),
        ("ESPN • MLB", "https://www.espn.com/espn/rss/mlb/news", "⚾ MLB"),
        ("ESPN • NCAA Football", "https://www.espn.com/espn/rss/ncf/news", "🎓 NCAA"),
        ("ESPN • NCAA Basket", "https://www.espn.com/espn/rss/ncb/news", "🎓 NCAA"),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL"),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA"),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL"),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB"),
        ("CBS Sports • NCAAF", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA"),
        ("Sportsnet CA", "https://www.sportsnet.ca/feed/", ""),
        ("The Guardian • NFL", "https://www.theguardian.com/sport/nfl/rss", "🏈 NFL"),
        ("The Guardian • NBA", "https://www.theguardian.com/sport/nba/rss", "🏀 NBA"),
        ("OA Sport • NBA", "https://www.oasport.it/category/basket/nba/feed/", "🏀 NBA"),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (src, ch) for src, u, ch in rss_usa}
    done, _ = concurrent.futures.wait(futs, timeout=36)
    for fut in done:
        src, ch = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"], it["_cat_hint"] = src, ch
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=7)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        url = it["url"]
        if dt is None or dt < cutoff_dt or not trusted_source(url, it["source"], TRUSTED_USA_DOMAINS):
            continue
        title, _ = strip_outlet_suffix(it["title"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=350)
        if BAD_USA_RE.search(f"{url} {title} {desc_c}"):
            continue
        cat = it.get("_cat_hint") or _categorizza(title, desc_c, url)
        if not cat:
            continue
        tier_pts = max((v for k, v in _TIER_USA.items() if k in it["source"]), default=12)
        score = tier_pts + (18 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0) + (22 if len(desc_c) >= 75 else (8 if desc_c else 0)) + (15 if is_italia_news(title, strict=True) else 0)
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": url, "fonte": it["source"],
            "categoria": cat, "italia": is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        is_it = looks_italian(t_raw, url=item["url"], source=item["fonte"])
        tr_t = t_raw if is_it else translate_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw, url=item["url"], source=item["fonte"])) else translate_text(d_raw, transl_cache)
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": "IT" if is_it else "Tradotta IT", "_score": item["_score"],
        })
        if len(translated) >= 120:
            break

    deduped = dedup_translated(translated, sim_thr=0.42, window_days=4)
    # Bilanciamento per lega + max 1-2 notizie per singolo macro-evento (es. trade Davis, infortunio Curry)
    picked, cat_counts, ev_counts = [], defaultdict(int), defaultdict(int)
    for it in deduped:
        cat = it["categoria"]
        if cat_counts[cat] >= _LEAGUE_CAPS.get(cat, 8):
            continue
        ev = _event_cap_key(it)
        if ev and ev_counts[ev] >= 1:
            continue
        cat_counts[cat] += 1
        if ev:
            ev_counts[ev] += 1
        picked.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked) >= 45:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked, max_fetch=24, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(picked), "notizie": picked})
    print(f"🇺🇸 Salvate {len(picked)} notizie Sport USA bilanciate in {OUTPUT_FILE}")
