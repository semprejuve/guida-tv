import concurrent.futures
import email.utils
import html as html_lib
import json
import os
import re
import threading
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

try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")

CACHE_TRANSL_FILE = "cache_traduzioni.json"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}
_THREAD_LOCAL = threading.local()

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

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "degli", "delle", "da", "dal", "in", "nel",
    "nella", "su", "con", "per", "tra", "che", "non", "una", "uno", "un", "alla", "sono", "come", "dove", "oggi",
    "diritti", "tv", "streaming", "gratis", "gratuito", "gratuita", "gratuitamente", "diretta", "chiaro", "partita",
    "partite", "guardare", "vedere", "accordo", "ufficiale", "nuovo", "nuova", "stagione", "trasmette",
    "the", "and", "for", "with", "from", "over", "after", "into", "will", "new", "how", "watch", "free", "live",
    "rights", "deal", "stream", "broadcast", "les", "des", "pour", "avec", "dans", "sur", "los", "las", "para",
    "por", "der", "die", "das", "und", "mit", "von", "secures", "wins", "signs", "lands",
}

BAD_TRANSL_CACHE_VALUES = {
    "la squadra", "francia occidentale", "televisione francese", "mercato del piede", "televisione avanzata",
    "oggi", "orologio multimediale sportivo", "circolo aziendale sportivo", "mondo dello sport",
    "notizie tv a banda larga", "lo sport illustrato", "televisione digitale", "il gruppo informatico",
}

OUTLET_TAIL_RE = re.compile(
    r"(?:sport\s*in\s*tv|sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|digital-?news(?:\.it)?|"
    r"calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl|digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|rmc\s*sport|"
    r"reuters|bbc|espn|yahoo\s+sports|2playbook|palco23|mundoplus|la\s+raz[oó]n|marca|diario\s+as|sport\.es|"
    r"mundo\s+deportivo|dazn\s+news|mkt\s*esportivo|m[áa]quina\s+do\s+esporte|sportico|front\s+office\s+sports|awful\s+announcing|"
    r"sports\s+media\s+watch|oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|rai\s*sport|ansa|coni|fisi|fidal|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|indian\s+television|sportsmint|profootballtalk|abema\s*times|"
    r"kompas|bolasport|detik|tribunnews|geo\s+super|ary\s+news|dawn|pptv|daily\s+star|channel\s*news\s*asia|cord\s*cutters|"
    r"isportconnect|sport\s+industry|broadcastpro|sportbuzzbusiness|mirror\s+us|empire\s+of\s+the\s+kop|suara\s+merdeka|"
    r"antenados\s+na\s+tv|dazn\s+notizie|footballr\.at|footballtransfers|livescore|caughtoffside|teamtalk)",
    re.I,
)

_NOISE_CREDIT_RE = re.compile(
    r"(?:\s*\(?(?:photo|foto|image|credit|via|credito)\s*(?:by|:)\s*[^)]{0,45}(?:getty\s+images?|imagn|reuters|cbs|usa\s+today)[^)]*\)?|"
    r"\s*[-–—|•]?\s*(?:getty\s+images?|nota\s+per\s+l['’]utente|credit\s*:|mandatory\s+credit).*$|"
    r"\s*(?:the\s+following\s+article|il\s+seguente\s+articolo|l['’]articolo|il\s+post|the\s+post)\s+.*?(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su|originally\s+appeared\s+on|è\s+apparso\s+originariamente\s+su)\s+[^.]{2,60}\.?|"
    r"\s*(?:abbonati\s+per\s+leggere|leggi\s+l['’]articolo\s+completo|iscriviti\s+alla\s+newsletter|subscribe\s+to\s+read|sign\s+up\s+for\s+our\s+newsletter).*$)",
    re.I,
)

