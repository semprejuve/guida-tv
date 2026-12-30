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

try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")

CACHE_TRANSL_FILE = "cache_traduzioni.json"
CACHE_PREVIEW_FILE = "cache_url_preview.json"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}
_THREAD_LOCAL = threading.local()
_PREVIEW_LOCK = threading.Lock()
_DECODE_SEMAPHORE = threading.Semaphore(2)  # Evita HTTP 429 su Google News

_ITALIA_HIGHLIGHT_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|fip\b|fis\b|fci\b|fise\b|"
    r"fijlkam|fitet|fipe|fic\b|federnuoto|federscherma|federhandball|federugby|federciclismo|f\.i\.n\.|fir\b|figh\b|fibs\b|fih\b|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|corriere\s+dello\s+sport|lba|lbatv|superlega|settebello|setterosa|"
    r"italrugby|italbasket|italvolley|italnuoto|nazionale\s+italiana|"
    r"juventus|juve|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|genoa|cagliari|udinese|"
    r"verona|lecce|pisa|palermo|sampdoria|sassuolo|spezia|cremonese|modena|bari|brescia|cesena|catanzaro|salernitana|"
    r"frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza|scafati|pistoia|cant[ùu]|"
    r"virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|dinamo\s+sassari|aquila\s+trento|trento|"
    r"varese|trieste|trapani|cremona|reggio\s+emilia|treviso|udine|benetton|zebre|petrarca|rovigo|viadana|valorugby|"
    r"conegliano|scandicci|novara|chieri|civitanova|lube|perugia|piacenza|vero\s+volley|millenium|"
    r"pro\s+recco|an\s+brescia|rn\s+savona|savona|posillipo|ortigia|de\s+akker|sis\s+roma|ekipe|"
    r"cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano|"
    r"bolzano|ancona|montichiari|bormio|cortina|firenze|milano|genova|bergamo|pisano|trentino|friulano|carrarino|lucano|romagnolo|"
    r"sinner|musetti|berrettini|paolini|errani|cobolli|cocciaretto|nardi|maestrelli|goggia|brignone|trocker|paris|vinatzer|"
    r"giacomel|vittozzi|wierer|pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|crippa|tamberi|jacobs|furlani|"
    r"paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|tocci|"
    r"egonu|antropova|velasco|de\s+giorgi|fioravanti|macchi|marini|errigo|volpi|favaretto|casasola|viezzi|pozzovivo|"
    r"dell['’]aquila|simone\s+alessio|bonicelli|casadei|banchero|fontecchio|antonelli|bagnaia|gabarrini|ducati|aprilia)\b",
    re.I,
)

# Check più severo per bandierina Italia su articoli esteri (evita falsi positivi quando "Italia" è citata di passaggio)
_ITALIA_STRONG_RE = re.compile(
    r"\b(?:azzurr[oaie]|italia(?:n[oaie])?\s+(?:vince|batte|conquista|vola|punta|domina|chiude|scende|torna|sfida|alla|ai|nel|al)|"
    r"l['’]italia|italia\s+team|nazionale\s+italiana|settebello|setterosa|italrugby|italbasket|italvolley|italnuoto|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa\s+italiana|lba|lbatv|superlega|serie\s*a\s+gold|serie\s*a\s*[eé]lite|"
    r"fidal|fisi|federnuoto|federscherma|federhandball|federugby|federciclismo|fci|fipav|fip|figh|fir|fibs|fisg|coni|"
    r"sinner|musetti|berrettini|paolini|errani|cobolli|cocciaretto|nardi|maestrelli|goggia|brignone|trocker|paris|vinatzer|"
    r"giacomel|vittozzi|wierer|pellegrino|fischnaller|moioli|deromedis|battocletti|crippa|tamberi|jacobs|furlani|"
    r"paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|egonu|antropova|macchi|marini|"
    r"errigo|volpi|favaretto|casasola|viezzi|pozzovivo|dell['’]aquila|simone\s+alessio|bonicelli|casadei|antonelli|bagnaia|"
    r"ducati|aprilia|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|cant[ùu]|pistoia|trieste|reggio\s+emilia|"
    r"benetton\s+rugby|zebre|pro\s+recco|an\s+brescia|rn\s+savona|vero\s+volley|millenium\s+brescia|conegliano|scandicci|perugia|civitanova|"
    r"juventus|juve|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|genoa|cagliari|udinese|verona|lecce|pisa|sampdoria|mantova|palermo|monza)\b",
    re.I,
)

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "degli", "delle", "da", "dal", "in", "nel",
    "nella", "su", "con", "per", "tra", "che", "non", "una", "uno", "un", "alla", "sono", "come", "dove", "oggi",
    "diritti", "tv", "streaming", "gratis", "gratuito", "gratuita", "gratuitamente", "diretta", "chiaro", "partita",
    "partite", "guardare", "vedere", "accordo", "ufficiale", "nuovo", "nuova", "stagione", "trasmette",
    "the", "and", "for", "with", "from", "over", "after", "into", "will", "new", "how", "watch", "free", "live",
    "rights", "deal", "stream", "broadcast", "les", "des", "pour", "avec", "dans", "sur", "los", "las", "para",
    "por", "der", "die", "das", "und", "mit", "von", "secures", "wins", "signs", "lands", "says", "report", "reportedly",
}

