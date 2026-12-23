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
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|fin\b|fir\b|"
    r"serie\s*a|serie\s*b|coppa\s+italia|supercoppa|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|pluto\s*tv|lba|superlega|settebello|setterosa|italrugby|"
    r"virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|brescia|trento|sassari|varese|trieste|"
    r"conegliano|scandicci|novara|chieri|civitanova|perugia|modena|piacenza|"
    r"sinner|musetti|berrettini|paolini|errani|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|"
    r"pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|tamberi|jacobs|paltrinieri|ceccon|"
    r"egonu|antropova|velasco|de\s+giorgi|fioravanti|macchi|marini|errigo|volpi|banchero|fontecchio|gallinari|mannion)\b",
    re.I,
)


def _now_roma():
    return datetime.now(TZ_ROMA)


def _is_italia_news(txt):
    return bool(_ITALIA_HIGHLIGHT_RE.search(txt or ""))


def _http_text(url, headers=None, timeout=14, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def _fetch_og_description(url, timeout=7):
    if not url or "news.google.com" in url or not url.startswith(("http://", "https://")):
        return ""
    html = _http_text(url, timeout=timeout, impersonate=False)
    if not html:
        return ""
    try:
        sp = BeautifulSoup(html[:120000], "html.parser")
        for attrs in (
            {"property": "og:description"},
            {"name": "twitter:description"},
            {"name": "description"},
        ):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = _clean_html(meta.get("content"))
                if len(val) >= 35:
                    return (val[:217].rsplit(" ", 1)[0] + "...") if len(val) > 220 else val
        # Fallback: primo paragrafo leggibile dell'articolo
        for p in sp.find_all("p"):
            val = _clean_html(p.get_text(" ", strip=True))
            if 55 <= len(val) <= 450:
                return (val[:217].rsplit(" ", 1)[0] + "...") if len(val) > 220 else val
    except Exception:
        pass
    return ""


def _enrich_missing_summaries(results, max_fetch=20, transl_cache=None):
    missing = [
        it for it in results
        if len((it.get("riassunto") or "").strip()) < 25
        and it.get("url")
        and "news.google.com" not in it.get("url")
    ][:max_fetch]
    if not missing:
        return
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_fetch_og_description, it["url"], 6): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=20)
    for fut in done:
        it = futs[fut]
        try:
            desc = _clean_rights_desc(fut.result() or "", it.get("titolo", ""), it.get("fonte", ""))
            if desc:
                if transl_cache is not None and not _looks_italian(desc):
                    desc = _translate_rights_text(desc, transl_cache)
                if desc and desc.lower() not in BAD_TRANSL_CACHE_VALUES:
                    it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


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


_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "degli", "delle", "da", "dal",
    "dalla", "in", "nel", "nella", "su", "sul", "sulla", "con", "per", "tra", "fra", "che", "non",
    "una", "uno", "un", "alla", "alle", "allo", "agli", "sono", "sarà", "sara", "dopo", "prima",
    "come", "piu", "anche", "solo", "tutto", "tutti", "tutte", "the", "and", "for", "with", "from",
    "over", "after", "into", "will", "new", "les", "des", "pour", "avec", "dans", "sur", "est",
    "los", "las", "para", "por", "der", "die", "das", "und", "mit", "von", "bei", "uber", "nach",
}


def _title_tokens(txt):
    return {w for w in re.findall(r"[a-z0-9]{3,}", _ascii_fold(txt)) if w not in _STOPWORDS}


