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
from dati_tv import http_get

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")

OUTPUT_DIRITTI = "diritti_tv.json"
OUTPUT_NOTIZIE = "notizie_sport.json"
OUTPUT_SPORT_USA = "sport_usa.json"
OUTPUT_BASKET_IT = "basket_italia.json"
OUTPUT_CALCIOMERCATO = "calciomercato.json"
OUTPUT_FANTASY_USA = "fantasy_usa.json"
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

_ITALIA_HIGHLIGHT_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|fin\b|fir\b|figh\b|fibs\b|fih\b|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|corriere\s+dello\s+sport|lba|superlega|settebello|setterosa|italrugby|italbasket|"
    r"virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|brescia|trento|sassari|varese|trieste|benetton|zebre|"
    r"conegliano|scandicci|novara|chieri|civitanova|perugia|modena|piacenza|pro\s+recco|"
    r"sinner|musetti|berrettini|paolini|errani|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|"
    r"pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|tamberi|jacobs|paltrinieri|ceccon|pilato|quadarella|"
    r"egonu|antropova|velasco|de\s+giorgi|fioravanti|macchi|marini|errigo|volpi|banchero|fontecchio|antonelli|bagnaia|ferrari|ducati)\b",
    re.I,
)


def _now_roma():
    return datetime.now(TZ_ROMA)


def _is_italia_news(txt):
    return bool(_ITALIA_HIGHLIGHT_RE.search(txt or ""))


def _http_text(url, headers=None, timeout=12, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def _trusted_source(url_or_dom, src_lbl, domain_set):
    if url_or_dom:
        host = urlparse(url_or_dom if "://" in url_or_dom else f"https://{url_or_dom}").netloc.lower().removeprefix("www.")
        if any(host == d or host.endswith(f".{d}") for d in domain_set):
            return True
    low_s = (src_lbl or "").strip().lower()
    if not low_s:
        return False
    for d in domain_set:
        root = d.split(".")[0]
        if len(root) >= 4 and re.search(rf"\b{re.escape(root)}\b", low_s):
            return True
        if root in ("bbc", "svt", "rsi", "srf", "uol", "sky", "as", "si") and re.search(rf"\b{re.escape(root)}\b", low_s):
            return True
    return False


def _clean_html(txt):
    if not txt:
        return ""
    s = BeautifulSoup(str(txt), "html.parser").get_text(" ", strip=True) if ("<" in str(txt) and ">" in str(txt)) else str(txt)
    return re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s+", " ", html_lib.unescape(s)).strip())


def _ascii_fold(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch)).lower()


