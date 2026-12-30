import concurrent.futures
import html as html_lib
import re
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

OUTPUT_FILE = "diritti_tv.json"

RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|"
    r"acquisisce|acquisit[oiae]|acquist[ao]\w*|valuta\s+la\s+vendita|cessione|vendita|fusione|\bipo\b|"
    r"rinnov[ao]|proroga|in\s+chiaro|bando|asta|accordo\s+(?:tv|diritti|dazn|sky|mediaset|rai|bein|disney|netflix|prime|starzplay|thmanyah|onefootball)|"
    r"broadcast(?:ing)?\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|rights\s+deal|rights\s+tender|rights\s+renewal|"
    r"to\s+stream|will\s+stream|stream\s+all|to\s+broadcast|to\s+air|full\s+coverage|new\s+contract|"
    r"acquires?|secures?|strikes?\s+(?:.*?)(?:deal|partnership)|agrees?\s+(?:.*?)(?:deal|rights)|wins?\s+rights|lands?\s+.*?rights|free-to-air|"
    r"exploring\s+.*?sale|potential\s+sale|strategic\s+options|launches?\s+.*?fast\s+channel|fast\s+channel|"
    r"droits\s+tv|droits\s+de\s+diffusion|diffuseur|en\s+clair|retransmission|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos|adquiere|renovaci[óo]n|emisiones\s+en\s+abierto|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|grade\s+completa|prawa\s+tv|prawa\s+transmisyjne|uitzendrechten|"
    r"übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:dazn|sky\s*sport\w*|rai\s*sport|eurosport|discovery\+?|hbo\s*max|sportitalia|supertennis|corriere\s+dello\s+sport|lba\s*tv|lab\s+channel|vbtv|eurovision\s+sport|"
    r"cayo\s*tv|ge\s*tv|caz[ée]\s*tv|canal\s*goat|xsports|tvnz|tubi|plex|roku|abema|tver|zee5|vidio|waves\s*ott|golazo|yahoo\s+sports\s+network|"
    r"disney\+?|netflix|prime\s+video|apple\s+tv|canal\+|ligue\s*1\+|bein\s+sports?|alkass|movistar|tnt\s+sports?|premier\s+sports?|onefootball|"
    r"ziggo\s*sport|play\s*sports|polsat\s*sport|eleven\s+sports|go3\s*sport|setanta|viaplay|v\s*sport|tv4\s*sport|s[ýy]n\s*sport|"
    r"arena\s*(?:sport|premium)|sport\s*klub|digi\s*sport|prima\s*sport|nova\s*sports?|magenta\s*sport|s\s*sport|trt\s*spor|sportdigital|dyn\b|"
    r"sabc|supersport|dstv|sportytv|arryadia|on\s*sport|abu\s+dhabi\s+sports|dubai\s+sports|starzplay|thmanyah|sport\s*tv|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa(?:\s+(?:di\s+turchia|turca))?|s[üu]per\s*kupa|s[üu]per\s*lig|"
    r"champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|eredivisie|liga\s+mx|concacaf|"
    r"formula\s*1|f1\b|motogp|superbike|dakar|rally|wrc|nba|nfl|nhl|mlb|wnba|tennis|volley|superlega|rugby|hockey|pallamano|handball|cricket|mondiali|world\s+cup|coupes?\s+du\s+monde|afcon|coppa\s+d['’]africa|pluto\s*tv)\b",
    re.I,
)

# Whitelist obbligatoria sui feed generalisti tedeschi/polacchi/olandesi (zero Helene Fischer / Vaiana 2 / Cuba!)
GENERAL_TV_FEED_NAMES = {"DWDL.de", "DIGITAL FERNSEHEN", "SatKurier Media", "DDay.it", "Telecompaper", "Cord Cutters News"}
MUST_BE_SPORTS_RE = re.compile(
    r"\b(?:sport|dazn|sky\s*sport|sport1|eurosport|magentasport|dyn\b|sportdigital|bein|canal\+|polsat\s*sport|eleven\s*sports|"
    r"ziggo\s*sport|viaplay|tvp\s*sport|bundesliga|champions\s+league|europa\s+league|premier\s+league|laliga|la\s*liga|ligue\s*1|"
    r"serie\s*a|nfl|nba|nhl|mlb|formula\s*1|f1\b|motogp|darts|wm\b|olympi|handball|basketball|eishockey|volley|tenis|tennis|rugby|wintersport|biathlon|ski)\b",
    re.I,
)