def _jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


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
    r"m[íi]dia\s*esporte|motorsport-total|goal\.com|rxtvinfo|sportico|front\s+office\s+sports|"
    r"awful\s+announcing|sports\s+media\s+watch|world\s+soccer\s+talk|oa\s*sport|"
    r"the\s+guardian|telegraph|sky\s+sports?|sports\s+illustrated|tradingview|svt|"
    r"la\s+naci[oó]n|clar[ií]n|infobae|tyc\s+sports|uol|lance!|ge\.globo|o\s+jogo|a\s+bola|record|"
    r"gazzetta|corriere\s+dello\s+sport|tuttosport|rai\s*sport|rainews|ansa|coni|fisi|fidal|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|the\s+athletic|bleacher\s+report|"
    r"profootballtalk|pro\s+football\s+talk|volley\s*news|ivolley|"
    r"indian\s*television|sportsmint\s*media|exchange4media|bestmediainfo|medianews4u|khel\s*now|"
    r"pianeta\s*basket|sportando|backdoor\s*podcast|basket\s*inside|tuttomercatoweb|calciomercato\.com|"
    r"rogers\s+sports\s+&\s+media|rotowire|fantasypros|rotoballer)",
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
                    return {
                        k.strip(): html_lib.unescape(v.strip())
                        for k, v in d.items()
                        if isinstance(k, str) and isinstance(v, str)
                        and len(k.strip()) >= 15 and v.strip().lower() not in BAD_TRANSL_CACHE_VALUES
                    }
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
        " esclusiva ", " esclusivo ", " asta ", " bando ", " trattative ", " offerte ", " rinnova ",
        " acquisisce ", " acquisiti ", " accordo ", " milioni ", " miliardi ", " emittente ",
        " piattaforma ", " gratuito ", " gratuita ", " gratis ", " campionato ", " stagione ",
        " coppa italia ", " supercoppa ", " serie a ", " mondiali ", " olimpiadi ", " vittoria ",
        " azzurra ", " azzurro ", " podio ", " medaglia ", " trionfo ", " seconda ", " secondo ", " terza ", " terzo ",
        " ufficiale ", " trattativa ", " mercato ", " cessione ", " prestito ", " acquisto ",
    )
    foreign_words = (
        " the ", " and ", " with ", " from ", " over ", " after ", " into ", " to ", " of ", " is ", " are ",
        " rights ", " deal ", " broadcast ", " secures ", " acquires ", " extends ", " pulls out ",
        " walks away ", " withdraws ", " wins ", " awards ", " bids ", " bidding ", " streaming ",
        " subscribers ", " viewers ", " ratings ", " broadcaster ", " network ", " fantasy ", " waiver ",
        " derechos ", " audiovisual", " cadena ", " emisión ", " los ", " las ", " para ", " por ", " transmite ",
        " droits ", " diffusion ", " chaîne ", " chaînes ", " diffuseur ", " enchères ", " s'offre ", " rafle ",
        " décroche ", " pour ", " avec ", " les ", " des ", " du ", " dans ", " sur ", " est ", " sont ",
        " übertragungsrechte ", " fernsehrechte ", " medienrechte ", " tv-rechte ", " sportrechte ",
        " sichert ", " für ", " ausstieg ", " verlängert ", " zurück ", " verliert ", " kostenlos ",
        " und ", " oder ", " der ", " die ", " das ", " mit ", " von ", " bei ", " über ", " nach ",
        " direitos ", " transmissão ", " emissora ", " campeonato ", " grátis ", " sul-americana ", " exibirá ",
        " sänder ", " gratis ", " rättigheter ",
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
        timeout=5,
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
                elif t in ("summary", "content") and ch.text:
                    cand = _clean_html(ch.text)
                    if len(cand) > len(desc):
                        desc = cand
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
    return [
        ("Pluto TV", r"\bpluto\s*tv\b"),
        ("Samsung TV Plus", r"\bsamsung\s+tv\s+plus\b"),
        ("Rakuten TV", r"\brakuten\s+tv\b"),
        ("ZEE5", r"\bzee\s*5\b"),
        ("WAVES OTT", r"\bwaves(?:\s*ott)?\b|\bprasar\s+bharati\s+waves\b"),
        ("DD Sports", r"\bdd\s*sports\b|\bdoordarshan\b"),
        ("Unite8 Sports", r"\bunite\s*8\b"),
        ("MBC Action", r"\bmbc\s*action\b|\bmbc\s+group\b"),
        ("Thmanyah", r"\bthmanyah\b"),
        ("Sportsnet (YouTube)", r"\bsportsnet\b"),
        ("ČT sport / iVysílání", r"\b(?:čt|ct)\s*sport(?:\s*plus)?\b|\bivys[íi]l[áa]n[íi]\b"),
        ("JOJ Šport", r"\bjoj\s*[šs]port\b"),
        ("SportKlub HR", r"\bsport\s*klub\b"),
        ("Afree TV", r"\bafree\s*tv\b|\bsportscast\s+africa\b"),
        ("SportyTV", r"\bsporty\s*tv\b"),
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
        ("SRG SSR / Play+", r"\bsrg(?:\s*ssr)?\b|\bplay\s*\+\b|\bplay\s+suisse\b|\brsi(?:\s*la\s*2|\s*play)?\b"),
        ("SVT", r"\bsvt(?:\s*1|\s*2|\s*play)?\b"),
        ("ESPN", r"\bespn(?:\+| plus| deportes| brasil)?\b"),
        ("FOX Sports", r"\bfox\s+sports?\b"),
        ("TNT Sports", r"\btnt\s+sports?\b"),
        ("Premier Sports", r"\bpremier\s+sports?\b"),
        ("CBS / Paramount+", r"\bcbs\s+sports\b|\bparamount\+\b"),
        ("NBC / Peacock", r"\bnbc(?:\s+sports|\s+universal)?\b|\bpeacock\b"),
        ("BBC", r"\bbbc(?:\s+sport|\s+one|\s+two|\s+iplayer)?\b"),
        ("ITV", r"\bitv(?:\s*1|\s*4|\s*x|\s+sport)?\b"),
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
        ("ArtMotion", r"\bart\s*motion\b|\bartmotion\b|\bart\s*sport\b"),
        ("TVP Sport", r"\btvp(?:\s*sport)?\b"),
        ("Polsat Sport", r"\bpolsat(?:\s*sport)?\b"),
        ("STVR :Šport", r"\bstvr\s*:?[šs]port\b"),
        ("ERT / Action 24", r"\bert(?:\s*flix|\s*[123])?\b|\baction\s*24\b"),
        ("TRT / HT Spor", r"\btrt(?:\s*spor|\s*[13])?\b|\bht\s*spor\b"),
        ("Globo / GE TV", r"\b(?:tv\s+)?globo\b|\bge\s*tv\b"),
        ("CazéTV", r"\bcaz[eé]\s*tv\b"),
        ("Telefe", r"\btelefe\b"),
        ("TVM / TVMi", r"\btvmsport\+?\b|\btvm\+\b|\btvmi\.mt\b"),
        ("MAX Sport BG", r"\bmax\s*sport\b"),
        ("TV 2 DK", r"\btv\s*2\s*(?:dk|sport\s*x|sport|play)\b"),
        ("FIFA+", r"\bfifa\s*\+|\bfifa\s+plus\b"),
        ("UEFA.tv", r"\buefa\.tv\b"),
        ("ON Time Sports", r"\bon\s+time\s+sports?\b|\bon\s+sport\s+[12]\b"),
        ("Ziggo Sport", r"\bziggo(?:\s+sport)?\b"),
        ("Sport TV PT", r"\bsport\s*tv\b"),
        ("YouTube", r"\byoutube\b(?=.*\b(?:rights|diritti|stream|live|channel|fast|gr[áa]tis|gratuit\w*|chiaro|sul-?americana|sudamericana|libertadores|bundesliga|nba|nhl|simulcast)\b)"),
    ]


RIGHTS_KW_RE = re.compile(
    r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+di\s+trasmissione|diritti\s+media|diritti\s+streaming|diritti\s+esteri|diritti\s+internazionali|"
    r"esclusiva|sublicenza|acquisisce|acquisit[oiae]|acquist[ao]\w*|si\s+aggiudica|rinnov[ao]|rinuncia|in\s+chiaro|modalit[àa]\s+gratuita|freezone|try\s*[&e]\s*buy|"
    r"bando\s+diritti|bando|asta\s+diritti|trattative\s+private|pacchetti\s+diritti|media\s+company|canale\s+di\s+lega|"
    r"ascolti\s+tv|ascolti\s+(?:mondiali|serie\s*a|champions|f1|motogp|olimpiadi|rai|dazn|sky|mediaset|tv8)|auditel|telespettatori|audience\b|"
    r"broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|exclusive\s+rights|sports\s+rights|simulcast|"
    r"acquires?\s+(?:rights|broadcast)|secures?\s+rights|wins?\s+rights|lands?\s+rights|awards?\s+rights|strikes?\s+deal|strikes?\s+rights|"
    r"extends?\s+(?:deal|rights|partnership)|renews?\s+(?:deal|rights|partnership)|broadcast\s+deal|media\s+deal|rights\s+deal|"
    r"pulls?\s+out|walks?\s+away|withdraws?\s+from|tender|bidding|auction|sub-?licens\w*|free-to-air|fast\s+channel|fast\s+tv|pluto\s*tv|samsung\s+tv\s+plus|rakuten\s+tv|lg\s+channels|mandatory\s+sharing|"
    r"droits\s+tv|droits\s+de\s+diffusion|droits\s+audiovisuels|diffuseur|appel\s+d['’]offres|rafle|d[ée]croche|s['’]offre|en\s+clair|cha[îi]nes?\s+suppl[ée]mentaires|nouveaux?\s+canaux|nouvelles?\s+cha[îi]nes?|"
    r"derechos\s+tv|derechos\s+audiovisuales|en\s+abierto|tv\s+abierta|televisi[óo]n\s+abierta|transmite|transmitir[áa]|acuerdo|"
    r"direitos\s+tv|direitos\s+de\s+transmiss[ãa]o|em\s+aberto|exibir[áa]|vai\s+transmitir|acordo|"
    r"übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|sportrechte|senderechte|ausstieg|bieter\w*|verlänger\w*|sichert\s+sich|kostenlos|frei\s+empfangbar|"
    r"sänder\s+nhl|fri\s*tv|play\+|coppa\s+d['’]africa|afcon|15\s+nuovi\s+canali|15\s+canaux)\b",
    re.I,
)

SPORT_OR_COMP_RE = re.compile(
    r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa|champions\s+league|europa\s+league|conference\s+league|uefa|fifa|"
    r"premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|ligue\s*2|coupe\s+de\s+france|copa\s+del\s+rey|fa\s+cup|dfb[\s\-]*pokal|"
    r"mondiali|mundial(?:\s+femenin\w*)?|copa\s+del\s+mundo|sul-?americana|sudamericana|libertadores|conmebol|world\s+cup|olimpiadi|olympics?|milano[\s-]*cortina|los\s+angeles\s+2028|"
    r"formula\s*1|formel[\s\-]*1|formule\s*1|f1\b|motogp|superbike|nba|wnba|eurolega|euroleague|lba\b|acb\b|liga\s+endesa|"
    r"tennis|atp|wta|wimbledon|roland\s+garros|australian\s+open|us\s+open|volley|pallavolo|superlega|"
    r"rugby|champions\s+cup|epcr|six\s+nations|sei\s+nazioni|nfl|nhl|winter\s+classic|stadium\s+series|world\s+juniors?|hockey|mlb|mls|ncaa|cricket|ipl|darts|afcon|coppa\s+d['’]africa|"
    r"sci|biathlon|nuoto|swimming|atletica|pallamano|handball|scherma|calcio|football|soccer|fußball|fussball|basket|basketball|"
    r"sport|sports|sportivi|sportrechte|pluto\s*tv|fast\s+channel|ascolti\s+tv|auditel|bein\s*sports|gran\s+premio|buenos\s+aires|play\+|srg)\b",
    re.I,
)

BAD_NEWS_RE = re.compile(
    r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|calciomercato|fantacalcio|pronostico|quote\s+scommesse|odds|prediction|"
    r"c[óo]dig[os]+\s+promocion\w*|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|prova\s+gratuit\w*|giorni\s+di\s+prova|free\s+trial|"
    r"how\s+to\s+watch|where\s+to\s+watch|dove\s+veder(?:la|lo|e)|dove\s+seguir(?:la|lo|e)|come\s+veder(?:la|lo|e)|"
    r"palinsesto\s+e\s+telecronisti|programmazione\s+e\s+telecronisti|orari,?\s*canali\s+e\s+telecronisti|calendario,?\s*orari,?\s*canali|"
    r"orari\s+e\s+diretta|programma\s+tv\s+oggi|sport\s+in\s+tv\s+oggi|big\s+match\s+in\s+diretta|"
    r"recensione|cockpit|vertragsverl[äa]ngerung\s+(?:als|beim)\s+fahrer|"
    r"nord\s+sud\s+ovest\s+est|\b883\b|serie\s+tv|dramma\s+storico|masterchef|x\s*factor|sanremo|cinema|film\s+su|fiction|telenovela|"
    r"muay\s+thai|\brws\b|naiza|fightstar|intervista\s+esclusiva\s+a)\b",
    re.I,
)

SPAM_RIGHTS_RE = re.compile(
    r"(?:autoracing1|radio\s*g[üu]tersloh|radioguetersloh|giornale\s*motori|giornalemotori|karlobag|"
    r"formula\s*live\s*pulse|formulalivepulse|radioduisburg|radioherne|radiowestfalica|radiobielefeld|"
    r"radiokoeln|radiohagen|radioenneperuhr|radiolippe|radiobochum|radioessen|radiosauerland|"
    r"radiowuppertal|radiomk|android\s*mt|alloforfait|footeo|lesviolets|antichambre\.eu|"
    r"canal\s+supporters|thejudge13|dongqiudi|懂球帝|entrevue\.fr|jeanmarcmorandini|morandini|segundabase)",
    re.I,
)

TRUSTED_GN_DOMAINS = {
    "calcioefinanza.it", "digital-news.it", "dday.it", "oasport.it", "sporteconomy.it", "italiaoggi.it",
    "milanofinanza.it", "ilsole24ore.com", "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "repubblica.it", "corriere.it", "ansa.it", "agi.it", "adnkronos.com", "rainews.it", "sky.it",
    "sportitalia.it", "sportitalia.com", "svt.se", "srgssr.ch", "rsi.ch", "srf.ch",
    "advanced-television.com", "broadbandtvnews.com", "sportspro.com", "sportspromedia.com",
    "sportbusiness.com", "sportcal.com", "rxtvinfo.com", "sportsmediawatch.com", "frontofficesports.com",
    "awfulannouncing.com", "sportico.com", "worldsoccertalk.com", "sportsvideo.org", "broadcastnow.co.uk",
    "bbc.com", "bbc.co.uk", "theguardian.com", "skysports.com", "reuters.com", "apnews.com",
    "variety.com", "hollywoodreporter.com", "espn.com", "lequipe.fr", "mediasportif.fr",
    "rmcsport.bfmtv.com", "ozap.com", "lemonde.fr", "lefigaro.fr", "challenges.fr",
    "2playbook.com", "palco23.com", "marca.com", "as.com", "mundodeportivo.com", "satkurier.pl",
    "mktesportivo.com", "midiaesporte.com", "digitalfernsehen.de", "quotenmeter.de", "dwdl.de", "kicker.de",
    "sportschau.de", "sport1.de", "ran.de", "motorsport-total.com", "sportsbusiness.at",
    "dazngroup.com", "dazn.com", "telesatellite.com", "satellifacts.com", "footmercato.net",
    "sportune.20minutes.fr", "abola.pt", "ojogo.pt", "record.pt", "maisfutebol.iol.pt",
    "rtbf.be", "nieuwsblad.be", "dhnet.be", "lalibre.be", "hln.be",
    "lanacion.com.ar", "clarin.com", "infobae.com", "tycsports.com", "ambito.com", "telefe.com",
    "uol.com.br", "globo.com", "lance.com.br", "espn.com.br", "maquinadoesporte.com.br", "terra.com.br",
    "indiantelevision.com", "sportsmintmedia.com", "exchange4media.com", "bestmediainfo.com",
    "medianews4u.com", "economictimes.indiatimes.com", "khelnow.com", "onlytech.com",
    "dreamdth.com", "afaqs.com", "livemint.com", "business-standard.com", "telecomtalk.info",
    "rogerssportsandmedia.com", "ceskatelevize.cz", "ctsport.cz", "hokejzpravy.cz", "7sport.cz",
    # Fonti FAST / Pluto TV
    "pluto.tv", "paramountpressexpress.com", "streamtvinsider.com", "cordcuttersnews.com",
    "thestreamable.com", "tvblog.it", "davidemaggio.it", "tuttoandroid.net", "hwupgrade.it",
}

AUTHORITATIVE_MEDIA_KEYS = (
    "calcio e finanza", "digital-news", "sporteconomy", "dday", "il sole 24 ore",
    "italiaoggi", "milanofinanza", "sportspro", "sportbusiness", "sportcal",
    "broadband tv news", "advanced television", "rxtvinfo", "sports media watch",
    "front office sports", "awful announcing", "sportico", "world soccer talk",
    "dwdl", "digitalfernsehen", "quotenmeter", "mediasportif", "mídia esporte",
    "l'équipe médias", "2playbook", "palco23", "mkt esportivo", "sportdigital presse",
    "dazn group", "srg", "svt", "indian television", "sportsmint", "exchange4media", "rogers sports",
    "streamtvinsider", "cord cutters", "paramount",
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
    if (src_lbl and _ascii_fold(d) == _ascii_fold(src_lbl)) or _ascii_fold(d) in BAD_TRANSL_CACHE_VALUES:
        return ""
    t_fold, d_fold = _ascii_fold(title), _ascii_fold(d)
    if t_fold and d_fold.startswith(t_fold[:min(35, len(t_fold))]):
        d = d[len(title):].strip(" -–—:.")
    if len(d.split()) <= 3:
        return ""
    return (d[:217].rsplit(" ", 1)[0] + "...") if len(d) > 220 else d


def _scarica_html_news_cards():
    out = []
    for src_name, page_url, base_u in (
        ("Calcio e Finanza", "https://www.calcioefinanza.it/category/media/", "https://www.calcioefinanza.it/"),
        ("Digital-News", "https://www.digital-news.it/news/sport/", "https://www.digital-news.it/"),
        ("Advanced Television", "https://www.advanced-television.com/category/articles/", "https://www.advanced-television.com/"),
        ("2Playbook", "https://www.2playbook.com/", "https://www.2playbook.com/"),
        ("Palco23", "https://www.palco23.com/", "https://www.palco23.com/"),
    ):
        html = _http_text(page_url, timeout=12, impersonate=True)
        if not html:
            continue
        sp, seen_u = BeautifulSoup(html, "html.parser"), set()
        for art in sp.find_all(["article", "div", "li"], class_=re.compile(r"post|article|entry|td_module|news|card|item", re.I)):
            a, h_el = art.find("a", href=True), art.find(["h1", "h2", "h3", "h4"])
            tit_el = h_el.find("a") if (h_el and h_el.find("a")) else (h_el or a)
            if not tit_el:
                continue
            href = urljoin(base_u, (tit_el.get("href") or (a["href"] if a else "")).strip())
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
    out, html = [], _http_text("https://www.sportdigital.de/presse", timeout=10, impersonate=True)
    if not html:
        return out
    seen_t = set()
    for blk in BeautifulSoup(html, "html.parser").find_all(["div", "li", "article", "p"]):
        txt = _clean_html(blk.get_text(" ", strip=True))
        m = re.match(r"^(\d{1,2}\.\d{1,2}\.\d{4})\s*[:\-–]?\s*(.+)$", txt) if 25 <= len(txt) <= 380 else None
        if not m:
            continue
        headline = re.sub(r"\s*PDF-Download.*$|^Medienmitteilung\s*:\s*", "", m.group(2).strip(), flags=re.I).strip()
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
    if re.search(r"\b(?:serie\s*a|serie\s*b|coppa\s+italia|supercoppa|rai|mediaset|tv8|dazn\s+italia|sky\s+italia|sportitalia|lba|superlega|auditel|italia)\b", low) or any(
        s in fonte.lower() for s in ("calcio e finanza", "sporteconomy", "dday", "digital-news")
    ):
        return "IT"
    if re.search(r"\b(?:formula\s*1|f1\b|motogp|superbike|olimpiad|olympic|milano[\s-]*cortina|sci|biathlon|tennis|atp|wta|nuoto|atletica|scherma|nhl|hockey|world\s+juniors?|nba|nfl|acb|pluto\s*tv|zee5|waves\s*ott|dd\s*sports|mbc\s*action)\b", low):
        return "EXTRA"
    if re.search(r"\b(?:champions|europa\s+league|conference|premier\s+league|laliga|la\s*liga|bundesliga|ligue\s*1|coupe\s+de\s+france|uefa|fifa|mondiali|mundial|sul-?americana|sudamericana|libertadores|world\s+cup|afcon|coppa\s+d['’]africa)\b", low):
        return "COPPE"
    return "MEDIA"


def _rights_story_signature(title_orig, title_it, canali):
    txt = _ascii_fold(f"{title_orig} {title_it}")
    if re.search(r"\bbein\b", txt) and re.search(r"\b15\b|\bcanaux\b|\bchaines?\b|\bnuovi\s+canali\b", txt):
        return "story:bein_fr_15_channels"
    if re.search(r"\bmilan\b", txt) and re.search(r"\bcomo\b", txt) and re.search(r"\bdazn\b", txt):
        return "story:dazn_milan_como_free"
    if re.search(r"\bcoupe\s+de\s+france|coppa\s+di\s+francia\b", txt) and re.search(r"\bfrance\s+t|france\s*2|bein\b", txt):
        return "story:coupe_de_france_tv"
    if re.search(r"\bligue\s*1\b", txt) and re.search(r"\bsenat|labrune\b", txt):
        return "story:ligue1_senat"
    if re.search(r"\bnetflix\b", txt) and re.search(r"\bworld\s+cup|mondiali|fifa\b", txt):
        return "story:netflix_fifa_wc"
    if re.search(r"\btelefe\b", txt) and re.search(r"\bmotogp|buenos\s+aires|mundial\s+femenin|mondiale\s+femminil\b", txt):
        return "story:telefe_2027"
    if re.search(r"\bsul-?americana|sudamericana\b", txt) and re.search(r"\byoutube\b", txt) and re.search(r"\bespn\b", txt):
        return "story:espn_sudamericana_yt"
    if re.search(r"\bsrg\b", txt) and re.search(r"\bplay\+\b", txt):
        return "story:srg_play_plus"
    if re.search(r"\bsvt\b", txt) and re.search(r"\bnhl\b", txt):
        return "story:svt_nhl_free"
    if re.search(r"\bsportitalia\b", txt) and re.search(r"\bcoppa\s+d['’]?africa|afcon\b", txt):
        return "story:sportitalia_afcon_2027"
    if re.search(r"\bsportsnet\b", txt) and re.search(r"\byoutube\b", txt) and re.search(r"\bnhl\b", txt):
        return "story:sportsnet_youtube_nhl_2026"
    if re.search(r"\b(?:world\s+juniors?|mondiali\s+.*u-?20)\b", txt) and re.search(r"\b(?:ivysilani|ct\s*sport)\b", txt):
        return "story:ct_sport_world_juniors_2027"
    props = []
    for k, pat in (
        ("seriea", r"\bserie\s*a\b"), ("coppaitalia", r"\bcoppa\s+italia\b"), ("ligue1", r"\bligue\s*1\b"),
        ("champions", r"\bchampions\s+league\b"), ("europa", r"\beuropa\s+league\b"), ("conference", r"\bconference\s+league\b"),
        ("premier", r"\bpremier\s+league\b"), ("laliga", r"\bla\s*liga|laliga\b"), ("bundesliga", r"\bbundesliga\b"),
        ("worldcup", r"\bworld\s+cup|mondiali|mundial\b"), ("f1", r"\bformula\s*1|formel\s*1|\bf1\b"), ("motogp", r"\bmotogp\b"),
        ("nba", r"\bnba\b"), ("nfl", r"\bnfl\b"), ("nhl", r"\bnhl\b"), ("plutotv", r"\bpluto\s*tv\b"),
    ):
        if re.search(pat, txt):
            props.append(k)
    bcs = sorted({re.sub(r"[^a-z0-9]", "", c.lower()) for c in canali[:3]})[:2]
    if props and bcs:
        return f"{'+'.join(sorted(props[:2]))}|{'+'.join(bcs)}"
    return None


def _pinned_hockey_rights_items():
    out = []
    dt_sn = datetime(2026, 12, 21, 14, 0, tzinfo=TZ_ROMA)
    dt_wj = datetime(2026, 12, 22, 10, 0, tzinfo=TZ_ROMA)
    now = _now_roma()
    if now <= datetime(2027, 2, 25, 23, 59, tzinfo=TZ_ROMA):
        out.append({
            "titolo": "NHL 2026-27: Sportsnet e YouTube trasmettono GRATIS 4 grandi eventi in simulcast (Canada)",
            "titolo_orig": "Sportsnet and YouTube Announce Digital Simulcast of 2026-27 NHL Tentpole Events",
            "riassunto": "Diretta gratuita su YouTube Canada (@Sportsnet, geoblocco CA) per Winter Classic (31/12/2026, 00:00 CET), All-Star Skills (5/02/2027), All-Star Game (6/02/2027) e Stadium Series (20/02/2027).",
            "url": "https://www.rogerssportsandmedia.com/the-latest/sportsnet-and-youtube-announce-digital-simulcast-of-2026-27-nhl-tentpole-events/",
            "fonte": "Rogers Sports & Media",
            "categoria": "EXTRA",
            "italia": False,
            "data_str": dt_sn.strftime("%d/%m/%Y"),
            "ora_str": dt_sn.strftime("%H:%M"),
            "ts": int(dt_sn.timestamp()),
            "canali": ["Sportsnet (YouTube)", "YouTube"],
            "lingua": "IT",
            "_score": 120,
            "_story": "story:sportsnet_youtube_nhl_2026",
            "_toks": _title_tokens("NHL Sportsnet YouTube gratis 4 grandi eventi Canada"),
            "_t_norm": "nhl202627sportsneteyoutubetrasmettonogratis4grandieventi",
            "_is_pinned": True,
        })
    if now <= datetime(2027, 1, 6, 23, 59, tzinfo=TZ_ROMA):
        out.append({
            "titolo": "Mondiali Hockey U20 2027 (26/12 – 5/1): copertura gratuita su ČT sport, ČT sport Plus e iVysílání",
            "titolo_orig": "",
            "riassunto": "Dal 26 dicembre 2026 al 5 gennaio 2027 (Edmonton & Red Deer): dirette gratuite sulla TV pubblica ceca (app iVysílání / ČT sport Plus, geoblocco Rep. Ceca) con tutte le gare della Rep. Ceca, fase finale e selezioni del torneo.",
            "url": "https://www.ceskatelevize.cz/ivysilani/",
            "fonte": "Česká televize • iVysílání",
            "categoria": "EXTRA",
            "italia": False,
            "data_str": dt_wj.strftime("%d/%m/%Y"),
            "ora_str": dt_wj.strftime("%H:%M"),
            "ts": int(dt_wj.timestamp()),
            "canali": ["ČT sport / iVysílání"],
            "lingua": "IT",
            "_score": 115,
            "_story": "story:ct_sport_world_juniors_2027",
            "_toks": _title_tokens("Mondiali Hockey U20 2027 CT sport iVysilani gratuito"),
            "_t_norm": "mondialihockeyu202027261251coperturagratuitasuctsport",
            "_is_pinned": True,
        })
    return out


def aggiorna_diritti_tv():
    now = _now_roma()
    print("📰 Aggiorno sezione Diritti Sportivi (+ Pluto TV, India & Hockey)...")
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
        ("Indian Television", "https://www.indiantelevision.com/feed"),
        ("SportsMint Media", "https://sportsmintmedia.com/feed/"),
    ]
    q_it = quote_plus('("diritti tv" OR "diritti sportivi" OR "ascolti" OR "in chiaro" OR "bando") (DAZN OR Sky OR Rai OR Mediaset OR Prime Video OR Netflix OR Disney OR Eurosport OR Sportitalia OR "Pluto TV" OR "Serie A" OR "Coppa Italia") -probabili -formazioni -"dove vedere"')
    q_en = quote_plus('("broadcast rights" OR "media rights" OR "TV rights" OR "rights deal") (DAZN OR Sky OR RTL OR ESPN OR Netflix OR Disney OR BBC OR TNT OR Premier OR Champions OR Formula 1 OR Bundesliga)')
    q_pluto_it = quote_plus('"Pluto TV" (sport OR canale OR canali OR diretta OR gratis OR streaming OR diritti OR calcio OR tennis OR NFL) when:30d')
    q_pluto_en = quote_plus('"Pluto TV" (sports OR channel OR streaming OR rights OR FAST OR DAZN OR NFL OR soccer) when:30d')
    q_in = quote_plus('(ZEE5 OR "Unite8" OR "WAVES OTT" OR "DD Sports" OR JioHotstar OR "Sony LIV" OR FanCode) ("rights" OR "free" OR "Serie A" OR "Bundesliga" OR "FIFA" OR "streaming") when:30d')
    q_mbc = quote_plus('"MBC Action" (Bundesliga OR rights OR free) when:30d')
    q_de = quote_plus('(RTL OR Sky OR DAZN OR Sportdigital OR MagentaSport OR Dyn) (Übertragungsrechte OR TV-Rechte OR Sportrechte OR "Formel 1" OR Ausstieg)')
    q_es = quote_plus('("derechos tv" OR "derechos audiovisuales") (DAZN OR Movistar OR RTVE OR LaLiga)')
    q_fr = quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR Disney OR "France Télévisions" OR "Ligue 1")')
    q_ar = quote_plus('(Telefe OR "tv abierta") ("MotoGP" OR "Mundial Femenino" OR "Buenos Aires" OR deportes) when:30d')
    q_br = quote_plus('(ESPN OR "TNT Sports") (YouTube OR grátis OR direitos) ("Sul-Americana" OR Libertadores) when:30d')
    q_bein_fr = quote_plus('"beIN Sports" ("15" OR "chaînes" OR "canaux" OR "droits" OR "Ligue 1") when:30d')
    q_srg = quote_plus('("SRG SSR" OR SRG OR RSI) ("Play+" OR "Play Suisse") when:30d')
    q_svt = quote_plus('SVT NHL (gratis OR "fri tv" OR SVT2 OR "SVT Play") when:30d')
    q_si_afcon = quote_plus('Sportitalia ("Coppa d\'Africa" OR AFCON) when:30d')
    q_dazn_free = quote_plus('DAZN ("in chiaro" OR "gratis" OR "en clair" OR "en abierto" OR "em aberto" OR "kostenlos") -codigos -promo -formazioni -"dove vedere" when:14d')

    gn_guide = [
        ("Google News IT", f"https://news.google.com/rss/search?q={q_it}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News IT-AFCON", f"https://news.google.com/rss/search?q={q_si_afcon}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News Pluto IT", f"https://news.google.com/rss/search?q={q_pluto_it}&hl=it&gl=IT&ceid=IT:it"),
        ("Google News Pluto EN", f"https://news.google.com/rss/search?q={q_pluto_en}&hl=en-US&gl=US&ceid=US:en"),
        ("Google News EN", f"https://news.google.com/rss/search?q={q_en}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News IN", f"https://news.google.com/rss/search?q={q_in}&hl=en-IN&gl=IN&ceid=IN:en"),
        ("Google News MBC", f"https://news.google.com/rss/search?q={q_mbc}&hl=en-US&gl=US&ceid=US:en"),
        ("Google News DE", f"https://news.google.com/rss/search?q={q_de}&hl=de&gl=DE&ceid=DE:de"),
        ("Google News CH-SRG", f"https://news.google.com/rss/search?q={q_srg}&hl=it&gl=CH&ceid=CH:it"),
        ("Google News SE-SVT", f"https://news.google.com/rss/search?q={q_svt}&hl=sv&gl=SE&ceid=SE:sv"),
        ("Google News ES", f"https://news.google.com/rss/search?q={q_es}&hl=es&gl=ES&ceid=ES:es"),
        ("Google News FR", f"https://news.google.com/rss/search?q={q_fr}&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News FR-beIN", f"https://news.google.com/rss/search?q={q_bein_fr}&hl=fr&gl=FR&ceid=FR:fr"),
        ("Google News AR", f"https://news.google.com/rss/search?q={q_ar}&hl=es-419&gl=AR&ceid=AR:es-419"),
        ("Google News BR", f"https://news.google.com/rss/search?q={q_br}&hl=pt-BR&gl=BR&ceid=BR:pt-419"),
        ("Google News DAZN", f"https://news.google.com/rss/search?q={q_dazn_free}&hl=it&gl=IT&ceid=IT:it"),
    ]

    raw_items = []
    ex_r = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs_r = {ex_r.submit(_http_text, url, None, 10, False): (src_name, url) for src_name, url in rss_sources + gn_guide}
    done_r, _ = concurrent.futures.wait(futs_r, timeout=45)
    for fut in done_r:
        src_name, _ = futs_r[fut]
        try:
            for it in _extract_rss_items(fut.result()):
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
    candidates = _pinned_hockey_rights_items()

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

        if BAD_NEWS_RE.search(title) or BAD_NEWS_RE.search(desc_clean):
            continue
        if not RIGHTS_KW_RE.search(full):
            continue

        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        if not SPORT_OR_COMP_RE.search(full):
            continue
        if not matched_chs and not re.search(r"\b(?:diritti\s+(?:tv|esteri|media|sportivi)|broadcast\s+rights|media\s+rights|tv\s+rights|droits\s+tv|derechos\s+tv|direitos\s+tv)\b", full, re.I):
            continue

        is_it_orig = _looks_italian(title)
        score = (0 if it.get("_is_gn") else 40) + (0 if "news.google.com" in url else 25) + (30 if any(k in src_lbl.lower() for k in AUTHORITATIVE_MEDIA_KEYS) else 0) + (15 if is_it_orig else 0) + (12 if desc_clean else 0) + min(len(matched_chs), 4) * 3

        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_clean,
            "url": url,
            "fonte": src_lbl,
            "categoria": _categorizza_diritti_news(full, src_lbl),
            "italia": _is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "canali": matched_chs[:4],
            "lingua": "IT" if is_it_orig else "Tradotta IT",
            "_score": score,
            "_is_it_orig": is_it_orig,
            "_story": _rights_story_signature(title, title, matched_chs),
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    selected, seen_urls, seen_titles, seen_stories, seen_toks = [], set(), set(), [], []

    for item in candidates:
        u, tn, st, toks = item["url"], item["_t_norm"], item["_story"], item["_toks"]
        if u in seen_urls or tn in seen_titles:
            continue
        if st and any(sk == st and abs(sts - item["ts"]) <= 10 * 86400 for sk, sts in seen_stories):
            continue
        if any(_jaccard(toks, ot) >= 0.56 and abs(ots - item["ts"]) <= 5 * 86400 for ot, ots in seen_toks):
            continue
        seen_urls.add(u)
        seen_titles.add(tn)
        if st:
            seen_stories.append((st, item["ts"]))
        seen_toks.append((toks, item["ts"]))
        selected.append(item)

    selected.sort(key=lambda x: x.get("ts", 0), reverse=True)
    selected = selected[:58]

    # Traduce SOLO i finalisti (molto più veloce!)
    results = []
    for item in selected:
        if not item.get("_is_pinned"):
            raw_t = item["titolo"]
            raw_d = item["riassunto"]
            old_item = existing_by_url.get(item["url"])
            if not item.get("_is_it_orig"):
                tr_t = html_lib.unescape(old_item["titolo"]) if old_item and _looks_italian(old_item.get("titolo", "")) else _translate_rights_text(raw_t, transl_cache)
                if tr_t != raw_t:
                    item["titolo_orig"] = raw_t
                item["titolo"] = tr_t
            if raw_d and not _looks_italian(raw_d):
                tr_d = html_lib.unescape(old_item["riassunto"]) if old_item and old_item.get("riassunto") and _looks_italian(old_item["riassunto"]) else _translate_rights_text(raw_d, transl_cache)
                item["riassunto"] = "" if tr_d.lower() in BAD_TRANSL_CACHE_VALUES else tr_d
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    _enrich_missing_summaries(results, max_fetch=18, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"📰 Salvate {len(results)} notizie Diritti Sportivi in {OUTPUT_DIRITTI}")


