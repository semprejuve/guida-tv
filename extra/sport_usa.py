import concurrent.futures
import re
from datetime import timedelta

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
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "sport_usa.json"

TRUSTED_USA_DOMAINS = {"espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com", "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "oasport.it", "sportsnet.ca"}
BAD_USA_RE = re.compile(r"\b(?:codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|paywall|abbonati\s+ora|best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|bonus\s+bet|same\s+game\s+parlay|draftkings|fanduel\s+promo|dfs\s+lineup)\b", re.I)
USA_QUALITY_BOOST_RE = re.compile(r"\b(?:playoff|clinches?|standings|bowl|world\s+juniors?|trade|injury|power\s+rankings?|takeaways|breakdown|mvp|all-star|christmas\s+day|preview|recap)\b", re.I)


def _categorizza(txt):
    low = ascii_fold(txt)
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|profootballtalk)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|thunder|spurs|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|world\s+juniors?|bruins|rangers|maple\s+leafs|oilers|florida\s+panthers)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return "🇺🇸 Sport USA"


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🇺🇸 Aggiorno Sport USA...")
    rss_usa = [
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL"),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA"),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL"),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB"),
        ("CBS Sports • NCAAF", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA"),
        ("Yahoo Sports • NFL", "https://sports.yahoo.com/nfl/rss/", "🏈 NFL"),
        ("Yahoo Sports • NBA", "https://sports.yahoo.com/nba/rss/", "🏀 NBA"),
        ("Sportsnet CA", "https://www.sportsnet.ca/feed/", "🏒 NHL"),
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
        if dt is None or dt < cutoff_dt or not trusted_source(it["url"], it["source"], TRUSTED_USA_DOMAINS):
            continue
        title, _ = strip_outlet_suffix(it["title"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=360)
        if BAD_USA_RE.search(title) or re.search(r"\b(?:fantasy|waiver|ppr|dfs)\b", title, re.I):
            continue
        cat = it.get("_cat_hint") or _categorizza(f"{title} {desc_c}")
        score = (15 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0) + (20 if len(desc_c) >= 80 else (10 if desc_c else 0)) + (10 if is_italia_news(f"{title} {desc_c}") else 0)
        candidates.append({"_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"], "categoria": cat, "italia": is_italia_news(f"{title} {desc_c}"), "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_score": score, "_toks": title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    picked, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(jaccard(item["_toks"], ot) >= 0.55 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        picked.append(item)
        if len(picked) >= 55:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    results = []
    for item in picked:
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = t_raw if looks_italian(t_raw) else translate_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw)) else translate_text(d_raw, transl_cache)
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d, "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"], "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"], "ts": item["ts"], "lingua": "IT" if looks_italian(t_raw) else "Tradotta IT"})
    enrich_missing_summaries(results, max_fetch=22, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🇺🇸 Salvate {len(results)} notizie Sport USA in {OUTPUT_FILE}")
