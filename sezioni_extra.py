import concurrent.futures
import email.utils
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dati_tv import PAESI_TV, carica_stato_canali, http_get

try:
    import biathlonresults
except ImportError:
    biathlonresults = None

TZ_ROMA = ZoneInfo("Europe/Rome")
NOW = datetime.now(TZ_ROMA)
TODAY_STR = NOW.strftime("%Y-%m-%d")
OLIMPICI_START_DATE = "2026-12-12"
SEAS_START_YR = NOW.year if NOW.month >= 8 else NOW.year - 1
SEAS_END_YR = SEAS_START_YR + 1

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

WIKI_OLY_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}


def _http_text(url, headers=None, timeout=14, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def _load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    return d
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
    low = f" {text.lower()} "
    it_hits = sum(1 for w in (" il ", " la ", " lo ", " gli ", " le ", " della ", " delle ", " per ", " con ", " su ", " in diretta ", " diritti ", " rinnova ", " acquisisce ", " esclusiva ", " fino al ", " campionato ", " stagione ", " trasmetter", " accordo ") if w in low)
    foreign_hits = sum(1 for w in (" the ", " with ", " and ", " rights ", " deal ", " broadcast ", " secures ", " acquires ", " extends ", " pulls out ", " walks away ", " derechos ", " droits ", " rechte ", " sichert ", " für ", " ausstieg ", " verlängert ", " zurück ") if w in low)
    return it_hits >= 2 and foreign_hits == 0


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", (text or "")).strip()
    if not txt or _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    q_tr = quote_plus(txt[:700])
    raw = _http_text(f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={q_tr}", timeout=8, impersonate=False)
    if raw:
        try:
            arr = json.loads(raw)
            if isinstance(arr, list) and arr and isinstance(arr[0], list):
                tr = re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip()
                if tr:
                    cache[txt] = tr
                    return tr
        except Exception:
            pass
    return txt


def _clean_html(txt):
    if not txt:
        return ""
    s = str(txt)
    if "<" in s and ">" in s:
        s = BeautifulSoup(s, "html.parser").get_text(" ", strip=True)
    out = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", out)


def _parse_pubdate(s):
    if not s:
        return None
    s = s.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        return (dt if dt.tzinfo else dt.replace(tzinfo=TZ_ROMA)).astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 12), int(m.group(5) or 0), tzinfo=TZ_ROMA)
        except Exception:
            pass
    m_de = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m_de:
        try:
            return datetime(int(m_de.group(3)), int(m_de.group(2)), int(m_de.group(1)), 12, 0, tzinfo=TZ_ROMA)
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
                elif t in ("description", "encoded") and ch.text and not desc:
                    desc = _clean_html(ch.text)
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
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|calcio|f1|motogp|tennis|arena|deutschland|italia|uk)?\b"),
        ("NOW", r"\bnow\s*tv\b|\bsu\s+now\b"), ("Rai Sport", r"\brai(?:\s*sport|\s*1|\s*2|\s*3|\s*play)?\b"),
        ("Mediaset", r"\bmediaset(?:\s*infinity)?\b|\bcanale\s*5\b|\bitali[ae]?\s*1\b"), ("TV8", r"\btv8\b"),
        ("Discovery+", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b|\bwbd\b|\bwarner\s+bros\.?\s*discovery\b"),
        ("Eurosport", r"\beurosport\b"), ("HBO Max", r"\bhbo\s*max\b"), ("Prime Video", r"\b(?:amazon\s+)?prime\s+video\b"),
        ("Disney+", r"\bdisney\s*\+|\bdisney\s+plus\b"), ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"),
        ("LBA TV", r"\blba\s*tv\b"), ("Como TV", r"\bcomo\s*tv\b"), ("PallamanoTV", r"\bpallamano\s*tv\b"),
        ("Fencing TV", r"\bfencing\s*tv\b"), ("Eurovision Sport", r"\beurovision\s*sport\b"),
        ("Sportdigital", r"\bsportdigital(?:\s*(?:fussball|fußball|1\+|2|edge))?\b"),
        ("RTL", r"\brtl(?:\s*(?:deutschland|nitro|up|\+|television))?\b"), ("MagentaSport", r"\bmagentasport\b|\bmagenta\s+sport\b"),
        ("Dyn", r"\bdyn(?:\s+sport|\s+media)?\b"), ("DF1", r"\bdf1\b"), ("Sport1", r"\bsport\s*1\b"),
        ("ProSieben", r"\bprosieben(?:\s*maxx)?\b"), ("SAT.1", r"\bsat\.?\s*1\b"), ("ARD / ZDF", r"\bard\b|\bzdf\b|\bdas\s+erste\b"),
        ("ORF", r"\borf(?:\s*1|\s*sport)?\b"), ("ServusTV", r"\bservus\s*tv\b"), ("RSI", r"\brsi(?:\s*la\s*2|\s*play)?\b"),
        ("ESPN", r"\bespn(?:\+| plus| deportes)?\b"), ("FOX Sports", r"\bfox\s+sports?\b"), ("TNT Sports", r"\btnt\s+sports?\b"),
        ("Yahoo Sports Network", r"\byahoo\s+sports(?:\s+network)?\b"),
        ("BBC", r"\bbbc(?:\s+sport|\s+one|\s+two|\s+iplayer)?\b"), ("ITV", r"\bitv(?:\s*1|\s*4|\s*x|\s+sport)?\b"),
        ("Canal+", r"\bcanal\s*\+|\bcanal\s+plus\b"), ("beIN Sports", r"\bbein\s*sports?\b"), ("L'Équipe", r"\bl['’]?[eé]quipe\b"),
        ("Movistar+", r"\bmovistar(?:\s*\+|\s+plus)?\b"), ("RTVE / Teledeporte", r"\brtve\b|\btve\b|\bteledeporte\b"),
        ("Digi Sport", r"\bdigi\s*sport\b"), ("Prima Sport", r"\bprima\s*sport\b"), ("Arena Sport", r"\barena\s*sport\b"),
        ("TVP Sport", r"\btvp(?:\s*sport)?\b"), ("ČT sport", r"\b(?:čt|ct)\s*sport\b"),
        ("ERT / Action 24", r"\bert(?:\s*flix|\s*[123])?\b|\baction\s*24\b"),
        ("TRT / HT Spor", r"\btrt(?:\s*spor|\s*[13])?\b|\bht\s*spor\b"), ("Globo / GE TV", r"\b(?:tv\s+)?globo\b|\bge\s*tv\b"),
        ("CazéTV", r"\bcaz[eé]\s*tv\b"), ("Xsports", r"\bxsports\b"), ("FIFA+", r"\bfifa\s*\+|\bfifa\s+plus\b"),
        ("ON Sport", r"\bon\s*(?:time\s*)?sports?\b"), ("SportyTV / SABC", r"\bsportytv\b|\bsabc\b"), ("TCS GO", r"\btcs\s*go\b"),
    ]
    seen = {p[0].lower() for p in patterns}
    blocked = {"live", "sport", "sports", "tv", "free", "extra", "plus", "play", "uno", "due", "news", "max", "one", "two", "hd", "band"}
    for p_name, p_data in PAESI_TV.items():
        if any(x in p_name for x in ("Free", "Pluto", "Plex", "Roku", "Samsung", "Rakuten")):
            continue
        for ch_lbl in (p_data.get("canali") or {}).keys():
            clean = re.sub(r"\s+(?:\d+|IT|UK|DE|FR|ES|US|BR|PT|PL|RO|GR|RS|HR|HU|CZ|SK|AL|BG|NL|BE|CH|AT|SE|NO|DK|FI|AU|NZ|CA|TR)$", "", re.sub(r"\s*\([^)]*\)", "", ch_lbl)).strip()
            low = clean.lower()
            if len(clean) >= 4 and low not in blocked and low not in seen and not any(low in s or s in low for s in seen):
                seen.add(low)
                patterns.append((clean, r"\b" + re.escape(low) + r"\b"))
    return patterns


RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+di\s+trasmissione|diritti\s+media|diritti\s+streaming|"
    r"esclusiva|sublicenza|acquisisce|acquistat[oiae]|si\s+aggiudica|rinnov[ao]|rinuncia|in\s+chiaro|gratis\s+su|bando\s+diritti|asta\s+diritti|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|exclusive\s+rights|acquires?\s+rights|secures?\s+rights|"
    r"extends?\s+deal|renews?\s+(?:deal|rights)|broadcast\s+deal|media\s+deal|pulls?\s+out|walks?\s+away|withdraws?|"
    r"droits\s+tv|droits\s+de\s+diffusion|derechos\s+tv|derechos\s+audiovisuales|direitos\s+tv|"
    r"übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|senderechte|ausstieg|bieter\w*|zurückzieh\w*|verlänger\w*|sichert\s+sich)\b|rechte\b",
    re.I,
)
SPORT_OR_COMP_RE = re.compile(
    r"\b(?:serie\s*a|serie\s*b|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|"
    r"coupe\s+de\s+france|coppa\s+italia|copa\s+del\s+rey|fa\s+cup|dfb[\s\-]*pokal|mondiali|world\s+cup|olimpiadi|olympics?|milano[\s-]*cortina|"
    r"formula\s*1|formel[\s\-]*1|formule\s*1|f1\b|motogp|superbike|nba|eurolega|euroleague|lba\b|legabasket|tennis|atp|wta|volley|pallavolo|superlega|"
    r"rugby|champions\s+cup|nfl|nhl|sci|biathlon|nuoto|atletica|pallamano|handball|scherma|calcio|football|soccer|fußball|fussball|basket|basketball|sport\s+rights|pokal)\b",
    re.I,
)
BAD_NEWS_RE = re.compile(
    r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|calciomercato|fantacalcio|pronostico|quote\s+scommesse|odds|prediction|"
    r"how\s+to\s+watch|where\s+to\s+watch|dove\s+veder(?:la|lo|e)\s+in\s+tv|ascolti\s+tv|auditel|coupon|sconto|black\s+friday|recensione)\b",
    re.I,
)
SPAM_RIGHTS_RE = re.compile(
    r"(?:autoracing1|radio\s*g[üu]tersloh|radioguetersloh|giornale\s*motori|giornalemotori|karlobag|formula\s*live\s*pulse|formulalivepulse|"
    r"radioduisburg|radioherne|radiowestfalica|radiobielefeld|radiokoeln|radiohagen|radioenneperuhr|radiolippe|radiobochum|radioessen|radiosauerland|radiowuppertal|radiomk)",
    re.I,
)
TRUSTED_GN_DOMAINS = {
    "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it", "italiaoggi.it", "tvblog.it", "davidemaggio.it",
    "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "adnkronos.com", "rainews.it", "sky.it",
    "advanced-television.com", "broadbandtvnews.com", "sportspromedia.com", "sportbusiness.com", "rxtvinfo.com",
    "sportsmediawatch.com", "frontofficesports.com", "awfulannouncing.com", "sportico.com",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "reuters.com", "worldsoccertalk.com",
    "variety.com", "hollywoodreporter.com", "espn.com", "lequipe.fr", "mediasportif.fr", "rmcsport.bfmtv.com", "ozap.com",
    "2playbook.com", "palco23.com", "marca.com", "as.com", "mundodeportivo.com", "satkurier.pl", "mktesportivo.com",
    "digitalfernsehen.de", "quotenmeter.de", "dwdl.de", "kicker.de", "sportschau.de", "sport1.de", "ran.de", "motorsport-total.com",
}


def _host_matches_trusted(url_or_domain):
    if not url_or_domain:
        return False
    host = urlparse(url_or_domain if "://" in url_or_domain else f"https://{url_or_domain}").netloc.lower().removeprefix("www.")
    return any(host == d or host.endswith(f".{d}") for d in TRUSTED_GN_DOMAINS)


def _scarica_html_news_cards():
    out = []
    for src_name, page_url, base_u in (
        ("Calcio e Finanza", "https://www.calcioefinanza.it/?refresh_ce", "https://www.calcioefinanza.it/"),
        ("Advanced Television", "https://www.advanced-television.com/category/articles/", "https://www.advanced-television.com/"),
        ("2Playbook", "https://www.2playbook.com/", "https://www.2playbook.com/"),
        ("Palco23", "https://www.palco23.com/", "https://www.palco23.com/"),
    ):
        html = _http_text(page_url, timeout=14, impersonate=True)
        if not html:
            continue
        sp, seen_u = BeautifulSoup(html, "html.parser"), set()
        for art in sp.find_all(["article", "div"], class_=re.compile(r"post|article|entry|td_module|news|card", re.I)):
            a, h_el = art.find("a", href=True), art.find(["h2", "h3", "h4"])
            tit_el = h_el.find("a") if (h_el and h_el.find("a")) else (h_el or a)
            if not tit_el:
                continue
            href = urljoin(base_u, (tit_el.get("href") or (a["href"] if a else "")).strip())
            tit = re.sub(r"\s+", " ", tit_el.get_text(" ", strip=True)).strip()
            if not href or href in seen_u or len(tit) < 18:
                continue
            seen_u.add(href)
            p_el, t_el = art.find("p"), art.find("time")
            desc = re.sub(r"\s+", " ", p_el.get_text(" ", strip=True)).strip() if p_el else ""
            pub_s = (t_el.get("datetime") or t_el.get_text(" ", strip=True)) if t_el else ""
            out.append({"title": tit, "desc": desc, "url": href, "pub": pub_s, "source": src_name, "source_url": base_u})
    return out


def _scarica_sportdigital_presse():
    out, html = [], _http_text("https://www.sportdigital.de/presse", timeout=12, impersonate=True)
    if not html:
        return out
    seen_t = set()
    for blk in BeautifulSoup(html, "html.parser").find_all(["div", "li", "article", "p"]):
        txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
        m = re.match(r"^(\d{1,2}\.\d{1,2}\.\d{4})\s*[:\-–]?\s*(.+)$", txt) if 25 <= len(txt) <= 360 else None
        if not m:
            continue
        headline = re.sub(r"\s*PDF-Download.*$", "", m.group(2).strip(), flags=re.I).strip()
        if len(headline) >= 15 and headline.lower() not in seen_t and re.search(r"sportdigital|pokal|cup|liga|rechte|fußball|coupe|türkiye|league|rugby", headline, re.I):
            seen_t.add(headline.lower())
            out.append({"title": f"Sportdigital: {headline}", "desc": "Comunicato ufficiale Sportdigital sui diritti TV acquisiti.", "url": "https://www.sportdigital.de/presse", "pub": m.group(1), "source": "Sportdigital Presse", "source_url": "https://www.sportdigital.de"})
    return out


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|lba|superlega|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "dday")):
        return "🇮🇹 Italia"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|superbike|olimpiad|olympic|milano[\s-]*cortina|sci|biathlon|tennis|atp|wta)\b", low):
        return "🏅 Motori & Olimpici"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|uefa|fifa)\b", low):
        return "🇪🇺 Europa & Coppe"
    return "📡 Media & Streaming"


