import concurrent.futures
import email.utils
import html as html_lib
import json
import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dati_tv import PAESI_TV, http_get

try:
    import biathlonresults
except ImportError:
    biathlonresults = None

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")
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
    "gennaio": 1, "gen": 1, "febbraio": 2, "feb": 2, "marzo": 3, "mar": 3,
    "aprile": 4, "apr": 4, "maggio": 5, "mag": 5, "giugno": 6, "giu": 6,
    "luglio": 7, "lug": 7, "agosto": 8, "ago": 8, "settembre": 9, "set": 9, "sett": 9,
    "ottobre": 10, "ott": 10, "novembre": 11, "nov": 11, "dicembre": 12, "dic": 12,
}

WIKI_OLY_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/2.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}

COUNTRY_TO_NOC = {
    "italy": "ITA", "italia": "ITA", "norway": "NOR", "norvegia": "NOR",
    "france": "FRA", "francia": "FRA", "germany": "GER", "germania": "GER",
    "austria": "AUT", "switzerland": "SUI", "svizzera": "SUI",
    "united states": "USA", "united states of america": "USA", "usa": "USA", "stati uniti": "USA",
    "canada": "CAN", "sweden": "SWE", "svezia": "SWE", "finland": "FIN", "finlandia": "FIN",
    "slovenia": "SLO", "croatia": "CRO", "croazia": "CRO", "serbia": "SRB",
    "czech republic": "CZE", "czechia": "CZE", "repubblica ceca": "CZE",
    "slovakia": "SVK", "slovacchia": "SVK", "poland": "POL", "polonia": "POL",
    "hungary": "HUN", "ungheria": "HUN", "romania": "ROU", "bulgaria": "BUL",
    "great britain": "GBR", "united kingdom": "GBR", "gran bretagna": "GBR", "england": "GBR", "scotland": "GBR",
    "netherlands": "NED", "the netherlands": "NED", "olanda": "NED", "paesi bassi": "NED",
    "belgium": "BEL", "belgio": "BEL", "spain": "ESP", "spagna": "ESP",
    "portugal": "POR", "portogallo": "POR", "greece": "GRE", "grecia": "GRE",
    "turkey": "TUR", "türkiye": "TUR", "turchia": "TUR", "ukraine": "UKR", "ucraina": "UKR",
    "kazakhstan": "KAZ", "japan": "JPN", "giappone": "JPN",
    "south korea": "KOR", "republic of korea": "KOR", "korea": "KOR", "corea del sud": "KOR",
    "china": "CHN", "people's republic of china": "CHN", "cina": "CHN",
    "australia": "AUS", "new zealand": "NZL", "nuova zelanda": "NZL",
    "brazil": "BRA", "brasile": "BRA", "argentina": "ARG", "chile": "CHI", "cile": "CHI",
    "south africa": "RSA", "sudafrica": "RSA", "egypt": "EGY", "egitto": "EGY",
    "india": "IND", "denmark": "DEN", "danimarca": "DEN", "estonia": "EST",
    "latvia": "LAT", "lettonia": "LAT", "lithuania": "LTU", "lituania": "LTU",
    "moldova": "MDA", "montenegro": "MNE", "north macedonia": "MKD",
    "iceland": "ISL", "islanda": "ISL", "georgia": "GEO", "andorra": "AND",
    "mexico": "MEX", "messico": "MEX", "chinese taipei": "TPE", "taiwan": "TPE",
    "hong kong": "HKG", "hong kong, china": "HKG", "bosnia and herzegovina": "BIH",
    "albania": "ALB", "israel": "ISR", "israele": "ISR", "luxembourg": "LUX", "lussemburgo": "LUX",
    "russia": "RUS", "russian federation": "RUS", "roc": "RUS", "oar": "RUS",
    "belarus": "BLR", "bielorussia": "BLR",
    "individual neutral athletes": "AIN", "neutral athletes": "AIN", "neutral athletes a": "AIN", "neutral athletes b": "AIN",
    "monaco": "MON", "liechtenstein": "LIE", "san marino": "SMR", "cyprus": "CYP",
    "ireland": "IRL", "republic of ireland": "IRL", "irlanda": "IRL",
    "armenia": "ARM", "azerbaijan": "AZE", "uzbekistan": "UZB", "kyrgyzstan": "KGZ",
    "mongolia": "MGL", "thailand": "THA", "malaysia": "MAS", "singapore": "SGP",
    "philippines": "PHI", "indonesia": "INA", "iran": "IRI", "qatar": "QAT",
    "united arab emirates": "UAE", "uae": "UAE", "jamaica": "JAM", "puerto rico": "PUR",
    "cuba": "CUB", "colombia": "COL", "peru": "PER", "ecuador": "ECU", "venezuela": "VEN",
    "kenya": "KEN", "ethiopia": "ETH", "uganda": "UGA", "morocco": "MAR", "tunisia": "TUN",
    "algeria": "ALG", "nigeria": "NGR", "bahrain": "BRN", "kuwait": "KUW", "saudi arabia": "KSA",
    "trinidad and tobago": "TTO", "bahamas": "BAH", "barbados": "BAR", "dominican republic": "DOM",
}

NOC_TO_IT_COUNTRY = {
    "ITA": "Italia", "NOR": "Norvegia", "FRA": "Francia", "GER": "Germania",
    "AUT": "Austria", "SUI": "Svizzera", "USA": "USA", "CAN": "Canada",
    "SWE": "Svezia", "FIN": "Finlandia", "SLO": "Slovenia", "CRO": "Croazia",
    "SRB": "Serbia", "CZE": "Rep. Ceca", "SVK": "Slovacchia", "POL": "Polonia",
    "HUN": "Ungheria", "ROU": "Romania", "BUL": "Bulgaria", "GBR": "Gran Bretagna",
    "NED": "Olanda", "BEL": "Belgio", "ESP": "Spagna", "POR": "Portogallo",
    "GRE": "Grecia", "TUR": "Turchia", "UKR": "Ucraina", "KAZ": "Kazakistan",
    "JPN": "Giappone", "KOR": "Corea del Sud", "CHN": "Cina", "AUS": "Australia",
    "NZL": "Nuova Zelanda", "BRA": "Brasile", "ARG": "Argentina", "CHI": "Cile",
    "RSA": "Sudafrica", "EGY": "Egitto", "IND": "India", "DEN": "Danimarca",
    "EST": "Estonia", "LAT": "Lettonia", "LTU": "Lituania", "MDA": "Moldavia",
    "MNE": "Montenegro", "MKD": "Macedonia del Nord", "ISL": "Islanda", "GEO": "Georgia",
    "AND": "Andorra", "MEX": "Messico", "TPE": "Taipei Cinese", "HKG": "Hong Kong",
    "BIH": "Bosnia", "ALB": "Albania", "ISR": "Israele", "LUX": "Lussemburgo",
    "RUS": "Russia", "BLR": "Bielorussia", "AIN": "Atleti Neutrali", "MON": "Monaco",
    "LIE": "Liechtenstein", "SMR": "San Marino", "CYP": "Cipro", "IRL": "Irlanda",
    "ARM": "Armenia", "AZE": "Azerbaigian", "UZB": "Uzbekistan", "KGZ": "Kirghizistan",
    "MGL": "Mongolia", "THA": "Thailandia", "MAS": "Malesia", "SGP": "Singapore",
    "PHI": "Filippine", "INA": "Indonesia", "IRI": "Iran", "QAT": "Qatar",
    "UAE": "Emirati Arabi", "JAM": "Giamaica", "PUR": "Porto Rico", "CUB": "Cuba",
    "COL": "Colombia", "PER": "Perù", "ECU": "Ecuador", "VEN": "Venezuela",
    "KEN": "Kenya", "ETH": "Etiopia", "UGA": "Uganda", "MAR": "Marocco",
    "TUN": "Tunisia", "ALG": "Algeria", "NGR": "Nigeria", "BRN": "Bahrein",
}

VALID_NOC_CODES = set(NOC_TO_IT_COUNTRY.keys()) | set(COUNTRY_TO_NOC.values())

COUNTRY_NAMES_SORTED = sorted(COUNTRY_TO_NOC.keys(), key=len, reverse=True)
COUNTRY_NAME_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in COUNTRY_NAMES_SORTED) + r")\b",
    re.I,
)


def _now_roma():
    return datetime.now(TZ_ROMA)


def _season_years(now=None):
    n = now or _now_roma()
    start = n.year if n.month >= 8 else n.year - 1
    return start, start + 1


def _http_text(url, headers=None, timeout=14, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def _http_json(url, headers=None, timeout=14, impersonate=False):
    hdrs = dict(headers or {})
    hdrs.setdefault("Accept", "application/json")
    txt = _http_text(url, headers=hdrs, timeout=timeout, impersonate=impersonate)
    if txt and txt.lstrip().startswith(("[", "{")):
        try:
            return json.loads(txt)
        except Exception:
            pass
    return None


def _clean_html(txt):
    if not txt:
        return ""
    s = str(txt)
    if "<" in s and ">" in s:
        s = BeautifulSoup(s, "html.parser").get_text(" ", strip=True)
    s = html_lib.unescape(s)
    out = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", out)


def _ascii_fold(s):
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", str(s or ""))
        if not unicodedata.combining(ch)
    ).lower()


# ==============================================================================
# SEZIONE 1: DIRITTI TV, MEDIA BUSINESS & ASCOLTI TV
# ==============================================================================

BAD_TRANSL_CACHE_VALUES = {
    "la squadra", "francia occidentale", "televisione francese", "mercato del piede",
    "televisione avanzata", "oggi", "dwdl", "espn", "rmc sport", "digital-news.it",
    "ouest-france", "l'équipe", "france tv", "jean-marc morandini",
}

OUTLET_TAIL_RE = re.compile(
    r"(?:sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|"
    r"digital-?news(?:\.it)?|calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl(?:\.de)?|"
    r"digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|ouest-?france|rmc\s*sport|franceinfo|"
    r"france\s*tv|le\s+parisien|le\s+figaro|le\s+monde|eurosport|reuters|bbc|espn|"
    r"yahoo\s+sports|bild|die\s+zeit|kronen\s*zeitung|der\s+standard|foot\s+mercato|"
    r"madeinfoot|onze\s+mondial|sport\s+buzz\s+business|2playbook|palco23|mkt\s*esportivo|"
    r"motorsport-total|goal\.com|rxtvinfo|sportico|front\s+office\s+sports|"
    r"awful\s+announcing|sports\s+media\s+watch|world\s+soccer\s+talk|"
    r"the\s+guardian|telegraph|sky\s+sports?|sports\s+illustrated|tradingview|"
    r"la\s+naci[oó]n|clar[ií]n|infobae|tyc\s+sports|uol|lance!|ge\.globo|o\s+jogo|a\s+bola|record)",
    re.I,
)


def _strip_outlet_suffix(title, is_gn=False):
    t = re.sub(r"\s+", " ", html_lib.unescape(title or "")).strip()
    if not t:
        return "", ""
    for sep in (" - ", " | ", " – ", " — "):
        if sep in t:
            head, tail = t.rsplit(sep, 1)
            tail_c = tail.strip()
            if len(head.strip()) >= 18 and 2 <= len(tail_c) <= 45:
                if OUTLET_TAIL_RE.search(tail_c):
                    return head.strip(), tail_c
                if is_gn and len(tail_c.split()) <= 4 and not re.search(r"\d{4}|serie\s*a|ligue\s*1|champions|formula|motogp|diritti|rights", tail_c, re.I):
                    return head.strip(), tail_c
    return t, ""


def _load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    cleaned = {}
                    for k, v in d.items():
                        if not isinstance(k, str) or not isinstance(v, str):
                            continue
                        ks, vs = k.strip(), html_lib.unescape(v.strip())
                        if len(ks) < 15 or vs.lower() in BAD_TRANSL_CACHE_VALUES:
                            continue
                        if re.search(r"\s[-|]\s(?:Sportcal|SportBusiness|Broadband TV News|Advanced Television|L'Équipe|Ouest-France|RMC Sport|ESPN)$", ks, re.I):
                            continue
                        cleaned[ks] = vs
                    return cleaned
        except Exception:
            pass
    return {}


