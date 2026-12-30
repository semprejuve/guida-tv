import concurrent.futures
import html as html_lib
import re
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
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

OUTPUT_FILE = "diritti_tv.json"

# Solo veri accordi / diritti TV / streaming / lanci canali (include "to stream", "stream all", "expands")
RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|"
    r"acquisisce|acquisit[oiae]|acquist[ao]\w*|valuta\s+la\s+vendita|cessione|vendita|fusione|\bipo\b|"
    r"rinnov[ao]|proroga|in\s+chiaro|bando|asta|accordo\s+(?:tv|diritti|dazn|sky|mediaset|rai|bein|disney|netflix|prime|starzplay|thmanyah|onefootball)|"
    r"broadcast(?:ing)?\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|rights\s+deal|rights\s+tender|rights\s+renewal|"
    r"to\s+stream|will\s+stream|stream\s+all|to\s+broadcast|to\s+air|full\s+coverage|new\s+contract|"
    r"acquires?|secures?|strikes?\s+(?:.*?)deal|agrees?\s+(?:.*?)deal|wins?\s+rights|lands?\s+.*?rights|free-to-air|"
    r"exploring\s+.*?sale|potential\s+sale|launches?\s+.*?fast\s+channel|fast\s+channel|"
    r"droits\s+tv|droits\s+de\s+diffusion|diffuseur|en\s+clair|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos|adquiere|renovaci[óo]n|emisiones\s+en\s+abierto|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|grade\s+completa|übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:dazn|sky\s*sport\w*|rai\s*sport|eurosport|discovery\+?|sportitalia|supertennis|corriere\s+dello\s+sport|"
    r"cayo\s*tv|ge\s*tv|caz[ée]\s*tv|canal\s*goat|xsports|tvnz|tubi|plex|roku|abema|zee5|golazo|yahoo\s+sports\s+network|"
    r"disney\+?|netflix|prime\s+video|apple\s+tv|canal\+|bein\s+sports?|movistar|tnt\s+sports?|premier\s+sports?|onefootball|"
    r"sabc|supersport|dstv|sportytv|arryadia|on\s*sport|abu\s+dhabi\s+sports|dubai\s+sports|starzplay|thmanyah|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa(?:\s+(?:di\s+turchia|turca))?|s[üu]per\s*kupa|"
    r"champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|eredivisie|liga\s+mx|concacaf|"
    r"formula\s*1|f1\b|motogp|superbike|dakar|rally|wrc|nba|nfl|nhl|mlb|tennis|volley|superlega|rugby|hockey|pallamano|handball|cricket|mondiali|world\s+cup|coupes?\s+du\s+monde|afcon|coppa\s+d['’]africa|pluto\s*tv)\b",
    re.I,
)

# Blocca ascolti TV, film, sponsor non-TV, dati, carte, concerti, gossip, podcast e cronache match!
HARD_EXCLUDE_RE = re.compile(
    r"\b(?:ascolti|auditel|share\b|ratings?|viewership|viewers|quoten|fabelquoten|rekord|tagessieger|einschaltquoten|hype\s+mehr|"
    r"moana|vaiana|frozen|miss\s+marple|tatort|heute-?show|tagesschau|dsds|promi|bachelor|schlager|wetter|doku-?soap|reality\s*show|talkshow|krimi|silvester|traumschiff|weihnachtssingen|disney-?filme|"
    r"probabili\s+formazioni|pagelle|voti|moviola|fantacalcio|pronostico|quote\s+scommesse|best\s+bets|parlay|odds\b|bonus\s+bet|promo\s+code|"
    r"podcast|sporticast|data\s+viz|announcer\s+rankings?|hof\s+induction|snubs\b|sports\s+cards?|repacks?|concerts?|live\s+nation|cricviz|dataco|goalkeeper\.com|analytics\s+partner|team\s+sales|m&a\s+deals|"
    r"batte\s+\w+\s+e\s+vola\s+in\s+semifinale|il\s+programma\s+del\s+six\s+kings|directe\s+a\s+natale|christmas\s+day\s+on|what\s+.*?fans\s+can\s+expect|"
    r"emirates\s+signs|visa\s+enters|kit\s+deal|shirt\s+sponsor|fashion\s+sponsor|sponsorship|in\s+review:\s+the\s+sports\s+business)\b",
    re.I,
)