BAD_TRANSL_CACHE_VALUES = {
    "la squadra", "francia occidentale", "televisione francese", "mercato del piede", "televisione avanzata",
    "oggi", "orologio multimediale sportivo", "circolo aziendale sportivo", "mondo dello sport",
    "notizie tv a banda larga", "lo sport illustrato", "televisione digitale", "il gruppo informatico",
}

OUTLET_TAIL_RE = re.compile(
    r"(?:sport\s*in\s*tv|sport\s*in\s*media|sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|digital-?news(?:\.it)?|"
    r"calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl|digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|rmc\s*sport|"
    r"reuters|bbc|espn|yahoo\s+sports|the\s+athletic|hoops\s+rumors|2playbook|palco23|mundoplus|la\s+raz[oó]n|marca|diario\s+as|sport\.es|"
    r"mundo\s+deportivo|dazn\s+news|mkt\s*esportivo|m[áa]quina\s+do\s+esporte|sportico|front\s+office\s+sports|awful\s+announcing|"
    r"sports\s+media\s+watch|sports\s+video\s+group|telecompaper|sat\s*kurier|totaal\s*tv|"
    r"oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|rai\s*sport|ansa|coni|fisi|fidal|fin\b|federnuoto|on\s*rugby|federhandball|federscherma|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|matteo\s+moretto|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|fftoday|indian\s+television|sportsmint|profootballtalk|abema\s*times|"
    r"kompas|bolasport|detik|tribunnews|geo\s+super|ary\s+news|dawn|pptv|daily\s+star|channel\s*news\s*asia|cord\s*cutters|"
    r"isportconnect|sport\s+industry|broadcastpro|sportbuzzbusiness|mirror\s+us|empire\s+of\s+the\s+kop|suara\s+merdeka|"
    r"antenados\s+na\s+tv|dazn\s+notizie|footballr\.at|footballtransfers|livescore|caughtoffside|teamtalk|the\s+scottish\s+sun|sbk)",
    re.I,
)

# Rimozione aggressiva di crediti fotografici Getty/IMAGN/Reuters e boilerplate articoli
_PHOTO_DATELINE_RE = re.compile(
    r"^(?:\s*\([^)]{0,120}(?:getty|imagn|icon\s+sportswire|reuters|ap\s+photo)[^)]{0,80}\)\s*\|?\s*(?:getty\s+images|imagn\s+images|icon\s+sportswire|reuters(?:\s+connect)?)?\s*)?"
    r"(?:mandatory\s+credit\s*:[^|]{0,120}\|\s*[^.]{0,60}\s+)?"
    r"(?:[A-Z][A-Z\s.,'-]{2,35}-\s*(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUN(?:E)?|JUL(?:Y)?|AUG(?:UST)?|SEP(?:TEMBER)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)\s+\d{1,2}(?:,\s*\d{4})?\s*:\s*)?"
    r"(?:.{0,380}?NOTE\s+TO\s+USER\s*:.*?(?:terms\s+and\s+conditions(?:\s+of\s+(?:the\s+)?(?:getty(?:\s+images)?|[^.]{0,30}))?\.{0,3}|consenting\s+to[^.]{0,60}\.{0,3}|$))?",
    re.I | re.S,
)

