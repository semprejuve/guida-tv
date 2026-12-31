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
    lang_label,
    load_transl_cache,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    should_translate,
    strip_outlet_suffix,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "sport_usa.json"

TRUSTED_USA_DOMAINS = {
    # Italia
    "huddle.org", "dunkest.com", "pianetabasket.com", "playitusa.com", "nbapassion.com",
    # Europa (FR, ES, DE, UK)
    "basketusa.com", "trashtalk.co", "lequipe.fr",
    "marca.com", "as.com", "mundodeportivo.com", "gigantes.com",
    "ran.de", "sport1.de", "spox.com", "kicker.de",
    "skysports.com", "theguardian.com", "bbc.co.uk", "bbc.com",
    # Nord America (qualità, stats, infortuni, approfondimenti)
    "nytimes.com", "sportsnet.ca", "espn.com", "cbssports.com", "nbcsports.com",
    "sports.yahoo.com", "dailyfaceoff.com", "fangraphs.com", "baseballprospectus.com",
    "nfl.com", "nba.com", "nhl.com", "mlb.com",
}

BAD_USA_RE = re.compile(
    r"(?:hoopsrumors\.com|hoops\s+rumors|/betting/|/podcast/|/podcasts/|"
    r"\b(?:codic[ei]\s+sconto|promo\s+code|bonus\s+code|betting\s+promo\w*|sportsbooks?|coupon|black\s+friday|"
    r"paywall|abbonati\s+ora|best\s+bets?|parlay|prop\s+bets?|pronostic\w*|paris\s+joueurs|odds\b|betting\s+guide|"
    r"bonus\s+bets?|draftkings|fanduel|betmgm|caesars|fanatics|hard\s+rock\s+bet|dfs\s+lineup|"
    r"subscriber\s+chat|chat\s+degli\s+abbonati|front\s+office\s+subscriber|open\s+thread|game\s+chat|game\s+thread|"
    r"rooting\s+guide|reacts\s+survey|madden\s+\d+|uniforms?:|goal\s+song|canzone\s+da\s+gol|"
    r"programme\s+du\s+soir|sneaker|jordan\s+\d|witness\s+10|gta\s+6|maillot|ap[eé]ro\s+trashtalk|"
    r"keep\s+pounding|4th\s+phase|cool\s+bueno|quarto\s+e\s+blu|ffs\s+\d+|the\s+snap|s\d+e\d+|ep\.\s*\d+|podcast\b|"
    r"dunkest\s+cup|fantasquadr\w*|prezzi\s+dunkest|consigli\s+dunkest|consigli\s+nba\s+giornata|"
    r"influencer\s+friend|wife\s+shares|girlfriend|drinking\s+game|social\s+media\s+erupts|claps?\s+back|"
    r"how\s+to\s+watch|tv\s+channel|where\s+to\s+watch|live\s+updates?:|fantasy|waiver|ppr|dfs)\b)",
    re.I,
)

USA_QUALITY_BOOST_RE = re.compile(
    r"\b(?:why|how|breakdown|analysis|analisi|preview|anteprima|prediction|matchup|stats|statistiche|"
    r"analytics|story|history|record|curiosit\w*|retroscena|takeaways|streak|playoff|clinches?|standings|"
    r"trade|scambio|infortun\w*|injury|injured|out|questionable|returns?|starting\s+goalie|lines|prospect|"
    r"extension|rinnovo|ufficiale|signed|hired|fired|mvp|all-star)\b",
    re.I,
)

_TIER_USA = {
    "Huddle Magazine": 52,
    "Play.it USA": 50,
    "NBAPassion": 48,
    "Dunkest": 46,
    "PianetaBasket": 46,
    "TrashTalk": 44,
    "BasketUSA": 44,
    "FanGraphs": 44,
    "Baseball Prospectus": 42,
    "Daily Faceoff": 44,
    "Sky Sports UK": 40,
    "The Guardian": 38,
    "ProFootballTalk": 38,
    "Sportsnet CA": 38,
    "CBS Sports": 36,
    "Yahoo Sports": 35,
    "Marca": 34,
    "AS": 34,
    "Gigantes": 34,
    "ran.de": 34,
    "SPORT1": 34,
    "SPOX": 34,
    "kicker": 34,
    "MLB.com": 38,
    "ESPN": 32,
    "The Athletic": 30,
}

_LEAGUE_CAPS = {"🏈 NFL": 14, "🏀 NBA": 14, "🏒 NHL": 12, "⚾ MLB": 10, "🎓 NCAA": 6}
_MAX_PER_SOURCE_FAMILY = {"The Athletic": 8, "CBS Sports": 10, "TrashTalk": 6, "BasketUSA": 6}


