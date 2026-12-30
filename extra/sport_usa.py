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
```

---

### 6. `extra/fantasy_usa.py`
Fix principali: aggiunti **RotoWire** (`NFL`, `NBA`, `MLB`, `NHL`) e **FFToday**, blocco totale a **listicle spam** (*"Who Should I Start?"* con liste infinite di nomi!), *Premium Content*, *TrophySmack*, scommesse/props/DFS, **cap RotoBaller a max 5 articoli**, **bilanciamento NFL/NBA/MLB/NHL** (stop 33/35 NFL!), e glossario fantasy pulito tramite `common.py`.

```python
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