_NOISE_CREDIT_RE = re.compile(
    r"(?:\s*\(?(?:photo|foto|image|credit|via|credito)\s*(?:by|obbligatorio|:)\s*[^)|]{0,90}(?:getty\s+images?|imagn|reuters|cbs|usa\s+today|icon\s+sportswire|ap\s+photo)[^)|]*\)?|"
    r"\s*\|\s*(?:getty\s+images?|imagn\s+images?|icon\s+sportswire|usa\s+today\s+network)[^.]{0,60}|"
    r"\s*(?:the\s+following\s+article|il\s+seguente\s+articolo|l['’]articolo|il\s+post|the\s+post)\s+.*?(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su|originally\s+appeared\s+on|[èe]\s+apparso\s+originariamente\s+su)\s+[^.]{2,60}\.?|"
    r"\s*(?:originally\s+appeared\s+on|apparso\s+originariamente\s+su)\s+[A-Za-z0-9\s.'&-]{2,40}|"
    r"\s*(?:abbonati\s+per\s+leggere|leggi\s+l['’]articolo\s+completo|iscriviti\s+alla\s+newsletter|subscribe\s+to\s+read|sign\s+up\s+for\s+our\s+newsletter|this\s+content\s+is\s+for\s+members\s+only).*$)",
    re.I,
)

