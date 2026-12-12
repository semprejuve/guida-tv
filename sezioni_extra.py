import os
import re
import json
import time
import email.utils
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dati_tv import PAESI_TV, http_get, carica_stato_canali

TZ_ROMA = ZoneInfo("Europe/Rome")
NOW = datetime.now(TZ_ROMA)
TODAY_STR = NOW.strftime("%Y-%m-%d")

# Data di partenza pulita per lo storico Sport Olimpici (evita vecchi record sporchi)
OLIMPICI_START_DATE = "2026-12-12"

OUTPUT_DIRITTI = "diritti_tv.json"
OUTPUT_OLIMPICI = "sport_olimpici.json"
OLIMPICI_STORICO_FILE = "olimpici_storico.json"
CACHE_TRANSL_FILE = "cache_traduzioni.json"

MONTHS_EN_IT = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
    "gennaio": 1, "gen": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
    "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "set": 9,
    "ottobre": 10, "ott": 10, "novembre": 11, "dicembre": 12, "dic": 12,
}

# ==============================================================================
# CACHE TRADUZIONI (Google Translate light senza dipendenze pesanti)
# ==============================================================================
def _load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def _save_transl_cache(cache):
    try:
        if len(cache) > 5000:
            items = list(cache.items())[-3500:]
            cache = dict(items)
        with open(CACHE_TRANSL_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _looks_italian(text):
    low = f" {text.lower()} "
    it_hits = sum(1 for w in (
        " il ", " la ", " lo ", " gli ", " le ", " della ", " delle ", " degli ",
        " per ", " con ", " sulla ", " sulle ", " su ", " in diretta ", " diritti ",
        " rinnova ", " acquisisce ", " esclusiva ", " fino al ", " campionato ",
        " stagione ", " partita ", " partite ", " gare ", " trasmetter", " accordo ",
    ) if w in low)
    foreign_hits = sum(1 for w in (
        " the ", " with ", " and ", " rights ", " deal ", " broadcast ", " secures ",
        " acquires ", " extends ", " pulls out ", " walks away ", " derechos ",
        " droits ", " sobre ", " pour ", " avec ", " rechte ", " sichert ", " über ",
        " für ", " pokal ", " sender ", " ausstieg ", " verlängert ", " zurück ",
    ) if w in low)
    return it_hits >= 2 and foreign_hits == 0


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", (text or "")).strip()
    if not txt:
        return ""
    if _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]

    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(txt[:700])}"
        )
        raw = http_get(url, timeout=8, impersonate=False)
        if raw:
            s = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
            arr = json.loads(s)
            if isinstance(arr, list) and arr and isinstance(arr[0], list):
                tr = "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])
                tr = re.sub(r"\s+", " ", tr).strip()
                if tr:
                    cache[txt] = tr
                    return tr
    except Exception:
        pass
    return txt


# ==============================================================================
# HELPER TESTI, XML E DATE
# ==============================================================================
def _clean_html(txt):
    if not txt:
        return ""
    soup = BeautifulSoup(txt, "html.parser")
    out = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return out


def _parse_pubdate(s):
    if not s:
        return None
    s = s.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_ROMA)
        return dt.astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?", s)
    if m:
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            hh = int(m.group(4) or 12)
            mm = int(m.group(5) or 0)
            return datetime(y, mo, d, hh, mm, tzinfo=TZ_ROMA)
        except Exception:
            pass
    m_de = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m_de:
        try:
            d, mo, y = int(m_de.group(1)), int(m_de.group(2)), int(m_de.group(3))
            return datetime(y, mo, d, 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            pass
    return None


def _local_tag(el):
    return el.tag.split("}", 1)[-1].lower() if isinstance(el.tag, str) else ""


def _extract_rss_items(xml_text):
    items = []
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text.strip().encode("utf-8", errors="ignore"))
    except Exception:
        return items

    rtag = _local_tag(root)
    if rtag == "feed":
        for entry in root.iter():
            if _local_tag(entry) != "entry":
                continue
            title = desc = link = pub = source = ""
            for ch in entry:
                t = _local_tag(ch)
                if t == "title" and ch.text:
                    title = _clean_html(ch.text)
                elif t in ("summary", "content") and ch.text and not desc:
                    desc = _clean_html(ch.text)
                elif t == "link":
                    href = ch.attrib.get("href") or (ch.text or "")
                    if href and (not link or ch.attrib.get("rel", "alternate") == "alternate"):
                        link = href.strip()
                elif t in ("published", "updated") and ch.text and not pub:
                    pub = ch.text.strip()
            if title and link:
                items.append({
                    "title": title, "desc": desc, "url": link, "pub": pub, "source": source
                })
    else:
        for it in root.iter():
            if _local_tag(it) != "item":
                continue
            title = desc = link = pub = source = ""
            for ch in it:
                t = _local_tag(ch)
                if t == "title" and ch.text:
                    title = _clean_html(ch.text)
                elif t in ("description", "encoded") and ch.text and not desc:
                    desc = _clean_html(ch.text)
                elif t == "link" and ch.text and not link:
                    link = ch.text.strip()
                elif t in ("pubdate", "date", "published") and ch.text and not pub:
                    pub = ch.text.strip()
                elif t == "source" and ch.text:
                    source = _clean_html(ch.text)
            if title and link:
                items.append({
                    "title": title, "desc": desc, "url": link, "pub": pub, "source": source
                })
    return items