_STOPWORDS = {"il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "degli", "delle", "da", "dal", "in", "nel", "nella", "su", "con", "per", "tra", "che", "non", "una", "uno", "un", "alla", "sono", "the", "and", "for", "with", "from", "over", "after", "into", "will", "new", "les", "des", "pour", "avec", "dans", "sur", "los", "las", "para", "por", "der", "die", "das", "und", "mit", "von"}


def _title_tokens(txt):
    return {w for w in re.findall(r"[a-z0-9]{3,}", _ascii_fold(txt)) if w not in _STOPWORDS}


def _jaccard(a, b):
    return (len(a & b) / float(len(a | b))) if (a and b) else 0.0


BAD_TRANSL_CACHE_VALUES = {"la squadra", "francia occidentale", "televisione francese", "mercato del piede", "televisione avanzata", "oggi"}
OUTLET_TAIL_RE = re.compile(
    r"(?:sport\s*in\s*tv|sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|digital-?news(?:\.it)?|"
    r"calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl|digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|rmc\s*sport|"
    r"reuters|bbc|espn|yahoo\s+sports|2playbook|palco23|mundoplus|la\s+raz[oó]n|marca|diario\s+as|sport\.es|"
    r"mundo\s+deportivo|dazn\s+news|mkt\s*esportivo|sportico|front\s+office\s+sports|awful\s+announcing|"
    r"sports\s+media\s+watch|oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|rai\s*sport|ansa|coni|fisi|fidal|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|indian\s*television|sportsmint)",
    re.I,
)


def _strip_outlet_suffix(title, is_gn=False):
    t = re.sub(r"\s+", " ", html_lib.unescape(title or "")).strip()
    for sep in (" - ", " | ", " – ", " — "):
        if sep in t:
            head, tail = t.rsplit(sep, 1)
            tail_c = tail.strip()
            if len(head.strip()) >= 16 and 2 <= len(tail_c) <= 45 and (OUTLET_TAIL_RE.search(tail_c) or (is_gn and len(tail_c.split()) <= 4)):
                return head.strip(), tail_c
    return t, ""


def _load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                return {k.strip(): html_lib.unescape(v.strip()) for k, v in d.items() if isinstance(k, str) and isinstance(v, str) and len(k.strip()) >= 15 and v.strip().lower() not in BAD_TRANSL_CACHE_VALUES}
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
    it_hits = sum(1 for w in (" il ", " lo ", " gli ", " le ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ", " per ", " che ", " non ", " più ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ", " vendita ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " serie a ") if w in low)
    fr_hits = sum(1 for w in (" the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " droits ", " diffusion ", " chaîne ", " übertragungsrechte ", " fernsehrechte ", " sichert ", " für ", " fantasy ", " waiver ") if w in low)
    return (it_hits >= 1 and fr_hits == 0) or (it_hits >= 2 and it_hits > fr_hits * 2)


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    raw = _http_text(f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(txt[:750])}", timeout=5, impersonate=False)
    if raw:
        try:
            arr = json.loads(raw)
            tr = html_lib.unescape(re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip())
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
        return (dt.replace(tzinfo=TZ_UTC) if dt.tzinfo is None else dt).astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 12), int(m.group(5) or 0), tzinfo=TZ_ROMA)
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
    tag_item = "entry" if loc(root) == "feed" else "item"
    for it in root.iter():
        if loc(it) != tag_item:
            continue
        title = desc = link = pub = source = source_url = ""
        for ch in it:
            t = loc(ch)
            if t == "title" and ch.text:
                title = _clean_html(ch.text)
            elif t in ("description", "encoded", "summary", "content") and ch.text:
                cand = _clean_html(ch.text)
                if len(cand) > len(desc):
                    desc = cand
            elif t == "link" and (ch.attrib.get("href") or ch.text) and (not link or ch.attrib.get("rel", "alternate") == "alternate"):
                link = (ch.attrib.get("href") or ch.text or "").strip()
            elif t in ("pubdate", "date", "published", "updated") and ch.text and not pub:
                pub = ch.text.strip()
            elif t == "source" and ch.text:
                source, source_url = _clean_html(ch.text), (ch.attrib.get("url") or "").strip()
        if title and link:
            items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": source, "source_url": source_url})
    return items


def _fetch_og_description(url, timeout=6):
    if not url or "news.google.com" in url or not url.startswith("http"):
        return ""
    html = _http_text(url, timeout=timeout, impersonate=False)
    if not html:
        return ""
    try:
        sp = BeautifulSoup(html[:90000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = _clean_html(meta.get("content"))
                if len(val) >= 35:
                    return (val[:217].rsplit(" ", 1)[0] + "...") if len(val) > 220 else val
    except Exception:
        pass
    return ""


def _enrich_missing_summaries(results, max_fetch=16, transl_cache=None):
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 25 and it.get("url") and "news.google.com" not in it["url"]][:max_fetch]
    if not missing:
        return
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_fetch_og_description, it["url"], 5): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=16)
    for fut in done:
        it = futs[fut]
        try:
            desc = _clean_rights_desc(fut.result() or "", it.get("titolo", ""), it.get("fonte", ""))
            if desc:
                if transl_cache is not None and not _looks_italian(desc):
                    desc = _translate_rights_text(desc, transl_cache)
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


def _clean_rights_desc(desc, title, src_lbl):
    d = re.sub(r"(?:\s*(?:The\s+post|L['’]articolo|Il\s+post)\s+.{5,140}?\s+(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su)\b.*$|\s*\[(?:\.\.\.|…)\]\s*$)", "", html_lib.unescape(desc or "").strip(), flags=re.I).strip()
    if (src_lbl and _ascii_fold(d) == _ascii_fold(src_lbl)) or len(d.split()) <= 3:
        return ""
    if _ascii_fold(d).startswith(_ascii_fold(title)[:min(35, len(title))]):
        d = d[len(title):].strip(" -–—:.")
    return (d[:217].rsplit(" ", 1)[0] + "...") if len(d) > 220 else d


# ==============================================================================
# SEZIONE 1: DIRITTI SPORTIVI (+ sportintv.eu, DAZN ES Dakar, Corriere dello Sport)
# ==============================================================================

RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|"
    r"acquisisce|acquisit[oiae]|acquist[ao]\w*|compra\w*|valuta\s+la\s+vendita|vendita|fusione|\bipo\b|strategi\w*|"
    r"rinnov[ao]|in\s+chiaro|gratis|gratuit\w*|bando|asta|accordo|ascolti\s+tv|auditel|streaming\s+sportivo|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|rights\s+deal|acquires?|secures?|buys?|sale|merger|extends?|renews?|tender|free-to-air|fast\s+channel|pluto\s*tv|"
    r"droits\s+tv|droits\s+de\s+diffusion|diffuseur|en\s+clair|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos|adquiere|compra|emite|emitir[áa]|en\s+abierto|zona\s+dakar|acuerdo|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:dazn|sky|rai|mediaset|tv8|eurosport|discovery|prime\s+video|netflix|disney|corriere\s+dello\s+sport|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa(?:\s+(?:di\s+turchia|turca))?|s[üu]per\s*kupa|"
    r"champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|"
    r"formula\s*1|f1\b|motogp|superbike|dakar|rally|wrc|nba|nfl|nhl|mlb|tennis|volley|superlega|rugby|hockey|world\s+juniors?|olimpi|mondiali|pluto\s*tv|sport)\b",
    re.I,
)

BAD_NEWS_RE = re.compile(r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|fantacalcio|pronostico|quote\s+scommesse|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|prova\s+gratuit\w*|free\s+trial|masterchef|sanremo|x\s*factor)\b", re.I)

TRUSTED_GN_DOMAINS = {
    "sportintv.eu", "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it",
    "italiaoggi.it", "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "rainews.it", "sky.it", "sportitalia.it", "tvblog.it", "davidemaggio.it",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportbusiness.com", "sportcal.com",
    "sportsmediawatch.com", "frontofficesports.com", "awfulannouncing.com", "sportico.com", "reuters.com",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "espn.com", "variety.com",
    "lequipe.fr", "mediasportif.fr", "rmcsport.bfmtv.com", "dwdl.de", "digitalfernsehen.de", "quotenmeter.de",
    # Fonti spagnole valide per futuri diritti TV (es. DAZN Spagna Dakar!)
    "larazon.es", "mundoplus.tv", "2playbook.com", "palco23.com", "dazn.com", "dazngroup.com",
    "marca.com", "as.com", "mundodeportivo.com", "sport.es", "elpais.com", "elmundo.es",
    "mktesportivo.com", "globo.com", "indiantelevision.com", "sportsmintmedia.com", "rogerssportsandmedia.com",
}

AUTHORITATIVE_MEDIA_KEYS = ("sport in tv", "calcio e finanza", "digital-news", "sporteconomy", "dday", "reuters", "sportspro", "sportbusiness", "sportcal", "broadband tv news", "advanced television", "sports media watch", "front office sports", "sportico", "mundoplus", "2playbook", "palco23", "la razón", "la razon", "dazn", "corriere dello sport")


def _build_guide_channel_patterns():
    return [
        ("Corriere dello Sport", r"\bcorriere\s+dello\s+sport\b"),
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|italia|uk|de)?\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*play)?\b"), ("Mediaset", r"\bmediaset|canale\s*5|italia\s*1\b"),
        ("TV8", r"\btv8\b"), ("Eurosport", r"\beurosport\b"), ("Discovery+ / HBO Max", r"\bdiscovery\s*\+|hbo\s*max|wbd\b"),
        ("Prime Video", r"\bprime\s+video\b"), ("Netflix", r"\bnetflix\b"), ("Disney+", r"\bdisney\s*\+"),
        ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"), ("Pluto TV", r"\bpluto\s*tv\b"),
        ("Movistar+", r"\bmovistar\b"), ("RTVE / Teledeporte", r"\brtve|teledeporte\b"),
        ("Canal+", r"\bcanal\s*\+"), ("beIN Sports", r"\bbein\s*sports?\b"), ("ESPN", r"\bespn\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"), ("ČT sport / iVysílání", r"\b(?:čt|ct)\s*sport|ivys[íi]l[áa]n[íi]\b"),
        ("Sportsnet (YouTube)", r"\bsportsnet\b"), ("YouTube", r"\byoutube\b"),
    ]


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|corriere\s+dello\s+sport|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|auditel|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "digital-news", "sport in tv")):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|dakar|rally|superbike|olimpiad|sci|biathlon|tennis|nuoto|atletica|scherma|nhl|hockey|world\s+juniors?|nba|nfl|pluto\s*tv|zee5|waves)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|supercoppa\s+turca|s[üu]per\s*kupa|uefa|fifa|mondiali)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna_diritti_tv():
    now = _now_roma()
    print("📰 Aggiorno sezione Diritti Sportivi (inclusi SportInTV.eu, DAZN ES Dakar, Corriere dello Sport)...")
    guide_patterns = _build_guide_channel_patterns()
    transl_cache = _load_transl_cache()

    rss_sources = [
        ("Sport in TV", "https://www.sportintv.eu/feed/"),
        ("Sporteconomy", "https://www.sporteconomy.it/feed/"),
        ("DDay.it", "https://www.dday.it/rss"),
        ("Digital-News", "https://www.digital-news.it/rss/"),
        ("SportsPro", "https://www.sportspro.com/feed/"),
        ("SportBusiness", "https://www.sportbusiness.com/feed/"),
        ("Sportcal", "https://www.sportcal.com/feed/"),
        ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("Advanced Television", "https://www.advanced-television.com/feed/"),
        ("Sports Media Watch", "https://www.sportsmediawatch.com/feed/"),
        ("Front Office Sports", "https://frontofficesports.com/feed/"),
        ("Sportico", "https://www.sportico.com/feed/"),
        ("DWDL.de", "https://www.dwdl.de/rss/allethemen.xml"),
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
        ("Indian Television", "https://www.indiantelevision.com/feed"),
    ]
    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "diritti sportivi" OR "in chiaro" OR "valuta la vendita" OR vendita OR acquisisce) (DAZN OR Sky OR Rai OR Mediaset OR Prime OR Netflix OR Eurosport OR Sportitalia OR "Corriere dello Sport") when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News SportInTV", "https://news.google.com/rss/search?q=" + quote_plus('site:sportintv.eu when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News CeF", "https://news.google.com/rss/search?q=" + quote_plus('site:calcioefinanza.it (diritti OR DAZN OR Sky OR streaming OR vendita OR ascolti) when:14d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News Turca-CdS", "https://news.google.com/rss/search?q=" + quote_plus('("Supercoppa turca" OR "Supercoppa di Turchia" OR "Süper Kupa") ("Corriere dello Sport" OR diretta OR streaming OR diritti OR YouTube) when:30d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN OR Movistar OR RTVE OR LaLiga) ("derechos tv" OR "derechos audiovisuales" OR adquiere OR compra OR emite OR Dakar OR "Zona Dakar") when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News ES-Media", "https://news.google.com/rss/search?q=" + quote_plus('(site:mundoplus.tv OR site:palco23.com OR site:2playbook.com OR site:larazon.es) (DAZN OR Movistar OR derechos OR Dakar OR emisiones) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('("broadcast rights" OR "media rights" OR "rights deal" OR "explores sale" OR "weighs sale") (DAZN OR Sky OR ESPN OR Netflix OR Disney OR TNT OR Formula 1 OR UEFA) when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR "Ligue 1") when:21d') + "&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News Pluto", "https://news.google.com/rss/search?q=" + quote_plus('"Pluto TV" (sport OR diritti OR streaming OR FAST OR gratis) when:30d') + "&hl=it&gl=IT&ceid=IT:it"),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(_http_text, u, None, 10, False): src for src, u in rss_sources + gn_guide}
    done, _ = concurrent.futures.wait(futs, timeout=42)
    for fut in done:
        src = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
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
        if it.get("_is_gn") and not _trusted_source(it.get("source_url", ""), src_lbl, TRUSTED_GN_DOMAINS):
            continue
        title, tail = _strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = _clean_rights_desc(desc, title, src_lbl)
        full = f"{title} {desc_c}".strip()
        if BAD_NEWS_RE.search(title) or not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        is_it_orig = _looks_italian(title)
        score = (0 if it.get("_is_gn") else 40) + (30 if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS) else 0) + (15 if is_it_orig else 0) + (10 if desc_c else 0)
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": src_lbl, "categoria": _categorizza_diritti_news(full, src_lbl),
            "italia": _is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "canali": matched_chs[:4], "lingua": "IT" if is_it_orig else "Tradotta IT",
            "_score": score, "_is_it_orig": is_it_orig, "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(_jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 5 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)

    selected.sort(key=lambda x: x["ts"], reverse=True)
    results = []
    for item in selected[:60]:
        if not item.get("_is_it_orig"):
            tr_t = _translate_rights_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not _looks_italian(item["riassunto"]):
            item["riassunto"] = _translate_rights_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})
    _enrich_missing_summaries(results, max_fetch=16, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi in {OUTPUT_DIRITTI}")


# ==============================================================================
# SEZIONE 2: NOTIZIE SPORTIVE -> 3 macro-sezioni richieste dall'utente:
#   1) 🏅 Sport Individuali
#   2) 🏎️ Motori
#   3) 🤝 Sport di Squadra (perimetro stretto: NO NBA/MLB/NFL/NHL/NCAA!)
# ==============================================================================

TRUSTED_SPORT_NEWS_DOMAINS = {
    "oasport.it", "coni.it", "fisi.org", "fidal.it", "federscherma.it", "federvolley.it", "legavolley.it",
    "legavolleyfemminile.it", "federnuoto.it", "federugby.it", "federciclismo.it", "fisg.it", "federhandball.it",
    "fibs.it", "federhockey.it", "gazzetta.it", "corrieredellosport.it", "tuttosport.com", "raisport.rai.it",
    "rainews.it", "sport.sky.it", "eurosport.it", "ansa.it", "agi.it", "repubblica.it", "corriere.it",
    "volleynews.it", "ivolleymagazine.it", "onrugby.it", "pianetabasket.com", "sportando.basketball",
    "backdoorpodcast.com", "basketinside.com", "legabasket.it", "formulapassion.it", "motorsport.com", "it.motorsport.com",
}

SPORT_NEWS_EXCL_RE = re.compile(
    r"\b(?:dove\s+veder(?:la|lo|e)|a\s+che\s+ora|orari\s+e\s+diretta|programma\s+tv|palinsesto|sport\s+in\s+tv|"
    r"probabili\s+formazioni|calciomercato|fantacalcio|pronostico|quote\s+scommesse|oroscopo|sanremo|gossip)\b",
    re.I,
)
US_LEAGUES_ONLY_RE = re.compile(r"\b(?:nba|nfl|nhl|mlb|ncaa|super\s+bowl|march\s+madness|stanley\s+cup|world\s+series)\b", re.I)

INDIVIDUALI_SUBS = [
    ("Tennis", r"\b(?:tennis|atp|wta|slam|davis|billie\s+jean|sinner|musetti|berrettini|paolini|alcaraz|djokovic|swiatek|sabalenka)\b"),
    ("Atletica", r"\b(?:atletica|fidal|diamond\s+league|cross|campestre|maratona|mezza\s+maratona|battocletti|tamberi|jacobs|furlani|100m|400m)\b"),
    ("Nuoto & Tuffi", r"\b(?:nuoto|tuffi|world\s+aquatics|vasca\s+corta|paltrinieri|ceccon|pilato|quadarella|martinenghi|pellacani|tocci)\b"),
    ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|federscherma|macchi|marini|errigo|volpi|favaretto)\b"),
    ("Sport Invernali", r"\b(?:sci\s+alpino|sci\s+di\s+fondo|biathlon|snowboard|freestyle|skicross|slittino|\bbob\b|skeleton|salto\s+con\s+gli\s+sci|combinata\s+nordica|tour\s+de\s+ski|quattro\s+trampolini|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|fischnaller|moioli|deromedis|pellegrino)\b"),
    ("Ciclismo", r"\b(?:ciclismo|ciclocross|giro\s+d['’]italia|tour\s+de\s+france|vuelta|pogacar|vingegaard|van\s+der\s+poel|ganna|casasola|federciclismo)\b"),
    ("Pattinaggio", r"\b(?:pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|ghiaccio|fisg|fontana|ghiott\w*|guttuso|guignard)\b"),
    ("Arrampicata", r"\b(?:arrampicata|climbing|ifsc|boulder|lead|speed\s+climbing)\b"),
    ("Surf", r"\b(?:surf|surfing|wsl|fioravanti|pipe\s+masters)\b"),
    ("Combattimento Olimpico", r"\b(?:judo|taekwondo|lotta\s+(?:greco|libera|olimpica)|karate|pugilato\s+olimpico|boxe\s+olimpica|ijf|uww|fijlkam)\b"),
    ("Sollevamento Pesi", r"\b(?:sollevamento\s+pesi|weightlifting|pesistica|fipe|pizzolato)\b"),
    ("Equitazione", r"\b(?:equitazione|dressage|salto\s+ostacoli|concorso\s+completo|fei\b|fise)\b"),
    ("Canottaggio", r"\b(?:canottaggio|canoa|rowing|kanu|fic\b)\b"),
    ("Vela", r"\b(?:vela|sailing|america['’]?s?\s+cup|luna\s+rossa|sailgp|tita|banti)\b"),
    ("Ginnastica", r"\b(?:ginnastica|artistica|ritmica|trampolino\s+elastico|farfalle|d['’]amato|villa|raffaeli)\b"),
    ("Tennistavolo", r"\b(?:tennistavolo|table\s+tennis|ping\s+pong|\bwtt\b|ittf|fitet)\b"),
]