# Glossario terminologico per evitare traduzioni letterali orrende
_GLOSSARY_PLACEHOLDERS = [
    ("__TOK_MCL__", r"\bMCL\b", "legamento collaterale mediale (MCL)"),
    ("__TOK_ACL__", r"\bACL\b", "legamento crociato anteriore (ACL)"),
    ("__TOK_LCL__", r"\bLCL\b", "legamento collaterale laterale (LCL)"),
    ("__TOK_PCL__", r"\bPCL\b", "legamento crociato posteriore (PCL)"),
    ("__TOK_OFF_IR__", r"\boff\s+(?:the\s+)?injury\s+report\b", "disponibile (fuori dal report infortuni)"),
    ("__TOK_IR__", r"\binjured\s+reserve\b", "lista infortunati (IR)"),
    ("__TOK_DTD__", r"\bday-?to-?day\b", "valutato giorno per giorno"),
    ("__TOK_BACK__", r"\(\s*back\s*\)", "(schiena)"),
    ("__TOK_TRDL__", r"\btrade\s+deadline\b", "scadenza scambi (trade deadline)"),
    ("__TOK_BLOCKB__", r"\bblockbuster\s+trade\b", "maxi-scambio"),
    ("__TOK_HOTSEAT__", r"\bon\s+the\s+hot\s+seat\b", "a rischio esonero"),
    ("__TOK_POWERRK__", r"\bpower\s+rankings?\b", "classifica di forza (Power Rankings)"),
    ("__TOK_WAIVER__", r"\bwaiver\s+wire\b", "lista svincolati (waiver wire)"),
    ("__TOK_STARTSIT__", r"\bstart\s*(?:/|and|'em,?\s*sit\s*'em)\s*sit\b|\bstart\s*'em,?\s*sit\s*'em\b", "da schierare / lasciare in panchina"),
    ("__TOK_DST__", r"\bD/ST\b", "difesa/special team (D/ST)"),
    ("__TOK_FTA__", r"\bfree-?to-?air\b", "in chiaro"),
    ("__TOK_MEDIAR__", r"\bmedia\s+rights\b", "diritti TV e media"),
    ("__TOK_BRDR__", r"\bbroadcast(?:ing)?\s+rights\b", "diritti televisivi"),
    ("__TOK_RIGHTSD__", r"\brights\s+deal\b", "accordo sui diritti TV"),
]

FREE_PROG_KW_RE = re.compile(
    r"(?:\b(?:gratis|gratuit[oaie]?|gratuitement|en\s+abierto|in\s+chiaro|kostenlos|frei\s+empfangbar|"
    r"free-?to-?air|free\s+to\s+(?:watch|stream)|watch\s+free|stream\s+free|live\s+free|for\s+free|\bfree\b|"
    r"en\s+clair|gr[áa]tis|de\s+gra[çc]a|em\s+aberto|sin\s+coste|sin\s+pago|no\s+subscription|ao\s+vivo|"
    r"siaran\s+langsung|tayang\s+gratis|nonton\s+gratis|tanpa\s+langganan|live\s+on\s+youtube|jadwal\s+siaran|"
    r"en\s+vivo|en\s+directo|streaming\s+gratis|libre|gratis\s+ver)\b|"
    r"無料|生中継|ฟรี|ดูฟรี|ถ่ายทอดสด|무료|무료\s*중계)",
    re.I,
)

NOT_FREE_TV_RE = re.compile(
    r"(?:\[\s*dazn\s*/\s*free\s*\]|\*{2,}|steady\.page|36kr|abvmucet|demokratis\.co\.id|beritajejaring|cwibc\.co\.id|懂球帝|"
    r"\b(?:free\s+(?:agenc|agent|throw|kick|practice|transfer|hit|agency|trial)|prova\s+gratuit\w*|"
    r"prueba\s+gratuit\w*|essai\s+gratuit|gratis\s+test\w*|kostenlos\s+testen|free\s+trial|duty\s*free|tax\s*free|"
    r"injury[- ]free|spoiler[- ]free|tuition[- ]free|scholarship|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|"
    r"bonus\s+bet|betting\s+promo|sportsbook|odds\b|parlay|best\s+bets|casino|bet365|betmgm|bwin|snai|sisal|goldbet|"
    r"draftkings|fanduel|rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|vipbox|totalsportek|livetv\.sx)\b)",
    re.I,
)