# ==============================================================================
# 1. NOTIZIE DIRITTI TV (SOLO CANALI/PIATTAFORME PRESENTI NELLA GUIDA)
# ==============================================================================
def _build_guide_channel_patterns():
    """Costruisce mappa (label, regex) dai canali guida + varianti anche brevi (RTL, ARD, Sportdigital, LBA TV, ecc.)."""
    patterns = [
        ("DAZN", r"\bdazn\b"),
        ("Sky Sport", r"\bsky\s*(?:sport|sports|calcio|f1|motogp|tennis|arena|atlantic|deutschland|italia|uk)?\b"),
        ("NOW", r"\bnow\s*tv\b|\bsu\s+now\b"),
        ("Rai Sport", r"\brai(?:\s*sport|\s*1|\s*2|\s*3|\s*play)?\b"),
        ("Mediaset", r"\bmediaset(?:\s*infinity)?\b|\bcanale\s*5\b|\bitali[ae]?\s*1\b|\b20\s*mediaset\b"),
        ("TV8", r"\btv8\b"),
        ("Nove", r"\bcanale\s*nove\b|\bnove\b(?=\s+(?:trasmett|acquis|diritti|moto|serie|olimpi))"),
        ("Discovery+", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b|\bwbd\b|\bwarner\s+bros\.?\s*discovery\b"),
        ("Eurosport", r"\beurosport\b"),
        ("HBO Max", r"\bhbo\s*max\b"),
        ("Prime Video", r"\b(?:amazon\s+)?prime\s+video\b"),
        ("Disney+", r"\bdisney\s*\+|\bdisney\s+plus\b"),
        ("Netflix", r"\bnetflix\b"),
        ("Apple TV", r"\bapple\s*tv\+?\b"),
        ("Paramount+", r"\bparamount\s*\+|\bparamount\s+plus\b"),
        ("Sportitalia", r"\bsportitalia\b|\bsolo\s*calcio\b"),
        ("SuperTennis", r"\bsupertennis\b"),
        ("LBA TV", r"\blba\s*tv\b"),
        ("PallamanoTV", r"\bpallamano\s*tv\b"),
        ("Vivo Azzurro TV", r"\bvivo\s+azzurro\s*tv\b"),
        ("Fencing TV", r"\bfencing\s*tv\b"),
        ("Eurovision Sport", r"\beurovision\s*sport\b"),
        ("BasketballTV", r"\bbasketball\s*tv\b"),
        ("Sportdigital", r"\bsportdigital(?:\s*(?:fussball|fußball|1\+|2|edge))?\b"),
        ("RTL", r"\brtl(?:\s*(?:deutschland|nitro|up|\+|television))?\b"),
        ("MagentaSport", r"\bmagentasport\b|\bmagenta\s+sport\b"),
        ("Dyn", r"\bdyn(?:\s+sport|\s+media)?\b"),
        ("DF1", r"\bdf1\b"),
        ("Sport1", r"\bsport\s*1\b"),
        ("ProSieben", r"\bprosieben(?:\s*maxx)?\b"),
        ("SAT.1", r"\bsat\.?\s*1\b"),
        ("ARD / ZDF", r"\bard\b|\bzdf\b|\bdas\s+erste\b"),
        ("ORF", r"\borf(?:\s*1|\s*sport)?\b"),
        ("ServusTV", r"\bservus\s*tv\b"),
        ("SRG / RSI / SRF / RTS", r"\b(?:srg|srf|rsi|rts)(?:\s*(?:1|2|info|sport))?\b"),
        ("ESPN", r"\bespn(?:\+| plus| deportes)?\b"),
        ("FOX Sports", r"\bfox\s+sports?\b"),
        ("NBC / Peacock", r"\bnbc(?:\s+sports)?\b|\bpeacock\b"),
        ("CBS / Paramount+", r"\bcbs(?:\s+sports)?\b"),
        ("ABC", r"\babc\s+sports\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"),
        ("BBC", r"\bbbc(?:\s+sport|\s+one|\s+two|\s+iplayer)?\b"),
        ("ITV", r"\bitv(?:\s*1|\s*4|\s*x|\s+sport)?\b"),
        ("Channel 4", r"\bchannel\s*4\b"),
        ("Canal+", r"\bcanal\s*\+|\bcanal\s+plus\b"),
        ("beIN Sports", r"\bbein\s*sports?\b"),
        ("L'Équipe", r"\bl['’]?[eé]quipe\b"),
        ("France TV", r"\bfrance\s*(?:t[eé]l[eé]visions?|tv|2|3|4)\b"),
        ("TF1", r"\btf1\b"),
        ("M6", r"\bm6\b(?=\s+(?:droits|diffuse|coupe|cdm|euro|match|nfl))"),
        ("RMC Sport", r"\brmc\s+sport\b"),
        ("Movistar+", r"\bmovistar(?:\s*\+|\s+plus)?\b"),
        ("RTVE / Teledeporte", r"\brtve\b|\btve\b|\bteledeporte\b"),
        ("Gol Play", r"\bgol\s*play\b"),
        ("Sport TV", r"\bsport\s*tv\b"),
        ("RTP", r"\brtp(?:\s*1|\s*2|\s*play|\s*desporto)?\b"),
        ("Digi Sport", r"\bdigi\s*sport\b"),
        ("Prima Sport", r"\bprima\s*sport\b"),
        ("Arena Sport", r"\barena\s*sport\b"),
        ("Sport Klub", r"\bsport\s*klub\b"),
        ("TVP Sport", r"\btvp(?:\s*sport)?\b"),
        ("Eleven Sports", r"\beleven\s*sports?\b"),
        ("Polsat Sport", r"\bpolsat\s*sport\b"),
        ("ČT sport", r"\b(?:čt|ct)\s*sport\b"),
        ("ERT", r"\bert(?:\s*flix|\s*world|\s*[123])?\b"),
        ("TRT Spor", r"\btrt(?:\s*spor|\s*[13])?\b"),
        ("M4 Sport", r"\bm4\s*sport\b"),
        ("Nova Sports", r"\bnova\s*sports?\b"),
        ("Viaplay", r"\bviaplay\b"),
        ("Fubo", r"\bfubo(?:\s*tv)?\b"),
        ("Globo / SporTV", r"\b(?:tv\s+)?globo\b|\bsportv\b|\bge\s*tv\b"),
        ("CazéTV", r"\bcaz[eé]\s*tv\b"),
        ("Canal GOAT", r"\bcanal\s*goat\b"),
        ("Xsports", r"\bxsports\b"),
        ("Band / BandSports", r"\bbandsports\b"),
        ("SBT", r"\bsbt\b"),
        ("Record", r"\brecord(?:\s+tv|\s+news)?\b"),
        ("CBC Sports", r"\bcbc\s+sports?\b"),
        ("TSN / Sportsnet", r"\btsn\b|\bsportsnet\b"),
        ("FIFA+", r"\bfifa\s*\+|\bfifa\s+plus\b"),
        ("NBA TV", r"\bnba\s+tv\b|\bnba\s+league\s+pass\b"),
        ("NFL Network", r"\bnfl\s+network\b"),
        ("YouTube Sport", r"\byoutube\b(?=.{0,45}(?:diritti|rights|trasmess|broadcast|esclusiv|gratis|free))"),
        ("Pluto TV", r"\bpluto\s+tv\b"),
        ("Roku", r"\broku\b"),
        ("Samsung TV Plus", r"\bsamsung\s+tv\s*(?:\+|plus)\b"),
    ]

    seen_lbls = {p[0].lower() for p in patterns}
    blocked = {"live", "sport", "sports", "tv", "free", "extra", "plus", "play", "uno", "due", "news", "max", "one", "two", "hd"}

    for p_name, p_data in PAESI_TV.items():
        if any(x in p_name for x in ("Free", "Pluto", "Plex", "Roku", "Samsung", "Rakuten", "Whale", "Distro")):
            continue
        for _, lbl, _, _ in p_data.get("mappa", []):
            clean = re.sub(r"\s*\([^)]*\)", "", lbl).strip()
            clean = re.sub(r"\s+\d+$", "", clean).strip()
            clean = re.sub(r"\s+(?:IT|UK|DE|FR|ES|US|BR|PT|PL|RO|GR|RS|HR|HU|CZ|SK|AL|BG|NL|BE|CH|AT|SE|NO|DK|FI|AU|NZ|CA|TR|AR|MX)$", "", clean).strip()
            low = clean.lower()
            if len(clean) >= 4 and low not in blocked and low not in seen_lbls and not any(low in s or s in low for s in seen_lbls):
                seen_lbls.add(low)
                patterns.append((clean, r"\b" + re.escape(clean.lower()) + r"\b"))

    auto_chs = carica_stato_canali().get("auto_channels", {})
    for info in auto_chs.values():
        lbl = re.sub(r"\s*\([^)]*\)", "", info.get("label", "")).strip()
        low = lbl.lower()
        if len(lbl) >= 4 and low not in blocked and low not in seen_lbls:
            seen_lbls.add(low)
            patterns.append((lbl, r"\b" + re.escape(low) + r"\b"))

    return patterns


RIGHTS_KW_RE = re.compile(
    r"\b(?:"
    r"diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+di\s+trasmissione|"
    r"diritti\s+media|diritti\s+streaming|esclusiva|co-?esclusiva|sub-?licenza|sublicenza|"
    r"acquisisce|acquistat[oiae]|si\s+aggiudica|rinnov[ao]|rinnovat[oa]|non\s+rinnov\w*|rinuncia|"
    r"bando\s+diritti|diritti\s+del(?:la|le|lo)|in\s+chiaro|gratis\s+su|trasmess[oa]\s+su|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|exclusive\s+rights|"
    r"acquires?\s+rights|secures?\s+rights|lands?\s+rights|extends?\s+deal|renews?\s+(?:deal|rights)|"
    r"new\s+broadcast|broadcast\s+deal|sub-?licens(?:e|ing)|pulls?\s+out|walks?\s+away|withdraws?|"
    r"droits\s+tv|droits\s+télé|droits\s+audiovisuels|droits\s+de\s+diffusion|acquiert|prolonge|renouvelle|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos\s+de\s+emisión|adquiere|renueva|"
    r"direitos\s+de\s+transmissão|direitos\s+tv|adquire|renova|"
    r"übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|senderechte|pokalrechte|free-tv-rechte|"
    r"sublizenz|ausstieg|bieter\w*|zurückzieh\w*|verlänger\w*|sichert\s+sich|"
    r"yayın\s+hakları|yayın\s+ihalesi|satın\s+aldı"
    r")\b|rechte\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:"
    r"serie\s*a|serie\s*b|serie\s*c|champions\s+league|europa\s+league|conference\s+league|"
    r"premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|coupe\s+de\s+france|coppa\s+italia|"
    r"copa\s+del\s+rey|fa\s+cup|carabao|efl|dfb[\s\-]*pokal|türkiye\s+kupas[ıi]|allianz\s+cup|ta[çc]a|"
    r"libertadores|sudamericana|brasileir[ãa]o|mundial|mondiali|world\s+cup|europei|euro\s*20\d\d|"
    r"olimpiadi|olympics?|olympia|formula\s*1|formel[\s\-]*1|formule\s*1|f1\b|motogp|superbike|wsbk|"
    r"formula\s*e|wrc|motorsport|nba|wnba|eurolega|euroleague|eurocup|lba\b|legabasket|ncaa|fiba|"
    r"tennis|atp|wta|slam|wimbledon|roland\s+garros|us\s+open|australian\s+open|davis|bjk\s+cup|"
    r"volley|pallavolo|superlega|cev|rugby|sei\s+nazioni|six\s+nations|top\s*14|urc|"
    r"nfl|nhl|mlb|mls|golf|pga|ryder\s+cup|ciclismo|cycling|giro\s+d['’]italia|tour\s+de\s+france|"
    r"sci|biathlon|nuoto|atletica|athletics|pallamano|handball|scherma|fencing|wintersport|"
    r"eishockey|boxe|boxing|ufc|mma|darts|freccette|snooker|calcio|football|soccer|fußball|fussball|"
    r"basket|basketball|pallacanestro|sport\s+rights|pokal"
    r")\b",
    re.I,
)

BAD_NEWS_RE = re.compile(
    r"\b(?:"
    r"probabili\s+formazioni|pagelle|voti|moviola|calciomercato|fantacalcio|pronostico|"
    r"quote\s+scommesse|odds|prediction|lineups|starting\s+xi|injury\s+report|"
    r"how\s+to\s+watch|where\s+to\s+watch|watch\s+live|live\s+stream\s+free|"
    r"dove\s+veder(?:la|lo|e)\s+in\s+tv|ecco\s+dove\s+vedere|"
    r"so\s+sehen\s+sie|wo\s+läuft|jetzt\s+im\s+tv|"
    r"tv\s+schedule\s+today|palinsesto\s+di\s+oggi|sport\s+in\s+tv\s+oggi|"
    r"ascolti\s+tv|auditel|share\s+tv|tv\s+ratings|"
    r"coupon|promo\s+code|black\s+friday|discount|sconto|abbonamento\s+in\s+offerta|"
    r"recensione|review|smartphone|smart\s+tv|router|fibra\s+ottica|tariffa|giga"
    r")\b",
    re.I,
)


def _is_rights_article(title, desc):
    full = f"{title} {desc}"
    has_rights = bool(RIGHTS_KW_RE.search(full))
    if BAD_NEWS_RE.search(title) and not re.search(
        r"\b(?:diritti|rights|droits|derechos|acquis|rinnov|ausstieg|sichert)\b|rechte\b",
        title,
        re.I,
    ):
        return False
    if not has_rights:
        return False
    if not SPORT_OR_COMP_RE.search(full):
        return False
    return True


def _scarica_sportdigital_presse():
    """Legge i comunicati stampa ufficiali di Sportdigital (spesso non indicizzati in tempo reale su RSS)."""
    out = []
    try:
        raw = http_get("https://www.sportdigital.de/presse", timeout=14, impersonate=True)
        if not raw:
            return out
        html = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        soup = BeautifulSoup(html, "html.parser")
        seen_t = set()
        for blk in soup.find_all(["div", "li", "article", "p"]):
            txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
            if len(txt) < 25 or len(txt) > 360:
                continue
            m = re.match(r"^(\d{1,2}\.\d{1,2}\.\d{4})\s*[:\-–]?\s*(.+)$", txt)
            if not m:
                continue
            d_str, headline = m.group(1), m.group(2).strip()
            headline = re.sub(r"\s*PDF-Download.*$", "", headline, flags=re.I).strip()
            if len(headline) < 15 or headline.lower() in seen_t:
                continue
            if not re.search(r"sportdigital|pokal|cup|liga|rechte|fußball|fussball|coupe|türkiye|league|rugby|wsl", headline, re.I):
                continue
            seen_t.add(headline.lower())
            out.append({
                "title": f"Sportdigital: {headline}",
                "desc": "Comunicato ufficiale Sportdigital sui nuovi diritti TV acquisiti.",
                "url": "https://www.sportdigital.de/presse",
                "pub": d_str,
                "source": "Sportdigital Presse",
            })
    except Exception:
        pass
    return out


def aggiorna_diritti_tv():
    print("📰 Aggiorno sezione Diritti TV (fonti media-sport + canali guida)...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = _load_transl_cache()

    rss_sources = [
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/"),
        ("SportCalcioNews", "https://www.sportcalcionews.it/feed/"),
        ("OA Sport", "https://www.oasport.it/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("World Soccer Talk", "https://worldsoccertalk.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed"),
        ("SportsPro", "https://www.sportspromedia.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        ("Digitalfernsehen.de", "https://www.digitalfernsehen.de/feed/"),
        ("Quotenmeter.de", "https://www.quotenmeter.de/rss/news.xml"),
        ("Motorsport-Total.com", "https://www.motorsport-total.com/rss_f1.xml"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("L'Équipe Médias", "https://www.lequipe.fr/rss/actu_rss_Medias.xml"),
        ("MundoPlus ES", "https://www.mundoplus.tv/feed/"),
        ("Futebol na TV BR", "https://www.futebolnatv.com.br/feed/"),
        ("MKT Esportivo BR", "https://www.mktesportivo.com/feed/"),
        ("Maquina do Esporte BR", "https://maquinadoesporte.com.br/feed/"),
    ]

    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "diritti televisivi" OR "in chiaro") (DAZN OR Sky OR Rai OR Mediaset OR Prime Video OR Eurosport OR Discovery OR Sportitalia OR SuperTennis OR "LBA TV" OR PallamanoTV)') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR acquisisce OR rinnova OR esclusiva) (Serie A OR Champions OR Formula 1 OR MotoGP OR NBA OR Tennis OR Sport)') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('("broadcast rights" OR "TV rights" OR "media rights") (DAZN OR Sky OR ESPN OR BBC OR ITV OR TNT OR NBC OR CBS OR FOX OR Prime OR Sportdigital OR RTL)') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News DE", "https://news.google.com/rss/search?q=" + quote_plus('(RTL OR Sky OR DAZN OR ARD OR ZDF OR Sportdigital OR MagentaSport OR Dyn) (Übertragungsrechte OR TV-Rechte OR Senderechte OR Formel-1-Rechte OR Pokalrechte OR Rechte)') + "&hl=de&gl=DE&ceid=DE:de"),
        ("Google News DE", "https://news.google.com/rss/search?q=" + quote_plus('("RTL" "Formel 1" Rechte) OR ("Sportdigital" Rechte Pokal) OR ("Sportdigital" "Coupe de France")') + "&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('("derechos tv" OR "derechos de emisión" OR "derechos audiovisuales") (DAZN OR Movistar OR RTVE OR Teledeporte OR LaLiga)') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('("droits tv" OR "droits télé" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR L\'Équipe OR France Télévisions OR TF1)') + "&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News BR", "https://news.google.com/rss/search?q=" + quote_plus('("direitos de transmissão" OR "direitos de TV") (Globo OR CazéTV OR ESPN OR Cazé OR SBT OR Record OR Xsports OR GOAT)') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419"),
        ("Google News TR", "https://news.google.com/rss/search?q=" + quote_plus('("yayın hakları") (TRT OR beIN OR S Sport OR Exxen OR TV8 OR A Spor)') + "&hl=tr&gl=TR&ceid=TR:tr"),
    ]

    all_feeds = rss_sources + gn_guide
    cutoff_dt = NOW - timedelta(days=30)

    raw_items = []
    for src_name, url in all_feeds:
        raw = http_get(url, timeout=16, impersonate=False)
        if not raw:
            continue
        txt = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        for it in _extract_rss_items(txt):
            if not it["source"]:
                it["source"] = src_name
            raw_items.append(it)

    raw_items.extend(_scarica_sportdigital_presse())

    existing_by_url = {}
    if os.path.exists(OUTPUT_DIRITTI):
        try:
            with open(OUTPUT_DIRITTI, "r", encoding="utf-8") as f:
                old_d = json.load(f)
                for n in old_d.get("notizie", []):
                    if n.get("url"):
                        existing_by_url[n["url"]] = n
        except Exception:
            pass

    results = []
    seen_titles = set()
    seen_urls = set()

    for it in raw_items:
        title = it["title"]
        desc = it["desc"]
        url = it["url"]
        if not title or not url:
            continue

        if " - " in title and it["source"].startswith("Google News"):
            parts = title.rsplit(" - ", 1)
            if len(parts[1]) <= 40:
                title = parts[0].strip()
                it["source"] = parts[1].strip()

        desc_clean = desc
        if desc_clean.lower().startswith(title.lower()[:40]):
            desc_clean = desc_clean[len(title):].strip(" -–—:.")
        if len(desc_clean) > 220:
            desc_clean = desc_clean[:217].rsplit(" ", 1)[0] + "..."

        dt = _parse_pubdate(it["pub"]) or NOW
        if dt < cutoff_dt:
            continue

        full = f"{title} {desc_clean}"
        if not _is_rights_article(title, desc_clean):
            continue

        matched_chs = []
        for lbl, pat in guide_patterns:
            if re.search(pat, full, re.I):
                if lbl not in matched_chs:
                    matched_chs.append(lbl)
        if not matched_chs:
            continue

        t_norm = re.sub(r"[^a-z0-9]", "", title.lower())[:55]
        if url in seen_urls or t_norm in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(t_norm)

        old_item = existing_by_url.get(url)
        if old_item and old_item.get("titolo") and _looks_italian(old_item["titolo"]):
            titolo_it = old_item["titolo"]
            riassunto_it = old_item.get("riassunto", "")
        else:
            titolo_it = _translate_rights_text(title, transl_cache)
            riassunto_it = _translate_rights_text(desc_clean, transl_cache) if desc_clean else ""

        results.append({
            "titolo": titolo_it,
            "titolo_orig": title if titolo_it != title else "",
            "riassunto": riassunto_it,
            "url": url,
            "fonte": it["source"],
            "data_str": dt.strftime("%d/%m/%Y"),
            "ts": int(dt.timestamp()),
            "canali": matched_chs[:5],
            "lingua": "IT" if _looks_italian(title) else "Tradotta in IT",
        })

    for old_item in existing_by_url.values():
        u = old_item.get("url", "")
        ts = old_item.get("ts", 0)
        if not u or u in seen_urls or ts < int(cutoff_dt.timestamp()):
            continue
        full_old = f"{old_item.get('titolo', '')} {old_item.get('titolo_orig', '')} {old_item.get('riassunto', '')}"
        if not _is_rights_article(old_item.get("titolo", ""), old_item.get("riassunto", "")):
            continue
        matched_chs = [lbl for lbl, pat in guide_patterns if re.search(pat, full_old, re.I)]
        if not matched_chs:
            continue
        old_item["canali"] = matched_chs[:5]
        t_norm = re.sub(r"[^a-z0-9]", "", old_item.get("titolo", "").lower())[:55]
        if t_norm not in seen_titles:
            seen_urls.add(u)
            seen_titles.add(t_norm)
            results.append(old_item)

    results.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = results[:60]

    _save_transl_cache(transl_cache)

    out_diritti = {
        "aggiornato": NOW.strftime("%Y-%m-%d %H:%M"),
        "totale": len(results),
        "notizie": results,
    }
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump(out_diritti, f, ensure_ascii=False, indent=2)
    print(f"📰 Salvate {len(results)} notizie Diritti TV in {OUTPUT_DIRITTI}")

# ==============================================================================
# 2. SPORT OLIMPICI (PODI & VITTORIE — STORICO PULITO DAL 2026-12-12)
# ==============================================================================
WIKI_OLY_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}

BAD_OLY_TEXT_RE = re.compile(
    r"\b(?:cancelled|canceled|postponed|rescheduled|abandoned|not\s+held|no\s+race|due\s+to|"
    r"snowfall|lack\s+of\s+snow|strong\s+winds?|high\s+winds?|fog|rain|weather|warm\s+weather|"
    r"tbd|tba|n/a|none|event|date|winner|second|third|notes|venue|location|discipline|"
    r"val\s+gardena|beaver\s+creek|alta\s+badia|st\.?\s*moritz|cortina|chongqing|titisee)\b",
    re.I,
)


def _clean_wiki_text(el):
    if el is None:
        return ""
    for sup in el.find_all(["sup", "span"], class_=re.compile(r"reference|sortkey|mw-editsection", re.I)):
        sup.decompose()
    for sup in el.find_all("sup"):
        sup.decompose()
    txt = re.sub(r"\[[^\]]+\]", "", el.get_text(" ", strip=True))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _extract_athlete_and_noc(cell_el, cell_txt):
    txt = re.sub(r"\s*\(\s*[A-Z]{3}\s*\)\s*", " ", cell_txt or "").strip()
    txt = re.sub(r"\s+", " ", txt).strip(" ,;-–—")
    naz = ""
    if cell_el is not None:
        for sp in cell_el.find_all(["span", "a"]):
            st = (sp.get_text(" ", strip=True) or "").strip()
            if re.match(r"^[A-Z]{3}$", st):
                naz = st
                break
        if not naz:
            for img in cell_el.find_all("img", alt=True):
                alt = (img.get("alt") or "").strip()
                if re.match(r"^[A-Z]{3}$", alt):
                    naz = alt
                    break
    if not naz:
        m_noc = re.search(r"\b([A-Z]{3})\b", cell_txt or "")
        if m_noc:
            naz = m_noc.group(1)
            txt = re.sub(rf"\b{naz}\b", "", txt).strip(" ()-,")
    txt = re.sub(r"^(?:1\.|2\.|3\.|1st|2nd|3rd)\s+", "", txt).strip()
    txt = re.sub(r"\s+\d{1,2}[:.]\d{2}(?:[:.]\d+)?$", "", txt).strip()
    if len(txt) < 2 or BAD_OLY_TEXT_RE.search(txt):
        return "", ""
    return txt, naz


def _parse_wiki_date(txt, default_year=2026):
    s = re.sub(r"\s+", " ", (txt or "")).strip()
    if not s:
        return None
    m_iso = re.search(r"\b(202[5-9])-(\d{2})-(\d{2})\b", s)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"

    m1 = re.search(
        r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)(?:\s+(202\d))?\b",
        s,
        re.I,
    )
    if m1:
        d_num = int(m1.group(1))
        m_num = MONTHS_EN_IT.get(m1.group(2).lower())
        yr = int(m1.group(3)) if m1.group(3) else (2026 if m_num >= 10 else 2027)
        if m_num:
            try:
                return datetime(yr, m_num, d_num).strftime("%Y-%m-%d")
            except Exception:
                return None

    m2 = re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(202\d))?\b",
        s,
        re.I,
    )
    if m2:
        m_num = MONTHS_EN_IT.get(m2.group(1).lower())
        d_num = int(m2.group(2))
        yr = int(m2.group(3)) if m2.group(3) else (2026 if m_num >= 10 else 2027)
        if m_num:
            try:
                return datetime(yr, m_num, d_num).strftime("%Y-%m-%d")
            except Exception:
                return None
    return None