# Glossario terminologico + protezione franchigie USA (token opachi ZXQ* mai alterati da Google Translate!)
_PROTECT_TERMS = [
    # Termini medici & fantasy / USA
    (r"\boff\s+(?:the\s+)?injury\s+report\b", "disponibile (fuori dal report infortuni)"),
    (r"\binjured\s+reserve\b", "lista infortunati (IR)"),
    (r"\bMCL\b", "MCL (legamento collaterale mediale)"),
    (r"\bACL\b", "ACL (legamento crociato anteriore)"),
    (r"\bLCL\b", "LCL (legamento collaterale laterale)"),
    (r"\bPCL\b", "PCL (legamento crociato posteriore)"),
    (r"\bday-?to-?day\b", "valutato giorno per giorno"),
    (r"\bblockbuster\s+trade\b", "maxi-scambio"),
    (r"\bmock\s+trade\b", "ipotesi di scambio"),
    (r"\btrade\s+deadline\b", "trade deadline"),
    (r"\bon\s+the\s+hot\s+seat\b", "a rischio esonero"),
    (r"\bpower\s+rankings?\b", "Power Rankings"),
    (r"\bwaiver\s+wire\s+pickups?\b", "obiettivi al waiver wire"),
    (r"\bwaiver\s+wire\b", "waiver wire"),
    (r"\bwho\s+should\s+i\s+start\b", "chi schierare"),
    (r"\bmust-?sit\b", "da lasciare in panchina"),
    (r"\bmust-?start\b", "titolare fisso"),
    (r"\bmust-?add\b", "priorità al waiver wire"),
    (r"\bstart\s*(?:/|and)\s*sit\b|\bstart\s*'em,?\s*sit\s*'em\b", "Start/Sit"),
    (r"\blineup\s+landmines?\b", "rischi di formazione"),
    (r"\blineup\s+busts?\b", "delusioni da evitare"),
    (r"\bhandcuff\s+rankings?\b", "classifica riserve (handcuff)"),
    (r"\bhandcuffs?\b", "riserva (handcuff)"),
    (r"\bcut\s+list\b", "lista tagli (Cut List)"),
    (r"\bbench\s+stash(?:es)?\b", "colpo in panchina"),
    (r"\bsleepers?\b", "scommesse (sleeper)"),
    (r"\bstreamers?\b", "streamer"),
    (r"\bsuperflex\b", "Superflex"),
    (r"\bhalf[\s-]ppr\b", "Half-PPR"),
    (r"\bfull[\s-]ppr\b", "Full-PPR"),
    (r"\bPPR\b", "PPR"),
    (r"\bFAAB\b", "FAAB"),
    (r"\bD/ST\b", "D/ST (difesa/special team)"),
    (r"\bbuy\s+low\b", "buy-low"),
    (r"\bsell\s+high\b", "sell-high"),
    (r"\bplay-?in\b", "Play-In"),
    (r"\bfield\s+goals?\b", "field goal"),
    (r"\btouchdowns?\b", "touchdown"),
    (r"\bpick-?six\b", "pick-six"),
    (r"\bsacks\b", "sack"),
    (r"\bsack\b", "sack"),
    (r"\bfumbles?\b", "fumble"),
    (r"\bdynasty\b", "Dynasty"),
    (r"\bplayoff\s+picture\b", "quadro playoff"),
    (r"\bclinch(?:ed|es|ing)?\b", "qualificazione playoff"),
    (r"\(\s*back\s*\)", "(schiena)"),
    # Diritti TV
    (r"\bfree-?to-?air\b", "in chiaro"),
    (r"\bmedia\s+rights\b", "diritti TV e media"),
    (r"\bbroadcast(?:ing)?\s+rights\b", "diritti televisivi"),
    (r"\brights\s+deal\b", "accordo sui diritti TV"),
    (r"\bFAST\s+channel\b", "canale FAST"),
    # Protezione nomi franchigie USA (NFL / NBA / MLB / NHL) per evitare "Conti", "Caricatori", "Lupi di legname"
    (r"\b(?:49ers|Bills|Chargers|Commanders|Wizards|Warriors|Timberwolves|Bulls|Nets|Bucks|Giants|Saints|Bears|Lions|"
     r"Cowboys|Ravens|Steelers|Browns|Raiders|Packers|Jets|Chiefs|Seahawks|Rams|Cardinals|Panthers|Falcons|Buccaneers|"
     r"Eagles|Jaguars|Colts|Titans|Texans|Vikings|Bengals|Broncos|Dolphins|Patriots|"
     r"Thunder|Spurs|Knicks|Celtics|Lakers|Sixers|76ers|Clippers|Suns|Mavericks|Mavs|Rockets|Pelicans|Heat|Magic|"
     r"Cavaliers|Cavs|Nuggets|Jazz|Kings|Hawks|Raptors|Trail\s+Blazers|Blazers|Grizzlies|Pistons|Pacers|Hornets|"
     r"Maple\s+Leafs|Oilers|Canucks|Flames|Bruins|Sabres|Kraken|Red\s+Wings|Blackhawks|Penguins|Capitals|Avalanche|"
     r"Yankees|Dodgers|Padres|Cubs|Phillies|Braves|Mets|Astros|Red\s+Sox|White\s+Sox|Blue\s+Jays|Orioles|Mariners)\b", None),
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
    r"(?:\[\s*dazn\s*/\s*free\s*\]|~\!\(|LIVE@FREE|\*{2,}|steady\.page|36kr|abvmucet|demokratis\.co\.id|beritajejaring|cwibc\.co\.id|懂球帝|"
    r"\b(?:free\s+(?:agenc|agent|throw|kick|practice|transfer|hit|agency|trial|bets?)|prova\s+gratuit\w*|"
    r"prueba\s+gratuit\w*|essai\s+gratuit|gratis\s+test\w*|kostenlos\s+testen|free\s+trial|duty\s*free|tax\s*free|"
    r"injury[- ]free|spoiler[- ]free|tuition[- ]free|scholarship|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|"
    r"bonus\s+bet|betting\s+promo|sportsbook|odds\b|parlay|best\s+bets|casino|bet365|betmgm|bwin|snai|sisal|goldbet|"
    r"draftkings|fanduel|sbk\b|bet\s*£?\d+|£\s*\d+\s+in\s+(?:football\s+)?free\s+bets|"
    r"rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|vipbox|totalsportek|livetv\.sx)\b)",
    re.I,
)

BIG_COMP_RE = re.compile(
    r"\b(?:premier\s+league|liga\s+endesa|acb|fa\s+cup|nba|nfl|nhl|mlb|serie\s*[ab]|bundesliga|laliga|ligue\s*1|"
    r"eredivisie|champions\s+league|europa\s+league|cl[áa]sico|saudi\s+pro|liga\s+mx|concacaf|copa\s+do\s+brasil|hypermotion|shopee\s+cup)\b",
    re.I,
)