def aggiorna_diritti_tv():
    print("📰 Aggiorno sezione Diritti TV...")
    guide_patterns, transl_cache = _build_guide_channel_patterns(), _load_transl_cache()
    rss_sources = [
        ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("OA Sport", "https://www.oasport.it/feed/"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("RXTVinfo", "https://rxtvinfo.com/feed/"),
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Awful Announcing", "https://awfulannouncing.com/feed"),
        ("Sportico", "https://www.sportico.com/feed/"),
        ("World Soccer Talk", "https://worldsoccertalk.com/feed/"),
        ("SportsPro", "https://www.sportspromedia.com/feed/"),
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("Digitalfernsehen.de", "https://www.digitalfernsehen.de/feed/"),
        ("Quotenmeter.de", "https://www.quotenmeter.de/rss/news.xml"),
        ("Motorsport-Total.com", "https://www.motorsport-total.com/rss_f1.xml"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("L'Équipe Médias", "https://www.lequipe.fr/rss/actu_rss_Medias.xml"),
        ("MKT Esportivo BR", "https://www.mktesportivo.com/feed/"),
    ]
    q_it = quote_plus('("diritti tv" OR "diritti sportivi" OR "in chiaro") (DAZN OR Sky OR Rai OR Mediaset OR Prime Video OR Eurosport OR Sportitalia OR "LBA TV" OR "Como TV")')
    q_en = quote_plus('("broadcast rights" OR "media rights" OR "TV rights" OR "pulls out") (DAZN OR Sky OR RTL OR ESPN OR Yahoo OR BBC OR TNT OR Formula 1)')
    q_de = quote_plus('(RTL OR Sky OR DAZN OR Sportdigital OR MagentaSport OR Dyn) (Übertragungsrechte OR TV-Rechte OR "Formel 1" OR Ausstieg)')
    q_es = quote_plus('("derechos tv" OR "derechos audiovisuales") (DAZN OR Movistar OR RTVE OR LaLiga)')
    q_fr = quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR L\'Équipe OR TF1 OR Ligue 1)')
    gn_guide = [
        ("Google News IT", f"https://news.google.com/rss/search?q={q_it}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", f"https://news.google.com/rss/search?q={q_en}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News DE", f"https://news.google.com/rss/search?q={q_de}&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ES", f"https://news.google.com/rss/search?q={q_es}&hl=es&gl=ES&ceid=ES:es"),
        ("Google News FR", f"https://news.google.com/rss/search?q={q_fr}&hl=fr&gl=FR&ceid=FR:fr"),
    ]

    raw_items = []
    ex_r = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs_r = {ex_r.submit(_http_text, url, None, 12, False): (src_name, url) for src_name, url in rss_sources + gn_guide}
    done_r, _ = concurrent.futures.wait(futs_r, timeout=35)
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

    cutoff_dt, results, seen_titles, seen_urls = NOW - timedelta(days=30), [], set(), set()
    for it in raw_items:
        title, desc, url = it["title"], it["desc"], it["url"]
        if not title or not url:
            continue
        src_lbl, src_u = it.get("source", ""), it.get("source_url", "")
        if SPAM_RIGHTS_RE.search(f"{title} {url} {src_lbl} {src_u}"):
            continue
        if it.get("_is_gn") and not (_host_matches_trusted(src_u) or any(d.split(".")[0] in src_lbl.lower() for d in TRUSTED_GN_DOMAINS)):
            continue
        if " - " in title and it.get("_is_gn"):
            p = title.rsplit(" - ", 1)
            if len(p[1]) <= 40:
                title, src_lbl = p[0].strip(), p[1].strip()
        if SPAM_RIGHTS_RE.search(src_lbl):
            continue

        desc_clean = re.sub(r"\b(?:The\s+post\s+.+?\s+appeared\s+first\s+on\s+.+|Leggi\s+l['’]?articolo\s+completo.*)$", "", desc, flags=re.I).strip()
        if desc_clean.lower().startswith(title.lower()[:40]):
            desc_clean = desc_clean[len(title):].strip(" -–—:.")
        if len(desc_clean) > 200:
            desc_clean = desc_clean[:197].rsplit(" ", 1)[0] + "..."
        dt = _parse_pubdate(it["pub"]) or NOW
        full = f"{title} {desc_clean}"
        if dt < cutoff_dt or (BAD_NEWS_RE.search(title) and not re.search(r"diritti|rights|ausstieg|sichert|bando|accordo", title, re.I)) or not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        t_norm = re.sub(r"[^a-z0-9]", "", title.lower())[:55]
        if not matched_chs or url in seen_urls or t_norm in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(t_norm)
        old_item = existing_by_url.get(url)
        titolo_it = old_item["titolo"] if (old_item and _looks_italian(old_item.get("titolo", ""))) else _translate_rights_text(title, transl_cache)
        riassunto_it = old_item.get("riassunto", "") if old_item else (_translate_rights_text(desc_clean, transl_cache) if desc_clean else "")
        results.append({
            "titolo": titolo_it,
            "titolo_orig": title if titolo_it != title else "",
            "riassunto": riassunto_it,
            "url": url,
            "fonte": src_lbl,
            "categoria": _categorizza_diritti_news(f"{titolo_it} {full}", src_lbl),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ts": int(dt.timestamp()),
            "canali": matched_chs[:5],
            "lingua": "IT" if _looks_italian(title) else "Tradotta in IT",
        })

    results.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = results[:70]
    _save_transl_cache(transl_cache)
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": NOW.strftime("%Y-%m-%d %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"📰 Salvate {len(results)} notizie Diritti TV in {OUTPUT_DIRITTI}")


BAD_OLY_TEXT_RE = re.compile(
    r"\b(?:cancelled|canceled|postponed|rescheduled|abandoned|not\s+held|no\s+race|due\s+to|snowfall|lack\s+of\s+snow|"
    r"strong\s+winds?|tbd|tba|n/a|none|event|date|winner|second|third|notes|venue|location|discipline|"
    r"val\s+gardena|beaver\s+creek|alta\s+badia|st\.?\s*moritz|cortina|chongqing|titisee)\b",
    re.I,
)


def _format_athlete_name(name_raw):
    """Normalizza sempre in 'Nome Cognome' pulito (es. 'LANGENHAN Max' o 'Langenhan, Max' -> 'Max Langenhan')."""
    s = re.sub(r"\s+", " ", (name_raw or "")).strip(" ,;-–—")
    if not s:
        return s
    if " / " in s or " & " in s:
        sep = " / " if " / " in s else " & "
        return sep.join(_format_athlete_name(p) for p in s.split(sep))
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            s = f"{parts[1]} {parts[0]}"
    toks = s.split()
    if len(toks) >= 2 and toks[0].isupper() and len(toks[0]) >= 3 and not toks[-1].isupper():
        # Formato IBU/FIS: "COGNOME Nome" (o "DE VITO Nome")
        up_cnt = 0
        for tk in toks[:-1]:
            if tk.isupper():
                up_cnt += 1
            else:
                break
        if 1 <= up_cnt < len(toks):
            surn = " ".join(toks[:up_cnt]).title()
            fname = " ".join(toks[up_cnt:])
            s = f"{fname} {surn}"
    elif s.isupper() and len(toks) >= 2:
        s = s.title()
    return re.sub(r"\s+", " ", s).strip()


def _is_valid_olympic_record(rec):
    if not isinstance(rec, dict):
        return False
    d_str = (rec.get("data") or "").strip()
    if not re.match(r"^202\d-\d{2}-\d{2}$", d_str) or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
        return False
    gara, podio = (rec.get("gara") or "").strip(), rec.get("podio") or []
    if not gara or not podio or re.search(r"\b(?:cnx|cancelled|canceled|postponed)\b", gara, re.I):
        return False
    if rec.get("disciplina") == "Scherma" and not re.search(r"\b(?:fioretto|spada|sciabola)\b", gara, re.I):
        return False
    oro = (podio[0].get("atleta") or "").strip()
    return len(oro) >= 3 and not BAD_OLY_TEXT_RE.search(oro) and oro.lower() != (rec.get("luogo") or "").strip().lower()