def _is_valid_olympic_record(rec):
    if not isinstance(rec, dict):
        return False
    d_str = (rec.get("data") or "").strip()
    if not re.match(r"^202\d-\d{2}-\d{2}$", d_str):
        return False
    if d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
        return False
    gara = (rec.get("gara") or "").strip()
    if not gara or re.search(r"\b(?:cnx|cancelled|canceled|postponed)\b", gara, re.I):
        return False
    podio = rec.get("podio") or []
    if not podio or not isinstance(podio, list):
        return False
    oro = podio[0].get("atleta", "").strip() if podio else ""
    if len(oro) < 3 or BAD_OLY_TEXT_RE.search(oro):
        return False
    luogo = (rec.get("luogo") or "").strip().lower()
    if luogo and oro.lower() == luogo:
        return False
    return True


def _expand_wiki_table(tbl):
    """Espande rowspan e colspan preservando sia testo che elemento HTML della cella."""
    rows = tbl.find_all("tr")
    grid = []
    span_map = {}
    for r_idx, tr in enumerate(rows):
        cells = tr.find_all(["th", "td"])
        row_cells = []
        c_idx = 0
        while True:
            while (r_idx, c_idx) in span_map:
                row_cells.append(span_map.pop((r_idx, c_idx)))
            if not cells:
                break
            cell = cells.pop(0)
            cs = int(cell.get("colspan", 1) or 1)
            rs = int(cell.get("rowspan", 1) or 1)
            txt = _clean_wiki_text(cell)
            item = (txt, cell)
            for dc in range(cs):
                cur_c = c_idx + dc
                row_cells.append(item)
                for dr in range(1, rs):
                    span_map[(r_idx + dr, cur_c)] = item
            c_idx += cs
        while (r_idx, c_idx) in span_map:
            row_cells.append(span_map.pop((r_idx, c_idx)))
        if row_cells:
            grid.append(row_cells)
    return grid


