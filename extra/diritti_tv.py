import concurrent.futures
import html as html_lib
import re
from datetime import timedelta
from urllib.parse import quote_plus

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

OUTPUT_FILE = "diritti_tv.json"

RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|"
    r"acquisisce|acquisit[oiae]|acquist[ao]\w*|compra\w*|valuta\s+la\s+vendita|vendita|fusione|\bipo\b|"
    r"rinnov[ao]|in\s+chiaro|bando|asta|accordo|ascolti\s+tv|auditel|streaming\s+sportivo|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|rights\s+deal|acquires?|secures?|buys?|sale|merger|extends?|renews?|tender|free-to-air|fast\s+channel|pluto\s*tv|roku\s+channel|"
    r"droits\s+tv|droits\s+de\s+diffusion|diffuseur|en\s+clair|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos|adquiere|compra|acuerdo|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte|quoten|partnership|siaran\s+langsung|hak\s+siar)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:dazn|sky\s*sport\w*|rai\s*sport|eurosport|discovery\+?|sportitalia|supertennis|corriere\s+dello\s+sport|"
    r"cayo\s*tv|ge\s*tv|caz[ée]\s*tv|canal\s*goat|xsports|tvnz|tubi|plex|roku|abema|zee5|golazo|yahoo\s+sports\s+network|"
    r"antv|gtv|inews|kompas\s*tv|tamasha|tapmad|ptv\s*sports|a\s*sports|dd\s*sports|waves|t\s*sports|pptv|mewatch|qazsport|varzish|livemode|fandango|"
    r"sabc|supersport|dstv|sportytv|arryadia|on\s*sport|on\s*time\s*sports|abu\s+dhabi\s+sports|dubai\s+sports|sharjah\s+sports|alkass|starzplay|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa(?:\s+(?:di\s+turchia|turca))?|s[üu]per\s*kupa|"
    r"champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|eredivisie|liga\s+mx|concacaf|"
    r"formula\s*1|f1\b|motogp|superbike|dakar|rally|wrc|nba|nfl|nhl|mlb|tennis|volley|superlega|rugby|hockey|world\s+juniors?|pallamano|handball|cricket|olimpi|mondiali|afcon|caf\b|pluto\s*tv|sport\w*)\b",
    re.I,
)

REAL_SPORT_GUARD_RE = re.compile(
    r"\b(?:sport\w*|fu[ßs]ball|soccer|calcio|football|basket\w*|volley\w*|pallavolo|handball|pallamano|tennis|"
    r"formula\s*1|f1\b|formel\s*1|motogp|superbike|dakar|rally|nba|nfl|nhl|mlb|bundesliga|serie\s*[ab]|eredivisie|"
    r"premier\s+league|laliga|ligue\s*1|liga\s+mx|champions\s+league|europa\s+league|uefa|fifa|caf\b|afcon|olimpi\w*|olympia|"
    r"biathlon|sci\b|ski\b|boxe|boxen|darts|snooker|cricket|rugby|eishockey|hockey|dazn|abema|zee5|tamasha|antv|gtv|pptv|espn|bein|eurosport|supersport|sabc|caz[ée]\s*tv|canal\s*goat|xsports|golazo)\b",
    re.I,
)

BAD_NEWS_RE = re.compile(
    r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|fantacalcio|pronostico|quote\s+scommesse|best\s+bets|parlay|prop\s+bets|odds\b|"
    r"codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|prova\s+gratuit\w*|free\s+trial|paywall|abbonati\s+ora|"
    r"masterchef|sanremo|x\s*factor|tatort|heute-?show|tagesschau|dsds|promi|bachelor|schlager|wetter|doku-?soap|reality\s*show|talkshow|krimi|silvester|traumschiff)\b",
    re.I,
)