BIG_COMP_RE = re.compile(
    r"\b(?:premier\s+league|liga\s+endesa|acb|fa\s+cup|nba|nfl|nhl|mlb|serie\s*[ab]|bundesliga|laliga|ligue\s*1|"
    r"eredivisie|champions\s+league|europa\s+league|cl[áa]sico|saudi\s+pro|liga\s+mx|concacaf|copa\s+do\s+brasil|hypermotion|shopee\s+cup)\b",
    re.I,
)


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
            r = sess.get(url, headers=cffi_hdrs, timeout=timeout, allow_redirects=True)
            if r.status_code not in (403, 500, 502, 503, 504):
                return r
        except Exception:
            pass
    sess = getattr(_THREAD_LOCAL, "req_sess", None)
    if sess is None:
        sess = requests.Session()
        _THREAD_LOCAL.req_sess = sess
    return sess.get(url, headers=hdrs, timeout=timeout, allow_redirects=True)


def write_json_atomic(path, payload):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def now_roma():
    return datetime.now(TZ_ROMA)


def is_italia_news(txt):
    return bool(_ITALIA_HIGHLIGHT_RE.search(txt or ""))


def http_text(url, headers=None, timeout=12, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def decode_gn_url(url):
    """Risolve gli URL opachi news.google.com/rss/articles/... quando googlenewsdecoder è installato."""
    if not url or "news.google.com" not in url:
        return url
    if gnewsdecoder is None:
        return url
    try:
        res = gnewsdecoder(url, interval=0.1)
        if isinstance(res, dict) and res.get("status") and res.get("decoded_url"):
            dec = str(res["decoded_url"]).strip()
            if dec.startswith("http") and "news.google.com" not in dec:
                return dec
    except Exception:
        pass
    return url


def trusted_source(url_or_dom, src_lbl, domain_set):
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


def clean_html(txt):
    if not txt:
        return ""
    s = BeautifulSoup(str(txt), "html.parser").get_text(" ", strip=True) if ("<" in str(txt) and ">" in str(txt)) else str(txt)
    return re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s+", " ", html_lib.unescape(s)).strip())


def ascii_fold(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch)).lower()


def title_tokens(txt):
    return {w for w in re.findall(r"[a-z0-9]{3,}", ascii_fold(txt)) if w not in _STOPWORDS}


def jaccard(a, b):
    return (len(a & b) / float(len(a | b))) if (a and b) else 0.0


def strip_outlet_suffix(title, is_gn=False):
    t = re.sub(r"\s+", " ", html_lib.unescape(title or "")).strip()
    t = _NOISE_CREDIT_RE.sub("", t).strip()
    t = re.sub(r"\s*[-–—]\s*(?:X|Twitter)\s*$", "", t, flags=re.I).strip()
    for sep in (" - ", " | ", " – ", " — "):
        if sep in t:
            head, tail = t.rsplit(sep, 1)
            tail_c = tail.strip().rstrip("-–—|•")
            if len(head.strip()) >= 16 and 2 <= len(tail_c) <= 45 and (OUTLET_TAIL_RE.search(tail_c) or (is_gn and len(tail_c.split()) <= 5)):
                return head.strip(), tail_c
    return t, ""


def load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                return {
                    k.strip(): html_lib.unescape(v.strip())
                    for k, v in d.items()
                    if isinstance(k, str) and isinstance(v, str) and len(k.strip()) >= 15 and v.strip().lower() not in BAD_TRANSL_CACHE_VALUES
                }
        except Exception:
            pass
    return {}


def save_transl_cache(cache):
    try:
        if len(cache) > 6000:
            cache = dict(list(cache.items())[-4200:])
        write_json_atomic(CACHE_TRANSL_FILE, cache)
    except Exception:
        pass


def looks_italian(text):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return False
    # Qualsiasi alfabeto non latino non è italiano
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff\u0600-\u06ff]", txt):
        return False
    low = f" {ascii_fold(txt)} "
    # Se contiene stopword tipiche EN/FR/ES/PT/DE non è italiano!
    foreign_hits = sum(1 for w in (
        " the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " free ",
        " stream ", " extends ", " renews ", " matches ", " week ", " start ", " rankings ", " injury ", " trade ",
        " derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " abierto ", " gratis ", " hoy ", " donde ", " ver ",
        " direitos ", " transmissao ", " aberto ", " nao ", " pela ", " pelo ", " com ", " hoje ", " assistir ", " ao vivo ", " liberar ", " libera ", " grade ",
        " droits ", " diffusion ", " chaine ", " clair ", " gratuit ", " gratuitement ", " des ", " les ", " dans ", " pour ", " avec ", " sur ", " off ", " s'offre ", " offre ", " evenement ", " suivre ",
        " ubertragungsrechte ", " fernsehrechte ", " sichert ", " fur ", " kostenlos ", " spiel ", " heute ", " quoten ", " und ", " mit ", " der ", " die ", " das ",
        " tayang ", " siaran ", " langsung ", " jadwal ", " nonton ", " hari ", " ini ",
    ) if w in low)
    if foreign_hits >= 1:
        return False
    it_hits = sum(1 for w in (
        " il ", " lo ", " gli ", " le ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ",
        " che ", " non ", " piu ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ",
        " vendita ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " diretta ", " squadra ", " sfida ",
        " contro ", " campionato ", " giornata ", " partita ",
    ) if w in low)
    return it_hits >= 2