def _normalize_winter_event_name(ev_raw, disc):
    s = re.sub(r"\s+", " ", (ev_raw or "")).strip(" -–—:")
    if disc == "Salto con gli Sci":
        s = re.sub(r"^\(\s*", "", s)
        s = re.sub(r"\s*\(\s+", " (", s)
        if re.match(r"^[A-ZÀ-ÿ\s-]+HS\d+", s) and not re.search(r"\b(?:Individual|Team|Super|Mixed)\b", s, re.I):
            m_hs = re.search(r"(HS\d+)", s, re.I)
            s = f"{m_hs.group(1).upper()} Individuale" if m_hs else s
    s = re.sub(r"\b(Men'?s|Men)\b", "(U)", s, flags=re.I)
    s = re.sub(r"\b(Women'?s|Women|Ladies)\b", "(D)", s, flags=re.I)
    s = re.sub(r"\bMixed\b", "(Misto)", s, flags=re.I)
    s = re.sub(r"\(\s*\(U\)\s*\)", "(U)", s)
    s = re.sub(r"\(\s*\(D\)\s*\)", "(D)", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_wiki_season_races(url, disc, comp="Coppa del Mondo"):
    out = []
    try:
        r = http_get(url, headers=WIKI_OLY_HEADERS, timeout=18, impersonate=False)
        if not r or r.status_code != 200:
            return out
        sp = BeautifulSoup(r.text, "html.parser")
        for tbl in sp.find_all("table", class_=re.compile(r"wikitable")):
            grid = _expand_wiki_table(tbl)
            if len(grid) < 2:
                continue
            hdr = [c[0].lower() for c in grid[0]]
            idx_date = next((i for i, h in enumerate(hdr) if "date" in h), -1)
            idx_venue = next((i for i, h in enumerate(hdr) if any(k in h for k in ("venue", "location", "site", "place", "city"))), -1)
            idx_ev = next((i for i, h in enumerate(hdr) if any(k in h for k in ("event", "discipline", "race", "distance"))), -1)
            idx_1 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("winner", "1st", "gold"))), -1)
            idx_2 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("second", "2nd", "silver"))), -1)
            idx_3 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("third", "3rd", "bronze"))), -1)
            if idx_date == -1 or idx_1 == -1:
                continue

            page_text_low = sp.find("h1").get_text(" ", strip=True).lower() if sp.find("h1") else ""
            gen_hint = "(D)" if "women" in page_text_low else ("(U)" if "men" in page_text_low else "")

            for row in grid[1:]:
                if max(idx_date, idx_1) >= len(row):
                    continue
                d_str = _parse_wiki_date(row[idx_date][0])
                if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
                    continue
                row_full_low = " ".join(c[0].lower() for c in row)
                if re.search(r"\b(?:cancelled|canceled|postponed|rescheduled|cnx)\b", row_full_low):
                    continue

                luogo = row[idx_venue][0] if 0 <= idx_venue < len(row) else ""
                luogo = re.sub(r"\(\s+", "(", luogo).strip()
                ev_raw = row[idx_ev][0] if 0 <= idx_ev < len(row) else disc
                ev_name = _normalize_winter_event_name(ev_raw or disc, disc)
                if gen_hint and "(U)" not in ev_name and "(D)" not in ev_name and "(Misto)" not in ev_name:
                    ev_name = f"{ev_name} {gen_hint}".strip()

                p1_name, p1_noc = _extract_athlete_and_noc(row[idx_1][1], row[idx_1][0])
                if not p1_name:
                    continue
                p2_name, p2_noc = _extract_athlete_and_noc(row[idx_2][1], row[idx_2][0]) if 0 <= idx_2 < len(row) else ("", "")
                p3_name, p3_noc = _extract_athlete_and_noc(row[idx_3][1], row[idx_3][0]) if 0 <= idx_3 < len(row) else ("", "")

                podio = [{"medaglia": "oro", "atleta": p1_name, "naz": p1_noc, "tempo": "", "wr": False}]
                if p2_name:
                    podio.append({"medaglia": "argento", "atleta": p2_name, "naz": p2_noc, "tempo": "", "wr": False})
                if p3_name:
                    podio.append({"medaglia": "bronzo", "atleta": p3_name, "naz": p3_noc, "tempo": "", "wr": False})

                has_ita = any(p["naz"] == "ITA" for p in podio)
                slug = re.sub(r"[^a-z0-9]+", "_", f"{disc}_{d_str}_{luogo}_{ev_name}_{p1_name}".lower()).strip("_")
                rec = {
                    "id": slug,
                    "data": d_str,
                    "disciplina": disc,
                    "competizione": comp,
                    "gara": ev_name,
                    "luogo": luogo,
                    "has_ita": has_ita,
                    "has_wr": False,
                    "podio": podio,
                }
                if _is_valid_olympic_record(rec):
                    out.append(rec)
    except Exception as e:
        print(f"⚠️ Errore Wiki {disc}: {e}")
    return out