MOTORI_SUBS = [
    ("Formula 1", r"\b(?:formula\s*1|\bf1\b|ferrari|verstappen|hamilton|leclerc|antonelli|norris|mclaren|red\s+bull\s+racing)\b"),
    ("MotoGP", r"\b(?:motogp|moto\s*2|moto\s*3|bagnaia|marquez|ducati|aprilia|martin|acosta)\b"),
    ("Superbike", r"\b(?:superbike|wsbk|razgatlioglu|bulega|bautista)\b"),
    ("Dakar & Rally", r"\b(?:dakar|rally|wrc|rally\s+raid)\b"),
    ("Endurance & Altro", r"\b(?:wec\b|le\s+mans|indycar|formula\s*e|formula\s*2|\bf2\b|\bf3\b|dtm\b)\b"),
]

SQUADRA_SUBS = [
    ("Basket", r"\b(?:lba\b|serie\s*a\s+basket|lega\s+basket|eurolega|euroleague|eurobasket|fiba\b|italbasket|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|dinamo\s+sassari|brescia\s+basket|aquila\s+trento|pianeta\s*basket|sportando)\b"),
    ("Pallavolo", r"\b(?:pallavolo|volley|superlega|serie\s*a1\s+(?:femminile|tigot|volley)|lvf\b|cev\s+champions|conegliano|perugia|civitanova|modena|piacenza|scandicci|novara|chieri|egonu|antropova|velasco|de\s+giorgi|fipav)\b"),
    ("Pallanuoto", r"\b(?:pallanuoto|water\s*polo|pro\s+recco|an\s+brescia|rn\s+savona|settebello|setterosa|serie\s*a1\s+pallanuoto|len\s+champions)\b"),
    ("Pallamano", r"\b(?:pallamano|handball|serie\s*a\s+gold|ehf\s+(?:champions|european|euro)|ihf\b|figh\b|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano)\b"),
    ("Hockey su prato", r"\b(?:hockey\s+su\s+prato|field\s+hockey|fih\b|federhockey)\b"),
    ("Cricket", r"\b(?:cricket|test\s+match|t20i?|odi\b|icc\b|big\s+bash|ipl\b)\b"),
    ("Baseball", r"\b(?:baseball\s+(?:italiano|serie\s*a|nazionale)|serie\s*a\s+baseball|fibs\b|nazionale\s+italiana\s+baseball|wbsc\b)\b"),
    ("Rugby", r"\b(?:rugby|italrugby|sei\s+nazioni|six\s+nations|serie\s*a\s*[eé]lite|urc\b|united\s+rugby|champions\s+cup\s+rugby|challenge\s+cup|benetton\s+rugby|zebre|petrarca|rovigo|viadana|valorugby)\b"),
]