def _normalize_winter_event_name(ev_raw, disc):
    s = re.sub(r"\s+", " ", (ev_raw or "")).strip(" -–—:")
    if not s:
        return disc
    gen = ""
    if re.search(r"\b(?:mixed|misto|mista|team\s+mixed|mixed\s+relay|mixed\s+team)\b|\(\s*misto\s*\)", s, re.I):
        gen = "(Misto)"
    elif re.search(r"\b(?:women'?s|women|ladies|femminil[ei]|donne)\b|\(\s*d\s*\)|\(\s*w\s*\)|\(\s*f\s*\)", s, re.I):
        gen = "(Donne)"
    elif re.search(r"\b(?:men'?s|men|maschil[ei]|uomini)\b|\(\s*u\s*\)|\(\s*m\s*\)", s, re.I):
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
        else:
            s = "Singolo"
    elif disc in ("Bob", "Skeleton", "Slittino"):
        if "monobob" in low:
            s, gen = "Monobob", gen or "(Donne)"
        elif re.search(r"\b(?:four-?man|4-?man|bob\s*a\s*4)\b", low):
            s = "Bob a 4"
        elif re.search(r"\b(?:two-?man|2-?man|two-?woman|2-?woman|bob\s*a\s*2)\b", low):
            s = "Bob a 2"
        elif re.search(r"\b(?:team\s+relay|staffetta)\b", low):
            s = "Staffetta a Squadre"
        elif re.search(r"\b(?:doubles?|doppio)\b", low):
            s = "Doppio"
        elif re.search(r"\b(?:singles?|singolo)\b", low):
            s = "Singolo"
        elif disc == "Skeleton":
            s = "Skeleton"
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
            m_rel = re.search(r"(4\s*x\s*\d+(?:[.,]\d+)?\s*km)", low)
            s = f"Staffetta {m_rel.group(1).replace(' ', '')}" if m_rel else "Staffetta"
        elif "pursuit" in low or "inseguimento" in low:
            s = f"Inseguimento{km_lbl}"
        elif "mass start" in low:
            s = f"Mass Start{km_lbl}"
        elif "sprint" in low:
            s = f"Sprint{km_lbl}"
        elif "individual" in low or "individuale" in low:
            s = f"Individuale{km_lbl}"
    elif disc in ("Sci Alpino", "Snowboard", "Sci Freestyle", "Sci di Fondo"):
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
            (r"\bgiant\s+slalom\b|\bgs\b", "Slalom Gigante"),
            (r"\bdownhill\b|\bdh\b", "Discesa Libera"),
            (r"\bsuper-?g\b|\bsg\b", "Super-G"),
            (r"\bslalom\b|\bsl\b", "Slalom"),
            (r"\bteam\s+sprint\b", "Team Sprint"), (r"\bskiathlon\b", "Skiathlon"),
            (r"\bmass\s*start\b", "Mass Start"), (r"\bpursuit\b", "Inseguimento"), (r"\brelay\b", "Staffetta"),
        )
        cleaned = re.sub(r"\b(?:men'?s|men|women'?s|women|ladies|mixed)\b|\(\s*[udmfwo]\s*\)", "", s, flags=re.I).strip(" -–—:")
        for pat, rep in repl_map:
            if re.search(pat, cleaned, re.I):
                cleaned = re.sub(pat, rep, cleaned, flags=re.I)
                break
        cleaned = re.sub(r"\bfreestyle\b", "Tecnica Libera", cleaned, flags=re.I)
        cleaned = re.sub(r"\bclassic(?:al)?\b", "Tecnica Classica", cleaned, flags=re.I)
        s = re.sub(r"\s+", " ", cleaned).strip(" -–—:")
    elif disc == "Speed Skating":
        s = re.sub(r"\b(?:women'?s|women|ladies|men'?s|men|division\s*a)\b|\(\s*[udm]\s*\)", "", s, flags=re.I).strip()
        s = re.sub(r"\bteam\s+pursuit\b", "Inseguimento a Squadre", s, flags=re.I)
        s = re.sub(r"\bteam\s+sprint\b", "Team Sprint", s, flags=re.I)
        s = re.sub(r"\bmass\s+start\b", "Mass Start", s, flags=re.I)
        s = re.sub(r"(\d{3,5})\s*m\b", r"\1m", s)
    elif disc == "Nuoto":
        for pat, rep in ((r"\bfreestyle\b", "Stile Libero"), (r"\bbackstroke\b", "Dorso"), (r"\bbreaststroke\b", "Rana"), (r"\bbutterfly\b", "Farfalla"), (r"\bindividual\s+medley\b|\bim\b", "Misti"), (r"\bmedley\s+relay\b", "Staffetta Mista"), (r"\bfreestyle\s+relay\b", "Staffetta Stile Libero")):
            s = re.sub(pat, rep, s, flags=re.I)
        s = re.sub(r"(\d{2,4})\s*(?:m|metres|meters)\b", r"\1m", s, flags=re.I)
    elif disc == "Tiro a Segno":
        for pat, rep in ((r"\b10\s*m\s+air\s+rifle\b", "Carabina 10m"), (r"\b10\s*m\s+air\s+pistol\b", "Pistola 10m"), (r"\b25\s*m\s+rapid\s+fire\b", "Pistola 25m"), (r"\b50\s*m\s+rifle\b", "Carabina 50m"), (r"\btrap\b", "Fossa Olimpica (Trap)"), (r"\bskeet\b", "Skeet")):
            s = re.sub(pat, rep, s, flags=re.I)

    s = re.sub(r"\(\s*[UDM]\s*\)|\b(?:men'?s|women'?s|ladies)\b", "", s, flags=re.I).strip()
    s = re.sub(r"\s+", " ", s).strip(" -–—:")
    if gen and gen.lower() not in s.lower():
        return f"{s} {gen}".strip()
    return s