def _save_transl_cache(cache):
    try:
        if len(cache) > 5000:
            cache = dict(list(cache.items())[-3500:])
        with open(CACHE_TRANSL_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _looks_italian(text):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return False
    low = f" {txt.lower()} "
    it_words = (
        " il ", " lo ", " gli ", " le ", " della ", " dello ", " dei ", " degli ", " delle ",
        " alla ", " alle ", " dal ", " dalla ", " dai ", " dalle ", " nel ", " nella ", " nei ", " nelle ",
        " sul ", " sulla ", " sui ", " sulle ", " per ", " tra ", " fra ", " che ", " non ", " più ",
        " diritti ", " ascolti ", " spettatori ", " telespettatori ", " chiaro ",
        " esclusiva ", " esclusivo ", " asta ", " aste ", " bando ", " bandi ",
        " trattative ", " offerte ", " offerta ", " rinnova ", " rinnovo ",
        " acquisisce ", " acquisiti ", " conquista ", " sfida ", " sfidano ",
        " accordo ", " accordi ", " milioni ", " miliardi ", " emittente ",
        " piattaforma ", " piattaforme ", " gratuito ", " gratuita ", " gratis ",
        " campionato ", " stagione ", " stagioni ", " fino al ", " trasmetter",
        " coppa italia ", " supercoppa ", " serie a ", " serie b ", " mondiali ",
        " olimpiadi ", " partita ", " partite ", " diretta ", " raddoppia ",
        " giornata ", " calcio ", " crescita ", " nuovo ", " nuova ", " esteri ",
    )
    foreign_words = (
        " the ", " and ", " with ", " from ", " over ", " after ", " into ", " to ", " of ", " is ", " are ",
        " rights ", " deal ", " broadcast ", " secures ", " acquires ", " extends ", " pulls out ",
        " walks away ", " withdraws ", " wins ", " awards ", " bids ", " bidding ", " streaming ",
        " subscribers ", " viewers ", " ratings ", " broadcaster ", " network ",
        " derechos ", " audiovisual", " cadena ", " emisión ", " los ", " las ", " para ", " por ", " transmite ", " mundial femenino ",
        " droits ", " diffusion ", " chaîne ", " chaînes ", " diffuseur ", " enchères ", " s'offre ", " rafle ",
        " décroche ", " pour ", " avec ", " les ", " des ", " du ", " dans ", " sur ", " est ", " sont ",
        " à ", " selon ", " devant ", " contre ", " entre ", " en clair ", " gratuit ",
        " übertragungsrechte ", " fernsehrechte ", " medienrechte ", " tv-rechte ", " sportrechte ",
        " sichert ", " für ", " ausstieg ", " verlängert ", " zurück ", " verliert ", " steigt ", " kostenlos ",
        " und ", " oder ", " der ", " die ", " das ", " mit ", " von ", " bei ", " über ", " nach ",
        " direitos ", " transmissão ", " emissora ", " campeonato ", " grátis ", " sul-americana ", " exibirá ",
    )
    it_hits = sum(1 for w in it_words if w in low)
    foreign_hits = sum(1 for w in foreign_words if w in low)
    if foreign_hits >= 2:
        return False
    if it_hits >= 1 and foreign_hits == 0:
        return True
    if it_hits >= 2 and it_hits > foreign_hits * 2:
        return True
    return bool(re.search(r"\b\w+(?:à|ò|ù|ì)\b", txt) and foreign_hits == 0)


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    q_tr = quote_plus(txt[:750])
    raw = _http_text(
        f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={q_tr}",
        timeout=8,
        impersonate=False,
    )
    if raw:
        try:
            arr = json.loads(raw)
            if isinstance(arr, list) and arr and isinstance(arr[0], list):
                tr = re.sub(
                    r"\s+",
                    " ",
                    "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0]),
                ).strip()
                tr = html_lib.unescape(tr)
                if tr and tr.lower() not in BAD_TRANSL_CACHE_VALUES:
                    cache[txt] = tr
                    return tr
        except Exception:
            pass
    return txt


def _parse_pubdate(s):
    if not s:
        return None
    s = html_lib.unescape(str(s)).strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_UTC)
        return dt.astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:?\d{2})?)?", s)
    if m:
        try:
            if m.group(7) and m.group(7) != "Z":
                return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZ_ROMA)
            tz = TZ_UTC if m.group(7) == "Z" else TZ_ROMA
            return datetime(
                int(m.group(1)), int(m.group(2)), int(m.group(3)),
                int(m.group(4) or 12), int(m.group(5) or 0), int(m.group(6) or 0),
                tzinfo=tz,
            ).astimezone(TZ_ROMA)
        except Exception:
            pass
    m_de = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", s)
    if m_de:
        try:
            return datetime(int(m_de.group(3)), int(m_de.group(2)), int(m_de.group(1)), 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            pass
    m_txt = re.search(r"\b(\d{1,2})\s+(" + "|".join(MONTHS_EN_IT.keys()) + r")\s+(\d{4})\b", s.lower())
    if m_txt:
        try:
            return datetime(int(m_txt.group(3)), MONTHS_EN_IT[m_txt.group(2)], int(m_txt.group(1)), 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            pass
    m_en = re.search(r"\b(" + "|".join(MONTHS_EN_IT.keys()) + r")\s+(\d{1,2}),?\s+(\d{4})\b", s.lower())
    if m_en:
        try:
            return datetime(int(m_en.group(3)), MONTHS_EN_IT[m_en.group(1)], int(m_en.group(2)), 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            pass
    return None


def _extract_rss_items(xml_text):
    items = []
    if not xml_text or "<" not in xml_text:
        return items
    try:
        root = ET.fromstring(xml_text.strip().encode("utf-8", errors="ignore"))
    except Exception:
        return items
    loc = lambda el: el.tag.split("}", 1)[-1].lower() if isinstance(el.tag, str) else ""
    if loc(root) == "feed":
        for entry in root.iter():
            if loc(entry) != "entry":
                continue
            title = desc = link = pub = ""
            for ch in entry:
                t = loc(ch)
                if t == "title" and ch.text:
                    title = _clean_html(ch.text)
                elif t in ("summary", "content") and ch.text and not desc:
                    desc = _clean_html(ch.text)
                elif t == "link" and (ch.attrib.get("href") or ch.text) and (not link or ch.attrib.get("rel", "alternate") == "alternate"):
                    link = (ch.attrib.get("href") or ch.text or "").strip()
                elif t in ("published", "updated") and ch.text and not pub:
                    pub = ch.text.strip()
            if title and link:
                items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": "", "source_url": ""})
    else:
        for it in root.iter():
            if loc(it) != "item":
                continue
            title = desc = link = pub = source = source_url = ""
            for ch in it:
                t = loc(ch)
                if t == "title" and ch.text:
                    title = _clean_html(ch.text)
                elif t in ("description", "encoded") and ch.text:
                    cand = _clean_html(ch.text)
                    if len(cand) > len(desc):
                        desc = cand
                elif t == "link" and ch.text and not link:
                    link = ch.text.strip()
                elif t in ("pubdate", "date", "published") and ch.text and not pub:
                    pub = ch.text.strip()
                elif t == "source" and ch.text:
                    source = _clean_html(ch.text)
                    source_url = (ch.attrib.get("url") or "").strip()
            if title and link:
                items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": source, "source_url": source_url})
    return items


def _build_guide_channel_patterns():
    patterns = [
        ("DAZN", r"\bdazn\b"),
        ("Sky Sport", r"\bsky\s*(?:sport|sports|calcio|f1|motogp|tennis|arena|deutschland|italia|uk)?\b|\bsky\b(?=.*\b(?:diritti|rights|champions|f1|formula|serie|bundesliga|premier|ascolti)\b)"),
        ("NOW", r"\bnow\s*tv\b|\bsu\s+now\b|\bsky\s+e\s+now\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*3|\s*play)?\b"),
        ("Mediaset", r"\bmediaset(?:\s*infinity)?\b|\bcanale\s*5\b|\bitali[ae]?\s*1\b|\b20\s+mediaset\b"),
        ("TV8", r"\btv8\b"),
        ("NOVE / Discovery", r"\bnove\b(?=.*\b(?:tennis|slams?|olimpi|euro|discovery|wbd|chiaro|ascolti)\b)|\bdiscovery\s*\+|\bdiscovery\s+plus\b|\bwbd\b|\bwarner\s+bros\.?\s*discovery\b"),
        ("Eurosport", r"\beurosport\b"),
        ("HBO Max", r"\bhbo\s*max\b"),
        ("Prime Video", r"\b(?:amazon\s+)?prime\s+video\b"),
        ("Netflix", r"\bnetflix\b"),
        ("Apple TV", r"\bapple\s*tv\+?\b|\bapple\b(?=.*\b(?:rights|diritti|rechte|f1|formula|mls)\b)"),
        ("Disney+", r"\bdisney\s*\+|\bdisney\s+plus\b"),
        ("Sportitalia", r"\bsportitalia\b"),
        ("SuperTennis", r"\bsupertennis\b"),
        ("LBA TV", r"\blba\s*tv\b"),
        ("Como TV", r"\bcomo\s*tv\b"),
        ("PallamanoTV", r"\bpallamano\s*tv\b"),
        ("Fencing TV", r"\bfencing\s*tv\b"),
        ("Eurovision Sport", r"\beurovision\s*sport\b"),
        ("Sportdigital", r"\bsportdigital(?:\s*(?:fussball|fußball|1\+|2|edge))?\b"),
        ("RTL", r"\brtl(?:\s*(?:deutschland|nitro|up|\+|television))?\b"),
        ("MagentaSport", r"\bmagentasport\b|\bmagenta\s+sport\b"),
        ("Dyn", r"\bdyn(?:\s+sport|\s+media)?\b"),
        ("DF1", r"\bdf1\b"),
        ("Sport1", r"\bsport\s*1\b"),
        ("ProSieben / SAT.1", r"\bprosieben(?:\s*maxx)?\b|\bsat\.?\s*1\b"),
        ("ARD / ZDF", r"\bard\b|\bzdf\b|\bdas\s+erste\b"),
        ("ORF", r"\borf(?:\s*1|\s*sport\+?)?\b"),
        ("ServusTV", r"\bservus\s*tv\b"),
        ("RSI", r"\brsi(?:\s*la\s*2|\s*play)?\b"),
        ("ESPN", r"\bespn(?:\+| plus| deportes| brasil)?\b"),
        ("FOX Sports", r"\bfox\s+sports?\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"),
        ("Premier Sports", r"\bpremier\s+sports?\b"),
        ("CBS / Paramount+", r"\bcbs\s+sports\b|\bparamount\+\b"),
        ("NBC / Peacock", r"\bnbc(?:\s+sports|\s+universal)?\b|\bpeacock\b"),
        ("Yahoo Sports Network", r"\byahoo\s+sports(?:\s+network)?\b"),
        ("BBC", r"\bbbc(?:\s+sport|\s+one|\s+two|\s+iplayer)?\b"),
        ("ITV", r"\bitv(?:\s*1|\s*4|\s*x|\s+sport)?\b"),
        ("Channel 4 / 5", r"\bchannel\s*[45]\b"),
        ("Canal+", r"\bcanal\s*\+|\bcanal\s+plus\b"),
        ("beIN Sports", r"\bbein\s*sports?\b"),
        ("TF1", r"\btf1\b"),
        ("France Télévisions", r"\bfrance\s+t[ée]l[ée]visions\b|\bfrance\s+[234]\b"),
        ("L'Équipe TV", r"\b(?:la\s+cha[îi]ne\s+)?l['’]?[eé]quipe\b(?=.*\b(?:tv|cha[îi]ne|droits|diffuseur)\b)"),
        ("Movistar+", r"\bmovistar(?:\s*\+|\s+plus)?\b"),
        ("RTVE / Teledeporte", r"\brtve\b|\btve\b|\bteledeporte\b"),
        ("Digi Sport", r"\bdigi\s*sport\b"),
        ("Prima Sport", r"\bprima\s*sport\b"),
        ("Arena Sport", r"\barena\s*sport\b"),
        ("TVP Sport", r"\btvp(?:\s*sport)?\b"),
        ("Polsat Sport", r"\bpolsat(?:\s*sport)?\b"),
        ("ČT sport", r"\b(?:čt|ct)\s*sport\b"),
        ("ERT / Action 24", r"\bert(?:\s*flix|\s*[123])?\b|\baction\s*24\b"),
        ("TRT / HT Spor", r"\btrt(?:\s*spor|\s*[13])?\b|\bht\s*spor\b"),
        ("Globo / GE TV", r"\b(?:tv\s+)?globo\b|\bge\s*tv\b"),
        ("CazéTV", r"\bcaz[eé]\s*tv\b"),
        ("Xsports", r"\bxsports\b"),
        ("Telefe", r"\btelefe\b"),
        ("FIFA+", r"\bfifa\s*\+|\bfifa\s+plus\b"),
        ("UEFA.tv", r"\buefa\.tv\b"),
        ("ON Sport", r"\bon\s*(?:time\s*)?sports?\b"),
        ("SportyTV / SABC", r"\bsportytv\b|\bsabc\b"),
        ("TCS GO", r"\btcs\s*go\b"),
        ("Viaplay", r"\bviaplay\b"),
        ("Ziggo Sport", r"\bziggo(?:\s+sport)?\b"),
        ("Sport TV PT", r"\bsport\s*tv\b"),
        ("StarzPlay", r"\bstarzplay\b"),
        ("Play Sports", r"\bplay\s+sports\b"),
        ("Samsung TV Plus", r"\bsamsung\s+tv\s+plus\b"),
        ("TikTok / YouTube", r"\btiktok\b|\byoutube\b(?=.*\b(?:rights|diritti|stream|live|channel|fast|gr[áa]tis|gratuit\w*|chiaro|sul-?americana|sudamericana|libertadores)\b)"),
    ]
    seen = {p[0].lower() for p in patterns}
    blocked_exact = {
        "live", "sport", "sports", "tv", "free", "extra", "plus", "play", "uno", "due",
        "news", "max", "one", "two", "hd", "band", "france", "italia", "italy", "spain",
        "spagna", "germany", "germania", "england", "inghilterra", "canada", "brasil",
        "brazil", "mexico", "messico", "japan", "giappone", "china", "cina", "usa",
        "world", "europa", "europe", "arena", "prime", "super", "premier", "channel",
        "canal", "show", "star", "gold", "goal", "team", "club", "open", "media",
        "rmc sport", "l'équipe", "l'equipe", "tele", "radio", "flash", "focus",
    }
    for p_name, p_data in (PAESI_TV or {}).items():
        if any(x in p_name for x in ("Free", "Pluto", "Plex", "Roku", "Samsung", "Rakuten")):
            continue
        for ch_lbl in (p_data.get("canali") or {}).keys():
            clean = re.sub(
                r"\s+(?:\d+|IT|UK|DE|FR|ES|US|BR|PT|PL|RO|GR|RS|HR|HU|CZ|SK|AL|BG|NL|BE|CH|AT|SE|NO|DK|FI|AU|NZ|CA|TR)$",
                "",
                re.sub(r"\s*\([^)]*\)", "", ch_lbl),
            ).strip()
            low = clean.lower()
            if (
                len(clean) >= 5
                and low not in blocked_exact
                and low not in seen
                and not any(low == s or (len(low) >= 6 and (low in s or s in low)) for s in seen)
            ):
                seen.add(low)
                patterns.append((clean, r"\b" + re.escape(low) + r"\b"))
    return patterns


RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+di\s+trasmissione|diritti\s+media|diritti\s+streaming|diritti\s+esteri|diritti\s+internazionali|"
    r"esclusiva|sublicenza|acquisisce|acquisit[oiae]|acquist[ao]\w*|si\s+aggiudica|rinnov[ao]|rinuncia|in\s+chiaro|gratis|gratuit\w*|modalit[àa]\s+gratuita|freezone|try\s*[&e]\s*buy|"
    r"bando\s+diritti|bando|asta\s+diritti|trattative\s+private|buste|pacchetti\s+diritti|media\s+company|canale\s+di\s+lega|"
    r"ascolti\s+tv|ascolti\s+(?:mondiali|serie\s*a|champions|f1|motogp|olimpiadi|rai|dazn|sky|mediaset|tv8)|auditel|telespettatori|spettatori|share\b|audience\b|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|exclusive\s+rights|sports\s+rights|"
    r"acquires?\s+(?:rights|broadcast)|secures?\s+rights|wins?\s+rights|lands?\s+rights|awards?\s+rights|strikes?\s+deal|strikes?\s+rights|"
    r"extends?\s+(?:deal|rights|partnership)|renews?\s+(?:deal|rights|partnership)|broadcast\s+deal|media\s+deal|rights\s+deal|"
    r"pulls?\s+out|walks?\s+away|withdraws?\s+from|tender|bidding|auction|sub-?licens\w*|free-to-air|fast\s+channel|"
    r"droits\s+tv|droits\s+de\s+diffusion|droits\s+audiovisuels|diffuseur|appel\s+d['’]offres|rafle|d[ée]croche|s['’]offre|en\s+clair|cha[îi]nes?\s+suppl[ée]mentaires|nouveaux?\s+canaux|lancement|nouvelles?\s+cha[îi]nes?|"
    r"derechos\s+tv|derechos\s+audiovisuales|en\s+abierto|tv\s+abierta|televisi[óo]n\s+abierta|transmite|transmitir[áa]|acuerdo|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|em\s+aberto|gr[áa]tis|exibir[áa]|vai\s+transmitir|acordo|"
    r"übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte|senderechte|ausstieg|bieter\w*|zurückzieh\w*|verlänger\w*|sichert\s+sich|kostenlos|frei\s+empfangbar|ohne\s+abo)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa|champions\s+league|europa\s+league|conference\s+league|uefa|fifa|"
    r"premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|ligue\s*2|coupe\s+de\s+france|copa\s+del\s+rey|fa\s+cup|dfb[\s\-]*pokal|"
    r"mondiali|mundial(?:\s+femenin\w*)?|copa\s+del\s+mundo|sul-?americana|sudamericana|libertadores|conmebol|world\s+cup|olimpiadi|olympics?|milano[\s-]*cortina|los\s+angeles\s+2028|"
    r"formula\s*1|formel[\s\-]*1|formule\s*1|f1\b|motogp|superbike|nba|wnba|eurolega|euroleague|lba\b|legabasket|"
    r"tennis|atp|wta|wimbledon|roland\s+garros|australian\s+open|us\s+open|volley|pallavolo|superlega|"
    r"rugby|champions\s+cup|epcr|six\s+nations|sei\s+nazioni|nfl|nhl|mlb|mls|ncaa|cricket|darts|"
    r"sci|biathlon|nuoto|swimming|atletica|pallamano|handball|scherma|calcio|football|soccer|fußball|fussball|basket|basketball|"
    r"sport\s+rights|sportrechte|sports\s+rights|diritti\s+sportivi|ascolti\s+tv|auditel|bein\s*sports|gran\s+premio|buenos\s+aires)\b",
    re.I,
)

BAD_NEWS_RE = re.compile(
    r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|calciomercato|fantacalcio|pronostico|quote\s+scommesse|odds|prediction|"
    r"how\s+to\s+watch|where\s+to\s+watch|dove\s+veder(?:la|lo|e)|dove\s+seguir(?:la|lo|e)|come\s+veder(?:la|lo|e)|"
    r"palinsesto\s+e\s+telecronisti|programmazione\s+e\s+telecronisti|orari,?\s*canali\s+e\s+telecronisti|calendario,?\s*orari,?\s*canali|"
    r"orari\s+e\s+diretta|programma\s+tv\s+oggi|sport\s+in\s+tv\s+oggi|big\s+match\s+in\s+diretta|"
    r"coupon|sconto|black\s+friday|recensione|cockpit|vertragsverl[äa]ngerung\s+(?:als|beim)\s+fahrer|"
    r"serie\s+tv|dramma\s+storico|masterchef|x\s*factor|sanremo|cinema|film\s+su|fiction|telenovela|intervista\s+esclusiva\s+a)\b",
    re.I,
)

SPAM_RIGHTS_RE = re.compile(
    r"(?:autoracing1|radio\s*g[üu]tersloh|radioguetersloh|giornale\s*motori|giornalemotori|karlobag|"
    r"formula\s*live\s*pulse|formulalivepulse|radioduisburg|radioherne|radiowestfalica|radiobielefeld|"
    r"radiokoeln|radiohagen|radioenneperuhr|radiolippe|radiobochum|radioessen|radiosauerland|"
    r"radiowuppertal|radiomk|android\s*mt|alloforfait|footeo|lesviolets|antichambre\.eu|"
    r"canal\s+supporters|thejudge13|dongqiudi|懂球帝|entrevue\.fr|jeanmarcmorandini|morandini)",
    re.I,
)

TRUSTED_GN_DOMAINS = {
    "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it", "italiaoggi.it",
    "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "adnkronos.com", "rainews.it", "sky.it",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportspromedia.com",
    "sportbusiness.com", "sportcal.com", "rxtvinfo.com", "sportsmediawatch.com", "frontofficesports.com",
    "awfulannouncing.com", "sportico.com", "worldsoccertalk.com", "sportsvideo.org", "broadcastnow.co.uk",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "reuters.com", "apnews.com",
    "variety.com", "hollywoodreporter.com", "espn.com", "lequipe.fr", "mediasportif.fr",
    "rmcsport.bfmtv.com", "ozap.com", "lemonde.fr", "lefigaro.fr", "challenges.fr",
    "2playbook.com", "palco23.com", "marca.com", "as.com", "mundodeportivo.com", "satkurier.pl",
    "mktesportivo.com", "digitalfernsehen.de", "quotenmeter.de", "dwdl.de", "kicker.de",
    "sportschau.de", "sport1.de", "ran.de", "motorsport-total.com", "sportsbusiness.at",
    "dazngroup.com", "dazn.com", "telesatellite.com", "satellifacts.com", "footmercato.net",
    "sportune.20minutes.fr", "abola.pt", "ojogo.pt", "record.pt", "maisfutebol.iol.pt",
    "rtbf.be", "nieuwsblad.be", "dhnet.be", "lalibre.be", "hln.be",
    "lanacion.com.ar", "clarin.com", "infobae.com", "tycsports.com", "ambito.com", "telefe.com",
    "uol.com.br", "globo.com", "lance.com.br", "espn.com.br", "maquinadoesporte.com.br", "terra.com.br",
}

AUTHORITATIVE_MEDIA_KEYS = (
    "calcio e finanza", "digital-news", "sporteconomy", "dday", "il sole 24 ore",
    "italiaoggi", "milanofinanza", "sportspro", "sportbusiness", "sportcal",
    "broadband tv news", "advanced television", "rxtvinfo", "sports media watch",
    "front office sports", "awful announcing", "sportico", "world soccer talk",
    "dwdl", "digitalfernsehen", "quotenmeter", "mediasportif",
    "l'équipe médias", "2playbook", "palco23", "mkt esportivo", "sportdigital presse",
    "dazn group",
)


def _host_matches_trusted(url_or_domain):
    if not url_or_domain:
        return False
    host = urlparse(url_or_domain if "://" in url_or_domain else f"https://{url_or_domain}").netloc.lower().removeprefix("www.")
    return any(host == d or host.endswith(f".{d}") for d in TRUSTED_GN_DOMAINS)


def _clean_rights_desc(desc, title, src_lbl):
    d = html_lib.unescape(desc or "").strip()
    if not d:
        return ""
    d = re.sub(
        r"(?:\s*(?:The\s+post|Der\s+Beitrag|L['’]articolo|Il\s+post)\s+.{5,140}?\s+(?:appeared\s+first\s+on|erschien\s+zuerst\s+auf|apparso\s+per\s+la\s+prima\s+volta\s+su|sembra\s+essere\s+il\s+primo\s+su)\b.*$|"
        r"\s*Leggi\s+l['’]?articolo\s+completo.*$|\s*\[(?:\.\.\.|…)\]\s*$)",
        "",
        d,
        flags=re.I,
    ).strip()
    if src_lbl and _ascii_fold(d) == _ascii_fold(src_lbl):
        return ""
    if _ascii_fold(d) in BAD_TRANSL_CACHE_VALUES:
        return ""
    t_fold = _ascii_fold(title)
    d_fold = _ascii_fold(d)
    if t_fold and d_fold.startswith(t_fold[:min(35, len(t_fold))]):
        rest = d[len(title):].strip(" -–—:.")
        if src_lbl and _ascii_fold(rest) == _ascii_fold(src_lbl):
            return ""
        d = rest
    if src_lbl and _ascii_fold(d).endswith(_ascii_fold(src_lbl)) and len(d) - len(src_lbl) < 25:
        return ""
    if len(d.split()) <= 3:
        return ""
    if len(d) > 220:
        d = d[:217].rsplit(" ", 1)[0] + "..."
    return d


def _scarica_html_news_cards():
    out = []
    for src_name, page_url, base_u in (
        ("Calcio e Finanza", "https://www.calcioefinanza.it/category/media/", "https://www.calcioefinanza.it/"),
        ("Digital-News", "https://www.digital-news.it/news/sport/", "https://www.digital-news.it/"),
        ("Advanced Television", "https://www.advanced-television.com/category/articles/", "https://www.advanced-television.com/"),
        ("2Playbook", "https://www.2playbook.com/", "https://www.2playbook.com/"),
        ("Palco23", "https://www.palco23.com/", "https://www.palco23.com/"),
    ):
        html = _http_text(page_url, timeout=14, impersonate=True)
        if not html:
            continue
        sp, seen_u = BeautifulSoup(html, "html.parser"), set()
        for art in sp.find_all(["article", "div", "li"], class_=re.compile(r"post|article|entry|td_module|news|card|item", re.I)):
            a, h_el = art.find("a", href=True), art.find(["h1", "h2", "h3", "h4"])
            tit_el = h_el.find("a") if (h_el and h_el.find("a")) else (h_el or a)
            if not tit_el:
                continue
            href_raw = tit_el.get("href") or (a["href"] if a else "")
            href = urljoin(base_u, href_raw.strip())
            tit = _clean_html(tit_el.get_text(" ", strip=True))
            if not href or href in seen_u or len(tit) < 18:
                continue
            seen_u.add(href)
            p_el, t_el = art.find("p"), art.find("time")
            desc = _clean_html(p_el.get_text(" ", strip=True)) if p_el else ""
            pub_s = (t_el.get("datetime") or t_el.get_text(" ", strip=True)) if t_el else ""
            if not pub_s:
                m_u_dt = re.search(r"/(202\d)/(\d{2})/(\d{2})/", href)
                if m_u_dt:
                    pub_s = f"{m_u_dt.group(1)}-{m_u_dt.group(2)}-{m_u_dt.group(3)}"
            out.append({"title": tit, "desc": desc, "url": href, "pub": pub_s, "source": src_name, "source_url": base_u})
    return out


def _scarica_sportdigital_presse():
    out, html = [], _http_text("https://www.sportdigital.de/presse", timeout=12, impersonate=True)
    if not html:
        return out
    seen_t = set()
    for blk in BeautifulSoup(html, "html.parser").find_all(["div", "li", "article", "p"]):
        txt = _clean_html(blk.get_text(" ", strip=True))
        m = re.match(r"^(\d{1,2}\.\d{1,2}\.\d{4})\s*[:\-–]?\s*(.+)$", txt) if 25 <= len(txt) <= 380 else None
        if not m:
            continue
        headline = re.sub(r"\s*PDF-Download.*$", "", m.group(2).strip(), flags=re.I).strip()
        headline = re.sub(r"^Medienmitteilung\s*:\s*", "", headline, flags=re.I).strip()
        if len(headline) >= 15 and headline.lower() not in seen_t and re.search(r"sportdigital|pokal|cup|liga|rechte|fußball|coupe|türkiye|league|rugby|superliga", headline, re.I):
            seen_t.add(headline.lower())
            out.append({
                "title": f"Sportdigital: {headline}",
                "desc": "Comunicato ufficiale Sportdigital sui diritti TV acquisiti.",
                "url": "https://www.sportdigital.de/presse",
                "pub": m.group(1),
                "source": "Sportdigital Presse",
                "source_url": "https://www.sportdigital.de",
            })
    return out


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|lba|superlega|auditel|italia)\b", low) or any(
        s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "dday", "digital-news")
    ):
        return "🇮🇹 Italia"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|superbike|olimpiad|olympic|milano[\s-]*cortina|sci|biathlon|tennis|atp|wta|nuoto|atletica|scherma)\b", low):
        return "🏅 Motori & Olimpici"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|la\s*liga|bundesliga|ligue\s*1|scottish|uefa|fifa|mondiali|mundial|sul-?americana|sudamericana|libertadores|world\s+cup)\b", low):
        return "🇪🇺 Europa & Coppe"
    return "📡 Media & Streaming"