def _classify_sport_news(txt):
    """Priorità: escludi pure USA -> Motori -> Sport di Squadra (perimetro stretto!) -> Sport Individuali."""
    low = _ascii_fold(txt)
    if US_LEAGUES_ONLY_RE.search(low) and not re.search(r"\b(?:eurolega|lba|italbasket|serie\s*a\s+baseball|fibs)\b", low):
        return None, None
    for sub, pat in MOTORI_SUBS:
        if re.search(pat, low):
            return "🏎️ Motori", sub
    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low):
            return "🤝 Sport di Squadra", sub
    for sub, pat in INDIVIDUALI_SUBS:
        if re.search(pat, low):
            return "🏅 Sport Individuali", sub
    return None, None


def aggiorna_notizie_sport():
    now = _now_roma()
    print("🏆 Aggiorno Notizie Sportive (Sport Individuali • Motori • Sport di Squadra)...")
    rss_sport = [
        ("VolleyNews.it", "https://www.volleynews.it/feed/"),
        ("Sportando", "https://sportando.basketball/feed/"),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/"),
        ("OA Sport • Tennis", "https://www.oasport.it/category/tennis/feed/"),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/"),
        ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/"),
        ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/"),
        ("OA Sport • Motori", "https://www.oasport.it/category/motori/feed/"),
        ("OA Sport • Formula 1", "https://www.oasport.it/category/formula-1/feed/"),
        ("OA Sport • MotoGP", "https://www.oasport.it/category/motogp/feed/"),
        ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/"),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/"),
        ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/"),
        ("FormulaPassion", "https://www.formulapassion.it/feed"),
        ("Motorsport IT", "https://it.motorsport.com/rss/all/news/"),
    ]
    gn_queries = [
        ("GN Individuali-Olimpici", '(arrampicata OR surf OR pattinaggio OR judo OR taekwondo OR "sollevamento pesi" OR equitazione OR canottaggio OR vela OR ginnastica OR tennistavolo) (Italia OR azzurr OR Mondiale OR Europeo OR Coppa) when:14d'),
        ("GN Motori", '("Formula 1" OR MotoGP OR Superbike OR Dakar OR WEC OR WRC) (Ferrari OR Ducati OR Bagnaia OR Leclerc OR Verstappen OR Hamilton OR Antonelli) when:7d'),
        ("GN Squadra-Altri", '(pallanuoto OR pallamano OR "hockey su prato" OR cricket OR "Serie A baseball" OR FIBS OR "Serie A Elite" OR URC OR Eurolega OR LBA) (Italia OR azzurr OR Champions OR finale OR vittoria) -NBA -MLB when:14d'),
        ("GN Basket IT", '(site:pianetabasket.com OR site:basketinside.com OR site:legabasket.it) -NBA when:7d'),
    ]
    gn_urls = [(lbl, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=it&gl=IT&ceid=IT:it") for lbl, q in gn_queries]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(_http_text, u, None, 10, False): src for src, u in rss_sport + gn_urls}
    done, _ = concurrent.futures.wait(futs, timeout=40)
    for fut in done:
        src = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = it["source"] or src
                it["_is_gn"] = src.startswith("GN ")
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=14), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        if it.get("_is_gn") and not _trusted_source(it.get("source_url", ""), src_lbl, TRUSTED_SPORT_NEWS_DOMAINS):
            continue
        title, tail = _strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = _clean_rights_desc(desc, title, src_lbl)
        full = f"{title} {desc_c}".strip()
        if SPORT_NEWS_EXCL_RE.search(title):
            continue
        macro, sub = _classify_sport_news(f"{src_lbl} {full}")
        if not macro:
            continue
        score = (0 if it.get("_is_gn") else 40) + (12 if desc_c else 0) + (10 if _is_italia_news(full) else 0)
        candidates.append({
            "titolo": title, "riassunto": desc_c, "url": url, "fonte": src_lbl or "Sport News",
            "categoria": macro, "sotto_categoria": sub, "italia": _is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_toks": _title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    deduped, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(_jaccard(item["_toks"], ot) >= 0.56 and abs(ots - item["ts"]) <= 4 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        deduped.append({k: v for k, v in item.items() if not k.startswith("_")})

    deduped.sort(key=lambda x: x["ts"], reverse=True)
    basket_only = [it for it in deduped if it.get("sotto_categoria") == "Basket"][:35]
    results = deduped[:90]
    _enrich_missing_summaries(results, max_fetch=16)

    with open(OUTPUT_NOTIZIE, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    with open(OUTPUT_BASKET_IT, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only}, f, ensure_ascii=False, indent=2)
    print(f"🏆 Salvate {len(results)} notizie sportive in {OUTPUT_NOTIZIE}")


# ==============================================================================
# SEZIONE 3: CALCIOMERCATO -> SOLO Nicolò Schira, Gianluca Di Marzio e Fabrizio Romano!
# ==============================================================================

MERCATO_KEEP_RE = re.compile(r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|prestit[oi]|rinnov[oi]|ufficial[ei]|firma\w*|contratto|offerta|clausola|rescission\w*|svincolat[oa]|here\s+we\s+go|esclusiv\w*|affare\s+fatto|visite\s+mediche|done\s+deal|transfer|signing)\b", re.I)


def _match_mercato_insider(url, source, title, desc):
    txt = f"{url} {source} {title} {desc}".lower()
    if "gianlucadimarzio.com" in (url or "").lower() or re.search(r"\b(?:gianluca\s+di\s+marzio|di\s+marzio)\b", txt):
        return "Gianluca Di Marzio"
    if "nicoloschira.com" in (url or "").lower() or re.search(r"\b(?:nicol[oò]\s+schira|nicoschira|\bschira\b)\b", txt):
        return "Nicolò Schira"
    if re.search(r"\b(?:fabrizio\s+romano|here\s+we\s+go)\b", txt):
        return "Fabrizio Romano"
    return None


def aggiorna_calciomercato():
    now = _now_roma()
    transl_cache = _load_transl_cache()
    print("🔁 Aggiorno Calciomercato (SOLO Di Marzio, Nicolò Schira, Fabrizio Romano)...")
    sources = [
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("GN Schira EN", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira") (deal OR contract OR done OR signing OR transfer) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR trattativa OR prestito) when:7d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("GN Fabrizio Romano EN", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" ("here we go" OR "done deal" OR exclusive OR signing OR transfer OR contract) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_http_text, u, None, 10, False): (src, is_gn) for src, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        src, is_gn = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["_orig_src"] = src
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=7), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        title, _ = _strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        insider = _match_mercato_insider(url, it.get("source", "") or it.get("_orig_src", ""), title, desc)
        # Whitelist RIGIDA: se non è Di Marzio, Schira o Fabrizio Romano, SCARTA!
        if not insider:
            continue
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = _clean_rights_desc(desc, title, insider)
        if not MERCATO_KEEP_RE.search(f"{title} {desc_c}") and insider != "Gianluca Di Marzio":
            continue
        full_txt = f"{title} {desc_c}"
        is_it = _looks_italian(title)
        cat = "✅ Ufficiale" if re.search(r"\bufficiale\b|\bhere\s+we\s+go\b|\bdone\s+deal\b|\baffare\s+fatto\b", full_txt, re.I) else ("🇮🇹 Serie A" if re.search(r"\b(?:juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|udinese|genoa|cagliari|verona|lecce|serie\s*a)\b", full_txt, re.I) else "🌍 Estero & Altri")
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url,
            "fonte": insider, "insider": insider, "categoria": cat,
            "italia": cat in ("🇮🇹 Serie A", "✅ Ufficiale") and _is_italia_news(full_txt),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_is_it_orig": is_it, "_toks": _title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: x["ts"], reverse=True)
    results, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(_jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 2 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        if not item.get("_is_it_orig"):
            tr_t = _translate_rights_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not _looks_italian(item["riassunto"]):
            item["riassunto"] = _translate_rights_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})
    results = results[:45]
    _save_transl_cache(transl_cache)
    with open(OUTPUT_CALCIOMERCATO, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"🔁 Salvate {len(results)} notizie Calciomercato (Di Marzio/Schira/Romano) in {OUTPUT_CALCIOMERCATO}")


# ==============================================================================
# SEZIONE 4 & 5: SPORT USA e FANTASY USA (NFL, NBA, NHL, MLB, NCAA)
# ==============================================================================

TRUSTED_USA_DOMAINS = {"espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com", "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "oasport.it"}
TRUSTED_FANTASY_DOMAINS = {"espn.com", "cbssports.com", "sports.yahoo.com", "rotowire.com", "fantasypros.com", "rotoballer.com", "nbcsports.com"}
FANTASY_KW_RE = re.compile(r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|rankings?|trade\s+value|injury\s+report|questionable|doubtful|lineup|roster|dynasty|ppr|dfs)\b", re.I)


def _categorizza_sport_usa(txt):
    low = _ascii_fold(txt)
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|profootballtalk)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|thunder|spurs|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|bruins|rangers|maple\s+leafs|oilers|panthers)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|braves|phillies|mets)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return "🇺🇸 Sport USA"


