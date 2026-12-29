import concurrent.futures
import email.utils
import html as html_lib
import json
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urlparse
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}
_THREAD_LOCAL = threading.local()


def http_get(url, headers=None, timeout=12, impersonate=False):
    hdrs = dict(DEFAULT_HEADERS)
    if headers:
        hdrs.update(headers)
    if impersonate and cffi_requests is not None:
        sess = getattr(_THREAD_LOCAL, "cffi_sess", None)
        if sess is None:
            sess = cffi_requests.Session(impersonate="chrome")
            _THREAD_LOCAL.cffi_sess = sess
        try:
            cffi_hdrs = {k: v for k, v in hdrs.items() if k.lower() != "user-agent"}
            r = sess.get(url, headers=cffi_hdrs, timeout=timeout)
            if r.status_code not in (403, 500, 502, 503, 504):
                return r
        except Exception:
            pass
    sess = getattr(_THREAD_LOCAL, "req_sess", None)
    if sess is None:
        sess = requests.Session()
        _THREAD_LOCAL.req_sess = sess
    return sess.get(url, headers=hdrs, timeout=timeout)


def _write_json_atomic(path, payload):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


OUTPUT_DIRITTI = "diritti_tv.json"
OUTPUT_SPORT_GRATIS = "sport_gratis.json"
OUTPUT_NOTIZIE = "notizie_sport.json"
OUTPUT_SPORT_USA = "sport_usa.json"
OUTPUT_BASKET_IT = "basket_italia.json"
OUTPUT_CALCIOMERCATO = "calciomercato.json"
OUTPUT_FANTASY_USA = "fantasy_usa.json"
CACHE_TRANSL_FILE = "cache_traduzioni.json"

_ITALIA_HIGHLIGHT_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|federnuoto|f\.i\.n\.|fir\b|figh\b|fibs\b|fih\b|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|corriere\s+dello\s+sport|lba|superlega|settebello|setterosa|italrugby|italbasket|"
    r"virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|brescia|trento|sassari|varese|trieste|trapani|cremona|reggio\s+emilia|treviso|scafati|pistoia|cantu|cantù|udine|benetton|zebre|"
    r"conegliano|scandicci|novara|chieri|civitanova|perugia|modena|piacenza|verona|pro\s+recco|an\s+brescia|rn\s+savona|"
    r"sinner|musetti|berrettini|paolini|errani|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|"
    r"pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|tamberi|jacobs|furlani|paltrinieri|ceccon|pilato|quadarella|martinenghi|"
    r"egonu|antropova|velasco|de\s+giorgi|fioravanti|macchi|marini|errigo|volpi|banchero|fontecchio|antonelli|bagnaia|ducati)\b",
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
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|indian\s+television|sportsmint|profootballtalk|abema\s*times|"
    r"kompas|bolasport|detik|tribunnews|geo\s+super|ary\s+news|dawn|pptv|daily\s+star|channel\s*news\s*asia)",
    re.I,
)

_NOISE_CREDIT_RE = re.compile(
    r"(?:\s*\(?(?:photo|foto|image|credit|via)\s*(?:by|:)\s*[^)]{0,40}getty\s+images?[^)]*\)?|\s*[-–—|•]?\s*getty\s+images?\b.*$|\s*(?:abbonati\s+per\s+leggere|leggi\s+l['’]articolo\s+completo|iscriviti\s+alla\s+newsletter|subscribe\s+to\s+read|sign\s+up\s+for\s+our\s+newsletter).*$)",
    re.I,
)


def _strip_outlet_suffix(title, is_gn=False):
    t = re.sub(r"\s+", " ", html_lib.unescape(title or "")).strip()
    t = _NOISE_CREDIT_RE.sub("", t).strip()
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
        _write_json_atomic(CACHE_TRANSL_FILE, cache)
    except Exception:
        pass


def _looks_italian(text):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return False
    # Blocca subito giapponese, cinese, coreano, thai e cirillico
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff]", txt):
        return False
    low = f" {txt.lower()} "
    it_hits = sum(1 for w in (" il ", " lo ", " gli ", " le ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ", " che ", " non ", " più ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ", " vendita ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " serie a ", " diretta ") if w in low)
    fr_hits = sum(1 for w in (" the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " free ", " derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " abierto ", " droits ", " diffusion ", " chaîne ", " clair ", " gratuit ", " übertragungsrechte ", " fernsehrechte ", " sichert ", " für ", " kostenlos ", " grátis ", " aberto ", " fantasy ", " waiver ", " per game ", " tayang ", " siaran ", " langsung ", " jadwal ", " nonton ", " gratis ") if w in low)
    return (it_hits >= 1 and fr_hits == 0) or (it_hits >= 2 and it_hits > fr_hits * 2)


_GLOSSARY_PLACEHOLDERS = [
    ("__TOK_MCL__", r"\bMCL\b", "legamento collaterale mediale (MCL)"),
    ("__TOK_ACL__", r"\bACL\b", "legamento crociato anteriore (ACL)"),
    ("__TOK_LCL__", r"\bLCL\b", "legamento collaterale laterale (LCL)"),
    ("__TOK_PCL__", r"\bPCL\b", "legamento crociato posteriore (PCL)"),
    ("__TOK_OFF_IR__", r"\boff\s+(?:the\s+)?injury\s+report\b", "disponibile (fuori dal report infortuni)"),
    ("__TOK_DTD__", r"\bday-?to-?day\b", "valutato giorno per giorno"),
]


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    pre = txt[:900]
    used = []
    for tok, pat, repl in _GLOSSARY_PLACEHOLDERS:
        if re.search(pat, pre, re.I):
            pre = re.sub(pat, tok, pre, flags=re.I)
            used.append((tok, repl))
    raw = _http_text(f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(pre)}", timeout=5, impersonate=False)
    if raw:
        try:
            arr = json.loads(raw)
            tr = html_lib.unescape(re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip())
            for tok, repl in used:
                tr = re.sub(re.escape(tok), repl, tr, flags=re.I)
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
        sp = BeautifulSoup(html[:95000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = _clean_html(meta.get("content"))
                if len(val) >= 35:
                    return (val[:357].rsplit(" ", 1)[0] + "...") if len(val) > 360 else val
    except Exception:
        pass
    return ""


def _clean_rights_desc(desc, title, src_lbl, max_len=360):
    d = re.sub(r"(?:\s*(?:The\s+post|L['’]articolo|Il\s+post)\s+.{5,140}?\s+(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su)\b.*$|\s*\[(?:\.\.\.|…)\]\s*$)", "", html_lib.unescape(desc or "").strip(), flags=re.I).strip()
    d = _NOISE_CREDIT_RE.sub("", d).strip()
    if (src_lbl and _ascii_fold(d) == _ascii_fold(src_lbl)) or len(d.split()) <= 3:
        return ""
    if _ascii_fold(d).startswith(_ascii_fold(title)[:min(35, len(title))]):
        d = d[len(title):].strip(" -–—:.")
    return (d[:max_len - 3].rsplit(" ", 1)[0] + "...") if len(d) > max_len else d


def _enrich_missing_summaries(results, max_fetch=24, transl_cache=None):
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 35 and it.get("url") and "news.google.com" not in it["url"]][:max_fetch]
    if not missing:
        return
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_fetch_og_description, it["url"], 5): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=20)
    for fut in done:
        it = futs[fut]
        try:
            desc = _clean_rights_desc(fut.result() or "", it.get("titolo", ""), it.get("fonte", ""), max_len=360)
            if desc:
                if transl_cache is not None and not _looks_italian(desc):
                    desc = _translate_rights_text(desc, transl_cache)
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


# ==============================================================================
# SEZIONE 1: DIRITTI SPORTIVI (inclusi accordi ASIA FREE, senza Cina)
# ==============================================================================

RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|"
    r"acquisisce|acquisit[oiae]|acquist[ao]\w*|compra\w*|valuta\s+la\s+vendita|vendita|fusione|\bipo\b|"
    r"rinnov[ao]|in\s+chiaro|bando|asta|accordo|ascolti\s+tv|auditel|streaming\s+sportivo|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|rights\s+deal|acquires?|secures?|buys?|sale|merger|extends?|renews?|tender|free-to-air|fast\s+channel|pluto\s*tv|"
    r"droits\s+tv|droits\s+de\s+diffusion|diffuseur|en\s+clair|"
    r"derechos\s+tv|derechos\s+audiovisuales|derechos|adquiere|compra|acuerdo|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte|partnership|siaran\s+langsung|hak\s+siar)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:dazn|sky\s*sport\w*|rai\s*sport|eurosport|discovery\+?|sportitalia|supertennis|corriere\s+dello\s+sport|"
    r"cayo\s*tv|ge\s*tv|caz[ée]\s*tv|tvnz|tubi|abema|zee5|golazo|antv|gtv|inews|kompas\s*tv|tamasha|tapmad|ptv\s*sports|a\s*sports|dd\s*sports|waves|t\s*sports|pptv|mewatch|qazsport|varzish|livemode|fandango|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa(?:\s+(?:di\s+turchia|turca))?|s[üu]per\s*kupa|"
    r"champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|eredivisie|"
    r"formula\s*1|f1\b|motogp|superbike|dakar|rally|wrc|nba|nfl|nhl|mlb|tennis|volley|superlega|rugby|hockey|world\s+juniors?|pallamano|handball|cricket|olimpi|mondiali|pluto\s*tv|sport\w*)\b",
    re.I,
)