def _parse_biathlon_ibu_api():
    """Legge risultati ufficiali IBU (biathlonresults.com) solo da OLIMPICI_START_DATE in poi."""
    out = []
    hdrs = {"User-Agent": WIKI_OLY_HEADERS["User-Agent"], "Accept": "application/json"}
    base_hosts = ("https://biathlonresults.com/modules/sportapi/api", "https://api.biathlonresults.com/modules/sportapi/api")
    active_base = None
    season_id = "2627"

    for base in base_hosts:
        try:
            rs = http_get(f"{base}/Seasons", headers=hdrs, timeout=12, impersonate=False)
            if rs and rs.status_code == 200 and rs.text.strip().startswith("["):
                active_base = base
                for s in rs.json():
                    desc_s = str(s.get("Description") or "")
                    if "2026/2027" in desc_s or "26/27" in desc_s or s.get("IsActive") is True:
                        season_id = s.get("SeasonId") or season_id
                        if "2026" in desc_s:
                            break
                break
        except Exception:
            pass

    if not active_base:
        return out

    try:
        re_ev = http_get(f"{active_base}/Events?SeasonId={season_id}&Level=1", headers=hdrs, timeout=15, impersonate=False)
        if not re_ev or re_ev.status_code != 200 or not re_ev.text.strip().startswith("["):
            return out
        events = re_ev.json()
        for ev in events:
            ev_id = ev.get("EventId")
            ev_end = str(ev.get("EndDate") or "")[:10]
            ev_start = str(ev.get("StartDate") or "")[:10]
            luogo = (ev.get("ShortDescription") or ev.get("Description") or "").strip()
            if not ev_id or (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > TODAY_STR):
                continue

            rc = http_get(f"{active_base}/Competitions?EventId={ev_id}", headers=hdrs, timeout=15, impersonate=False)
            if not rc or rc.status_code != 200 or not rc.text.strip().startswith("["):
                continue
            for comp in rc.json():
                race_id = comp.get("RaceId")
                st_str = str(comp.get("StartTime") or "")[:10]
                if not race_id or not st_str or st_str < OLIMPICI_START_DATE or st_str > TODAY_STR:
                    continue
                gara_desc = (comp.get("ShortDescription") or comp.get("Description") or "").strip()
                rr = http_get(f"{active_base}/Results?RaceId={race_id}", headers=hdrs, timeout=15, impersonate=False)
                if not rr or rr.status_code != 200 or not rr.text.strip().startswith("{"):
                    continue
                res_list = rr.json().get("Results") or []
                podio_raw = []
                for r_item in res_list:
                    rk_s = str(r_item.get("Rank") or r_item.get("ResultOrder") or "").strip().rstrip(".")
                    if not rk_s.isdigit():
                        continue
                    rk = int(rk_s)
                    if 1 <= rk <= 3:
                        nm = (r_item.get("Name") or r_item.get("ShortName") or "").strip()
                        nat = (r_item.get("Nat") or "").strip().upper()
                        tm = (r_item.get("TotalTime") or "").strip()
                        if nm:
                            podio_raw.append((rk, nm, nat, tm))
                podio_raw.sort(key=lambda x: x[0])
                if len(podio_raw) < 3:
                    continue
                med_names = {1: "oro", 2: "argento", 3: "bronzo"}
                podio = [
                    {"medaglia": med_names[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False}
                    for rk, nm, nat, tm in podio_raw[:3]
                ]
                rec = {
                    "id": f"ibu_{race_id}",
                    "data": st_str,
                    "disciplina": "Biathlon",
                    "competizione": "Coppa del Mondo",
                    "gara": gara_desc,
                    "luogo": luogo,
                    "has_ita": any(p["naz"] == "ITA" for p in podio),
                    "has_wr": False,
                    "podio": podio,
                }
                if _is_valid_olympic_record(rec):
                    out.append(rec)
    except Exception as e:
        print(f"⚠️ Errore Biathlon IBU API: {e}")
    return out


def _parse_isu_grand_prix():
    """Legge podi Grand Prix Finale Pattinaggio Artistico solo se con data >= OLIMPICI_START_DATE."""
    out = []
    url = "https://en.wikipedia.org/wiki/2026%E2%80%9327_ISU_Grand_Prix_of_Figure_Skating"
    try:
        r = http_get(url, headers=WIKI_OLY_HEADERS, timeout=18, impersonate=False)
        if not r or r.status_code != 200:
            return out
        sp = BeautifulSoup(r.text, "html.parser")
        for tbl in sp.find_all("table", class_=re.compile(r"wikitable")):
            grid = _expand_wiki_table(tbl)
            if len(grid) < 2:
                continue
            hdr = [c[0].lower() for c in grid[0]]
            if not any("gold" in h or "1st" in h for h in hdr):
                continue
            idx_ev = next((i for i, h in enumerate(hdr) if any(k in h for k in ("event", "discipline", "competition"))), 0)
            idx_d = next((i for i, h in enumerate(hdr) if "date" in h), -1)
            idx_1 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("gold", "1st"))), -1)
            idx_2 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("silver", "2nd"))), -1)
            idx_3 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("bronze", "3rd"))), -1)
            if idx_1 == -1 or idx_d == -1:
                continue
            for row in grid[1:]:
                if max(idx_1, idx_d) >= len(row):
                    continue
                d_str = _parse_wiki_date(row[idx_d][0])
                if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
                    continue
                ev_name = row[idx_ev][0] if idx_ev < len(row) else "Grand Prix Final"
                p1_n, p1_c = _extract_athlete_and_noc(row[idx_1][1], row[idx_1][0])
                p2_n, p2_c = _extract_athlete_and_noc(row[idx_2][1], row[idx_2][0]) if 0 <= idx_2 < len(row) else ("", "")
                p3_n, p3_c = _extract_athlete_and_noc(row[idx_3][1], row[idx_3][0]) if 0 <= idx_3 < len(row) else ("", "")
                if not p1_n:
                    continue
                podio = [{"medaglia": "oro", "atleta": p1_n, "naz": p1_c, "tempo": "", "wr": False}]
                if p2_n:
                    podio.append({"medaglia": "argento", "atleta": p2_n, "naz": p2_c, "tempo": "", "wr": False})
                if p3_n:
                    podio.append({"medaglia": "bronzo", "atleta": p3_n, "naz": p3_c, "tempo": "", "wr": False})
                rec = {
                    "id": re.sub(r"[^a-z0-9]+", "_", f"fig_{d_str}_{ev_name}_{p1_n}".lower()).strip("_"),
                    "data": d_str,
                    "disciplina": "Pattinaggio Artistico",
                    "competizione": "ISU Grand Prix Final",
                    "gara": ev_name,
                    "luogo": "Chongqing",
                    "has_ita": any(p["naz"] == "ITA" for p in podio),
                    "has_wr": False,
                    "podio": podio,
                }
                if _is_valid_olympic_record(rec):
                    out.append(rec)
    except Exception as e:
        print(f"⚠️ Errore Wiki ISU GP: {e}")
    return out


