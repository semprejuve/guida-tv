import concurrent.futures
import re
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

TRUSTED_USA_DOMAINS = {"espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com", "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "oasport.it", "sportsnet.ca"}
BAD_USA_RE = re.compile(
    r"(?:/betting/news/.*(?:bonus|promo|odds|picks|best-bet)|"
    r"\b(?:codic[ei]\s+sconto|promo\s+code|bonus\s+code|betting\s+promo\w*|sportsbooks?|coupon|black\s+friday|"
    r"paywall|abbonati\s+ora|best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|"
    r"bonus\s+bets?|same\s+game\s+parlay|draftkings|fanduel|betmgm|caesars|fanatics|hard\s+rock\s+bet|"
    r"dfs\s+lineup|get\s+almost\s+\$|\$\d[,\d]*\s+in\s+bonus|use\s+.*code)\b)",
    re.I,
)
USA_QUALITY_BOOST_RE = re.compile(r"\b(?:playoff|clinches?|standings|bowl|world\s+juniors?|trade|injury|power\s+rankings?|takeaways|breakdown|mvp|all-star|preview|recap)\b", re.I)


def _categorizza(title, desc, url=""):
    u = (url or "").lower()
    if "/tennis/" in u or "/soccer/" in u or "/golf/" in u or "/cfl/" in u:
        return None
    if "/nfl/" in u or "/profootballtalk/" in u:
        return "🏈 NFL"
    if "/nba/" in u:
        return "🏀 NBA"
    if "/nhl/" in u or "/hockey/" in u:
        return "🏒 NHL"
    if "/mlb/" in u:
        return "⚾ MLB"
    if "/college-football/" in u or "/ncaa-mens-football/" in u or "/college-basketball/" in u:
        return "🎓 NCAA"
    low = ascii_fold(f"{title} {desc}")
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|giants|bears|saints|raiders|colts|browns|jaguars|seahawks)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|76ers|raptors|wizards|thunder|spurs|blazers|nets|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|world\s+juniors?|bruins|rangers|maple\s+leafs|oilers|florida\s+panthers|canucks|flames|kraken)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets|padres)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|fiesta\s+bowl|cotton\s+bowl|gator\s+bowl|music\s+city\s+bowl|pop-tarts\s+bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return None


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🇺🇸 Aggiorno Sport USA (fix Sportsnet CA, zero promo scommesse)...")
    rss_usa = [
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL"),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA"),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL"),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB"),
        ("CBS Sports • NCAAF", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA"),
        ("Yahoo Sports • NFL", "https://sports.yahoo.com/nfl/rss/", "🏈 NFL"),
        ("Yahoo Sports • NBA", "https://sports.yahoo.com/nba/rss/", "🏀 NBA"),
        ("Sportsnet CA", "https://www.sportsnet.ca/feed/", ""),  # FIX: auto-classifica per URL/titolo!
        ("ESPN • NFL", "https://www.espn.com/espn/rss/nfl/news", "🏈 NFL"),
        ("ESPN • NBA", "https://www.espn.com/espn/rss/nba/news", "🏀 NBA"),
        ("ESPN • NHL", "https://www.espn.com/espn/rss/nhl/news", "🏒 NHL"),
        ("ESPN • MLB", "https://www.espn.com/espn/rss/mlb/news", "⚾ MLB"),
        ("ESPN • NCAA Football", "https://www.espn.com/espn/rss/ncf/news", "🎓 NCAA"),
        ("ESPN • NCAA Basket", "https://www.espn.com/espn/rss/ncb/news", "🎓 NCAA"),
        ("OA Sport • NBA", "https://www.oasport.it/category/basket/nba/feed/", "🏀 NBA"),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (src, ch) for src, u, ch in rss_usa}
    done, _ = concurrent.futures.wait(futs, timeout=32)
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
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=360)
        if BAD_USA_RE.search(f"{url} {title} {desc_c}") or re.search(r"\b(?:fantasy|waiver|ppr|dfs)\b", title, re.I):
            continue
        cat = it.get("_cat_hint") or _categorizza(title, desc_c, url)
        if not cat:
            continue
        score = (15 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0) + (20 if len(desc_c) >= 80 else (10 if desc_c else 0)) + (10 if is_italia_news(f"{title} {desc_c}") else 0)
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": url, "fonte": it["source"],
            "categoria": cat, "italia": is_italia_news(f"{title} {desc_c}"),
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
        tr_t = t_raw if looks_italian(t_raw) else translate_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw)) else translate_text(d_raw, transl_cache)
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": "IT" if looks_italian(t_raw) else "Tradotta IT",
        })
        if len(translated) >= 80:
            break

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=3)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = deduped[:45]
    enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🇺🇸 Salvate {len(results)} notizie Sport USA pulite in {OUTPUT_FILE}")