# Solo fonti di livello (no Mirror, no Orange, no Sports.fr, no Alsa'Sports)
TRUSTED_GN_DOMAINS = {
    "sportintv.eu", "calcioefinanza.it", "digital-news.it", "dday.it", "sporteconomy.it",
    "italiaoggi.it", "milanofinanza.it", "ilsole24ore.com", "reuters.com",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportbusiness.com", "sportcal.com",
    "isportconnect.com", "sportindustry.co.uk", "cordcuttersnews.com",
    "sportsmediawatch.com", "frontofficesports.com", "awfulannouncing.com", "sportico.com",
    "bbc.com", "bbc.co.uk", "theguardian.com", "variety.com",
    "lequipe.fr", "mediasportif.fr", "sportbuzzbusiness.fr",
    "dwdl.de", "digitalfernsehen.de", "quotenmeter.de",
    "mundoplus.tv", "2playbook.com", "palco23.com", "dazngroup.com",
    "mktesportivo.com", "maquinadoesporte.com.br", "broadcastprome.com",
    "techcentral.co.za", "mybroadband.co.za", "sportsmintmedia.com",
    "exchange4media.com", "thehindu.com", "channelnewsasia.com",
}

AUTHORITATIVE_MEDIA_KEYS = (
    "sport in tv", "calcio e finanza", "digital-news", "sporteconomy", "dday", "reuters", "sportspro",
    "sportbusiness", "sportcal", "broadband tv news", "advanced television", "isportconnect", "sport industry",
    "sports media watch", "front office sports", "awful announcing", "cord cutters", "sportico",
    "mundoplus", "2playbook", "palco23", "dazn", "dwdl", "digital fernsehen", "quotenmeter",
    "sportbuzzbusiness", "mediasportif", "mktesportivo", "máquina do esporte", "maquina do esporte",
    "broadcastpro", "techcentral", "mybroadband", "sportsmint", "l'équipe", "lequipe",
)