_CONSENT_HOST_RE = re.compile(r"(?:news\.google\.com|consent\.google\.|accounts\.google\.|privacy\.|cookie)", re.I)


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


def is_italia_news(txt, strict=False):
    pat = _ITALIA_STRONG_RE if strict else _ITALIA_HIGHLIGHT_RE
    return bool(pat.search(txt or ""))


def http_text(url, headers=None, timeout=12, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def load_preview_cache():
    if os.path.exists(CACHE_PREVIEW_FILE):
        try:
            with open(CACHE_PREVIEW_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                cutoff = int(time.time()) - 25 * 86400
                return {
                    k: v for k, v in d.items()
                    if isinstance(k, str) and isinstance(v, dict) and v.get("ts", 0) >= cutoff
                }
        except Exception:
            pass
    return {}


def save_preview_cache(cache):
    try:
        if len(cache) > 3000:
            items = sorted(cache.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)[:2200]
            cache = dict(items)
        write_json_atomic(CACHE_PREVIEW_FILE, cache)
    except Exception:
        pass


def decode_gn_url(url, preview_cache=None):
    """Risolve gli URL opachi news.google.com/rss/articles/... con semaforo anti-429 e cache disco."""
    if not url or "news.google.com" not in url:
        return url
    if preview_cache is not None:
        hit = preview_cache.get(url)
        if hit and hit.get("u") and "news.google.com" not in hit["u"]:
            return hit["u"]
    if gnewsdecoder is None:
        return url
    with _DECODE_SEMAPHORE:
        try:
            res = gnewsdecoder(url, interval=0.35)
            if isinstance(res, dict) and res.get("status") and res.get("decoded_url"):
                dec = str(res["decoded_url"]).strip()
                if dec.startswith("http") and not _CONSENT_HOST_RE.search(dec):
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


def strip_photo_boilerplate(text):
    t = html_lib.unescape(str(text or "")).strip()
    if not t:
        return ""
    t = _PHOTO_DATELINE_RE.sub("", t).strip()
    t = _NOISE_CREDIT_RE.sub("", t).strip()
    # Taglia eventuali prefissi residui tipo "SAN FRANCISCO, CA - DECEMBER 26: ..."
    t = re.sub(r"^[A-Z][A-Z\s.,'-]{2,40}[-—–]\s*(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z.]*\s+\d{1,2}(?:,\s*\d{4})?\s*:\s*", "", t).strip()
    if "NOTE TO USER:" in t.upper() or "CONSENTING TO THE TERMS" in t.upper():
        return ""
    return re.sub(r"\s+", " ", t).strip()


def smart_truncate(text, max_len=340):
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= max_len:
        return t
    cut = t[:max_len]
    # Preferisce tagliare a fine frase se almeno 110 caratteri sono già presenti
    last_sent = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if last_sent >= 110:
        return cut[:last_sent + 1].strip()
    return cut.rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."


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


def detect_lang(text, url="", source=""):
    """Rileva la lingua reale per dare priorità EN > IT > altro e non etichettare testi IT come tradotti."""
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return "other"
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff\u0600-\u06ff]", txt):
        return "other"
    host = urlparse(url).netloc.lower() if url and "://" in url else ""
    if "news.google.com" not in host:
        if any(host.endswith(ext) for ext in (".it", ".sm")):
            return "it"
        if any(d in host for d in (
            "sportspro.com", "sportbusiness.com", "sportcal.com", "broadbandtvnews.com", "advanced-television.com",
            "frontofficesports.com", "sportsmediawatch.com", "awfulannouncing.com", "sportico.com", "telecompaper.com",
            "sportsvideo.org", "isportconnect.com", "sportindustry.co.uk", "nytimes.com", "bbc.co.uk", "bbc.com",
            "theguardian.com", "reuters.com", "espn.com", "cbssports.com", "nbcsports.com", "sportsnet.ca",
            "broadcastprome.com", "sportsmintmedia.com", "dazngroup.com", "cordcuttersnews.com", "techcentral.co.za",
            "mybroadband.co.za", "rotowire.com", "fantasypros.com", "rotoballer.com", "fftoday.com", "hoopsrumors.com",
        )):
            return "en"
        if host.endswith(".fr") or any(d in host for d in ("lequipe.fr", "mediasportif.fr", "sportbuzzbusiness.fr")):
            return "fr"
        if host.endswith(".de") or any(d in host for d in ("dwdl.de", "digitalfernsehen.de", "quotenmeter.de")):
            return "de"
        if host.endswith(".es") or any(d in host for d in ("mundoplus.tv", "2playbook.com", "palco23.com")):
            return "es"
        if host.endswith(".br") or host.endswith(".pt") or "maquinadoesporte" in host or "mktesportivo" in host:
            return "pt"
        if host.endswith(".pl") or "satkurier.pl" in host:
            return "pl"
        if host.endswith(".nl") or "totaaltv.nl" in host:
            return "nl"
    low = f" {ascii_fold(txt)} "
    scores = {
        "it": sum(1 for w in (" il ", " lo ", " gli ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ", " che ", " non ", " piu ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " diretta ", " squadra ", " sfida ", " contro ", " giornata ", " partita ", " ecco ", " oggi ") if w in low),
        "en": sum(1 for w in (" the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " extends ", " renews ", " matches ", " stream ", " streaming ", " free-to-air ", " injury ", " trade ", " week ", " rankings ", " season ", " reports ", " reportedly ", " agrees ", " signs ", " strikes ", " to ", " in ", " of ") if w in low),
        "fr": sum(1 for w in (" droits ", " diffusion ", " chaine ", " clair ", " gratuit ", " gratuitement ", " des ", " les ", " dans ", " pour ", " avec ", " sur ", " s'offre ", " offre ", " evenement ", " suivre ", " diffuseur ", " championnat ") if w in low),
        "es": sum(1 for w in (" derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " abierto ", " hoy ", " donde ", " ver ", " partido ", " jornada ", " gratis ", " atraves ", " horario ") if w in low),
        "pt": sum(1 for w in (" direitos ", " transmissao ", " aberto ", " nao ", " pela ", " pelo ", " com ", " hoje ", " assistir ", " ao vivo ", " libera ", " grade ", " completa ", " jogos ", " onde ", " gratis ") if w in low),
        "de": sum(1 for w in (" ubertragungsrechte ", " fernsehrechte ", " sichert ", " fur ", " kostenlos ", " spiel ", " heute ", " quoten ", " und ", " mit ", " der ", " die ", " das ", " im ", " tv ", " free-tv ") if w in low),
        "pl": sum(1 for w in (" prawa ", " transmisje ", " transmisja ", " kanal ", " kanaly ", " ogladac ", " gdzie ", " oraz ", " dla ", " przez ", " sezon ") if w in low),
        "nl": sum(1 for w in (" rechten ", " uitzendrechten ", " kijken ", " gratis ", " vandaag ", " bij ", " van ", " het ", " voor ", " en ", " met ", " zijn ") if w in low),
    }
    best_lang, best_score = max(scores.items(), key=lambda kv: kv[1])
    if best_score >= 2 or (best_lang == "it" and best_score >= 1 and scores["en"] == 0 and scores["fr"] == 0 and scores["es"] == 0 and scores["pt"] == 0):
        return best_lang
    src_low = (source or "").lower()
    if any(k in src_low for k in ("calcio e finanza", "digital-news", "sport in media", "sportinmedia", "sport in tv", "sporteconomy", "oa sport", "di marzio", "schira", "milano finanza", "tuttosport", "gazzetta", "corriere dello sport")):
        return "it"
    return "en" if scores["en"] >= 1 else "other"


def looks_italian(text, url="", source=""):
    return detect_lang(text, url=url, source=source) == "it"


def load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                out = {}
                for k, v in d.items():
                    if not (isinstance(k, str) and isinstance(v, str)):
                        continue
                    ks, vs = k.strip(), html_lib.unescape(v.strip())
                    if len(ks) < 15 or vs.lower() in BAD_TRANSL_CACHE_VALUES:
                        continue
                    # Scarta voci avvelenate dove testo estero era rimasto identico all'originale!
                    if ks.lower() == vs.lower() and not looks_italian(ks):
                        continue
                    if re.search(r"__TOK_|ZXQ\d+", vs):
                        continue
                    out[ks] = vs
                return out
        except Exception:
            pass
    return {}


def save_transl_cache(cache):
    try:
        if len(cache) > 6000:
            cache = dict(list(cache.items())[-4500:])
        write_json_atomic(CACHE_TRANSL_FILE, cache)
    except Exception:
        pass


def translate_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    pre = txt[:950]
    used = []
    idx = 0
    for pat, repl in _PROTECT_TERMS:
        if repl is None:
            # Mantiene invariato il nome esatto della franchigia/squadra matchata
            def _sub_keep(m):
                nonlocal idx
                tok = f"ZXQ{idx:02d}"
                idx += 1
                used.append((tok, m.group(0)))
                return tok
            pre = re.sub(pat, _sub_keep, pre, flags=re.I)
        else:
            if re.search(pat, pre, re.I):
                tok = f"ZXQ{idx:02d}"
                idx += 1
                pre = re.sub(pat, tok, pre, flags=re.I)
                used.append((tok, repl))

    raw = http_text(
        f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(pre)}",
        timeout=7,
        impersonate=False,
    )
    if raw:
        try:
            arr = json.loads(raw)
            tr = html_lib.unescape(re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip())
            for tok, repl in used:
                tr = re.sub(rf"\b{re.escape(tok)}\b", repl, tr, flags=re.I)
            if tr and tr.lower() not in BAD_TRANSL_CACHE_VALUES and not re.search(r"ZXQ\d+", tr):
                if tr.strip().lower() != txt.strip().lower():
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


def sanitize_xml(xml_text):
    """Pulisce caratteri di controllo e & non escapate che rompono alcuni feed WordPress (es. federhandball)."""
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", xml_text or "")
    s = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)", "&amp;", s)
    return s.strip()


def extract_rss_items(xml_text):
    items = []
    if not xml_text or "<" not in xml_text:
        return items
    root = None
    for candidate in (xml_text.strip(), sanitize_xml(xml_text)):
        try:
            root = ET.fromstring(candidate.encode("utf-8", errors="ignore"))
            break
        except Exception:
            root = None
    if root is None:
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


def _fetch_article_preview(url, preview_cache=None, timeout=7):
    """Risolve eventuali link Google News (con cache!) e prende og:description o il primo vero <p>."""
    if not url or not url.startswith("http"):
        return "", url
    if preview_cache is not None:
        hit = preview_cache.get(url)
        if hit and hit.get("d") and hit.get("u") and "news.google.com" not in hit["u"]:
            return hit["d"], hit["u"]
    real_url = decode_gn_url(url, preview_cache=preview_cache)
    if not real_url or _CONSENT_HOST_RE.search(real_url):
        return "", url
    html = http_text(real_url, timeout=timeout, impersonate=True)
    if not html:
        if preview_cache is not None:
            with _PREVIEW_LOCK:
                preview_cache[url] = {"u": real_url, "d": "", "ts": int(time.time())}
        return "", real_url
    found_desc = ""
    try:
        sp = BeautifulSoup(html[:160000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = strip_photo_boilerplate(clean_html(meta.get("content")))
                if len(val) >= 50 and not re.search(r"cookie|privacy|javascript|accedi|abbonati|log\s*in|subscribe", val, re.I):
                    found_desc = smart_truncate(val, 350)
                    break
        if not found_desc:
            for p in sp.find_all("p"):
                txt = strip_photo_boilerplate(clean_html(p.get_text(" ", strip=True)))
                if len(txt) >= 75 and not re.search(r"cookie|privacy|all rights reserved|riproduzione riservata|©|newsletter|abbonati|subscribe", txt, re.I):
                    found_desc = smart_truncate(txt, 350)
                    break
    except Exception:
        pass
    if preview_cache is not None:
        with _PREVIEW_LOCK:
            preview_cache[url] = {"u": real_url, "d": found_desc, "ts": int(time.time())}
    return found_desc, real_url


def clean_desc(desc, title, src_lbl, max_len=350):
    d = strip_photo_boilerplate(desc)
    d = re.sub(r"\s*\[(?:\.\.\.|…)\]\s*$", "", d).strip()
    if not d:
        return ""
    d_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(d))
    s_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(src_lbl))
    t_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(title))
    if (s_fold and d_fold == s_fold) or (s_fold and len(d) <= len(src_lbl) + 8 and s_fold in d_fold):
        return ""
    if t_fold and (d_fold == t_fold or (len(d_fold) <= len(t_fold) + 12 and t_fold[:28] in d_fold)):
        return ""
    if len(d.split()) <= 5 or OUTLET_TAIL_RE.fullmatch(d.strip(" .|-–—")):
        return ""
    # Rimuove prefisso titolo SOLO se coincide fino al confine di parola (fix "aliana, dopo...")
    if len(d) > len(title) + 25 and ascii_fold(d[:len(title)]) == ascii_fold(title):
        d = d[len(title):].lstrip(" -–—:.,|")
    for sep in (" - ", " | ", " • "):
        if sep in d:
            h, t = d.rsplit(sep, 1)
            if len(h) >= 40 and OUTLET_TAIL_RE.search(t):
                d = h.strip()
    if len(d.split()) <= 5:
        return ""
    return smart_truncate(d, max_len)


def enrich_missing_summaries(results, max_fetch=30, transl_cache=None):
    """Scarica l'anteprima reale con cache disco persistente per gli articoli con riassunto mancante/corto."""
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 45 and it.get("url")][:max_fetch]
    if not missing:
        return
    preview_cache = load_preview_cache()
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    futs = {ex.submit(_fetch_article_preview, it["url"], preview_cache, 7): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        it = futs[fut]
        try:
            raw_desc, real_url = fut.result()
            if real_url and real_url.startswith("http") and not _CONSENT_HOST_RE.search(real_url):
                it["url"] = real_url
            desc = clean_desc(raw_desc or "", it.get("titolo", ""), it.get("fonte", ""), max_len=350)
            if desc:
                if transl_cache is not None and not looks_italian(desc, url=it.get("url", ""), source=it.get("fonte", "")):
                    desc = translate_text(desc, transl_cache)
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)
    save_preview_cache(preview_cache)


def dedup_translated(items, *, sim_thr=0.45, window_days=7, sig_fn=None):
    """Deduplica DOPO la traduzione (assumendo che `items` sia già ordinato dal candidato MIGLIORE al peggiore!)."""
    picked, seen_u, seen_t, seen_toks, seen_sigs = [], set(), set(), [], set()
    for item in items:
        u = item.get("url") or ""
        t_it = item.get("titolo") or ""
        t_norm = re.sub(r"[^a-z0-9]", "", ascii_fold(t_it))[:56]
        toks = title_tokens(t_it)
        if u in seen_u or (t_norm and t_norm in seen_t):
            continue
        if sig_fn is not None:
            sig = sig_fn(item)
            if sig and sig in seen_sigs:
                continue
        else:
            sig = None
        if len(toks) >= 2 and any(
            jaccard(toks, ot) >= sim_thr and abs(ots - item["ts"]) <= window_days * 86400
            for ot, ots in seen_toks
        ):
            continue
        seen_u.add(u)
        if t_norm:
            seen_t.add(t_norm)
        if sig:
            seen_sigs.add(sig)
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
    sim_thr=0.45,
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
        lang = detect_lang(title, url=url, source=src_lbl)
        is_it = (lang == "it")
        score = (0 if it.get("_is_gn") else 45) + (20 if BIG_COMP_RE.search(full) else 0) + (15 if len(desc_c) >= 50 else 0) + (10 if is_it else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": it["_cat"],
            "canali": [it["_ch_hint"]],
            "italia": default_ita or is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if is_it else "Tradotta IT",
            "_score": score,
            "_is_it_orig": is_it,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    seen_raw_u, pre = set(), []
    for c in candidates:
        if c["url"] in seen_raw_u:
            continue
        seen_raw_u.add(c["url"])
        pre.append(c)
        if len(pre) >= max_items * 2:
            break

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