def _rights_story_signature(title_orig, title_it, canali):
    txt = _ascii_fold(f"{title_orig} {title_it}")
    props = []
    for k, pat in (
        ("seriea", r"\bserie\s*a\b"), ("serieb", r"\bserie\s*b\b"),
        ("coppaitalia", r"\bcoppa\s+italia\b"), ("supercoppa", r"\bsupercoppa\b"),
        ("ligue1", r"\bligue\s*1\b"), ("coupefrance", r"\bcoupe\s+de\s+france|\bcoppa\s+di\s+francia\b"),
        ("champions", r"\bchampions\s+league\b"), ("europa", r"\beuropa\s+league\b"), ("conference", r"\bconference\s+league\b"),
        ("premier", r"\bpremier\s+league\b"), ("laliga", r"\bla\s*liga|laliga\b"), ("bundesliga", r"\bbundesliga\b"),
        ("scottish", r"\bscottish|scozzese|spfl\b"), ("worldcup", r"\bworld\s+cup|mondiali|mundial|coppa\s+del\s+mondo\b"),
        ("sudamericana", r"\bsul-?americana|sudamericana\b"), ("libertadores", r"\blibertadores\b"),
        ("f1", r"\bformula\s*1|formel\s*1|\bf1\b"), ("motogp", r"\bmotogp\b"), ("nba", r"\bnba\b"), ("nfl", r"\bnfl\b"),
        ("epcr", r"\bepcr|european\s+rugby\b"), ("superleague_rl", r"\bsuper\s+league\b(?=.*rugby|\bdazn|\bsky)"),
        ("biathlon", r"\bbiathlon\b"), ("olympics", r"\bolympic|olimpiadi\b"),
    ):
        if re.search(pat, txt):
            props.append(k)
    bcs = sorted({re.sub(r"[^a-z0-9]", "", c.lower()) for c in canali[:3]})
    for k, pat in (
        ("bein", r"\bbein\b"), ("disney", r"\bdisney\b"), ("netflix", r"\bnetflix\b"),
        ("rtl", r"\brtl\b"), ("sky", r"\bsky\b"), ("dazn", r"\bdazn\b"),
        ("apple", r"\bapple\b"), ("amazon", r"\bamazon|prime\s+video\b"),
        ("mediaset", r"\bmediaset\b"), ("rai", r"\brai\b"), ("canalplus", r"\bcanal\+|canal\s+plus\b"),
        ("movistar", r"\bmovistar\b"), ("sportdigital", r"\bsportdigital\b"), ("eurosport", r"\beurosport\b"),
        ("bbc", r"\bbbc\b"), ("tnt", r"\btnt\b"), ("espn", r"\bespn\b"), ("premier_sp", r"\bpremier\s+sports\b"),
        ("avenue", r"\bavenue\s+capital\b"), ("telefe", r"\btelefe\b"),
    ):
        if re.search(pat, txt) and k not in bcs:
            bcs.append(k)
    bcs = sorted(set(bcs))[:3]
    action = ""
    if re.search(r"\b(?:pulls?\s+out|withdraw|ausstieg|ritira|perd[eo]n?o|lose|verlust)\b", txt):
        action = "exit"
    elif re.search(r"\b(?:senat|sénat|labrune|antitrust|tribunal|giudice|scontro|lawsuit)\b", txt):
        action = "gov"
    elif re.search(r"\b(?:ascolti|auditel|spettatori|viewers|ratings|record)\b", txt):
        action = "ratings"
    elif re.search(r"\b(?:bando|asta|tender|offert[ae]|bid|trattative|minimi)\b", txt):
        action = "bid"
    elif re.search(r"\b(?:wins?|secures?|acquires?|aggiudica|acquisis|vince|rinnov|extends?|renews?|sichert|accordo|deal|gratis|gratuit\w*|chiaro|en\s+clair|abierto|aberto|lancement|cha[îi]nes?|transmite|exibir[áa])\b", txt):
        action = "deal"
    geo_or_match = ""
    for g_tag, g_pat in (
        ("it", r"\b(?:italia|italy|milan|como|roma|lazio|juve|inter|napoli)\b"),
        ("fr", r"\b(?:francia|france|en\s+clair|frosinone|cha[îi]nes?)\b"),
        ("es", r"\b(?:spagna|spain|espa[ñn]a|en\s+abierto)\b"),
        ("pt", r"\b(?:portogallo|portugal|em\s+aberto)\b"),
        ("be", r"\b(?:belgio|belgium|belgique|belgi[ëe])\b"),
        ("de", r"\b(?:germania|germany|deutschland|kostenlos)\b"),
        ("ar", r"\b(?:argentina|telefe|buenos\s+aires)\b"),
        ("br", r"\b(?:brasile|brazil|brasil|sul-?americana)\b"),
    ):
        if re.search(g_pat, txt):
            geo_or_match = g_tag
            break
    if props and bcs:
        return f"{'+'.join(sorted(props[:2]))}|{'+'.join(bcs)}|{action}|{geo_or_match}"
    return None