HARD_EXCLUDE_RE = re.compile(
    r"\b(?:ascolti|auditel|share\b|ratings?|viewership|viewers|quoten|fabelquoten|rekord|tagessieger|einschaltquoten|hype\s+mehr|"
    r"moana|vaiana|frozen|miss\s+marple|tatort|heute-?show|tagesschau|dsds|promi|bachelor|schlager|wetter|doku-?soap|reality\s*show|talkshow|krimi|silvester|traumschiff|weihnachtssingen|disney-?filme|helene\s+fischer|jauch|horst\s+lichter|harry\s+potter|south\s+park|kevin\s+sam\s+w\s+domu|"
    r"probabili\s+formazioni|pagelle|voti|moviola|fantacalcio|pronostico|quote\s+scommesse|best\s+bets|parlay|odds\b|bonus\s+bet|promo\s+code|"
    r"podcast|sporticast|data\s+viz|announcer\s+rankings?|hof\s+induction|snubs\b|sports\s+cards?|repacks?|concerts?|live\s+nation|cricviz|dataco|goalkeeper\.com|analytics\s+partner|team\s+sales|m&a\s+deals|"
    r"kuba|cuba|angriff|militär|trump\b|biden\b|election|"
    r"batte\s+\w+\s+e\s+vola\s+in\s+semifinale|il\s+programma\s+del\s+six\s+kings|directe\s+a\s+natale|christmas\s+day\s+on|what\s+.*?fans\s+can\s+expect|"
    r"emirates\s+signs|visa\s+enters|kit\s+deal|shirt\s+sponsor|fashion\s+sponsor|sponsorship|in\s+review:\s+the\s+sports\s+business)\b",
    re.I,
)

# Fonti approvate (Tier 1 EN globali, Tier 1 IT, locali di qualità abbinati a channels.yaml)
TRUSTED_GN_DOMAINS = {
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportbusiness.com", "sportcal.com",
    "frontofficesports.com", "sportsmediawatch.com", "awfulannouncing.com", "sportico.com", "telecompaper.com",
    "sportsvideo.org", "isportconnect.com", "sportindustry.co.uk", "cordcuttersnews.com", "nytimes.com",
    "reuters.com", "bbc.com", "bbc.co.uk", "theguardian.com", "variety.com",
    "simonesalvador.it", "digital-news.it", "calcioefinanza.it", "sportintv.eu", "sporteconomy.it",
    "dday.it", "italiaoggi.it", "milanofinanza.it", "ilsole24ore.com",
    "lequipe.fr", "mediasportif.fr", "sportbuzzbusiness.fr", "ecofoot.fr", "rmcsport.bfmtv.com",
    "dwdl.de", "digitalfernsehen.de", "quotenmeter.de",
    "mundoplus.tv", "2playbook.com", "palco23.com", "dazngroup.com",
    "totaaltv.nl", "satkurier.pl", "abola.pt",
    "mktesportivo.com", "maquinadoesporte.com.br", "broadcastprome.com",
    "techcentral.co.za", "mybroadband.co.za", "sportsmintmedia.com",
    "exchange4media.com", "thehindu.com", "channelnewsasia.com",
}