def translate_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    pre = txt[:950]
    used = []
    for tok, pat, repl in _GLOSSARY_PLACEHOLDERS:
        if re.search(pat, pre, re.I):
            pre = re.sub(pat, tok, pre, flags=re.I)
            used.append((tok, repl))
    raw = http_text(
        f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(pre)}",
        timeout=6,
        impersonate=False,
    )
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


def parse_pubdate(s):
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


def extract_rss_items(xml_text):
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
                title = clean_html(ch.text)
            elif t in ("description", "encoded", "summary", "content") and ch.text:
                cand = clean_html(ch.text)
                if len(cand) > len(desc):
                    desc = cand
            elif t == "link" and (ch.attrib.get("href") or ch.text) and (not link or ch.attrib.get("rel", "alternate") == "alternate"):
                link = (ch.attrib.get("href") or ch.text or "").strip()
            elif t in ("pubdate", "date", "published", "updated") and ch.text and not pub:
                pub = ch.text.strip()
            elif t == "source" and ch.text:
                source, source_url = clean_html(ch.text), (ch.attrib.get("url") or "").strip()
        if title and link:
            items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": source, "source_url": source_url})
    return items


def _fetch_article_preview(url, timeout=6):
    """Risolve eventuali link Google News e prende og:description o il primo vero paragrafo <p>."""
    if not url or not url.startswith("http"):
        return "", url
    real_url = decode_gn_url(url)
    if not real_url or "news.google.com" in real_url:
        return "", url
    html = http_text(real_url, timeout=timeout, impersonate=True)
    if not html:
        return "", real_url
    try:
        sp = BeautifulSoup(html[:140000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = clean_html(meta.get("content"))
                if len(val) >= 55 and not re.search(r"cookie|privacy|javascript|accedi|abbonati", val, re.I):
                    return ((val[:357].rsplit(" ", 1)[0] + "...") if len(val) > 360 else val), real_url
        for p in sp.find_all("p"):
            txt = clean_html(p.get_text(" ", strip=True))
            if len(txt) >= 75 and not re.search(r"cookie|privacy|all rights reserved|riproduzione riservata|©|newsletter|abbonati", txt, re.I):
                return ((txt[:357].rsplit(" ", 1)[0] + "...") if len(txt) > 360 else txt), real_url
    except Exception:
        pass
    return "", real_url


def clean_desc(desc, title, src_lbl, max_len=360):
    d = _NOISE_CREDIT_RE.sub("", html_lib.unescape(desc or "").strip()).strip()
    d = re.sub(r"\s*\[(?:\.\.\.|…)\]\s*$", "", d).strip()
    if not d:
        return ""
    # Blocca riassunti che sono solo il nome della testata o 1-4 parole (es. "DAZN", "Sports Media Watch")
    d_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(d))
    s_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(src_lbl))
    if (s_fold and d_fold == s_fold) or (s_fold and len(d) <= len(src_lbl) + 8 and s_fold in d_fold):
        return ""
    if len(d.split()) <= 5 or OUTLET_TAIL_RE.fullmatch(d.strip(" .|-–—")):
        return ""
    if ascii_fold(d).startswith(ascii_fold(title)[:min(32, len(title))]):
        d = d[len(title):].strip(" -–—:.")
    # Rimuove ripetizione finale del nome sito
    for sep in (" - ", " | ", " • "):
        if sep in d:
            h, t = d.rsplit(sep, 1)
            if len(h) >= 40 and OUTLET_TAIL_RE.search(t):
                d = h.strip()
    if len(d.split()) <= 5:
        return ""
    return (d[:max_len - 3].rsplit(" ", 1)[0] + "...") if len(d) > max_len else d