def aggiorna_diritti_tv():
    now = _now_roma()
    print("📰 Aggiorno sezione Diritti TV...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = _load_transl_cache()

    rss_sources = [
        ("Calcio e Finanza", "https://www.calcioefinanza.it/category/media/feed/"),
        ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("SportsPro", "https://www.sportspro.com/feed/"),
        ("SportBusiness", "https://www.sportbusiness.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("RXTVinfo", "https://rxtvinfo.com/feed/"),
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed"),
        ("Sportico", "https://www.sportico.com/feed/"),
        ("World Soccer Talk", "https://worldsoccertalk.com/feed/"),
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("Digitalfernsehen.de", "https://www.digitalfernsehen.de/feed/"),
        ("Quotenmeter.de", "https://www.quotenmeter.de/rss/news.xml"),
        ("Motorsport-Total.com", "https://www.motorsport-total.com/rss_f1.xml"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("L'Équipe Médias", "https://www.lequipe.fr/rss/actu_rss_Medias.xml"),
        ("MKT Esportivo BR", "https://www.mktesportivo.com/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
    ]
    q_it = quote_plus('("diritti tv" OR "diritti sportivi" OR "ascolti" OR "in chiaro" OR "bando") (DAZN OR Sky OR Rai OR Mediaset OR Prime Video OR Netflix OR Disney OR Eurosport OR Sportitalia OR "Serie A" OR "Coppa Italia") -probabili -formazioni -"dove vedere"')
    q_en = quote_plus('("broadcast rights" OR "media rights" OR "TV rights" OR "rights deal") (DAZN OR Sky OR RTL OR ESPN OR Netflix OR Disney OR BBC OR TNT OR Premier OR Champions OR Formula 1)')
    q_de = quote_plus('(RTL OR Sky OR DAZN OR Sportdigital OR MagentaSport OR Dyn) (Übertragungsrechte OR TV-Rechte OR Sportrechte OR "Formel 1" OR Ausstieg)')
    q_es = quote_plus('("derechos tv" OR "derechos audiovisuales") (DAZN OR Movistar OR RTVE OR LaLiga)')
    q_fr = quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR Disney OR "France Télévisions" OR "Ligue 1")')
    q_dazn_it = quote_plus('DAZN ("in chiaro" OR "gratis" OR "senza abbonamento" OR "freezone") when:10d')
    q_dazn_fr = quote_plus('DAZN ("en clair" OR "gratuit" OR "DAZN Gratuit") when:10d')
    q_dazn_es = quote_plus('DAZN ("en abierto" OR "gratis" OR "gratuito") when:10d')
    q_dazn_pt = quote_plus('DAZN ("em aberto" OR "grátis" OR "gratuito") when:10d')
    q_dazn_de = quote_plus('DAZN ("kostenlos" OR "frei empfangbar" OR "ohne Abo") when:10d')
    q_dazn_be = quote_plus('DAZN ("gratuit" OR "gratis") (Belgique OR Belgium) when:10d')
    q_ar = quote_plus('(Telefe OR "tv abierta") ("MotoGP" OR "Mundial Femenino" OR "Buenos Aires" OR deportes) when:10d')
    q_br = quote_plus('(ESPN OR "TNT Sports" OR Globo) (YouTube OR grátis OR direitos) ("Sul-Americana" OR Libertadores) when:10d')
    q_bein_fr = quote_plus('"beIN Sports" ("chaînes" OR "canaux" OR "droits" OR "Ligue 1" OR "Ligue Europa") when:10d')
    gn_guide = [
        ("Google News IT", f"https://news.google.com/rss/search?q={q_it}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News IT-DAZN", f"https://news.google.com/rss/search?q={q_dazn_it}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", f"https://news.google.com/rss/search?q={q_en}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News DE", f"https://news.google.com/rss/search?q={q_de}&hl=de&gl=DE&ceid=DE:de"),
        ("Google News DE-DAZN", f"https://news.google.com/rss/search?q={q_dazn_de}&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ES", f"https://news.google.com/rss/search?q={q_es}&hl=es&gl=ES&ceid=ES:es"),
        ("Google News ES-DAZN", f"https://news.google.com/rss/search?q={q_dazn_es}&hl=es&gl=ES&ceid=ES:es"),
        ("Google News FR", f"https://news.google.com/rss/search?q={q_fr}&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News FR-DAZN", f"https://news.google.com/rss/search?q={q_dazn_fr}&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News FR-beIN", f"https://news.google.com/rss/search?q={q_bein_fr}&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News PT-DAZN", f"https://news.google.com/rss/search?q={q_dazn_pt}&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
        ("Google News BE-DAZN", f"https://news.google.com/rss/search?q={q_dazn_be}&hl=fr&gl=BE&ceid=BE:fr"),
        ("Google News AR", f"https://news.google.com/rss/search?q={q_ar}&hl=es-419&gl=AR&ceid=AR:es-419"),
        ("Google News BR", f"https://news.google.com/rss/search?q={q_br}&hl=pt-BR&gl=BR&ceid=BR:pt-419"),
    ]

    raw_items = []
    ex_r = concurrent.futures.ThreadPoolExecutor(max_workers=14)
    futs_r = {ex_r.submit(_http_text, url, None, 12, False): (src_name, url) for src_name, url in rss_sources + gn_guide}
    done_r, _ = concurrent.futures.wait(futs_r, timeout=45)
    for fut in done_r:
        src_name, _ = futs_r[fut]
        try:
            txt = fut.result()
            for it in _extract_rss_items(txt):
                it["source"] = it["source"] or src_name
                it["_is_gn"] = src_name.startswith("Google News")
                raw_items.append(it)
        except Exception:
            pass
    ex_r.shutdown(wait=False, cancel_futures=True)

    for it in _scarica_html_news_cards() + _scarica_sportdigital_presse():
        it["_is_gn"] = False
        raw_items.append(it)

    existing_by_url = {}
    if os.path.exists(OUTPUT_DIRITTI):
        try:
            with open(OUTPUT_DIRITTI, "r", encoding="utf-8") as f:
                old_d = json.load(f)
                for n in (old_d.get("notizie") or old_d.get("items") or []):
                    if n.get("url"):
                        existing_by_url[n["url"]] = n
        except Exception:
            pass

    cutoff_dt = now - timedelta(days=30)
    future_limit = now + timedelta(days=1)
    candidates = []

    for it in raw_items:
        raw_title, desc, url = it["title"], it["desc"], it["url"]
        if not raw_title or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        src_u = it.get("source_url", "")
        if SPAM_RIGHTS_RE.search(f"{raw_title} {url} {src_lbl} {src_u}"):
            continue
        if it.get("_is_gn") and not (
            _host_matches_trusted(src_u)
            or any(d.split(".")[0] in src_lbl.lower() for d in TRUSTED_GN_DOMAINS)
        ):
            continue

        title, outlet_tail = _strip_outlet_suffix(raw_title, is_gn=it.get("_is_gn", False))
        if outlet_tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = outlet_tail
        if SPAM_RIGHTS_RE.search(src_lbl):
            continue

        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue

        desc_clean = _clean_rights_desc(desc, title, src_lbl)
        full = f"{title} {desc_clean}".strip()

        is_dazn_free_news = bool(
            re.search(r"\bdazn\b", full, re.I)
            and re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|en\s+clair|en\s+abierto|em\s+aberto|kostenlos|freezone|try\s*[&e]\s*buy)\b", full, re.I)
        )
        if (BAD_NEWS_RE.search(title) or BAD_NEWS_RE.search(desc_clean)) and not is_dazn_free_news:
            continue
        if not RIGHTS_KW_RE.search(full):
            continue

        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        if not (SPORT_OR_COMP_RE.search(full) or (matched_chs and re.search(r"\b(?:diritti|rights|rechte|droits|derechos|ascolti|auditel|spettatori|telespettatori|share|ratings|viewers|derby|match|partita|partite|sport\w*|gratis|gratuit\w*|en\s+clair|en\s+abierto|em\s+aberto|cha[îi]nes?|canaux|transmite|exibir[áa])\b", full, re.I))):
            continue

        has_league_rights = bool(re.search(
            r"\b(?:lega\s+serie\s*a|serie\s*a|coppa\s+italia|supercoppa|uefa|fifa|lfp|laliga|premier\s+league|bundesliga|ligue\s*1|f1|formula\s*1|motogp|olimpiadi|olympics|sul-?americana|sudamericana|libertadores|mundial\s+femenin\w*|bein\s*sports|dazn|telefe|diritti\s+(?:tv|esteri|media|sportivi)|broadcast\s+rights|media\s+rights)\b",
            full,
            re.I,
        ))
        if not matched_chs and not has_league_rights:
            continue

        is_it_orig = _looks_italian(title)
        old_item = existing_by_url.get(url)
        if is_it_orig:
            titolo_it = title
        elif old_item and _looks_italian(old_item.get("titolo", "")) and not re.search(r"\s[-|]\s(?:Sportcal|SportBusiness|Broadband TV News|Advanced Television)$", old_item.get("titolo", ""), re.I):
            titolo_it = html_lib.unescape(old_item["titolo"])
        else:
            titolo_it = _translate_rights_text(title, transl_cache)

        if desc_clean:
            if _looks_italian(desc_clean):
                riassunto_it = desc_clean
            elif old_item and old_item.get("riassunto") and _looks_italian(old_item["riassunto"]) and old_item["riassunto"].lower() not in BAD_TRANSL_CACHE_VALUES:
                riassunto_it = html_lib.unescape(old_item["riassunto"])
            else:
                riassunto_it = _translate_rights_text(desc_clean, transl_cache)
        else:
            riassunto_it = ""

        if riassunto_it and riassunto_it.lower() in BAD_TRANSL_CACHE_VALUES:
            riassunto_it = ""

        score = 0
        if not it.get("_is_gn"):
            score += 40
        if "news.google.com" not in url:
            score += 25
        if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS):
            score += 30
        if is_it_orig:
            score += 15
        if riassunto_it:
            score += 10
        score += min(len(matched_chs), 4) * 3

        candidates.append({
            "titolo": titolo_it,
            "titolo_orig": title if (not is_it_orig and titolo_it != title) else "",
            "riassunto": riassunto_it,
            "url": url,
            "fonte": src_lbl,
            "categoria": _categorizza_diritti_news(f"{titolo_it} {full}", src_lbl),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ts": int(dt.timestamp()),
            "canali": matched_chs[:5],
            "lingua": "IT" if is_it_orig else "Tradotta in IT",
            "_score": score,
            "_story": _rights_story_signature(title, titolo_it, matched_chs),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(titolo_it))[:58],
            "_t_orig_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    results = []
    seen_urls = set()
    seen_titles = set()
    seen_stories = []

    for item in candidates:
        u = item["url"]
        t1, t2 = item["_t_norm"], item["_t_orig_norm"]
        if u in seen_urls or t1 in seen_titles or (t2 and t2 in seen_titles):
            continue
        st = item["_story"]
        if st:
            if any(s_key == st and abs(s_ts - item["ts"]) <= 2 * 86400 for s_key, s_ts in seen_stories):
                continue
            seen_stories.append((st, item["ts"]))
        seen_urls.add(u)
        seen_titles.add(t1)
        if t2:
            seen_titles.add(t2)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    results.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = results[:70]
    _save_transl_cache(transl_cache)
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"📰 Salvate {len(results)} notizie Diritti TV in {OUTPUT_DIRITTI}")

# ==============================================================================
# SEZIONE 2: SPORT OLIMPICI (PODI, NAZIONALITÀ ISO GARANTITE, VITTORIE)
# ==============================================================================

BAD_OLY_TEXT_RE = re.compile(
    r"\b(?:cancelled|canceled|postponed|rescheduled|abandoned|not\s+held|no\s+race|due\s+to|snowfall|lack\s+of\s+snow|"
    r"strong\s+winds?|tbd|tba|n/a|none|event|date|winner|second|third|notes|venue|location|discipline|"
    r"individual|team|mixed\s+relay|relay|medal\s+summary|calendar|overall|standings|qualification|"
    r"val\s+gardena|beaver\s+creek|alta\s+badia|st\.?\s*moritz|cortina|chongqing|titisee|davos|pyeongchang)\b",
    re.I,
)

SOURCE_PRIORITY = {
    "IBU": 100, "FIS": 100, "ISU": 100, "FIL": 100, "IBSF": 100,
    "FIE": 95, "ISSF": 95, "World Aquatics": 95, "WA": 95,
    "Wikipedia": 50, "CONI": 25,
}

VENUES_NORM = [
    (r"le[\s-]*grand[\s-]*bornand|annecy", "legrandbornand", "Le Grand-Bornand"),
    (r"val\s*d['’]?is[èe]re", "valdisere", "Val d'Isère"),
    (r"val\s+gardena|gr[öo]den|saslong", "valgardena", "Val Gardena"),
    (r"alta\s+badia|gran\s+risa", "altabadia", "Alta Badia"),
    (r"titisee[\s-]*neustadt|hochfirst", "titiseeneustadt", "Titisee-Neustadt"),
    (r"pyeong\s*chang", "pyeongchang", "PyeongChang"),
    (r"st\.?\s*moritz|sankt\s+moritz", "stmoritz", "St. Moritz"),
    (r"beaver\s+creek", "beavercreek", "Beaver Creek"),
    (r"madonna\s+di\s+campiglio", "campiglio", "Madonna di Campiglio"),
    (r"innsbruck|igls|bergisel", "innsbruck", "Innsbruck"),
    (r"cortina", "cortina", "Cortina d'Ampezzo"),
    (r"val\s+di\s+fiemme|tesero", "valdifiemme", "Val di Fiemme"),
    (r"anterselva|antholz", "anterselva", "Anterselva"),
    (r"nov[ée]\s+m[ěe]sto", "novemesto", "Nové Město"),
    (r"[öo]stersund", "ostersund", "Östersund"),
    (r"kronplatz|plan\s+de\s+corones", "kronplatz", "Kronplatz"),
    (r"dobbiaco|toblach", "dobbiaco", "Dobbiaco"),
    (r"san\s+candido|innichen", "sancandido", "San Candido"),
    (r"davos", "davos", "Davos"),
    (r"hochfilzen", "hochfilzen", "Hochfilzen"),
    (r"oberhof", "oberhof", "Oberhof"),
    (r"ruhpolding", "ruhpolding", "Ruhpolding"),
    (r"engelberg", "engelberg", "Engelberg"),
    (r"oberstdorf", "oberstdorf", "Oberstdorf"),
    (r"garmisch", "garmisch", "Garmisch"),
    (r"bischofshofen", "bischofshofen", "Bischofshofen"),
    (r"kitzb[üu]hel", "kitzbuhel", "Kitzbühel"),
    (r"wengen", "wengen", "Wengen"),
    (r"adelboden", "adelboden", "Adelboden"),
    (r"schladming", "schladming", "Schladming"),
    (r"zauchensee", "zauchensee", "Zauchensee"),
    (r"semmering", "semmering", "Semmering"),
    (r"kranjska\s+gora", "kranjskagora", "Kranjska Gora"),
    (r"flachau", "flachau", "Flachau"),
    (r"bormio", "bormio", "Bormio"),
    (r"crans[\s-]*montana", "cransmontana", "Crans-Montana"),
    (r"belgrad[eo]?", "belgrado", "Belgrado"),
    (r"shanghai", "shanghai", "Shanghai"),
    (r"glasgow", "glasgow", "Glasgow"),
    (r"sigulda", "sigulda", "Sigulda"),
    (r"winterberg", "winterberg", "Winterberg"),
    (r"altenberg", "altenberg", "Altenberg"),
    (r"lillehammer", "lillehammer", "Lillehammer"),
    (r"oslo|holmenkollen", "oslo", "Oslo"),
    (r"heerenveen", "heerenveen", "Heerenveen"),
    (r"hamar", "hamar", "Hamar"),
    (r"dordrecht", "dordrecht", "Dordrecht"),
    (r"gdansk", "gdansk", "Danzica"),
    (r"beijing|pechino", "pechino", "Pechino"),
    (r"sapporo", "sapporo", "Sapporo"),
    (r"lake\s+placid", "lakeplacid", "Lake Placid"),
    (r"whistler", "whistler", "Whistler"),
    (r"park\s+city", "parkcity", "Park City"),
    (r"la\s+plagne", "laplagne", "La Plagne"),
    (r"carezza", "carezza", "Carezza"),
    (r"scuol", "scuol", "Scuol"),
    (r"laax", "laax", "Laax"),
    (r"arosa", "arosa", "Arosa"),
    (r"val\s+thorens", "valthorens", "Val Thorens"),
    (r"ruka", "ruka", "Ruka"),
    (r"lahti", "lahti", "Lahti"),
    (r"falun", "falun", "Falun"),
    (r"zakopane", "zakopane", "Zakopane"),
    (r"willingen", "willingen", "Willingen"),
    (r"klingenthal", "klingenthal", "Klingenthal"),
    (r"planica", "planica", "Planica"),
    (r"vikersund", "vikersund", "Vikersund"),
    (r"nagoya", "nagoya", "Nagoya"),
    (r"orleans|orl[ée]ans", "orleans", "Orléans"),
    (r"fukuoka", "fukuoka", "Fukuoka"),
    (r"doha", "doha", "Doha"),
    (r"cairo|il\s+cairo", "cairo", "Il Cairo"),
    (r"paris|parigi", "parigi", "Parigi"),
    (r"tashkent", "tashkent", "Tashkent"),
    (r"budapest", "budapest", "Budapest"),
    (r"berne|berna", "berna", "Berna"),
    (r"bonn", "bonn", "Bonn"),
    (r"heidenheim", "heidenheim", "Heidenheim"),
    (r"plovdiv", "plovdiv", "Plovdiv"),
    (r"torino|turin", "torino", "Torino"),
    (r"namur", "namur", "Namur"),
    (r"antwerp|anversa", "anversa", "Anversa"),
    (r"hulst", "hulst", "Hulst"),
    (r"gavere", "gavere", "Gavere"),
    (r"zonhoven", "zonhoven", "Zonhoven"),
    (r"benidorm", "benidorm", "Benidorm"),
    (r"hoogerheide", "hoogerheide", "Hoogerheide"),
]


def _normalize_venue(luogo_raw):
    s = html_lib.unescape(re.sub(r"\s+", " ", (luogo_raw or "")).strip())
    if not s:
        return "", ""
    if re.search(r"^(?:doubles?|singles?|team|men|women|mixed)$", s, re.I):
        return "", ""
    if len(COUNTRY_NAME_RE.findall(s)) >= 2:
        return "", ""
    low = s.lower()
    for pat, vkey, vlabel in VENUES_NORM:
        if re.search(rf"\b{pat}\b", low, re.I):
            return vkey, vlabel
    clean = re.sub(r"\s*\([^)]*\)", "", s).strip(" ,;-–—/")
    clean = re.sub(r"\s+(?:[A-Z]{3})$", "", clean).strip()
    if len(clean) < 3 or re.search(r"\b(?:round|race|result|summary|calendar)\b", clean, re.I):
        return "", ""
    vkey = re.sub(r"[^a-z0-9]", "", _ascii_fold(clean))
    return vkey, clean


def _format_athlete_name(name_raw):
    s = html_lib.unescape(re.sub(r"\s+", " ", (name_raw or "")).strip(" ,;-–—"))
    if not s:
        return ""
    if " / " in s or " & " in s:
        sep = " / " if " / " in s else " & "
        parts = [_format_athlete_name(p) for p in s.split(sep)]
        return sep.join(p for p in parts if p)
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            s = f"{parts[1]} {parts[0]}"
    toks = s.split()
    if len(toks) >= 2 and toks[0].isupper() and len(toks[0]) >= 2 and not toks[-1].isupper():
        up_cnt = 0
        for tk in toks[:-1]:
            if tk.isupper() and len(tk) >= 2:
                up_cnt += 1
            else:
                break
        if 1 <= up_cnt < len(toks):
            surn = " ".join(toks[:up_cnt]).title()
            fname = " ".join(toks[up_cnt:])
            s = f"{fname} {surn}"
    elif len(toks) >= 2 and toks[-1].isupper() and len(toks[-1]) >= 2 and not toks[0].isupper():
        s = " ".join(tk.title() if tk.isupper() and len(tk) >= 2 else tk for tk in toks)
    elif s.isupper() and len(toks) >= 2:
        s = s.title()
    return re.sub(r"\s+", " ", s).strip()


def _country_to_noc(txt):
    if not txt:
        return ""
    s = html_lib.unescape(re.sub(r"\s+", " ", txt).strip())
    if re.match(r"^[A-Z]{3}$", s) and s in VALID_NOC_CODES:
        return s
    low = s.lower().strip(" .()")
    if low in COUNTRY_TO_NOC:
        return COUNTRY_TO_NOC[low]
    m_c = COUNTRY_NAME_RE.search(s)
    if m_c:
        return COUNTRY_TO_NOC.get(m_c.group(1).lower(), "")
    return ""


def _strip_country_from_text(txt):
    if not txt:
        return "", ""
    s = html_lib.unescape(re.sub(r"\s+", " ", txt).strip())
    found_noc = ""
    m_noc_par = re.search(r"\(\s*([A-Z]{3})\s*\)", s)
    if m_noc_par and m_noc_par.group(1) in VALID_NOC_CODES:
        found_noc = m_noc_par.group(1)
        s = re.sub(r"\(\s*" + found_noc + r"\s*\)", " ", s)
    m_trail_noc = re.search(r"(?:^|\s)([A-Z]{3})$", s)
    if not found_noc and m_trail_noc and m_trail_noc.group(1) in VALID_NOC_CODES:
        found_noc = m_trail_noc.group(1)
        s = s[:m_trail_noc.start()].strip()
    m_c = COUNTRY_NAME_RE.search(s)
    if m_c:
        if not found_noc:
            found_noc = COUNTRY_TO_NOC.get(m_c.group(1).lower(), "")
        s = COUNTRY_NAME_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,;-–—()")
    return s, found_noc


def _is_team_event(gara, disc, podio=None):
    low = f"{disc} {gara}".lower()
    if disc == "Curling":
        return True
    if re.search(
        r"\b(?:a\s+squadre|staffetta|relay|mixed\s+relay|team\s+sprint|super\s+team|team\s+event|"
        r"inseguimento\s+a\s+squadre|team\s+pursuit|bob\s*a\s*[24]|doppio|doubles|coppie|pairs|danza\s+sul\s+ghiaccio|ice\s+dance|"
        r"team|squadre|4\s*x\s*\d|mixed\s+team|duet|synchronized|synchronised)\b",
        low,
    ):
        return True
    if podio:
        for p in podio:
            atl = (p.get("atleta") or "").strip()
            if atl.lower().startswith("team "):
                return True
            if _country_to_noc(atl) and len(atl.split()) <= 3:
                return True
    return False


def _extract_crew_hint(raw_name):
    clean = html_lib.unescape(re.sub(r"\s+", " ", (raw_name or "")).strip())
    clean_no_c, _ = _strip_country_from_text(clean)
    if not clean_no_c or re.match(r"^(?:team|i{1,3}|\d+)$", clean_no_c, re.I):
        return ""
    if " / " in clean_no_c:
        surns = []
        for p in clean_no_c.split(" / ")[:2]:
            toks = _format_athlete_name(p).split()
            if toks:
                surns.append(toks[-1])
        return " / ".join(surns) if surns else ""
    toks = clean_no_c.split()
    if len(toks) >= 2:
        return _format_athlete_name(" ".join(toks[:2]))
    return ""


def _team_base_label(naz):
    if not naz:
        return "Team"
    return f"Team {NOC_TO_IT_COUNTRY.get(naz, naz)}"


def _normalize_winter_event_name(ev_raw, disc):
    s = html_lib.unescape(re.sub(r"\s+", " ", (ev_raw or "")).strip(" -–—:"))
    s = re.sub(r"^(?:Calendar|Schedule|Results?|Medal\s+summary|Race\s+results?)\s*", "", s, flags=re.I).strip(" -–—:")
    if not s:
        return disc
    gen = ""
    if re.search(r"\b(?:mixed|misto|mista|team\s+mixed|mixed\s+relay|mixed\s+team|single\s+mixed)\b|\(\s*misto\s*\)", s, re.I):
        gen = "(Misto)"
    elif re.search(r"\b(?:women'?s?|ladies|femminil[ei]|donne)\b|\(\s*[dwf]\s*\)", s, re.I):
        gen = "(Donne)"
    elif re.search(r"\b(?:men'?s?|maschil[ei]|uomini)\b|\(\s*[um]\s*\)", s, re.I):
        gen = "(Uomini)"

    low = s.lower()
    if disc == "Scherma":
        wp = "Fioretto" if ("foil" in low or "fioretto" in low) else ("Spada" if ("épée" in low or "epee" in low or "spada" in low) else ("Sciabola" if ("sabre" in low or "saber" in low or "sciabola" in low) else ""))
        fmt = "a Squadre" if ("team" in low or "squadr" in low) else "Individuale"
        s = f"{wp} {fmt}".strip() if wp else s
    elif disc == "Pattinaggio Artistico":
        if re.search(r"\b(?:pairs|coppie)\b", low):
            s, gen = "Coppie", ""
        elif re.search(r"\b(?:ice\s+dance|danza)\b", low):
            s, gen = "Danza sul Ghiaccio", ""
        elif "team" in low:
            s, gen = "Gara a Squadre", "(Misto)"
        else:
            s = "Singolo"
    elif disc in ("Bob", "Skeleton", "Slittino"):
        if "monobob" in low:
            s, gen = "Monobob", gen or "(Donne)"
        elif re.search(r"\b(?:four-?man|4-?man|bob\s*a\s*4|4er)\b", low):
            s, gen = "Bob a 4", gen or "(Uomini)"
        elif re.search(r"\b(?:two-?woman|2-?woman|women.*2-?person)\b", low) or (disc == "Bob" and "2" in low and gen == "(Donne)"):
            s, gen = "Bob a 2", "(Donne)"
        elif re.search(r"\b(?:two-?man|2-?man|bob\s*a\s*2|2er)\b", low):
            s, gen = "Bob a 2", gen or "(Uomini)"
        elif re.search(r"\b(?:team\s+relay|staffetta|mixed.*relay|relay)\b", low):
            s, gen = "Staffetta a Squadre", "(Misto)"
        elif re.search(r"\b(?:doubles?|doppio)\b", low):
            s = "Doppio"
        elif re.search(r"\b(?:singles?|singolo)\b", low):
            s = "Singolo"
        elif disc == "Skeleton":
            s = "Team Misto" if ("mixed" in low or "team" in low) else "Skeleton"
    elif disc == "Salto con gli Sci":
        m_hs = re.search(r"(HS\d+)", s, re.I)
        hs_lbl = f"{m_hs.group(1).upper()} " if m_hs else ""
        s = f"{hs_lbl}Super Team".strip() if "super team" in low else (f"{hs_lbl}Gara a Squadre".strip() if ("team" in low or "squadr" in low) else f"{hs_lbl}Individuale".strip())
    elif disc == "Combinata Nordica":
        m_hs, m_km = re.search(r"(HS\d+)", s, re.I), re.search(r"(\d+(?:[.,]\d+)?)\s*km", low)
        parts = ["Mass Start" if "mass start" in low else ("Individual Compact" if "compact" in low else ("Team Sprint" if "sprint" in low else ("Gara a Squadre" if "team" in low else "Gundersen")))]
        if m_hs:
            parts.append(m_hs.group(1).upper())
        if m_km:
            parts.append(f"/ {m_km.group(1)} km")
        s = " ".join(parts)
    elif disc == "Biathlon":
        m_km = re.search(r"(\d+(?:[.,]\d+)?)\s*km", low)
        km_lbl = f" {m_km.group(1)} km" if m_km else ""
        if "mixed" in low and "single" in low:
            s, gen = "Staffetta Mista Individuale", "(Misto)"
        elif "mixed" in low:
            s, gen = "Staffetta Mista", "(Misto)"
        elif "relay" in low or "staffetta" in low:
            m_rel = re.search(r"(4\s*[x×]\s*\d+(?:[.,]\d+)?\s*km)", low)
            s = f"Staffetta {m_rel.group(1).replace(' ', '').replace('×', 'x')}" if m_rel else "Staffetta"
        elif "pursuit" in low or "inseguimento" in low or re.search(r"\bpur\b", low):
            s = f"Inseguimento{km_lbl}"
        elif "mass start" in low or re.search(r"\bmss\b", low):
            s = f"Mass Start{km_lbl}"
        elif "sprint" in low or re.search(r"\bspr\b", low):
            s = f"Sprint{km_lbl}"
        elif "individual" in low or "individuale" in low or re.search(r"\bind\b", low):
            s = f"Individuale{km_lbl}"
    elif disc in ("Sci Alpino", "Snowboard", "Sci Freestyle", "Sci di Fondo"):
        if disc == "Sci Alpino":
            if re.search(r"\b(?:dh|downhill|discesa)\b", low):
                s = "Discesa Libera"
            elif re.search(r"\b(?:sg|super-?g)\b", low):
                s = "Super-G"
            elif re.search(r"\b(?:gs|giant\s+slalom|gigante)\b", low):
                s = "Slalom Gigante"
            elif re.search(r"\b(?:sl|slalom)\b", low):
                s = "Slalom"
            elif re.search(r"\b(?:ac|combined|team\s+combined|combinata)\b", low):
                s = "Combinata a Squadre" if "team" in low else "Combinata"
        else:
            repl_map = (
                (r"\bparallel\s+giant\s+slalom\b|\bpgs\b", "Slalom Gigante Parallelo"),
                (r"\bparallel\s+slalom\b|\bpsl\b", "Slalom Parallelo"),
                (r"\bsnowboard\s*cross\b|\bsbx\b", "Snowboard Cross"),
                (r"\bski\s*cross\b|\bskicross\b|\bsx\b", "Ski Cross"),
                (r"\bdual\s+moguls\b|\bdm\b", "Dual Moguls"),
                (r"\bmoguls\b|\bmo\b", "Moguls"),
                (r"\baerials\b|\bae\b", "Aerials"),
                (r"\bhalf[-\s]*pipe\b|\bhp\b", "Halfpipe"),
                (r"\bslopestyle\b|\bss\b", "Slopestyle"),
                (r"\bbig\s*air\b|\bba\b", "Big Air"),
                (r"\bteam\s+sprint\b", "Team Sprint"),
                (r"\bskiathlon\b", "Skiathlon"),
                (r"\bmass\s*start\b|\bmss\b", "Mass Start"),
                (r"\bpursuit\b|\bpur\b", "Inseguimento"),
                (r"\brelay\b", "Staffetta"),
                (r"\bsprint\b", "Sprint"),
                (r"\bheat\b", ""),
            )
            cleaned = re.sub(r"\b(?:men'?s?|women'?s?|ladies|mixed)\b|\(\s*[udmfwo]\s*\)", "", s, flags=re.I).strip(" -–—:")
            for pat, rep in repl_map:
                cleaned = re.sub(pat, rep, cleaned, flags=re.I)
            if disc == "Sci di Fondo":
                cleaned = re.sub(r"\b(?:freestyle|f)\b(?=\s|$)", "Tecnica Libera", cleaned, flags=re.I)
                cleaned = re.sub(r"\b(?:classic(?:al)?|c)\b(?=\s|$)", "Tecnica Classica", cleaned, flags=re.I)
            s = re.sub(r"\s+", " ", cleaned).strip(" -–—:")
    elif disc in ("Speed Skating", "Short Track"):
        s = re.sub(r"\b(?:women'?s?|ladies|men'?s?|division\s*a)\b|\(\s*[udm]\s*\)", "", s, flags=re.I).strip()
        s = re.sub(r"\bteam\s+pursuit\b", "Inseguimento a Squadre", s, flags=re.I)
        s = re.sub(r"\bteam\s+sprint\b", "Team Sprint", s, flags=re.I)
        s = re.sub(r"\bmixed\s+(?:team\s+)?relay\b", "Staffetta Mista", s, flags=re.I)
        s = re.sub(r"\brelay\b", "Staffetta", s, flags=re.I)
        s = re.sub(r"\bmass\s+start\b", "Mass Start", s, flags=re.I)
        s = re.sub(r"(\d{3,5})\s*m\b", r"\1m", s)
    elif disc == "Nuoto":
        for pat, rep in (
            (r"\bfreestyle\b", "Stile Libero"), (r"\bbackstroke\b", "Dorso"),
            (r"\bbreaststroke\b", "Rana"), (r"\bbutterfly\b", "Farfalla"),
            (r"\bindividual\s+medley\b|\bim\b", "Misti"), (r"\bmedley\s+relay\b", "Staffetta Mista"),
            (r"\bfreestyle\s+relay\b", "Staffetta Stile Libero"),
        ):
            s = re.sub(pat, rep, s, flags=re.I)
        s = re.sub(r"(\d{2,4})\s*(?:m|metres|meters)\b", r"\1m", s, flags=re.I)
    elif disc == "Atletica":
        is_sq = bool(re.search(r"\bteam\b", low))
        for pat, rep in (
            (r"\bsenior\s+(?:women|men)\b", "Senior"),
            (r"\bu23\s+(?:women|men)\b", "Under 23"),
            (r"\bu20\s+(?:women|men)\b", "Under 20"),
            (r"\bmixed\s+relay\b", "Staffetta Mista"),
        ):
            s = re.sub(pat, rep, s, flags=re.I)
        s = re.sub(r"\b(?:individual|medal\s+summary)\b", "", s, flags=re.I)
        if is_sq:
            s = re.sub(r"\bteam\b", "a Squadre", s, flags=re.I)
    elif disc == "Ciclismo":
        if "ciclocross" in low or "glasgow" in low or "race results" in low or re.search(r"\b(?:elite|élite|men|women)\b", low):
            s = "Ciclocross Élite"
    elif disc == "Tiro a Segno":
        for pat, rep in (
            (r"\b10\s*m\s+air\s+rifle\b", "Carabina 10m"), (r"\b10\s*m\s+air\s+pistol\b", "Pistola 10m"),
            (r"\b25\s*m\s+rapid\s+fire\b", "Pistola 25m"), (r"\b50\s*m\s+rifle\b", "Carabina 50m"),
            (r"\btrap\b", "Fossa Olimpica (Trap)"), (r"\bskeet\b", "Skeet"),
        ):
            s = re.sub(pat, rep, s, flags=re.I)

    s = re.sub(r"\(\s*[UDMWF]\s*\)|\b(?:men'?s?|women'?s?|ladies)\b", "", s, flags=re.I).strip()
    s = re.sub(r"\s+", " ", s).strip(" -–—:")
    if gen and gen.lower() not in s.lower():
        return f"{s} {gen}".strip()
    return s


def _canonical_event_code(gara, disc):
    low = _ascii_fold(gara)
    gen = "X" if "(misto)" in low else ("F" if "(donne)" in low else ("M" if "(uomini)" in low else "U"))
    spec = re.sub(r"\((?:uomini|donne|misto)\)", "", low).strip()
    spec = re.sub(r"\b(\d+(?:[.,]\d+)?)\s*km\b", "", spec)
    spec = re.sub(r"\bhs\d+\b", "", spec)
    spec = re.sub(r"\btecnica\s+(?:libera|classica)\b", "", spec)
    spec = re.sub(r"[^a-z0-9]", "", spec)
    if disc == "Sci Alpino":
        for k, code in (("discesalibera", "dh"), ("superg", "sg"), ("slalomgigante", "gs"), ("slalom", "sl"), ("combinata", "ac")):
            if k in spec:
                spec = code
                break
    elif disc == "Biathlon":
        for k, code in (("staffettamistaindividuale", "smr"), ("staffettamista", "mxr"), ("staffetta", "rel"), ("inseguimento", "pur"), ("massstart", "mss"), ("sprint", "spr"), ("individuale", "ind")):
            if k in spec:
                spec = code
                break
    return f"{spec or 'race'}_{gen}"


def _is_valid_olympic_record(rec, today_str=None):
    if not isinstance(rec, dict):
        return False
    t_str = today_str or _now_roma().strftime("%Y-%m-%d")
    d_str = (rec.get("data") or "").strip()
    if not re.match(r"^202\d-\d{2}-\d{2}$", d_str) or d_str < OLIMPICI_START_DATE or d_str > t_str:
        return False
    gara, podio = (rec.get("gara") or "").strip(), rec.get("podio") or []
    if not gara or not podio:
        return False
    if re.search(r"\b(?:cnx|cancelled|canceled|postponed|qualif\w*|trial|training|calendar)\b", gara, re.I):
        return False
    if rec.get("disciplina") == "Scherma" and not re.search(r"\b(?:fioretto|spada|sciabola)\b", gara, re.I):
        return False
    oro = (podio[0].get("atleta") or "").strip()
    if len(oro) < 3 or BAD_OLY_TEXT_RE.search(oro):
        return False
    if oro.lower() == (rec.get("luogo") or "").strip().lower():
        return False
    return True


def _parse_date_any(txt, season_hint=None, default_year=None):
    s = html_lib.unescape(re.sub(r"\s+", " ", (txt or "")).strip())
    m_iso = re.search(r"\b(202[5-9])-(\d{2})-(\d{2})\b", s)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    m_dot = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(202[5-9])\b", s)
    if m_dot:
        try:
            return datetime(int(m_dot.group(3)), int(m_dot.group(2)), int(m_dot.group(1))).strftime("%Y-%m-%d")
        except Exception:
            pass
    m1 = re.search(
        r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)(?:\s+(202\d))?\b",
        s,
        re.I,
    )
    m2 = None if m1 else re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(202\d))?\b",
        s,
        re.I,
    )
    m = m1 or m2
    if not m:
        return None
    d_num = int(m.group(1) if m1 else m.group(2))
    m_num = MONTHS_EN_IT.get((m.group(2) if m1 else m.group(1)).lower())
    if m.group(3):
        yr = int(m.group(3))
    elif default_year:
        yr = default_year
    elif season_hint:
        s_start, s_end = season_hint
        yr = s_start if (m_num or 12) >= 7 else s_end
    else:
        s_start, s_end = _season_years()
        yr = s_start if (m_num or 12) >= 7 else s_end
    try:
        return datetime(yr, m_num, d_num).strftime("%Y-%m-%d")
    except Exception:
        return None