def aggiorna_sport_olimpici():
    print(f"🏅 Aggiorno sezione Sport Olimpici (storico pulito dal {OLIMPICI_START_DATE})...")
    wiki_sources = [
        ("Sci Alpino", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Alpine_Ski_World_Cup"),
        ("Sci di Fondo", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Cross-Country_World_Cup"),
        ("Salto con gli Sci", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Ski_Jumping_World_Cup"),
        ("Combinata Nordica", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Nordic_Combined_World_Cup"),
        ("Snowboard", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Snowboard_World_Cup"),
        ("Sci Freestyle", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_FIS_Freestyle_Ski_World_Cup"),
        ("Biathlon", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_Biathlon_World_Cup"),
        ("Speed Skating", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_ISU_Speed_Skating_World_Cup"),
        ("Short Track", "World Tour", "https://en.wikipedia.org/wiki/2026%E2%80%9327_ISU_Short_Track_World_Tour"),
        ("Bob", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_Bobsleigh_World_Cup"),
        ("Skeleton", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_Skeleton_World_Cup"),
        ("Slittino", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026%E2%80%9327_Luge_World_Cup"),
    ]

    storico = {}
    if os.path.exists(OLIMPICI_STORICO_FILE):
        try:
            with open(OLIMPICI_STORICO_FILE, "r", encoding="utf-8") as f:
                raw_st = json.load(f)
                if isinstance(raw_st, dict):
                    for k, rec in raw_st.items():
                        if _is_valid_olympic_record(rec):
                            storico[k] = rec
        except Exception:
            pass

    nuove = []
    for disc, comp, w_url in wiki_sources:
        nuove.extend(_parse_wiki_season_races(w_url, disc, comp))
    nuove.extend(_parse_biathlon_ibu_api())
    nuove.extend(_parse_isu_grand_prix())

    # Deduplica per stessa gara/giorno/disciplina (gestisce pareggi al 1° posto senza doppioni)
    by_race_sig = {}
    for rec in list(storico.values()) + nuove:
        if not _is_valid_olympic_record(rec):
            continue
        sig = (rec["data"], rec["disciplina"], re.sub(r"[^a-z0-9]", "", rec["gara"].lower()))
        if sig not in by_race_sig:
            by_race_sig[sig] = rec
        else:
            existing = by_race_sig[sig]
            p_ex = existing["podio"][0]["atleta"]
            p_new = rec["podio"][0]["atleta"]
            if p_new not in p_ex and len(rec["podio"]) >= len(existing["podio"]):
                if not (rec["podio"][1]["atleta"] if len(rec["podio"]) > 1 else ""):
                    # Pari merito al 1° posto: unisce i vincitori
                    existing["podio"][0]["atleta"] = f"{p_ex} / {p_new}"
                    existing["has_ita"] = existing["has_ita"] or rec["has_ita"]
                else:
                    by_race_sig[sig] = rec

    clean_storico = {r["id"]: r for r in by_race_sig.values()}
    with open(OLIMPICI_STORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(clean_storico, f, ensure_ascii=False, indent=2)

    all_races = sorted(clean_storico.values(), key=lambda x: (x["data"], x["disciplina"], x["gara"]), reverse=True)

    wins = {}
    for r in all_races:
        podio = r.get("podio") or []
        disc = r["disciplina"]
        for p in podio:
            med = p.get("medaglia", "")
            names = [x.strip() for x in p.get("atleta", "").split(" / ") if x.strip()]
            naz = p.get("naz", "")
            for nm in names:
                if not nm or BAD_OLY_TEXT_RE.search(nm):
                    continue
                k = (nm.lower(), disc)
                row = wins.setdefault(k, {
                    "atleta": nm, "naz": naz, "disciplina": disc,
                    "vittorie": 0, "argenti": 0, "bronzi": 0, "podi": 0, "wr": 0,
                })
                if not row["naz"] and naz:
                    row["naz"] = naz
                if med == "oro":
                    row["vittorie"] += 1
                elif med == "argento":
                    row["argenti"] += 1
                elif med == "bronzo":
                    row["bronzi"] += 1
                row["podi"] += 1

    classifica = sorted(
        wins.values(),
        key=lambda x: (-x["vittorie"], -x["argenti"], -x["bronzi"], x["atleta"]),
    )[:120]

    out_olimpici = {
        "aggiornato": NOW.strftime("%d/%m/%Y %H:%M"),
        "anno": f"dal {datetime.strptime(OLIMPICI_START_DATE, '%Y-%m-%d').strftime('%d/%m/%Y')}",
        "totale_gare_stagione": len(all_races),
        "gare": all_races[:150],
        "classifica_vittorie": classifica,
    }
    with open(OUTPUT_OLIMPICI, "w", encoding="utf-8") as f:
        json.dump(out_olimpici, f, ensure_ascii=False, indent=2)
    print(f"🏅 Salvate {len(all_races)} gare (dal {OLIMPICI_START_DATE}) e {len(classifica)} atleti in {OUTPUT_OLIMPICI}")


def main():
    t0 = time.monotonic()
    aggiorna_diritti_tv()
    aggiorna_sport_olimpici()
    print(f"✅ Sezioni extra completate in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