def _parse_biathlon_ibu():
    out = []
    if biathlonresults is None:
        return out
    ibu_seas = f"{SEAS_START_YR % 100:02d}{SEAS_END_YR % 100:02d}"
    try:
        for ev in (biathlonresults.events(ibu_seas, level=1) or []):
            ev_id, ev_end, ev_start = ev.get("EventId"), str(ev.get("EndDate") or "")[:10], str(ev.get("StartDate") or "")[:10]
            luogo = (ev.get("ShortDescription") or ev.get("Description") or "").strip()
            if not ev_id or (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > TODAY_STR):
                continue
            for comp in (biathlonresults.competitions(ev_id) or []):
                race_id, st_str = comp.get("RaceId"), str(comp.get("StartTime") or "")[:10]
                if not race_id or not st_str or st_str < OLIMPICI_START_DATE or st_str > TODAY_STR:
                    continue
                res_d = biathlonresults.results(race_id) or {}
                podio_raw = []
                for r_item in (res_d.get("Results") or []):
                    rk_s = str(r_item.get("Rank") or r_item.get("ResultOrder") or "").strip().rstrip(".")
                    if rk_s.isdigit() and 1 <= int(rk_s) <= 3:
                        rk = int(rk_s)
                        nm = _format_athlete_name((r_item.get("Name") or r_item.get("ShortName") or "").strip())
                        nat = (r_item.get("Nat") or "").strip().upper()
                        tm = (r_item.get("TotalTime") or "").strip() if rk == 1 else (r_item.get("Behind") or r_item.get("TotalTime") or "").strip()
                        if nm:
                            podio_raw.append((rk, nm, nat, tm))
                podio_raw.sort(key=lambda x: x[0])
                if len(podio_raw) >= 3:
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    podio = [{"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False} for rk, nm, nat, tm in podio_raw[:3]]
                    raw_g = (comp.get("ShortDescription") or comp.get("Description") or "").strip()
                    rec = {
                        "id": f"ibu_{race_id}", "data": st_str, "disciplina": "Biathlon", "competizione": "Coppa del Mondo",
                        "gara": _normalize_winter_event_name(raw_g, "Biathlon"), "luogo": luogo,
                        "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio, "fonte": "IBU",
                    }
                    if _is_valid_olympic_record(rec):
                        out.append(rec)
    except Exception as e:
        print(f"⚠️ Errore IBU Biathlon: {e}")
    return out


def _parse_fis_results():
    """Risultati ufficiali FIS per tutti e 6 i settori (AL, CC, JP, NK, SB, FS — inclusi Halfpipe, Moguls, Ski Cross, Snowboard Cross)."""
    out = []
    sectors = [("AL", "Sci Alpino"), ("CC", "Sci di Fondo"), ("JP", "Salto con gli Sci"), ("NK", "Combinata Nordica"), ("SB", "Snowboard"), ("FS", "Sci Freestyle")]
    months_fis = [f"{NOW.month:02d}-{NOW.year}"]
    if NOW.day <= 12:
        prev_d = NOW.replace(day=1) - timedelta(days=1)
        if prev_d.strftime("%Y-%m") >= OLIMPICI_START_DATE[:7]:
            months_fis.append(f"{prev_d.month:02d}-{prev_d.year}")

    def fetch_sector_events(sec_disc):
        sec, disc = sec_disc
        ev_urls, seen_ev = [], set()
        for m_fis in months_fis:
            cal_html = _http_text(f"https://www.fis-ski.com/DB/general/calendar-results.html?sectorcode={sec}&seasoncode={SEAS_END_YR}&categorycode=WC&seasonmonth={m_fis}", timeout=12, impersonate=True)
            if not cal_html:
                continue
            for a in BeautifulSoup(cal_html, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.fis-ski.com/", a["href"])
                if "event-details.html" in h and h not in seen_ev:
                    seen_ev.add(h)
                    ev_urls.append((h, disc, sec))
        return ev_urls[:4]

    race_urls = []
    ex_s = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done_s, _ = concurrent.futures.wait([ex_s.submit(fetch_sector_events, sd) for sd in sectors], timeout=24)
    for fut in done_s:
        try:
            race_urls.extend(fut.result())
        except Exception:
            pass
    ex_s.shutdown(wait=False, cancel_futures=True)

    indiv_races, seen_r = [], set()
    for ev_u, disc, _ in race_urls:
        ev_html = _http_text(ev_u, timeout=10, impersonate=True)
        if not ev_html:
            continue
        sp = BeautifulSoup(ev_html, "html.parser")
        h1 = sp.find("h1")
        luogo = re.sub(r"\s*\([^)]*\)\s*", "", h1.get_text(" ", strip=True) if h1 else "").strip()
        for a in sp.find_all("a", href=True):
            h = urljoin("https://www.fis-ski.com/", a["href"])
            if "results.html" in h and "raceid=" in h and h not in seen_r:
                m_rid = re.search(r"raceid=(\d+)", h)
                if m_rid:
                    seen_r.add(h)
                    indiv_races.append((h, m_rid.group(1), disc, luogo))

    def fetch_fis_race(item):
        r_u, rid, disc, luogo = item
        r_html = _http_text(r_u, timeout=11, impersonate=True)
        if not r_html:
            return None
        sp = BeautifulSoup(r_html, "html.parser")
        d_str = _parse_wiki_date(sp.get_text(" ", strip=True)[:800])
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
            return None
        ev_hdr = sp.find(class_=re.compile(r"event-header__kind|heading", re.I))
        gara_raw = ev_hdr.get_text(" ", strip=True) if ev_hdr else disc
        podio = []
        for row in sp.select("#events-info-results .table-row, .table__body .table-row, tr"):
            cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in row.find_all(["div", "td"], recursive=False)]
            if not cols or len(cols) < 3:
                cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in row.find_all(["span", "div", "td"]) if c.get_text(strip=True)]
            if not cols or not cols[0].rstrip(".").isdigit():
                continue
            rk = int(cols[0].rstrip("."))
            if not (1 <= rk <= 3):
                continue
            m_noc = re.search(r"\b([A-Z]{3})\b", " ".join(cols))
            nat = m_noc.group(1) if m_noc else ""
            tm = next((c for c in reversed(cols) if re.match(r"^(?:[+-]?\d{1,2}:)?\d{1,3}[.,]\d{1,2}$", c)), "")
            atleta = next((c for c in cols[1:] if len(c) >= 4 and not c.isdigit() and c != nat and c != tm and not re.match(r"^\d{4}$", c)), "")
            if atleta:
                meds = {1: "oro", 2: "argento", 3: "bronzo"}
                podio.append({"medaglia": meds[rk], "atleta": _format_athlete_name(atleta), "naz": nat, "tempo": tm, "wr": False})
            if len(podio) >= 3:
                break
        if len(podio) < 2:
            return None
        rec = {
            "id": f"fis_{rid}", "data": d_str, "disciplina": disc, "competizione": "Coppa del Mondo",
            "gara": _normalize_winter_event_name(gara_raw, disc), "luogo": luogo,
            "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio[:3], "fonte": "FIS",
        }
        return rec if _is_valid_olympic_record(rec) else None

    if indiv_races:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
        done, _ = concurrent.futures.wait([ex.submit(fetch_fis_race, item) for item in indiv_races[:40]], timeout=32)
        for fut in done:
            try:
                res = fut.result()
                if res:
                    out.append(res)
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
    return out


def _parse_isu_speed_api():
    out = []
    ev_txt = _http_text(f"https://api.isuresults.eu/events/?season={SEAS_END_YR}", headers={"Accept": "application/json"}, timeout=12, impersonate=False)
    if not ev_txt or not ev_txt.strip().startswith(("[", "{")):
        return out
    try:
        evs = json.loads(ev_txt)
        ev_list = evs if isinstance(evs, list) else (evs.get("results") or [])
        for ev in ev_list:
            ev_end, ev_start = str(ev.get("end") or "")[:10], str(ev.get("start") or "")[:10]
            if (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > TODAY_STR):
                continue
            ev_id, luogo = ev.get("id") or ev.get("slug"), (ev.get("city") or ev.get("place") or "").strip()
            comp_txt = _http_text(f"https://api.isuresults.eu/events/{ev_id}/competitions/", headers={"Accept": "application/json"}, timeout=10, impersonate=False)
            if not comp_txt or not comp_txt.strip().startswith(("[", "{")):
                continue
            comps = json.loads(comp_txt)
            for c in (comps if isinstance(comps, list) else (comps.get("results") or [])):
                c_date, c_id = str(c.get("start") or c.get("date") or "")[:10], c.get("id")
                c_name = (c.get("name") or c.get("title") or "Speed Skating").strip()
                c_div = str(c.get("division") or "").strip().upper()
                if c_div == "B" or "division b" in c_name.lower() or "div. b" in c_name.lower():
                    continue
                if not c_date or c_date < OLIMPICI_START_DATE or c_date > TODAY_STR or not c_id:
                    continue
                res_txt = _http_text(f"https://api.isuresults.eu/events/{ev_id}/competitions/{c_id}/results/", headers={"Accept": "application/json"}, timeout=10, impersonate=False)
                if not res_txt or not res_txt.strip().startswith(("[", "{")):
                    continue
                rows = json.loads(res_txt)
                podio = []
                for rw in (rows if isinstance(rows, list) else (rows.get("results") or []))[:5]:
                    rk = rw.get("rank")
                    if rk in (1, 2, 3):
                        sk = rw.get("skater") or {}
                        nm = _format_athlete_name(f"{sk.get('firstName', '')} {sk.get('lastName', '')}".strip() or (rw.get("name") or ""))
                        nat = (sk.get("country") or rw.get("country") or "").upper()
                        tm, wr = str(rw.get("time") or "").strip(), "WR" in str(rw.get("records") or "")
                        meds = {1: "oro", 2: "argento", 3: "bronzo"}
                        if nm:
                            podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": wr})
                if len(podio) >= 3:
                    rec = {
                        "id": f"isu_{ev_id}_{c_id}", "data": c_date, "disciplina": "Speed Skating", "competizione": "Coppa del Mondo",
                        "gara": _normalize_winter_event_name(c_name, "Speed Skating"), "luogo": luogo,
                        "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": any(p["wr"] for p in podio), "podio": podio[:3], "fonte": "ISU",
                    }
                    if _is_valid_olympic_record(rec):
                        out.append(rec)
    except Exception:
        pass
    return out


def _parse_fil_luge():
    """Slittino ufficiale da fil-luge.org (con tempi reali e località)."""
    out, seen_u = [], set()
    html = _http_text("https://www.fil-luge.org/en/overall-results", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    cand_links = []
    for a in sp.find_all("a", href=True):
        h = urljoin("https://www.fil-luge.org/", a["href"])
        txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if ("world-cup" in h.lower() or "eberspaecher" in h.lower()) and str(SEAS_END_YR) in f"{h} {txt}" and h not in seen_u:
            seen_u.add(h)
            cand_links.append((h, txt))
    for ev_u, ev_txt in cand_links[:5]:
        eh = _http_text(ev_u, timeout=11, impersonate=True)
        if not eh:
            continue
        sep = BeautifulSoup(eh, "html.parser")
        d_str = _parse_wiki_date(sep.get_text(" ", strip=True)[:1000])
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
            continue
        luogo = re.sub(r"\s*\([^)]*\).*", "", ev_txt.split("-", 1)[-1]).strip()
        cur_disc = "Singolo"
        for tr in sep.find_all("tr"):
            txt_r = re.sub(r"\s+", " ", tr.get_text(" | ", strip=True)).strip()
            if re.search(r"\b(?:men|women|doubles|relay|singles)\b", txt_r.lower()) and len(txt_r) < 60 and "|" not in txt_r:
                cur_disc = txt_r
                continue
            cols = [c.strip() for c in txt_r.split("|") if c.strip()]
            if len(cols) >= 3 and cols[0].rstrip(".") in ("1", "2", "3"):
                rk = int(cols[0].rstrip("."))
                m_noc = re.search(r"\b([A-Z]{3})\b", txt_r)
                nat = m_noc.group(1) if m_noc else ""
                tm = next((c for c in reversed(cols) if re.match(r"^(?:[+-]?\d{1,2}:)?\d{1,2}\.\d{2,3}$", c)), "")
                nm = _format_athlete_name(next((c for c in cols[1:] if len(c) >= 4 and c != nat and c != tm and not c.isdigit()), ""))
                if nm:
                    gid = re.sub(r"[^a-z0-9]+", "_", f"fil_{d_str}_{cur_disc}".lower()).strip("_")
                    rec = next((x for x in out if x["id"] == gid), None)
                    if not rec:
                        rec = {"id": gid, "data": d_str, "disciplina": "Slittino", "competizione": "Coppa del Mondo", "gara": _normalize_winter_event_name(cur_disc, "Slittino"), "luogo": luogo, "has_ita": False, "has_wr": False, "podio": [], "fonte": "FIL"}
                        out.append(rec)
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    if not any(p["medaglia"] == meds[rk] for p in rec["podio"]):
                        rec["podio"].append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False})
                        if nat == "ITA":
                            rec["has_ita"] = True
    return [r for r in out if _is_valid_olympic_record(r)]


