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
    "nella", "su", "con", "per", "tra", "che", "non", "una", "uno", "un", "alla", "sono", "the", "and", "for",
    "with", "from", "over", "after", "into", "will", "new", "les", "des", "pour", "avec", "dans", "sur",
    "los", "las", "para", "por", "der", "die", "das", "und", "mit", "von",
}

BAD_TRANSL_CACHE_VALUES = {
    "la squadra", "francia occidentale", "televisione francese", "mercato del piede", "televisione avanzata", "oggi",
}

OUTLET_TAIL_RE = re.compile(
    r"(?:sport\s*in\s*tv|sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|digital-?news(?:\.it)?|"
    r"calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl|digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|rmc\s*sport|"
    r"reuters|bbc|espn|yahoo\s+sports|2playbook|palco23|mundoplus|la\s+raz[oó]n|marca|diario\s+as|sport\.es|"
    r"mundo\s+deportivo|dazn\s+news|mkt\s*esportivo|sportico|front\s+office\s+sports|awful\s+announcing|"
    r"sports\s+media\s+watch|oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|rai\s*sport|ansa|coni|fisi|fidal|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|indian\s+television|sportsmint|profootballtalk|abema\s*times|"
    r"kompas|bolasport|detik|tribunnews|geo\s+super|ary\s+news|dawn|pptv|daily\s+star|channel\s*news\s*asia|cord\s*cutters)",
    re.I,
)

_NOISE_CREDIT_RE = re.compile(
    r"(?:\s*\(?(?:photo|foto|image|credit|via)\s*(?:by|:)\s*[^)]{0,40}getty\s+images?[^)]*\)?|\s*[-–—|•]?\s*getty\s+images?\b.*$|"
    r"\s*(?:abbonati\s+per\s+leggere|leggi\s+l['’]articolo\s+completo|iscriviti\s+alla\s+newsletter|subscribe\s+to\s+read|sign\s+up\s+for\s+our\s+newsletter).*$)",
    re.I,
)

_GLOSSARY_PLACEHOLDERS = [
    ("__TOK_MCL__", r"\bMCL\b", "legamento collaterale mediale (MCL)"),
    ("__TOK_ACL__", r"\bACL\b", "legamento crociato anteriore (ACL)"),
    ("__TOK_LCL__", r"\bLCL\b", "legamento collaterale laterale (LCL)"),
    ("__TOK_PCL__", r"\bPCL\b", "legamento crociato posteriore (PCL)"),
    ("__TOK_OFF_IR__", r"\boff\s+(?:the\s+)?injury\s+report\b", "disponibile (fuori dal report infortuni)"),
    ("__TOK_DTD__", r"\bday-?to-?day\b", "valutato giorno per giorno"),
]

FREE_PROG_KW_RE = re.compile(
    r"(?:\b(?:gratis|gratuit[oaie]?|gratuitement|en\s+abierto|in\s+chiaro|kostenlos|frei\s+empfangbar|"
    r"free-?to-?air|free\s+to\s+(?:watch|stream)|watch\s+free|stream\s+free|live\s+free|for\s+free|\bfree\b|"
    r"en\s+clair|gr[áa]tis|de\s+gra[çc]a|em\s+aberto|sin\s+coste|sin\s+pago|no\s+subscription|ao\s+vivo|"
    r"siaran\s+langsung|tayang\s+gratis|nonton\s+gratis|tanpa\s+langganan|live\s+on\s+youtube|jadwal\s+siaran|"
    r"en\s+vivo|en\s+directo|fast\s+channel|fast\b|ad-supported|streaming\s+gratis|libre)\b|"
    r"無料|生中継|ฟรี|ดูฟรี|ถ่ายทอดสด|무료|무료\s*중계)",
    re.I,
)

NOT_FREE_TV_RE = re.compile(
    r"\b(?:free\s+(?:agenc|agent|throw|kick|practice|transfer|hit|agency|trial)|prova\s+gratuit\w*|"
    r"prueba\s+gratuit\w*|essai\s+gratuit|gratis\s+test\w*|kostenlos\s+testen|free\s+trial|duty\s*free|tax\s*free|"
    r"injury[- ]free|spoiler[- ]free|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|bonus\s+bet|odds\b|parlay|best\s+bets|"
    r"casino|bet365|bwin|snai|sisal|goldbet|draftkings|fanduel|rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|vipbox|totalsportek)\b",
    re.I,
)