def _parse_biathlon_ibu(today_str):
    out = []
    if biathlonresults is None:
        return out
    s_start, s_end = _season_years()
    ibu_seas = f"{s_start % 100:02d}{s_end % 100:02d}"
    for lvl in (1, 0):
        try:
            evs = biathlonresults.events(ibu_seas, level=lvl) or []
        except Exception:
            evs = []
        for ev in evs:
            ev_id = ev.get("EventId")
            ev_desc = f"{ev.get('ShortDescription') or ''} {ev.get('Description') or ''}"
            if lvl == 0 and not re.search(r"world\s+championship|olympic|world\s+cup", ev_desc, re.I):
                continue
            if re.search(r"\b(?:junior|youth|ibu\s+cup)\b", ev_desc, re.I):
                continue
            ev_end = str(ev.get("EndDate") or "")[:10]
            ev_start = str(ev.get("StartDate") or "")[:10]
            _, luogo = _normalize_venue((ev.get("ShortDescription") or ev.get("Description") or "").strip())
            if not ev_id or (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > today_str):
                continue
            try:
                comps = biathlonresults.competitions(ev_id) or []
            except Exception:
                comps = []
            for comp in comps:
                race_id = comp.get("RaceId")
                st_raw = str(comp.get("StartTime") or "").strip()
                if not race_id or not st_raw:
                    continue
                dt_race = _parse_pubdate(st_raw)
                st_str = dt_race.strftime("%Y-%m-%d") if dt_race else st_raw[:10]
                if st_str < OLIMPICI_START_DATE or st_str > today_str:
                    continue
                raw_g = (comp.get("ShortDescription") or comp.get("Description") or "").strip()
                if re.search(r"\b(?:qualif|training|test)\b", raw_g, re.I):
                    continue
                try:
                    res_d = biathlonresults.results(race_id) or {}
                except Exception:
                    continue
                is_team = bool(res_d.get("IsTeam")) or _is_team_event(raw_g, "Biathlon")
                podio_raw = []
                for r_item in (res_d.get("Results") or []):
                    rk_s = str(r_item.get("Rank") or r_item.get("ResultOrder") or "").strip().rstrip(".")
                    if rk_s.isdigit() and 1 <= int(rk_s) <= 3:
                        rk = int(rk_s)
                        nat = (r_item.get("Nat") or "").strip().upper()
                        nm_raw = (r_item.get("Name") or r_item.get("ShortName") or "").strip()
                        nm = _team_base_label(nat or _country_to_noc(nm_raw)) if is_team else _format_athlete_name(nm_raw)
                        tm = (r_item.get("TotalTime") or "").strip() if rk == 1 else (r_item.get("Behind") or r_item.get("TotalTime") or "").strip()
                        if nm:
                            podio_raw.append((rk, nm, nat, tm))
                podio_raw.sort(key=lambda x: x[0])
                if len(podio_raw) >= 3:
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    podio = [{"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False} for rk, nm, nat, tm in podio_raw[:3]]
                    comp_lbl = "Mondiali" if "world championship" in ev_desc.lower() else ("Olimpiadi" if "olympic" in ev_desc.lower() else "Coppa del Mondo")
                    rec = {
                        "id": f"ibu_{race_id}",
                        "data": st_str,
                        "disciplina": "Biathlon",
                        "competizione": comp_lbl,
                        "gara": _normalize_winter_event_name(raw_g, "Biathlon"),
                        "luogo": luogo or (ev.get("ShortDescription") or "").strip(),
                        "has_ita": any(p["naz"] == "ITA" for p in podio),
                        "has_wr": False,
                        "podio": podio,
                        "fonte": "IBU",
                    }
                    if _is_valid_olympic_record(rec, today_str):
                        out.append(rec)
    return out


def _parse_fis_results(today_str):
    out = []
    s_start, s_end = _season_years()
    sectors = [
        ("AL", "Sci Alpino"), ("CC", "Sci di Fondo"), ("JP", "Salto con gli Sci"),
        ("NK", "Combinata Nordica"), ("SB", "Snowboard"), ("FS", "Sci Freestyle"),
    ]
    now = _now_roma()
    months_fis = []
    cur = datetime(int(OLIMPICI_START_DATE[:4]), int(OLIMPICI_START_DATE[5:7]), 1, tzinfo=TZ_ROMA)
    while cur <= now + timedelta(days=1):
        months_fis.append(f"{cur.month:02d}-{cur.year}")
        cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
    months_fis = list(dict.fromkeys(months_fis))[-3:]
    cats = ("WC", "WSC", "OWG") if now.month in (2, 3) else ("WC",)

    def fetch_sector_events(sec_disc):
        sec, disc = sec_disc
        ev_urls, seen_ev = [], set()
        for cat in cats:
            for m_fis in months_fis:
                cal_html = _http_text(
                    f"https://www.fis-ski.com/DB/general/calendar-results.html?sectorcode={sec}&seasoncode={s_end}&categorycode={cat}&seasonmonth={m_fis}",
                    timeout=12,
                    impersonate=True,
                )
                if not cal_html:
                    continue
                sp_c = BeautifulSoup(cal_html, "html.parser")
                for row in sp_c.select(".table-row, tr"):
                    a_ev = row.find("a", href=re.compile(r"event-details\.html"))
                    if not a_ev:
                        continue
                    h = urljoin("https://www.fis-ski.com/", a_ev["href"])
                    row_txt = _clean_html(row.get_text(" ", strip=True))
                    if "cancelled" in row_txt.lower() or "canceled" in row_txt.lower():
                        continue
                    if h not in seen_ev:
                        seen_ev.add(h)
                        ev_urls.append((h, disc, cat))
        return ev_urls[:10]

    ev_list = []
    ex_s = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done_s, _ = concurrent.futures.wait([ex_s.submit(fetch_sector_events, sd) for sd in sectors], timeout=24)
    for fut in done_s:
        try:
            ev_list.extend(fut.result())
        except Exception:
            pass
    ex_s.shutdown(wait=False, cancel_futures=True)

    indiv_races, seen_r = [], set()

    def fetch_event_races(ev_item):
        ev_u, disc, cat = ev_item
        ev_html = _http_text(ev_u, timeout=11, impersonate=True)
        if not ev_html:
            return []
        sp = BeautifulSoup(ev_html, "html.parser")
        h1 = sp.find("h1")
        _, luogo = _normalize_venue(re.sub(r"\s*\([^)]*\)\s*", "", h1.get_text(" ", strip=True) if h1 else ""))
        comp_lbl = "Mondiali" if cat == "WSC" else ("Olimpiadi" if cat == "OWG" else "Coppa del Mondo")
        found = []
        for row in sp.select("#events-info-results .table-row, .table__body .table-row, tr"):
            a_r = row.find("a", href=re.compile(r"results\.html.*raceid=\d+"))
            if not a_r:
                continue
            r_u = urljoin("https://www.fis-ski.com/", a_r["href"])
            m_rid = re.search(r"raceid=(\d+)", r_u)
            if not m_rid:
                continue
            r_txt = _clean_html(row.get_text(" ", strip=True))
            if re.search(r"\b(?:qualif|training|trial|cancelled|canceled)\b", r_txt, re.I):
                continue
            d_row = _parse_date_any(r_txt, season_hint=(s_start, s_end))
            if d_row and (d_row < OLIMPICI_START_DATE or d_row > today_str):
                continue
            found.append((r_u, m_rid.group(1), disc, luogo, comp_lbl, d_row or "", r_txt))
        return found

    ex_e = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    done_e, _ = concurrent.futures.wait([ex_e.submit(fetch_event_races, item) for item in ev_list], timeout=26)
    for fut in done_e:
        try:
            for it in fut.result():
                if it[1] not in seen_r:
                    seen_r.add(it[1])
                    indiv_races.append(it)
        except Exception:
            pass
    ex_e.shutdown(wait=False, cancel_futures=True)

    def fetch_fis_race(item):
        r_u, rid, disc, luogo, comp_lbl, d_hint, row_txt_hint = item
        r_html = _http_text(r_u, timeout=11, impersonate=True)
        if not r_html:
            return None
        sp = BeautifulSoup(r_html, "html.parser")
        hdr_el = sp.select_one(".event-header, .section-header, main, #main-content") or sp
        hdr_txt = _clean_html(hdr_el.get_text(" ", strip=True))[:1600]
        d_str = _parse_date_any(hdr_txt, season_hint=(s_start, s_end)) or d_hint
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > today_str:
            return None
        ev_kind = sp.select_one(".event-header__kind")
        ev_sub = sp.select_one(".event-header__subtitle")
        gara_raw = " ".join(
            x for x in (
                _clean_html(ev_kind.get_text(" ", strip=True)) if ev_kind else "",
                _clean_html(ev_sub.get_text(" ", strip=True)) if ev_sub else "",
                row_txt_hint,
            )
            if x
        ) or disc
        if re.search(r"\b(?:qualif|training|trial|cancelled|canceled)\b", gara_raw, re.I):
            return None
        gara_norm = _normalize_winter_event_name(gara_raw, disc)
        is_team = _is_team_event(gara_norm, disc)
        if not luogo:
            h1 = sp.find("h1")
            _, luogo = _normalize_venue(h1.get_text(" ", strip=True) if h1 else "")

        podio = []
        seen_rk = set()
        for row in sp.select("#events-info-results .table-row, .table__body .table-row"):
            g_row = row.select_one(".g-row") or row
            cells = g_row.find_all(["div", "td"], recursive=False)
            cell_texts = [_clean_html(c.get_text(" ", strip=True)) for c in cells] if cells else []
            if len(cell_texts) < 3:
                cell_texts = [t for t in (_clean_html(c.get_text(" ", strip=True)) for c in row.select("div > div, span")) if t]
            if not cell_texts:
                continue
            rk_m = re.match(r"^(\d+)\.?$", cell_texts[0])
            if not rk_m:
                continue
            rk = int(rk_m.group(1))
            if not (1 <= rk <= 3) or rk in seen_rk:
                continue
            noc_el = row.select_one(".country__name-short")
            nat = _clean_html(noc_el.get_text(" ", strip=True)).upper() if noc_el else ""
            if nat not in VALID_NOC_CODES:
                nat = next((ct.upper() for ct in cell_texts if re.match(r"^[A-Z]{3}$", ct) and ct in VALID_NOC_CODES), "")
            name_el = row.select_one(".justify-left.bold, .justify-left")
            atl_raw = _clean_html(name_el.get_text(" ", strip=True)) if name_el else ""
            if not atl_raw or atl_raw == nat or atl_raw.isdigit():
                atl_raw = next(
                    (ct for ct in cell_texts[1:] if len(ct) >= 4 and not ct.isdigit() and ct != nat and not re.match(r"^(?:\d{4}|[+-]?\d[\d.:]+)$", ct)),
                    "",
                )
            tm = next((ct for ct in reversed(cell_texts) if re.match(r"^(?:[+-]?\d{1,2}:)?\d{1,3}\.\d{1,2}$", ct)), "")
            if is_team:
                atl = _team_base_label(nat or _country_to_noc(atl_raw))
            else:
                atl_c, nat_c = _strip_country_from_text(atl_raw)
                nat = nat or nat_c
                atl = _format_athlete_name(atl_c or atl_raw)
            if atl:
                seen_rk.add(rk)
                meds = {1: "oro", 2: "argento", 3: "bronzo"}
                podio.append({"medaglia": meds[rk], "atleta": atl, "naz": nat, "tempo": tm, "wr": False, "_crew": _extract_crew_hint(atl_raw) if is_team else ""})
            if len(podio) >= 3:
                break

        if len(podio) < 3 and not is_team:
            m_ban = re.search(
                r"1st\s+([\d:.]+)?\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'’.\s-]{3,35}?)\s*[·•]\s*"
                r"2nd\s+([+\d:.]+)?\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'’.\s-]{3,35}?)\s*[·•]\s*"
                r"3rd\s+([+\d:.]+)?\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'’.\s-]{3,35}?)(?:\s|$)",
                hdr_txt,
            )
            if m_ban:
                podio = [
                    {"medaglia": "oro", "atleta": _format_athlete_name(m_ban.group(2)), "naz": "", "tempo": (m_ban.group(1) or "").strip(), "wr": False},
                    {"medaglia": "argento", "atleta": _format_athlete_name(m_ban.group(4)), "naz": "", "tempo": (m_ban.group(3) or "").strip(), "wr": False},
                    {"medaglia": "bronzo", "atleta": _format_athlete_name(m_ban.group(6)), "naz": "", "tempo": (m_ban.group(5) or "").strip(), "wr": False},
                ]

        if len(podio) < 2:
            return None
        rec = {
            "id": f"fis_{rid}",
            "data": d_str,
            "disciplina": disc,
            "competizione": comp_lbl,
            "gara": gara_norm,
            "luogo": luogo,
            "has_ita": any(p["naz"] == "ITA" for p in podio),
            "has_wr": False,
            "podio": podio[:3],
            "fonte": "FIS",
        }
        return rec if _is_valid_olympic_record(rec, today_str) else None

    if indiv_races:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
        done, _ = concurrent.futures.wait([ex.submit(fetch_fis_race, item) for item in indiv_races[:80]], timeout=38)
        for fut in done:
            try:
                res = fut.result()
                if res:
                    out.append(res)
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
    return out


def _parse_isu_speed_api(today_str):
    out = []
    _, s_end = _season_years()
    evs = _http_json(f"https://api.isuresults.eu/events/?season={s_end}", timeout=12)
    if not evs:
        return out
    ev_list = evs if isinstance(evs, list) else (evs.get("results") or [])
    for ev in ev_list:
        ev_end, ev_start = str(ev.get("end") or "")[:10], str(ev.get("start") or "")[:10]
        if (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > today_str):
            continue
        ev_id = ev.get("id") or ev.get("slug")
        _, luogo = _normalize_venue((ev.get("city") or ev.get("place") or "").strip())
        comps = _http_json(f"https://api.isuresults.eu/events/{ev_id}/competitions/", timeout=10)
        if not comps:
            continue
        for c in (comps if isinstance(comps, list) else (comps.get("results") or [])):
            c_date = str(c.get("start") or c.get("date") or "")[:10]
            c_id = c.get("id")
            c_name = (c.get("name") or c.get("title") or "Speed Skating").strip()
            c_div = str(c.get("division") or "").strip().upper()
            if c_div == "B" or "division b" in c_name.lower() or "div. b" in c_name.lower():
                continue
            if not c_date or c_date < OLIMPICI_START_DATE or c_date > today_str or not c_id:
                continue
            rows = _http_json(f"https://api.isuresults.eu/events/{ev_id}/competitions/{c_id}/results/", timeout=10)
            if not rows:
                continue
            gara_norm = _normalize_winter_event_name(c_name, "Speed Skating")
            is_team = _is_team_event(gara_norm, "Speed Skating")
            podio, seen_rk = [], set()
            for rw in (rows if isinstance(rows, list) else (rows.get("results") or [])):
                try:
                    rk = int(str(rw.get("rank")).strip().rstrip("."))
                except Exception:
                    continue
                if rk in (1, 2, 3) and rk not in seen_rk:
                    sk = rw.get("skater") or {}
                    nat = (sk.get("country") or rw.get("country") or "").strip().upper()
                    raw_nm = f"{sk.get('firstName', '')} {sk.get('lastName', '')}".strip() or (rw.get("name") or "")
                    nm = _team_base_label(nat or _country_to_noc(raw_nm)) if is_team else _format_athlete_name(raw_nm)
                    tm = str(rw.get("time") or "").strip()
                    wr = "WR" in str(rw.get("records") or "")
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    if nm:
                        seen_rk.add(rk)
                        podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": wr})
                if len(podio) >= 3:
                    break
            if len(podio) >= 3:
                rec = {
                    "id": f"isu_{ev_id}_{c_id}",
                    "data": c_date,
                    "disciplina": "Speed Skating",
                    "competizione": "Coppa del Mondo",
                    "gara": gara_norm,
                    "luogo": luogo or (ev.get("city") or "").strip(),
                    "has_ita": any(p["naz"] == "ITA" for p in podio),
                    "has_wr": any(p["wr"] for p in podio),
                    "podio": podio[:3],
                    "fonte": "ISU",
                }
                if _is_valid_olympic_record(rec, today_str):
                    out.append(rec)
    return out


def _parse_fil_luge(today_str):
    out, seen_u = [], set()
    s_start, s_end = _season_years()
    for index_u in ("https://www.fil-luge.org/en/current-results", "https://www.fil-luge.org/en/overall-results"):
        html = _http_text(index_u, timeout=12, impersonate=True)
        if not html:
            continue
        sp = BeautifulSoup(html, "html.parser")
        cand_links = []
        for a in sp.find_all("a", href=True):
            h = urljoin("https://www.fil-luge.org/", a["href"])
            txt = _clean_html(a.get_text(" ", strip=True))
            if ("world-cup" in h.lower() or "eberspaecher" in h.lower() or "world-championship" in h.lower()) and str(s_end) in f"{h} {txt}" and h not in seen_u:
                seen_u.add(h)
                cand_links.append((h, txt))
        for ev_u, ev_txt in cand_links[:6]:
            eh = _http_text(ev_u, timeout=11, impersonate=True)
            if not eh:
                continue
            sep = BeautifulSoup(eh, "html.parser")
            d_str = _parse_date_any(sep.get_text(" ", strip=True)[:1200], season_hint=(s_start, s_end))
            if not d_str or d_str < OLIMPICI_START_DATE or d_str > today_str:
                continue
            _, luogo = _normalize_venue(ev_txt.split("-", 1)[-1])
            cur_disc = "Singolo"
            for tr in sep.find_all("tr"):
                txt_r = _clean_html(tr.get_text(" | ", strip=True))
                if re.search(r"\b(?:men|women|doubles|relay|singles|mixed)\b", txt_r.lower()) and len(txt_r) < 70 and "|" not in txt_r:
                    cur_disc = txt_r
                    continue
                cols = [c.strip() for c in txt_r.split("|") if c.strip()]
                if len(cols) >= 3 and cols[0].rstrip(".") in ("1", "2", "3"):
                    rk = int(cols[0].rstrip("."))
                    m_noc = re.search(r"\b([A-Z]{3})\b", txt_r)
                    nat = m_noc.group(1) if (m_noc and m_noc.group(1) in VALID_NOC_CODES) else ""
                    tm = next((c for c in reversed(cols) if re.match(r"^(?:[+-]?\d{1,2}:)?\d{1,2}\.\d{2,3}$", c)), "")
                    raw_nm = next((c for c in cols[1:] if len(c) >= 4 and c != nat and c != tm and not c.isdigit()), "")
                    gara_norm = _normalize_winter_event_name(cur_disc, "Slittino")
                    is_team = _is_team_event(gara_norm, "Slittino")
                    nm = _team_base_label(nat or _country_to_noc(raw_nm)) if is_team else _format_athlete_name(raw_nm)
                    if nm:
                        vkey, vlabel = _normalize_venue(luogo)
                        gid = f"fil_{d_str}_{_canonical_event_code(gara_norm, 'Slittino')}_{vkey or 'x'}"
                        rec = next((x for x in out if x["id"] == gid), None)
                        if not rec:
                            rec = {
                                "id": gid, "data": d_str, "disciplina": "Slittino", "competizione": "Coppa del Mondo",
                                "gara": gara_norm, "luogo": vlabel or luogo, "has_ita": False, "has_wr": False,
                                "podio": [], "fonte": "FIL",
                            }
                            out.append(rec)
                        meds = {1: "oro", 2: "argento", 3: "bronzo"}
                        if not any(p["medaglia"] == meds[rk] for p in rec["podio"]):
                            rec["podio"].append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False, "_crew": _extract_crew_hint(raw_nm) if is_team else ""})
                            if nat == "ITA":
                                rec["has_ita"] = True
    return [r for r in out if _is_valid_olympic_record(r, today_str)]