# ==============================================================================
# SEZIONE 2: NOTIZIE DI SPORT (+ PALLAVOLO & BASKET ITALIANO)
# ==============================================================================

TRUSTED_SPORT_NEWS_DOMAINS = {
    "oasport.it", "coni.it", "fisi.org", "fidal.it", "federscherma.it",
    "federvolley.it", "legavolley.it", "legavolleyfemminile.it", "lvf.sport",
    "federnuoto.it", "federugby.it", "federciclismo.it", "fisg.it",
    "gazzetta.it", "corrieredellosport.it", "tuttosport.com",
    "raisport.rai.it", "rainews.it", "sport.sky.it", "eurosport.it",
    "ansa.it", "agi.it", "adnkronos.com", "repubblica.it", "corriere.it",
    "volleynews.it", "ivolleymagazine.it", "onrugby.it", "nprugby.it",
    "wpdworld.com", "waterpoloitaly.com",
    "pianetabasket.com", "sportando.basketball", "backdoorpodcast.com",
    "basketinside.com", "dailybasket.it", "legabasket.it", "basketnews.com",
}

SPORT_NEWS_EXCL_RE = re.compile(
    r"\b(?:dove\s+veder(?:la|lo|e)|a\s+che\s+ora|orari\s+e\s+diretta|programma\s+tv|palinsesto|"
    r"sport\s+in\s+tv|in\s+tv\s+oggi|in\s+tv\s+domani|come\s+veder(?:la|lo|e)|"
    r"probabili\s+formazioni|calciomercato|fantacalcio|pronostico|quote\s+scommesse|pagelle|voti|"
    r"promo\s+code|coupon|sconto|black\s+friday|oroscopo|sanremo|gossip)\b",
    re.I,
)

