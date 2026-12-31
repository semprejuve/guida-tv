Tolti `OA Sport • NBA` e `Hoops Rumors` chat/note; aggiunti **Huddle Magazine (NFL/NCAA IT)**, **BasketUSA (NBA FR→IT)**, **Dunkest (NBA IT)**, **PianetaBasket (NBA IT)** + sole news concrete **NHL/MLB** da **The Athletic / Sportsnet CA / ESPN** (zero fluff tipo *goal song*, *chat abbonati*, *matchmaker*).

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
    detect_lang,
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
    "huddle.org", "dunkest.com", "pianetabasket.com", "basketusa.com",
    "nytimes.com", "sportsnet.ca", "espn.com", "cbssports.com", "nbcsports.com",
    "nfl.com", "nba.com", "nhl.com", "mlb.com", "theguardian.com",
}
BAD_USA_RE = re.compile(
    r"(?:/betting/|/podcast/|/podcasts/|"
    r"\b(?:codic[ei]\s+sconto|promo\s+code|bonus\s+code|betting\s+promo\w*|sportsbooks?|coupon|black\s+friday|"
    r"paywall|abbonati\s+ora|best\s+bets?|parlay|prop\s+bets?|pronostic\w*|paris\s+joueurs|odds\b|betting\s+guide|"
    r"bonus\s+bets?|draftkings|fanduel|betmgm|caesars|fanatics|hard\s+rock\s+bet|dfs\s+lineup|"
    r"subscriber\s+chat|chat\s+degli\s+abbonati|front\s+office\s+subscriber|open\s+thread|game\s+chat|game\s+thread|"
    r"rooting\s+guide|reacts\s+survey|madden\s+\d+|uniforms?:|goal\s+song|canzone\s+da\s+gol|"
    r"biggest\s+.*?stories|trade\s+matchmaker|programme\s+du\s+soir|sneaker|jordan\s+\d|witness\s+10|gta\s+6|maillot|"
    r"keep\s+pounding|4th\s+phase|cool\s+bueno|quarto\s+e\s+blu|ffs\s+\d+|the\s+snap|s\d+e\d+|ep\.\s*\d+|podcast\b|"
    r"dunkest\s+cup|fantasquadr\w*|prezzi\s+dunkest|consigli\s+dunkest|consigli\s+nba\s+giornata|"
    r"influencer\s+friend|wife\s+shares|girlfriend|drinking\s+game|social\s+media\s+erupts|claps?\s+back|trash\s+talk|"
    r"how\s+to\s+watch|tv\s+channel|power\s+rankings?\s+roundup|live\s+updates?:|fantasy|waiver|ppr|dfs)\b)",
    re.I,
)
USA_QUALITY_BOOST_RE = re.compile(
    r"\b(?:playoff|clinches?|standings|bowl|world\s+juniors?|trade|scambio|infortuni|injury|risultati|recap|analisi|breakdown|mvp|all-star|extension|rinnovo|ufficiale|signed|hired|fired|sospes\w*)\b",
    re.I,
)
_TIER_USA = {
    "Huddle Magazine": 55,
    "Dunkest": 50,
    "PianetaBasket": 48,
    "BasketUSA": 46,
    "The Athletic": 38,
    "Sportsnet CA": 35,
    "The Guardian": 32,
    "ESPN": 28,
}
_LEAGUE_CAPS = {"🏈 NFL": 12, "🏀 NBA": 12, "🏒 NHL": 8, "⚾ MLB": 6, "🎓 NCAA": 6}


def _categorizza(title, desc, url=""):
    u = (url or "").lower()
    if "/tennis/" in u or "/soccer/" in u or "/golf/" in u or "/cfl/" in u or "/eurolega/" in u:
        return None
    if "/nfl/" in u or "huddle.org" in u and "ncaa" not in ascii_fold(title):
        return "🏈 NFL"
    if "/nba/" in u or "basketusa.com" in u or "dunkest.com" in u or "pianetabasket.com" in u:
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
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|world\s+juniors?|bruins|rangers|maple\s+leafs|oilers|florida\s+panthers|canucks|flames|kraken|sabres|lightning)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets|padres|cubs)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|fiesta\s+bowl|cotton\s+bowl|gator\s+bowl|rose\s+bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return None