def _categorizza(title, desc, url=""):
    u = (url or "").lower()
    if any(x in u for x in ("/tennis/", "/soccer/", "/football/", "/golf/", "/cfl/", "/eurolega/", "/futbol/", "/fussball/", "/f1/", "/darts/", "/cricket/", "/rugby/", "/boxing/")):
        if "/nfl/" not in u and "/american-football/" not in u:
            return None
    if "/nfl/" in u or "/american-football/" in u or ("huddle.org" in u and "ncaa" not in ascii_fold(title)):
        return "🏈 NFL"
    if "/nba/" in u or any(d in u for d in ("basketusa.com", "trashtalk.co", "dunkest.com", "pianetabasket.com", "nbapassion.com", "gigantes.com")):
        return "🏀 NBA"
    if "/nhl/" in u or "/hockey/" in u or "dailyfaceoff.com" in u:
        return "🏒 NHL"
    if "/mlb/" in u or any(d in u for d in ("fangraphs.com", "baseballprospectus.com", "mlb.com")):
        return "⚾ MLB"
    if any(x in u for x in ("/college-football/", "/ncaa-mens-football/", "/college-basketball/")):
        return "🎓 NCAA"
    low = ascii_fold(f"{title} {desc}")
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|giants|bears|saints|raiders|colts|browns|jaguars|seahawks|dolphins|patriots|commanders|rams|cardinals|broncos|bengals|vikings|texans|chargers|quarterback)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|76ers|raptors|wizards|thunder|spurs|blazers|nets|pistons|pacers|cavaliers|timberwolves|clippers|pelicans|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|world\s+juniors?|bruins|rangers|maple\s+leafs|oilers|florida\s+panthers|canucks|flames|kraken|sabres|lightning|avalanche|penguins|capitals|goalie)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets|padres|cubs|astros|red\s+sox|orioles|mariners|blue\s+jays|pitcher|shortstop|home\s+run)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|fiesta\s+bowl|cotton\s+bowl|gator\s+bowl|rose\s+bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return None


def _source_family(src):
    for fam in _MAX_PER_SOURCE_FAMILY:
        if fam.lower() in (src or "").lower():
            return fam
    return ""