SPORT_NEWS_KEEP_RE = re.compile(
    r"\b(?:italia\s*team|coni|scherma|fioretto|spada|sciabola|macchi|marini|errigo|volpi|favaretto|"
    r"sci\s+alpino|slalom|discesa|super-?g|gigante|goggia|brignone|paris|vinatzer|casse|"
    r"slittino|fischnaller|v[öo]tter|oberhofer|sci\s+di\s+fondo|graz|pellegrino|barp|"
    r"europei\s+(?:di\s+)?cross|corsa\s+campestre|battocletti|mezza\s+maratona|palmero|atletica|"
    r"ciclocross|casasola|snowboard(?:\s+cross)?|moioli|coratti|skicross|ski\s*cross|deromedis|"
    r"skeleton|bagnis|\bbob\b|baumgartner|mircea|biathlon|giacomel|vittozzi|wierer|"
    r"pallavolo|volley|superlega|serie\s*a1|serie\s*a2|lvf|cev\b|champions\s+league|mondiale\s+per\s+club|coppa\s+italia\s+frecciarossa|"
    r"conegliano|perugia|civitanova|modena|piacenza|scandicci|novara|chieri|vallefoglia|bergamo|consolini|trento|verona|egonu|antropova|velasco|de\s+giorgi|"
    r"basket|pallacanestro|lba|virtus\s+bologna|olimpia\s+milano|reyer|derthona|tortona|brescia|sassari|varese|trieste|eurolega|eurocup|italbasket|"
    r"pallanuoto|settebello|setterosa|rugby|italrugby|sei\s+nazioni|tuffi|pellacani|tocci|"
    r"surf|fioravanti|pipe\s+masters|wsl|"
    r"oro|argento|bronzo|podio|vittoria|vince|trionfa|record\s+italiano|coppa\s+del\s+mondo|mondiali|europei)\b",
    re.I,
)