def _parse_ibsf_bobsleigh_skeleton():
    """Bob & Skeleton ufficiale da ibsf.org."""
    out = []
    html = _http_text("https://www.ibsf.org/en/races-and-results", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    for card in sp.find_all(["div", "article", "tr"]):
        txt = re.sub(r"\s+", " ", card.get_text(" | ", strip=True)).strip()
        if not (35 <= len(txt) <= 400) or not re.search(r"\b(?:monobob|bobsleigh|skeleton|2-man|4-man|2-woman)\b", txt.lower()):
            continue
        d_str = _parse_wiki_date(txt)
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
            continue
        disc = "Skeleton" if "skeleton" in txt.lower() else "Bob"
        m_loc = re.search(r"\b(Innsbruck|Altenberg|Winterberg|Cortina|St\.?\s*Moritz|Sigulda|Lake\s+Placid|Lillehammer|La\s+Plagne|Igls|Whistler|Yanqing)\b", txt, re.I)
        luogo = m_loc.group(1) if m_loc else ""
        podio = []
        for idx, m_p in enumerate(re.finditer(r"(?:1\.|2\.|3\.|1st|2nd|3rd)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s/-]{3,35}?)\s*\(([A-Z]{3})\)(?:\s*([+-]?\d{1,2}:\d{2}\.\d{2}|[+-]\d\.\d{2}))?", txt)):
            if idx >= 3:
                break
            meds = ["oro", "argento", "bronzo"]
            podio.append({"medaglia": meds[idx], "atleta": _format_athlete_name(m_p.group(1)), "naz": m_p.group(2).upper(), "tempo": (m_p.group(3) or "").strip(), "wr": False})
        if podio:
            rec = {"id": re.sub(r"[^a-z0-9]+", "_", f"ibsf_{disc}_{d_str}_{luogo}".lower()).strip("_"), "data": d_str, "disciplina": disc, "competizione": "Coppa del Mondo", "gara": _normalize_winter_event_name(txt[:80], disc), "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio, "fonte": "IBSF"}
            if _is_valid_olympic_record(rec):
                out.append(rec)
    return out


def _parse_fie_scherma():
    """Scherma ufficiale da fie.org (arma, formula, genere e città esatti)."""
    out = []
    html = _http_text("https://fie.org/competitions", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    for blk in sp.find_all(["div", "tr", "article"]):
        txt = re.sub(r"\s+", " ", blk.get_text(" | ", strip=True)).strip()
        if not (25 <= len(txt) <= 350) or not re.search(r"\b(?:foil|epee|épée|sabre|saber)\b", txt.lower()):
            continue
        d_str = _parse_wiki_date(txt)
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
            continue
        m_loc = re.search(r"\b(Takamatsu|Tashkent|Orl[ée]ans|Shanghai|Burgos|Vancouver|Fukuoka|Doha|Cairo|Paris|Turin|Torino|Bonn|Budapest|Berne|Berna|Heidenheim|Nanjing|Seoul|Plovdiv)\b", txt, re.I)
        luogo = m_loc.group(1) if m_loc else ""
        podio = []
        for idx, m_p in enumerate(re.finditer(r"(?:1\.|2\.|3\.|1st|2nd|3rd|Gold|Silver|Bronze)\s*[:\-]?\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s-]{3,32}?)\s*\(([A-Z]{3})\)", txt)):
            if idx >= 3:
                break
            meds = ["oro", "argento", "bronzo"]
            podio.append({"medaglia": meds[idx], "atleta": _format_athlete_name(m_p.group(1)), "naz": m_p.group(2).upper(), "tempo": "", "wr": False})
        if podio:
            rec = {"id": re.sub(r"[^a-z0-9]+", "_", f"fie_{d_str}_{luogo}_{txt[:20]}".lower()).strip("_"), "data": d_str, "disciplina": "Scherma", "competizione": "Grand Prix" if "grand prix" in txt.lower() else "Coppa del Mondo", "gara": _normalize_winter_event_name(txt[:90], "Scherma"), "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio, "fonte": "FIE"}
            if _is_valid_olympic_record(rec):
                out.append(rec)
    return out


def _clean_wiki_text(el):
    if el is None:
        return ""
    for sup in el.find_all(["sup", "span"], class_=re.compile(r"reference|sortkey|mw-editsection", re.I)):
        sup.decompose()
    for sup in el.find_all("sup"):
        sup.decompose()
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]+\]", "", el.get_text(" ", strip=True))).strip()


def _extract_athlete_and_noc(cell_el, cell_txt):
    txt = re.sub(r"\s*\(\s*[A-Z]{3}\s*\)\s*", " ", cell_txt or "").strip(" ,;-–—")
    naz = ""
    if cell_el is not None:
        for el in cell_el.find_all(["span", "a", "img"]):
            val = (el.get("alt") if el.name == "img" else el.get_text(" ", strip=True) or "").strip()
            if re.match(r"^[A-Z]{3}$", val):
                naz = val
                break
    if not naz:
        m = re.search(r"\b([A-Z]{3})\b", cell_txt or "")
        if m:
            naz = m.group(1)
            txt = re.sub(rf"\b{naz}\b", "", txt).strip(" ()-,")
    is_wr = bool(re.search(r"\bWR\b", cell_txt or ""))
    m_tm = re.search(r"(\d{1,2}[:.]\d{2}(?:[:.]\d{1,3})?|\d{2}\.\d{2})\s*(?:WR|OR|CR)?$", txt)
    tm_val = m_tm.group(1) if m_tm else ""
    txt = re.sub(r"\s+\d{1,2}[:.]\d{2}(?:[:.]\d+)?(?:\s*(?:WR|OR|CR))?$", "", re.sub(r"^(?:1\.|2\.|3\.|1st|2nd|3rd)\s+", "", txt)).strip()
    txt = _format_athlete_name(txt)
    return ("", "", "", False) if len(txt) < 2 or BAD_OLY_TEXT_RE.search(txt) else (txt, naz, tm_val, is_wr)


def _parse_wiki_date(txt):
    s = re.sub(r"\s+", " ", (txt or "")).strip()
    m_iso = re.search(r"\b(202[5-9])-(\d{2})-(\d{2})\b", s)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    m1 = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)(?:\s+(202\d))?\b", s, re.I)
    m2 = None if m1 else re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(202\d))?\b", s, re.I)
    m = m1 or m2
    if not m:
        return None
    d_num = int(m.group(1) if m1 else m.group(2))
    m_num = MONTHS_EN_IT.get((m.group(2) if m1 else m.group(1)).lower())
    yr = int(m.group(3)) if m.group(3) else (SEAS_START_YR if (m_num or 12) >= 10 else SEAS_END_YR)
    try:
        return datetime(yr, m_num, d_num).strftime("%Y-%m-%d")
    except Exception:
        return None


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
            cs, rs, item = int(cell.get("colspan", 1) or 1), int(cell.get("rowspan", 1) or 1), (_clean_wiki_text(cell), cell)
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