# Punteggio fonte + priorità esplicita INGLESE > ITALIANO > altre lingue locali
_TIER_1_EN = ("sportspro", "sportbusiness", "sportcal", "broadband tv news", "advanced television", "reuters", "the athletic")
_TIER_2_EN = ("front office sports", "sports media watch", "awful announcing", "sportico", "telecompaper", "sports video group", "isportconnect", "sport industry", "broadcastpro", "techcentral", "mybroadband", "sportsmint")
_TIER_1_IT = ("digital-news", "simone salvador", "sportinmedia", "calcio e finanza", "sporteconomy", "sport in tv")
_TIER_LOCAL = ("dwdl", "digital fernsehen", "mundoplus", "palco23", "2playbook", "mediasportif", "sportbuzzbusiness", "satkurier", "totaal tv", "l'équipe", "lequipe", "rmc sport", "maquina do esporte", "máquina do esporte", "mktesportivo")

_LANG_PRIORITY = {"en": 120, "it": 75, "de": 35, "es": 35, "nl": 32, "pl": 32, "fr": 28, "pt": 25, "other": 20}


def _build_guide_channel_patterns():
    return [
        ("ABEMA (JP)", r"\babema\b"), ("TVer (JP)", r"\btver\b"), ("ZEE5 (IN)", r"\bzee5\b"),
        ("SABC Sport (ZA)", r"\bsabc\b"), ("SuperSport / DStv", r"\bsupersport\b|\bdstv\b"),
        ("SportyTV (Africa)", r"\bsportytv\b"), ("ON Sport (EG)", r"\bon\s*sport\b|\bon\s*time\s*sports?\b"),
        ("Arryadia (MA)", r"\barryadia\b"), ("Abu Dhabi / Dubai Sports", r"\babu\s+dhabi\s+sports?\b|\bdubai\s+sports?\b|\bsharjah\s+sports?\b"),
        ("Alkass (QA)", r"\balkass\b"), ("StarzPlay / Thmanyah", r"\bstarzplay\b|\bthmanyah\b"),
        ("ANTV / GTV / Vidio (ID)", r"\b(?:antv|gtv\s+sports|inews|kompas\s*tv|vidio)\b"),
        ("Tamasha / PTV / A Sports (PK)", r"\b(?:tamasha|tapmad|ptv\s*sports|ary\s+a\s+sports|a\s+sports\s+hd)\b"),
        ("DD Sports / WAVES (IN)", r"\b(?:dd\s*sports|waves\s*ott)\b"),
        ("T Sports (BD)", r"\bt\s*sports\b"), ("PPTV HD 36 (TH)", r"\bpptv\b"), ("mewatch (SG)", r"\bmewatch\b"),
        ("Qazsport / Varzish (Asia C.)", r"\b(?:qazsport|varzish)\b"),
        ("LiveModeTV (PT)", r"\blivemode\b"), ("CBS Sports Golazo", r"\bgolazo\b"),
        ("Yahoo Sports Network", r"\byahoo\s+sports\s+network\b"), ("Roku Sports", r"\broku\s+sports?\b"),
        ("Pluto TV / Tubi / Plex", r"\bpluto\s*tv|\btubi\b|\bplex\b"),
        ("Polsat / Eleven PL", r"\bpolsat\s*sport|\beleven\s*(?:sports|extra)\b"),
        ("Ziggo / Play Sports", r"\bziggo\s*sport|\bplay\s*sports\b"),
        ("Arena Sport / SportKlub", r"\barena\s*(?:sport|premium)|\bsport\s*klub\b"),
        ("Digi / Prima Sport (RO)", r"\bdigi\s*sport|\bprima\s*sport\b"),
        ("Go3 / Setanta", r"\bgo3\s*sport|\bsetanta\b"),
        ("Corriere dello Sport", r"\bcorriere\s+dello\s+sport\b"),
        ("ProSieben / RTL / ARD / ZDF", r"\bprosieben\b|\bpro7\b|\brtl\b|\bard\b|\bzdf\b"),
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|italia|uk|de)?\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*play)\b"), ("Mediaset", r"\bmediaset|canale\s*5|italia\s*1\b"),
        ("Eurosport", r"\beurosport\b"), ("Discovery+ / HBO Max", r"\bdiscovery\s*\+|hbo\s*max\b"),
        ("Prime Video", r"\bprime\s+video\b"), ("Netflix", r"\bnetflix\b"), ("Disney+", r"\bdisney\s*\+"),
        ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"),
        ("LBA TV / LaB Channel", r"\blba\s*tv|\blab\s+channel\b"), ("Eurovision Sport", r"\beurovision\s+sport\b"),
        ("Movistar+", r"\bmovistar\b"), ("RTVE / Teledeporte", r"\brtve|teledeporte\b"),
        ("CayoTV / GE TV / CazéTV / GOAT / Xsports", r"\bcayo\s*tv|\bge\s*tv|\bcaz[ée]\s*tv|\bcanal\s*goat|\bxsports\b"),
        ("Canal+ / Ligue 1+", r"\bcanal\s*\+|\bligue\s*1\+\b"), ("beIN Sports", r"\bbein\s*sports?\b"),
        ("ESPN", r"\bespn\b"), ("TNT Sports", r"\btnt\s+sports?\b"), ("Premier Sports", r"\bpremier\s+sports?\b"),
        ("OneFootball", r"\bonefootball\b"), ("Sport TV (PT)", r"\bsport\s*tv\b"),
        ("Viaplay / TV4 / Sýn Sport", r"\bviaplay\b|\btv4\s*sport|\bs[ýy]n\s*sport\b"),
    ]