TRUSTED_GN_DOMAINS = {
    "sportintv.eu", "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it",
    "italiaoggi.it", "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "rainews.it", "sky.it", "sportitalia.it", "tvblog.it", "davidemaggio.it",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportbusiness.com", "sportcal.com",
    "isportconnect.com", "sportindustry.co.uk", "cordcuttersnews.com",
    "sportsmediawatch.com", "frontofficesports.com", "awfulannouncing.com", "sportico.com", "reuters.com",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "espn.com", "variety.com", "nfl.com",
    "lequipe.fr", "mediasportif.fr", "sportbuzzbusiness.fr", "rmcsport.bfmtv.com",
    "dwdl.de", "digitalfernsehen.de", "quotenmeter.de", "sport1.de", "ran.de", "prosieben.de",
    "larazon.es", "mundoplus.tv", "2playbook.com", "palco23.com", "dazn.com", "dazngroup.com",
    "marca.com", "as.com", "mundodeportivo.com", "sport.es", "elpais.com", "elmundo.es",
    "mktesportivo.com", "maquinadoesporte.com.br", "globo.com",
    "broadcastprome.com", "techcentral.co.za", "mybroadband.co.za",
    "indiantelevision.com", "sportsmintmedia.com", "rogerssportsandmedia.com",
    "abema.tv", "times.abema.tv", "zee5.com", "cbssports.com", "yahoo.com", "sports.yahoo.com",
    "bolasport.com", "kompas.com", "detik.com", "tribunnews.com", "inews.id",
    "geosuper.tv", "arynews.tv", "dawn.com", "nation.com.pk",
    "exchange4media.com", "afaqs.com", "thehindu.com", "sportstar.thehindu.com",
    "thedailystar.net", "bangkokpost.com", "channelnewsasia.com", "qazsporttv.kz",
}

AUTHORITATIVE_MEDIA_KEYS = (
    "sport in tv", "calcio e finanza", "digital-news", "sporteconomy", "dday", "reuters", "sportspro",
    "sportbusiness", "sportcal", "broadband tv news", "advanced television", "isportconnect", "sport industry",
    "sports media watch", "front office sports", "awful announcing", "cord cutters", "sportico",
    "mundoplus", "2playbook", "palco23", "la razón", "la razon", "dazn", "corriere dello sport",
    "dwdl", "digital fernsehen", "quotenmeter", "sportbuzzbusiness", "mediasportif",
    "mktesportivo", "máquina do esporte", "maquina do esporte", "broadcastpro", "techcentral", "mybroadband",
    "sportsmint", "indian television", "abema", "bolasport", "kompas", "geo super", "dawn", "exchange4media", "daily star",
)