def _parse_wiki_season_races(url, disc, comp="Coppa del Mondo"):
    out, html = [], _http_text(url, headers=WIKI_OLY_HEADERS, timeout=16, impersonate=False)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    page_low = sp.find("h1").get_text(" ", strip=True).lower() if sp.find("h1") else ""
    gen_hint = "(Donne)" if "women" in page_low else ("(Uomini)" if "men" in page_low else "")
    infob = sp.find("table", class_=re.compile(r"infobox", re.I))
    ib_txt = _clean_wiki_text(infob) if infob else ""
    fallback_date = _parse_wiki_date(ib_txt) or ""
    m_loc_ib = re.search(r"(?:Host city|Venue|Location)\s+([A-Za-zÀ-ÿ\s,'-]{3,35})", ib_txt, re.I)
    fallback_loc = m_loc_ib.group(1).split(",")[0].strip() if m_loc_ib else ""

    cur_heading = ""
    for el in sp.find_all(["h2", "h3", "h4", "table"]):
        if el.name in ("h2", "h3", "h4"):
            cur_heading = _clean_wiki_text(el)
            continue
        if "wikitable" not in " ".join(el.get("class") or []):
            continue
        grid = _expand_wiki_table(el)
        if len(grid) < 2:
            continue
        hdr = [c[0].lower() for c in grid[0]]
        idx_date = next((i for i, h in enumerate(hdr) if "date" in h), -1)
        idx_venue = next((i for i, h in enumerate(hdr) if any(k in h for k in ("venue", "location", "site", "place", "city"))), -1)
        idx_ev = next((i for i, h in enumerate(hdr) if any(k in h for k in ("event", "discipline", "race", "distance", "weapon"))), -1)
        idx_1 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("winner", "1st", "gold"))), -1)
        idx_2 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("second", "2nd", "silver"))), -1)
        idx_3 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("third", "3rd", "bronze"))), -1)
        if idx_1 == -1 or (idx_date == -1 and not (fallback_date and OLIMPICI_START_DATE <= fallback_date <= TODAY_STR)):
            continue
        for row in grid[1:]:
            if idx_1 >= len(row):
                continue
            d_str = _parse_wiki_date(row[idx_date][0]) if (0 <= idx_date < len(row)) else fallback_date
            if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR or re.search(r"\b(?:cancelled|canceled|postponed|cnx)\b", " ".join(c[0].lower() for c in row)):
                continue
            luogo = re.sub(r"\(\s+", "(", row[idx_venue][0] if 0 <= idx_venue < len(row) else fallback_loc).strip()
            raw_ev = f"{cur_heading} {row[idx_ev][0]}".strip() if (0 <= idx_ev < len(row) and cur_heading and not any(k in row[idx_ev][0].lower() for k in ("foil", "epee", "épée", "sabre", "halfpipe", "moguls", "cross"))) else (row[idx_ev][0] if 0 <= idx_ev < len(row) else (cur_heading or disc))
            if gen_hint and not re.search(r"\b(?:men|women|ladies|mixed)\b", raw_ev, re.I):
                raw_ev = f"{raw_ev} {gen_hint}".strip()
            ev_name = _normalize_winter_event_name(raw_ev, disc)
            p1, n1, tm1, wr1 = _extract_athlete_and_noc(row[idx_1][1], row[idx_1][0])
            if not p1:
                continue
            p2, n2, tm2, wr2 = _extract_athlete_and_noc(row[idx_2][1], row[idx_2][0]) if 0 <= idx_2 < len(row) else ("", "", "", False)
            p3, n3, tm3, wr3 = _extract_athlete_and_noc(row[idx_3][1], row[idx_3][0]) if 0 <= idx_3 < len(row) else ("", "", "", False)
            podio = (
                [{"medaglia": "oro", "atleta": p1, "naz": n1, "tempo": tm1, "wr": wr1}]
                + ([{"medaglia": "argento", "atleta": p2, "naz": n2, "tempo": tm2, "wr": wr2}] if p2 else [])
                + ([{"medaglia": "bronzo", "atleta": p3, "naz": n3, "tempo": tm3, "wr": wr3}] if p3 else [])
            )
            rec = {
                "id": re.sub(r"[^a-z0-9]+", "_", f"{disc}_{d_str}_{luogo}_{ev_name}_{p1}".lower()).strip("_"),
                "data": d_str, "disciplina": disc, "competizione": comp, "gara": ev_name, "luogo": luogo,
                "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": any(p["wr"] for p in podio), "podio": podio, "fonte": "Wikipedia",
            }
            if _is_valid_olympic_record(rec):
                out.append(rec)
    return out


def _map_coni_discipline(raw_tag, txt):
    low = f"{raw_tag} {txt[:120]}".lower()
    mapping = (
        (r"freestyle|skicross|ski cross|halfpipe|moguls", "Sci Freestyle"), (r"snowboard", "Snowboard"),
        (r"sci\s*alpino|slalom|discesa|super-?g|gigante", "Sci Alpino"), (r"sci\s*di\s*fondo|fondo", "Sci di Fondo"),
        (r"salto(?:\s+con\s+gli\s+sci)?", "Salto con gli Sci"), (r"combinata\s+nordica", "Combinata Nordica"),
        (r"biathlon", "Biathlon"), (r"slittino", "Slittino"), (r"skeleton", "Skeleton"), (r"\bbob\b|monobob", "Bob"),
        (r"short\s*track", "Short Track"), (r"speed\s*skating|pista\s+lunga|pattinaggio\s+di\s+velocit", "Speed Skating"),
        (r"pattinaggio(?:\s+di\s+figura|\s+artistico)?", "Pattinaggio Artistico"),
        (r"scherma|fioretto|spada|sciabola", "Scherma"), (r"tiro\s+a\s+segno|tiro\s+a\s+volo|carabina|pistola", "Tiro a Segno"),
        (r"nuoto|tuffi", "Nuoto"), (r"atletica|corsa\s+campestre|cross", "Atletica"),
        (r"curling", "Curling"), (r"judo|lotta|karate|taekwondo", "Arti Marziali"), (r"ciclocross|ciclismo", "Ciclismo"),
    )
    for pat, label in mapping:
        if re.search(pat, low):
            return label
    return raw_tag.strip() or "Sport Olimpici"


def _parse_coni_archivio():
    notes, extra_recs = [], []
    html = _http_text("https://www.coni.it/it/archivio-dal-mondo-sportivo.html", timeout=14, impersonate=True)
    if not html:
        return notes, extra_recs
    sp, seen_coni = BeautifulSoup(html, "html.parser"), set()
    for card in sp.find_all(["article", "li", "div"]):
        txt = re.sub(r"\s+", " ", card.get_text(" | ", strip=True)).strip()
        if not (40 <= len(txt) <= 950) or txt.count("|") > 14:
            continue
        m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)\b", txt.lower())
        if not m_d:
            continue
        d_str = f"{m_d.group(3)}-{MONTHS_EN_IT[m_d.group(2)]:02d}-{int(m_d.group(1)):02d}"
        if d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
            continue
        parts = [p.strip() for p in txt.split("|") if p.strip() and not re.search(r"^\d{1,2}\s+\w+\s+202\d$", p.strip(), re.I)]
        if len(parts) < 2:
            continue
        raw_tag = parts[0] if len(parts[0]) <= 32 else ""
        body = " ".join(parts[1:] if raw_tag else parts)
        if len(body) < 25 or body[:60] in seen_coni:
            continue
        seen_coni.add(body[:60])
        disc = _map_coni_discipline(raw_tag, body)
        notes.append({"data": d_str, "disciplina": disc, "nota": body[:320]})
        if re.search(r"\b(?:oro|argento|bronzo|1[°º]|2[°º]|3[°º]|vince|second[oa]|terz[oa])\b", body.lower()):
            m_loc = re.search(r"\b(?:a|in|di)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'-]{2,22})\b", body)
            luogo = m_loc.group(1) if (m_loc and not re.search(r"Coppa|Mondo|Europa|Italia|Finale", m_loc.group(1), re.I)) else ""
            gara_lbl = _normalize_winter_event_name(body[:120], disc)
            if disc == "Scherma" and re.search(r"fioretto|spada|sciabola", body.lower()):
                wp = "Fioretto" if "fioretto" in body.lower() else ("Spada" if "spada" in body.lower() else "Sciabola")
                gen_s = "(Donne)" if re.search(r"femminil|donne|errigo|volpi|palumbo|favaretto", body.lower()) else ("(Uomini)" if re.search(r"maschil|uomini|macchi|marini|foconi|bianchi", body.lower()) else "")
                gara_lbl = f"{wp} {'a Squadre' if 'squadr' in body.lower() else 'Individuale'} {gen_s}".strip()
            podio = []
            for m_med in re.finditer(r"([A-ZÀ-ÖØ-Þ][a-zà-ÿ'-]+(?:\s+[A-ZÀ-ÖØ-Þ][a-zà-ÿ'-]+){1,2}|[A-ZÀ-ÖØ-Þ][a-zà-ÿ'-]+/[A-ZÀ-ÖØ-Þ][a-zà-ÿ'-]+)\s*\(?(?:è\s+)?(oro|argento|bronzo|1[°ºa]|2[°ºa]|3[°ºa])", body, re.I):
                nm, pos_s = _format_athlete_name(m_med.group(1).strip()), m_med.group(2).lower()
                med = "oro" if ("oro" in pos_s or pos_s.startswith("1")) else ("argento" if ("argento" in pos_s or pos_s.startswith("2")) else "bronzo")
                if not BAD_OLY_TEXT_RE.search(nm) and not any(p["medaglia"] == med for p in podio):
                    podio.append({"medaglia": med, "atleta": nm, "naz": "ITA", "tempo": "", "wr": False})
            if podio:
                order = {"oro": 0, "argento": 1, "bronzo": 2}
                podio.sort(key=lambda x: order[x["medaglia"]])
                rec = {"id": re.sub(r"[^a-z0-9]+", "_", f"coni_{disc}_{d_str}_{gara_lbl}".lower()).strip("_"), "data": d_str, "disciplina": disc, "competizione": "Coppa del Mondo" if "coppa del mondo" in body.lower() else "Risultati Olimpici", "gara": gara_lbl, "luogo": luogo, "has_ita": True, "has_wr": False, "podio": podio, "italiani_nota": body[:280], "fonte": "CONI"}
                if _is_valid_olympic_record(rec):
                    extra_recs.append(rec)
    return notes, extra_recs


