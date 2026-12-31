import concurrent.futures
import html as html_lib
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
    now_roma,
    parse_pubdate,
    save_transl_cache,
    should_translate,
    strip_outlet_suffix,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "diritti_tv.json"

TRUSTED_RIGHTS_DOMAINS = {
    "broadbandtvnews.com", "advanced-television.com", "sportspro.com", "sportbusiness.com",
    "sportcal.com", "broadcastprome.com", "sportico.com", "calcioefinanza.it",
    "digital-news.it", "sportbuzzbusiness.fr", "isportconnect.com", "telecompaper.com",
}

_RIGHTS_RE = re.compile(
    r"\b(?:rights?|diritti\s+tv|diritti\s+audiovisiv\w*|media\s+rights|broadcast(?:ing|er)?|"
    r"sublicen[cs]e|licen[cs]e|distribution|carriage|deal|agreement|extension|extends?|renews?|renewal|"
    r"acquires?|acquisition|strikes?|secures?|agrees?|launches?|sale|merger|ipo|sub-?licen[cs]e|"
    r"free-?to-?air|in\s+chiaro|simulcast|blackout|streaming|ott\b|fast\s+channel|pay-?tv|"
    r"accordo|rinnov\w*|asta|cessione|acquist\w*|esclusiva|palinsest\w*|frequenze|trasmission\w*)\b",
    re.I,
)

# Deve contenere un vero termine sportivo (così Harry Potter su HBO Max o sondaggi VoD generici restano fuori!)
_ACTUAL_SPORT_TERM_RE = re.compile(
    r"\b(?:sport\w*|calcio|football|soccer|nfl|nba|nhl|mlb|wnba|ncaa|cfp|f1|formula\s*1|motogp|tennis|"
    r"cycling|ciclismo|biathlon|ski|rugby|cricket|volley|boxing|boxe|ufc|darts|golf|olympic\w*|world\s+cup|"
    r"mondiali|champions\s+league|europa\s+league|conference\s+league|serie\s*[ab]|premier\s+league|laliga|"
    r"bundesliga|ligue\s*1|euroleague|eurolega|coupe\s+de\s+france|coppa\s+italia|supercoppa|six\s+nations|"
    r"concacaf|dazn|sky\s+sport\w*|tnt\s+sports?|eurosport|espn\+?|bein\s+sports?|eurovision\s+sport|"
    r"sport1|l['’]equipe|teledeporte|sport\s+tv|ziggo|sporza|supertennis|sportitalia|lba\s+tv|vbtv|setanta|sabc|sportytv|abema|tver|ptv\s+sports|dd\s+sports|t\s+sports|golazo|destination\s+calcio|fifa\+|nwsl\+|caz[eé]tv)\b",
    re.I,
)

_RIGHTS_SKIP_RE = re.compile(
    r"\b(?:harry\s+potter|marco\s+mengoni|colonna\s+sonora|performance\s+esclusiva|married\s+at\s+first\s+sight|"
    r"masterchef|x-?factor|festival\s+di\s+sanremo|concert\w*|holiday|holidays|podcast|betting\s+promo|odds\b|"
    r"parlay|sponsored|job\s+cuts?\s+at\s+openreach|6g\s+trials?|video\s+calls?\s+via\s+laser|ad\s+solutions|"
    r"trump|election|donald\s+trump|mps|generali|bpm|mentana|assemblea\s+dei\s+soci|bilancio\s+del\s+milan|"
    r"sponsor\s+tecnico|stadio\s+del\s+napoli|nuovo\s+san\s+siro|dove\s+vedere\s+[a-z]+\s+[a-z]+\s+in\s+tv|"
    r"awful\s*announcing|front\s*office\s*sports|sports\s*media\s*watch)\b",
    re.I,
)