def _event_sig(item):
    """Firma semantica (competizione + broadcaster/entità + sotto-tema) per fondere EN/FR/ES/PT/IT nello stesso cluster."""
    low = ascii_fold(f"{item.get('titolo_orig') or ''} {item.get('titolo') or ''}")
    comp = ""
    for k, pat in (
        ("ligue1", r"\bligue\s*1\b"), ("laliga", r"\bla\s*liga\b|\blaliga\b"), ("seriea", r"\bserie\s*a\b"),
        ("premier", r"\bpremier\s+league\b"), ("bundesliga", r"\bbundesliga\b"), ("ucl", r"\bchampions\s+league\b"),
        ("coppaitalia", r"\bcoppa\s+italia\b"), ("supercoppa", r"\bsupercoppa\b"),
        ("worldcup", r"\bmondial[ei]\b|\bworld\s+cup\b|\bcoupes?\s+du\s+monde\b"),
        ("afcon", r"\bcoppa\s+d['’]africa\b|\bafcon\b"), ("nfl", r"\bnfl\b"), ("nba", r"\bnba\b"),
        ("f1", r"\bf1\b|\bformula\s*1\b"), ("handball", r"\bpallamano\b|\bhandball\b"),
    ):
        if re.search(pat, low):
            comp = k
            break
    # Tema DAZN vendita / IPO / partnership
    if re.search(r"\bdazn\b", low) and re.search(r"\b(?:vendit|sale|ipo|fusion|merger|partnership|opzioni\s+strategiche|strategic\s+options)\b", low):
        return ("dazn", "sale_ipo")
    # Tema Ligue 1 + beIN / contestazione / Senato
    if comp == "ligue1" and re.search(r"\bbein\b", low):
        if re.search(r"\b(?:contest|reexam|riesam|revision|senat|senato|audition|udienz|labrune|bramly)\b", low):
            return ("ligue1", "bein_dispute")
        return ("ligue1", "bein_deal")
    if comp and item.get("canali"):
        ch_main = sorted(item["canali"])[0].lower().split()[0]
        if comp == "worldcup" and "netflix" in low:
            return ("worldcup", "netflix_us")
        if comp == "afcon" and "sportitalia" in low:
            return ("afcon", "sportitalia")
        if comp == "laliga" and ("disney+" in low or "premier" in low):
            return ("laliga", "disney_uk")
        return (comp, ch_main)
    return None


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:indonesia|india|pakistan|bangladesh|myanmar|thailand|singapore|malaysia|korea|japan|giappone|kazakhstan|tajikistan|abema|tver|zee5|vidio|antv|tamasha|tapmad|ptv\s*sports|dd\s*sports|t\s*sports|pptv|mewatch|qazsport|varzish)\b", low):
        return "ASIA"
    if re.search(r"\b(?:sabc|supersport|dstv|sportytv|arryadia|on\s*sport|abu\s+dhabi|dubai\s+sports|sharjah|alkass|starzplay|thmanyah|coppa\s+d['’]africa|afcon|caf\b|mena|medio\s+oriente|arabia|sud\s*africa|south\s+africa|egypt|morocco|algeria|uae|qatar|broadcastpro|techcentral|mybroadband)\b", low):
        return "MENA_AFRICA"
    if re.search(r"\b(?:brasil|brazil|argentina|mexico|méxico|caz[ée]\s*tv|canal\s*goat|xsports|ge\s*tv|tubi\s+m[ée]xico|globo|liga\s+mx|livemode|ffu)\b", low):
        return "LATAM"
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|corriere\s+dello\s+sport|rai\s+sport|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "digital-news", "simone salvador", "sportinmedia", "sport in tv")):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|dakar|rally|superbike|sci|biathlon|tennis|nuoto|pallamano|handball|nba|nfl|nhl|mlb|pluto\s*tv|tubi|roku|plex|golazo|yahoo\s+sports)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|la\s*liga|bundesliga|ligue\s*1|hypermotion|supercoppa\s+turca|s[üu]per\s*kupa|uefa|fifa|mondiali|world\s+cup|concacaf)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna():
    now = now_roma()
    print("📰 Aggiorno Diritti Sportivi (priorità EN > IT > locali, feed diretti, zero rumore)...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = load_transl_cache()

    rss_sources = [
        # --- TIER 1 GLOBAL EN ---
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("SportsPro", "https://www.sportspro.com/feed/"),
        ("SportBusiness", "https://www.sportbusiness.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        # --- TIER 2 GLOBAL EN ---
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed/"),
        ("Sportico", "https://www.sportico.com/feed/"),
        ("Telecompaper", "https://www.telecompaper.com/syndication/rss.aspx"),
        ("Sports Video Group", "https://www.sportsvideo.org/feed/"),
        ("iSportConnect", "https://www.isportconnect.com/feed/"),
        ("Sport Industry UK", "https://www.sportindustry.co.uk/feed/"),
        ("The Athletic", "https://www.nytimes.com/athletic/rss/news/"),
        ("Cord Cutters News", "https://www.cordcuttersnews.com/feed/"),
        ("BroadcastPro ME", "https://www.broadcastprome.com/feed/"),
        ("SportsMint Media", "https://sportsmintmedia.com/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
        # --- TIER 1 IT ---
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("Simone Salvador / SPORTinMEDIA", "https://www.simonesalvador.it/feed/"),
        ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("Sport in TV", "https://www.sportintv.eu/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        # --- LOCALI MIRATI SU channels.yaml ---
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("DIGITAL FERNSEHEN", "https://www.digitalfernsehen.de/feed/"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("SportBuzzBusiness FR", "https://www.sportbuzzbusiness.fr/feed/"),
        ("MundoPlus.tv ES", "https://www.mundoplus.tv/feed/"),
        ("SatKurier Sport", "https://satkurier.pl/rssfeed/sportnews/"),
        ("SatKurier Media", "https://satkurier.pl/rssfeed/media/"),
        ("Máquina do Esporte BR", "https://maquinadoesporte.com.br/feed/"),
        ("MktEsportivo BR", "https://www.mktesportivo.com/feed/"),
    ]
    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('(site:simonesalvador.it OR site:digital-news.it OR site:calcioefinanza.it) ("diritti tv" OR "diritti sportivi" OR "in chiaro" OR DAZN OR Sky OR Mediaset OR Rai OR Sportitalia OR "LBA TV" OR "LaB Channel") -ascolti -auditel -"dove vedere" when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('(site:advanced-television.com OR site:broadbandtvnews.com OR site:sportspro.com OR site:sportbusiness.com OR site:sportcal.com OR site:reuters.com) ("rights" OR "to stream" OR "sale" OR "deal") (LaLiga OR "Serie A" OR Premier OR Bundesliga OR "Ligue 1" OR DAZN OR Viaplay OR Ziggo OR "Arena Sport" OR "Digi Sport" OR ABEMA OR Disney OR Netflix OR UEFA OR NFL) when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News EU-Local", "https://news.google.com/rss/search?q=" + quote_plus('(site:totaaltv.nl OR site:mundoplus.tv OR site:palco23.com OR site:2playbook.com OR site:lequipe.fr OR site:abola.pt) ("rights" OR "droits tv" OR "derechos" OR "direitos" OR "uitzendrechten" OR "Ziggo" OR "Movistar" OR "Sport TV" OR "beIN" OR "Canal+") when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News MENA-Africa", "https://news.google.com/rss/search?q=" + quote_plus('(SABC OR SuperSport OR DStv OR SportyTV OR "ON Sport" OR Arryadia OR StarzPlay OR Thmanyah OR "Abu Dhabi Sports" OR Alkass) (rights OR broadcast OR deal OR UEFA OR "Serie A" OR Bundesliga OR Supercopa) when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
        ("Google News ASIA-Rights", "https://news.google.com/rss/search?q=" + quote_plus('(ABEMA OR TVer OR Vidio OR ZEE5 OR "DD Sports" OR "WAVES OTT" OR Tamasha OR tapmad OR "PPTV HD" OR Qazsport OR Varzish OR "TVNZ+") ("rights" OR "free-to-air" OR "broadcast" OR "deal") when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 10, False): src for src, u in rss_sources + gn_guide}
    done, _ = concurrent.futures.wait(futs, timeout=52)
    for fut in done:
        src = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_feed_name"] = src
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
        desc_c = clean_desc(desc, title, src_lbl, max_len=350)
        full = f"{title} {desc_c}".strip()
        if HARD_EXCLUDE_RE.search(full):
            continue
        if it.get("_feed_name") in GENERAL_TV_FEED_NAMES and not MUST_BE_SPORTS_RE.search(full):
            continue
        if not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full):
            continue
        # Esclude pure guide "dove vedere partita X oggi" dal feed diritti TV business
        if re.search(r"^(?:dove\s+vedere|orari[o]?\s+e\s+dove|how\s+to\s+watch|d[óo]nde\s+ver|onde\s+assistir)\b", title, re.I):
            continue

        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        lang = detect_lang(title, url=it.get("source_url") or url, source=src_lbl)
        is_it_orig = (lang == "it")
        src_l = src_lbl.lower()

        tier_bonus = (
            65 if any(k in src_l for k in _TIER_1_EN)
            else 50 if any(k in src_l for k in _TIER_2_EN)
            else 58 if any(k in src_l for k in _TIER_1_IT)
            else 25 if any(k in src_l for k in _TIER_LOCAL)
            else 10
        )
        # Priorità netta: EN > IT > locali, feed diretto > GN, presenza riassunto
        score = _LANG_PRIORITY.get(lang, 20) + tier_bonus + (0 if it.get("_is_gn") else 40) + (28 if len(desc_c) >= 60 else (10 if desc_c else 0))

        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": src_lbl, "categoria": _categorizza_diritti_news(full, src_lbl),
            "italia": is_italia_news(f"{title} {src_lbl}", strict=True),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "canali": matched_chs[:4], "lingua": "IT" if is_it_orig else "Tradotta IT",
            "_score": score, "_is_it_orig": is_it_orig, "_lang": lang,
        })

    # Prima ordina per (score, ts) così nel clustering EN & Tier 1 vincono SEMPRE su FR/PT/ES!
    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"], url=item["url"], source=item["fonte"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        translated.append(item)
        if len(translated) >= 160:
            break

    deduped = dedup_translated(translated, sim_thr=0.40, window_days=7, sig_fn=_event_sig)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in deduped[:45]]

    enrich_missing_summaries(results, max_fetch=30, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi pulite (EN-first) in {OUTPUT_FILE}")