def _parse_oasport_olimpici_notes():
    """Raccoglie brevi commenti/note italiane dalle gare recenti di OA Sport."""
    notes = []
    for f_url in ("https://www.oasport.it/category/sport-invernali/feed/", "https://www.oasport.it/category/scherma/feed/"):
        xml_txt = _http_text(f_url, timeout=12, impersonate=True)
        for it in _extract_rss_items(xml_txt)[:15]:
            dt = _parse_pubdate(it["pub"])
            if not dt:
                continue
            d_str = dt.strftime("%Y-%m-%d")
            if d_str < OLIMPICI_START_DATE or d_str > TODAY_STR:
                continue
            tit, desc = it["title"], it["desc"]
            low = f"{tit} {desc}".lower()
            if re.search(r"\b(?:orari|dove\s+vedere|sport\s+in\s+tv|programma|convocati|start\s+list)\b", low):
                continue
            if re.search(r"\b(?:vince|trionfa|oro|argento|bronzo|podio|classifica)\b", low):
                disc = _map_coni_discipline("", low)
                if disc != "Sport Olimpici":
                    notes.append({"data": d_str, "disciplina": disc, "nota": f"{tit}. {desc}"[:300]})
    return notes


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
    elif p1.get("naz") == "ITA":
        parts.append("Trionfo azzurro in questa prova!")
    elif rec.get("has_ita"):
        parts.append("Italia presente sul podio!")
    return " ".join(parts)


def aggiorna_sport_olimpici():
    print(f"🏅 Aggiorno sezione Sport Olimpici (dal {OLIMPICI_START_DATE})...")
    w_tag = f"{SEAS_START_YR}%E2%80%93{SEAS_END_YR % 100:02d}"
    wiki_sources = [
        ("Sci Alpino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Alpine_Ski_World_Cup"),
        ("Sci di Fondo", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Cross-Country_World_Cup"),
        ("Salto con gli Sci", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Ski_Jumping_World_Cup"),
        ("Combinata Nordica", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Nordic_Combined_World_Cup"),
        ("Snowboard", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Snowboard_World_Cup"),
        ("Sci Freestyle", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Freestyle_Ski_World_Cup"),
        ("Biathlon", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Biathlon_World_Cup"),
        ("Speed Skating", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Speed_Skating_World_Cup"),
        ("Short Track", "World Tour", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Short_Track_World_Tour"),
        ("Pattinaggio Artistico", "Grand Prix (Finali)", f"https://en.wikipedia.org/wiki/{w_tag}_Grand_Prix_of_Figure_Skating_Final"),
        ("Bob", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Bobsleigh_World_Cup"),
        ("Skeleton", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Skeleton_World_Cup"),
        ("Slittino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Luge_World_Cup"),
        ("Scherma", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Fencing_World_Cup"),
        ("Curling", "Europei", f"https://en.wikipedia.org/wiki/{NOW.year}_European_Curling_Championships"),
        ("Nuoto", "Mondiali Vasca Corta", f"https://en.wikipedia.org/wiki/{NOW.year}_World_Swimming_Championships_(25_m)"),
        ("Atletica", "Europei di Cross", f"https://en.wikipedia.org/wiki/{NOW.year}_European_Cross_Country_Championships"),
        ("Ciclismo", "Coppa del Mondo Ciclocross", f"https://en.wikipedia.org/wiki/{w_tag}_UCI_Cyclo-cross_World_Cup"),
        ("Tiro a Segno", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{NOW.year}_ISSF_World_Cup"),
    ]
    storico = {}
    if os.path.exists(OLIMPICI_STORICO_FILE):
        try:
            with open(OLIMPICI_STORICO_FILE, "r", encoding="utf-8") as f:
                raw_st = json.load(f)
                if isinstance(raw_st, dict):
                    storico = {k: rec for k, rec in raw_st.items() if _is_valid_olympic_record(rec)}
        except Exception:
            pass

    nuove = _parse_biathlon_ibu() + _parse_fis_results() + _parse_isu_speed_api() + _parse_fil_luge() + _parse_ibsf_bobsleigh_skeleton() + _parse_fie_scherma()
    for disc, comp, w_url in wiki_sources:
        nuove.extend(_parse_wiki_season_races(w_url, disc, comp))

    coni_notes, coni_recs = _parse_coni_archivio()
    oa_notes = _parse_oasport_olimpici_notes()
    all_notes = coni_notes + oa_notes

    for rec in list(storico.values()) + nuove:
        rec["gara"] = _normalize_winter_event_name(rec.get("gara", ""), rec.get("disciplina", ""))
        for p in (rec.get("podio") or []):
            p["atleta"] = _format_athlete_name(p.get("atleta", ""))

    by_sig = {}
    for rec in list(storico.values()) + nuove + coni_recs:
        if not _is_valid_olympic_record(rec):
            continue
        sig = (rec["data"], rec["disciplina"], re.sub(r"[^a-z0-9]", "", rec["gara"].lower()))
        has_time = any(p.get("tempo") for p in rec["podio"])
        if sig not in by_sig:
            by_sig[sig] = rec
        else:
            ex = by_sig[sig]
            ex_time = any(p.get("tempo") for p in ex["podio"])
            if (len(rec["podio"]) >= 3 and len(ex["podio"]) < 3) or (has_time and not ex_time) or (has_time == ex_time and len(rec["podio"]) > len(ex["podio"])):
                if ex.get("italiani_nota") and not rec.get("italiani_nota"):
                    rec["italiani_nota"] = ex["italiani_nota"]
                by_sig[sig] = rec
            elif rec.get("italiani_nota") and not ex.get("italiani_nota"):
                ex["italiani_nota"] = rec["italiani_nota"]
                if rec.get("has_ita"):
                    ex["has_ita"] = True

    for r in by_sig.values():
        if not r.get("italiani_nota"):
            for cn in all_notes:
                if cn["data"] == r["data"] and cn["disciplina"] == r["disciplina"]:
                    r["italiani_nota"] = cn["nota"]
                    if "itali" in cn["nota"].lower() or "azzurr" in cn["nota"].lower():
                        r["has_ita"] = True
                    break
        r["commento"] = _build_race_comment(r)

    clean_storico = {r["id"]: r for r in by_sig.values()}
    with open(OLIMPICI_STORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(clean_storico, f, ensure_ascii=False, indent=2)

    all_races = sorted(clean_storico.values(), key=lambda x: (x["data"], x["disciplina"], x["gara"]), reverse=True)
    wins = {}
    for r in all_races:
        disc = r["disciplina"]
        for p in (r.get("podio") or []):
            med, naz = p.get("medaglia", ""), p.get("naz", "")
            for nm in [x.strip() for x in p.get("atleta", "").split(" / ") if x.strip()]:
                if not nm or BAD_OLY_TEXT_RE.search(nm):
                    continue
                row = wins.setdefault((nm.lower(), disc), {"atleta": nm, "naz": naz, "disciplina": disc, "vittorie": 0, "argenti": 0, "bronzi": 0, "podi": 0, "wr": 0})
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
        "aggiornato": NOW.strftime("%d/%m/%Y %H:%M"),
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