_CHANNEL_TAGS = [
    ("DAZN", r"\bdazn\b"),
    ("Sky Sport", r"\bsky\s+sport(?:s)?\b"),
    ("TNT Sports", r"\btnt\s+sports?\b"),
    ("Eurosport", r"\beurosport\b"),
    ("Discovery+", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b"),
    ("HBO Max", r"\bhbo\s+max\b"),
    ("Disney+", r"\bdisney\s*\+|\bdisney\s+plus\b"),
    ("ESPN", r"\bespn\+?\b"),
    ("Prime Video", r"\bprime\s+video\b"),
    ("Netflix", r"\bnetflix\b"),
    ("Apple TV", r"\bapple\s+tv\b"),
    ("Peacock", r"\bpeacock\b"),
    ("Paramount+", r"\bparamount\+?\b"),
    ("YouTube", r"\byoutube\b|\bcaz[eé]tv\b|\bcanal\s+goat\b"),
    ("Eurovision Sport", r"\beurovision\s+sport\b|\bebu\b"),
    ("beIN Sports", r"\bbein\s+sports?\b"),
    ("StarzPlay / Thmanyah", r"\bstarzplay\b|\bthmanyah\b"),
    ("Alkass", r"\balkass\b"),
    ("Viaplay", r"\bviaplay\b"),
    ("Sport1 DE", r"\bsport1\b"),
    ("ServusTV / ORF", r"\bservustv\b|\borf\b"),
    ("RTL / ARD / ZDF", r"\brtl\+?\b|\bdas\s+erste\b|\bzdf\b|\bard\b"),
    ("BBC / ITV / Channel 4", r"\bbbc\b|\bitv\b|\bchannel\s+4\b|\bchannel\s+5\b"),
    ("Canal+ / L'Équipe", r"\bcanal\+\b|\bl['’][eé]quipe\b|\bfrance\.tv\b"),
    ("Movistar / RTVE", r"\bmovistar\b|\bteledeporte\b|\brtve\b"),
    ("Rai / Mediaset", r"\brai\s*(?:sport|play|[123])\b|\bmediaset\b|\btv8\b"),
    ("Premier Sports", r"\bpremier\s+sports?\b"),
    ("Setanta Sports", r"\bsetanta\b"),
    ("SABC / SportyTV", r"\bsabc\b|\bsportytv\b"),
    ("ABEMA (JP)", r"\babema\b"),
    ("TVer (JP)", r"\btver\b"),
    ("JioStar / DD Sports", r"\bjiostar\b|\bdd\s+sports\b"),
    ("Tubi / Pluto / Roku", r"\btubi\b|\bpluto\s+tv\b|\broku\b"),
    ("CBS Sports / Golazo", r"\bcbs\s+sports?\b|\bgolazo\b"),
    ("Destination Calcio", r"\bdestination\s+calcio\b"),
    ("CBC / TSN / Sportsnet", r"\bcbc\b|\btsn\b|\bsportsnet\b"),
    ("7plus / 9Now / SBS / TVNZ+", r"\b7plus\b|\b9now\b|\bsbs\b|\btvnz\b"),
    ("FIFA+ / NWSL+", r"\bfifa\+\b|\bnwsl\+\b"),
    ("LBA TV / VBTV", r"\blba\s+tv\b|\bvbtv\b"),
]


def _extract_channels(txt):
    found = []
    for label, pat in _CHANNEL_TAGS:
        if re.search(pat, txt, re.I):
            found.append(label)
        if len(found) >= 4:
            break
    return found


def _categorizza(full, is_it_flag):
    low = ascii_fold(full)
    if is_it_flag or any(k in low for k in ("serie a", "serie b", "coppa italia", "rai sport", "lba tv", "calcio e finanza", "digital-news", "mediaset")):
        return "IT"
    if re.search(r"\b(?:asia|japan|japanese|abema|tver|india|jiostar|dd sports|pakistan|ptv|bangladesh|indonesia|thailand|australia|new zealand|7plus|9now|tvnz)\b", low):
        return "ASIA"
    if re.search(r"\b(?:mena|saudi|qatar|uae|abu dhabi|dubai|thmanyah|starzplay|alkass|africa|sabc|sportytv|egypt|morocco|algeria|middle east)\b", low):
        return "MENA_AFRICA"
    if re.search(r"\b(?:nfl|nba|nhl|mlb|wnba|ncaa|cfp|super bowl|usa|u\.s\.|united states|canada|cbc|tsn|sportsnet|peacock|tubi|roku|pluto)\b", low):
        return "USA_CAN"
    if re.search(r"\b(?:champions league|europa league|conference league|premier league|laliga|bundesliga|ligue 1|euroleague|world cup|eurovision|ebu|biathlon|six nations|f1|motogp|viaplay|tnt sports|disney\+ uk)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("📡 Aggiorno Diritti TV (solo sport/streaming reali, traduzioni IT curate)...")

    sources = [
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/", False, False),
        ("Advanced Television", "https://advanced-television.com/feed/", False, False),
        ("SportsPro", "https://www.sportspro.com/feed/", False, True),
        ("SportBusiness", "https://www.sportbusiness.com/feed/", False, True),
        ("Sportcal", "https://www.sportcal.com/feed/", False, True),
        ("BroadcastPro ME", "https://www.broadcastprome.com/feed/", False, False),
        ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/", False, True),
        (
            "GN Streaming & Canali EU",
            "https://news.google.com/rss/search?q="
            + quote_plus(
                '(DAZN OR "Sky Sports" OR "TNT Sports" OR Eurosport OR "Discovery+" OR "HBO Max" OR "Disney+" OR "Prime Video" OR Viaplay OR "Eurovision Sport") '
                '(rights OR deal OR broadcast OR sublicence OR extends OR renews OR sale OR distribution) '
                '-site:awfulannouncing.com -site:frontofficesports.com -site:sportsmediawatch.com when:21d'
            )
            + "&hl=en-GB&gl=GB&ceid=GB:en",
            True,
            False,
        ),
        (
            "GN Streaming & Canali USA/Global",
            "https://news.google.com/rss/search?q="
            + quote_plus(
                '(Netflix OR "Apple TV" OR ESPN OR Peacock OR YouTube OR "CazéTV" OR ABEMA OR Thmanyah OR StarzPlay OR beIN OR "CBS Sports" OR Tubi OR Roku OR "Pluto TV" OR Setanta) '
                '(rights OR deal OR broadcast OR streaming OR "free-to-air" OR extends OR signs) '
                '(sport OR NFL OR NBA OR NHL OR MLB OR WNBA OR football OR soccer OR "Serie A" OR LaLiga OR Champions) '
                '-site:awfulannouncing.com -site:frontofficesports.com -site:sportsmediawatch.com when:21d'
            )
            + "&hl=en-US&gl=US&ceid=US:en",
            True,
            False,
        ),
        (
            "GN Digital-News IT",
            "https://news.google.com/rss/search?q="
            + quote_plus('site:digital-news.it ("diritti tv" OR DAZN OR "Sky Sport" OR Rai OR Mediaset OR NOW OR "Prime Video" OR "HBO Max") -Mengoni -Sanremo when:21d')
            + "&hl=it&gl=IT&ceid=IT:it",
            True,
            False,
        ),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 12, imp): (src, is_gn) for src, u, is_gn, imp in sources}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        src, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"] = (it["source"] or src) if is_gn else src
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=25), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        if it.get("_is_gn") and not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_RIGHTS_DOMAINS):
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        src_lbl = html_lib.unescape(it.get("source", "") or tail).strip().rstrip("-–—|• ")
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=350)
        full = f"{title} {desc_c}".strip()
        if _RIGHTS_SKIP_RE.search(f"{full} {url} {src_lbl}"):
            continue
        if not (_RIGHTS_RE.search(full) and _ACTUAL_SPORT_TERM_RE.search(full)):
            continue

        lang = detect_lang(title, url=url, source=src_lbl)
        canali = _extract_channels(full)
        is_it_flag = is_italia_news(title, strict=True) or "calcio e finanza" in src_lbl.lower() or "digital-news" in src_lbl.lower()
        cat = _categorizza(full, is_it_flag)
        score = (
            (55 if not it.get("_is_gn") else 0)
            + (20 if len(desc_c) >= 60 else 0)
            + (18 if canali else 0)
            + (12 if is_it_flag else 0)
        )
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": cat,
            "italia": is_it_flag,
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "canali": canali,
            "lingua": "IT" if lang == "it" else ("EN" if lang == "en" else "Tradotta IT"),
            "_score": score,
            "_is_it_orig": (lang == "it"),
            "_lang": lang,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        if not item.get("_is_it_orig"):
            orig_t = item["titolo"]
            tr_t = translate_text(orig_t, transl_cache, url=item["url"], source=item["fonte"])
            if tr_t != orig_t:
                item["titolo_orig"] = orig_t
                item["titolo"] = tr_t
                item["lingua"] = "Tradotta IT"
            else:
                item["lingua"] = "EN" if item["_lang"] == "en" else "IT"
        if item["riassunto"] and should_translate(item["riassunto"], url=item["url"], source=item["fonte"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache, url=item["url"], source=item["fonte"])
        translated.append(item)
        if len(translated) >= 85:
            break

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=7)
    picked, src_counts = [], defaultdict(int)
    for it in deduped:
        if src_counts[it["fonte"]] >= 8:
            continue
        src_counts[it["fonte"]] += 1
        picked.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked) >= 36:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked, max_fetch=28, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(picked), "notizie": picked})
    print(f"📡 Salvate {len(picked)} notizie Diritti TV in {OUTPUT_FILE}")