REAL_SPORT_GUARD_RE = re.compile(
    r"\b(?:sport\w*|fu[ßs]ball|soccer|calcio|football|basket\w*|volley\w*|pallavolo|handball|pallamano|tennis|"
    r"formula\s*1|f1\b|formel\s*1|motogp|superbike|dakar|rally|nba|nfl|nhl|mlb|bundesliga|serie\s*[ab]|eredivisie|"
    r"premier\s+league|laliga|ligue\s*1|champions\s+league|europa\s+league|uefa|fifa|olimpi\w*|olympia|"
    r"biathlon|sci\b|ski\b|boxe|boxen|darts|snooker|cricket|rugby|eishockey|hockey|dazn|abema|zee5|tamasha|antv|gtv|pptv|espn|bein|eurosport)\b",
    re.I,
)

BAD_NEWS_RE = re.compile(
    r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|fantacalcio|pronostico|quote\s+scommesse|best\s+bets|parlay|prop\s+bets|odds\b|"
    r"codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|prova\s+gratuit\w*|free\s+trial|paywall|abbonati\s+ora|"
    r"masterchef|sanremo|x\s*factor|tatort|heute-?show|tagesschau|dsds|promi|bachelor|schlager|wetter|doku-?soap|reality\s*show|talkshow|krimi)\b",
    re.I,
)

TRUSTED_GN_DOMAINS = {
    "sportintv.eu", "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it",
    "italiaoggi.it", "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "rainews.it", "sky.it", "sportitalia.it", "tvblog.it", "davidemaggio.it",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportbusiness.com", "sportcal.com",
    "sportsmediawatch.com", "frontofficesports.com", "awfulannouncing.com", "sportico.com", "reuters.com",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "espn.com", "variety.com", "nfl.com",
    "lequipe.fr", "mediasportif.fr", "rmcsport.bfmtv.com", "dwdl.de", "digitalfernsehen.de", "quotenmeter.de",
    "sport1.de", "ran.de", "prosieben.de",
    "larazon.es", "mundoplus.tv", "2playbook.com", "palco23.com", "dazn.com", "dazngroup.com",
    "marca.com", "as.com", "mundodeportivo.com", "sport.es", "elpais.com", "elmundo.es",
    "mktesportivo.com", "globo.com", "indiantelevision.com", "sportsmintmedia.com", "rogerssportsandmedia.com",
    "abema.tv", "times.abema.tv", "zee5.com", "cbssports.com", "yahoo.com", "sports.yahoo.com",
    # Asia media verificati (no Cina)
    "bolasport.com", "kompas.com", "detik.com", "tribunnews.com", "inews.id",
    "geosuper.tv", "arynews.tv", "dawn.com", "nation.com.pk",
    "exchange4media.com", "afaqs.com", "thehindu.com", "sportstar.thehindu.com",
    "thedailystar.net", "bangkokpost.com", "channelnewsasia.com", "qazsporttv.kz",
}

AUTHORITATIVE_MEDIA_KEYS = ("sport in tv", "calcio e finanza", "digital-news", "sporteconomy", "dday", "reuters", "sportspro", "sportbusiness", "sportcal", "broadband tv news", "advanced television", "sports media watch", "front office sports", "sportico", "mundoplus", "2playbook", "palco23", "la razón", "la razon", "dazn", "corriere dello sport", "dwdl", "quotenmeter", "mktesportivo", "sportsmint", "indian television", "abema", "bolasport", "kompas", "geo super", "dawn", "exchange4media", "daily star")


def _build_guide_channel_patterns():
    return [
        ("ABEMA (JP)", r"\babema\b"), ("ZEE5 (IN)", r"\bzee5\b"),
        ("ANTV / GTV / iNews (ID)", r"\b(?:antv|gtv|inews|kompas\s*tv)\b"),
        ("Tamasha / PTV / A Sports (PK)", r"\b(?:tamasha|tapmad|ptv\s*sports|a\s*sports)\b"),
        ("DD Sports / WAVES (IN)", r"\b(?:dd\s*sports|waves\s*ott)\b"),
        ("T Sports (BD)", r"\bt\s*sports\b"),
        ("PPTV HD 36 (TH)", r"\bpptv\b"), ("mewatch (SG)", r"\bmewatch\b"),
        ("Qazsport / Varzish (Asia C.)", r"\b(?:qazsport|varzish)\b"),
        ("LiveModeTV (PT)", r"\blivemode\b"), ("Fandango at Home (US)", r"\bfandango\b"),
        ("CBS Sports Golazo", r"\bgolazo\b"), ("Corriere dello Sport", r"\bcorriere\s+dello\s+sport\b"),
        ("ProSieben", r"\bprosieben\b|\bpro7\b"), ("RTL / ARD / ZDF", r"\brtl\b|\bard\b|\bzdf\b"),
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|italia|uk|de)?\b"),
        ("Rai Sport / Rai", r"\brai(?:\s*sport|\s*1|\s*2|\s*play)?\b"), ("Mediaset", r"\bmediaset|canale\s*5|italia\s*1|cuatro|be\s*mad\b"),
        ("TV8", r"\btv8\b"), ("Eurosport", r"\beurosport\b"), ("Discovery+ / HBO Max", r"\bdiscovery\s*\+|hbo\s*max|wbd\b"),
        ("Prime Video", r"\bprime\s+video\b"), ("Netflix", r"\bnetflix\b"), ("Disney+", r"\bdisney\s*\+"),
        ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"), ("Pluto TV / Tubi", r"\bpluto\s*tv|\btubi\b"),
        ("Movistar+", r"\bmovistar\b"), ("RTVE / Teledeporte", r"\brtve|teledeporte\b"),
        ("CayoTV / GE TV / CazéTV", r"\bcayo\s*tv|\bge\s*tv|\bcaz[ée]\s*tv\b"),
        ("Canal+", r"\bcanal\s*\+"), ("beIN Sports", r"\bbein\s*sports?\b"), ("ESPN", r"\bespn\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"), ("ČT sport / iVysílání", r"\b(?:čt|ct)\s*sport|ivys[íi]l[áa]n[íi]\b"),
        ("TVNZ+", r"\btvnz\+?"), ("TSN / Sportsnet", r"\btsn\b|\bsportsnet\b"), ("YouTube", r"\byoutube\b"),
    ]