def _parse_ibsf_bobsleigh_skeleton(today_str):
    out = []
    s_start, s_end = _season_years()
    html = _http_text("https://www.ibsf.org/en/races-and-results", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    for card in sp.find_all(["div", "article", "tr"]):
        txt = _clean_html(card.get_text(" | ", strip=True))
        if not (35 <= len(txt) <= 450) or not re.search(r"\b(?:monobob|bobsleigh|skeleton|2-man|4-man|2-woman)\b", txt.lower()):
            continue
        d_str = _parse_date_any(txt, season_hint=(s_start, s_end))
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > today_str:
            continue
        disc = "Skeleton" if "skeleton" in txt.lower() else "Bob"
        vkey, vlabel = _normalize_venue(txt)
        gara_norm = _normalize_winter_event_name(txt[:95], disc)
        is_team = _is_team_event(gara_norm, disc)
        podio = []
        for idx, m_p in enumerate(re.finditer(r"(?:1\.|2\.|3\.|1st|2nd|3rd)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s/-]{3,40}?)\s*\(([A-Z]{3})\)(?:\s*([+-]?\d{1,2}:\d{2}\.\d{2}|[+-]\d\.\d{2}))?", txt)):
            if idx >= 3:
                break
            meds = ["oro", "argento", "bronzo"]
            nat = m_p.group(2).upper()
            atl = _team_base_label(nat) if is_team else _format_athlete_name(m_p.group(1))
            podio.append({"medaglia": meds[idx], "atleta": atl, "naz": nat, "tempo": (m_p.group(3) or "").strip(), "wr": False, "_crew": _extract_crew_hint(m_p.group(1)) if is_team else ""})
        if podio:
            gid = f"ibsf_{disc.lower()}_{d_str}_{_canonical_event_code(gara_norm, disc)}_{vkey or 'x'}"
            rec = {
                "id": gid, "data": d_str, "disciplina": disc, "competizione": "Coppa del Mondo",
                "gara": gara_norm, "luogo": vlabel, "has_ita": any(p["naz"] == "ITA" for p in podio),
                "has_wr": False, "podio": podio, "fonte": "IBSF",
            }
            if _is_valid_olympic_record(rec, today_str):
                out.append(rec)
    return out


def _parse_fie_scherma(today_str):
    out = []
    s_start, s_end = _season_years()
    html = _http_text("https://fie.org/competitions", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    comp_links, seen_u = [], set()
    for a in sp.find_all("a", href=re.compile(r"/competitions/202[67]/\d+")):
        href = urljoin("https://fie.org/", a["href"])
        if href in seen_u:
            continue
        parent = a.find_parent(["div", "li", "article", "tr"]) or a
        txt = _clean_html(parent.get_text(" ", strip=True))
        if re.search(r"\b(?:junior|cadet)\b", txt, re.I):
            continue
        if not re.search(r"\b(?:foil|epee|épée|sabre|saber|world\s+cup|grand\s+prix|championship)\b", txt, re.I):
            continue
        d_str = _parse_date_any(txt, season_hint=(s_start, s_end))
        if d_str and (d_str < OLIMPICI_START_DATE or d_str > today_str):
            continue
        seen_u.add(href)
        comp_links.append((href, txt, d_str or ""))

    def fetch_fie_comp(item):
        c_u, c_txt, d_hint = item
        ch = _http_text(c_u, timeout=11, impersonate=True)
        if not ch:
            return None
        sp_c = BeautifulSoup(ch, "html.parser")
        full_txt = _clean_html(sp_c.get_text(" ", strip=True))
        d_str = _parse_date_any(full_txt[:1500], season_hint=(s_start, s_end)) or d_hint
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > today_str:
            return None
        _, luogo = _normalize_venue(c_txt + " " + full_txt[:500])
        gara_norm = _normalize_winter_event_name(c_txt + " " + full_txt[:220], "Scherma")
        if not re.search(r"\b(?:fioretto|spada|sciabola)\b", gara_norm, re.I):
            return None
        is_team = _is_team_event(gara_norm, "Scherma")
        podio = []
        m_js = re.search(r"_results\s*=\s*(\[[^\]]+\])", ch)
        if m_js:
            try:
                for row in json.loads(m_js.group(1))[:4]:
                    rk = int(row.get("rank") or 0)
                    if 1 <= rk <= 3:
                        nat = (row.get("country") or "").upper()
                        nm_raw = row.get("name") or ""
                        nm = _team_base_label(nat or _country_to_noc(nm_raw)) if is_team else _format_athlete_name(nm_raw)
                        meds = {1: "oro", 2: "argento", 3: "bronzo"}
                        if nm:
                            podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": "", "wr": False})
            except Exception:
                pass
        if not podio:
            for tr in sp_c.select("table tr"):
                cols = [_clean_html(c.get_text(" ", strip=True)) for c in tr.find_all(["td", "th"])]
                if len(cols) >= 3 and cols[0].rstrip(".") in ("1", "2", "3"):
                    rk = int(cols[0].rstrip("."))
                    nat = next((c.upper() for c in cols if re.match(r"^[A-Z]{3}$", c) and c in VALID_NOC_CODES), "")
                    nm_raw = next((c for c in cols[1:] if len(c) >= 3 and c != nat and not c.isdigit()), "")
                    nm = _team_base_label(nat or _country_to_noc(nm_raw)) if is_team else _format_athlete_name(nm_raw)
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    if nm and len(podio) < 3:
                        podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": "", "wr": False})
        if not podio:
            return None
        comp_lbl = "Grand Prix" if "grand prix" in f"{c_txt} {full_txt[:400]}".lower() else ("Mondiali" if "world championship" in f"{c_txt} {full_txt[:400]}".lower() else "Coppa del Mondo")
        vkey, vlabel = _normalize_venue(luogo)
        rec = {
            "id": f"fie_{d_str}_{_canonical_event_code(gara_norm, 'Scherma')}_{vkey or 'x'}",
            "data": d_str, "disciplina": "Scherma", "competizione": comp_lbl, "gara": gara_norm,
            "luogo": vlabel or luogo, "has_ita": any(p["naz"] == "ITA" for p in podio),
            "has_wr": False, "podio": podio[:3], "fonte": "FIE",
        }
        return rec if _is_valid_olympic_record(rec, today_str) else None

    if comp_links:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
        done, _ = concurrent.futures.wait([ex.submit(fetch_fie_comp, it) for it in comp_links[:16]], timeout=22)
        for fut in done:
            try:
                r = fut.result()
                if r:
                    out.append(r)
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
    return out


def _parse_issf_shooting(today_str):
    out = []
    html = _http_text("https://www.issf-sports.org/competitions/results", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    for card in sp.find_all(["div", "article", "tr", "section"]):
        txt = _clean_html(card.get_text(" | ", strip=True))
        if not (40 <= len(txt) <= 450) or not re.search(r"\b(?:rifle|pistol|trap|skeet)\b", txt.lower()):
            continue
        if re.search(r"\b(?:junior|youth)\b", txt, re.I):
            continue
        d_str = _parse_date_any(txt)
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > today_str:
            continue
        gara_norm = _normalize_winter_event_name(txt[:90], "Tiro a Segno")
        is_team = _is_team_event(gara_norm, "Tiro a Segno")
        _, luogo = _normalize_venue(txt)
        podio = []
        for idx, m_p in enumerate(re.finditer(r"(?:1\.|2\.|3\.)\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'’.,\s-]{3,38}?),\s*([A-Z]{3})\b", txt)):
            if idx >= 3:
                break
            nat = m_p.group(2).upper()
            nm = _team_base_label(nat) if is_team else _format_athlete_name(m_p.group(1))
            meds = ["oro", "argento", "bronzo"]
            podio.append({"medaglia": meds[idx], "atleta": nm, "naz": nat, "tempo": "", "wr": False})
        if len(podio) >= 2:
            vkey, vlabel = _normalize_venue(luogo)
            rec = {
                "id": f"issf_{d_str}_{_canonical_event_code(gara_norm, 'Tiro a Segno')}_{vkey or 'x'}",
                "data": d_str, "disciplina": "Tiro a Segno", "competizione": "Coppa del Mondo",
                "gara": gara_norm, "luogo": vlabel, "has_ita": any(p["naz"] == "ITA" for p in podio),
                "has_wr": False, "podio": podio, "fonte": "ISSF",
            }
            if _is_valid_olympic_record(rec, today_str):
                out.append(rec)
    return out


def _parse_world_aquatics(today_str):
    out = []
    data = _http_json("https://api.worldaquatics.com/fina/competitions?pageSize=20&sort=-dateFrom", timeout=12)
    if not data:
        return out
    comps = data if isinstance(data, list) else (data.get("content") or data.get("competitions") or [])
    for c in comps:
        c_id = c.get("id")
        c_name = (c.get("name") or "").strip()
        d_from, d_to = str(c.get("dateFrom") or "")[:10], str(c.get("dateTo") or "")[:10]
        if not c_id or (d_to and d_to < OLIMPICI_START_DATE) or (d_from and d_from > today_str):
            continue
        if not re.search(r"\b(?:world\s+(?:aquatics|swimming)|world\s+cup)\b", c_name, re.I) or re.search(r"\b(?:junior|masters|youth)\b", c_name, re.I):
            continue
        _, luogo = _normalize_venue((c.get("city") or c.get("location") or "").strip())
        evs = _http_json(f"https://api.worldaquatics.com/fina/competitions/{c_id}/events", timeout=12)
        if not evs:
            continue
        ev_list = evs if isinstance(evs, list) else (evs.get("events") or evs.get("content") or [])
        for ev in ev_list:
            ev_name = (ev.get("name") or ev.get("disciplineName") or "").strip()
            ev_date = str(ev.get("date") or d_to or d_from)[:10]
            if not ev_date or ev_date < OLIMPICI_START_DATE or ev_date > today_str or re.search(r"\b(?:heat|prelim|semi)\b", ev_name, re.I):
                continue
            heats = ev.get("heats")
            res_rows = ev.get("results") or (heats[0].get("results") if isinstance(heats, list) and heats and isinstance(heats[0], dict) else [])
            if not res_rows:
                continue
            gara_norm = _normalize_winter_event_name(ev_name, "Nuoto")
            is_team = _is_team_event(gara_norm, "Nuoto")
            podio, seen_rk = [], set()
            for r in res_rows:
                try:
                    rk = int(str(r.get("rank") or r.get("Rank") or 0))
                except Exception:
                    continue
                if rk in (1, 2, 3) and rk not in seen_rk:
                    nat = (r.get("countryCode") or r.get("nat") or r.get("CountryCode") or "").upper()
                    nm_raw = (r.get("fullName") or r.get("athleteName") or r.get("FullName") or "").strip()
                    nm = _team_base_label(nat or _country_to_noc(nm_raw)) if is_team else _format_athlete_name(nm_raw)
                    tm = str(r.get("time") or r.get("result") or r.get("Time") or "").strip()
                    wr = "WR" in str(r.get("recordType") or r.get("record") or "")
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    if nm:
                        seen_rk.add(rk)
                        podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": wr})
            if len(podio) >= 3:
                vkey, vlabel = _normalize_venue(luogo)
                rec = {
                    "id": f"waq_{ev_date}_{_canonical_event_code(gara_norm, 'Nuoto')}_{vkey or 'x'}",
                    "data": ev_date, "disciplina": "Nuoto",
                    "competizione": "Mondiali" if "world" in c_name.lower() else "Coppa del Mondo",
                    "gara": gara_norm, "luogo": vlabel or luogo,
                    "has_ita": any(p["naz"] == "ITA" for p in podio),
                    "has_wr": any(p["wr"] for p in podio), "podio": podio[:3], "fonte": "World Aquatics",
                }
                if _is_valid_olympic_record(rec, today_str):
                    out.append(rec)
    return out


def _clean_wiki_text(el):
    if el is None:
        return ""
    clone = BeautifulSoup(str(el), "html.parser")
    for sup in clone.find_all(["sup", "span"], class_=re.compile(r"reference|sortkey|mw-editsection", re.I)):
        sup.decompose()
    for sup in clone.find_all("sup"):
        sup.decompose()
    txt = html_lib.unescape(re.sub(r"\[[^\]]+\]", "", clone.get_text(" ", strip=True)))
    return re.sub(r"\s+", " ", txt).strip()


def _extract_wiki_cell_lines(el):
    if el is None:
        return []
    clone = BeautifulSoup(str(el), "html.parser")
    for sup in clone.find_all(["sup", "span"], class_=re.compile(r"reference|sortkey|mw-editsection", re.I)):
        sup.decompose()
    for sup in clone.find_all("sup"):
        sup.decompose()
    for br in clone.find_all("br"):
        br.replace_with("\n")
    for blk in clone.find_all(["li", "p", "div"]):
        blk.append("\n")
    raw = html_lib.unescape(re.sub(r"\[[^\]]+\]", "", clone.get_text(" ", strip=False)))
    lines = []
    for ln in raw.split("\n"):
        c = re.sub(r"\s+", " ", ln).strip()
        if c:
            lines.append(c)
    return lines


def _extract_wiki_cell_nocs(cell_el):
    nocs = []
    if cell_el is None:
        return nocs
    for el in cell_el.find_all(["span", "a", "img"]):
        cands = []
        if el.name == "img":
            cands.extend([el.get("alt") or "", el.get("title") or ""])
            src = el.get("src") or ""
            m_src = re.search(r"Flag_of_(?:the_)?([A-Za-z_()%20-]+)\.svg", src, re.I)
            if m_src:
                cands.append(m_src.group(1).replace("_", " ").replace("%20", " "))
        else:
            cands.extend([el.get("title") or "", el.get_text(" ", strip=True) or ""])
        for cand in cands:
            noc = _country_to_noc(cand)
            if noc and noc not in nocs:
                nocs.append(noc)
    return nocs


def _extract_wiki_podium_entry(cell_el, cell_lines, is_team=False, disc="", rank_idx=0):
    cell_nocs = _extract_wiki_cell_nocs(cell_el)
    joined = " ".join(cell_lines)
    is_wr = bool(re.search(r"\bWR\b", joined))
    m_tm = re.search(r"(\d{1,2}[:.]\d{2}(?:[:.]\d{1,3})?|\d{2}\.\d{2})\s*(?:WR|OR|CR)?$", joined)
    tm_val = m_tm.group(1) if m_tm else ""

    cleaned_lines = []
    for ln in cell_lines:
        ln_c = re.sub(r"\s+\d{1,2}[:.]\d{2}(?:[:.]\d+)?(?:\s*(?:WR|OR|CR))?$", "", ln)
        ln_c = re.sub(r"^(?:1\.|2\.|3\.|1st|2nd|3rd)\s+", "", ln_c).strip()
        ln_c, ln_noc = _strip_country_from_text(ln_c)
        if ln_noc and ln_noc not in cell_nocs:
            cell_nocs.append(ln_noc)
        if ln_c and not re.match(r"^(?:\d{1,2}[:.]\d{2}.*|[A-Z]{3}|WR|OR|CR)$", ln_c):
            cleaned_lines.append(ln_c)

    naz = cell_nocs[0] if cell_nocs else ""
    if is_team:
        if not naz:
            naz = _country_to_noc(joined)
        if not naz:
            return "", "", "", False, ""
        crew_hint = _extract_crew_hint(" / ".join(cleaned_lines[:2]) if len(cleaned_lines) >= 2 else " ".join(cleaned_lines))
        return _team_base_label(naz), naz, tm_val, is_wr, crew_hint

    if not cleaned_lines:
        return "", "", "", False, ""

    if disc == "Scherma" and len(cleaned_lines) == 2 and all(len(x.split()) >= 2 for x in cleaned_lines):
        ath = f"{_format_athlete_name(cleaned_lines[0])} / {_format_athlete_name(cleaned_lines[1])}"
    else:
        ath = _format_athlete_name(cleaned_lines[0])

    if len(ath) < 3 or BAD_OLY_TEXT_RE.search(ath):
        return "", "", "", False, ""
    return ath, naz, tm_val, is_wr, ""


def _expand_wiki_table(tbl):
    grid, span_map = [], {}
    for r_idx, tr in enumerate(tbl.find_all("tr")):
        cells, row_cells, c_idx = tr.find_all(["th", "td"]), [], 0
        while True:
            while (r_idx, c_idx) in span_map:
                row_cells.append(span_map.pop((r_idx, c_idx)))
            if not cells:
                break
            cell = cells.pop(0)
            cs = int(cell.get("colspan", 1) or 1)
            rs = int(cell.get("rowspan", 1) or 1)
            item = (_clean_wiki_text(cell), _extract_wiki_cell_lines(cell), cell)
            for dc in range(cs):
                row_cells.append(item)
                for dr in range(1, rs):
                    span_map[(r_idx + dr, c_idx + dc)] = item
            c_idx += cs
        while (r_idx, c_idx) in span_map:
            row_cells.append(span_map.pop((r_idx, c_idx)))
        if row_cells:
            grid.append(row_cells)
    return grid


def _parse_wiki_season_races(url, disc, comp="Coppa del Mondo", season_hint=None, default_year=None, today_str=None):
    out = []
    t_str = today_str or _now_roma().strftime("%Y-%m-%d")
    html = _http_text(url, headers=WIKI_OLY_HEADERS, timeout=16, impersonate=False)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    page_low = sp.find("h1").get_text(" ", strip=True).lower() if sp.find("h1") else ""
    gen_hint = "(Donne)" if "women" in page_low else ("(Uomini)" if "men" in page_low else "")

    infob = sp.find("table", class_=re.compile(r"infobox", re.I))
    ib_txt = _clean_wiki_text(infob) if infob else ""
    fallback_date = _parse_date_any(ib_txt, season_hint=season_hint, default_year=default_year) or ""
    m_loc_ib = re.search(r"(?:Host city|Venue|Location)\s+([A-Za-zÀ-ÿ\s,'-]{3,35})", ib_txt, re.I)
    _, fallback_loc = _normalize_venue(m_loc_ib.group(1).split(",")[0] if m_loc_ib else "")

    cur_heading = ""
    for el in sp.find_all(["h2", "h3", "h4", "table"]):
        if el.name in ("h2", "h3", "h4"):
            cur_heading = _clean_wiki_text(el)
            continue
        if "wikitable" not in " ".join(el.get("class") or []):
            continue
        if re.search(r"\b(?:standings|leaders|overall|medal\s+table|prize\s+money|points|qualif|nations\s+cup)\b", cur_heading, re.I):
            continue
        grid = _expand_wiki_table(el)
        if len(grid) < 2:
            continue

        hdr_idx = 0
        hdr = [c[0].lower() for c in grid[0]]
        if not any(k in " ".join(hdr) for k in ("winner", "1st", "gold")) and len(grid) >= 3:
            hdr2 = [c[0].lower() for c in grid[1]]
            if any(k in " ".join(hdr2) for k in ("winner", "1st", "gold")):
                hdr = [f"{hdr[i]} {hdr2[i]}".strip() if i < len(hdr) else hdr2[i] for i in range(len(hdr2))]
                hdr_idx = 1

        idx_date = next((i for i, h in enumerate(hdr) if "date" in h), -1)
        idx_venue = next((i for i, h in enumerate(hdr) if any(k in h for k in ("venue", "location", "site", "place", "city", "resort"))), -1)
        idx_ev = next((i for i, h in enumerate(hdr) if any(k in h for k in ("event", "discipline", "type", "race", "distance", "weapon", "size"))), -1)
        idx_1 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("winner", "1st", "gold"))), -1)
        idx_2 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("second", "2nd", "silver"))), -1)
        idx_3 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("third", "3rd", "bronze"))), -1)

        if idx_1 == -1 or (idx_date == -1 and not (fallback_date and OLIMPICI_START_DATE <= fallback_date <= t_str)):
            continue
        if idx_venue == idx_ev:
            idx_ev = -1

        sub_section = ""
        for row in grid[hdr_idx + 1:]:
            if len({c[0] for c in row}) == 1:
                sub_txt = row[0][0]
                if len(sub_txt) <= 60:
                    sub_section = sub_txt
                continue
            if idx_1 >= len(row):
                continue
            row_joined = " ".join(c[0].lower() for c in row)
            if re.search(r"\b(?:cancelled|canceled|postponed|cnx|qualification|trial|training)\b", row_joined):
                continue
            d_str = _parse_date_any(row[idx_date][0], season_hint=season_hint, default_year=default_year) if (0 <= idx_date < len(row)) else fallback_date
            if not d_str or d_str < OLIMPICI_START_DATE or d_str > t_str:
                continue

            raw_loc = row[idx_venue][0] if 0 <= idx_venue < len(row) else fallback_loc
            vkey, luogo = _normalize_venue(raw_loc)
            if not luogo and fallback_loc:
                vkey, luogo = _normalize_venue(fallback_loc)

            ev_cell = row[idx_ev][0] if 0 <= idx_ev < len(row) else ""
            head_use = sub_section if re.search(r"^(?:calendar|schedule|results?|medal\s+summary)$", cur_heading, re.I) else f"{cur_heading} {sub_section}".strip()
            if ev_cell and head_use and not re.search(r"foil|epee|épée|sabre|halfpipe|moguls|cross|slalom|downhill|super|sprint|pursuit|mass|individual", ev_cell, re.I):
                raw_ev = f"{head_use} {ev_cell}".strip()
            else:
                raw_ev = ev_cell or head_use or disc
            if gen_hint and not re.search(r"\b(?:men|women|ladies|mixed|team|pairs|ice\s+dance)\b", raw_ev, re.I):
                raw_ev = f"{raw_ev} {gen_hint}".strip()

            ev_name = _normalize_winter_event_name(raw_ev, disc)
            if ev_name.lower() in ("calendar", "medal summary", "individual", "team") and disc != "Skeleton":
                continue

            is_team = _is_team_event(ev_name, disc)
            p1, n1, tm1, wr1, cr1 = _extract_wiki_podium_entry(row[idx_1][2], row[idx_1][1], is_team=is_team, disc=disc, rank_idx=1)
            if not p1:
                continue
            p2, n2, tm2, wr2, cr2 = _extract_wiki_podium_entry(row[idx_2][2], row[idx_2][1], is_team=is_team, disc=disc, rank_idx=2) if 0 <= idx_2 < len(row) else ("", "", "", False, "")
            p3, n3, tm3, wr3, cr3 = _extract_wiki_podium_entry(row[idx_3][2], row[idx_3][1], is_team=is_team, disc=disc, rank_idx=3) if 0 <= idx_3 < len(row) else ("", "", "", False, "")

            podio = (
                [{"medaglia": "oro", "atleta": p1, "naz": n1, "tempo": tm1, "wr": wr1, "_crew": cr1}]
                + ([{"medaglia": "argento", "atleta": p2, "naz": n2, "tempo": tm2, "wr": wr2, "_crew": cr2}] if p2 else [])
                + ([{"medaglia": "bronzo", "atleta": p3, "naz": n3, "tempo": tm3, "wr": wr3, "_crew": cr3}] if p3 else [])
            )
            if len(podio) < 2:
                continue
            rec = {
                "id": f"{re.sub(r'[^a-z0-9]+', '_', disc.lower()).strip('_')}_{d_str}_{_canonical_event_code(ev_name, disc)}_{vkey or 'x'}",
                "data": d_str, "disciplina": disc, "competizione": comp, "gara": ev_name, "luogo": luogo,
                "has_ita": any(p["naz"] == "ITA" for p in podio),
                "has_wr": any(p["wr"] for p in podio),
                "podio": podio, "fonte": "Wikipedia",
            }
            if _is_valid_olympic_record(rec, t_str):
                out.append(rec)
    return out