def enrich_missing_summaries(results, max_fetch=30, transl_cache=None):
    """Scarica l'anteprima reale per TUTTI gli articoli con riassunto mancante o corto (anche da Google News!)."""
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 45 and it.get("url")][:max_fetch]
    if not missing:
        return
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_fetch_article_preview, it["url"], 6): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        it = futs[fut]
        try:
            raw_desc, real_url = fut.result()
            if real_url and real_url.startswith("http") and "news.google.com" not in real_url:
                it["url"] = real_url
            desc = clean_desc(raw_desc or "", it.get("titolo", ""), it.get("fonte", ""), max_len=360)
            if desc:
                if transl_cache is not None and not looks_italian(desc):
                    desc = translate_text(desc, transl_cache)
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


def dedup_translated(items, *, sim_thr=0.46, window_days=7):
    """Deduplica DOPO la traduzione italiana così la stessa notizia in EN/FR/ES/PT/IT diventa 1 sola card."""
    picked, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in items:
        u = item.get("url") or ""
        t_it = item.get("titolo") or ""
        t_norm = re.sub(r"[^a-z0-9]", "", ascii_fold(t_it))[:56]
        toks = title_tokens(t_it)
        if u in seen_u or (t_norm and t_norm in seen_t):
            continue
        if len(toks) >= 2 and any(
            jaccard(toks, ot) >= sim_thr and abs(ots - item["ts"]) <= window_days * 86400
            for ot, ots in seen_toks
        ):
            continue
        seen_u.add(u)
        if t_norm:
            seen_t.add(t_norm)
        seen_toks.append((toks, item["ts"]))
        picked.append(item)
    return picked


def run_gn_news_section(
    *,
    label,
    output_file,
    queries,
    sport_re,
    kw_re=FREE_PROG_KW_RE,
    block_re=NOT_FREE_TV_RE,
    days=18,
    max_items=50,
    enrich_max=28,
    default_ita=False,
    extra_rss=None,
    sim_thr=0.46,
):
    """Helper riutilizzabile: traduce PRIMA di deduplicare ed estrae anteprime reali."""
    now = now_roma()
    transl_cache = load_transl_cache()
    print(f"{label} -> aggiorno {output_file}...")

    all_calls = [(cat, u, ch_hint, True) for cat, u, ch_hint in queries]
    if extra_rss:
        all_calls += [(cat, u, ch_hint, False) for cat, u, ch_hint in extra_rss]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (cat, ch_hint, is_gn) for cat, u, ch_hint, is_gn in all_calls}
    done, _ = concurrent.futures.wait(futs, timeout=40)
    for fut in done:
        cat, ch_hint, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_cat"] = cat
                it["_ch_hint"] = ch_hint
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=days), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", True))
        src_lbl = html_lib.unescape(it.get("source", "") or tail or it["_cat"]).strip().rstrip("-–—|• ")
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if block_re and block_re.search(f"{full} {url} {src_lbl}"):
            continue
        if kw_re and not kw_re.search(full):
            continue
        if sport_re and not sport_re.search(full):
            continue
        is_it = looks_italian(title)
        score = (0 if it.get("_is_gn") else 45) + (20 if BIG_COMP_RE.search(full) else 0) + (15 if len(desc_c) >= 50 else 0) + (10 if is_it else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": it["_cat"],
            "canali": [it["_ch_hint"]],
            "italia": default_ita or is_italia_news(f"{full} {it['_cat']}"),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if is_it else "Tradotta IT",
            "_score": score,
            "_is_it_orig": is_it,
        })

    # Pre-filtro rapido URL e ordinamento per qualità/data
    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    seen_raw_u = set()
    pre = []
    for c in candidates:
        if c["url"] in seen_raw_u:
            continue
        seen_raw_u.add(c["url"])
        pre.append(c)
        if len(pre) >= max_items * 2:
            break

    # Traduce PRIMA così la deduplica elimina anche le stesse notizie uscite in lingue diverse!
    translated = []
    for item in pre:
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        translated.append(item)

    deduped = dedup_translated(translated, sim_thr=sim_thr, window_days=5)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in deduped[:max_items]]

    enrich_missing_summaries(results, max_fetch=enrich_max, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(output_file, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"{label} -> salvate {len(results)} news in {output_file}")