def aggiorna_sport_usa():
    now, transl_cache = _now_roma(), _load_transl_cache()
    rss_usa = [
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("ESPN • NFL", "https://www.espn.com/espn/rss/nfl/news", "🏈 NFL"),
        ("ESPN • NBA", "https://www.espn.com/espn/rss/nba/news", "🏀 NBA"),
        ("ESPN • NHL", "https://www.espn.com/espn/rss/nhl/news", "🏒 NHL"),
        ("ESPN • MLB", "https://www.espn.com/espn/rss/mlb/news", "⚾ MLB"),
        ("ESPN • NCAA Football", "https://www.espn.com/espn/rss/ncf/news", "🎓 NCAA"),
        ("ESPN • NCAA Basket", "https://www.espn.com/espn/rss/ncb/news", "🎓 NCAA"),
        ("OA Sport • NBA", "https://www.oasport.it/category/basket/nba/feed/", "🏀 NBA"),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(_http_text, u, None, 10, False): (src, ch) for src, u, ch in rss_usa}
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        src, ch = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"], it["_cat_hint"] = src, ch
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, results, seen_u = now - timedelta(days=7), [], set()
    raw_items.sort(key=lambda x: (_parse_pubdate(x.get("pub")) or cutoff_dt), reverse=True)
    for it in raw_items:
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or it["url"] in seen_u or not _trusted_source(it["url"], it["source"], TRUSTED_USA_DOMAINS):
            continue
        title, _ = _strip_outlet_suffix(it["title"])
        desc_c = _clean_rights_desc(it["desc"], title, it["source"])
        if BAD_NEWS_RE.search(title) or re.search(r"\b(?:fantasy|waiver|ppr|dfs)\b", title, re.I):
            continue
        seen_u.add(it["url"])
        cat = _categorizza_sport_usa(f"{title} {desc_c}")
        if cat == "🇺🇸 Sport USA":
            cat = it.get("_cat_hint", cat)
        tr_t = title if _looks_italian(title) else _translate_rights_text(title, transl_cache)
        tr_d = desc_c if (not desc_c or _looks_italian(desc_c)) else _translate_rights_text(desc_c, transl_cache)
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == title else title, "riassunto": tr_d, "url": it["url"], "fonte": it["source"], "categoria": cat, "italia": _is_italia_news(f"{title} {desc_c}"), "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "lingua": "IT" if _looks_italian(title) else "Tradotta IT"})
        if len(results) >= 50:
            break
    _save_transl_cache(transl_cache)
    with open(OUTPUT_SPORT_USA, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"🇺🇸 Salvate {len(results)} notizie Sport USA in {OUTPUT_SPORT_USA}")