def _categorizza_notizia_sport(txt):
    low = _ascii_fold(txt)
    if re.search(r"\b(?:basket|pallacanestro|lba|virtus|olimpia|reyer|derthona|tortona|italbasket|eurolega|eurocup|pianeta\s*basket|sportando)\b", low):
        return "🏀 Basket Italiano"
    if re.search(r"\b(?:pallavolo|volley|superlega|serie\s*a1|lvf|cev|conegliano|perugia|civitanova|scandicci|novara|chieri|egonu|antropova|velasco|de\s+giorgi|mondiale\s+per\s+club)\b", low):
        return "🏐 Pallavolo"
    if re.search(r"\b(?:scherma|fioretto|spada|sciabola|macchi|marini|errigo|volpi|favaretto)\b", low):
        return "🤺 Scherma"
    if re.search(r"\b(?:atletica|cross|campestre|battocletti|mezza\s+maratona|palmero|ciclocross|casasola)\b", low):
        return "🏃 Atletica & Cross"
    if re.search(r"\b(?:rugby|italrugby|sei\s+nazioni|pallanuoto|settebello|setterosa)\b", low):
        return "🏉 Rugby & Pallanuoto"
    if re.search(r"\b(?:tuffi|surf|fioravanti|wsl|pipe\s+masters|italia\s*team|coni)\b", low) and not re.search(r"\b(?:sci|slittino|bob|skeleton|snowboard|skicross|biathlon)\b", low):
        return "🏄 Tuffi, Surf & Italia Team"
    if re.search(r"\b(?:sci\s+alpino|sci\s+di\s+fondo|slittino|bob|skeleton|snowboard|skicross|ski\s*cross|biathlon|salto\s+con|combinata|pattinaggio|short\s*track|speed\s+skating|slalom|discesa|super-?g|gigante|fischnaller|votter|oberhofer|graz|moioli|coratti|deromedis|bagnis|baumgartner|goggia|vinatzer|giacomel)\b", low):
        return "⛷️ Sport Invernali"
    return "🏅 Italia Team & Altri"


def _sport_story_signature(txt):
    low = _ascii_fold(txt)
    for key, pat in (
        ("fioravanti_surf", r"\bfioravanti\b.*\bsurf|pipe\s+masters\b"),
        ("macchi_shanghai", r"\bmacchi\b.*\bshanghai|fioretto\b"),
        ("votter_yanqing", r"\bv[o]?tter\b.*\boberhofer\b|\byanqing\b"),
        ("fischnaller_pyeong", r"\bfischnaller\b.*\bpyeongchang\b"),
        ("graz_davos", r"\bgraz\b.*\bdavos\b"),
        ("battocletti_cross", r"\bbattocletti\b.*\b(?:belgrado|cross|europei)\b"),
        ("palmero_mezza", r"\bpalmero\b.*\b(?:siviglia|mezza|record)\b"),
        ("casasola_cx", r"\bcasasola\b.*\b(?:anversa|koksijde|loenhout|ciclocross)\b"),
        ("moioli_cervinia", r"\bmoioli\b.*\bcervinia\b"),
        ("coratti_carezza", r"\bcoratti\b.*\bcarezza\b"),
        ("deromedis_sx", r"\bderomedis\b.*\b(?:san\s+candido|val\s+thorens|skicross)\b"),
        ("bagnis_cortina", r"\bbagnis\b.*\bcortina\b"),
        ("baumgartner_cortina", r"\bbaumgartner\b.*\bcortina\b"),
    ):
        if re.search(pat, low):
            return f"sport:{key}"
    return None