def _map_coni_discipline(raw_tag, txt):
    low = f"{raw_tag} {txt[:140]}".lower()
    mapping = (
        (r"freestyle|skicross|ski\s*cross|halfpipe|moguls", "Sci Freestyle"),
        (r"snowboard", "Snowboard"),
        (r"sci\s*alpino|slalom|discesa|super-?g|gigante", "Sci Alpino"),
        (r"sci\s*di\s*fondo|fondo", "Sci di Fondo"),
        (r"salto(?:\s+con\s+gli\s+sci)?", "Salto con gli Sci"),
        (r"combinata\s+nordica", "Combinata Nordica"),
        (r"biathlon", "Biathlon"),
        (r"slittino", "Slittino"),
        (r"skeleton", "Skeleton"),
        (r"\bbob\b|monobob", "Bob"),
        (r"short\s*track", "Short Track"),
        (r"speed\s*skating|pista\s+lunga|pattinaggio\s+di\s+velocit", "Speed Skating"),
        (r"pattinaggio(?:\s+di\s+figura|\s+artistico)?", "Pattinaggio Artistico"),
        (r"scherma|fioretto|spada|sciabola", "Scherma"),
        (r"tiro\s+a\s+segno|tiro\s+a\s+volo|carabina|pistola|trap|skeet", "Tiro a Segno"),
        (r"nuoto|tuffi", "Nuoto"),
        (r"atletica|corsa\s+campestre|cross", "Atletica"),
        (r"curling", "Curling"),
        (r"judo|lotta|karate|taekwondo", "Arti Marziali"),
        (r"ciclocross|ciclismo", "Ciclismo"),
    )
    for pat, label in mapping:
        if re.search(pat, low):
            return label
    return raw_tag.strip() or "Sport Olimpici"


def _parse_coni_archivio(today_str):
    notes = []
    html = _http_text("https://www.coni.it/it/archivio-dal-mondo-sportivo.html", timeout=14, impersonate=True)
    if not html:
        return notes
    sp, seen_coni = BeautifulSoup(html, "html.parser"), set()
    for card in sp.find_all(["article", "li", "div"]):
        txt = _clean_html(card.get_text(" | ", strip=True))
        if not (40 <= len(txt) <= 950) or txt.count("|") > 14:
            continue
        m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)\b", txt.lower())
        if not m_d:
            continue
        d_str = f"{m_d.group(3)}-{MONTHS_EN_IT[m_d.group(2)]:02d}-{int(m_d.group(1)):02d}"
        if d_str < OLIMPICI_START_DATE or d_str > today_str:
            continue
        parts = [p.strip() for p in txt.split("|") if p.strip() and not re.search(r"^\d{1,2}\s+\w+\s+202\d$", p.strip(), re.I)]
        if len(parts) < 2:
            continue
        raw_tag = parts[0] if len(parts[0]) <= 32 else ""
        body = " ".join(parts[1:] if raw_tag else parts)
        if len(body) < 25 or body[:60] in seen_coni:
            continue
        seen_coni.add(body[:60])
        notes.append({"data": d_str, "disciplina": _map_coni_discipline(raw_tag, body), "nota": body[:300]})
    return notes


def _parse_oasport_olimpici_notes(today_str):
    notes = []
    for f_url in ("https://www.oasport.it/category/sport-invernali/feed/", "https://www.oasport.it/category/scherma/feed/"):
        xml_txt = _http_text(f_url, timeout=12, impersonate=True)
        for it in _extract_rss_items(xml_txt)[:15]:
            dt = _parse_pubdate(it["pub"])
            if not dt:
                continue
            d_str = dt.strftime("%Y-%m-%d")
            if d_str < OLIMPICI_START_DATE or d_str > today_str:
                continue
            tit, desc = _clean_html(it["title"]), _clean_html(it["desc"])
            low = f"{tit} {desc}".lower()
            if re.search(r"\b(?:orari|dove\s+vedere|sport\s+in\s+tv|programma|convocati|start\s+list|classifica\s+generale)\b", low):
                continue
            if re.search(r"\b(?:vince|trionfa|oro|argento|bronzo|podio|chiude|quarta|quinto|second[oa]|terz[oa])\b", low):
                disc = _map_coni_discipline("", low)
                if disc != "Sport Olimpici":
                    notes.append({"data": d_str, "disciplina": disc, "nota": f"{tit}. {desc}"[:280]})
    return notes


def _note_strictly_matches_race(note_txt, rec):
    if not note_txt:
        return False
    low = _ascii_fold(note_txt)
    gara = _ascii_fold(rec.get("gara", ""))
    is_men = "(uomini)" in gara
    is_women = "(donne)" in gara
    women_markers = r"\b(?:donne|femminil\w*|vittozzi|wierer|goggia|brignone|bassino|curtoni|malsiner|voetter|votter|oberhofer|casasola|battocletti|errigo|volpi|favaretto|palumbo|quadarella|lollobrigida)\b"
    men_markers = r"\b(?:uomini|maschil\w*|paris|casse|vinatzer|kastlunger|giacomel|hofer|bionaz|graz|pellegrino|baumgartner|fischnaller|macchi|marini|foconi|bianchi|ceccon|martinenghi|grassl)\b"
    if is_men and re.search(women_markers, low) and not re.search(men_markers, low):
        return False
    if is_women and re.search(men_markers, low) and not re.search(women_markers, low):
        return False
    if re.search(r"\bclassifica\s+(?:generale|coppa\s+del\s+mondo)\b", low):
        return False

    podio = rec.get("podio") or []
    surnames = []
    for p in podio:
        atl = _ascii_fold(p.get("atleta", ""))
        if not atl.startswith("team "):
            toks = [t for t in atl.split() if len(t) >= 4]
            if toks:
                surnames.append(toks[-1])
    surname_hit = any(re.search(rf"\b{re.escape(sn)}\b", low) for sn in surnames)

    vkey, vlabel = _normalize_venue(rec.get("luogo", ""))
    loc_hit = bool(vlabel and _ascii_fold(vlabel.split()[0]) in low)
    if vlabel and not loc_hit:
        for pat, other_vk, _ in VENUES_NORM:
            if other_vk != vkey and re.search(rf"\b{pat}\b", low, re.I):
                return False

    spec_hit = False
    for kw in ("slalom", "gigante", "discesa", "super-g", "sprint", "inseguimento", "mass start", "individuale", "staffetta", "fioretto", "spada", "sciabola", "monobob", "bob a 4", "bob a 2", "doppio", "singolo", "senior", "under 23", "under 20", "u23", "u20"):
        if kw in gara and kw.replace("under ", "u") in low.replace("under ", "u"):
            spec_hit = True
            break

    return surname_hit or (loc_hit and spec_hit)