def aggiorna_fantasy_usa():
    now, transl_cache = _now_roma(), _load_transl_cache()
    sources = [
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("ESPN • NFL", "🏈 Fantasy NFL", "https://www.espn.com/espn/rss/nfl/news", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("GN Fantasy NFL", "🏈 Fantasy NFL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NFL (waiver OR injury OR rankings OR sleeper) when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NBA (waiver OR injury OR rankings OR sleeper) when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(_http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = (it["source"] or src) if is_gn else src
                it["_cat"], it["_is_gn"] = cat, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, results, seen_u = now - timedelta(days=7), [], set()
    for it in raw_items:
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or it["url"] in seen_u:
            continue
        if it["_is_gn"] and not _trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS):
            continue
        title, _ = _strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = _clean_rights_desc(it["desc"], title, it["source"])
        if not it["_is_gn"] and it["source"] not in ("RotoBaller", "FantasyPros") and not FANTASY_KW_RE.search(f"{title} {desc_c}"):
            continue
        seen_u.add(it["url"])
        low = _ascii_fold(f"{title} {desc_c}")
        cat = it["_cat"] or ("🏈 Fantasy NFL" if "nfl" in low else ("🏀 Fantasy NBA" if "nba" in low else ("⚾ Fantasy MLB" if "mlb" in low else ("🏒 Fantasy NHL" if "nhl" in low else "🎓 Fantasy CFB"))))
        tr_t = _translate_rights_text(title, transl_cache)
        tr_d = _translate_rights_text(desc_c, transl_cache) if desc_c else ""
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == title else title, "riassunto": tr_d, "url": it["url"], "fonte": it["source"], "categoria": cat, "italia": False, "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "lingua": "Tradotta IT"})
        if len(results) >= 45:
            break
    results.sort(key=lambda x: x["ts"], reverse=True)
    _save_transl_cache(transl_cache)
    with open(OUTPUT_FANTASY_USA, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"🎮 Salvate {len(results)} notizie Fantasy USA in {OUTPUT_FANTASY_USA}")


def main():
    t0 = time.monotonic()
    aggiorna_diritti_tv()
    aggiorna_notizie_sport()
    aggiorna_calciomercato()
    aggiorna_sport_usa()
    aggiorna_fantasy_usa()
    print(f"✅ Sezioni extra completate in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