def _build_guide_channel_patterns():
    return [
        ("ABEMA (JP)", r"\babema\b"), ("ZEE5 (IN)", r"\bzee5\b"),
        ("SABC Sport (ZA)", r"\bsabc\b"), ("SuperSport / DStv", r"\bsupersport\b|\bdstv\b"),
        ("SportyTV (Africa)", r"\bsportytv\b"), ("ON Sport (EG)", r"\bon\s*sport\b|\bon\s*time\s*sports?\b"),
        ("Arryadia (MA)", r"\barryadia\b"), ("Abu Dhabi / Dubai Sports", r"\babu\s+dhabi\s+sports?\b|\bdubai\s+sports?\b|\bsharjah\s+sports?\b"),
        ("ANTV / GTV / iNews (ID)", r"\b(?:antv|gtv|inews|kompas\s*tv)\b"),
        ("Tamasha / PTV / A Sports (PK)", r"\b(?:tamasha|tapmad|ptv\s*sports|a\s*sports)\b"),
        ("DD Sports / WAVES (IN)", r"\b(?:dd\s*sports|waves\s*ott)\b"),
        ("T Sports (BD)", r"\bt\s*sports\b"), ("PPTV HD 36 (TH)", r"\bpptv\b"), ("mewatch (SG)", r"\bmewatch\b"),
        ("Qazsport / Varzish (Asia C.)", r"\b(?:qazsport|varzish)\b"),
        ("LiveModeTV (PT)", r"\blivemode\b"), ("Fandango at Home (US)", r"\bfandango\b"),
        ("CBS Sports Golazo", r"\bgolazo\b"), ("Yahoo Sports Network", r"\byahoo\s+sports\s+network\b"),
        ("Roku Sports", r"\broku\b"), ("Pluto TV / Tubi / Plex", r"\bpluto\s*tv|\btubi\b|\bplex\b"),
        ("Corriere dello Sport", r"\bcorriere\s+dello\s+sport\b"),
        ("ProSieben", r"\bprosieben\b|\bpro7\b"), ("RTL / ARD / ZDF", r"\brtl\b|\bard\b|\bzdf\b"),
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|italia|uk|de)?\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*play)?\b"), ("Mediaset", r"\bmediaset|canale\s*5|italia\s*1|cuatro|be\s*mad\b"),
        ("TV8", r"\btv8\b"), ("Eurosport", r"\beurosport\b"), ("Discovery+ / HBO Max", r"\bdiscovery\s*\+|hbo\s*max|wbd\b"),
        ("Prime Video", r"\bprime\s+video\b"), ("Netflix", r"\bnetflix\b"), ("Disney+", r"\bdisney\s*\+"),
        ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"),
        ("Movistar+", r"\bmovistar\b"), ("RTVE / Teledeporte", r"\brtve|teledeporte\b"),
        ("CayoTV / GE TV / CazéTV / GOAT / Xsports", r"\bcayo\s*tv|\bge\s*tv|\bcaz[ée]\s*tv|\bcanal\s*goat|\bxsports\b"),
        ("Canal+", r"\bcanal\s*\+"), ("beIN Sports", r"\bbein\s*sports?\b"), ("ESPN", r"\bespn\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"), ("ČT sport / iVysílání", r"\b(?:čt|ct)\s*sport|ivys[íi]l[áa]n[íi]\b"),
        ("TVNZ+", r"\btvnz\+?"), ("TSN / Sportsnet", r"\btsn\b|\bsportsnet\b"), ("YouTube", r"\byoutube\b"),
    ]


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:indonesia|india|pakistan|bangladesh|myanmar|thailand|singapore|malaysia|korea|japan|kazakhstan|tajikistan|uzbekistan|abema|zee5|antv|gtv|inews|kompas|tamasha|tapmad|ptv\s*sports|a\s*sports|dd\s*sports|waves|t\s*sports|pptv|mewatch|qazsport|varzish)\b", low):
        return "ASIA"
    if re.search(r"\b(?:sabc|supersport|dstv|sportytv|arryadia|on\s*sport|on\s*time\s*sports?|abu\s+dhabi\s+sports?|dubai\s+sports?|sharjah\s+sports?|alkass|starzplay|afcon|caf\b|mena|africa|egypt|morocco|algeria|south\s+africa|uae|qatar|broadcastpro|techcentral|mybroadband)\b", low):
        return "MENA_AFRICA"
    if re.search(r"\b(?:brasil|brazil|argentina|mexico|méxico|caz[ée]\s*tv|canal\s*goat|xsports|ge\s*tv|tubi\s+m[ée]xico|globo|liga\s+mx|m[áa]quina\s+do\s+esporte|mktesportivo)\b", low):
        return "LATAM"
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|corriere\s+dello\s+sport|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|auditel|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "digital-news", "sport in tv")):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|dakar|rally|superbike|olimpiad|sci|biathlon|tennis|nuoto|atletica|scherma|nhl|hockey|world\s+juniors?|pallamano|handball|nba|nfl|pluto\s*tv|tubi|roku|plex|prosieben|golazo|yahoo\s+sports)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|supercoppa\s+turca|s[üu]per\s*kupa|uefa|fifa|mondiali)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna():
    now = now_roma()
    print("📰 Aggiorno sezione Diritti Sportivi (globale)...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = load_transl_cache()

    rss_sources = [
        # Italia
        ("Sport in TV", "https://www.sportintv.eu/feed/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        ("Digital-News", "https://www.digital-news.it/rss/"),
        # Europa (DE / FR / ES / UK)
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("DIGITAL FERNSEHEN", "https://www.digitalfernsehen.de/feed/"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("SportBuzzBusiness FR", "https://www.sportbuzzbusiness.fr/feed/"),
        ("MundoPlus.tv ES", "https://www.mundoplus.tv/feed/"),
        ("Sport Industry UK", "https://www.sportindustry.co.uk/feed/"),
        # Globale Business & Rights
        ("SportsPro", "https://www.sportspro.com/feed/"),
        ("SportBusiness", "https://www.sportbusiness.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        ("iSportConnect", "https://www.isportconnect.com/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
        # Nord America & FAST
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed/"),
        ("Cord Cutters News", "https://www.cordcuttersnews.com/feed/"),
        ("Sportico", "https://www.sportico.com/feed/"),
        # Sud America / Brasile
        ("Máquina do Esporte BR", "https://maquinadoesporte.com.br/feed/"),
        ("MktEsportivo BR", "https://www.mktesportivo.com/feed/"),
        # MENA & Asia
        ("BroadcastPro ME", "https://www.broadcastprome.com/feed/"),
        ("Indian Television", "https://www.indiantelevision.com/feed"),
        ("SportsMint Media", "https://sportsmintmedia.com/feed/"),
    ]
    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "diritti sportivi" OR "valuta la vendita" OR vendita OR acquisisce) (DAZN OR Sky OR Rai OR Mediaset OR Prime OR Netflix OR Eurosport OR Sportitalia OR "Corriere dello Sport") when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News SportInTV", "https://news.google.com/rss/search?q=" + quote_plus('site:sportintv.eu when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News CeF", "https://news.google.com/rss/search?q=" + quote_plus('site:calcioefinanza.it (diritti OR DAZN OR Sky OR streaming OR vendita OR ascolti) when:14d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News DE-TV", "https://news.google.com/rss/search?q=" + quote_plus('(ProSieben OR ZDF OR ARD OR RTL OR DAZN) (Handball OR Übertragungsrechte OR "Sportrechte" OR Bundesliga OR WM) when:21d') + "&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ASIA-Rights", "https://news.google.com/rss/search?q=" + quote_plus('(ABEMA OR ZEE5 OR "DD Sports" OR WAVES OR Tamasha OR tapmad OR "PTV Sports" OR ANTV OR GTV OR iNews OR "PPTV HD" OR mewatch OR Qazsport OR Varzish OR "T Sports") ("rights" OR "free-to-air" OR "broadcast" OR "deal" OR "hak siar" OR "free") when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
        ("Google News MENA-Africa", "https://news.google.com/rss/search?q=" + quote_plus('(SABC OR SuperSport OR DStv OR SportyTV OR "ON Sport" OR Arryadia OR "Abu Dhabi Sports" OR "Dubai Sports" OR StarzPlay OR beIN) (rights OR free OR broadcast OR deal OR UEFA OR Bundesliga OR Supercopa) when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
        ("Google News Africa-ZA", "https://news.google.com/rss/search?q=" + quote_plus('(site:techcentral.co.za OR site:mybroadband.co.za) (DStv OR SuperSport OR SABC OR Canal+ OR sport OR UEFA OR FIFA) when:30d') + "&hl=en-ZA&gl=ZA&ceid=ZA:en"),
        ("Google News LATAM-Rights", "https://news.google.com/rss/search?q=" + quote_plus('(CazéTV OR "Canal GOAT" OR Xsports OR "GE TV" OR Tubi OR "FOX Deportes") (direitos OR derechos OR gratis OR grátis OR rights OR deal OR Bundesliga OR NFL OR "Liga MX") when:21d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419"),
        ("Google News Turca-CdS", "https://news.google.com/rss/search?q=" + quote_plus('("Supercoppa turca" OR "Supercoppa di Turchia" OR "Süper Kupa") ("Corriere dello Sport" OR diretta OR streaming OR diritti OR YouTube OR "ON Sport") when:30d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN OR Movistar OR RTVE OR CayoTV OR Cuatro) ("derechos tv" OR "derechos audiovisuales" OR Dakar OR NFL) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News ES-Media", "https://news.google.com/rss/search?q=" + quote_plus('(site:mundoplus.tv OR site:palco23.com OR site:2playbook.com OR site:larazon.es) (DAZN OR Movistar OR derechos OR Dakar OR emisiones) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('("broadcast rights" OR "media rights" OR "rights deal" OR "free-to-air") (DAZN OR ABEMA OR Sky OR ESPN OR Netflix OR Disney OR TNT OR Formula 1 OR UEFA OR NFL OR TSN) when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR "Ligue 1" OR NFL) when:21d') + "&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News FAST", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR Tubi OR Plex OR Roku OR "Yahoo Sports Network" OR "FAST channel") (sport OR sports OR diritti OR rights OR streaming OR NFL) when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 10, False): src for src, u in rss_sources + gn_guide}
    done, _ = concurrent.futures.wait(futs, timeout=50)
    for fut in done:
        src = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"] = it["source"] or src
                it["_is_gn"] = src.startswith("Google News")
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=30), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        if it.get("_is_gn") and not trusted_source(it.get("source_url", ""), src_lbl, TRUSTED_GN_DOMAINS):
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=360)
        full = f"{title} {desc_c}".strip()
        if BAD_NEWS_RE.search(title) or not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full) or not REAL_SPORT_GUARD_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        is_it_orig = looks_italian(title)
        score = (0 if it.get("_is_gn") else 45) + (30 if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS) else 0) + (15 if is_it_orig else 0) + (25 if len(desc_c) >= 60 else (10 if desc_c else 0))
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": src_lbl, "categoria": _categorizza_diritti_news(full, src_lbl),
            "italia": is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "canali": matched_chs[:4], "lingua": "IT" if is_it_orig else "Tradotta IT",
            "_score": score, "_is_it_orig": is_it_orig, "_toks": title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 5 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)

    selected.sort(key=lambda x: x["ts"], reverse=True)
    results = []
    for item in selected[:90]:
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})
    enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi in {OUTPUT_FILE}")