def _event_cap_key(item):
    low = ascii_fold(f"{item.get('titolo_orig') or ''} {item.get('titolo') or ''}")
    for key in (
        "anthony davis", "draymond green", "stephen curry", "steph curry", "luka doncic", "victor wembanyama",
        "geno smith", "drake maye", "j.j. mccarthy", "malik willis", "kyle monangai", "jonathan kuminga",
        "demar derozan", "aaron rodgers", "nikita kucherov", "pro bowl", "shohei ohtani",
    ):
        if key in low:
            return key
    return None


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🇺🇸 Aggiorno Sport USA (IT + UK/FR/ES/DE + USA Stats & Approfondimenti, senza Hoops Rumors)...")
    sources = [
        # --- ITALIA (IT originale) ---
        ("Huddle Magazine", "https://www.huddle.org/feed/", "🏈 NFL", False, False),
        ("GN Play.it USA", "https://news.google.com/rss/search?q=" + quote_plus('site:playitusa.com (NBA OR NFL OR MLB OR NHL OR NCAA) when:10d') + "&hl=it&gl=IT&ceid=IT:it", "", True, False),
        ("GN NBAPassion", "https://news.google.com/rss/search?q=" + quote_plus('site:nbapassion.com NBA when:7d') + "&hl=it&gl=IT&ceid=IT:it", "🏀 NBA", True, False),
        ("GN Dunkest NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:dunkest.com NBA -cup -prezzi -"consigli nba giornata" when:7d') + "&hl=it&gl=IT&ceid=IT:it", "🏀 NBA", True, False),
        ("GN PianetaBasket NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:pianetabasket.com NBA when:5d') + "&hl=it&gl=IT&ceid=IT:it", "🏀 NBA", True, False),
        # --- EUROPA: FR (tradotta IT) ---
        ("BasketUSA", "https://www.basketusa.com/feed/", "🏀 NBA", False, False),
        ("TrashTalk", "https://trashtalk.co/feed/", "🏀 NBA", False, False),
        # --- EUROPA: ES (tradotta IT) ---
        ("GN Marca USA", "https://news.google.com/rss/search?q=" + quote_plus('site:marca.com (NBA OR NFL OR MLB OR NHL) when:5d') + "&hl=es&gl=ES&ceid=ES:es", "", True, False),
        ("GN AS USA", "https://news.google.com/rss/search?q=" + quote_plus('site:as.com (NBA OR NFL OR MLB OR NHL) when:5d') + "&hl=es&gl=ES&ceid=ES:es", "", True, False),
        ("GN Gigantes NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:gigantes.com NBA when:5d') + "&hl=es&gl=ES&ceid=ES:es", "🏀 NBA", True, False),
        # --- EUROPA: DE (tradotta IT) ---
        ("GN ran.de NFL/NBA", "https://news.google.com/rss/search?q=" + quote_plus('site:ran.de (NFL OR NBA OR NHL) when:5d') + "&hl=de&gl=DE&ceid=DE:de", "", True, False),
        ("GN SPORT1 USA", "https://news.google.com/rss/search?q=" + quote_plus('site:sport1.de (NFL OR NBA OR NHL OR MLB) when:5d') + "&hl=de&gl=DE&ceid=DE:de", "", True, False),
        ("GN SPOX / kicker USA", "https://news.google.com/rss/search?q=" + quote_plus('(site:spox.com OR site:kicker.de) (NFL OR NBA OR NHL) when:6d') + "&hl=de&gl=DE&ceid=DE:de", "", True, False),
        # --- EUROPA: UK (EN originale!) ---
        ("Sky Sports UK", "https://www.skysports.com/rss/12040", "", False, False),
        ("The Guardian • NFL", "https://www.theguardian.com/sport/nfl/rss", "🏈 NFL", False, False),
        ("The Guardian • US Sport", "https://www.theguardian.com/us/sport/rss", "", False, False),
        # --- NORD AMERICA (EN originale! Mix news + stats + analisi + preview) ---
        ("ProFootballTalk", "https://profootballtalk.nbcsports.com/feed/", "🏈 NFL", False, False),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL", False, False),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA", False, False),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL", False, False),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB", False, False),
        ("CBS Sports • CFB", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA", False, False),
        ("Yahoo Sports • NFL", "https://sports.yahoo.com/nfl/rss/", "🏈 NFL", False, False),
        ("Yahoo Sports • NBA", "https://sports.yahoo.com/nba/rss/", "🏀 NBA", False, False),
        ("Yahoo Sports • NHL", "https://sports.yahoo.com/nhl/rss/", "🏒 NHL", False, False),
        ("Yahoo Sports • MLB", "https://sports.yahoo.com/mlb/rss/", "⚾ MLB", False, False),
        ("Daily Faceoff", "https://www.dailyfaceoff.com/feed", "🏒 NHL", False, False),
        ("FanGraphs", "https://blogs.fangraphs.com/feed/", "⚾ MLB", False, False),
        ("Baseball Prospectus", "https://www.baseballprospectus.com/feed/", "⚾ MLB", False, False),
        ("MLB.com", "https://www.mlb.com/feeds/news/rss.xml", "⚾ MLB", False, True),
        ("Sportsnet CA", "https://www.sportsnet.ca/feed/", "", False, False),
        ("GN ESPN MLB/NHL", "https://news.google.com/rss/search?q=" + quote_plus('site:espn.com (MLB OR NHL) (trade OR stats OR injury OR preview OR analysis OR signing) when:6d') + "&hl=en-US&gl=US&ceid=US:en", "", True, False),
        ("The Athletic • NHL", "https://www.nytimes.com/athletic/rss/nhl/", "🏒 NHL", False, False),
        ("The Athletic • MLB", "https://www.nytimes.com/athletic/rss/mlb/", "⚾ MLB", False, False),
        ("The Athletic • NFL", "https://www.nytimes.com/athletic/rss/nfl/", "🏈 NFL", False, False),
        ("The Athletic • NBA", "https://www.nytimes.com/athletic/rss/nba/", "🏀 NBA", False, False),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 10, imp): (src, ch, is_gn) for src, u, ch, is_gn, imp in sources}
    done, _ = concurrent.futures.wait(futs, timeout=45)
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
        if BAD_USA_RE.search(f"{url} {it['source']} {title} {desc_c}"):
            continue
        cat = it.get("_cat_hint") or _categorizza(title, desc_c, url)
        if not cat:
            continue
        tier_pts = max((v for k, v in _TIER_USA.items() if k.lower() in it["source"].lower()), default=15)
        lang = detect_lang(title, url=url, source=it["source"])
        skip_tr = lang in ("it", "en")
        score = (
            tier_pts
            + (18 if lang == "it" else (12 if lang in ("fr", "es", "de") else 6))
            + (18 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0)
            + (20 if len(desc_c) >= 70 else (6 if desc_c else 0))
        )
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": url, "fonte": it["source"],
            "categoria": cat, "italia": is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_lang": lang, "_skip_tr": skip_tr,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = t_raw if item["_skip_tr"] else translate_text(t_raw, transl_cache, url=item["url"], source=item["fonte"])
        tr_d = d_raw if (not d_raw or not should_translate(d_raw, url=item["url"], source=item["fonte"])) else translate_text(d_raw, transl_cache, url=item["url"], source=item["fonte"])
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": lang_label(item["_lang"]), "_score": item["_score"],
        })
        if len(translated) >= 150:
            break

    deduped = dedup_translated(translated, sim_thr=0.42, window_days=4)
    picked, cat_counts, ev_counts, fam_counts = [], defaultdict(int), defaultdict(int), defaultdict(int)
    for it in deduped:
        cat = it["categoria"]
        if cat_counts[cat] >= _LEAGUE_CAPS.get(cat, 6):
            continue
        fam = _source_family(it["fonte"])
        if fam and fam_counts[fam] >= _MAX_PER_SOURCE_FAMILY[fam]:
            continue
        ev = _event_cap_key(it)
        if ev and ev_counts[ev] >= 1:
            continue
        cat_counts[cat] += 1
        if fam:
            fam_counts[fam] += 1
        if ev:
            ev_counts[ev] += 1
        picked.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked) >= 56:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked, max_fetch=24, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(picked), "notizie": picked})
    print(f"🇺🇸 Salvate {len(picked)} notizie Sport USA (IT/EU/USA, EN invariato) in {OUTPUT_FILE}")