def _scarica_coni_notizie(cutoff_dt):
    out = []
    html = _http_text("https://www.coni.it/it/archivio-dal-mondo-sportivo.html", timeout=12, impersonate=True)
    if not html:
        return out
    sp = BeautifulSoup(html, "html.parser")
    seen_t = set()
    for card in sp.find_all(["article", "li", "div"]):
        txt = _clean_html(card.get_text(" | ", strip=True))
        if not (45 <= len(txt) <= 750) or txt.count("|") > 14:
            continue
        m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)\b", txt.lower())
        if not m_d:
            continue
        try:
            dt = datetime(int(m_d.group(3)), MONTHS_EN_IT[m_d.group(2)], int(m_d.group(1)), 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            continue
        if dt < cutoff_dt:
            continue
        parts = [p.strip() for p in txt.split("|") if p.strip() and not re.search(r"^\d{1,2}\s+\w+\s+202\d$", p.strip(), re.I)]
        if len(parts) < 2:
            continue
        tag = parts[0] if len(parts[0]) <= 32 else ""
        body = " ".join(parts[1:] if tag else parts)
        if len(body) < 25 or body[:55].lower() in seen_t:
            continue
        seen_t.add(body[:55].lower())
        a_el = card.find("a", href=True)
        href = urljoin("https://www.coni.it/", a_el["href"]) if a_el else "https://www.coni.it/it/archivio-dal-mondo-sportivo.html"
        tit = f"{tag}: {body[:140]}" if tag else body[:145]
        out.append({
            "title": tit.rstrip(" ,;-") + ("..." if len(body) > 145 and not tag else ""),
            "desc": body[:240],
            "url": href,
            "pub": dt.isoformat(),
            "source": "CONI • Italia Team",
            "source_url": "https://www.coni.it",
            "_is_gn": False,
        })
    return out


def _host_sport_trusted(url_or_dom, src_lbl=""):
    host = urlparse(url_or_dom if "://" in (url_or_dom or "") else f"https://{url_or_dom or ''}").netloc.lower().removeprefix("www.")
    if any(host == d or host.endswith(f".{d}") for d in TRUSTED_SPORT_NEWS_DOMAINS):
        return True
    low_s = (src_lbl or "").lower()
    return any(d.split(".")[0] in low_s for d in TRUSTED_SPORT_NEWS_DOMAINS)


def aggiorna_notizie_sport():
    now = _now_roma()
    print("🏆 Aggiorno sezione Notizie di Sport (CONI, Italia Team, Invernali, Volley, Scherma, Basket IT)...")

    rss_sport = [
        ("VolleyNews.it", "https://www.volleynews.it/feed/"),
        ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/"),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/"),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/"),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/"),
        ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/"),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/"),
        ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/"),
        ("Sportando", "https://sportando.basketball/feed/"),
        ("Backdoor Podcast", "https://www.backdoorpodcast.com/feed/"),
        ("OA Sport", "https://www.oasport.it/feed/"),
    ]

    gn_queries = [
        ("GN Italia Team", '("Italia Team" OR CONI) (podio OR oro OR argento OR bronzo OR vittoria) when:14d'),
        ("GN Invernali", '("sci alpino" OR "sci di fondo" OR slittino OR skeleton OR bob OR skicross OR "snowboard cross" OR snowboard) (Italia OR FISI OR podio OR Coppa) when:14d'),
        ("GN Volley", '(SuperLega OR "Serie A1" OR "Coppa Italia Frecciarossa" OR "CEV Champions" OR "Champions League" OR Nazionale OR Velasco OR "De Giorgi" OR Egonu OR Conegliano OR Perugia) (volley OR pallavolo) -formazioni -"dove vedere" when:14d'),
        ("GN Basket IT", '(site:pianetabasket.com OR site:basketinside.com OR site:dailybasket.it OR site:legabasket.it) when:7d'),
        ("GN Scherma & Cross", '(scherma OR "Europei di cross" OR "mezza maratona" OR ciclocross) (Italia OR podio OR oro OR vittoria) when:14d'),
        ("GN Waterpolo Rugby Surf Tuffi", '(pallanuoto OR Settebello OR Setterosa OR Italrugby OR tuffi OR Fioravanti) (Italia OR vittoria OR podio OR WSL OR Nazionale) when:14d'),
    ]
    gn_urls = [
        (lbl, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=it&gl=IT&ceid=IT:it")
        for lbl, q in gn_queries
    ]

    raw_items = []
    ex_n = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex_n.submit(_http_text, url, None, 10, False): (src, url) for src, url in rss_sport + gn_urls}
    done, _ = concurrent.futures.wait(futs, timeout=40)
    for fut in done:
        src, _ = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = it["source"] or src
                it["_is_gn"] = src.startswith("GN ")
                raw_items.append(it)
        except Exception:
            pass
    ex_n.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=14)
    future_limit = now + timedelta(days=1)
    raw_items.extend(_scarica_coni_notizie(cutoff_dt))

    candidates = []
    for it in raw_items:
        raw_tit, desc, url = it["title"], it["desc"], it["url"]
        if not raw_tit or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        src_u = it.get("source_url", "")
        if it.get("_is_gn") and not _host_sport_trusted(src_u, src_lbl):
            continue
        title, outlet_tail = _strip_outlet_suffix(raw_tit, is_gn=it.get("_is_gn", False))
        if outlet_tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = outlet_tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue

        desc_clean = _clean_rights_desc(desc, title, src_lbl)
        full = f"{title} {desc_clean}".strip()
        if SPORT_NEWS_EXCL_RE.search(title) or SPORT_NEWS_EXCL_RE.search(desc_clean):
            continue
        low_s = src_lbl.lower()
        is_basket_src = any(k in low_s for k in ("pianeta basket", "sportando", "backdoor", "basket inside", "daily basket", "legabasket"))
        is_volley_src = any(k in low_s for k in ("volleynews", "ivolley", "legavolley", "lvf.sport", "oa sport • volley"))
        if not is_basket_src and not is_volley_src and not SPORT_NEWS_KEEP_RE.search(full):
            continue
        if not is_basket_src and not is_volley_src and not re.search(r"\b(?:vince|vittoria|trionfa|oro|argento|bronzo|podio|second[oa]|terz[oa]|prim[oa]|record|classifica|batt[eu]|supera|qualifica|finale|semifinale|medaglia|italia|azzurr[oaie]|coni|fisi)\b", full, re.I):
            continue

        cat = "🏀 Basket Italiano" if is_basket_src else ("🏐 Pallavolo" if is_volley_src else _categorizza_notizia_sport(full))
        score = (0 if it.get("_is_gn") else 40) + (0 if "news.google.com" in url else 20) + (25 if any(k in low_s for k in ("coni", "oa sport", "volleynews", "pianeta basket", "sportando")) else 0) + (10 if desc_clean else 0)

        candidates.append({
            "titolo": title,
            "riassunto": desc_clean,
            "url": url,
            "fonte": src_lbl or "Sport News",
            "categoria": cat,
            "italia": _is_italia_news(f"{title} {desc_clean} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "_score": score,
            "_story": _sport_story_signature(full),
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    results, seen_u, seen_t, seen_stories, seen_toks = [], set(), set(), [], []
    for item in candidates:
        u, tn, st, toks = item["url"], item["_t_norm"], item["_story"], item["_toks"]
        if u in seen_u or tn in seen_t:
            continue
        if st and any(sk == st and abs(sts - item["ts"]) <= 5 * 86400 for sk, sts in seen_stories):
            continue
        if any(_jaccard(toks, ot) >= 0.55 and abs(ots - item["ts"]) <= 4 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(u)
        seen_t.add(tn)
        if st:
            seen_stories.append((st, item["ts"]))
        seen_toks.append((toks, item["ts"]))
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    results.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = results[:75]
    _enrich_missing_summaries(results, max_fetch=18)
    with open(OUTPUT_NOTIZIE, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"🏆 Salvate {len(results)} notizie sportive in {OUTPUT_NOTIZIE} (Volley: {sum(1 for x in results if x.get('categoria') == '🏐 Pallavolo')})")

    basket_only = [it for it in results if it.get("categoria") == "🏀 Basket Italiano"][:35]
    with open(OUTPUT_BASKET_IT, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"🏀 Salvate {len(basket_only)} notizie Basket Italiano in {OUTPUT_BASKET_IT}")


# ==============================================================================
# SEZIONE 3: CALCIOMERCATO -> calciomercato.json (solo vere notizie di mercato!)
# ==============================================================================

TRUSTED_MERCATO_DOMAINS = {
    "tuttomercatoweb.com", "calciomercato.com", "gianlucadimarzio.com",
    "alfredopedulla.com", "transfermarkt.it", "gazzetta.it",
    "corrieredellosport.it", "tuttosport.com", "sport.sky.it", "calcioefinanza.it",
}

MERCATO_KEEP_RE = re.compile(
    r"\b(?:calciomercato|mercato|trattativ\w*|accord[oi]|acquist\w*|cession[ei]|cedut[oa]|"
    r"prestit[oi]|rinnov[oi]|ufficial[ei]|firma\w*|contratto|ingaggi\w*|offerta|offerte|"
    r"rilanci[oa]|scambi[oi]|rescission\w*|svincolat[oa]|parametro\s+zero|clausola|"
    r"riscatt\w*|diritto\s+di\s+riscatto|obbligo\s+di\s+riscatto|esonero|esonerat[oa]|"
    r"nuovo\s+allenatore|panchina|sondaggi[oi]|bloccato|affare\s+fatto|fumata\s+bianca|"
    r"visite\s+mediche|retroscena\s+di\s+mercato|blitz|obiettivo\s+di\s+mercato|"
    r"in\s+uscita|in\s+entrata|colpo\s+di|innesto|rinforzo|prolungamento|cessione|"
    r"riacquisto|richiesta\s+d[ia]|prezzo\s+del|valutazione|assalto|corteggiamento|duello\s+di\s+mercato)\b",
    re.I,
)
MERCATO_TITLE_STRONG_RE = re.compile(
    r"\b(?:calciomercato|mercato|trattativ\w*|ufficiale|firma|cessione|prestito|rinnovo|"
    r"acquisto|scambio|rescissione|svincolato|parametro\s+zero|visite\s+mediche|esonero|"
    r"esonerato|affare\s+fatto|offerta|clausola|prolungamento|riscatto)\b",
    re.I,
)
MERCATO_EXCL_RE = re.compile(
    r"\b(?:pagelle|voti|moviola|cronaca|tabellino|probabili\s+formazioni|formazioni\s+ufficiali|"
    r"dove\s+veder(?:la|lo|e)|a\s+che\s+ora|diretta\s+tv|risultato|highlights|sintesi|"
    r"conferenza\s+(?:stampa\s+)?pre|supercoppa(?:\s+italiana)?|finale\s+di\s+supercoppa|"
    r"arbitro|designazioni|esito\s+esami|bollettino\s+medico|convocati|classifica\s+serie|"
    r"le\s+parole\s+di|il\s+punto\s+sulla\s+giornata|top\s+11|flop\s+11)\b",
    re.I,
)


def aggiorna_calciomercato():
    now = _now_roma()
    print("🔁 Aggiorno sezione Calciomercato (filtro stretto anti-Supercoppa)...")
    rss_mercato = [
        ("TUTTOmercatoWEB", "https://www.tuttomercatoweb.com/rss/"),
        ("Calciomercato.com", "https://www.calciomercato.com/feed"),
        ("Gianluca Di Marzio", "https://gianlucadimarzio.com/it/feed"),
        ("Alfredo Pedullà", "https://www.alfredopedulla.com/feed/"),
        (
            "Google News Mercato IT",
            "https://news.google.com/rss/search?q="
            + quote_plus('(calciomercato OR trattativa OR "affare fatto" OR prestito OR rinnovo OR cessione OR acquisto OR svincolato OR rescissione) (site:tuttomercatoweb.com OR site:calciomercato.com OR site:gianlucadimarzio.com OR site:alfredopedulla.com OR site:transfermarkt.it) -supercoppa -pagelle -moviola -"dove vedere" when:5d')
            + "&hl=it&gl=IT&ceid=IT:it",
        ),
    ]
    raw_items = []
    ex_m = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    futs = {ex_m.submit(_http_text, u, None, 10, False): src for src, u in rss_mercato}
    done, _ = concurrent.futures.wait(futs, timeout=26)
    for fut in done:
        src = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = it["source"] or src
                it["_is_gn"] = src.startswith("Google News")
                raw_items.append(it)
        except Exception:
            pass
    ex_m.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=5)
    future_limit = now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_tit, desc, url = it["title"], it["desc"], it["url"]
        if not raw_tit or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        src_u = it.get("source_url", "")
        if it.get("_is_gn"):
            host = urlparse(src_u if "://" in src_u else f"https://{src_u}").netloc.lower().removeprefix("www.")
            if not (any(host == d or host.endswith(f".{d}") for d in TRUSTED_MERCATO_DOMAINS) or any(d.split(".")[0] in src_lbl.lower() for d in TRUSTED_MERCATO_DOMAINS)):
                continue
        title, tail = _strip_outlet_suffix(raw_tit, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_clean = _clean_rights_desc(desc, title, src_lbl)
        full_txt = f"{title} {desc_clean}".strip()
        # FILTRO STRETTO: solo vere notizie di mercato, fuori cronache/Supercoppa/pagelle!
        if not MERCATO_KEEP_RE.search(full_txt):
            continue
        if MERCATO_EXCL_RE.search(title) and not MERCATO_TITLE_STRONG_RE.search(title):
            continue
        low_f = full_txt.lower()
        cat = (
            "✅ Ufficiale" if re.search(r"\bufficiale\b|\bcomunicato\b|\bfirma\b|\bacquisto\b|\brescissione\b|\baffare\s+fatto\b", low_f)
            else ("🇮🇹 Serie A" if re.search(r"\b(?:juve|juventus|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|como|parma|udinese|genoa|cagliari|verona|lecce|serie\s*a)\b", low_f)
                  else "🌍 Estero & Altri")
        )
        candidates.append({
            "titolo": title,
            "riassunto": desc_clean,
            "url": url,
            "fonte": src_lbl or "Calciomercato",
            "categoria": cat,
            "italia": cat in ("🇮🇹 Serie A", "✅ Ufficiale") and _is_italia_news(full_txt),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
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
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    results = results[:45]
    _enrich_missing_summaries(results, max_fetch=16)
    with open(OUTPUT_CALCIOMERCATO, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"🔁 Salvate {len(results)} notizie Calciomercato in {OUTPUT_CALCIOMERCATO}")


# ==============================================================================
# SEZIONE 4: SPORT USA (NFL + ProFootballTalk, NBA, NHL, MLB, NCAA) -> sport_usa.json
# ==============================================================================

TRUSTED_USA_DOMAINS = {
    "espn.com", "cbssports.com", "nbcsports.com", "foxsports.com", "sports.yahoo.com",
    "nfl.com", "nba.com", "nhl.com", "mlb.com", "si.com", "theathletic.com",
    "bleacherreport.com", "sportico.com", "frontofficesports.com", "apnews.com",
    "oasport.it", "gazzetta.it", "sport.sky.it",
}


def _categorizza_sport_usa(txt):
    low = _ascii_fold(txt)
    if re.search(r"\b(?:nfl|super\s+bowl|quarterback|touchdown|chiefs|eagles|bills|49ers|cowboys|packers|ravens|lions|steelers|dolphins|bengals|jets|giants|profootballtalk)\b", low):
        return "🏈 NFL"
    if re.search(r"\b(?:nba|lakers|celtics|warriors|bucks|nuggets|knicks|heat|suns|mavericks|sixers|76ers|thunder|spurs|lebron|curry|jokic|doncic|wembanyama|banchero|fontecchio)\b", low):
        return "🏀 NBA"
    if re.search(r"\b(?:nhl|stanley\s+cup|hockey|ovechkin|mcdavid|crosby|bruins|rangers|maple\s+leafs|oilers|panthers)\b", low):
        return "🏒 NHL"
    if re.search(r"\b(?:mlb|world\s+series|baseball|yankees|dodgers|ohtani|astros|braves|phillies|mets)\b", low):
        return "⚾ MLB"
    if re.search(r"\b(?:ncaa|college\s+football|college\s+basketball|march\s+madness|bowl|cfp|heisman)\b", low):
        return "🎓 NCAA"
    return "🇺🇸 Sport USA"


def _host_usa_trusted(url_or_dom, src_lbl=""):
    host = urlparse(url_or_dom if "://" in (url_or_dom or "") else f"https://{url_or_dom or ''}").netloc.lower().removeprefix("www.")
    if any(host == d or host.endswith(f".{d}") for d in TRUSTED_USA_DOMAINS):
        return True
    low_s = (src_lbl or "").lower()
    return any(d.split(".")[0] in low_s for d in TRUSTED_USA_DOMAINS)


def aggiorna_sport_usa():
    now = _now_roma()
    print("🇺🇸 Aggiorno sezione Sport USA (+ ProFootballTalk, NFL, NBA, NHL, MLB, NCAA)...")
    transl_cache = _load_transl_cache()

    rss_usa = [
        ("ProFootballTalk", "https://www.nbcsports.com/profootballtalk.rss", "🏈 NFL"),
        ("ESPN • NFL", "https://www.espn.com/espn/rss/nfl/news", "🏈 NFL"),
        ("ESPN • NBA", "https://www.espn.com/espn/rss/nba/news", "🏀 NBA"),
        ("ESPN • NHL", "https://www.espn.com/espn/rss/nhl/news", "🏒 NHL"),
        ("ESPN • MLB", "https://www.espn.com/espn/rss/mlb/news", "⚾ MLB"),
        ("ESPN • NCAA Football", "https://www.espn.com/espn/rss/ncf/news", "🎓 NCAA"),
        ("ESPN • NCAA Basket", "https://www.espn.com/espn/rss/ncb/news", "🎓 NCAA"),
        ("CBS Sports • NFL", "https://www.cbssports.com/rss/headlines/nfl/", "🏈 NFL"),
        ("CBS Sports • NBA", "https://www.cbssports.com/rss/headlines/nba/", "🏀 NBA"),
        ("CBS Sports • NHL", "https://www.cbssports.com/rss/headlines/nhl/", "🏒 NHL"),
        ("CBS Sports • MLB", "https://www.cbssports.com/rss/headlines/mlb/", "⚾ MLB"),
        ("CBS Sports • CFB", "https://www.cbssports.com/rss/headlines/college-football/", "🎓 NCAA"),
        ("Yahoo Sports • NBA", "https://sports.yahoo.com/nba/rss/", "🏀 NBA"),
        ("Yahoo Sports • NFL", "https://sports.yahoo.com/nfl/rss/", "🏈 NFL"),
        ("OA Sport • Sport USA", "https://www.oasport.it/category/basket/nba/feed/", "🏀 NBA"),
    ]

    raw_items = []
    ex_u = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex_u.submit(_http_text, url, None, 10, False): (src, cat_hint) for src, url, cat_hint in rss_usa}
    done, _ = concurrent.futures.wait(futs, timeout=30)
    for fut in done:
        src, cat_hint = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = src
                it["_cat_hint"] = cat_hint
                raw_items.append(it)
        except Exception:
            pass
    ex_u.shutdown(wait=False, cancel_futures=True)

    existing_by_url = {}
    if os.path.exists(OUTPUT_SPORT_USA):
        try:
            with open(OUTPUT_SPORT_USA, "r", encoding="utf-8") as f:
                old_u = json.load(f)
                for n in (old_u.get("notizie") or old_u.get("items") or []):
                    if n.get("url"):
                        existing_by_url[n["url"]] = n
        except Exception:
            pass

    cutoff_dt = now - timedelta(days=7)
    future_limit = now + timedelta(days=1)
    candidates = []

    for it in raw_items:
        raw_tit, desc, url = it["title"], it["desc"], it["url"]
        if not raw_tit or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        if not _host_usa_trusted(url, src_lbl):
            continue
        title, outlet_tail = _strip_outlet_suffix(raw_tit, is_gn=False)
        if outlet_tail and not src_lbl:
            src_lbl = outlet_tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_clean = _clean_rights_desc(desc, title, src_lbl)
        if BAD_NEWS_RE.search(title) or SPORT_NEWS_EXCL_RE.search(title):
            continue

        cat = _categorizza_sport_usa(f"{title} {desc_clean}")
        if cat == "🇺🇸 Sport USA" and it.get("_cat_hint"):
            cat = it["_cat_hint"]

        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_clean,
            "url": url,
            "fonte": src_lbl or "Sport USA",
            "categoria": cat,
            "italia": _is_italia_news(f"{title} {desc_clean}"),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if _looks_italian(title) else "Tradotta IT",
            "_is_it_orig": _looks_italian(title),
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    # Priorità a notizie Italia + più recenti; traduce SOLO i primi 50 dopo dedupe!
    candidates.sort(key=lambda x: (1 if x.get("italia") else 0, x["ts"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(_jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)

    selected.sort(key=lambda x: x.get("ts", 0), reverse=True)
    selected = selected[:50]

    results = []
    for item in selected:
        raw_t = item["titolo"]
        raw_d = item["riassunto"]
        old_item = existing_by_url.get(item["url"])
        if not item.get("_is_it_orig"):
            tr_t = html_lib.unescape(old_item["titolo"]) if old_item and _looks_italian(old_item.get("titolo", "")) else _translate_rights_text(raw_t, transl_cache)
            if tr_t != raw_t:
                item["titolo_orig"] = raw_t
            item["titolo"] = tr_t
        if raw_d and not _looks_italian(raw_d):
            tr_d = html_lib.unescape(old_item["riassunto"]) if old_item and old_item.get("riassunto") and _looks_italian(old_item["riassunto"]) else _translate_rights_text(raw_d, transl_cache)
            item["riassunto"] = "" if tr_d.lower() in BAD_TRANSL_CACHE_VALUES else tr_d
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    _enrich_missing_summaries(results, max_fetch=16, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    with open(OUTPUT_SPORT_USA, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"🇺🇸 Salvate {len(results)} notizie Sport USA in {OUTPUT_SPORT_USA} (PFT: {sum(1 for x in results if 'ProFootballTalk' in x.get('fonte', ''))})")


# ==============================================================================
# SEZIONE 5: FANTASY SPORTS USA -> fantasy_usa.json (con anteprime complete!)
# ==============================================================================

TRUSTED_FANTASY_DOMAINS = {
    "espn.com", "cbssports.com", "sports.yahoo.com", "rotowire.com",
    "fantasypros.com", "rotoballer.com", "nbcsports.com", "nfl.com",
    "nba.com", "nhl.com", "mlb.com", "si.com", "theathletic.com",
}
FANTASY_KW_RE = re.compile(
    r"\b(?:fantasy|waiver|sleepers?|start\s*(?:/|and)?\s*sit|start\s*'em|sit\s*'em|rankings?|trade\s+value|buy\s+low|sell\s+high|"
    r"depth\s+chart|injury\s+report|questionable|doubtful|out\s+for|placed\s+on\s+ir|activated|projected|"
    r"streaming\s+options?|lineup|roster|dynasty|keeper|mock\s+draft|ppr|dfs|breakout|busts?)\b",
    re.I,
)


def _categorizza_fantasy_usa(txt, hint=""):
    low = _ascii_fold(txt)
    if hint:
        return hint
    if re.search(r"\b(?:nfl|qb|rb|wr|te|ppr|touchdown|quarterback|super\s+bowl|waiver.*nfl)\b", low):
        return "🏈 Fantasy NFL"
    if re.search(r"\b(?:nba|basketball|rebounds?|assists?|triple-double|lakers|celtics|warriors|bucks|knicks)\b", low):
        return "🏀 Fantasy NBA"
    if re.search(r"\b(?:mlb|baseball|pitcher|closer|saves|hitter|home\s+run|yankees|dodgers|spring\s+training)\b", low):
        return "⚾ Fantasy MLB"
    if re.search(r"\b(?:nhl|hockey|goalie|skater|power\s+play|hat\s+trick)\b", low):
        return "🏒 Fantasy NHL"
    if re.search(r"\b(?:college\s+football|cfb|ncaa|devy|heisman|bowl|portal)\b", low):
        return "🎓 Fantasy CFB"
    return "🏈 Fantasy NFL"


def aggiorna_fantasy_usa():
    now = _now_roma()
    print("🎮 Aggiorno sezione Fantasy Sports USA (RotoBaller, FantasyPros, PFT, ESPN + anteprime)...")
    transl_cache = _load_transl_cache()

    gn_fantasy = [
        ("Fantasy NFL", "🏈 Fantasy NFL", 'fantasy NFL (waiver OR injury OR "start sit" OR rankings OR sleeper OR ESPN) when:5d'),
        ("Fantasy NBA", "🏀 Fantasy NBA", 'fantasy NBA (waiver OR injury OR rankings OR sleeper OR ESPN OR RotoWire) when:5d'),
        ("Fantasy MLB", "⚾ Fantasy MLB", 'fantasy MLB (rankings OR sleeper OR trade OR ESPN OR RotoWire OR prospect) when:7d'),
        ("Fantasy NHL", "🏒 Fantasy NHL", 'fantasy NHL (waiver OR injury OR goalie OR sleeper OR ESPN OR RotoWire) when:5d'),
        ("Fantasy CFB", "🎓 Fantasy CFB", '("college football" fantasy OR "devy" OR "campus to canton" OR Heisman OR portal) (ESPN OR RotoWire OR CBS) when:7d'),
    ]
    sources = [
        # Feed RSS diretti CON anteprima vera (priorità alta su Google News!)
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("ProFootballTalk", "🏈 Fantasy NFL", "https://www.nbcsports.com/profootballtalk.rss", False),
        ("ESPN • NFL", "🏈 Fantasy NFL", "https://www.espn.com/espn/rss/nfl/news", False),
        ("ESPN • NBA", "🏀 Fantasy NBA", "https://www.espn.com/espn/rss/nba/news", False),
        ("ESPN • MLB", "⚾ Fantasy MLB", "https://www.espn.com/espn/rss/mlb/news", False),
        ("ESPN • NHL", "🏒 Fantasy NHL", "https://www.espn.com/espn/rss/nhl/news", False),
        ("ESPN • CFB", "🎓 Fantasy CFB", "https://www.espn.com/espn/rss/ncf/news", False),
    ] + [
        (lbl, cat, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-US&gl=US&ceid=US:en", True)
        for lbl, cat, q in gn_fantasy
    ]

    raw_items = []
    ex_f = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex_f.submit(_http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=30)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in _extract_rss_items(fut.result()):
                it["source"] = it["source"] or src if is_gn else src
                it["_cat"] = cat
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex_f.shutdown(wait=False, cancel_futures=True)

    existing_by_url = {}
    if os.path.exists(OUTPUT_FANTASY_USA):
        try:
            with open(OUTPUT_FANTASY_USA, "r", encoding="utf-8") as f:
                old_f = json.load(f)
                for n in (old_f.get("notizie") or []):
                    if n.get("url"):
                        existing_by_url[n["url"]] = n
        except Exception:
            pass

    cutoff_dt = now - timedelta(days=7)
    future_limit = now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_tit, desc, url = it["title"], it["desc"], it["url"]
        if not raw_tit or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        src_u = it.get("source_url", "")
        if it.get("_is_gn"):
            host = urlparse(src_u if "://" in src_u else f"https://{src_u}").netloc.lower().removeprefix("www.")
            if not (any(host == d or host.endswith(f".{d}") for d in TRUSTED_FANTASY_DOMAINS) or any(d.split(".")[0] in src_lbl.lower() for d in TRUSTED_FANTASY_DOMAINS)):
                continue
        title, tail = _strip_outlet_suffix(raw_tit, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = _parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_clean = _clean_rights_desc(desc, title, src_lbl)
        is_direct_fantasy = src_lbl in ("RotoBaller", "FantasyPros")
        if not it.get("_is_gn") and not is_direct_fantasy and not FANTASY_KW_RE.search(f"{title} {desc_clean}"):
            continue
        cat_fin = _categorizza_fantasy_usa(f"{title} {desc_clean}", hint=it.get("_cat", ""))
        score = (0 if it.get("_is_gn") else 30) + (25 if len(desc_clean) >= 35 else 0) + (10 if is_direct_fantasy else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_clean,
            "url": url,
            "fonte": src_lbl or "Fantasy USA",
            "categoria": cat_fin,
            "italia": False,
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "Tradotta IT",
            "_score": score,
            "_toks": _title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", _ascii_fold(title))[:58],
        })

    # Priorità ai feed diretti con anteprima vera -> niente più card Fantasy vuote!
    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    selected, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(_jaccard(item["_toks"], ot) >= 0.58 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        selected.append(item)

    selected.sort(key=lambda x: x.get("ts", 0), reverse=True)
    selected = selected[:50]

    results = []
    for item in selected:
        raw_t = item["titolo"]
        raw_d = item["riassunto"]
        old_item = existing_by_url.get(item["url"])
        tr_t = html_lib.unescape(old_item["titolo"]) if old_item and _looks_italian(old_item.get("titolo", "")) else _translate_rights_text(raw_t, transl_cache)
        if tr_t != raw_t:
            item["titolo_orig"] = raw_t
        item["titolo"] = tr_t
        if raw_d:
            item["riassunto"] = html_lib.unescape(old_item["riassunto"]) if old_item and old_item.get("riassunto") and _looks_italian(old_item["riassunto"]) else _translate_rights_text(raw_d, transl_cache)
        results.append({k: v for k, v in item.items() if not k.startswith("_")})

    # Arricchisce anche eventuali anteprime ancora vuote/corte con og:description + primo <p>!
    _enrich_missing_summaries(results, max_fetch=24, transl_cache=transl_cache)
    _save_transl_cache(transl_cache)
    with open(OUTPUT_FANTASY_USA, "w", encoding="utf-8") as f:
        json.dump(
            {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
            f,
            ensure_ascii=False,
            indent=2,
        )
    with_prev = sum(1 for x in results if len((x.get("riassunto") or "").strip()) >= 25)
    print(f"🎮 Salvate {len(results)} notizie Fantasy Sports USA in {OUTPUT_FANTASY_USA} (con anteprima: {with_prev}/{len(results)})")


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