def _build_race_comment(rec):
    if rec.get("italiani_nota"):
        return rec["italiani_nota"]
    podio = rec.get("podio") or []
    if not podio:
        return ""
    p1 = podio[0]
    oro_s = f"{p1['atleta']} ({p1['naz']})" if p1.get("naz") else p1["atleta"]
    tm_s = f" in {p1['tempo']}" if p1.get("tempo") else ""
    loc_s = f" a {rec['luogo']}" if rec.get("luogo") else ""
    ita_podium = [p for p in podio if p.get("naz") == "ITA"]

    if p1.get("naz") == "ITA":
        parts = [f"Vittoria per {oro_s}{tm_s}{loc_s}."]
    elif ita_podium:
        p_ita = ita_podium[0]
        pos_ita = podio.index(p_ita) + 1
        ita_gap = f" ({p_ita['tempo']})" if p_ita.get("tempo") else ""
        parts = [f"Successo di {oro_s}{tm_s}{loc_s}; {pos_ita}° posto azzurro per {p_ita['atleta']} (ITA){ita_gap}."]
    else:
        parts = [f"Successo di {oro_s}{tm_s}{loc_s}."]

    if len(podio) >= 2:
        p2 = podio[1]
        p2_s = f"{p2['atleta']} ({p2['naz']})" if p2.get("naz") else p2["atleta"]
        g2 = f" ({p2['tempo']})" if p2.get("tempo") else ""
        if len(podio) >= 3:
            p3 = podio[2]
            p3_s = f"{p3['atleta']} ({p3['naz']})" if p3.get("naz") else p3["atleta"]
            parts.append(f"Completano il podio {p2_s}{g2} e {p3_s}.")
        else:
            parts.append(f"Secondo posto per {p2_s}{g2}.")

    if rec.get("has_wr") or any(p.get("wr") for p in podio):
        parts.append("Registrato un nuovo Record del Mondo (WR)!")
    elif p1.get("naz") == "ITA" and len(ita_podium) >= 2:
        parts.append("Doppietta/festa azzurra sul podio!")
    elif p1.get("naz") == "ITA":
        parts.append("Trionfo azzurro in questa prova!")
    elif rec.get("has_ita"):
        parts.append("Italia presente sul podio!")
    return " ".join(parts)


def _clean_and_normalize_record(rec, today_str):
    if not isinstance(rec, dict):
        return None
    disc = (rec.get("disciplina") or "").strip()
    gara_raw = html_lib.unescape((rec.get("gara") or "").strip())
    luogo_raw = html_lib.unescape((rec.get("luogo") or "").strip())

    # Ripara colonne invertite ereditate (es. Slittino PyeongChang / Doubles)
    if luogo_raw.lower() in ("doubles", "singles", "team relay", "mixed") and not re.search(r"\b(?:doubles?|singles?|relay)\b", gara_raw, re.I):
        gara_raw, luogo_raw = luogo_raw, gara_raw
    if len(COUNTRY_NAME_RE.findall(luogo_raw)) >= 2:
        _, ex_v = _normalize_venue(gara_raw)
        luogo_raw = ex_v or ""

    vkey, vlabel = _normalize_venue(luogo_raw)
    gara_norm = _normalize_winter_event_name(gara_raw, disc)
    if re.match(r"^(?:calendar|medal\s+summary|sci\s+alpino)$", gara_norm, re.I) and disc == "Sci Alpino":
        gara_norm = "Coppa del Mondo"
    if disc == "Ciclismo" and "ciclocross" in gara_norm.lower() and not re.search(r"\((?:uomini|donne|misto)\)", gara_norm, re.I):
        if any(n in _ascii_fold(p.get("atleta", "")) for p in (rec.get("podio") or []) for n in ("casasola", "brand", "bakker", "alvarado", "pieterse", "van empel")):
            gara_norm = f"{gara_norm} (Donne)"

    is_team = _is_team_event(gara_norm, disc, rec.get("podio"))

    new_podio = []
    for idx, p in enumerate(rec.get("podio") or [], start=1):
        atl_raw = html_lib.unescape((p.get("atleta") or "").strip())
        nat = (p.get("naz") or "").strip().upper()
        crew_hint = p.get("_crew") or ""
        if not nat:
            atl_c, nat_c = _strip_country_from_text(atl_raw)
            nat = nat_c
        else:
            atl_c, _ = _strip_country_from_text(atl_raw)
        if is_team:
            nat = nat or _country_to_noc(atl_raw)
            if not crew_hint:
                crew_hint = _extract_crew_hint(atl_c or atl_raw)
            atl = _team_base_label(nat)
        else:
            atl = _format_athlete_name(atl_c or atl_raw)
        if not atl or BAD_OLY_TEXT_RE.search(atl):
            continue
        new_podio.append({
            "medaglia": p.get("medaglia") or {1: "oro", 2: "argento", 3: "bronzo"}.get(idx, "oro"),
            "atleta": atl,
            "naz": nat,
            "tempo": (p.get("tempo") or "").strip(),
            "wr": bool(p.get("wr")),
            "_crew": crew_hint,
        })

    if not new_podio:
        return None

    if is_team:
        counts = {}
        for p in new_podio:
            counts[p["atleta"]] = counts.get(p["atleta"], 0) + 1
        seen_t = {}
        for p in new_podio:
            nm = p["atleta"]
            if counts[nm] > 1:
                if p.get("_crew"):
                    p["atleta"] = f"{nm} ({p['_crew']})"
                else:
                    seen_t[nm] = seen_t.get(nm, 0) + 1
                    rom = {1: " I", 2: " II", 3: " III"}.get(seen_t[nm], f" {seen_t[nm]}")
                    p["atleta"] = f"{nm}{rom}"

    for p in new_podio:
        p.pop("_crew", None)

    out = {
        "id": rec.get("id") or f"{re.sub(r'[^a-z0-9]+', '_', disc.lower()).strip('_')}_{rec.get('data')}_{_canonical_event_code(gara_norm, disc)}_{vkey or 'x'}",
        "data": (rec.get("data") or "").strip(),
        "disciplina": disc,
        "competizione": (rec.get("competizione") or "Coppa del Mondo").strip(),
        "gara": gara_norm,
        "luogo": vlabel or luogo_raw,
        "has_ita": any(p["naz"] == "ITA" for p in new_podio),
        "has_wr": any(p["wr"] for p in new_podio),
        "podio": new_podio[:3],
        "fonte": rec.get("fonte") or "",
    }
    if rec.get("italiani_nota"):
        nota_c = html_lib.unescape(rec["italiani_nota"]).strip()
        if _note_strictly_matches_race(nota_c, out):
            out["italiani_nota"] = nota_c
            if "itali" in nota_c.lower() or "azzurr" in nota_c.lower():
                out["has_ita"] = True
    return out if _is_valid_olympic_record(out, today_str) else None


def aggiorna_sport_olimpici():
    now = _now_roma()
    today_str = now.strftime("%Y-%m-%d")
    s_start, s_end = _season_years(now)
    print(f"🏅 Aggiorno sezione Sport Olimpici (dal {OLIMPICI_START_DATE})...")

    w_tag = f"{s_start}%E2%80%93{s_end % 100:02d}"
    wiki_sources = [
        ("Sci Alpino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Alpine_Ski_World_Cup", (s_start, s_end), None),
        ("Sci di Fondo", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Cross-Country_World_Cup", (s_start, s_end), None),
        ("Salto con gli Sci", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Ski_Jumping_World_Cup", (s_start, s_end), None),
        ("Combinata Nordica", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Nordic_Combined_World_Cup", (s_start, s_end), None),
        ("Snowboard", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Snowboard_World_Cup", (s_start, s_end), None),
        ("Sci Freestyle", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Freestyle_Ski_World_Cup", (s_start, s_end), None),
        ("Biathlon", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Biathlon_World_Cup", (s_start, s_end), None),
        ("Speed Skating", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Speed_Skating_World_Cup", (s_start, s_end), None),
        ("Short Track", "World Tour", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Short_Track_World_Tour", (s_start, s_end), None),
        ("Pattinaggio Artistico", "Grand Prix (Finali)", f"https://en.wikipedia.org/wiki/{w_tag}_Grand_Prix_of_Figure_Skating_Final", (s_start, s_end), None),
        ("Bob", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Bobsleigh_World_Cup", (s_start, s_end), None),
        ("Skeleton", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Skeleton_World_Cup", (s_start, s_end), None),
        ("Slittino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Luge_World_Cup", (s_start, s_end), None),
        ("Scherma", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Fencing_World_Cup", (s_start, s_end), None),
        ("Ciclismo", "Coppa del Mondo Ciclocross", f"https://en.wikipedia.org/wiki/{w_tag}_UCI_Cyclo-cross_World_Cup", (s_start, s_end), None),
        ("Curling", "Europei", "https://en.wikipedia.org/wiki/2026_European_Curling_Championships", None, 2026),
        ("Nuoto", "Mondiali Vasca Corta", "https://en.wikipedia.org/wiki/2026_World_Aquatics_Swimming_Championships_(25_m)", None, 2026),
        ("Atletica", "Europei di Cross", "https://en.wikipedia.org/wiki/2026_European_Cross_Country_Championships", None, 2026),
        ("Tiro a Segno", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2026_ISSF_World_Cup", None, 2026),
    ]
    if s_end >= 2027 and now.year >= 2027:
        wiki_sources.extend([
            ("Sci Alpino", "Mondiali", "https://en.wikipedia.org/wiki/FIS_Alpine_World_Ski_Championships_2027", None, 2027),
            ("Sci di Fondo", "Mondiali", "https://en.wikipedia.org/wiki/FIS_Nordic_World_Ski_Championships_2027", None, 2027),
            ("Snowboard", "Mondiali", "https://en.wikipedia.org/wiki/2027_FIS_Freestyle_Ski_and_Snowboarding_World_Championships", None, 2027),
            ("Biathlon", "Mondiali", "https://en.wikipedia.org/wiki/Biathlon_World_Championships_2027", None, 2027),
            ("Pattinaggio Artistico", "Europei", "https://en.wikipedia.org/wiki/2027_European_Figure_Skating_Championships", None, 2027),
            ("Pattinaggio Artistico", "Mondiali", "https://en.wikipedia.org/wiki/2027_World_Figure_Skating_Championships", None, 2027),
            ("Speed Skating", "Mondiali", "https://en.wikipedia.org/wiki/2027_World_Single_Distances_Speed_Skating_Championships", None, 2027),
            ("Short Track", "Mondiali", "https://en.wikipedia.org/wiki/2027_World_Short_Track_Speed_Skating_Championships", None, 2027),
            ("Slittino", "Mondiali", "https://en.wikipedia.org/wiki/2027_FIL_World_Luge_Championships", None, 2027),
            ("Bob", "Mondiali", "https://en.wikipedia.org/wiki/IBSF_World_Championships_2027", None, 2027),
            ("Atletica", "Europei Indoor", "https://en.wikipedia.org/wiki/2027_European_Athletics_Indoor_Championships", None, 2027),
            ("Tiro a Segno", "Coppa del Mondo", "https://en.wikipedia.org/wiki/2027_ISSF_World_Cup", None, 2027),
        ])

    storico_clean = []
    if os.path.exists(OLIMPICI_STORICO_FILE):
        try:
            with open(OLIMPICI_STORICO_FILE, "r", encoding="utf-8") as f:
                raw_st = json.load(f)
                if isinstance(raw_st, dict):
                    nota_freq = {}
                    for rec in raw_st.values():
                        nt = html_lib.unescape((rec.get("italiani_nota") or "").strip())
                        if nt:
                            nota_freq[nt] = nota_freq.get(nt, 0) + 1
                    for rec in raw_st.values():
                        nt = html_lib.unescape((rec.get("italiani_nota") or "").strip())
                        if nt and nota_freq.get(nt, 0) > 1:
                            rec = dict(rec)
                            rec.pop("italiani_nota", None)
                        c_rec = _clean_and_normalize_record(rec, today_str)
                        if c_rec:
                            storico_clean.append(c_rec)
        except Exception:
            pass

    nuove = []
    ex_fed = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    fed_futs = [
        ex_fed.submit(_parse_biathlon_ibu, today_str),
        ex_fed.submit(_parse_fis_results, today_str),
        ex_fed.submit(_parse_isu_speed_api, today_str),
        ex_fed.submit(_parse_fil_luge, today_str),
        ex_fed.submit(_parse_ibsf_bobsleigh_skeleton, today_str),
        ex_fed.submit(_parse_fie_scherma, today_str),
        ex_fed.submit(_parse_issf_shooting, today_str),
        ex_fed.submit(_parse_world_aquatics, today_str),
    ]
    for disc, comp, w_url, s_hint, def_yr in wiki_sources:
        fed_futs.append(ex_fed.submit(_parse_wiki_season_races, w_url, disc, comp, s_hint, def_yr, today_str))

    done_f, _ = concurrent.futures.wait(fed_futs, timeout=55)
    for fut in done_f:
        try:
            for item in fut.result():
                c_item = _clean_and_normalize_record(item, today_str)
                if c_item:
                    nuove.append(c_item)
        except Exception:
            pass
    ex_fed.shutdown(wait=False, cancel_futures=True)

    athlete_noc_idx = {}
    for rec in storico_clean + nuove:
        for p in rec.get("podio") or []:
            atl_k = _ascii_fold(p.get("atleta", ""))
            nat = (p.get("naz") or "").strip().upper()
            if atl_k and not atl_k.startswith("team ") and nat in VALID_NOC_CODES:
                athlete_noc_idx.setdefault((atl_k, rec["disciplina"]), nat)
                athlete_noc_idx.setdefault((atl_k, ""), nat)

    for rec in storico_clean + nuove:
        for p in rec.get("podio") or []:
            if not p.get("naz"):
                atl_k = _ascii_fold(p.get("atleta", ""))
                nat = athlete_noc_idx.get((atl_k, rec["disciplina"])) or athlete_noc_idx.get((atl_k, ""), "")
                if nat:
                    p["naz"] = nat
        rec["has_ita"] = any(p["naz"] == "ITA" for p in rec["podio"])

    def _record_quality(r):
        p_cnt = len(r.get("podio") or [])
        noc_cnt = sum(1 for p in r.get("podio") or [] if p.get("naz"))
        tm_cnt = sum(1 for p in r.get("podio") or [] if p.get("tempo"))
        src_p = SOURCE_PRIORITY.get(r.get("fonte", ""), 10)
        generic_pen = -30 if r.get("gara") in ("Coppa del Mondo", "Bob") else 0
        return (src_p + generic_pen, noc_cnt, tm_cnt, p_cnt)

    by_sig = {}
    for rec in storico_clean + nuove:
        vkey, _ = _normalize_venue(rec.get("luogo", ""))
        ev_code = _canonical_event_code(rec["gara"], rec["disciplina"])
        oro_k = _ascii_fold(rec["podio"][0]["atleta"])
        sig = (rec["data"], rec["disciplina"], ev_code, vkey)

        alt_key = next(
            (
                k for k, v in by_sig.items()
                if k[0] == rec["data"] and k[1] == rec["disciplina"]
                and _ascii_fold(v["podio"][0]["atleta"]) == oro_k
                and (
                    k[3] == vkey or not k[3] or not vkey
                    or ev_code == k[2]
                    or "coppadelmondo" in (ev_code.split("_")[0], k[2].split("_")[0])
                    or "bob" in (ev_code.split("_")[0], k[2].split("_")[0])
                )
            ),
            None,
        )
        target_key = alt_key or sig
        if target_key not in by_sig:
            by_sig[target_key] = rec
        else:
            ex = by_sig[target_key]
            winner, loser = (rec, ex) if _record_quality(rec) > _record_quality(ex) else (ex, rec)
            if not winner.get("luogo") and loser.get("luogo"):
                winner["luogo"] = loser["luogo"]
            if not winner.get("italiani_nota") and loser.get("italiani_nota") and _note_strictly_matches_race(loser["italiani_nota"], winner):
                winner["italiani_nota"] = loser["italiani_nota"]
            for idx_p, wp in enumerate(winner["podio"]):
                if not wp.get("naz") and idx_p < len(loser["podio"]) and loser["podio"][idx_p].get("naz"):
                    wp["naz"] = loser["podio"][idx_p]["naz"]
                if not wp.get("tempo") and idx_p < len(loser["podio"]) and loser["podio"][idx_p].get("tempo"):
                    wp["tempo"] = loser["podio"][idx_p]["tempo"]
            winner["has_ita"] = any(p["naz"] == "ITA" for p in winner["podio"]) or bool(winner.get("italiani_nota") and "itali" in winner["italiani_nota"].lower())
            winner["has_wr"] = any(p.get("wr") for p in winner["podio"])
            by_sig[target_key] = winner

    all_notes = _parse_coni_archivio(today_str) + _parse_oasport_olimpici_notes(today_str)
    used_notes = set()
    for r in sorted(by_sig.values(), key=lambda x: (x["data"], x["disciplina"], x["gara"])):
        if not r.get("italiani_nota"):
            for idx_n, cn in enumerate(all_notes):
                if idx_n in used_notes:
                    continue
                if cn["data"] == r["data"] and cn["disciplina"] == r["disciplina"] and _note_strictly_matches_race(cn["nota"], r):
                    r["italiani_nota"] = cn["nota"]
                    if "itali" in cn["nota"].lower() or "azzurr" in cn["nota"].lower():
                        r["has_ita"] = True
                    used_notes.add(idx_n)
                    break
        r["commento"] = _build_race_comment(r)

    clean_storico = {r["id"]: r for r in by_sig.values()}
    with open(OLIMPICI_STORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(clean_storico, f, ensure_ascii=False, indent=2)

    all_races = sorted(clean_storico.values(), key=lambda x: (x["data"], x["disciplina"], x["gara"]), reverse=True)
    wins = {}
    for r in all_races:
        disc = r["disciplina"]
        is_team = _is_team_event(r["gara"], disc, r.get("podio"))
        for p in (r.get("podio") or []):
            med, naz = p.get("medaglia", ""), p.get("naz", "")
            raw_atl = p.get("atleta", "")
            if is_team or raw_atl.lower().startswith("team "):
                nm_clean = re.sub(r"\s*\([^)]*\)\s*$", "", raw_atl).strip()
                nm_clean = re.sub(r"\s+(?:I{1,3}|\d+)$", "", nm_clean).strip()
                names_to_count = [nm_clean] if nm_clean else []
            else:
                names_to_count = [x.strip() for x in raw_atl.split(" / ") if x.strip()]
            for nm in names_to_count:
                if not nm or BAD_OLY_TEXT_RE.search(nm):
                    continue
                row = wins.setdefault((nm.lower(), disc), {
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
                if p.get("wr"):
                    row["wr"] += 1
                row["podi"] += 1

    classifica = sorted(wins.values(), key=lambda x: (-x["vittorie"], -x["argenti"], -x["bronzi"], x["atleta"]))[:120]
    out_olimpici = {
        "aggiornato": now.strftime("%d/%m/%Y %H:%M"),
        "anno": f"dal {datetime.strptime(OLIMPICI_START_DATE, '%Y-%m-%d').strftime('%d/%m/%Y')}",
        "totale_gare_stagione": len(all_races),
        "gare": all_races[:180],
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