def _build_guide_channel_patterns():
    # NOTA: rimosso "\ba sports\b" nudo (matchava "a sports giant"!)
    return [
        ("ABEMA (JP)", r"\babema\b"), ("ZEE5 (IN)", r"\bzee5\b"),
        ("SABC Sport (ZA)", r"\bsabc\b"), ("SuperSport / DStv", r"\bsupersport\b|\bdstv\b"),
        ("SportyTV (Africa)", r"\bsportytv\b"), ("ON Sport (EG)", r"\bon\s*sport\b|\bon\s*time\s*sports?\b"),
        ("Arryadia (MA)", r"\barryadia\b"), ("Abu Dhabi / Dubai Sports", r"\babu\s+dhabi\s+sports?\b|\bdubai\s+sports?\b|\bsharjah\s+sports?\b"),
        ("StarzPlay / Thmanyah", r"\bstarzplay\b|\bthmanyah\b"),
        ("ANTV / GTV / iNews (ID)", r"\b(?:antv|gtv\s+sports|inews|kompas\s*tv)\b"),
        ("Tamasha / PTV / A Sports (PK)", r"\b(?:tamasha|tapmad|ptv\s*sports|ary\s+a\s+sports|a\s+sports\s+hd)\b"),
        ("DD Sports / WAVES (IN)", r"\b(?:dd\s*sports|waves\s*ott)\b"),
        ("T Sports (BD)", r"\bt\s*sports\b"), ("PPTV HD 36 (TH)", r"\bpptv\b"), ("mewatch (SG)", r"\bmewatch\b"),
        ("Qazsport / Varzish (Asia C.)", r"\b(?:qazsport|varzish)\b"),
        ("LiveModeTV (PT)", r"\blivemode\b"), ("CBS Sports Golazo", r"\bgolazo\b"),
        ("Yahoo Sports Network", r"\byahoo\s+sports\s+network\b"), ("Roku Sports", r"\broku\s+sports?\b"),
        ("Pluto TV / Tubi / Plex", r"\bpluto\s*tv|\btubi\b|\bplex\b"),
        ("Corriere dello Sport", r"\bcorriere\s+dello\s+sport\b"),
        ("ProSieben", r"\bprosieben\b|\bpro7\b"), ("RTL / ARD / ZDF", r"\brtl\b|\bard\b|\bzdf\b"),
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|italia|uk|de)?\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*play)\b"), ("Mediaset", r"\bmediaset|canale\s*5|italia\s*1\b"),
        ("Eurosport", r"\beurosport\b"), ("Discovery+ / HBO Max", r"\bdiscovery\s*\+|hbo\s*max\b"),
        ("Prime Video", r"\bprime\s+video\b"), ("Netflix", r"\bnetflix\b"), ("Disney+", r"\bdisney\s*\+"),
        ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"),
        ("Movistar+", r"\bmovistar\b"), ("RTVE / Teledeporte", r"\brtve|teledeporte\b"),
        ("CayoTV / GE TV / CazéTV / GOAT / Xsports", r"\bcayo\s*tv|\bge\s*tv|\bcaz[ée]\s*tv|\bcanal\s*goat|\bxsports\b"),
        ("Canal+", r"\bcanal\s*\+"), ("beIN Sports", r"\bbein\s*sports?\b"), ("ESPN", r"\bespn\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"), ("Premier Sports", r"\bpremier\s+sports?\b"),
        ("OneFootball", r"\bonefootball\b"), ("YouTube", r"\byoutube\b"),
    ]


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:indonesia|india|pakistan|bangladesh|myanmar|thailand|singapore|malaysia|korea|japan|giappone|kazakhstan|tajikistan|abema|zee5|antv|tamasha|tapmad|ptv\s*sports|dd\s*sports|t\s*sports|pptv|mewatch|qazsport|varzish)\b", low):
        return "ASIA"
    if re.search(r"\b(?:sabc|supersport|dstv|sportytv|arryadia|on\s*sport|abu\s+dhabi|dubai\s+sports|sharjah|alkass|starzplay|thmanyah|coppa\s+d['’]africa|afcon|caf\b|mena|medio\s+oriente|arabia|sud\s*africa|south\s+africa|egypt|morocco|algeria|uae|qatar|broadcastpro|techcentral|mybroadband)\b", low):
        return "MENA_AFRICA"
    if re.search(r"\b(?:brasil|brazil|argentina|mexico|méxico|caz[ée]\s*tv|canal\s*goat|xsports|ge\s*tv|tubi\s+m[ée]xico|globo|liga\s+mx|livemode|ffu)\b", low):
        return "LATAM"
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|corriere\s+dello\s+sport|rai\s+sport|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "digital-news", "sport in tv")):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|dakar|rally|superbike|sci|biathlon|tennis|nuoto|pallamano|handball|nba|nfl|nhl|mlb|pluto\s*tv|tubi|roku|plex|golazo|yahoo\s+sports)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|la\s*liga|bundesliga|ligue\s*1|hypermotion|supercoppa\s+turca|s[üu]per\s*kupa|uefa|fifa|mondiali|world\s+cup|concacaf)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna():
    now = now_roma()
    print("📰 Aggiorno Diritti Sportivi (qualità alta, zero ascolti, dedup post-traduzione)...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = load_transl_cache()

    rss_sources = [
        # Feed diretti autorevoli con riassunti veri!
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("SportsPro", "https://www.sportspro.com/feed/"),
        ("SportBusiness", "https://www.sportbusiness.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        ("iSportConnect", "https://www.isportconnect.com/feed/"),
        ("Sport Industry UK", "https://www.sportindustry.co.uk/feed/"),
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("Sport in TV", "https://www.sportintv.eu/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("SportBuzzBusiness FR", "https://www.sportbuzzbusiness.fr/feed/"),
        ("MundoPlus.tv ES", "https://www.mundoplus.tv/feed/"),
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("DIGITAL FERNSEHEN", "https://www.digitalfernsehen.de/feed/"),
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed/"),
        ("Cord Cutters News", "https://www.cordcuttersnews.com/feed/"),
        ("Sportico", "https://www.sportico.com/feed/"),
        ("Máquina do Esporte BR", "https://maquinadoesporte.com.br/feed/"),
        ("MktEsportivo BR", "https://www.mktesportivo.com/feed/"),
        ("BroadcastPro ME", "https://www.broadcastprome.com/feed/"),
        ("SportsMint Media", "https://sportsmintmedia.com/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
    ]
    gn_guide = [
        ("Google News CeF", "https://news.google.com/rss/search?q=" + quote_plus('site:calcioefinanza.it (diritti OR DAZN OR Sky OR Sportitalia OR Mediaset OR vendita) -ascolti -auditel when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "diritti sportivi" OR "valuta la vendita" OR "in chiaro") (DAZN OR Sky OR Rai OR Mediaset OR Prime OR Netflix OR Sportitalia OR "Corriere dello Sport") -ascolti -auditel when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('(site:advanced-television.com OR site:broadbandtvnews.com OR site:sportspro.com OR site:sportbusiness.com OR site:sportcal.com OR site:reuters.com) ("rights" OR "to stream" OR "sale" OR "deal") (LaLiga OR "Serie A" OR Premier OR Bundesliga OR "Ligue 1" OR DAZN OR ABEMA OR Disney OR Netflix OR UEFA OR NFL) when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('(site:lequipe.fr OR site:mediasportif.fr OR site:sportbuzzbusiness.fr) ("droits tv" OR "droits de diffusion" OR "en clair") when:21d') + "&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('(site:mundoplus.tv OR site:palco23.com OR site:2playbook.com) (DAZN OR Movistar OR RTVE OR CayoTV OR derechos OR LaLiga) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News MENA-Africa", "https://news.google.com/rss/search?q=" + quote_plus('(SABC OR SuperSport OR DStv OR SportyTV OR "ON Sport" OR Arryadia OR StarzPlay OR Thmanyah OR "Abu Dhabi Sports") (rights OR broadcast OR deal OR UEFA OR "Serie A" OR Bundesliga OR Supercopa) when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
        ("Google News Africa-ZA", "https://news.google.com/rss/search?q=" + quote_plus('(site:techcentral.co.za OR site:mybroadband.co.za) (DStv OR SuperSport OR SABC OR Canal+ OR UEFA OR FIFA) when:30d') + "&hl=en-ZA&gl=ZA&ceid=ZA:en"),
        ("Google News ASIA-Rights", "https://news.google.com/rss/search?q=" + quote_plus('(ABEMA OR ZEE5 OR "DD Sports" OR Tamasha OR tapmad OR "PPTV HD" OR Qazsport OR Varzish) ("rights" OR "free-to-air" OR "broadcast" OR "deal") when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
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

    cutoff_dt, future_limit = now - timedelta(days=25), now + timedelta(days=1)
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
        if HARD_EXCLUDE_RE.search(full):
            continue
        if not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        is_it_orig = looks_italian(title)
        score = (0 if it.get("_is_gn") else 60) + (30 if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS) else 0) + (20 if is_it_orig else 0) + (30 if len(desc_c) >= 60 else (10 if desc_c else 0))
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": src_lbl, "categoria": _categorizza_diritti_news(full, src_lbl),
            "italia": is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "canali": matched_chs[:4], "lingua": "IT" if is_it_orig else "Tradotta IT",
            "_score": score, "_is_it_orig": is_it_orig,
        })

    # Preferisci sempre i feed diretti inglesi/italiani con vera anteprima rispetto alle copie GN!
    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated = []
    seen_u = set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        translated.append(item)
        if len(translated) >= 130:
            break

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=7)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in deduped[:60]]

    # Decodifica URL e recupera anteprima reale per tutti i riassunti mancanti!
    enrich_missing_summaries(results, max_fetch=30, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi pulite in {OUTPUT_FILE}")