BIG_COMP_RE = re.compile(
    r"\b(?:premier\s+league|liga\s+endesa|acb|fa\s+cup|nba|nfl|nhl|mlb|serie\s*[ab]|bundesliga|laliga|ligue\s*1|"
    r"eredivisie|champions\s+league|europa\s+league|cl[áa]sico|saudi\s+pro|liga\s+mx|concacaf|copa\s+do\s+brasil)\b",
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
    for sep in (" - ", " | ", " – ", " — "):
        if sep in t:
            head, tail = t.rsplit(sep, 1)
            tail_c = tail.strip()
            if len(head.strip()) >= 16 and 2 <= len(tail_c) <= 45 and (OUTLET_TAIL_RE.search(tail_c) or (is_gn and len(tail_c.split()) <= 4)):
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
        if len(cache) > 5000:
            cache = dict(list(cache.items())[-3500:])
        write_json_atomic(CACHE_TRANSL_FILE, cache)
    except Exception:
        pass


def looks_italian(text):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return False
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff]", txt):
        return False
    low = f" {txt.lower()} "
    it_hits = sum(1 for w in (" il ", " lo ", " gli ", " le ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ", " che ", " non ", " più ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ", " vendita ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " serie a ", " diretta ") if w in low)
    fr_hits = sum(1 for w in (" the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " free ", " derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " abierto ", " droits ", " diffusion ", " chaîne ", " clair ", " gratuit ", " übertragungsrechte ", " fernsehrechte ", " sichert ", " für ", " kostenlos ", " grátis ", " aberto ", " fantasy ", " waiver ", " per game ", " tayang ", " siaran ", " langsung ", " jadwal ", " nonton ", " gratis ", " ao vivo ") if w in low)
    return (it_hits >= 1 and fr_hits == 0) or (it_hits >= 2 and it_hits > fr_hits * 2)


def translate_text(text, cache):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt or looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    pre = txt[:900]
    used = []
    for tok, pat, repl in _GLOSSARY_PLACEHOLDERS:
        if re.search(pat, pre, re.I):
            pre = re.sub(pat, tok, pre, flags=re.I)
            used.append((tok, repl))
    raw = http_text(
        f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(pre)}",
        timeout=5,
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


def _fetch_og_description(url, timeout=6):
    if not url or "news.google.com" in url or not url.startswith("http"):
        return ""
    html = http_text(url, timeout=timeout, impersonate=False)
    if not html:
        return ""
    try:
        sp = BeautifulSoup(html[:95000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = clean_html(meta.get("content"))
                if len(val) >= 35:
                    return (val[:357].rsplit(" ", 1)[0] + "...") if len(val) > 360 else val
    except Exception:
        pass
    return ""


def clean_desc(desc, title, src_lbl, max_len=360):
    d = re.sub(
        r"(?:\s*(?:The\s+post|L['’]articolo|Il\s+post)\s+.{5,140}?\s+(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su)\b.*$|\s*\[(?:\.\.\.|…)\]\s*$)",
        "",
        html_lib.unescape(desc or "").strip(),
        flags=re.I,
    ).strip()
    d = _NOISE_CREDIT_RE.sub("", d).strip()
    if (src_lbl and ascii_fold(d) == ascii_fold(src_lbl)) or len(d.split()) <= 3:
        return ""
    if ascii_fold(d).startswith(ascii_fold(title)[:min(35, len(title))]):
        d = d[len(title):].strip(" -–—:.")
    return (d[:max_len - 3].rsplit(" ", 1)[0] + "...") if len(d) > max_len else d


def enrich_missing_summaries(results, max_fetch=24, transl_cache=None):
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 35 and it.get("url") and "news.google.com" not in it["url"]][:max_fetch]
    if not missing:
        return
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_fetch_og_description, it["url"], 5): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=20)
    for fut in done:
        it = futs[fut]
        try:
            desc = clean_desc(fut.result() or "", it.get("titolo", ""), it.get("fonte", ""), max_len=360)
            if desc:
                if transl_cache is not None and not looks_italian(desc):
                    desc = translate_text(desc, transl_cache)
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


def run_gn_news_section(
    *,
    label,
    output_file,
    queries,
    sport_re,
    kw_re=FREE_PROG_KW_RE,
    block_re=NOT_FREE_TV_RE,
    days=21,
    max_items=60,
    enrich_max=14,
    default_ita=False,
):
    """Helper riutilizzabile per le sezioni Google News (DAZN+ABEMA, Asia, YouTube, FAST)."""
    now = now_roma()
    transl_cache = load_transl_cache()
    print(f"{label} -> aggiorno {output_file}...")

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (cat, ch_hint) for cat, u, ch_hint in queries}
    done, _ = concurrent.futures.wait(futs, timeout=40)
    for fut in done:
        cat, ch_hint = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_cat"] = cat
                it["_ch_hint"] = ch_hint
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
        title, tail = strip_outlet_suffix(raw_t, is_gn=True)
        src_lbl = html_lib.unescape(it.get("source", "") or tail).strip()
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
        cat = it["_cat"]
        score = (20 if BIG_COMP_RE.search(full) else 0) + (15 if len(desc_c) >= 50 else 0) + (10 if is_it else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl or cat,
            "categoria": cat,
            "canali": [it["_ch_hint"]],
            "italia": default_ita or is_italia_news(f"{full} {cat}"),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if is_it else "Tradotta IT",
            "_score": score,
            "_is_it_orig": is_it,
            "_toks": title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9\u3040-\u9faf\uac00-\ud7af\u0e00-\u0e7f]", "", ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["ts"], x["_score"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or (item["_t_norm"] and item["_t_norm"] in seen_t):
            continue
        if item["_toks"] and any(jaccard(item["_toks"], ot) >= 0.60 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        if item["_t_norm"]:
            seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)
        if len(selected) >= max_items:
            break

    results = []
    for item in selected:
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache)
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and not looks_italian(item["riassunto"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    enrich_missing_summaries(results, max_fetch=enrich_max, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(output_file, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"{label} -> salvate {len(results)} news in {output_file}")