def _categorizza_diritti_news(full_txt, fonte):
    low = full_txt.lower()
    if re.search(r"\b(?:indonesia|india|pakistan|bangladesh|myanmar|thailand|singapore|malaysia|korea|japan|kazakhstan|tajikistan|uzbekistan|abema|zee5|antv|gtv|inews|kompas|tamasha|tapmad|ptv\s*sports|a\s*sports|dd\s*sports|waves|t\s*sports|pptv|mewatch|qazsport|varzish)\b", low):
        return "ASIA"
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|corriere\s+dello\s+sport|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|auditel|italia)\b", low) or any(s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "digital-news", "sport in tv")):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|dakar|rally|superbike|olimpiad|sci|biathlon|tennis|nuoto|atletica|scherma|nhl|hockey|world\s+juniors?|pallamano|handball|nba|nfl|pluto\s*tv|tubi|prosieben)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|supercoppa\s+turca|s[üu]per\s*kupa|uefa|fifa|mondiali)\b", low):
        return "COPPE"
    return "MEDIA"


def aggiorna_diritti_tv():
    now = _now_roma()
    print("📰 Aggiorno sezione Diritti Sportivi...")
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
        ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("DAZN Group Official", "https://dazngroup.com/feed/"),
        ("Indian Television", "https://www.indiantelevision.com/feed"),
        ("SportsMint Media", "https://sportsmintmedia.com/feed/"),
        ("MktEsportivo BR", "https://www.mktesportivo.com/feed/"),
    ]
    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "diritti sportivi" OR "valuta la vendita" OR vendita OR acquisisce) (DAZN OR Sky OR Rai OR Mediaset OR Prime OR Netflix OR Eurosport OR Sportitalia OR "Corriere dello Sport") when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News SportInTV", "https://news.google.com/rss/search?q=" + quote_plus('site:sportintv.eu when:21d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News CeF", "https://news.google.com/rss/search?q=" + quote_plus('site:calcioefinanza.it (diritti OR DAZN OR Sky OR streaming OR vendita OR ascolti) when:14d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News DE-TV", "https://news.google.com/rss/search?q=" + quote_plus('(ProSieben OR ZDF OR ARD OR RTL OR DAZN) (Handball OR Übertragungsrechte OR "Sportrechte" OR Bundesliga OR WM) when:21d') + "&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ASIA-Rights", "https://news.google.com/rss/search?q=" + quote_plus('(ABEMA OR ZEE5 OR "DD Sports" OR WAVES OR Tamasha OR tapmad OR "PTV Sports" OR ANTV OR "GTV" OR iNews OR "PPTV HD" OR mewatch OR Qazsport OR Varzish OR "T Sports") ("rights" OR "free-to-air" OR "broadcast" OR "deal" OR "hak siar" OR "free") when:30d') + "&hl=en-US&gl=US&ceid=US:en"),
        ("Google News Turca-CdS", "https://news.google.com/rss/search?q=" + quote_plus('("Supercoppa turca" OR "Supercoppa di Turchia" OR "Süper Kupa") ("Corriere dello Sport" OR diretta OR streaming OR diritti OR YouTube) when:30d') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN OR Movistar OR RTVE OR CayoTV OR Cuatro) ("derechos tv" OR "derechos audiovisuales" OR Dakar OR NFL) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News ES-Media", "https://news.google.com/rss/search?q=" + quote_plus('(site:mundoplus.tv OR site:palco23.com OR site:2playbook.com OR site:larazon.es) (DAZN OR Movistar OR derechos OR Dakar OR emisiones) when:21d') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('("broadcast rights" OR "media rights" OR "rights deal" OR "free-to-air") (DAZN OR ABEMA OR Sky OR ESPN OR Netflix OR Disney OR TNT OR Formula 1 OR UEFA OR NFL OR TSN) when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR "Ligue 1" OR NFL) when:21d') + "&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News FAST", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR Tubi OR "FAST channel") (sport OR diritti OR streaming OR NFL) when:30d') + "&hl=it&gl=IT&ceid=IT:it"),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(_http_text, u, None, 10, False): src for src, u in rss_sources + gn_guide}
    done, _ = concurrent.futures.wait(futs, timeout=45)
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
        desc_c = _clean_rights_desc(desc, title, src_lbl, max_len=360)
        full = f"{title} {desc_c}".strip()
        if BAD_NEWS_RE.search(title) or not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full) or not REAL_SPORT_GUARD_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        is_it_orig = _looks_italian(title)
        score = (0 if it.get("_is_gn") else 45) + (30 if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS) else 0) + (15 if is_it_orig else 0) + (25 if len(desc_c) >= 60 else (10 if desc_c else 0))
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
    for item in selected[:75]:
        if not item.get("_is_it_orig"):
            tr_t = _translate_rights_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not _looks_italian(item["riassunto"]):
            item["riassunto"] = _translate_rights_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})
    _enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    _write_json_atomic(OUTPUT_DIRITTI, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi in {OUTPUT_DIRITTI}")


# ==============================================================================
# SEZIONE 1B: SPORT GRATIS (DAZN EU/CA/JP + ABEMA JP + ASIA FREE completa!)
# ==============================================================================

_FREE_PROG_KW_RE = re.compile(
    r"(?:\b(?:gratis|gratuit[oaie]?|gratuitement|en\s+abierto|in\s+chiaro|kostenlos|frei\s+empfangbar|"
    r"free-?to-?air|free\s+to\s+(?:watch|stream)|watch\s+free|stream\s+free|live\s+free|for\s+free|\bfree\b|"
    r"en\s+clair|gr[áa]tis|de\s+gra[çc]a|em\s+aberto|sin\s+coste|sin\s+pago|no\s+subscription|"
    r"siaran\s+langsung|tayang\s+gratis|nonton\s+gratis|tanpa\s+langganan|live\s+on\s+youtube|jadwal\s+siaran)\b|"
    r"無料|生中継|ฟรี|ดูฟรี|ถ่ายทอดสด|무료|무료\s*중계)",
    re.I,
)
_NOT_FREE_TV_RE = re.compile(
    r"\b(?:free\s+(?:agenc|agent|throw|kick|practice|transfer|hit|agency|trial)|prova\s+gratuit\w*|"
    r"prueba\s+gratuit\w*|essai\s+gratuit|gratis\s+test\w*|kostenlos\s+testen|free\s+trial|duty\s*free|tax\s*free|"
    r"injury[- ]free|spoiler[- ]free|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|bonus\s+bet|odds\b|parlay|best\s+bets|"
    r"casino|bet365|bwin|snai|sisal|goldbet|draftkings|fanduel|rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|vipbox|totalsportek)\b",
    re.I,
)
_FREE_PROG_SPORT_RE = re.compile(
    r"(?:\b(?:dazn|abema|zee5|golazo|caz[ée]\s*tv|ge\s*tv|cayo\s*tv|tvnz\+?|raiplay|supertennis|youtube|"
    r"antv|gtv|inews|kompas\s*tv|rcti|indosiar|moji|tvri|tamasha|tapmad|ptv\s*sports|a\s*sports|dd\s*sports|waves|t\s*sports|pptv|mewatch|sukan\s*rtm|qazsport|varzish|livemode|fandango|telemundo|eurovision\s*sport|naver|chzzk|"
    r"premier\s+league|liga\s+endesa|acb\b|laliga|serie\s*[ab]|bundesliga|ligue\s*1|eredivisie|champions\s+league|europa\s+league|conference\s+league|"
    r"fa\s+cup|jupiler|nba|nfl|nhl|mlb|ncaa|formula\s*1|f1\b|motogp|darts|volley|superlega|boxing|boxe|ufc|tennis|golf|rugby|handball|cricket|squash|shopee\s*cup|acl\b|asian|"
    r"basketball|football|soccer|f[úu]tbol|futebol|baloncesto|cl[áa]sico)\b|"
    r"プレミア|ブンデス|ラ・リーガ|バスケ|野球|サッカー|無料|放送|配信|ถ่ายทอดสด|ดูฟรี|무료)",
    re.I,
)


def aggiorna_sport_gratis():
    now = _now_roma()
    transl_cache = _load_transl_cache()
    print("🆓 Aggiorno sezione Sport Gratis (DAZN EU/CA/JP + ABEMA + ASIA FREE)...")

    gn_free = [
        ("🇪🇸 DAZN ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "en abierto" OR gratuito OR "sin coste") (Liga Endesa OR ACB OR "Premier League" OR NBA OR NFL OR "Serie A" OR Bundesliga OR Clásico OR MotoGP OR F1) when:14d') + "&hl=es&gl=ES&ceid=ES:es", "DAZN App Gratis (ES)"),
        ("🇵🇹 DAZN PT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (grátis OR gratis OR aberto OR gratuito) ("Premier League" OR Bundesliga OR LaLiga OR NFL OR NBA OR "Serie A" OR Champions) when:14d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150", "DAZN App Gratis (PT)"),
        ("🇧🇪 DAZN BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR "en clair" OR gratis) ("FA Cup" OR "Serie A" OR LaLiga OR "Pro League" OR NFL OR NBA OR Bundesliga) when:14d') + "&hl=fr&gl=BE&ceid=BE:fr", "DAZN App Gratis (BE)"),
        ("🇧🇪 DAZN BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR vrij) ("FA Cup" OR "Serie A" OR LaLiga OR "Pro League" OR NFL OR NBA) when:14d') + "&hl=nl&gl=BE&ceid=BE:nl", "DAZN App Gratis (BE)"),
        ("🇩🇪 DAZN DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (kostenlos OR gratis OR "free") (Bundesliga OR Champions OR NBA OR NFL OR Darts OR "Serie A" OR LaLiga) when:14d') + "&hl=de&gl=DE&ceid=DE:de", "DAZN App Gratis (DE)"),
        ("🇫🇷 DAZN FR", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR "en clair" OR gratis) ("Ligue 1" OR "Serie A" OR Betclic OR NFL OR NBA OR boxe) when:14d') + "&hl=fr&gl=FR&ceid=FR:fr", "DAZN Free FR"),
        ("🇮🇹 DAZN IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR gratuito) ("Serie A" OR "Serie B" OR Volley OR "A1" OR LaLiga OR NFL OR "Liga Portugal" OR boxe) when:14d') + "&hl=it&gl=IT&ceid=IT:it", "DAZN App Gratis (IT)"),
        ("🇨🇦 DAZN CA", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR "for free") (NFL OR "Premier League" OR "Serie A" OR Champions OR Bundesliga OR boxing) when:14d') + "&hl=en-CA&gl=CA&ceid=CA:en", "DAZN App Gratis (CA)"),
        ("🇯🇵 DAZN JP", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (無料 OR 無料配信 OR 開放 OR フリーミアム) (サッカー OR プレミア OR セリエA OR ポルトガル OR リーグ・アン OR ベルギー OR ラ・リーガ OR ブンデス OR 野球 OR F1 OR NFL OR バスケ) when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "DAZN JP Free"),
        ("🇯🇵 ABEMA JP", "https://news.google.com/rss/search?q=" + quote_plus('ABEMA (無料 OR 無料生中継 OR 無料配信) (NFL OR MLB OR プレミア OR ブンデス OR ラ・リーガ OR サッカー OR 格闘 OR F1) when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "ABEMA (JP)"),
        ("🇬🇧 DAZN UK", "https://news.google.com/rss/search?q=" + quote_plus('DAZN ("free to watch" OR "for free" OR "free to stream" OR "free") ("FA Cup" OR "National League" OR boxing OR NFL OR FIFA OR "Club World Cup") when:14d') + "&hl=en-GB&gl=GB&ceid=GB:en", "DAZN Free UK"),
        # ── ASIA FREE (solo fonti gratis legali, zero Cina) ───────────────────
        ("🇮🇩 Indonesia Free", "https://news.google.com/rss/search?q=" + quote_plus('(ANTV OR GTV OR "GTV Sports" OR iNews OR "Kompas TV" OR RCTI OR Indosiar OR Moji OR TVRI) ("Serie A" OR Bundesliga OR Eredivisie OR "Shopee Cup" OR "siaran langsung" OR gratis OR "live YouTube") when:14d') + "&hl=id&gl=ID&ceid=ID:id", "Free Indonesia"),
        ("🇮🇳 India Free", "https://news.google.com/rss/search?q=" + quote_plus('(ZEE5 ("Serie A" OR Bundesliga OR free OR "no subscription") OR "DD Sports" OR "WAVES OTT" OR "Prasar Bharati") (free OR live OR cricket OR hockey OR football) when:21d') + "&hl=en-IN&gl=IN&ceid=IN:en", "Free India"),
        ("🇵🇰 Pakistan Free", "https://news.google.com/rss/search?q=" + quote_plus('(Tamasha OR tapmad OR "PTV Sports" OR "A Sports") (Bundesliga OR cricket OR PSL OR squash OR football OR free OR live) when:14d') + "&hl=en-PK&gl=PK&ceid=PK:en", "Free Pakistan"),
        ("🇧🇩 Bangladesh Free", "https://news.google.com/rss/search?q=" + quote_plus('("T Sports" OR "T Sports Football") (YouTube OR free OR live) (cricket OR football OR BFL) when:14d') + "&hl=en-BD&gl=BD&ceid=BD:en", "T Sports (YT)"),
        ("🇹🇭 Thailandia Free", "https://news.google.com/rss/search?q=" + quote_plus('("PPTV HD 36" OR "Thairath TV") (Bundesliga OR LaLiga OR "ถ่ายทอดสด" OR "ดูฟรี") when:14d') + "&hl=th&gl=TH&ceid=TH:th", "Free Thailandia"),
        ("🇸🇬🇲🇾 SG / MY Free", "https://news.google.com/rss/search?q=" + quote_plus('(mewatch OR "Sukan RTM" OR "RTM Klik") (free OR live) (ACL OR "Shopee Cup" OR Carabao OR football OR badminton) when:14d') + "&hl=en-SG&gl=SG&ceid=SG:en", "Free SG/MY"),
        ("🇲🇲 Myanmar Free", "https://news.google.com/rss/search?q=" + quote_plus('Bundesliga YouTube (Myanmar OR "2. Bundesliga" OR free) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Bundesliga YT (MM)"),
        ("🇰🇷 Corea Free", "https://news.google.com/rss/search?q=" + quote_plus('("네이버 스포츠" OR "치지직" OR JTBC OR SBS OR KBS) (무료 OR "무료 중계") (축구 OR 야구 OR 농구 OR 올림픽 OR EPL OR KBO) when:14d') + "&hl=ko&gl=KR&ceid=KR:ko", "Free Corea"),
        ("🇰🇿🇹🇯 Asia Centrale", "https://news.google.com/rss/search?q=" + quote_plus('(Qazsport OR "Varzish TV") (Champions OR Europa OR Conference OR NHL OR hockey OR football OR live OR free) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Free Asia Centrale"),
        # ── ALTRI FREE (YT / FAST Europa & USA) ───────────────────────────────
        ("🌍 Altri Free", "https://news.google.com/rss/search?q=" + quote_plus('(LiveModeTV OR "Fandango at Home" OR "Telemundo Deportes Ahora" OR "Eurovision Sport" OR "CBS Sports Golazo" OR CazéTV OR "GE TV" OR CayoTV OR "Lega Volley Femminile" YouTube) (free OR gratis OR grátis OR "in chiaro") when:14d') + "&hl=en-US&gl=US&ceid=US:en", "Free Legal"),
    ]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(_http_text, u, None, 10, False): (cat, ch_hint) for cat, u, ch_hint in gn_free}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        cat, ch_hint = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["_free_cat"] = cat
                it["_ch_hint"] = ch_hint
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=21), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        title, tail = _strip_outlet_suffix(raw_t, is_gn=True)
        src_lbl = html_lib.unescape(it.get("source", "") or tail).strip()
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = _clean_rights_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if _NOT_FREE_TV_RE.search(f"{full} {url} {src_lbl}"):
            continue
        if not _FREE_PROG_KW_RE.search(full) or not _FREE_PROG_SPORT_RE.search(full):
            continue
        is_it = _looks_italian(title)
        cat = it["_free_cat"]
        has_big_comp = bool(re.search(r"\b(?:premier\s+league|liga\s+endesa|acb|fa\s+cup|nba|nfl|serie\s*[ab]|bundesliga|laliga|ligue\s*1|eredivisie|champions|cl[áa]sico)\b", full, re.I))
        score = (20 if has_big_comp else 0) + (15 if len(desc_c) >= 50 else 0) + (10 if is_it else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl or cat,
            "categoria": cat,
            "canali": [it["_ch_hint"]],
            "italia": cat == "🇮🇹 DAZN IT" or _is_italia_news(full),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if is_it else "Tradotta IT",
            "_score": score,
            "_is_it_orig": is_it,
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9\u3040-\u9faf\uac00-\ud7af\u0e00-\u0e7f]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["ts"], x["_score"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or (item["_t_norm"] and item["_t_norm"] in seen_t):
            continue
        if item["_toks"] and any(_jaccard(item["_toks"], ot) >= 0.60 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        if item["_t_norm"]:
            seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)
        if len(selected) >= 100:
            break

    results = []
    for item in selected:
        if not item.get("_is_it_orig"):
            tr_t = _translate_rights_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not _looks_italian(item["riassunto"]):
            item["riassunto"] = _translate_rights_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    _enrich_missing_summaries(results, max_fetch=18, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    _write_json_atomic(OUTPUT_SPORT_GRATIS, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🆓 Salvate {len(results)} notizie Sport Gratis in {OUTPUT_SPORT_GRATIS}")


# ==============================================================================
# SEZIONE 2: NOTIZIE SPORTIVE (invariata)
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
    r"probabili\s+formazioni|calciomercato|fantacalcio|pronostico|quote\s+scommesse|oroscopo|sanremo|gossip|paywall|abbonati)\b",
    re.I,
)
US_LEAGUES_ONLY_RE = re.compile(r"\b(?:nba|nfl|nhl|mlb|ncaa|super\s+bowl|march\s+madness|stanley\s+cup|world\s+series)\b", re.I)
_FOREIGN_CLUB_LEAGUE_RE = re.compile(
    r"\b(?:liga\s+endesa|\bacb\b|\bbsl\b|lnb\s+pro\s*a|vtb\s+united|orlen\s+basket|plusliga|tauron\s+liga|"
    r"turkey\s+bsl|fenerbahce|anadolu\s+efes|galatasaray|besiktas|panathinaikos|olympiacos|maccabi|partizan|"
    r"stella\s+rossa|crvena\s+zvezda|zalgiris|baskonia|unicaja|valencia\s+basket|real\s+madrid|barcellona|barcelona|"
    r"manchester|arsenal|liverpool|chelsea|tottenham|psg|bayern|dortmund|benfica|porto|sporting|ajax)\b",
    re.I,
)
_RSS_FEED_CLASS_MAP = {
    "VolleyNews.it": ("🤝 Sport di Squadra", "Pallavolo"), "OA Sport • Volley": ("🤝 Sport di Squadra", "Pallavolo"),
    "OA Sport • Basket": ("🤝 Sport di Squadra", "Basket (Serie A & Eurolega)"), "Sportando": ("🤝 Sport di Squadra", "Basket (Serie A & Eurolega)"),
    "OA Sport • Rugby": ("🤝 Sport di Squadra", "Rugby"), "OA Sport • Invernali": ("🏅 Sport Individuali", "Sport Invernali"),
    "OA Sport • Tennis": ("🏅 Sport Individuali", "Tennis"), "OA Sport • Atletica": ("🏅 Sport Individuali", "Atletica"),
    "OA Sport • Nuoto": ("🏅 Sport Individuali", "Nuoto & Tuffi"), "OA Sport • Scherma": ("🏅 Sport Individuali", "Scherma"),
    "OA Sport • Ciclismo": ("🏅 Sport Individuali", "Ciclismo"), "OA Sport • Formula 1": ("🏎️ Motori", "Formula 1"),
    "OA Sport • MotoGP": ("🏎️ Motori", "MotoGP"),
}
INDIVIDUALI_SUBS = [
    ("Combattimento Olimpico", r"\b(?:judo|taekwondo|lotta\s+(?:greco|libera|olimpica)|karate|pugilato\s+olimpico|boxe\s+olimpica|ijf|uww|fijlkam)\b"),
    ("Tennis", r"\b(?:tennis|atp|wta|slam|davis|billie\s+jean|sinner|musetti|berrettini|paolini|alcaraz|djokovic|swiatek|sabalenka)\b"),
    ("Atletica", r"\b(?:atletica|fidal|diamond\s+league|cross|campestre|maratona|mezza\s+maratona|battocletti|tamberi|jacobs|furlani|100m|400m)\b"),
    ("Nuoto & Tuffi", r"\b(?:nuoto|tuffi|world\s+aquatics|vasca\s+corta|paltrinieri|ceccon|pilato|quadarella|martinenghi|pellacani|tocci)\b"),
    ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|federscherma|macchi|marini|errigo|volpi|favaretto)\b"),
    ("Sport Invernali", r"\b(?:sci\s+alpino|sci\s+di\s+fondo|biathlon|snowboard|freestyle|skicross|slittino|\bbob\b|skeleton|salto\s+con\s+gli\s+sci|combinata\s+nordica|tour\s+de\s+ski|quattro\s+trampolini|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|fischnaller|moioli|deromedis|pellegrino)\b"),
    ("Ciclismo", r"\b(?:ciclismo|ciclocross|giro\s+d['’]italia|tour\s+de\s+france|vuelta|pogacar|vingegaard|van\s+der\s+poel|ganna|casasola|federciclismo)\b"),
    ("Pattinaggio", r"\b(?:pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|ghiaccio|fisg|fontana|ghiott\w*|guignard)\b"),
    ("Arrampicata", r"\b(?:arrampicata|climbing|ifsc|boulder|lead|speed\s+climbing)\b"),
    ("Surf", r"\b(?:surf|surfing|wsl|fioravanti|pipe\s+masters)\b"),
    ("Sollevamento Pesi", r"\b(?:sollevamento\s+pesi|weightlifting|pesistica|fipe|pizzolato)\b"),
    ("Equitazione", r"\b(?:equitazione|dressage|salto\s+ostacoli|concorso\s+completo|fei\b|fise)\b"),
    ("Canottaggio", r"\b(?:canottaggio|canoa|rowing|kanu|fic\b)\b"),
    ("Vela", r"\b(?:vela|sailing|america['’]?s?\s+cup|luna\s+rossa|sailgp|tita|banti)\b"),
    ("Ginnastica", r"\b(?:ginnastica|artistica|ritmica|trampolino\s+elastico|farfalle|d['’]amato|villa|raffaeli)\b"),
    ("Tennistavolo", r"\b(?:tennistavolo|table\s+tennis|ping\s+pong|\bwtt\b|ittf|fitet)\b"),
]
MOTORI_SUBS = [
    ("Formula 1", r"\b(?:formula\s*1|\bf1\b|scuderia\s+ferrari|ferrari\s+f1|verstappen|hamilton|leclerc|antonelli|norris|mclaren|red\s+bull\s+racing)\b"),
    ("MotoGP", r"\b(?:motogp|moto\s*2|moto\s*3|bagnaia|marquez|ducati|aprilia|martin|acosta)\b"),
    ("Superbike", r"\b(?:superbike|wsbk|razgatlioglu|bulega|bautista)\b"),
    ("Dakar & Rally", r"\b(?:dakar|rally|wrc|rally\s+raid)\b"),
    ("Endurance & Altro", r"\b(?:wec\b|le\s+mans|indycar|formula\s*e|formula\s*2|\bf2\b|\bf3\b|dtm\b)\b"),
]
SQUADRA_SUBS = [
    ("Basket (Serie A & Eurolega)", r"\b(?:lba\b|serie\s*a\s+basket|lega\s+basket|eurolega|euroleague|italbasket|sisalclub|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|dinamo\s+sassari|brescia\s+basket|aquila\s+trento|trapani\s+shark|trieste|cremona|reggio\s+emilia|treviso|scafati|pistoia|cantu|udine)\b"),
    ("Pallavolo", r"\b(?:pallavolo|volley|superlega|serie\s*a1\s+(?:femminile|tigot|volley|fineco)|lvf\b|conegliano|perugia|civitanova|modena|piacenza|verona|scandicci|novara|chieri|egonu|antropova|velasco|de\s+giorgi|fipav)\b"),
    ("Pallanuoto", r"\b(?:pallanuoto|water\s*polo|pro\s+recco|an\s+brescia|rn\s+savona|settebello|setterosa|serie\s*a1\s+pallanuoto|len\s+champions)\b"),
    ("Pallamano", r"\b(?:pallamano|handball|serie\s*a\s+gold|ehf\s+(?:champions|european|euro)|ihf\b|figh\b|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano)\b"),
    ("Hockey su prato", r"\b(?:hockey\s+su\s+prato|field\s+hockey|fih\b|federhockey)\b"),
    ("Baseball", r"\b(?:baseball\s+(?:italiano|serie\s*a|nazionale)|serie\s*a\s+baseball|fibs\b|nazionale\s+italiana\s+baseball)\b"),
    ("Rugby", r"\b(?:rugby|italrugby|sei\s+nazioni|six\s+nations|serie\s*a\s*[eé]lite|urc\b|united\s+rugby|benetton\s+rugby|zebre|petrarca|rovigo|viadana|valorugby)\b"),
]


def _classify_sport_news(txt, feed_hint=None):
    low = _ascii_fold(txt)
    if US_LEAGUES_ONLY_RE.search(low) and not re.search(r"\b(?:eurolega|euroleague|lba|italbasket|serie\s*a\s+baseball|fibs)\b", low):
        return None, None
    if feed_hint is not None:
        macro, sub = feed_hint
        if macro == "🤝 Sport di Squadra":
            is_eurolega, is_it = bool(re.search(r"\b(?:eurolega|euroleague)\b", low)), _is_italia_news(txt)
            if sub == "Basket (Serie A & Eurolega)" and not (is_eurolega or is_it):
                return None, None
            if sub != "Basket (Serie A & Eurolega)" and _FOREIGN_CLUB_LEAGUE_RE.search(low) and not is_it:
                return None, None
        return macro, sub
    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low):
            is_eurolega, is_it = bool(re.search(r"\b(?:eurolega|euroleague)\b", low)), _is_italia_news(txt)
            if sub == "Basket (Serie A & Eurolega)":
                if not (is_eurolega or is_it):
                    return None, None
            else:
                if _FOREIGN_CLUB_LEAGUE_RE.search(low) and not is_it:
                    return None, None
                if not is_it and not re.search(r"\b(?:sei\s+nazioni|six\s+nations|superlega|serie\s*a1|urc\b)\b", low):
                    return None, None
            return "🤝 Sport di Squadra", sub
    for sub, pat in INDIVIDUALI_SUBS:
        if re.search(pat, low):
            return "🏅 Sport Individuali", sub
    for sub, pat in MOTORI_SUBS:
        if re.search(pat, low):
            return "🏎️ Motori", sub
    return None, None


def aggiorna_notizie_sport():
    now = _now_roma()
    print("🏆 Aggiorno Notizie Sportive...")
    rss_sport = [
        ("VolleyNews.it", "https://www.volleynews.it/feed/"), ("Sportando", "https://sportando.basketball/feed/"),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/"), ("OA Sport • Tennis", "https://www.oasport.it/category/tennis/feed/"),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/"), ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/"), ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/"),
        ("OA Sport • Motori", "https://www.oasport.it/category/motori/feed/"), ("OA Sport • Formula 1", "https://www.oasport.it/category/formula-1/feed/"),
        ("OA Sport • MotoGP", "https://www.oasport.it/category/motogp/feed/"), ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/"),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/"), ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/"),
        ("FormulaPassion", "https://www.formulapassion.it/feed"), ("Motorsport IT", "https://it.motorsport.com/rss/all/news/"),
    ]
    gn_queries = [
        ("GN Individuali-Olimpici", '(arrampicata OR surf OR pattinaggio OR judo OR taekwondo OR "sollevamento pesi" OR equitazione OR canottaggio OR vela OR ginnastica OR tennistavolo) (Italia OR azzurr OR Mondiale OR Europeo OR Coppa) when:14d'),
        ("GN Motori", '("Formula 1" OR MotoGP OR Superbike OR Dakar OR WEC OR WRC) (Ferrari OR Ducati OR Bagnaia OR Leclerc OR Verstappen OR Hamilton OR Antonelli) when:7d'),
        ("GN Squadra-IT", '(pallanuoto OR pallamano OR "hockey su prato" OR "Serie A baseball" OR FIBS OR "Serie A Elite" OR URC OR Eurolega OR "Serie A basket" OR LBA OR SisalClub) (Italia OR azzurr OR Virtus OR Olimpia OR Benetton OR Zebre OR finale OR vittoria) -NBA -MLB -ACB -BSL when:14d'),
        ("GN Basket IT & Eurolega", '(site:pianetabasket.com OR site:basketinside.com OR site:legabasket.it) (LBA OR "Serie A" OR SisalClub OR Eurolega OR Virtus OR Olimpia OR Reyer OR Derthona) -NBA -ACB -BSL when:7d'),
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
                it["_feed_src"], it["source"], it["_is_gn"] = src, (it["source"] or src), src.startswith("GN ")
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
        desc_c = _clean_rights_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if SPORT_NEWS_EXCL_RE.search(title):
            continue
        macro, sub = _classify_sport_news(f"{src_lbl} {full}", feed_hint=_RSS_FEED_CLASS_MAP.get(it.get("_feed_src", "")))
        if not macro:
            continue
        score = (0 if it.get("_is_gn") else 45) + (20 if len(desc_c) >= 60 else (10 if desc_c else 0)) + (15 if _is_italia_news(full) else 0)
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
    basket_only = [it for it in deduped if "Basket" in (it.get("sotto_categoria") or "")][:35]
    results = deduped[:90]
    _enrich_missing_summaries(results, max_fetch=22)
    _write_json_atomic(OUTPUT_NOTIZIE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    _write_json_atomic(OUTPUT_BASKET_IT, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only})
    print(f"🏆 Salvate {len(results)} notizie sportive in {OUTPUT_NOTIZIE}")


# ==============================================================================
# SEZIONE 3: CALCIOMERCATO
# ==============================================================================

MERCATO_KEEP_RE = re.compile(r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|prestit[oi]|rinnov[oi]|ufficial[ei]|firma\w*|contratto|offerta|clausola|rescission\w*|svincolat[oa]|here\s+we\s+go|affare\s+fatto|visite\s+mediche|done\s+deal|transfer|signing|scambio)\b", re.I)
MERCATO_SKIP_RE = re.compile(r"\b(?:espuls[oa]|espulsione|cartellino\s+rosso|pagelle|cronaca\s+(?:della\s+)?partita|risultato\s+finale|highlights|formazioni\s+ufficiali|probabili\s+formazioni|moviola|conferenza\s+stampa\s+post|infortunio\s+muscolare|instagram|facebook|tiktok|reels?|iscriviti\s+al\s+canale)\b", re.I)
MERCATO_OFFICIAL_RE = re.compile(r"(?:\bhere\s+we\s+go\b|\bdone\s+deal\b|\baffare\s+fatto\b|\bcomunicato\s+ufficiale\b|\b[èe]\s+ufficiale\b|\bufficiale\s*:|\bha\s+firmato\b|\bfirma\s+ufficiale\b|(?<!offerta\s)(?<!proposta\s)(?<!richiesta\s)(?<!bid\s)(?<!offer\s)\bufficiale\b)", re.I)
_SERIE_B_CLUBS_RE = re.compile(r"\b(?:serie\s*b(?:kt)?|palermo|sampdoria|sassuolo|pisa|spezia|cremonese|modena|bari|brescia|cesena|catanzaro|salernitana|frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza)\b", re.I)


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
    now, transl_cache = _now_roma(), _load_transl_cache()
    print("🔁 Aggiorno Calciomercato (SOLO Di Marzio, Nicolò Schira, Fabrizio Romano)...")
    sources = [
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed", False),
        ("GN Di Marzio", "https://news.google.com/rss/search?q=" + quote_plus('site:gianlucadimarzio.com (calciomercato OR ufficiale OR accordo OR prestito OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Schira", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira" OR site:nicoloschira.com) (calciomercato OR esclusiva OR ufficiale OR accordo OR contratto OR rinnovo) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Schira EN", "https://news.google.com/rss/search?q=" + quote_plus('("Nicolò Schira" OR "NicoSchira") (deal OR contract OR done OR signing OR transfer) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True),
        ("GN Fabrizio Romano IT", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" (calciomercato OR "here we go" OR accordo OR ufficiale OR trattativa OR prestito) when:7d') + "&hl=it&gl=IT&ceid=IT:it", True),
        ("GN Fabrizio Romano EN", "https://news.google.com/rss/search?q=" + quote_plus('"Fabrizio Romano" ("here we go" OR "done deal" OR exclusive OR signing OR transfer OR contract) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_http_text, u, None, 10, False): (src, is_gn) for src, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        src, is_gn = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["_orig_src"], it["_is_gn"] = src, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=7), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url or re.search(r"(?:instagram\.com|facebook\.com|tiktok\.com)/", url, re.I):
            continue
        title, _ = _strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        insider = _match_mercato_insider(url, it.get("source", "") or it.get("_orig_src", ""), title, desc)
        dt = _parse_pubdate(it.get("pub"))
        if not insider or dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = _clean_rights_desc(desc, title, insider, max_len=340)
        full_txt = f"{title} {desc_c}"
        if MERCATO_SKIP_RE.search(full_txt) or not MERCATO_KEEP_RE.search(full_txt):
            continue
        is_it = _looks_italian(title)
        cat = "✅ Ufficiale" if (MERCATO_OFFICIAL_RE.search(full_txt) and not re.search(r"\bofferta\s+ufficiale\b|\bproposta\s+ufficiale\b|\brichiesta\s+ufficiale\b", full_txt, re.I)) else ("🇮🇹 Serie A" if re.search(r"\b(?:juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|udinese|genoa|cagliari|verona|lecce|serie\s*a)\b", full_txt, re.I) else ("🇮🇹 Serie B" if _SERIE_B_CLUBS_RE.search(full_txt) else "🌍 Estero & Altri"))
        candidates.append({"titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url, "fonte": insider, "insider": insider, "categoria": cat, "italia": cat in ("🇮🇹 Serie A", "🇮🇹 Serie B", "✅ Ufficiale") and _is_italia_news(full_txt), "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_is_it_orig": is_it, "_toks": _title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: x["ts"], reverse=True)
    results, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(_jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 2 * 86400 for ot, ots in seen_toks):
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
    _enrich_missing_summaries(results, max_fetch=18, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    _write_json_atomic(OUTPUT_CALCIOMERCATO, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🔁 Salvate {len(results)} notizie Calciomercato in {OUTPUT_CALCIOMERCATO}")


# ==============================================================================
# SEZIONE 4 & 5: SPORT USA e FANTASY USA
# ==============================================================================

TRUSTED_USA_DOMAINS = {"espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com", "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "oasport.it"}
TRUSTED_FANTASY_DOMAINS = {"espn.com", "cbssports.com", "sports.yahoo.com", "rotowire.com", "fantasypros.com", "rotoballer.com", "nbcsports.com"}
FANTASY_KW_RE = re.compile(r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|rankings?|trade\s+value|buy\s+low|sell\s+high|injury\s+report|questionable|doubtful|lineup|roster|dynasty|ppr|drop|stash)\b", re.I)
BETTING_SPAM_RE = re.compile(r"\b(?:best\s+bets?|parlay|prop\s+bets?|picks?\s+and\s+predictions?|odds\b|promo\s+code|bonus\s+bet|same\s+game\s+parlay|draftkings|fanduel\s+promo|dfs\s+lineup)\b", re.I)
USA_QUALITY_BOOST_RE = re.compile(r"\b(?:playoff|clinches?|standings|bowl|world\s+juniors?|trade|injury|power\s+rankings?|takeaways|breakdown|mvp|all-star|christmas\s+day|preview|recap)\b", re.I)


def _categorizza_sport_usa(txt):
    low = _ascii_fold(txt)
    if re.search(r"\b(?:nfl|super\s+bowl|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|profootballtalk|carolina\s+panthers)\b", low):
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


def aggiorna_sport_usa():
    now, transl_cache = _now_roma(), _load_transl_cache()
    rss_usa = [
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL"),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA"),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL"),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB"),
        ("CBS Sports • NCAAF", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA"),
        ("Yahoo Sports • NFL", "https://sports.yahoo.com/nfl/rss/", "🏈 NFL"),
        ("Yahoo Sports • NBA", "https://sports.yahoo.com/nba/rss/", "🏀 NBA"),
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
    futs = {ex.submit(_http_text, u, None, 10, False): (src, ch) for src, u, ch in rss_usa}
    done, _ = concurrent.futures.wait(futs, timeout=32)
    for fut in done:
        src, ch = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"], it["_cat_hint"] = src, ch
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=7)
    candidates = []
    for it in raw_items:
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or not _trusted_source(it["url"], it["source"], TRUSTED_USA_DOMAINS):
            continue
        title, _ = _strip_outlet_suffix(it["title"])
        desc_c = _clean_rights_desc(it["desc"], title, it["source"], max_len=360)
        if BAD_NEWS_RE.search(title) or BETTING_SPAM_RE.search(title) or re.search(r"\b(?:fantasy|waiver|ppr|dfs)\b", title, re.I):
            continue
        cat = it.get("_cat_hint") or _categorizza_sport_usa(f"{title} {desc_c}")
        score = (15 if USA_QUALITY_BOOST_RE.search(f"{title} {desc_c}") else 0) + (20 if len(desc_c) >= 80 else (10 if desc_c else 0)) + (10 if _is_italia_news(f"{title} {desc_c}") else 0)
        candidates.append({"_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"], "categoria": cat, "italia": _is_italia_news(f"{title} {desc_c}"), "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_score": score, "_toks": _title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    picked, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(_jaccard(item["_toks"], ot) >= 0.55 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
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
        tr_t = t_raw if _looks_italian(t_raw) else _translate_rights_text(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or _looks_italian(d_raw)) else _translate_rights_text(d_raw, transl_cache)
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d, "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"], "italia": item["italia"], "data_str": item["data_str"], "ora_str": item["ora_str"], "ts": item["ts"], "lingua": "IT" if _looks_italian(t_raw) else "Tradotta IT"})
    _enrich_missing_summaries(results, max_fetch=22, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    _write_json_atomic(OUTPUT_SPORT_USA, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🇺🇸 Salvate {len(results)} notizie Sport USA in {OUTPUT_SPORT_USA}")


def _categorizza_fantasy_usa(txt, feed_cat=""):
    if feed_cat:
        return feed_cat
    low = _ascii_fold(txt)
    if re.search(r"\b(?:nfl|football|quarterback|\bqb\b|\brb\b|\bwr\b|\bte\b|\bppr\b|tight\s+end|wide\s+receiver|running\s+back|touchdown)\b", low):
        return "🏈 Fantasy NFL"
    if re.search(r"\b(?:nba|basketball|\bpg\b|\bsg\b|\bsf\b|\bpf\b|rebounds?|assists?|three-?pointer|points\s+league)\b", low):
        return "🏀 Fantasy NBA"
    if re.search(r"\b(?:mlb|baseball|pitcher|batter|homer|home\s+run|innings?|bullpen|shortstop|outfielder|closer)\b", low):
        return "⚾ Fantasy MLB"
    if re.search(r"\b(?:nhl|hockey|goalie|skater|power\s*play|hat\s+trick|defenseman)\b", low):
        return "🏒 Fantasy NHL"
    if re.search(r"\b(?:cfb|college\s+football|ncaa|heisman|bowl)\b", low):
        return "🎓 Fantasy CFB"
    return "🏈 Fantasy NFL"


def aggiorna_fantasy_usa():
    now, transl_cache = _now_roma(), _load_transl_cache()
    sources = [
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("CBS Fantasy NFL", "🏈 Fantasy NFL", "https://www.cbssports.com/rss/headlines/fantasy-football/", False),
        ("ESPN • NFL", "🏈 Fantasy NFL", "https://www.espn.com/espn/rss/nfl/news", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("GN Fantasy NFL", "🏈 Fantasy NFL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NFL ("start sit" OR waiver OR injury OR rankings OR sleeper OR "buy low") -odds -parlay when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NBA (waiver OR injury OR rankings OR sleeper OR stash) -odds -parlay when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=9)
    futs = {ex.submit(_http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=30)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"], it["_cat"], it["_is_gn"] = ((it["source"] or src) if is_gn else src), cat, is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=7)
    candidates = []
    for it in raw_items:
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or (it["_is_gn"] and not _trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS)):
            continue
        title, _ = _strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = _clean_rights_desc(it["desc"], title, it["source"], max_len=360)
        if BETTING_SPAM_RE.search(title) or (not it["_is_gn"] and it["source"] not in ("RotoBaller", "FantasyPros", "CBS Fantasy NFL") and not FANTASY_KW_RE.search(f"{title} {desc_c}")):
            continue
        low = _ascii_fold(f"{title} {desc_c}")
        cat = _categorizza_fantasy_usa(f"{title} {desc_c}", it["_cat"])
        score = (0 if it["_is_gn"] else 35) + (18 if re.search(r"\b(?:start\s*(?:/|and)?\s*sit|waiver|rankings?|injury\s+report|sleepers?|trade\s+value)\b", low) else 0) + (20 if len(desc_c) >= 70 else 0)
        candidates.append({"_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"], "categoria": cat, "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()), "_score": score, "_toks": _title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58]})

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    picked, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t or any(_jaccard(item["_toks"], ot) >= 0.55 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        picked.append(item)
        if len(picked) >= 45:
            break

    picked.sort(key=lambda x: x["ts"], reverse=True)
    results = []
    for item in picked:
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = _translate_rights_text(t_raw, transl_cache)
        tr_d = _translate_rights_text(d_raw, transl_cache) if d_raw else ""
        results.append({"titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d, "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"], "italia": False, "data_str": item["data_str"], "ora_str": item["ora_str"], "ts": item["ts"], "lingua": "Tradotta IT"})
    _enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    _write_json_atomic(OUTPUT_FANTASY_USA, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🎮 Salvate {len(results)} notizie Fantasy USA in {OUTPUT_FANTASY_USA}")


def main():
    t0 = time.monotonic()
    aggiorna_diritti_tv()
    aggiorna_sport_gratis()
    aggiorna_notizie_sport()
    aggiorna_calciomercato()
    aggiorna_sport_usa()
    aggiorna_fantasy_usa()
    print(f"✅ Sezioni extra completate in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