def _event_cap_key(item):
    low = ascii_fold(f"{item.get('titolo_orig') or ''} {item.get('titolo') or ''}")
    for key in (
        "anthony davis", "draymond green", "stephen curry", "steph curry", "luka doncic", "victor wembanyama",
        "geno smith", "drake maye", "j.j. mccarthy", "malik willis", "kyle monangai", "jonathan kuminga",
        "demar derozan", "aaron rodgers", "nikita kucherov", "pro bowl",
    ):
        if key in low:
            return key
    return None


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🇺🇸 Aggiorno Sport USA (Huddle IT, Dunkest IT, PianetaBasket NBA, BasketUSA EU + NHL/MLB)...")
    sources = [
        # --- FONTI ITALIANE & EUROPEE ---
        ("Huddle Magazine", "https://www.huddle.org/feed/", "🏈 NFL", False),
        ("BasketUSA", "https://www.basketusa.com/feed/", "🏀 NBA", False),
        ("GN Dunkest NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:dunkest.com NBA -cup -prezzi -"consigli nba giornata" when:7d') + "&hl=it&gl=IT&ceid=IT:it", "🏀 NBA", True),
        ("GN PianetaBasket NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:pianetabasket.com NBA when:5d') + "&hl=it&gl=IT&ceid=IT:it", "🏀 NBA", True),
        # --- FONTI ESTERE DI ALTO LIVELLO (soprattutto per NHL/MLB/approfondimenti) ---
        ("The Athletic • NHL", "https://www.nytimes.com/athletic/rss/nhl/", "🏒 NHL", False),
        ("The Athletic • MLB", "https://www.nytimes.com/athletic/rss/mlb/", "⚾ MLB", False),
        ("The Athletic • NFL", "https://www.nytimes.com/athletic/rss/nfl/", "🏈 NFL", False),
        ("The Athletic • NBA", "https://www.nytimes.com/athletic/rss/nba/", "🏀 NBA", False),
        ("Sportsnet CA", "https://www.sportsnet.ca/feed/", "", False),
        ("ESPN • NHL", "https://www.espn.com/espn/rss/nhl/news", "🏒 NHL", False),
        ("ESPN • MLB", "https://www.espn.com/espn/rss/mlb/news", "⚾ MLB", False),
        ("The Guardian • NFL", "https://www.theguardian.com/sport/nfl/rss", "🏈 NFL", False),
        ("The Guardian • NBA", "https://www.theguardian.com/sport/nba/rss", "🏀 NBA", False),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (src, ch, is_gn) for src, u, ch, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=36)
    for fut in done:
        src, ch, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"] = (it["source"] or src) if is_gn else src
                it["_cat_hint"] = ch
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=7)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        url = it["url"]
        if dt is None or dt < cutoff_dt:
            continue
        if it.get("_is_gn"):
            if not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_USA_DOMAINS):
                continue
        elif not trusted_source(url, it["source"], TRUSTED_USA_DOMAINS):
            continue
        title, _ = strip_outlet_suffix(it["title"], is_gn=it.get("_is_gn", False))
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=350)
        if BAD_USA_RE.search(f"{url} {title} {desc_c}"):
            continue
        cat = it.get("_cat_hint") or _categorizza(title, desc_c, url)
        if not cat:
            continue
        tier_pts = max((v for k, v in _TIER_USA.items() if k.lower() in it["source"].lower()), default=12)
        lang = detect_lang(title, url=url, source=it["source"])
        is_it = (lang == "it")
        score = (
            tier_pts
            + (20 if is_it else (12 if lang == "fr" else 0))
            + (18 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0)
            + (20 if len(desc_c) >= 70 else (6 if desc_c else 0))
        )
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": url, "fonte": it["source"],
            "categoria": cat, "italia": is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_is_it": is_it,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = t_raw if item["_is_it"] else translate_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw, url=item["url"], source=item["fonte"])) else translate_text(d_raw, transl_cache)
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": "IT" if item["_is_it"] else "Tradotta IT", "_score": item["_score"],
        })
        if len(translated) >= 110:
            break

    deduped = dedup_translated(translated, sim_thr=0.42, window_days=4)
    picked, cat_counts, ev_counts = [], defaultdict(int), defaultdict(int)
    for it in deduped:
        cat = it["categoria"]
        if cat_counts[cat] >= _LEAGUE_CAPS.get(cat, 6):
            continue
        ev = _event_cap_key(it)
        if ev and ev_counts[ev] >= 1:
            continue
        cat_counts[cat] += 1
        if ev:
            ev_counts[ev] += 1
        picked.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked) >= 42:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked, max_fetch=20, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(picked), "notizie": picked})
    print(f"🇺🇸 Salvate {len(picked)} notizie Sport USA (focus IT/EU) in {OUTPUT_FILE}")
