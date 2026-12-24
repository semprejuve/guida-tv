import concurrent.futures
import html as html_lib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from dati_tv import *


def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


def _log_src(src, url="", msg="", status=None):
    parts = [f"⚠️ [{src}]"]
    if status is not None:
        parts.append(f"HTTP {status}")
    if msg:
        parts.append(str(msg))
    if url:
        parts.append(f"({url})")
    print(" ".join(parts))


def _is_cf_block(text):
    low = (text or "")[:4000].lower()
    return (
        "just a moment" in low
        or "attention required" in low
        or "cf-browser-verification" in low
        or "enable javascript and cookies to continue" in low
    )


def _safe_get(url, src="HTTP", timeout=14, headers=None, impersonate=True, verify=True, retry_on_403=False):
    try:
        try:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, verify=verify, retry_on_403=retry_on_403)
        except TypeError:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, verify=verify)
        if r.status_code != 200:
            cf = " [CF]" if _is_cf_block(r.text) else ""
            _log_src(src, url, f"{cf}".strip(), status=r.status_code)
            return None
        if _is_cf_block(r.text):
            _log_src(src, url, "blocco Cloudflare / JS challenge", status=r.status_code)
            return None
        return r
    except Exception as e:
        _log_src(src, url, f"{type(e).__name__}: {e}")
        return None


WIKI_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}

MESI_IT = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
}

MESI_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

LAST_IT_STATS = {}
LAST_WINTER_VENUES = set()          # SOLO sedi attive OGGI (non più l'intera settimana!)
LAST_WINTER_VENUES_BY_DATE = {}     # {YYYY-MM-DD: set(sedi)}

_GENERALIST_IT_CHANS = {"Canale 5", "Italia 1", "20 Mediaset", "La7", "Nove", "DMAX", "Rai 1", "Rai 3"}
_WINTER_SPORTS_IT = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Slittino", "Pattinaggio"}
_WINTER_PLACEHOLDER_IT_RE = re.compile(
    r"^(?:sci\s+alpino(?:\s+(?:uomini|donne))?|snowboard(?:\s+(?:uomini|donne))?|"
    r"biathlon\s*(?:&|e)?\s*fondo|biathlon|sci\s+di\s+fondo|pattinaggio(?:\s+di\s+figura(?:\s+(?:uomini|donne))?)?|"
    r"sci\s+freestyle|slittino|bob(?:\s*&\s*skeleton)?)$",
    re.I,
)
_WINTER_TRAINING_IT_RE = re.compile(
    r"\b(?:prov[ae]\s+cronometrat\w*|prove\s+ufficial\w*|training|ricognizion\w*|allanament\w*|allenament\w*)\b",
    re.I,
)
_HARD_REPLAY_IT_RE = re.compile(
    r"\b(?:replic[ah]e?|differita|replay|rerun|re-?run|re-?live|re-?air|re-?broadcast|zeitversetzt|zv\.?|hl\.?\s+|"
    r"highlights?|highlighty|sintesi|riassunt\w*|archivio|memory|amarcord|vintage|recap|wraparound|"
    r"features?|helden|look\s+ahead|big\s+bang\s+theory|zo\s+z[áa]znamu|z[áa]znam\w*|repr[íi]za|sest[řr]ih\w*|"
    r"rediffusion|redif\b|reprise|wiederholung|zusammenfassung|powt[óo]rka|skr[óo]t\w*|"
    r"herhaling\w*|samenvatting|ism[ée]tl[ée]s|[öo]sszefoglal[óo]|tekrar\w*|[öo]zet\w*|reluare|rezumat|"
    r"repetici[óo]n|diferido|repeti[çc][ãa]o|compacto|resumen|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"crouchy\s+(?:and|vs\.?)\s+cole|ebony\s+rainford|carsten\s+fu[ßs]{1,2}|taktik\s*[-–—]\s*fans|"
    r"pub\s*[-–—]\s*feeling|jovens\s+talentos|speciale\s+(?:il\s+202\d\s+)?atletica|"
    r"una\s+stagione\s+da|oltre\s+l['’]oro|la\s+forza\s+dell['’]acqua)\b",
    re.I,
)
_NA_OR_ASIA_VENUE_IT_RE = re.compile(
    r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|"
    r"park\s+city|whistler|salt\s+lake|sun\s+valley|nakiska|craigleith|breckenridge|"
    r"snowmass|yanqing|pechino|beijing|snow\s+ruyi|zhangjiakou|chongli|secret\s+garden|"
    r"harbin|shanghai|sapporo|pyeongchang|chongqing)\b",
    re.I,
)
_ITALIAN_DATE_START_RE = re.compile(
    r"^(?:(?:programma|palinsesto|orari|calendario|gare(?:\s+di)?|dirett[ae](?:\s+di)?|in\s+tv)\s+[:–—-]?\s*)?"
    r"(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?"
    r"(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b",
    re.I,
)
_ITALIAN_DATE_SLASH_RE = re.compile(
    r"\b(?:lun|mar|mer|gio|ven|sab|dom)[a-z.]*\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b",
    re.I,
)
_ITALIAN_DATE_ANY_RE = re.compile(
    r"\b(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?"
    r"(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b",
    re.I,
)


def _winter_it_live_ok(dt_ev, txt):
    low = (txt or "").lower()
    if _NA_OR_ASIA_VENUE_IT_RE.search(low):
        return dt_ev.hour >= 15 or dt_ev.hour <= 12
    return 9 <= dt_ev.hour <= 22


def _clean_it_title_prefix(s):
    s = re.sub(r"^\s*[•·\-–—]+\s*", "", (s or "").strip())
    s = re.sub(r"^\s*(?:le\s+semifinali|maschile|femminile|live:?|sporza:?|rechtstreeks:?)\s+", "", s, flags=re.I)
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", s, flags=re.I)
    s = re.sub(r",\s*(?:Basket|Ko[šs]arka|Fudbal|Nogomet|Rukomet|Odbojka|Tenis|Vaterpolo|Hokej)\s*$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _parse_article_pub_date(raw_str, fallback_dt):
    s = (raw_str or "").strip()
    if not s:
        return fallback_dt
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (dt.replace(tzinfo=ROME_TZ) if dt.tzinfo is None else dt.astimezone(ROME_TZ)).replace(hour=0, minute=0, second=0, microsecond=0)
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(s)
        return (dt.replace(tzinfo=ROME_TZ) if dt.tzinfo is None else dt.astimezone(ROME_TZ)).replace(hour=0, minute=0, second=0, microsecond=0)
    except Exception:
        return fallback_dt


def _has_explicit_italian_date(text):
    low = (text or "").lower()
    return bool(_ITALIAN_DATE_ANY_RE.search(low) or _ITALIAN_DATE_SLASH_RE.search(low))


def _build_dt_from_dm(g, mese, yr_raw, fallback_dt):
    anno = int(yr_raw) if yr_raw else fallback_dt.year
    if yr_raw and len(str(yr_raw)) == 2:
        anno = 2000 + int(yr_raw)
    if not yr_raw:
        if fallback_dt.month == 12 and mese == 1:
            anno += 1
        elif fallback_dt.month == 1 and mese == 12:
            anno -= 1
    try:
        return datetime(anno, mese, g, tzinfo=ROME_TZ)
    except Exception:
        return None


def _parse_italian_article_date(text, fallback_dt):
    low = (text or "").lower()
    m = _ITALIAN_DATE_ANY_RE.search(low)
    if m:
        dt = _build_dt_from_dm(int(m.group(1)), MESI_IT[m.group(2)], m.group(3), fallback_dt)
        if dt is not None:
            return dt
    ms = _ITALIAN_DATE_SLASH_RE.search(low)
    if ms:
        dt = _build_dt_from_dm(int(ms.group(1)), int(ms.group(2)), ms.group(3), fallback_dt)
        if dt is not None:
            return dt
    return fallback_dt


def _extract_inline_it_date(line, ref_dt):
    """Riconosce intestazioni/righe con data esplicita (es. 'Lunedì 28 dicembre', 'Martedì 29/12') evitando false date storiche in prosa."""
    s = re.sub(r"\s+", " ", (line or "")).strip()
    low = s.lower()
    if not s or len(s) > 120:
        return None
    if re.search(r"\b(?:scors[oa]|passat[oa]|precedente|record|storia|vint[oa]|battut[oa]|sconfitt[oa]|dal\s+\d|fino\s+al\s+\d)\b", low):
        return None
    m1 = _ITALIAN_DATE_START_RE.match(s)
    if m1:
        return _build_dt_from_dm(int(m1.group(1)), MESI_IT[m1.group(2).lower()], m1.group(3), ref_dt)
    m2 = _ITALIAN_DATE_SLASH_RE.search(low)
    if m2 and (len(s) <= 75 or m2.start() <= 25):
        return _build_dt_from_dm(int(m2.group(1)), int(m2.group(2)), m2.group(3), ref_dt)
    if len(s) <= 60 and not re.search(r"\bdel\s+\d{1,2}\s+", low):
        m3 = _ITALIAN_DATE_ANY_RE.search(low)
        if m3:
            return _build_dt_from_dm(int(m3.group(1)), MESI_IT[m3.group(2)], m3.group(3), ref_dt)
    return None


def _extract_html_lines(html_content):
    sp = BeautifulSoup(html_content or "", "html.parser")
    root = sp.find("article") or sp
    for br in root.find_all("br"):
        br.replace_with("\n")
    lines = []
    blocks = root.find_all(["p", "li", "h2", "h3", "h4", "tr"])
    if blocks:
        for blk in blocks:
            if blk.name != "tr" and blk.find(["p", "li", "tr"]):
                continue
            raw_txt = blk.get_text(" | " if blk.name == "tr" else " ")
            for sub in raw_txt.splitlines():
                ln = re.sub(r"\s+", " ", sub).strip()
                if ln:
                    lines.append(ln)
    else:
        for sub in root.get_text(" ").splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            if ln:
                lines.append(ln)
    return lines


def _hint_sport_from_title(tit):
    low = (tit or "").lower()
    for keys, sp_name in (
        (("equitazione", "dressage", "salto ostacoli", "fei"), "Equitazione"),
        (("scherma", "fencing", "fioretto", "spada", "sciabola"), "Scherma"),
        (("tiro a segno", "tiro a volo", "carabina", "pistola", "issf"), "Tiro a Segno"),
        (("pallanuoto", "waterpolo", "water polo"), "Pallanuoto"),
        (("volley", "pallavolo", "beach", "superlega", "serie a1"), "Pallavolo"),
        (("college basket", "ncaa basket", "march madness"), "College Basket (NCAA)"),
        (("nba", "wnba"), "NBA"),
        (("basket", "pallacanestro", "eurocup", "eurolega", "lba"), "Basket"),
        (("pallamano",), "Pallamano"),
        (("futsal", "calcio a 5"), "Futsal"),
        (("formula e", "formula 1"), "Formula 1"),
        (("motogp", "superbike", "moto2", "moto3"), "MotoGP"),
        (("wec", "le mans", "indycar", "formula 2", "rally", "dakar", "wrc"), "Motorsport"),
        (("rugby",), "Rugby"),
        (("tennistavolo", "table tennis", "ping pong", "wtt"), "Tennistavolo"),
        (("badminton", "bwf"), "Badminton"),
        (("tennis", "next gen", "open bls"), "Tennis"),
        (("golf", "ryder cup", "pga tour", "dp world", "masters"), "Golf"),
        (("ciclocross", "cyclo-cross", "ciclismo", "veldrijden", "azencross", "loenhout"), "Ciclismo"),
        (("cross", "atletica", "diamond league"), "Atletica"),
        (("triathlon", "ironman", "t100"), "Triathlon"),
        (("vela", "sailing", "america's cup", "sailgp", "regata"), "Vela"),
        (("curling",), "Curling"),
        (("ski cross", "skicross", "freestyle", "moguls", "slopestyle", "halfpipe"), "Sci Freestyle"),
        (("snowboard",), "Snowboard"),
        (("sci alpino", "campiglio", "3tre"), "Sci Alpino"),
        (("biathlon", "sci di fondo", "combinata nordica", "salto con gli sci"), "Biathlon & Fondo"),
        (("slittino", "luge"), "Slittino"),
        (("bob", "skeleton"), "Bob & Skeleton"),
        (("short track", "speed skating", "pattinaggio"), "Pattinaggio"),
        (("snooker", "freccette", "darts"), "Snooker & Darts"),
        (("boxe", "pugilato", "matchroom", "queensberry"), "Boxe"),
        (("judo", "lotta", "ijf", "uww"), "Judo & Lotta"),
        (("cricket",), "Cricket"),
        (("nuoto", "tuffi", "world aquatics"), "Nuoto"),
    ):
        if any(k in low for k in keys):
            return sp_name
    if re.search(r"\bf1\b", low):
        return "Formula 1"
    if re.search(r"\bf2\b", low):
        return "Motorsport"
    if re.search(r"\b(?:ufc|mma)\b", low):
        return "UFC & MMA"
    return ""


def _it_paese_for_channel(ch_name):
    if ch_name == "San Marino RTV":
        return "San Marino"
    if ch_name == "DAZN App Gratis (IT)":
        return "DAZN Free Italia"
    if ch_name in ("LVF - Serie A (YouTube)", "Lega Volley Femminile (YouTube)"):
        return "Italia YouTube"
    if "(YouTube)" in ch_name:
        return "YouTube"
    if ch_name in (
        "ICC.tv", "Eurovision Sport", "FIFA+", "Fencing TV", "Destination Calcio TV",
        "Olympics.com", "UEFA.tv", "EHF TV", "TrillerTV", "Red Bull TV", "World Athletics+",
        "European Volleyball (YouTube)",
    ):
        return "Europa"
    return "Italia"


def _extract_it_channels_and_delays(canali_txt, default_ora, sport_hint=""):
    raw_txt = canali_txt or ""
    low = raw_txt.lower()
    delays, dirette, seen_names = [], [], set()

    def _not_delayed(m_obj, w=55, w2=35):
        ctx = f"{low[max(0, m_obj.start() - w):m_obj.start()]} {low[m_obj.end():min(len(low), m_obj.end() + w2)]}"
        return not re.search(r"\bdifferita\b|\breplica\b|\bzv\.?\b|\bhighlights?\b|\bhl\s+", ctx)

    def _extract_ch_time(prefix, suffix):
        ms = re.search(r"^\s*\(\s*(?:dalle|ore|alle)\s+(\d{1,2})[.:](\d{2})", suffix) or re.search(r"^\s*\(\s*(\d{1,2})[.:](\d{2})\s*[-–—]", suffix)
        if ms and 0 <= int(ms.group(1)) <= 23 and 0 <= int(ms.group(2)) <= 59:
            return f"{int(ms.group(1)):02d}:{ms.group(2)}"
        pref_clean = re.sub(r"\([^)]*fino\s+alle[^)]*\)", " ", prefix, flags=re.I)
        mp = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_clean)
        if mp and "fino alle" not in pref_clean[max(0, mp.start() - 12):mp.start()] and 0 <= int(mp.group(1)) <= 23 and 0 <= int(mp.group(2)) <= 59:
            return f"{int(mp.group(1)):02d}:{mp.group(2)}"
        return default_ora

    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = (
                re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low)
                or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            )
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
                seen_names.add("TV8")
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
            seen_names.add("TV8")

    channel_specs = [
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley(?:\s+femminile)?|lvf)|canale\s+youtube\s+(?:della\s+)?lega(?:\s+volley)?|legavolleyfemminile|youtube\s+lvf", "free"),
        ("Skating ISU (YouTube)", "https://www.youtube.com/@SkatingISU", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}(?:skating\s*isu|\bisu\b)|skating\s*isu|\bisu\b[^.;,]{0,20}\byoutube\b", "free"),
        ("ISSF (YouTube)", "https://www.youtube.com/@issfchannel", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bissf\b|\bissf\b[^.;,]{0,20}\byoutube\b|\byoutube\s+issf\b", "free"),
        ("FIL Luge (YouTube)", "https://www.youtube.com/@FILuge", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bfil\s*luge\b|\bfil\s*luge\b[^.;,]{0,20}\byoutube\b|\bcanale\s+(?:youtube\s+)?(?:di\s+)?fil\s*luge\b", "free"),
        ("IBSF (YouTube)", "https://www.youtube.com/@IBSFsliding", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bibsf\b|\bibsf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("FIS TV (YouTube)", "https://www.youtube.com/@skiandsnowboardworldcup", r"\bfis\s*tv\b|\byoutube\s+(?:della\s+)?fis\b", "free"),
        ("World Table Tennis (YouTube)", "https://www.youtube.com/@wttglobal", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bwtt\b|\bwtt\b[^.;,]{0,20}\byoutube\b|world\s+table\s+tennis[^.;,]{0,20}\byoutube\b", "free"),
        ("World Aquatics (YouTube)", "https://www.youtube.com/@WorldAquatics", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}world\s+aquatics|world\s+aquatics[^.;,]{0,20}\byoutube\b", "free"),
        ("IJF Judo (YouTube)", "https://www.youtube.com/@judo", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bijf\b|\bijf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("BWF TV (YouTube)", "https://www.youtube.com/@BWF", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bbwf\b|\bbwf\s*tv\b", "free"),
        ("DAZN Women's Football (YouTube)", "https://www.youtube.com/@DAZNWomensFootball", r"youtube[^.;,]{0,25}dazn\s*women|dazn\s*women[^.;,]{0,20}youtube", "free"),
        ("Fencing TV", "https://fencingtv.com/", r"\bfencing\s*\.?\s*tv\b", "free"),
        ("EHF TV", "https://ehftv.com/", r"\behf\s*\.?\s*tv\b|\behftv\b", "free"),
        ("FEI TV", "https://www.clipmyhorse.tv/", r"\bfei\s*\.?\s*tv\b|\bclipmyhorse\b", "pay"),
        ("Olympics.com", "https://www.olympics.com/it/", r"\bolympics\.com\b|\bolympic\s*channel\b", "free"),
        ("UEFA.tv", "https://www.uefa.tv/", r"\buefa\s*\.?\s*tv\b", "free"),
        ("TrillerTV", "https://www.trillertv.com/", r"\btriller\s*tv\b|\btrillertv\b|\bfite\b", "free"),
        ("Red Bull TV", "https://www.redbull.com/int-en/channels", r"\bred\s*bull\s*tv\b", "free"),
        ("World Athletics+", "https://worldathletics.org/watch", r"\bworld\s+athletics\s*\+|\bworld\s+athletics\s+plus\b", "free"),
        ("Destination Calcio TV", "https://tv.destinationcalcio.com/", r"\bdestination\s*calcio\b", "free"),
        ("ICC.tv", "https://www.icc-cricket.com/icc-tv", r"\bicc\s*\.?\s*tv\b", "free"),
        ("Como TV", "https://tv.comofootball.com/", r"\bcomo\s*tv\b", "pay"),
        ("LBA TV", "https://www.lbatv.com/", r"\blba\s*tv\b|\blbatv\b|\blega\s*basket\s*tv\b", "pay"),
        ("PallamanoTV", "https://www.federhandball.it/pallamanotv/", r"\bpallamano\s*tv\b|\bpallamanotv\b", "free"),
        ("Vivo Azzurro TV", "https://www.vivoazzurrotv.it/", r"\bvivo\s+azzurro\s*tv\b", "free"),
        ("Flima TV", "https://flima.tv/", r"\bflima\s*tv\b", "free"),
        ("FISG TV", "https://www.fisg.tv/", r"\bfisg\s*tv\b|\bfisg\.tv\b", "free"),
        ("San Marino RTV", "https://www.sanmarinortv.sm/programmi/web-tv", r"\bsan\s*marino\s*rtv\b|\bsmrtv\b", "free"),
        ("FIN TV", "https://www.federnuoto.it/", r"\bfin\s*tv\b", "free"),
        ("Sportface", "https://www.sportface.it/", r"\bsportface(?:\s*tv)?\b", "free"),
        ("The Rugby Channel", "https://www.therugbychannel.it/", r"\bthe\s+rugby\s+channel\b", "pay"),
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", r"rai\s*play\s*sport\s*1", "free"),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", r"rai\s*play\s*sport\s*2", "free"),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", r"rai\s*play\s*sport\s*3", "free"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd|\s*\+)?", "free"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*(?:1|uno)(?:\s*hd)?\b", "free"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*(?:2|due)(?:\s*hd)?\b", "free"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*(?:3|tre)(?:\s*hd)?\b", "free"),
        ("La7", "https://www.la7.it/dirette-tv", r"\bla\s*7(?:\s*hd)?\b", "free"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b", "free"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b", "free"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b", "free"),
        ("SuperTennis+", "https://plus.supertennis.tv/", r"\bsupertennis\s*\+|\bsupertennis\s+plus\b|\bsupertennix\b", "free"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b(?!\s*\+|\s+plus)", "free"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b", "free"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b", "free"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b", "free"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b", "free"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b", "free"),
        ("Mediaset Infinity", "https://mediasetinfinity.mediaset.it/diretta", r"\bmediaset\s+infinity\b|\bmediaset\s+play\b", "free"),
        ("Eurovision Sport", "https://eurovisionsport.com/", r"\beurovision(?:\s*sport)?\b|\bbiathlonworld\b", "free"),
        ("FIFA+", "https://www.plus.fifa.com/", r"\bfifa\s*\+", "free"),
        ("Sky Sport Uno", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:uno|1)\b", "pay"),
        ("Sky Sport Calcio", "https://sport.sky.it/", r"\bsky\s*sport\s*calcio\b", "pay"),
        ("Sky Sport F1", "https://sport.sky.it/", r"\bsky\s*sport\s*f1\b", "pay"),
        ("Sky Sport MotoGP", "https://sport.sky.it/", r"\bsky\s*sport\s*moto\s*gp\b", "pay"),
        ("Sky Sport Tennis", "https://sport.sky.it/", r"\bsky\s*sport\s*tennis\b", "pay"),
        ("Sky Sport Arena", "https://sport.sky.it/", r"\bsky\s*sport\s*arena\b", "pay"),
        ("Sky Sport Basket", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:basket|nba)\b", "pay"),
        ("Sky Sport Max", "https://sport.sky.it/", r"\bsky\s*sport\s*max\b", "pay"),
        ("Sky Sport Mix", "https://sport.sky.it/", r"\bsky\s*sport\s*mix\b", "pay"),
        ("Sky Sport Golf", "https://sport.sky.it/", r"\bsky\s*sport\s*golf\b", "pay"),
        *[(f"Sky Sport {i}", "https://sport.sky.it/", rf"\bsky\s*sport\s*{i}\b|\bcanale\s*{i}\b", "pay") for i in range(251, 260)],
        *[(f"Eurosport {i} IT", "https://www.discoveryplus.com/it/sport", rf"\beurosport\s*{i}\b", "pay") for i in range(1, 7)],
        ("Discovery+", "https://www.discoveryplus.com/it/sport", r"\bdiscovery\s*\+|\bdiscovery\s*plus(?:\.com)?\b", "pay"),
        ("Prime Video IT", "https://www.primevideo.com/", r"\bamazon\s+prime\b|\bprime\s+video\b|\blab\s*channel\b", "pay"),
        ("Disney+ IT", "https://www.disneyplus.com/", r"\bdisney\s*\+|\bdisney\s+plus\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
        ("Apple TV", "https://tv.apple.com/", r"\bapple\s*tv\+?\b", "pay"),
        ("Netflix", "https://www.netflix.com/", r"\bnetflix\b", "pay"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*1\b|\bcanale\s*214\b|\bzona\s+dazn\b", "pay"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*2\b|\bcanale\s*215\b|\bzona\s+dazn\s*2\b", "pay"),
        ("DAZN 3 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*3\b|\bcanale\s*216\b|\bzona\s+dazn\s*3\b", "pay"),
    ]

    for ch_name, ch_link, ch_pat, ch_tipo in channel_specs:
        for m in re.finditer(ch_pat, low):
            if not _not_delayed(m):
                delays.append((sport_hint, default_ora))
                continue
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 45)]
            ora_ch = _extract_ch_time(prefix, suffix)
            tipo_eff = ch_tipo
            if ch_name == "LBA TV" and re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", f"{prefix} {suffix}"):
                tipo_eff = "free"
            if ch_name not in seen_names:
                dirette.append((ch_name, ch_link, ora_ch, tipo_eff))
                seen_names.add(ch_name)
            break

    if not any(n.startswith("Sky Sport") for n in seen_names):
        m_sky = re.search(r"\bsky\s*sport\b", low)
        if m_sky and _not_delayed(m_sky):
            dirette.append(("Sky Sport", "https://sport.sky.it/", default_ora, "pay"))
            seen_names.add("Sky Sport")
    if not any(n.startswith("Eurosport") for n in seen_names):
        m_es = re.search(r"\beurosport\b", low)
        if m_es and _not_delayed(m_es):
            dirette.append(("Eurosport IT", "https://www.discoveryplus.com/it/sport", default_ora, "pay"))
            seen_names.add("Eurosport IT")

    m_now = re.search(r"\bNOW(?:\s*TV)?\b", raw_txt) or re.search(r"\bnow\s*tv\b|\bsu\s+now\b", low)
    if m_now and _not_delayed(m_now):
        dirette.append(("NOW", "https://www.nowtv.it/", default_ora, "pay"))
        seen_names.add("NOW")

    m_dazn = re.search(r"\bdazn\b", low)
    if m_dazn and _not_delayed(m_dazn, 55, 55):
        ctx_d = f"{low[max(0, m_dazn.start() - 55):m_dazn.start()]} {low[m_dazn.end():min(len(low), m_dazn.end() + 55)]}"
        if re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|free|freemium|senza\s+abbonamento)\b", ctx_d):
            dirette.append(("DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", default_ora, "free"))
        elif ("DAZN 1 IT" not in seen_names and "DAZN 2 IT" not in seen_names and "DAZN 3 IT" not in seen_names) or not re.match(r"^\s*[123]\b", low[m_dazn.end():min(len(low), m_dazn.end() + 55)]):
            dirette.append(("DAZN IT", "https://www.dazn.com/it-IT/home", default_ora, "pay"))

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp and _not_delayed(m_rp):
        ora_rp = _extract_ch_time(low[max(0, m_rp.start() - 55):m_rp.start()], low[m_rp.end():min(len(low), m_rp.end() + 45)])
        dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp, "free"))

    if not dirette and not delays and re.search(r"\b(?:nessuna\s+copertura|non\s+prevista\s+copertura|senza\s+copertura)\b", low):
        dirette.append(("Nessuna TV / Streaming", "#", default_ora, "notv"))

    return dirette, delays


DN_COMP_RE = re.compile(
    r"^(Serie A Enilive|Serie A2 \(M\)|LVF A2|LVF A1|Liga Portugal|LaLiga|Serie A Unipol|Lega Basket Serie A|LBA Serie A|LBA Serie A SisalClub|NFL|UFC|Campionato Italiano|Serie A|"
    r"Ice Hockey League|Grand Slam of Curling|Gran Turismo World Series|Riyadh Season Horse Racing|National Havoc Robot League|Pro Padel League|Segunda Divisi[óo]n|FIFA Intercontinental Cup|"
    r"Freestyle Friday Championship|Frauen Bundesliga|PDC World Darts Championship|Serie A Women|Serie A Femminile|UEFA Women'?s Champions League|UWCL|"
    r"Rugby European Challenge Cup|European Rugby Champions Cup|UIM-F1H2O World Championship|Matchroom Boxing|Queensberry Boxing|Boxe|"
    r"Coppa Italia Frecciarossa \(Volley F A1\)|Coppa Italia Frecciarossa)\s+(.+)$",
    re.I,
)


def _parse_dazn_digitalnews_table(html_text, is_free_feed=True):
    out, sp = [], BeautifulSoup(html_text or "", "html.parser")
    art = sp.find("article") or sp
    for br in art.find_all("br"):
        br.replace_with("\n")

    raw_rows = []
    for blk in art.find_all(["tr", "p", "li"]):
        if blk.name == "tr":
            cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in blk.find_all(["td", "th"])]
            if len(cols) >= 3:
                raw_rows.append((cols[0], cols[1], cols[2], " ".join(cols[3:])))
                continue
        for sub in blk.get_text(" ").splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            m_ln = re.match(r"^(\d{2}/\d{2}/\d{4}\s*[-–]\s*\d{2}:\d{2})\s+(.+)$", ln)
            if m_ln:
                rest = m_ln.group(2).strip()
                m_cmp = DN_COMP_RE.match(rest)
                raw_rows.append((m_ln.group(1), m_cmp.group(1).strip(), m_cmp.group(2).strip(), "") if m_cmp else (m_ln.group(1), "", rest, ""))

    for dt_col, comp_raw, ev_raw, extra_col in raw_rows:
        mdt = re.match(r"^(\d{2})/(\d{2})/(\d{4})\s*[-–]\s*(\d{2}):(\d{2})$", dt_col)
        if not mdt:
            continue
        try:
            dt_ev = datetime(int(mdt.group(3)), int(mdt.group(2)), int(mdt.group(1)), int(mdt.group(4)), int(mdt.group(5)), tzinfo=ROME_TZ)
        except Exception:
            continue
        if not (MIN_DT <= dt_ev <= MAX_DT):
            continue
        ev_raw = _clean_it_title_prefix(ev_raw)
        if " - " not in ev_raw:
            ev_raw = re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", ev_raw)
        txt_all = f"{comp_raw} {ev_raw} {extra_col}".strip()
        if _HARD_REPLAY_IT_RE.search(txt_all):
            continue
        if is_free_feed and re.search(r"\b(?:tutti\s+convocati|fantacalcio\s+night)\b", txt_all, re.I):
            out.append({
                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                "sport": "Programmi & Magazine", "competizione": comp_raw or "Serie A Enilive", "evento": ev_raw,
                "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home",
                "tipo": "free", "_live": True, "_raw": txt_all, "_src": "digitalnews",
            })
            continue
        if is_free_feed:
            ch_name, paese_ev, tipo_ev = "DAZN App Gratis (IT)", "DAZN Free Italia", "free"
        else:
            low_ex = txt_all.lower()
            ch_name = (
                "DAZN 3 IT" if re.search(r"dazn\s*3|canale\s*216|zona\s+dazn\s*3", low_ex)
                else ("DAZN 2 IT" if re.search(r"dazn\s*2|canale\s*215|zona\s+dazn\s*2", low_ex)
                      else ("DAZN 1 IT" if re.search(r"dazn\s*1|canale\s*214|zona\s+dazn", low_ex) else "DAZN IT"))
            )
            paese_ev, tipo_ev = "Italia", "pay"
        if is_channel_blocked(ch_name, paese_ev):
            continue
        sport = classifica_sport(txt_all, txt_all, True, paese=paese_ev, cats_text=comp_raw, canale=ch_name)
        if not sport or sport == "Match Sconosciuto":
            continue
        comp, ev_clean = arricchisci_epg(ev_raw, comp_raw, txt_all, comp_raw, sport, paese_ev, dt=dt_ev)
        ev_clean = _clean_it_title_prefix(ev_clean)
        if not ev_clean:
            continue
        if sport == "Snooker & Darts" and "darts" in txt_all.lower() and "londra" not in ev_clean.lower() and "sessione" not in ev_clean.lower():
            ev_clean = f"{ev_clean} (Londra)"
        out.append({
            "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
            "sport": sport, "competizione": comp, "evento": ev_clean,
            "paese": paese_ev, "canale": ch_name, "link": "https://www.dazn.com/it-IT/home",
            "tipo": tipo_ev, "_live": True, "_raw": txt_all, "_src": "digitalnews",
        })
    return out


def _register_extra_fixture(extra_fx, dt_ev, sport, comp, ev_desc, round_str="", venue="", raw_override=None):
    pair = extract_team_pair_py(ev_desc)
    if pair:
        parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(ev_desc) or ev_desc, maxsplit=1)
        if len(parts) == 2:
            t1, t2 = traduci_squadra_it(parts[0]), traduci_squadra_it(parts[1])
            extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": t1, "t2": t2, "keys_list": [pair], "team_keys": set(pair), "nets": set(), "round": round_str, "venue": venue})
            return
    if sport in _WINTER_SPORTS_IT | {"Ciclismo", "Atletica", "Equitazione"}:
        if venue and sport in _WINTER_SPORTS_IT:
            v_norm = re.sub(r"\s*\([^)]*\)\s*", "", venue).strip().lower()
            if len(v_norm) >= 3:
                d_s = dt_ev.strftime("%Y-%m-%d")
                LAST_WINTER_VENUES_BY_DATE.setdefault(d_s, set()).add(v_norm)
                if dt_ev.date() == NOW.date():
                    LAST_WINTER_VENUES.add(v_norm)
        raw_val = ev_desc if raw_override is None else raw_override
        extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": round_str, "raw": raw_val, "venue": venue})


def _scarica_fisi_calendario():
    out, extra_fx, seen = [], [], set()
    LAST_WINTER_VENUES.clear()
    LAST_WINTER_VENUES_BY_DATE.clear()
    fisi_sector_map = {
        "sci alpino": "Sci Alpino", "sci di fondo": "Biathlon & Fondo", "biathlon": "Biathlon & Fondo",
        "salto con gli sci": "Biathlon & Fondo", "salto": "Biathlon & Fondo", "combinata nordica": "Biathlon & Fondo",
        "snowboard": "Snowboard", "freestyle": "Sci Freestyle",
        "slittino": "Slittino", "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton",
    }

    # 1. FISI-DB: SOLO Coppa del Mondo vera (esclude FIS minori, Coppa Europa, NJR, allenamenti e prove!)
    r_db = _safe_get("https://onlinepubblico.fisi.org/calendario.aspx?vista=tabella", src="FISI-DB", timeout=14)
    if r_db is not None:
        try:
            for tr in BeautifulSoup(r_db.text, "html.parser").find_all("tr"):
                cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
                if len(cols) < 8:
                    continue
                m_d1, m_d2 = re.search(r"(\d{2}/\d{2}/202\d)", cols[0]), re.search(r"(\d{2}/\d{2}/202\d)", cols[1])
                if not m_d1:
                    continue
                try:
                    d_ini = datetime.strptime(m_d1.group(1), "%d/%m/%Y").date()
                    d_fin = datetime.strptime(m_d2.group(1), "%d/%m/%Y").date() if m_d2 else d_ini
                except Exception:
                    continue
                if d_fin < MIN_DT.date() or d_ini > MAX_DT.date():
                    continue
                denom, liv, sett, spec, loc = cols[3], cols[4].lower(), cols[5].lower(), cols[6], cols[7]
                dl_low = f"{denom} {liv} {spec}".lower()
                if not re.search(r"\b(?:coppa\s+del\s+mondo|world\s+cup|tour\s+de\s+ski|quattro\s+trampolini|four\s+hills|\bwc\b)\b", dl_low):
                    continue
                if _WINTER_TRAINING_IT_RE.search(dl_low) or re.search(r"\b(?:coppa\s+europa|europa\s+cup|junior|njr|eyof|universiadi)\b", dl_low):
                    continue
                sport_f = fisi_sector_map.get(sett) or fisi_sector_map.get(spec.lower(), "")
                if not sport_f:
                    continue
                # Non espandere giorni multipli senza orario come gare finte su Discovery+ (raw_override=""!)
                cur_d, end_d = max(d_ini, MIN_DT.date()), min(d_fin, MAX_DT.date())
                while cur_d <= end_d:
                    dt_fx = datetime(cur_d.year, cur_d.month, cur_d.day, 12, 0, tzinfo=ROME_TZ)
                    _register_extra_fixture(extra_fx, dt_fx, sport_f, "Coppa del Mondo", f"{spec} {denom} {loc}".strip(), venue=loc, raw_override="")
                    cur_d += timedelta(days=1)
        except Exception as e:
            _log_src("FISI-DB", "parse", f"{type(e).__name__}: {e}")

    # 2. Sportpress: SOLO sedi per data (raw_override="" per non generare finte gare su giorni di prova!)
    r_sp = _safe_get("https://sportpress.international/fis-winter-sports-calendar-2026-2027/", src="FIS-Sportpress", timeout=12)
    if r_sp is not None:
        try:
            for tr in BeautifulSoup(r_sp.text, "html.parser").find_all("tr"):
                cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
                if len(cols) < 4:
                    continue
                d_txt, disc_txt, loc_txt, ev_txt = cols[0], cols[1], cols[2], cols[3]
                m_rng = re.search(r"(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(202\d)", d_txt.lower())
                if not m_rng:
                    continue
                d1_n, d2_n = int(m_rng.group(1)), int(m_rng.group(2) or m_rng.group(1))
                m_n, yr_n = MESI_EN[m_rng.group(3)], int(m_rng.group(4))
                try:
                    d_ini, d_fin = datetime(yr_n, m_n, d1_n).date(), datetime(yr_n, m_n, d2_n).date()
                except Exception:
                    continue
                if d_fin < MIN_DT.date() or d_ini > MAX_DT.date():
                    continue
                if _WINTER_TRAINING_IT_RE.search(f"{disc_txt} {ev_txt}"):
                    continue
                sport_sp = classifica_sport(f"{disc_txt} {ev_txt} {loc_txt}", f"{disc_txt} {ev_txt} {loc_txt}", True, paese="Italia")
                if not sport_sp or sport_sp == "Match Sconosciuto":
                    continue
                loc_clean = loc_txt.split(",")[0].strip()
                cur_d = max(d_ini, MIN_DT.date())
                while cur_d <= min(d_fin, MAX_DT.date()):
                    dt_fx = datetime(cur_d.year, cur_d.month, cur_d.day, 12, 0, tzinfo=ROME_TZ)
                    _register_extra_fixture(extra_fx, dt_fx, sport_sp, f"Coppa del Mondo • {loc_clean}", f"{disc_txt} {ev_txt} {loc_txt}", venue=loc_clean, raw_override="")
                    cur_d += timedelta(days=1)
        except Exception as e:
            _log_src("FIS-Sportpress", "parse", f"{type(e).__name__}: {e}")

    bodies, seen_fisi, sample_titles = [], set(), []
    for wp_q in (
        "https://www.fisi.org/wp-json/wp/v2/posts?search=programma+gare&per_page=8&orderby=date&order=desc",
        "https://www.fisi.org/wp-json/wp/v2/posts?search=tv&per_page=8&orderby=date&order=desc",
        "https://www.fisi.org/wp-json/wp/v2/posts?per_page=10&orderby=date&order=desc",
    ):
        rw = _safe_get(wp_q, src="FISI-WP", timeout=12)
        if rw is None or not rw.text.strip().startswith("["):
            continue
        try:
            for p in rw.json():
                pid = p.get("id") or (p.get("link") or "")
                t_p = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                pub_dt = _parse_article_pub_date(p.get("date") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                if (NOW.date() - pub_dt.date()).days > 5:
                    continue
                if len(sample_titles) < 6 and t_p:
                    sample_titles.append(t_p[:70])
                low_tp = t_p.lower()
                if pid in seen_fisi:
                    continue
                if not re.search(r"\b(?:programma|palinsesto|orari|dirett[ae]|in\s+tv|appuntament[io]|week[\s-]*end)\b", low_tp):
                    continue
                if not re.search(r"\b(?:gare|tv|settimanale|coppa\s+del\s+mondo|rai|eurosport|weekend|week[\s-]*end)\b", low_tp):
                    continue
                seen_fisi.add(pid)
                bodies.append((t_p, p.get("content", {}).get("rendered", "")))
        except Exception as e:
            _log_src("FISI-WP", wp_q, f"{type(e).__name__}: {e}")

    if not bodies:
        rr = _safe_get("https://www.fisi.org/feed/", src="FISI-RSS", timeout=12)
        if rr is not None and "<item>" in rr.text:
            try:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(rr.content).findall("./channel/item")[:40]:
                    t_f = html_lib.unescape(it.findtext("title") or "")
                    pub_dt = _parse_article_pub_date(it.findtext("pubDate") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                    if (NOW.date() - pub_dt.date()).days > 5:
                        continue
                    low_tf = t_f.lower()
                    if re.search(r"programma|palinsesto|in\s+tv|orari", low_tf) and re.search(r"gare|settimanale|tv|coppa", low_tf):
                        bodies.append((t_f, it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""))
            except Exception as e:
                _log_src("FISI-RSS", "parse", f"{type(e).__name__}: {e}")

    for _, html_body in bodies[:4]:
        cur_date, saw_date, cur_disc = None, False, ""
        for ln in _extract_html_lines(html_body):
            low = ln.lower()
            m_hd = re.match(
                r"^(PARA\s+[A-Z ]+|SCI\s+ALPINO|SCI\s+DI\s+FONDO|SCI\s+ALPINISMO|BIATHLON|SALTO(?:\s+CON\s+GLI\s+SCI)?|COMBINATA\s+NORDICA|SNOWBOARD|FREESTYLE|SLITTINO|BOB|SKELETON)\s+(?=(?:lun|mar|mer|gio|ven|sab|dom)[a-z.]*\s+\d{1,2}/\d{1,2})",
                ln, re.I,
            )
            if m_hd:
                cur_disc = m_hd.group(1).strip().title()
                ln = ln[m_hd.end():].strip()
                low = ln.lower()
            elif len(ln) <= 35 and ln.isupper():
                cur_disc = ln.title()
                continue
            if cur_disc.lower().startswith("para "):
                continue
            disc_lbl = "Salto con gli sci" if cur_disc.lower() == "salto" else cur_disc
            d_inl = _extract_inline_it_date(ln, NOW)
            if d_inl is not None:
                cur_date = d_inl.date()
                saw_date = True
                if len(ln) < 40 and not re.search(r"\b\d{1,2}[.:]\d{2}\b", ln):
                    continue
            if not saw_date or cur_date is None:
                continue
            if _WINTER_TRAINING_IT_RE.search(low):
                continue
            times_found = re.findall(r"\b(\d{1,2})[.:](\d{2})\b", re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", "", low))
            if not times_found:
                continue
            full_ln = f"{disc_lbl} {ln}".strip() if disc_lbl and disc_lbl.lower() not in low else ln
            if _HARD_REPLAY_IT_RE.search(full_ln):
                continue
            sport = classifica_sport(full_ln, full_ln, True, paese="Italia")
            if not sport or sport == "Match Sconosciuto":
                continue
            dirette, _ = _extract_it_channels_and_delays(ln, f"{int(times_found[0][0]):02d}:{times_found[0][1]}", sport)
            for idx_t, (hh_s, mm_s) in enumerate(times_found[:2]):
                hh, mm = int(hh_s), int(mm_s)
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                ln_t = full_ln if len(times_found) == 1 else f"{full_ln} ({idx_t + 1}ª Manche)"
                comp, ev_clean = arricchisci_epg(ln_t, "", full_ln, "", sport, "Italia", dt=dt_ev)
                ev_clean = _clean_it_title_prefix(ev_clean)
                _register_extra_fixture(extra_fx, dt_ev, sport, comp, ln_t, venue=comp.split(" • ", 1)[1] if " • " in comp else "")
                for cn, cl, _, ct in dirette:
                    p_ev = _it_paese_for_channel(cn)
                    if is_channel_blocked(cn, p_ev):
                        continue
                    co = f"{hh:02d}:{mm:02d}"
                    k = (dt_ev.strftime("%Y-%m-%d"), co, cn, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({
                            "data": dt_ev.strftime("%Y-%m-%d"), "ora": co,
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": p_ev, "canale": cn, "link": cl, "tipo": ct,
                            "_live": True, "_raw": full_ln, "_src": "fisi",
                        })
    if not out:
        _log_src("FISI-TV", "", f"0 articoli TV matchati (post visti: {len(bodies)}, esempi: {sample_titles[:3]})")
    print(f"✅ FISI Calendario (+FIS/Sportpress): {len(out)} eventi TV, {len(extra_fx)} gare, {len(LAST_WINTER_VENUES)} sedi OGGI (tot 7gg: {sum(len(v) for v in LAST_WINTER_VENUES_BY_DATE.values())})")
    return out, extra_fx


def _scarica_sportitalia_ufficiale():
    out, seen = [], set()
    urls = [("https://www.staseraintv.com/programmi_stasera_sportitalia.html", "Sportitalia", "https://www.sportitalia.it/")]
    r_sg = _safe_get("https://www.superguidatv.it/", src="SuperGuidaTV-home", timeout=10)
    if r_sg is not None:
        for a in BeautifulSoup(r_sg.text, "html.parser").find_all("a", href=True):
            href = urljoin("https://www.superguidatv.it/", a["href"])
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
            if "programmazione-sportitalia" in href.lower() or txt == "sportitalia":
                if not any(u == href for u, _, _ in urls):
                    urls.append((href, "Sportitalia", "https://www.sportitalia.it/"))
                break
    for url, ch_name, ch_link in urls:
        r = _safe_get(url, src=f"Sportitalia/{ch_name}", timeout=10)
        if r is None:
            continue
        try:
            cur_date, prev_hh, rollover = NOW.date(), None, 0
            for ln in _extract_html_lines(r.text):
                mt = re.match(r"^(\d{1,2})[:.](\d{2})\s*[-–—]?\s*(.+)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), _clean_it_title_prefix(mt.group(3))
                if not (0 <= hh <= 23 and 0 <= mm <= 59) or len(tit) < 5:
                    continue
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                ev_d = cur_date + timedelta(days=rollover)
                if not (MIN_DT.date() <= ev_d <= MAX_DT.date()):
                    continue
                low = tit.lower()
                if _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low):
                    continue
                if re.search(r"\b(?:aspettando|speciale|cronaca|radiocronaca|mercato|talk|studio|si\s+live|solo\s+calcio)\b", low):
                    continue
                if re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|liga\s+portugal)\b", low) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", low):
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low)) or bool(re.search(r"\b(?:primavera|argentin|liga\s+profesional|boca|river|racing|independiente|san\s+lorenzo|gimnasia|rosario|coppa\s+argentina|brasileir|copa\s+do\s+brasil)\b", low))
                if not has_live:
                    continue
                sport = classifica_sport(tit, tit, True, paese="Italia", canale=ch_name)
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_ev = datetime(ev_d.year, ev_d.month, ev_d.day, hh, mm, tzinfo=ROME_TZ)
                comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                ev_clean = _clean_it_title_prefix(ev_clean)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ch_name, ev_clean.lower())
                if ev_clean and k not in seen:
                    seen.add(k)
                    out.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Italia", "canale": ch_name, "link": ch_link,
                        "tipo": "free", "_live": True, "_raw": tit, "_src": "sportitalia",
                    })
        except Exception as e:
            _log_src(f"Sportitalia/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Sportitalia (StaseraInTV + SuperGuidaTV): {len(out)} eventi")
    return out


def _scarica_raiplay_palinsesto_json():
    out, seen = [], set()
    ch_specs = [
        ("rai-1", "Rai 1", "https://www.raiplay.it/dirette/rai1", False),
        ("rai-2", "Rai 2", "https://www.raiplay.it/dirette/rai2", False),
        ("rai-3", "Rai 3", "https://www.raiplay.it/dirette/rai3", False),
        ("rai-sport", "Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
    ]

    def fetch_rai_slot(off, slug, ch_name, ch_link, sport_only):
        local = []
        if is_channel_blocked(ch_name, "Italia"):
            return local
        d_cur = (NOW + timedelta(days=off)).date()
        d_json, d_str = d_cur.strftime("%d-%m-%Y"), d_cur.strftime("%Y-%m-%d")
        r = _safe_get(f"https://www.raiplay.it/palinsesto/app/{slug}/{d_json}.json", src=f"RaiPlay/{ch_name}", timeout=10)
        if r is None or not r.text.strip().startswith("{"):
            return local
        try:
            data = r.json()
            events_raw = data.get("events") or (data.get("palinsesto") or [{}])[0].get("events") or []
            for ev in events_raw:
                tit = _clean_it_title_prefix(ev.get("name") or ev.get("title") or "")
                desc = (ev.get("description") or ev.get("webeditorial") or "").strip()
                mh = re.match(r"^(\d{1,2})[:.](\d{2})$", (ev.get("hour") or ev.get("time") or "").strip())
                if not tit or not mh:
                    continue
                hh, mm = int(mh.group(1)), int(mh.group(2))
                if not (8 <= hh <= 23):
                    continue
                full_t = f"{tit} {desc}".strip()
                low_t = full_t.lower()
                if _HARD_REPLAY_IT_RE.search(low_t) or re.search(REPLAY_REGEX, tit.lower()):
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low_t))
                if not has_live and extract_team_pair_py(tit) is None:
                    continue
                sport = classifica_sport(tit, full_t, sport_only, paese="Italia", canale=ch_name)
                if not sport or sport == "Match Sconosciuto" or (sport == "Boxe" and not has_live):
                    continue
                dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                if sport in _WINTER_SPORTS_IT and (not has_live or not _winter_it_live_ok(dt_ev, full_t)):
                    continue
                if MIN_DT <= dt_ev <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                    ev_clean = _clean_it_title_prefix(ev_clean)
                    if not ev_clean or (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                        continue
                    local.append({"data": d_str, "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": has_live, "_raw": full_t, "_epg": True})
        except Exception as e:
            _log_src(f"RaiPlay/{ch_name}", "", f"parse {type(e).__name__}: {e}")
        return local

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done, _ = concurrent.futures.wait([ex.submit(fetch_rai_slot, off, sl, cn, cl, so) for off in (0, 1, 2) for sl, cn, cl, so in ch_specs], timeout=24)
    for fut in done:
        try:
            for item in fut.result():
                k = (item["data"], item["ora"], item["canale"], item["evento"].lower())
                if k not in seen:
                    seen.add(k)
                    out.append(item)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    for sg_url, cn, cl, so in (
        ("https://www.staseraintv.com/programmi_stasera_rai2.html", "Rai 2", "https://www.raiplay.it/dirette/rai2", False),
        ("https://www.staseraintv.com/programmi_stasera_cielo.html", "Cielo", "https://www.cielotv.it/streaming.html", False),
    ):
        rs = _safe_get(sg_url, src=f"StaseraInTV/{cn}", timeout=10)
        if rs is None:
            continue
        for ln in _extract_html_lines(rs.text):
            mh = re.match(r"^(\d{1,2})[:.](\d{2})\s*[-–—]?\s*(.+)$", ln)
            if not mh:
                continue
            hh, mm, tit = int(mh.group(1)), int(mh.group(2)), _clean_it_title_prefix(mh.group(3))
            if not (8 <= hh <= 22) or _HARD_REPLAY_IT_RE.search(tit.lower()):
                continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
            if not has_live and extract_team_pair_py(tit) is None:
                continue
            sport = classifica_sport(tit, tit, so, paese="Italia", canale=cn)
            if sport and sport != "Match Sconosciuto":
                dt_ev = NOW.replace(hour=hh, minute=mm, second=0, microsecond=0)
                if sport in _WINTER_SPORTS_IT and (not has_live or not _winter_it_live_ok(dt_ev, tit)):
                    continue
                comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                ev_clean = _clean_it_title_prefix(ev_clean)
                if ev_clean and not (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                    k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), cn, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": cn, "link": cl, "tipo": "free", "_live": has_live, "_raw": tit, "_epg": True})
    print(f"✅ RaiPlay Palinsesto JSON (+StaseraInTV): {len(out)} eventi")
    return out


def _scarica_questaseratv_it():
    out, seen_all = [], set()
    sgtv_specs = {
        "rai sport": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", True, ["rai-sport", "raisport"]),
        "sportitalia": ("Sportitalia", "https://www.sportitalia.it/", True, ["sportitalia"]),
        "supertennis": ("SuperTennis", "https://www.supertennis.tv/", True, ["supertennis"]),
        "rai 1": ("Rai 1", "https://www.raiplay.it/dirette/rai1", False, ["rai-1", "rai1"]),
        "rai 2": ("Rai 2", "https://www.raiplay.it/dirette/rai2", False, ["rai-2", "rai2"]),
        "rai 3": ("Rai 3", "https://www.raiplay.it/dirette/rai3", False, ["rai-3", "rai3"]),
        "la7": ("La7", "https://www.la7.it/dirette-tv", False, ["la7"]),
        "italia 1": ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", False, ["italia-1", "italia1"]),
        "canale 5": ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", False, ["canale-5", "canale5"]),
        "tv8": ("TV8", "https://tv8.it/streaming", False, ["tv8"]),
        "cielo": ("Cielo", "https://www.cielotv.it/streaming.html", False, ["cielo"]),
        "nove": ("Nove", "https://www.nove.tv/", False, ["nove"]),
        "dmax": ("DMAX", "https://dmax.it/", False, ["dmax"]),
    }

    try:
        r_home = _safe_get("https://www.superguidatv.it/canali/", src="SuperGuidaTV-list", timeout=12)
        if r_home is None:
            r_home = _safe_get("https://www.superguidatv.it/", src="SuperGuidaTV-home", timeout=12)
        ch_urls = {}
        if r_home is not None:
            for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
                href = urljoin("https://www.superguidatv.it/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                low_h = href.lower()
                if "superguidatv.it" not in low_h or "/programmazione-" not in low_h:
                    continue
                for key, (_, _, _, slugs) in sgtv_specs.items():
                    if txt.startswith(key) or any(f"programmazione-{sl}" in low_h for sl in slugs):
                        ch_urls.setdefault(key, [])
                        if href not in ch_urls[key]:
                            ch_urls[key].append(href)
                        break

        def fetch_sgtv(key, urls_list):
            ch_name, ch_link, sport_only, _ = sgtv_specs[key]
            local, seen_l = [], set()
            if is_channel_blocked(ch_name, "Italia"):
                return local
            for url in urls_list[:2]:
                rp = _safe_get(url, src=f"SuperGuidaTV/{ch_name}", timeout=10)
                if rp is None:
                    continue
                try:
                    lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(rp.text, "html.parser").get_text("\n").splitlines() if x.strip()]
                    cur_date = (NOW + timedelta(days=1)).date() if "/domani" in url.lower() else NOW.date()
                    prev_hh, rollover = None, 0
                    for i, ln in enumerate(lines):
                        mt = re.match(r"^(\d{1,2})[:.](\d{2})\.?\s*(.*)$", ln)
                        if not mt:
                            continue
                        hh, mm = int(mt.group(1)), int(mt.group(2))
                        if not (0 <= hh <= 23 and 0 <= mm <= 59):
                            continue
                        body = _clean_it_title_prefix(mt.group(3))
                        if not body and i + 1 < len(lines):
                            nxt = lines[i + 1].strip()
                            if not re.match(r"^\d{1,2}[:.]\d{2}\b", nxt) and len(nxt) >= 4:
                                body = _clean_it_title_prefix(nxt)
                        if len(body) < 4:
                            continue
                        if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                            rollover += 1
                        prev_hh = hh
                        ev_date = cur_date + timedelta(days=rollover)
                        if not (MIN_DT.date() <= ev_date <= MAX_DT.date()):
                            continue
                        low_b = body.lower()
                        if _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b):
                            continue
                        has_live = bool(re.search(LIVE_WORDS_REGEX, low_b))
                        if ch_name in ("TV8", "SuperTennis") and not has_live:
                            continue
                        if ch_name in _GENERALIST_IT_CHANS and not has_live and extract_team_pair_py(body) is None:
                            continue
                        if ch_name == "Rai Sport" and not has_live and (hh < 9 or hh >= 22):
                            continue
                        sport = classifica_sport(body, body, sport_only, paese="Italia", canale=ch_name)
                        if not sport or sport == "Match Sconosciuto" or (sport == "Boxe" and not has_live):
                            continue
                        dt_ev = datetime(ev_date.year, ev_date.month, ev_date.day, hh, mm, tzinfo=ROME_TZ)
                        if sport in _WINTER_SPORTS_IT and not has_live:
                            continue
                        comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Italia", dt=dt_ev)
                        ev_clean = _clean_it_title_prefix(ev_clean)
                        if not ev_clean or (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                            continue
                        k = (ev_date.strftime("%Y-%m-%d"), f"{hh:02d}:{mm:02d}", ev_clean.lower())
                        if k not in seen_l:
                            seen_l.add(k)
                            local.append({
                                "data": ev_date.strftime("%Y-%m-%d"), "ora": f"{hh:02d}:{mm:02d}",
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Italia", "canale": ch_name, "link": ch_link,
                                "tipo": "free", "_live": has_live,
                                "_raw": body, "_epg": True,
                            })
                except Exception as e:
                    _log_src(f"SuperGuidaTV/{ch_name}", url, f"parse {type(e).__name__}: {e}")
            return local

        if ch_urls:
            ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
            done, _ = concurrent.futures.wait([ex.submit(fetch_sgtv, k, u) for k, u in ch_urls.items()], timeout=22)
            for fut in done:
                try:
                    for item in fut.result():
                        gk = (item["data"], item["ora"], item["canale"], item["evento"].lower())
                        if gk not in seen_all:
                            seen_all.add(gk)
                            out.append(item)
                except Exception:
                    pass
            ex.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
        _log_src("SuperGuidaTV", "", f"{type(e).__name__}: {e}")
    print(f"✅ SuperGuidaTV IT (ex-QuestaSeraTV): {len(out)} eventi")
    return out


def _scarica_supertennis_palinsesto(real_fixtures=None):
    out, seen = [], set()
    tennis_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Tennis" and MIN_DT <= fx["dt"] <= MAX_DT]
    active_keys = {pk for fx in tennis_fx for kl in fx.get("keys_list", []) for pk in kl}
    cand_urls = ["https://www.staseraintv.com/programmi_stasera_supertennis.html"]
    r_home = _safe_get("https://www.supertennis.tv/", src="SuperTennis-home", timeout=10)
    if r_home is not None:
        for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
            h = urljoin("https://www.supertennis.tv/", a["href"])
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
            if any(k in f"{h.lower()} {txt}" for k in ("palinsest", "guida", "in-tv")) and h not in cand_urls:
                cand_urls.append(h)

    for url in cand_urls[:3]:
        r = _safe_get(url, src="SuperTennis", timeout=10)
        if r is None:
            continue
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.date()
            for i, ln in enumerate(lines):
                d_inl = _extract_inline_it_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ))
                if d_inl is not None:
                    cur_date = d_inl.date()
                mt = re.match(r"^(\d{1,2})[:.](\d{2})(?:\s*[-–]\s*\d{1,2}[:.]\d{2})?\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (9 <= hh <= 23):
                    continue
                body = _clean_it_title_prefix(mt.group(3) or (lines[i + 1].strip() if i + 1 < len(lines) else ""))
                low = body.lower()
                if not body or _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low):
                    continue
                if classifica_sport(body, body, True, paese="Italia", canale="SuperTennis") != "Tennis":
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low))
                pair = extract_team_pair_py(body)
                is_active_match = bool(pair and (pair[0] in active_keys or pair[1] in active_keys))
                if not has_live and not is_active_match and "open bls" not in low:
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                if pair is None and tennis_fx and "open bls" not in low:
                    near = [fx for fx in tennis_fx if -45 <= (fx["dt"] - dt_ev).total_seconds() / 60 <= 180]
                    if "wta" in low and "atp" not in low:
                        near = [fx for fx in near if "wta" in (fx.get("comp") or "").lower()] or near
                    elif "atp" in low and "wta" not in low:
                        near = [fx for fx in near if "atp" in (fx.get("comp") or "").lower()] or near
                    for fx in near:
                        k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), f"{fx['t1']} - {fx['t2']}".lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Tennis", "competizione": fx.get("comp") or "Tennis", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/", "tipo": "free", "_live": True, "_raw": f"{body} {fx['t1']} - {fx['t2']}"})
                    continue
                comp, ev_clean = arricchisci_epg(body, "", body, "", "Tennis", "Italia", dt=dt_ev)
                ev_clean = _clean_it_title_prefix(ev_clean)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                if ev_clean and k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Tennis", "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/", "tipo": "free", "_live": has_live or is_active_match, "_raw": body})
        except Exception as e:
            _log_src("SuperTennis", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ SuperTennis Palinsesto: {len(out)} eventi")
    return out


_TVPROFIL_XML_CACHE = {"loaded": False, "items": []}


def _load_tvprofil_live_xml():
    if _TVPROFIL_XML_CACHE["loaded"]:
        return _TVPROFIL_XML_CACHE["items"]
    _TVPROFIL_XML_CACHE["loaded"] = True
    items = []
    r = _safe_get("https://tvprofil.net/xmltv/data/epg_sport_live_tvprofil.net.xml", src="TvProfil-XML", timeout=14, impersonate=True)
    if r is None or "<programme" not in (r.text or ""):
        return items
    try:
        root = ET.fromstring(r.content)
        ch_names = {}
        for ch_el in root.findall("channel"):
            cid = (ch_el.attrib.get("id") or "").strip()
            dns = [re.sub(r"\s+", " ", (dn.text or "")).strip() for dn in ch_el.findall("display-name") if (dn.text or "").strip()]
            if cid and dns:
                ch_names[cid] = " | ".join(dns)
        for pr in root.findall("programme"):
            cid = (pr.attrib.get("channel") or "").strip()
            dn_joined = ch_names.get(cid, cid)
            s = (pr.attrib.get("start") or "").strip()
            if s and " " not in s:
                s = s[:14] + " +0000"
            try:
                dt_ev = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
            except Exception:
                continue
            if not (MIN_DT <= dt_ev <= MAX_DT):
                continue
            tit = (pr.findtext("title") or "").strip()
            sub = (pr.findtext("sub-title") or "").strip()
            desc = (pr.findtext("desc") or "").strip()
            cats = " ".join((c.text or "") for c in pr.findall("category"))
            if tit:
                items.append((cid, dn_joined, dt_ev, tit, sub, desc, cats))
    except Exception as e:
        _log_src("TvProfil-XML", "parse", f"{type(e).__name__}: {e}")
    _TVPROFIL_XML_CACHE["items"] = items
    if items:
        print(f"✅ TvProfil Live Sport XML: {len(items)} programmi letti")
    return items


def scarica_lba_tv_free(real_fixtures=None):
    out, extra_fx, seen = [], [], set()
    print("🏀 Controllo LBA TV (Free selettivo + Pay) & Cielo (legabasket.it)...")
    try:
        seen_art, texts_to_scan = set(), []
        for hub in ("https://www.legabasket.it/", "https://www.legabasket.it/news", "https://www.legabasket.it/calendario"):
            r = _safe_get(hub, src="LBA", timeout=12)
            if r is None:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            texts_to_scan.extend(_extract_html_lines(r.text))
            for a in sp.find_all("a", href=True):
                h = urljoin("https://www.legabasket.it/", a["href"])
                txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if h not in seen_art and "legabasket.it/news" in h.lower() and any(k in f"{txt_a} {h.lower()}" for k in ("free", "lbatv", "lba tv", "cielo", "sky sport", "programmazione")):
                    seen_art.add(h)
                    ra = _safe_get(h, src="LBA-art", timeout=9)
                    if ra is not None:
                        texts_to_scan.extend(_extract_html_lines(ra.text))

        cur_date, cur_round = NOW.date(), ""
        for ln in texts_to_scan:
            low = ln.lower()
            if _HARD_REPLAY_IT_RE.search(low):
                continue
            r_lba = estrai_fase_it(ln, "Basket")
            if r_lba and len(ln) < 60:
                cur_round = r_lba
            d_maybe = _extract_inline_it_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ))
            if d_maybe is not None and MIN_DT.date() - timedelta(days=1) <= d_maybe.date() <= MAX_DT.date() and len(ln) < 45:
                cur_date = d_maybe.date()
            m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)\s+[-–—]\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)(?:\s*\|\s*|\s+)(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica|\d{1,2}\s+(?:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)|ore\s+\d|alle\s+\d|\d{1,2}[.:]\d{2})", ln, re.I)
            m_hm = re.search(r"\b(?:ore\s+|alle\s+)?(\d{1,2})[.:](\d{2})\b", low)
            if not m_vs or not m_hm:
                continue
            hh, mm = int(m_hm.group(1)), int(m_hm.group(2))
            if not (11 <= hh <= 23 and 0 <= mm <= 59):
                continue
            dt_base = _parse_italian_article_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ))
            try:
                dt_ev = dt_base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            except Exception:
                continue
            if not (MIN_DT <= dt_ev <= MAX_DT):
                continue
            t1, t2 = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
            ev_tit = f"{t1} - {t2}"
            k1, k2 = norm_team_py(t1), norm_team_py(t2)
            if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
                extra_fx.append({"dt": dt_ev, "sport": "Basket", "comp": "Serie A", "t1": t1, "t2": t2, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": cur_round})
            comp_lba = f"Serie A • {cur_round}" if cur_round else "Serie A"
            if re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", low) and ("lbatv" in low or "lba tv" in low):
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "LBA TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "LBA TV", "link": "https://www.lbatv.com/", "tipo": "free", "_force_free": True, "_live": True, "_raw": ln})
            elif "lbatv" in low or "lba tv" in low:
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "LBA TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "LBA TV", "link": "https://www.lbatv.com/", "tipo": "pay", "_live": True, "_raw": ln})
            if "cielo" in low:
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "Cielo", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "Cielo", "link": "https://www.cielotv.it/streaming.html", "tipo": "free", "_live": True, "_raw": ln})
            if "sky sport" in low:
                ch_sky = "Sky Sport Basket" if "basket" in low else ("Sky Sport Uno" if "uno" in low else "Sky Sport")
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ch_sky, ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": ch_sky, "link": "https://sport.sky.it/", "tipo": "pay", "_live": True, "_raw": ln})
    except Exception as e:
        _log_src("LBA", "", f"{type(e).__name__}: {e}")
    if real_fixtures is not None and extra_fx:
        real_fixtures.extend(extra_fx)
    print(f"✅ LBA TV / Cielo IT: {len(out)} eventi")
    return out


def scarica_pallamanotv(real_fixtures=None):
    out, seen = [], set()
    print("🤾 Controllo PallamanoTV (federhandball.it/pallamanotv/)...")
    try:
        hub = "https://www.federhandball.it/pallamanotv/"
        r = _safe_get(hub, src="PallamanoTV", timeout=12)
        if r is not None:
            art_links = [hub]
            for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.federhandball.it/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if "federhandball.it" in h and any(k in f"{h.lower()} {txt}" for k in ("ehf-euro", "pallamanotv", "supercoppa", "in diretta", "champions", "main round", "semifinal", "final")) and h not in art_links:
                    art_links.append(h)
            for u in art_links[:5]:
                ru = r if u == hub else _safe_get(u, src="PallamanoTV-art", timeout=10)
                if ru is None:
                    continue
                for ln in _extract_html_lines(ru.text):
                    low = ln.lower()
                    if "pallamanotv" not in low and "in diretta" not in low and "ehf tv" not in low:
                        continue
                    for m in re.finditer(
                        r"(?:il\s+)?(\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))[^.\n]{0,45}?\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*[-–—]\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*(?:\(\s*h\.?\s*(\d{1,2})[.:](\d{2})\s*\)|(?:ore|h\.?)\s*(\d{1,2})[.:](\d{2}))",
                        ln, re.I,
                    ):
                        dt_d = _parse_italian_article_date(m.group(1), NOW)
                        hh_s, mm_s = m.group(4) or m.group(6), m.group(5) or m.group(7)
                        try:
                            dt_ev = dt_d.replace(hour=int(hh_s), minute=int(mm_s), second=0, microsecond=0)
                        except Exception:
                            continue
                        if not (MIN_DT <= dt_ev <= MAX_DT):
                            continue
                        t1 = traduci_squadra_it(_clean_it_title_prefix(m.group(2)))
                        t2 = traduci_squadra_it(_clean_it_title_prefix(m.group(3)))
                        ev_tit = f"{t1} - {t2}"
                        comp, _ = arricchisci_epg(ev_tit, ln, ln, "Pallamano", "Pallamano", "Italia", dt=dt_ev)
                        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Pallamano", "competizione": comp, "evento": ev_tit, "paese": "Italia", "canale": "PallamanoTV", "link": hub, "tipo": "free", "_live": True, "_raw": ln})
    except Exception as e:
        _log_src("PallamanoTV", "", f"{type(e).__name__}: {e}")
    print(f"✅ PallamanoTV: {len(out)} eventi")
    return out


def scarica_eurovisionsport():
    out, seen = [], set()
    print("🇪🇺 Controllo Eurovision Sport (dirette gratuite)...")

    def walk_evs(obj):
        if isinstance(obj, dict):
            status_raw = str(obj.get("status") or obj.get("state") or obj.get("contentType") or "").lower()
            is_replay = bool(obj.get("isReplay") or obj.get("replay") or obj.get("isVod"))
            if is_replay or status_raw in ("replay", "vod", "archived", "completed", "ended", "past"):
                return
            tit = _clean_it_title_prefix(obj.get("title") or obj.get("name") or obj.get("eventName") or "")
            dt_s = str(obj.get("startDate") or obj.get("startTime") or obj.get("start") or obj.get("date") or "").strip()
            sp_n = (obj.get("sportName") or obj.get("sport") or obj.get("category") or obj.get("discipline") or "").strip()
            if tit and "T" in dt_s and re.search(r"202\d-", dt_s) and not _HARD_REPLAY_IT_RE.search(tit):
                try:
                    dt_ev = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if MIN_DT <= dt_ev <= MAX_DT:
                        sport = classifica_sport(f"{sp_n} {tit}".strip(), f"{sp_n} {tit}".strip(), True, paese="Europa", canale="Eurovision Sport")
                        if sport and sport != "Match Sconosciuto":
                            comp, ev_clean = arricchisci_epg(tit, sp_n, "", sp_n, sport, "Europa", dt=dt_ev)
                            ev_clean = _clean_it_title_prefix(ev_clean)
                            if ev_clean and not (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                                if k not in seen:
                                    seen.add(k)
                                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Europa", "canale": "Eurovision Sport", "link": "https://eurovisionsport.com/", "tipo": "free", "_live": True, "_raw": f"{sp_n} {tit}"})
                except Exception:
                    pass
            for v in obj.values():
                walk_evs(v)
        elif isinstance(obj, list):
            for v in obj:
                walk_evs(v)

    for url in ("https://eurovisionsport.com/en/schedule", "https://eurovisionsport.com/schedule", "https://eurovisionsport.com/"):
        r = _safe_get(url, src="EurovisionSport", headers={"Accept": "application/json,text/html"}, timeout=10)
        if r is None:
            continue
        try:
            txt = r.text.strip()
            if txt.startswith(("{", "[")):
                walk_evs(r.json())
            else:
                sp = BeautifulSoup(txt, "html.parser")
                nd = sp.find("script", id="__NEXT_DATA__")
                if nd and nd.string:
                    walk_evs(json.loads(nd.string))
                if not out:
                    for sc in sp.find_all("script"):
                        sc_txt = sc.string or ""
                        if "startDate" in sc_txt and "{" in sc_txt:
                            for m in re.finditer(r'\{[^{}]*"startDate"\s*:\s*"202\d-[^"]+"[^{}]*\}', sc_txt):
                                try:
                                    walk_evs(json.loads(m.group(0)))
                                except Exception:
                                    pass
            if out:
                break
        except Exception as e:
            _log_src("EurovisionSport", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Eurovision Sport Free: {len(out)} eventi")
    return out


def _parse_datasport_article(art_dt, lines, has_title_date=True):
    out, tv8_delays, tv8_lives = [], [], []
    cur_dt, saw_inline_date = art_dt, has_title_date
    cur_sport, cur_comp, saw_daytime = "", "", False
    pending, got_bc_for_group = [], False

    KNOWN_DS_SPORTS = {
        "automobilismo": "", "motori": "", "calcio": "Calcio", "calcio a 5": "Futsal", "futsal": "Futsal",
        "basket": "Basket", "pallacanestro": "Basket", "nba": "NBA", "tennis": "Tennis",
        "tennistavolo": "Tennistavolo", "ping pong": "Tennistavolo", "badminton": "Badminton",
        "pallavolo": "Pallavolo", "volley": "Pallavolo", "rugby": "Rugby", "pallamano": "Pallamano",
        "pallanuoto": "Pallanuoto", "sci alpino": "Sci Alpino", "sci freestyle": "Sci Freestyle", "snowboard": "Snowboard",
        "biathlon": "Biathlon & Fondo", "sci di fondo": "Biathlon & Fondo", "combinata nordica": "Biathlon & Fondo", "salto con gli sci": "Biathlon & Fondo",
        "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton", "slittino": "Slittino", "pattinaggio": "Pattinaggio",
        "pattinaggio artistico": "Pattinaggio", "short track": "Pattinaggio", "speed skating": "Pattinaggio",
        "equitazione": "Equitazione", "dressage": "Equitazione",
        "scherma": "Scherma", "ciclismo": "Ciclismo", "nuoto": "Nuoto", "atletica": "Atletica", "golf": "Golf", "snooker": "Snooker & Darts",
        "sport invernali": "", "hockey su ghiaccio": "Hockey su ghiaccio", "football americano": "Football Americano", "ufc": "UFC & MMA",
        "boxe": "Boxe", "pugilato": "Boxe", "curling": "Curling", "vela": "Vela", "triathlon": "Triathlon",
        "judo": "Judo & Lotta", "lotta": "Judo & Lotta", "rally": "Motorsport", "endurance": "Motorsport", "wec": "Motorsport", "indycar": "Motorsport",
    }

    def emit_for_event(ev_item, ch_chunk):
        ev_dt, ev_desc, sport_ev, comp_ev, ora_ev = ev_item["dt"], ev_item["desc"], ev_item["sport"], ev_item["comp"], ev_item["ora"]
        if not (MIN_DT <= ev_dt <= MAX_DT):
            return
        if _HARD_REPLAY_IT_RE.search(f"{ev_desc} {ch_chunk}"):
            return
        if sport_ev in _WINTER_SPORTS_IT and _WINTER_TRAINING_IT_RE.search(f"{comp_ev} {ev_desc}"):
            return
        d_str = ev_dt.strftime("%Y-%m-%d")
        dirette, delays = _extract_it_channels_and_delays(ch_chunk, ora_ev, sport_ev)
        for sp_d, ora_d in delays:
            if "tv8" in ch_chunk.lower():
                tv8_delays.append((d_str, sp_d, ora_d, f"{ev_desc} {ch_chunk}".lower()))
        comp_fin, ev_clean = arricchisci_epg(ev_desc, comp_ev, f"{comp_ev} {ev_desc}", comp_ev, sport_ev, "Italia", dt=ev_dt)
        ev_clean = _clean_it_title_prefix(ev_clean)
        if not ev_clean or (sport_ev in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
            return
        for ch_name, ch_link, ora_ch, ch_tipo in dirette:
            if ch_name == "TV8":
                tv8_lives.append((d_str, sport_ev, ora_ch))
            paese_ev = _it_paese_for_channel(ch_name)
            if is_channel_blocked(ch_name, paese_ev):
                continue
            out.append({"data": d_str, "ora": ora_ch, "sport": sport_ev, "competizione": comp_fin, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": f"{comp_ev} {ev_desc}", "_src": "datasport"})

    for line in lines:
        low = line.lower()
        clean_hd = low.strip(" .:")
        if clean_hd in KNOWN_DS_SPORTS and len(line) <= 35:
            cur_sport = KNOWN_DS_SPORTS[clean_hd] or line.rstrip(".")
            cur_comp, pending, got_bc_for_group = "", [], False
            continue
        d_inl = _extract_inline_it_date(line, art_dt)
        if d_inl is not None and not re.match(r"^(?:ore\s+)?\d{1,2}[.:]\d{2}\b", low):
            cur_dt, saw_inline_date, saw_daytime = d_inl, True, False
            pending, got_bc_for_group = [], False
            continue
        m_ore = re.match(r"^(?:ore\s+)?(\d{1,2})[.:](\d{2})(?:\s+circa)?\s*(?:\((?:nella\s+)?notte[^)]*\))?\s*[–—:-]\s*(.+)$", line, re.I)
        if m_ore:
            if not saw_inline_date:
                continue
            hh, mm = int(m_ore.group(1)), int(m_ore.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if got_bc_for_group:
                pending, got_bc_for_group = [], False
            if hh >= 12:
                saw_daytime = True
            ev_dt_base = cur_dt + timedelta(days=1) if (hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", low))) else cur_dt
            ev_dt = ev_dt_base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            ev_desc = _clean_it_title_prefix(m_ore.group(3).strip().rstrip("."))
            if re.search(r"\bdifferita\s+tv\s*:|\breplica\s*:", ev_desc.lower()) or _HARD_REPLAY_IT_RE.search(ev_desc):
                continue
            full_ctx = f"{cur_sport} {cur_comp} {ev_desc}".strip()
            sport_ev = classifica_sport(ev_desc, full_ctx, False, paese="Italia") or classifica_sport(full_ctx, full_ctx, False, paese="Italia")
            if sport_ev and sport_ev != "Match Sconosciuto":
                pending.append({"dt": ev_dt, "ora": f"{hh:02d}:{mm:02d}", "desc": ev_desc, "sport": sport_ev, "comp": cur_comp})
            continue
        m_diff = re.match(r"^(?:differita|replica)(?:\s+tv|\s+streaming)?\s*:\s*(.+)$", line, re.I)
        if m_diff:
            got_bc_for_group = True
            if "tv8" in low and pending:
                m_t = re.search(r"\b(\d{1,2})[.:](\d{2})\b", m_diff.group(1))
                for p in pending:
                    tv8_delays.append((p["dt"].strftime("%Y-%m-%d"), p["sport"], f"{int(m_t.group(1)):02d}:{m_t.group(2)}" if m_t else "", f"{p['desc']} {line}".lower()))
            continue
        m_dir = re.match(r"^(?:diretta(?:\s+tv(?:\s+e\s+streaming)?|\s+streaming)?(?:\s+per\s+tutte\s+le\s+partite)?|in\s+chiaro|canali)\s*:\s*(.+)$", line, re.I)
        if m_dir and pending:
            got_bc_for_group = True
            for seg in [s.strip() for s in re.split(r"\s*;\s*", m_dir.group(1).strip()) if s.strip()]:
                m_per = re.search(r"\bper\s+(.+)$", seg, re.I)
                if m_per and len(pending) > 1:
                    target_txt, ch_only = m_per.group(1).lower(), seg[:m_per.start()].strip()
                    if "altri incontri" in target_txt or "altre partite" in target_txt:
                        continue
                    t_words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", target_txt) if w not in ("tutte", "partite", "gare", "incontri", "match")}
                    matched_p = [p for p in pending if any(w in p["desc"].lower() or norm_team_py(w) in norm_team_py(p["desc"]) for w in t_words)]
                    for p in (matched_p or pending):
                        emit_for_event(p, ch_only)
                else:
                    for p in pending:
                        emit_for_event(p, seg)
            continue
        if not re.search(r"\d{1,2}[.:]\d{2}", line) and 4 <= len(line) <= 90 and not re.search(r"\b(?:ecco|scopri|guida|sport\s+in\s+tv|tutti\s+gli\s+eventi)\b", low):
            if not pending or got_bc_for_group:
                cur_comp, pending, got_bc_for_group = line.rstrip("."), [], False
    return out, tv8_delays, tv8_lives


def _scan_dazn_it_free_articles(real_fixtures):
    out, seen = [], set()
    fx_it = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") in ("Calcio", "Basket", "NBA", "Pallavolo", "Rugby", "Boxe", "Football Americano") and fx.get("t1") and fx.get("t2")]
    if not fx_it:
        return out
    texts = []
    if os.path.exists("diritti_tv.json"):
        try:
            with open("diritti_tv.json", "r", encoding="utf-8") as f:
                dj = json.load(f)
                for n in (dj.get("notizie") or dj.get("items") or [])[:25]:
                    texts.append(f"{n.get('titolo', '')} {n.get('riassunto', '')}")
        except Exception as e:
            _log_src("DAZN-Free-local", "diritti_tv.json", f"{type(e).__name__}: {e}")
    for rss_u in ("https://www.calcioefinanza.it/feed/", "https://www.digital-news.it/rss/"):
        r = _safe_get(rss_u, src="DAZN-Free-RSS", timeout=10, impersonate=False)
        if r is not None and "<item>" in r.text:
            try:
                for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                    texts.append(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}")
            except Exception as e:
                _log_src("DAZN-Free-RSS", rss_u, f"parse {type(e).__name__}: {e}")
    for txt in texts:
        low = re.sub(r"\s+", " ", BeautifulSoup(txt, "html.parser").get_text(" ")).lower()
        if "dazn" not in low or not re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|free)\b", low):
            continue
        t_norm, t_words = norm_team_py(low), {norm_team_py(w) for w in re.findall(r"[a-zà-ÿ0-9]{2,}", low)}
        for fx in fx_it:
            k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
            if ((k1 in t_norm) if len(k1) >= 4 else (len(k1) >= 2 and k1 in t_words)) and ((k2 in t_norm) if len(k2) >= 4 else (len(k2) >= 2 and k2 in t_words)):
                ev_tit = f"{fx['t1']} - {fx['t2']}"
                k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": fx.get("comp") or fx["sport"], "evento": ev_tit, "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home", "tipo": "free", "_live": True, "_raw": txt[:200], "_src": "dazn_free_news"})
    return out


def scarica_federugby_serie_a_elite():
    """Fast-fail: se federugby.it chiude la connessione (anti-bot su runner GH Actions), salta subito senza 3 retry."""
    risultati, rugby_fx, seen = [], [], set()
    print("🏉 Controllo Federugby (Soladria Serie A Élite Maschile)...")
    art_urls = ["https://www.federugby.it/il-palinsesto-tv-del-fine-settimana/"]
    r = _safe_get("https://www.federugby.it/feed/", src="Federugby-RSS", timeout=8, impersonate=True)
    if r is None:
        print("ℹ️ Federugby: host non raggiungibile dal runner (skip rapido)")
        return risultati, rugby_fx
    if "<item>" in r.text:
        try:
            for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                tit, lnk = html_lib.unescape(it.findtext("title") or ""), (it.findtext("link") or "").strip()
                if any(k in tit.lower() for k in ("palinsesto", "serie a elite", "serie a élite", "in tv")) and lnk and lnk not in art_urls:
                    art_urls.insert(0, lnk)
        except Exception as e:
            _log_src("Federugby-RSS", "parse", f"{type(e).__name__}: {e}")
    r_wp = _safe_get("https://www.federugby.it/wp-json/wp/v2/posts?search=palinsesto+tv&per_page=5&orderby=date&order=desc", src="Federugby-WP", timeout=8, impersonate=True)
    if r_wp is not None and r_wp.text.strip().startswith("["):
        try:
            for p in r_wp.json():
                lnk = (p.get("link") or "").strip()
                if lnk and lnk not in art_urls:
                    art_urls.insert(0, lnk)
        except Exception as e:
            _log_src("Federugby-WP", "parse", f"{type(e).__name__}: {e}")
    for u in art_urls[:3]:
        rp = _safe_get(u, src="Federugby-art", timeout=8, impersonate=True)
        if rp is None:
            continue
        try:
            cur_dt, active_maschile, active_chans = None, False, []
            for ln in _extract_html_lines(rp.text):
                low = ln.lower()
                m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\s*(?:ore|alle)\s*(\d{1,2})[.:](\d{2})\b", low)
                if m_d:
                    cur_dt = _parse_italian_article_date(ln, NOW).replace(hour=int(m_d.group(4)), minute=int(m_d.group(5)), second=0, microsecond=0)
                    active_maschile, active_chans = False, []
                    continue
                if "serie a elite" in low or "serie a élite" in low:
                    active_maschile = "femminile" not in low
                    active_chans = [("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free")] if ("rai" in low and "sport" in low) else [("The Rugby Channel", "https://www.therugbychannel.it/", "pay")]
                    continue
                if any(k in low for k in ("urc", "united rugby", "champions cup", "challenge cup", "sei nazioni", "top 14")):
                    active_maschile = False
                    continue
                if active_maschile and cur_dt and (MIN_DT <= cur_dt <= MAX_DT):
                    m_vs = re.match(r"^(.{3,40}?)\s+(?:v|vs\.?|[-–—])\s+(.{3,40}?)\.?$", ln, re.I)
                    if m_vs and len(ln) < 85:
                        t1_it, t2_it = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
                        ev_tit = f"{t1_it} - {t2_it}"
                        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                        rugby_fx.append({"dt": cur_dt, "sport": "Rugby", "comp": "Serie A Élite", "t1": t1_it, "t2": t2_it, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
                        for cname, clink, ctipo in active_chans:
                            k = (cur_dt.strftime("%Y-%m-%d"), cur_dt.strftime("%H:%M"), cname, ev_tit.lower())
                            if k not in seen:
                                seen.add(k)
                                risultati.append({"data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"), "sport": "Rugby", "competizione": "Serie A Élite", "evento": ev_tit, "paese": "Italia", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"Serie A Élite {ev_tit}", "_src": "federugby"})
        except Exception as e:
            _log_src("Federugby-art", u, f"parse {type(e).__name__}: {e}")
    print(f"✅ Federugby Serie A Élite Maschile: {len(risultati)} eventi")
    return risultati, rugby_fx

def scarica_guide_italiane(real_fixtures=None):
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + FISI/FIS + DataSport + Sportitalia + LBA + Eurovision + RaiPlay + SuperGuidaTV + DigitalNews)...")
    CH_HINT_RE = (
        r"(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|la\s*7|"
        r"mediaset\s+infinity|supertennix|supertennis|sportitalia|eurosport|discovery|prime|disney|hbo|apple\s*tv|netflix|"
        r"eurovision|fifa|icc|issf|skating|fisg|como\s*tv|lba\s*tv|lbatv|pallamanotv|pallamano\s*tv|vivo\s*azzurro|flima|"
        r"san\s*marino|fencing|destination\s*calcio|olympics\.com|lab\s*channel|fin\s*tv|sportface|fil\s*luge|ibsf|fis\s*tv|"
        r"the\s+rugby\s+channel|uefa\s*\.?\s*tv|ehf\s*\.?\s*tv|ehftv|fei\s*\.?\s*tv|clipmyhorse|triller\s*tv|trillertv|"
        r"red\s*bull\s*tv|world\s+athletics|wtt|bwf|ijf|nessuna\s+copertura|non\s+prevista\s+copertura|senza\s+copertura)"
    )
    OA_SKIP_TIT_RE = re.compile(
        r"\b(?:quando\s+ricomincia|dopo\s+le\s+feste|calendario\s+completo|calendario\s+202\d|"
        r"risultati|classifica|ordine\s+di\s+arrivo|cronaca|pagelle|voti|com['’]è\s+andata|"
        r"sorprende|trionfa|vince\b|battut[oa]|sconfitt[oa]|si\s+impone)\b",
        re.I,
    )
    _STRIP_LEAD_DATE_RE = re.compile(
        r"^(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?"
        r"(?:\d{1,2}[°º]?\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+202\d)?|"
        r"\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s*[-–—:,]?\s*",
        re.I,
    )

    def parse_article_lines(art_dt, lines, is_daily_schedule, sport_hint="", track_date=False, has_title_date=False):
        added_count, base_date_str, cur_sport, saw_daytime = 0, art_dt.strftime("%Y-%m-%d"), sport_hint, False
        cur_dt, saw_inline_date = art_dt, has_title_date
        for line in lines:
            line_work = line
            d_inl = _extract_inline_it_date(line, art_dt)
            if d_inl is not None:
                cur_dt = d_inl
                saw_inline_date = True
                saw_daytime = False
                line_work = _STRIP_LEAD_DATE_RE.sub("", line_work).strip()
                if not line_work or not re.search(r"\b\d{1,2}[.:]\d{2}\b", line_work):
                    continue
            ora_ev, ev_desc, canali_txt, is_night_next = "", "", "", False
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+|circa\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?(?:\s+circa)?(?:\s*\((?:nella\s+)?notte[^)]*\))?\s*[,:\-–—]?\s+(.+)$", line_work, re.I)
            if m_time:
                if not saw_inline_date:
                    continue
                hh, mm = int(m_time.group(1)), int(m_time.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                if hh >= 12:
                    saw_daytime = True
                if hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", line_work, re.I)):
                    is_night_next = True
                ora_ev, rest = f"{hh:02d}:{mm:02d}", m_time.group(3).strip()
                m_par = re.search(rf"\s*\(([^)]*{CH_HINT_RE}[^)]*)\)\s*\.?$", rest, re.I)
                if m_par:
                    ev_desc, canali_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
                else:
                    m_last = re.search(rf"\s+[–—]\s+([^–—]*{CH_HINT_RE}[^–—]*)$", rest, re.I) or re.search(rf"\s+-\s+([^-]*{CH_HINT_RE}[^-]*)$", rest, re.I)
                    if m_last:
                        ev_desc, canali_txt = rest[:m_last.start()].strip(), m_last.group(1).strip()
                    else:
                        parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1) if (" – " in rest or " — " in rest) else re.split(r"\s+-\s+", rest, maxsplit=1)
                        if len(parts) != 2:
                            continue
                        ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            else:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line_work):
                    cur_sport = line_work.rstrip(".")
                continue
            ev_desc = _clean_it_title_prefix(ev_desc)
            if not ev_desc or _HARD_REPLAY_IT_RE.search(ev_desc):
                continue
            if re.search(r"\b(?:differita|replica)\b", canali_txt.lower()) and not re.search(r"\bdiretta\b", canali_txt.lower()):
                continue
            ev_dt_base = cur_dt + timedelta(days=1) if is_night_next else cur_dt
            ev_dt_eff = ev_dt_base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if not (MIN_DT <= ev_dt_eff <= MAX_DT):
                continue
            date_str = ev_dt_eff.strftime("%Y-%m-%d")
            sport_direct = classifica_sport(ev_desc, ev_desc, False, paese="Italia")
            if sport_direct and sport_direct != "Match Sconosciuto":
                ev_full, sport = ev_desc, sport_direct
            else:
                ev_full = f"{cur_sport} {ev_desc}".strip() if cur_sport and cur_sport.lower() not in ev_desc.lower() else ev_desc
                sport = classifica_sport(ev_full, ev_full, False, paese="Italia")
            if not sport or sport == "Match Sconosciuto":
                continue
            if sport in _WINTER_SPORTS_IT and _WINTER_TRAINING_IT_RE.search(f"{ev_full} {line_work}"):
                continue
            if sport == "Boxe" and (re.search(REPLAY_REGEX, f"{ev_full} {canali_txt}", re.I) or BOXE_EXCL_RE.search(f"{ev_full} {canali_txt}")):
                continue
            dirette, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower():
                    tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia", dt=ev_dt_eff)
            ev_clean = _clean_it_title_prefix(ev_clean)
            if not ev_clean or (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                continue
            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                if ch_name == "TV8":
                    tv8_dirette.append((date_str, sport, ora_ch))
                paese_ev = _it_paese_for_channel(ch_name)
                if is_channel_blocked(ch_name, paese_ev):
                    continue
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_full, "_src": "oasport"})
                added_count += 1
        if track_date and has_title_date and added_count >= 5:
            it_dates.add(base_date_str)
        return added_count

    OA_TIT_RE = r"sport in tv|sport invernali|oggi|domani|dove vedere|in tv|orari|programma|youtube|raiplay|sky sport|disney\+|dazn|prime video|icc|issf|skating|fisg|bob|skeleton|biathlon|sci|slalom|campiglio|3tre|volley|coppa italia|scherma|ciclocross|under 17|boxe|futsal|golf|curling|vela|triathlon|badminton|tennistavolo|judo|lotta|wec|indycar|rally|dakar|champions league femminile|uwcl|ncaa|la7|uefa\.tv|ehf|fei|equitazione|supertennix"
    seen_oa_urls, oa_count = set(), 0
    for rss_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/", "https://www.oasport.it/feed/"):
        r_rss = _safe_get(rss_url, src="OASport-RSS", timeout=14)
        if r_rss is None or "<item>" not in r_rss.text:
            continue
        try:
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:22]:
                link_it = (it.findtext("link") or "").strip().split("#")[0]
                if not link_it or link_it in seen_oa_urls:
                    continue
                tit = html_lib.unescape(it.findtext("title") or "")
                low_t = tit.lower()
                if not re.search(OA_TIT_RE, low_t) or OA_SKIP_TIT_RE.search(low_t):
                    continue
                pub_dt = _parse_article_pub_date(it.findtext("pubDate") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                has_t_date = _has_explicit_italian_date(tit)
                if (NOW.date() - pub_dt.date()).days > 2 and not has_t_date:
                    continue
                art_dt = _parse_italian_article_date(tit, pub_dt)
                if has_t_date and not (MIN_DT.date() <= art_dt.date() <= MAX_DT.date()):
                    continue
                body = it.findtext("c:encoded", namespaces=ns) or ""
                if not body or len(body) < 350:
                    rp_oa = _safe_get(link_it, src="OASport-art", timeout=12)
                    body = rp_oa.text if rp_oa is not None else body
                if body and len(body) >= 180:
                    cnt_rss = parse_article_lines(
                        art_dt, _extract_html_lines(body), True,
                        sport_hint=_hint_sport_from_title(tit),
                        track_date=("sport in tv" in low_t or "sport invernali" in low_t),
                        has_title_date=has_t_date,
                    )
                    if cnt_rss > 0:
                        seen_oa_urls.add(link_it)
                        oa_count += cnt_rss
        except Exception as e:
            _log_src("OASport-RSS", rss_url, f"parse {type(e).__name__}: {e}")

    for wp_url in ("https://www.oasport.it/wp-json/wp/v2/posts?search=sport+in+tv&per_page=10&orderby=date&order=desc", "https://www.oasport.it/wp-json/wp/v2/posts?search=sport+invernali+oggi&per_page=6&orderby=date&order=desc"):
        rw_oa = _safe_get(wp_url, src="OASport-WP", headers={"Accept": "application/json"}, timeout=12)
        if rw_oa is None or not rw_oa.text.strip().startswith("["):
            continue
        try:
            for p in rw_oa.json():
                link_p = (p.get("link") or "").strip().split("#")[0]
                tit_p = BeautifulSoup((p.get("title") or {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                if not link_p or link_p in seen_oa_urls or not re.search(OA_TIT_RE, tit_p.lower()) or OA_SKIP_TIT_RE.search(tit_p.lower()):
                    continue
                pub_dt = _parse_article_pub_date(p.get("date") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                has_t_date = _has_explicit_italian_date(tit_p)
                if (NOW.date() - pub_dt.date()).days > 2 and not has_t_date:
                    continue
                art_dt = _parse_italian_article_date(tit_p, pub_dt)
                body_p = (p.get("content") or {}).get("rendered", "")
                if (not has_t_date or MIN_DT.date() <= art_dt.date() <= MAX_DT.date()) and len(body_p) >= 180:
                    cnt_wp = parse_article_lines(
                        art_dt, _extract_html_lines(body_p), True,
                        sport_hint=_hint_sport_from_title(tit_p),
                        track_date=("sport in tv" in tit_p.lower() or "sport invernali" in tit_p.lower()),
                        has_title_date=has_t_date,
                    )
                    if cnt_wp > 0:
                        seen_oa_urls.add(link_p)
                        oa_count += cnt_wp
        except Exception as e:
            _log_src("OASport-WP", wp_url, f"parse {type(e).__name__}: {e}")

    if oa_count < 15:
        for tag_u in ("https://www.oasport.it/tag/sport-in-tv-oggi/", "https://www.oasport.it/tag/sport-in-tv/"):
            rt = _safe_get(tag_u, src="OASport-Tag", timeout=12)
            if rt is None:
                continue
            for a in BeautifulSoup(rt.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.oasport.it/", a["href"]).split("#")[0]
                txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if h in seen_oa_urls or "oasport.it/202" not in h or not re.search(r"sport[\s-]+in[\s-]+tv|sport[\s-]+invernali", f"{h} {txt_a}".lower()) or OA_SKIP_TIT_RE.search(txt_a.lower()):
                    continue
                has_t_date = _has_explicit_italian_date(txt_a)
                art_dt = _parse_italian_article_date(txt_a or h, NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                if not has_t_date:
                    continue
                if not (MIN_DT.date() <= art_dt.date() <= MAX_DT.date()):
                    continue
                rp_h = _safe_get(h, src="OASport-TagArt", timeout=10)
                if rp_h is not None:
                    cnt_h = parse_article_lines(art_dt, _extract_html_lines(rp_h.text), True, sport_hint=_hint_sport_from_title(txt_a), track_date=True, has_title_date=True)
                    if cnt_h > 0:
                        seen_oa_urls.add(h)
                        oa_count += cnt_h
                        if len(seen_oa_urls) >= 12:
                            break
    print(f"✅ OA Sport IT: {oa_count} eventi")

    fisi_evs, fisi_fx = _scarica_fisi_calendario()
    si_evs = _scarica_sportitalia_ufficiale()
    eventi.extend(fisi_evs + si_evs)
    if real_fixtures is not None:
        real_fixtures.extend(fisi_fx)

    ds_count, ds_urls, seen_ds = 0, [], set()
    for ds_hub in ("https://www.datasport.it/sport-in-tv/", "https://www.datasport.it/"):
        r_ds = _safe_get(ds_hub, src="DataSport", timeout=12)
        if r_ds is None:
            continue
        for a in BeautifulSoup(r_ds.text, "html.parser").find_all("a", href=True):
            h = urljoin(ds_hub, a["href"]).split("#")[0]
            if h not in seen_ds and "datasport.it" in h.lower() and any(k in h.lower() for k in ("sport-in-tv", "orari-di-tutti-gli-eventi", "programmi-sportivi")):
                seen_ds.add(h)
                ds_urls.append(h)

    for u_ds in ds_urls[:8]:
        rp = _safe_get(u_ds, src="DataSport-art", timeout=10)
        if rp is None:
            continue
        try:
            sp = BeautifulSoup(rp.text, "html.parser")
            tit_ds = sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else u_ds
            meta_pub = sp.find("meta", attrs={"property": "article:published_time"})
            pub_ds = _parse_article_pub_date(meta_pub.get("content", "") if meta_pub else "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
            has_t_ds = _has_explicit_italian_date(tit_ds)
            art_dt_ds = _parse_italian_article_date(tit_ds, pub_ds)
            if has_t_ds and not (MIN_DT.date() <= art_dt_ds.date() <= MAX_DT.date()):
                continue
            ds_evs, ds_tv8_d, ds_tv8_l = _parse_datasport_article(art_dt_ds, _extract_html_lines(rp.text), has_title_date=has_t_ds)
            if ds_evs:
                eventi.extend(ds_evs)
                tv8_differite.extend(ds_tv8_d)
                tv8_dirette.extend(ds_tv8_l)
                ds_count += len(ds_evs)
        except Exception as e:
            _log_src("DataSport-art", u_ds, f"parse {type(e).__name__}: {e}")
    print(f"✅ DataSport IT: {ds_count} eventi")

    dn_before = len(eventi)
    dn_gratis, dn_other, seen_dn = [], [], set()
    r_dn = _safe_get("https://www.digital-news.it/news/dazn", src="DigitalNews-DAZN", timeout=12)
    if r_dn is not None:
        for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
            h, txt_a = urljoin("https://www.digital-news.it/", a["href"]), (a.get_text(" ", strip=True) or "").lower()
            if h in seen_dn or "/news/" not in h.lower():
                continue
            seen_dn.add(h)
            if re.search(r"gratis|free|senza abbonamento|in chiaro", f"{txt_a} {h.lower()}"):
                dn_gratis.append(h)
            elif any(k in txt_a or k in h.lower() for k in ("palinsest", "programmazione", "serie a", "serie b", "dazn", "basket", "volley", "boxe")):
                dn_other.append(h)
        for u_dn, is_free_dn in [(u, True) for u in dn_gratis[:5]] + [(u, False) for u in dn_other[:5]]:
            rp = _safe_get(u_dn, src="DigitalNews-art", timeout=10)
            if rp is not None:
                eventi.extend(_parse_dazn_digitalnews_table(rp.text, is_free_feed=is_free_dn))
    eventi.extend(_scan_dazn_it_free_articles(real_fixtures))
    print(f"✅ Digital-News + DAZN Free News IT: +{len(eventi) - dn_before} eventi")

    lba_evs = scarica_lba_tv_free(real_fixtures)
    pm_evs = scarica_pallamanotv(real_fixtures)
    ev_evs = scarica_eurovisionsport()
    rugby_evs, rugby_fx = scarica_federugby_serie_a_elite()
    if real_fixtures is not None and rugby_fx:
        real_fixtures.extend(rugby_fx)
    rp_json_evs = _scarica_raiplay_palinsesto_json()
    qstv_evs = _scarica_questaseratv_it()
    st_evs = _scarica_supertennis_palinsesto(real_fixtures)
    eventi.extend(lba_evs + pm_evs + ev_evs + rugby_evs + rp_json_evs + qstv_evs + st_evs)

    volley_it_cnt = sum(1 for e in eventi if e.get("sport") == "Pallavolo")
    alpine_it_cnt = sum(1 for e in eventi if e.get("sport") == "Sci Alpino")
    LAST_IT_STATS.clear()
    LAST_IT_STATS.update({
        "oa_sport": oa_count, "fisi": len(fisi_evs), "sportitalia": len(si_evs),
        "datasport": ds_count, "digital_news_dazn": len(eventi) - dn_before,
        "lba_cielo": len(lba_evs), "eurovision": len(ev_evs),
        "raiplay_html": len(rp_json_evs), "questaseratv": len(qstv_evs),
        "winter_venues_today": len(LAST_WINTER_VENUES),
        "volley_it_raw": volley_it_cnt, "alpine_it_raw": alpine_it_cnt,
    })
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali (Pallavolo:{volley_it_cnt}, Sci Alpino:{alpine_it_cnt}), {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    r_dir = _safe_get("https://www.raiplay.it/dirette.json", src="RaiPlay-dirette", timeout=12)
    if r_dir is not None and r_dir.text.strip().startswith("{"):
        try:
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport|rai\s*[12]\b", ch_name, re.I) or is_channel_blocked(ch_name, "Italia"):
                    continue
                slug_rp = re.sub(r"\s+", "", ch_name.lower())
                for slot_key in ("currentItem", "nextItem", "currentListing"):
                    cur = item.get(slot_key) or {}
                    if not isinstance(cur, dict):
                        continue
                    tit = _clean_it_title_prefix(cur.get("name") or cur.get("title") or "")
                    desc = (cur.get("description") or "").strip()
                    if not tit or re.search(r"palinsesto|nessuna trasmissione", tit, re.I) or _HARD_REPLAY_IT_RE.search(f"{tit} {desc}"):
                        continue
                    dt_ev = NOW
                    if slot_key == "nextItem":
                        mh = re.match(r"^(\d{1,2}):(\d{2})$", (cur.get("hour") or cur.get("time") or "").strip())
                        if not mh:
                            continue
                        dt_ev = NOW.replace(hour=int(mh.group(1)), minute=int(mh.group(2)), second=0, microsecond=0)
                        if dt_ev < NOW - timedelta(hours=2):
                            dt_ev += timedelta(days=1)
                    has_live = bool(re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower()))
                    if not has_live:
                        continue
                    sport = classifica_sport(tit, f"{tit} {desc}", "sport" in ch_name.lower(), paese="Italia", canale=ch_name)
                    if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_live):
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                        ev_clean = _clean_it_title_prefix(ev_clean)
                        if ev_clean and not (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                            risultati.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{slug_rp}", "tipo": "free", "_live": has_live, "_raw": f"{tit} {desc}", "_src": "raiplay_dirette"})
        except Exception as e:
            _log_src("RaiPlay-dirette", "parse", f"{type(e).__name__}: {e}")
    print(f"✅ RaiPlay dirette.json: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {"ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12}
    print("🇷🇴 Controllo Digi Sport RO (TV 1-4 + Exclusiv online - FREE)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        r = _safe_get(url, src="DigiSportRO", timeout=12)
        if r is None:
            continue
        try:
            cur_date = NOW.astimezone(BUCHAREST_TZ).date()
            cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False) if "exclusiv-online" in url else None
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                line = re.sub(r"\s+", " ", raw).strip()
                if not line:
                    continue
                low = line.lower()
                if "exclusiv online" in low or "live video" in low:
                    cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False)
                    continue
                m_ds = re.match(r"^digi\s*sport\s*([1-4])\b", low)
                if m_ds and len(line) < 35 and "exclusiv-online" not in url:
                    idx = m_ds.group(1)
                    cur_ch = (f"Digi Sport {idx}", f"https://www.digisport.ro/live/digisport-{idx}", "free", True)
                    continue
                md = re.search(r"\b(\d{1,2})\s+(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie|ian|feb|mar|apr|iun|iul|aug|sep|oct|noi|dec)\b", low)
                if md and len(line) < 45:
                    m_num = mesi_ro[md.group(2)]
                    try:
                        cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                if not cur_ch:
                    continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", line)
                if not mt:
                    continue
                titolo = _clean_it_title_prefix(re.sub(r"\b\d{1,2}:\d{2}\b", "", line).replace("|", " ").strip(" -–—•"))
                if len(titolo) < 5 or _HARD_REPLAY_IT_RE.search(titolo):
                    continue
                ch_name, ch_link, ch_tipo, is_epg_ch = cur_ch
                has_live = (not is_epg_ch) or bool(re.search(LIVE_WORDS_REGEX, low))
                if is_epg_ch and re.search(REPLAY_REGEX, low):
                    continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale=ch_name)
                if not sport:
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                    ev_clean = _clean_it_title_prefix(ev_clean)
                    if ev_clean:
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Romania", "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": has_live, "_raw": titolo, "_epg": is_epg_ch})
        except Exception as e:
            _log_src("DigiSportRO", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Digi Sport RO Ufficiale: {len(risultati)} eventi")
    return risultati


def _emit_ev(risultati, seen, dt_ev, sport, comp, ev_tit, paese, canale, link, tipo="free", raw="", live=True, extra=None):
    ev_tit = _clean_it_title_prefix(ev_tit)
    if not ev_tit or len(ev_tit) < 4:
        return
    check_s = f"{comp} {ev_tit} {raw}"
    if (
        _HARD_REPLAY_IT_RE.search(check_s)
        or BANNED_EVENT_RE.search(check_s)
        or re.search(AUSTRIA_BASKET_REGEX, check_s, re.I)
        or re.search(r"\b(?:nbb|novo\s+basquete\s+brasil|abo\s+qir\s+semad|abu\s+qir\s+semad)\b", check_s, re.I)
    ):
        return
    if sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_tit.strip()):
        return
    if is_channel_blocked(canale, paese) or not (MIN_DT <= dt_ev <= MAX_DT):
        return
    k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), paese, canale, ev_tit.lower())
    if k not in seen:
        seen.add(k)
        item = {"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_tit, "paese": paese, "canale": canale, "link": link, "tipo": tipo, "_live": live, "_raw": raw or f"{comp} {ev_tit}"}
        if extra:
            item.update(extra)
        risultati.append(item)


def scarica_rsi_play():
    risultati, seen = [], set()
    print("🇨🇭 Controllo SRG SSR Play Svizzera (solo RSI La 2 / RSI Play)...")
    items, ch_link = [], "https://www.rsi.ch/play/tv/sport"
    r = _safe_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", src="RSI-API", headers={"Accept": "application/json"}, timeout=14)
    if r is not None and r.text.strip().startswith("{"):
        try:
            items.extend(r.json().get("mediaList", []))
        except Exception as e:
            _log_src("RSI-API", "", f"parse {type(e).__name__}: {e}")
    if not items:
        r2 = _safe_get(ch_link, src="RSI-HTML", timeout=14)
        sc = BeautifulSoup(r2.text, "html.parser").find("script", id="__NEXT_DATA__") if r2 is not None else None
        if sc and sc.string:
            def walk(o):
                if isinstance(o, dict):
                    if "title" in o and ("validFrom" in o or "date" in o or "startDate" in o):
                        items.append(o)
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            try:
                walk(json.loads(sc.string))
            except Exception as e:
                _log_src("RSI-HTML", "", f"parse {type(e).__name__}: {e}")
    for it in items:
        if not isinstance(it, dict):
            continue
        title = re.sub(r"^(?:FOOTBALL|SKI(?:\s+ALPIN)?|TENNIS|BASKET(?:BALL)?|HOCKEY|VOLLEYBALL|HANDBALL|CURLING|CYCLING|BIATHLON)\s+", "", _norm_apos(it.get("title")), flags=re.I).strip()
        lead = _norm_apos(it.get("lead") or it.get("description")).strip()
        cat = _norm_apos((it.get("category") or {}).get("title", "") if isinstance(it.get("category"), dict) else ((it.get("show") or {}).get("title", "") if isinstance(it.get("show"), dict) else "")).strip()
        raw_dt = it.get("validFrom") or it.get("startDate") or it.get("date") or ""
        if not title or not raw_dt:
            continue
        ch_meta = json.dumps(it.get("channel") or "", ensure_ascii=False).lower()
        if re.search(r"\b(?:la\s*1|la1)\b", ch_meta):
            continue
        ch_name = "RSI La 2" if re.search(r"\b(?:la\s*2|la2)\b", ch_meta) else "RSI Play"
        try:
            dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception:
            continue
        sport = classifica_sport(f"{title} {cat}".strip(), f"{title} {cat} {lead}".strip(), True, paese="Svizzera", cats_text=cat, canale=ch_name)
        if sport:
            comp, ev_clean = arricchisci_epg(title, cat, lead, cat, sport, "Svizzera", dt=dt)
            _emit_ev(risultati, seen, dt, sport, comp, ev_clean, "Svizzera", ch_name, "https://www.rsi.ch/play/tv" if ch_name == "RSI La 2" else ch_link, "free", f"{title} {cat} {lead}")
    print(f"✅ Svizzera RSI (RSI La 2 / RSI Play): {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    """Con timeout ridotto (6s) e circuit breaker per canale se RTP è lento/bloccato."""
    risultati, seen = [], set()
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Play (EPG JSON + Direto + RTP Desporto)...")
    now_pt = NOW.astimezone(LISBON_TZ)
    for ch_id, ch_name, ch_link in ((1, "RTP 1", "https://www.rtp.pt/play/direto/rtp1"), (8, "RTP 2", "https://www.rtp.pt/play/direto/rtp2"), (3, "RTP 3", "https://www.rtp.pt/play/direto/rtp3")):
        for off in (0, 1, 2):
            d_pt = (now_pt + timedelta(days=off)).date()
            r = _safe_get(f"https://www.rtp.pt/EPG/json/rtp-channels-page/list-grid/tv/{ch_id}/{d_pt.strftime('%d-%m-%Y')}/lis", src=f"RTP/{ch_name}", headers={"Accept": "application/json"}, timeout=6)
            if r is None:
                if off == 0:
                    break
                continue
            if not r.text.strip().startswith("{"):
                continue
            try:
                pr = r.json().get("result") or r.json()
                slots = [it for part in (pr.values() if isinstance(pr, dict) else [pr]) if isinstance(part, list) for it in part]
                for item in slots:
                    if not isinstance(item, dict):
                        continue
                    tit, desc, date_s = (item.get("name") or item.get("title") or "").strip(), (item.get("description") or "").strip(), (item.get("date") or "").strip()
                    m_dt = re.search(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", date_s)
                    if not tit or not m_dt:
                        continue
                    dt_it = datetime(int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3)), int(m_dt.group(4)), int(m_dt.group(5)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                    full_t = f"{tit} {desc}".strip()
                    if _HARD_REPLAY_IT_RE.search(full_t):
                        continue
                    has_live = bool(re.search(LIVE_WORDS_REGEX, full_t.lower()))
                    if (re.search(REPLAY_REGEX, full_t.lower()) and not has_live) or (not has_live and (dt_it.hour < 9 or dt_it.hour >= 23)):
                        continue
                    sport = classifica_sport(tit, full_t, False, paese="Portogallo", canale=ch_name)
                    if sport and sport != "Match Sconosciuto":
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Portogallo", dt=dt_it)
                        _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Portogallo", ch_name, ch_link, "free", full_t, has_live)
            except Exception as e:
                _log_src(f"RTP/{ch_name}", "", f"parse {type(e).__name__}: {e}")
    r_dir = _safe_get("https://www.rtp.pt/play/direto", src="RTP-direto", timeout=10)
    if r_dir is not None:
        for a in BeautifulSoup(r_dir.text, "html.parser").find_all("a", href=True):
            href = urljoin("https://www.rtp.pt/", a["href"])
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
            if "/play/direto/" not in href.lower() or len(txt) < 8 or re.search(r"antena\s*[123]|not[íi]cias|madeira|a[çc]ores|[áa]frica|mem[óo]ria|zig\s*zag|sorteio", txt.lower()):
                continue
            m_hm = re.search(r"\b(\d{1,2})\s*[hH:]\s*(\d{2})\b", txt)
            if m_hm and 0 <= int(m_hm.group(1)) <= 23:
                dt_ev = now_pt.replace(hour=int(m_hm.group(1)), minute=int(m_hm.group(2)), second=0, microsecond=0).astimezone(ROME_TZ)
            elif re.search(r"\b(?:em\s+direto|direto|ao\s+vivo|live)\b", txt, re.I):
                dt_ev = NOW
            else:
                continue
            tit_clean = re.sub(r"(?:^|\s)(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", " ", txt).strip(" -–—•")
            sport = classifica_sport(tit_clean, tit_clean, "rtpdesporto" in href.lower(), paese="Portogallo", canale="RTP Play")
            if sport and sport != "Match Sconosciuto":
                comp, ev_clean = arricchisci_epg(tit_clean, "", "", "", sport, "Portogallo", dt=dt_ev)
                _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Portogallo", "RTP Play", href, "free", tit_clean)
    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        r = _safe_get(url, src=f"RTP-Desp{idx}", timeout=8)
        if r is None:
            continue
        for ln in _extract_html_lines(r.text):
            md = re.search(r"(\d{1,2})\s+(?:de\s+)?(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,12}(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I)
            m_h = re.search(r"(?:hoje|em\s+direto)\s*[-–—:,]?\s*(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I) if not md else None
            if not md and not m_h:
                continue
            if md:
                m_num, d_day, hh, mm, tit = mesi_pt[md.group(2).lower()], int(md.group(1)), int(md.group(3)), int(md.group(4)), md.group(5)
                yr = now_pt.year + (1 if now_pt.month == 12 and m_num == 1 else 0)
            else:
                yr, m_num, d_day, hh, mm, tit = now_pt.year, now_pt.month, now_pt.day, int(m_h.group(1)), int(m_h.group(2)), m_h.group(3)
            tit = re.split(r"\s+(?:Ver\s+em\s+direto|Direto|Live)\b", re.sub(r"^(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", "", tit), maxsplit=1, flags=re.I)[0].strip()
            sport = classifica_sport(tit, ln, True, paese="Portogallo", canale="RTP Play")
            if sport:
                dt_it = datetime(yr, m_num, d_day, hh, mm, tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                comp, ev_clean = arricchisci_epg(tit, ln if "europeu" in ln.lower() or "mundial" in ln.lower() else "", "", "", sport, "Portogallo", dt=dt_it)
                _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Portogallo", "RTP Play", url, "free", ln)
    print(f"✅ RTP Play: {len(risultati)} eventi")
    return risultati


def scarica_destination_calcio(real_fixtures=None):
    risultati, seen, by_sb = [], set(), {}
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Calcio" and fx.get("comp") == "Serie BKT":
            for pk in fx.get("keys_list", []):
                by_sb.setdefault(pk, []).append(fx)
    r_wp = _safe_get("https://destinationcalcio.com/wp-json/wp/v2/posts?search=Destination+Calcio+TV&orderby=date&order=desc&per_page=5", src="DestCalcio", timeout=10)
    if r_wp is not None and r_wp.text.strip().startswith("["):
        try:
            for p in r_wp.json():
                txt = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                for ln in txt.splitlines():
                    pair = extract_team_pair_py(ln)
                    if pair and pair in by_sb:
                        for fx in by_sb[pair]:
                            _emit_ev(risultati, seen, fx["dt"], "Calcio", "Serie BKT", f"{fx['t1']} - {fx['t2']}", "Europa", "Destination Calcio TV", "https://tv.destinationcalcio.com/", "free", f"Serie BKT {fx['t1']} - {fx['t2']}")
        except Exception as e:
            _log_src("DestCalcio", "", f"parse {type(e).__name__}: {e}")
    print(f"✅ Destination Calcio TV (Serie BKT): {len(risultati)} eventi")
    return risultati


def scarica_rtve_play(real_fixtures=None):
    risultati, seen = [], set()
    print("🇪🇸 Controllo Spagna TV (SincroGuia.tv: Teledeporte, GOL PLAY, La 1/2, Cuatro, Telecinco)...")
    cand_urls = ["https://www.sincroguia.tv/"]
    r_home = _safe_get("https://www.sincroguia.tv/", src="ES-SincroGuia", timeout=10)
    if r_home is not None:
        for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
            h = urljoin("https://www.sincroguia.tv/", a["href"])
            low_h = h.lower()
            if any(k in low_h for k in ("teledeporte", "gol-play", "deportes", "la-1", "la-2")) and h not in cand_urls:
                cand_urls.append(h)

    for sg_url in cand_urls[:5]:
        r_sg = r_home if (sg_url == "https://www.sincroguia.tv/" and r_home is not None) else _safe_get(sg_url, src="ES-SincroGuia", timeout=10)
        if r_sg is None:
            continue
        for ln in _extract_html_lines(r_sg.text):
            low = ln.lower()
            if _HARD_REPLAY_IT_RE.search(low) or re.search(r"\b(?:res[úu]menes|vintage|teletienda|pachanga|pro\s+padel)\b", low):
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", ln)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            ctx_ch = f"{sg_url} {ln}".lower()
            if "teledeporte" in ctx_ch:
                ch_n, ch_lk = "Teledeporte", "https://www.rtve.es/play/videos/directo/teledeporte/"
            elif "gol-play" in ctx_ch or "gol play" in ctx_ch:
                ch_n, ch_lk = "GOL PLAY", "https://www.golplay.com/"
            elif "la-1" in ctx_ch or "la 1" in ctx_ch:
                ch_n, ch_lk = "La 1", "https://www.rtve.es/play/videos/directo/la-1/"
            elif "la-2" in ctx_ch or "la 2" in ctx_ch:
                ch_n, ch_lk = "La 2", "https://www.rtve.es/play/videos/directo/la-2/"
            elif "cuatro" in ctx_ch:
                ch_n, ch_lk = "Cuatro", "https://www.cuatro.com/"
            elif "telecinco" in ctx_ch:
                ch_n, ch_lk = "Telecinco", "https://www.telecinco.es/"
            else:
                continue
            sport = classifica_sport(ln, ln, ch_n in ("Teledeporte", "GOL PLAY"), paese="Spagna", canale=ch_n)
            if sport and sport != "Match Sconosciuto":
                dt_ev = NOW.replace(hour=hh, minute=mm, second=0, microsecond=0)
                comp, ev_clean = arricchisci_epg(ln, "", ln, "", sport, "Spagna", dt=dt_ev)
                _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Spagna", ch_n, ch_lk, "free", ln, bool(re.search(LIVE_WORDS_REGEX, low)))
    print(f"✅ Spagna TV (SincroGuia.tv): {len(risultati)} eventi")
    return risultati


def _map_francia_ch(raw_ch):
    low = (raw_ch or "").lower().strip()
    m_bm = re.search(r"bein\s*sports?\s*max\s*(10|[4-9])\b", low)
    if m_bm:
        return f"beIN SPORTS MAX {m_bm.group(1)}", "https://www.beinsports.com/fr-fr", "pay"
    m_b = re.search(r"bein\s*sports?\s*([1-3])\b", low)
    if m_b:
        return f"beIN SPORTS {m_b.group(1)} FR", "https://www.beinsports.com/fr-fr", "pay"
    m_cl = re.search(r"canal\s*\+\s*live\s*(10|[1-9])\b", low)
    if m_cl:
        return f"Canal+ Live {m_cl.group(1)}", "https://www.canalplus.com/sport/", "pay"
    for pat, cn, lk, tp in (
        (r"canal\s*\+\s*foot", "Canal+ Foot", "https://www.canalplus.com/sport/", "pay"),
        (r"canal\s*\+\s*sport\s*360", "Canal+ Sport 360", "https://www.canalplus.com/sport/", "pay"),
        (r"canal\s*\+\s*sport", "Canal+ Sport", "https://www.canalplus.com/sport/", "pay"),
        (r"^canal\s*\+$", "Canal+", "https://www.canalplus.com/", "pay"),
        (r"ligue\s*1\+", "Ligue 1+", "https://www.ligue1plus.fr/", "pay"),
        (r"dazn\s*1(?:\s*fr)?\b", "DAZN 1 FR", "https://www.dazn.com/fr-FR/home", "pay"),
        (r"rmc\s*sport\s*1", "RMC Sport 1", "https://rmcsport.bfmtv.com/", "pay"),
        (r"rmc\s*sport\s*2", "RMC Sport 2", "https://rmcsport.bfmtv.com/", "pay"),
        (r"sport\s*en\s*france", "Sport en France", "https://www.sportenfrance.com/", "free"),
        (r"l['’]?[ée]quipe\s*live", "L'Équipe Live", "https://www.lequipe.fr/tv/", "free"),
        (r"l['’]?[ée]quipe", "L'Équipe", "https://www.lequipe.fr/tv/", "free"),
        (r"tf1\+|mytf1", "TF1+", "https://www.tf1.fr/sport", "free"),
        (r"^tf1\b", "TF1", "https://www.tf1.fr/tf1/direct", "free"),
        (r"^tmc\b", "TMC", "https://www.tf1.fr/tmc/direct", "free"),
        (r"france\.tv\s*sport|francetv\s*sport", "France.tv Sport", "https://www.france.tv/sport/", "free"),
        (r"france\s*2\b", "France 2", "https://www.france.tv/france-2/direct.html", "free"),
        (r"france\s*3\b", "France 3", "https://www.france.tv/france-3/direct.html", "free"),
        (r"france\s*4\b", "France 4", "https://www.france.tv/france-4/direct.html", "free"),
        (r"m6\+|6play", "M6+", "https://www.m6.fr/", "free"),
        (r"^m6\b", "M6", "https://www.m6.fr/", "free"),
        (r"^w9\b", "W9", "https://www.m6.fr/w9", "free"),
    ):
        if re.search(pat, low):
            return cn, lk, tp
    return None, None, None


def scarica_francia_tv():
    risultati, seen = [], set()
    print("🇫🇷 Controllo Francia Sport TV (beIN Sports + Canal+ da tv-programme / tvsports)...")
    r = _safe_get("https://www.tv-programme.com/programme-tv-sport/", src="FR-tvprog", timeout=10)
    if r is not None:
        try:
            for blk in BeautifulSoup(r.text, "html.parser").find_all(["div", "article", "li", "tr"]):
                txt = re.sub(r"\s+", " ", blk.get_text(" | ", strip=True)).strip()
                if not (20 <= len(txt) <= 280) or txt.count("|") > 10:
                    continue
                low = txt.lower()
                if "rediffusion" in low or _HARD_REPLAY_IT_RE.search(low) or not re.search(r"\b(?:direct|en\s+cours|live)\b", low) or re.search(r"\b(?:canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|t[ée]l[ée]foot)\b", low):
                    continue
                ch_raw = next((f"{img.get('alt', '')} {img.get('title', '')}".strip() for img in blk.find_all("img") if f"{img.get('alt', '')} {img.get('title', '')}".strip()), "")
                ch_n, ch_lk, ch_tp = _map_francia_ch(ch_raw or txt)
                mdt = re.search(r"(\d{1,2})/(\d{1,2})\s*[·•-]?\s*(\d{1,2})[h:](\d{2})", low)
                if not ch_n or not mdt:
                    continue
                d_n, m_n, hh, mm = int(mdt.group(1)), int(mdt.group(2)), int(mdt.group(3)), int(mdt.group(4))
                yr = NOW.year + (1 if NOW.month == 12 and m_n == 1 else 0)
                try:
                    dt_ev = datetime(yr, m_n, d_n, hh, mm, tzinfo=ROME_TZ)
                except Exception:
                    continue
                parts = [p.strip() for p in txt.split("|") if p.strip() and not re.match(r"^(?:direct|en cours|voir|\d{1,2}/\d{1,2}.*)$", p.strip(), re.I)]
                if not parts:
                    continue
                full_fr = " ".join(parts)
                tit_fr = parts[-1] if extract_team_pair_py(parts[-1]) or len(parts[-1]) >= 5 else full_fr
                sport = classifica_sport(full_fr, full_fr, True, paese="Francia", canale=ch_n)
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(tit_fr, full_fr, full_fr, "", sport, "Francia", dt=dt_ev)
                    _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Francia", ch_n, ch_lk, ch_tp, full_fr)
        except Exception as e:
            _log_src("FR-tvprog", "", f"parse {type(e).__name__}: {e}")

    r2 = _safe_get("https://www.tvsports.fr/", src="FR-alt", timeout=10)
    if r2 is not None:
        try:
            lines = _extract_html_lines(r2.text)
            cur_d, cur_ch = NOW.date(), (None, None, None)
            for i, ln in enumerate(lines):
                if len(ln) < 35:
                    mc, ml, mtp = _map_francia_ch(ln)
                    if mc:
                        cur_ch = (mc, ml, mtp)
                        continue
                mt = re.match(r"^(\d{1,2})[h:](\d{2})\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                blk = f"{body} {lines[i + 1] if i + 1 < len(lines) else ''}".strip()
                ch_n, ch_lk, ch_tp = cur_ch if cur_ch[0] else _map_francia_ch(blk)
                if not ch_n or _HARD_REPLAY_IT_RE.search(blk) or re.search(REPLAY_REGEX, blk.lower()) or re.search(r"\b(?:canal\s+rugby\s+club|les\s+meilleurs\s+moments)\b", blk.lower()):
                    continue
                has_lv = bool(re.search(r"\b(?:direct|en\s+direct|live)\b", blk.lower()))
                if not has_lv and extract_team_pair_py(blk) is None:
                    continue
                sport = classifica_sport(body, blk, True, paese="Francia", canale=ch_n)
                if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_lv):
                    dt_ev = datetime(cur_d.year, cur_d.month, cur_d.day, hh, mm, tzinfo=ROME_TZ)
                    comp, ev_clean = arricchisci_epg(body, "", blk, "", sport, "Francia", dt=dt_ev)
                    _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Francia", ch_n, ch_lk, ch_tp, blk, has_lv)
        except Exception as e:
            _log_src("FR-alt", "tvsports.fr", f"parse {type(e).__name__}: {e}")
    print(f"✅ Francia Sport TV (beIN + Canal+): {len(risultati)} eventi")
    return risultati


def scarica_turchia_tv(real_fixtures=None):
    risultati, seen, now_tr = [], set(), NOW.astimezone(TR_TZ)
    print("🇹🇷🇦🇿 Controllo Turchia Free + CBC Sport AZ (sporekrani.com + htspor.com + tvyayinakisi + trtspor + aspor)...")
    by_comp_fx = {}
    for fx in (real_fixtures or []):
        if fx.get("comp") and fx.get("comp") != "__EXCLUDED__":
            by_comp_fx.setdefault(fx["comp"].lower(), []).append(fx)

    def _scan_tr_lines(lines, ch_name, ch_link, d_tr, sp_only=True, paese_ch="Turchia"):
        for i, ln in enumerate(lines):
            mt = re.match(r"^(\d{1,2})[:.](\d{2})(?:\s*[-–]\s*\d{1,2}[:.]\d{2})?\s*(.*)$", ln)
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            body = mt.group(3).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
            blk = f"{body} {lines[i + 1] if i + 1 < len(lines) else ''}".strip()
            low_b = blk.lower()
            if len(body) < 4 or _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b) or (not re.search(LIVE_WORDS_REGEX, low_b) and extract_team_pair_py(blk) is None):
                continue
            dt_it = datetime(d_tr.year, d_tr.month, d_tr.day, hh, mm, tzinfo=TR_TZ).astimezone(ROME_TZ)
            sport = classifica_sport(body, blk, sp_only, paese=paese_ch, canale=ch_name)
            if not sport or sport == "Match Sconosciuto" or (sport == "Boxe" and not re.search(LIVE_WORDS_REGEX, low_b)):
                continue
            comp, ev_clean = arricchisci_epg(body, "", blk, "", sport, paese_ch, dt=dt_it)
            if ch_name == "A Spor" and sport == "Calcio" and comp.lower() in ("calcio", ""):
                comp = "Coppa di Turchia"
            if extract_team_pair_py(ev_clean) is None and comp.lower() in by_comp_fx:
                cands = [fx for fx in by_comp_fx[comp.lower()] if abs((fx["dt"] - dt_it).total_seconds()) <= 2700 and fx.get("t1") and fx.get("t2")]
                if len(cands) == 1:
                    ev_clean = f"{cands[0]['t1']} - {cands[0]['t2']}"
            _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, paese_ch, ch_name, ch_link, "free", blk, bool(re.search(LIVE_WORDS_REGEX, low_b)))

    r_sp = _safe_get("https://www.sporekrani.com/", src="Sporekrani", timeout=10)
    if r_sp is not None:
        try:
            for blk_el in BeautifulSoup(r_sp.text, "html.parser").find_all(["div", "li", "tr", "article"]):
                txt = re.sub(r"\s+", " ", blk_el.get_text(" | ", strip=True)).strip()
                if not (18 <= len(txt) <= 240) or txt.count("|") > 10:
                    continue
                low = txt.lower()
                ch_hit = None
                for pat, cn, lk, p_ch in (
                    (r"\bht\s*spor\b", "HT Spor", "https://www.htspor.com/", "Turchia"),
                    (r"\btrt\s*spor\s*y", "TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "Turchia"),
                    (r"\btrt\s*spor\b", "TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "Turchia"),
                    (r"\ba\s*spor\b", "A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "Turchia"),
                    (r"\bbein\s*sports?\s*haber\b", "beIN Sports Haber", "https://www.beinsports.com/tr-tr", "Turchia"),
                    (r"\bcbc\s*sport\b", "CBC Sport AZ", "https://cbcsport.az/live/", "Azerbaigian"),
                ):
                    if re.search(pat, low):
                        ch_hit = (cn, lk, p_ch)
                        break
                if not ch_hit:
                    continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
                if not mt:
                    continue
                dt_it = datetime(now_tr.year, now_tr.month, now_tr.day, int(mt.group(1)), int(mt.group(2)), tzinfo=TR_TZ).astimezone(ROME_TZ)
                body = re.sub(r"\b\d{1,2}:\d{2}\b", "", txt.replace("|", " ")).strip()
                if _HARD_REPLAY_IT_RE.search(body) or re.search(REPLAY_REGEX, body.lower()):
                    continue
                sport = classifica_sport(body, body, True, paese=ch_hit[2], canale=ch_hit[0])
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(body, "", body, "", sport, ch_hit[2], dt=dt_it)
                    if ch_hit[0] == "A Spor" and sport == "Calcio" and comp.lower() in ("calcio", ""):
                        comp = "Coppa di Turchia"
                    _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, ch_hit[2], ch_hit[0], ch_hit[1], "free", body, bool(re.search(LIVE_WORDS_REGEX, low)))
        except Exception as e:
            _log_src("Sporekrani", "", f"parse {type(e).__name__}: {e}")

    for u_tr, ch_tr, lk_tr, so_tr in (
        ("https://www.htspor.com/", "HT Spor", "https://www.htspor.com/", True),
        ("https://www.tvyayinakisi.com/ht-spor-yayin-akisi/", "HT Spor", "https://www.htspor.com/", True),
        ("https://www.tvyayinakisi.com/trt-spor-yayin-akisi/", "TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", True),
        ("https://www.tvyayinakisi.com/a-spor-yayin-akisi/", "A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", True),
        ("https://www.trtspor.com.tr/yayin-akisi", "TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", True),
        ("https://www.trtspor.com.tr/yayin-akisi/trt-spor-yildiz", "TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", True),
        ("https://www.trtspor.com.tr/yayin-akisi/trt-1", "TRT 1", "https://www.trtizle.com/canli/tv/trt-1", False),
        ("https://www.aspor.com.tr/yayin-akisi", "A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", True),
    ):
        r_t = _safe_get(u_tr, src=f"TR/{ch_tr}", timeout=9)
        if r_t is not None:
            _scan_tr_lines(_extract_html_lines(r_t.text), ch_tr, lk_tr, now_tr.date(), sp_only=so_tr)
    print(f"✅ Turchia Free + CBC Sport AZ: {len(risultati)} eventi")
    return risultati


def scarica_ct_sport_cz():
    """Controlla sia ČT sport sia ČT sport Plus / iVysílání (inclusi Mondiali Hockey U20 e link diretto iVysílání!)."""
    risultati, seen = [], set()
    print("🇨🇿 Controllo ČT sport & ČT sport Plus / iVysílání (Rep. Ceca)...")
    for u_cz, default_ch, default_lk in (
        ("https://www.ceskatelevize.cz/sport/zive-vysilani/", "ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/"),
        ("https://www.ceskatelevize.cz/ivysilani/zive/", "ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/"),
        ("https://sport.ceskatelevize.cz/", "ČT sport", "https://sport.ceskatelevize.cz/"),
        ("https://www.ceskatelevize.cz/tv-program/", "ČT sport", "https://www.ceskatelevize.cz/ivysilani/"),
    ):
        r = _safe_get(u_cz, src="CTSport", timeout=10)
        if r is None:
            continue
        for ln in _extract_html_lines(r.text):
            mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
            if not mt:
                continue
            hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            low_b = body.lower()
            if _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b):
                continue
            is_u20 = bool(re.search(HOCKEY_U20_ALLOW_RE, low_b))
            has_lv = bool(re.search(LIVE_WORDS_REGEX, low_b)) or is_u20
            if not has_lv and extract_team_pair_py(body) is None:
                continue
            is_plus = ("plus" in low_b or "ivys" in low_b or "zive-vysilani" in u_cz or "/ivysilani/" in u_cz)
            ch_cz = "ČT sport Plus" if is_plus else default_ch
            lk_cz = "https://www.ceskatelevize.cz/ivysilani/" if is_plus else default_lk
            dt_it = datetime(NOW.year, NOW.month, NOW.day, hh, mm, tzinfo=PRAGUE_TZ).astimezone(ROME_TZ)
            sport = "Hockey su ghiaccio" if is_u20 else classifica_sport(body, body, True, paese="Rep. Ceca", canale=ch_cz)
            if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_lv):
                comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Rep. Ceca", dt=dt_it)
                if is_u20:
                    comp = "Mondiali Hockey U20"
                _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Rep. Ceca", ch_cz, lk_cz, "free", body, has_lv)
    print(f"✅ ČT sport / iVysílání CZ: {len(risultati)} eventi")
    return risultati


def scarica_orf_sport_at():
    risultati, seen = [], set()
    for slug, ch_n, so in (("orfs", "ORF SPORT +", True), ("orf1", "ORF 1", False)):
        r = _safe_get(f"https://tv.orf.at/program/{slug}/", src=f"ORF/{slug}", timeout=10)
        if r is None:
            continue
        for ln in _extract_html_lines(r.text):
            mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
            if not mt:
                continue
            hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            low_b = body.lower()
            if _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b):
                continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, low_b))
            if not has_live:
                continue
            sport = classifica_sport(body, body, so, paese="Austria", canale=ch_n)
            if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_live):
                dt_ev = datetime(NOW.year, NOW.month, NOW.day, hh, mm, tzinfo=ROME_TZ)
                comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Austria", dt=dt_ev)
                _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Austria", ch_n, "https://on.orf.at/live", "free", body, has_live)
    return risultati


def scarica_ertflix_gr():
    risultati, seen, cur_date_gr = [], set(), NOW.astimezone(ATHENS_TZ).date()
    print("🇬🇷 Controllo ERT / ERTFlix Grecia (con arricchimento competizioni)...")

    def parse_gr_lines(lines, fixed_ch=""):
        cur_ch, prev_hh, rollover = fixed_ch, None, 0
        for i, ln in enumerate(lines):
            low = ln.lower()
            if not fixed_ch and len(ln) < 35:
                for pat, cname in ((r"\b(?:ert\s*1|ερτ\s*1)\b", "ERT 1"), (r"\b(?:ert\s*2|ερτ\s*2)\b", "ERT 2"), (r"\b(?:ert\s*3|ερτ\s*3)\b", "ERT 3"), (r"\b(?:ert\s*sports?\s*2|ερτ\s*σπορ\s*2)\b", "ERT Sports 2"), (r"\b(?:ert\s*sports?\s*3|ερτ\s*σπορ\s*3)\b", "ERT Sports 3"), (r"\b(?:ert\s*sports?(?:\s*1)?|ερτ\s*σπορ)\b", "ERT Sports 1")):
                    if re.search(pat, low):
                        cur_ch, prev_hh, rollover = cname, None, 0
                        break
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*[-–]\s*\d{1,2}:\d{2})?\s*(.*)$", ln)
            if not cur_ch or not mt:
                continue
            hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            sub = lines[i + 1].strip() if i + 1 < len(lines) and not re.match(r"^\d{1,2}:\d{2}\b", lines[i + 1]) and len(lines[i + 1]) < 90 else ""
            if not tit:
                tit, sub = sub, ""
            if len(tit) < 4:
                continue
            if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                rollover += 1
            prev_hh = hh
            full_gr = f"{tit} {sub}".strip()
            if _HARD_REPLAY_IT_RE.search(full_gr):
                continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, full_gr.lower()))
            if (re.search(REPLAY_REGEX, full_gr.lower()) and not has_live) or (not has_live and (hh < 9 or hh >= 23)):
                continue
            sport = classifica_sport(full_gr, full_gr, cur_ch.startswith("ERT Sports"), paese="Grecia", cats_text=sub, canale=cur_ch)
            if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_live):
                d_real = cur_date_gr + timedelta(days=rollover)
                dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=ATHENS_TZ).astimezone(ROME_TZ)
                comp, ev_clean = arricchisci_epg(tit, sub, full_gr, sub, sport, "Grecia", dt=dt_it)
                _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Grecia", cur_ch, "https://www.ertflix.gr/", "free", full_gr, has_live)

    for u, ch_f in (("https://www.ert.gr/tv/program/", ""), ("https://www.ert.gr/tv/program/ert2/", "ERT 2"), ("https://www.ert.gr/tv/program/ert1/", "ERT 1"), ("https://www.ert.gr/tv/program/ert3/", "ERT 3"), ("https://www.ert.gr/tv/program/ert-sports/", "ERT Sports 1"), ("https://www.ertflix.gr/en/epg/now-on-tv", "")):
        r = _safe_get(u, src="ERTFlix", timeout=10)
        if r is not None:
            parse_gr_lines(_extract_html_lines(r.text), fixed_ch=ch_f)
    print(f"✅ ERTFlix / ERT Grecia: {len(risultati)} eventi")
    return risultati


def scarica_df1_de():
    return []


def scarica_suspilne_sport_ua():
    risultati, seen = [], set()
    r = _safe_get("https://suspilne.media/sport/", src="SuspilneUA", timeout=10)
    if r is not None:
        for ln in _extract_html_lines(r.text):
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", ln)
            if mt and re.search(r"пряма|наживо|live|біатлон|лиж|фехтуван|плаван|волейбол|хокей|футзал|дзюдо|боротьб|гімнаст|легка\s+атлет|теніс|футбол", ln.lower()):
                hh, mm = int(mt.group(1)), int(mt.group(2))
                dt_ev = datetime(NOW.year, NOW.month, NOW.day, hh, mm, tzinfo=ATHENS_TZ).astimezone(ROME_TZ)
                sport = classifica_sport(ln, ln, True, paese="Ucraina", canale="Suspilne Sport")
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(ln, "", ln, "", sport, "Ucraina", dt=dt_ev)
                    _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Ucraina", "Suspilne Sport", "https://suspilne.media/sport/", "free", ln)
    return risultati


def _parse_uk_channels(txt, comp_hint=""):
    low, ctx, found, seen = (txt or "").lower(), f"{comp_hint} {txt or ''}".lower(), [], set()
    specs = [
        ("BBC iPlayer", "https://www.bbc.co.uk/iplayer", "free", r"bbc\s*iplayer"), ("BBC Red Button", "https://www.bbc.co.uk/sport", "free", r"bbc\s*red\s*button|red\s*button"),
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*(?:one|1)"),
        ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*(?:two|2)"), ("BBC Three", "https://www.bbc.co.uk/iplayer/live/bbcthree", "free", r"bbc\s*(?:three|3)"),
        ("BBC Four", "https://www.bbc.co.uk/iplayer/live/bbcfour", "free", r"bbc\s*(?:four|4)"), ("BBC Scotland", "https://www.bbc.co.uk/iplayer/live/bbcscotland", "free", r"bbc\s*scotland"),
        ("BBC Alba", "https://www.bbc.co.uk/iplayer/live/bbcalba", "free", r"bbc\s*alba"), ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"), ("ITV4", "https://www.itv.com/", "free", r"itv\s*4"),
        ("ITVX", "https://www.itv.com/", "free", r"itvx"), ("Channel 4", "https://www.channel4.com/", "free", r"channel\s*4"), ("E4", "https://www.channel4.com/now/e4", "free", r"\be4\b"), ("4seven", "https://www.channel4.com/now/4seven", "free", r"\b4\s*seven\b"),
        ("Channel 5", "https://www.channel5.com/", "free", r"channel\s*5"), ("5Action", "https://www.channel5.com/", "free", r"\b5\s*action\b"), ("S4C", "https://www.s4c.cymru/clic/", "free", r"\bs4c\b"), ("STV", "https://player.stv.tv/", "free", r"stv(?:\s*player)?"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"), ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"), ("Sky Sports NFL", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*nfl"),
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"), ("Sky Sports Darts", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*darts"),
        ("Sky Sports F1", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*f1"), ("Sky Sports Tennis", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*tennis"),
        ("Sky Sports Golf", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*golf"), ("Sky Sports Action", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*action"),
        ("Sky Sports Arena", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*arena"), ("Sky Sports Mix", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*mix"),
        *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"), ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("Viaplay Sports 1", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*1"), ("Viaplay Sports 2", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*2"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"amazon\s*prime|prime\s*video"),
    ]
    for name, link, tipo, pat in specs:
        if re.search(pat, low) and name not in seen and not is_channel_blocked(name, "Inghilterra"):
            if name == "Prime Video UK" and re.search(r"\b(?:ligue\s*1|bundesliga|ppv)\b", ctx):
                continue
            seen.add(name)
            found.append((name, link, tipo))
    return found


def _is_uk_excluded_comp(txt):
    low = (txt or "").lower()
    if re.search(UK_MINOR_CALCIO_REGEX, low) and not re.search(EURO_CUPS_REGEX, low):
        return True
    if re.search(CALCIO_FEMMINILE_TOP_RE, low):
        return False
    return bool(re.search(r"\b(?:sky\s*bet\s+)?(?:championship|league\s+one|league\s+two|national\s+league|efl\s+trophy|vertu\s+trophy|scottish\s+championship|women'?s?\s+super\s+league|wsl)\b", low) and not re.search(r"\b(?:world|european|united\s+rugby|champions|darts|snooker|one\s+day)\b", low))


def scarica_uk_live_sources():
    eventi, extra_fx = [], []
    print("🇬🇧 Controllo fonti UK (Live-FootballOnTV)...")
    for url in ("https://www.live-footballontv.com/freeview-football-on-tv.html", "https://www.live-footballontv.com/"):
        r = _safe_get(url, src="UK-LFOTV", timeout=14)
        if r is None:
            continue
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.astimezone(LONDON_TZ).date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    cur_date = datetime(int(md.group(3)), MESI_EN[md.group(2)], int(md.group(1))).date()
                    continue
                mt_same, mt_only = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I), re.match(r"^(\d{2}):(\d{2})$", ln)
                if mt_same:
                    hh, mm, t1, t2, idx_after = int(mt_same.group(1)), int(mt_same.group(2)), mt_same.group(3).strip(), mt_same.group(4).strip(), i + 1
                elif mt_only and i + 1 < len(lines):
                    m_vs = re.match(r"^(.+?)\s+(?:v|vs)\s+(.+)$", lines[i + 1], re.I)
                    if not m_vs:
                        continue
                    hh, mm, t1, t2, idx_after = int(mt_only.group(1)), int(mt_only.group(2)), m_vs.group(1).strip(), m_vs.group(2).strip(), i + 2
                else:
                    continue
                dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT):
                    continue
                comp_hint = lines[idx_after] if idx_after < len(lines) and not re.match(r"^\d{2}:\d{2}", lines[idx_after]) else ""
                ch_text = " ".join(lines[idx_after:min(len(lines), idx_after + 5)])
                k1, k2 = norm_team_py(t1), norm_team_py(t2)
                if _is_uk_excluded_comp(f"{comp_hint} {t1} {t2}") or classifica_sport(f"football {comp_hint} {t1} vs {t2}", f"football {comp_hint} {t1} vs {t2}", True, paese="Inghilterra") != "Calcio":
                    extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "__EXCLUDED__", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                    continue
                extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                comp, ev_clean = arricchisci_epg(f"{t1} - {t2}", comp_hint, "", "", "Calcio", "Inghilterra", dt=dt_r)
                for cname, clink, ctipo in _parse_uk_channels(ch_text, f"{comp_hint} {comp}"):
                    eventi.append({"data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": "Inghilterra", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{comp_hint} {t1} - {t2}"})
        except Exception as e:
            _log_src("UK-LFOTV", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ UK Live Sources: {len(eventi)} eventi")
    return eventi, extra_fx


def _map_albania_channel(raw_ch):
    low = (raw_ch or "").lower().strip()
    m_art = re.search(r"\b(?:art\s*sport|artsport|art\s*motion\s*sport|artmotion\s*sport)\s*([1-6])\b|\bsport\s*([1-6])\s*ks\b", low)
    if m_art:
        return f"Art Sport {m_art.group(1) or m_art.group(2)}", "https://artmotion.net/", "pay"
    m_ss = re.search(r"\bsuper\s*sport\s*([1-7])\b", low)
    if m_ss:
        return f"SuperSport {m_ss.group(1)}", "https://www.digitalb.al/", "pay"
    m_tr = re.search(r"\btring\s*sport\s*([1-7])\b", low)
    if m_tr:
        return f"Tring Sport {m_tr.group(1)}", "https://tring.al/", "pay"
    m_tve = re.match(r"^sport\s*([1-4])$", low)
    if m_tve:
        return f"Tring Sport {m_tve.group(1)}", "https://tring.al/", "pay"
    if "rtsh sport" in low:
        return "RTSH Sport", "https://tvsh.rtsh.al/", "free"
    if "tv klan" in low:
        return "TV Klan", f"https://www.google.com/search?q={quote_plus('TV Klan Albania live')}", "free"
    return None, None, None


def scarica_albania_sport():
    risultati, seen_al = [], set()
    mesi_al = {"jan": 1, "janar": 1, "shk": 2, "shkurt": 2, "mar": 3, "mars": 3, "pri": 4, "prill": 4, "maj": 5, "qer": 6, "qershor": 6, "kor": 7, "korrik": 7, "gus": 8, "gusht": 8, "sht": 9, "shtator": 9, "tet": 10, "tetor": 10, "nën": 11, "nen": 11, "nentor": 11, "nëntor": 11, "dhj": 12, "dhjetor": 12, "dec": 12}
    print("🇦🇱 Controllo Tring Sport, Art Sport / ArtMotion (Kosovo/Albania), SuperSport & TV Klan...")

    for _, dn_joined, dt_ev, tit, sub, desc, cats in _load_tvprofil_live_xml():
        ch_name, ch_link, ch_tipo = None, None, None
        for part_dn in dn_joined.split("|"):
            cn, cl, ct = _map_albania_channel(part_dn)
            if cn:
                ch_name, ch_link, ch_tipo = cn, cl, ct
                break
        if not ch_name:
            continue
        full_t = f"{tit} {sub} {cats}".strip()
        if re.search(ALBANIA_CALCIO_REGEX, full_t, re.I) and not re.search(EURO_CUPS_REGEX, full_t, re.I):
            continue
        sport = classifica_sport(f"{tit} {sub}", f"{full_t} {desc}", True, paese="Albania", cats_text=cats, canale=ch_name)
        if sport and sport != "Match Sconosciuto":
            comp, ev_clean = arricchisci_epg(tit, sub, desc, cats, sport, "Albania", dt=dt_ev)
            _emit_ev(risultati, seen_al, dt_ev, sport, comp, ev_clean, "Albania", ch_name, ch_link, ch_tipo or "pay", full_t, True)

    r = _safe_get("https://tring.al/kalendari-sportiv/", src="AL-Tring", timeout=12)
    if r is not None:
        try:
            for tr in BeautifulSoup(r.text, "html.parser").find_all("tr"):
                cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
                if len(cols) < 5 or not re.search(r"\d{1,2}:\d{2}", cols[1]):
                    continue
                md, mt = re.search(r"(\d{1,2})\s+([a-zë]+)\s+(202\d)", cols[0].lower()), re.search(r"(\d{1,2}):(\d{2})", cols[1])
                if not md or not mt or md.group(2) not in mesi_al:
                    continue
                dt_it = datetime(int(md.group(3)), mesi_al[md.group(2)], int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                nums = list(dict.fromkeys(re.findall(r"tring\s*sport\s*(\d)", cols[4].lower())))
                if nums:
                    ch_name, full_t = f"Tring Sport {nums[0]}", f"{cols[3]} {cols[2]}".strip()
                    sport = classifica_sport(full_t, full_t, True, paese="Albania", cats_text=cols[3], canale=ch_name)
                    if sport and not (sport == "Boxe" and not re.search(LIVE_WORDS_REGEX, full_t.lower())):
                        comp, ev_clean = arricchisci_epg(cols[2], cols[3], "", cols[3], sport, "Albania", dt=dt_it)
                        _emit_ev(risultati, seen_al, dt_it, sport, comp, ev_clean, "Albania", ch_name, "https://tring.al/", "pay", full_t, bool(re.search(LIVE_WORDS_REGEX, full_t.lower())))
        except Exception as e:
            _log_src("AL-Tring", "", f"parse {type(e).__name__}: {e}")

    r_ks = _safe_get("https://tvprofil.com/ks/", src="AL-TvProfil-KS", timeout=10)
    if r_ks is not None:
        try:
            cur_ch, cur_link = None, None
            for ln in _extract_html_lines(r_ks.text):
                if len(ln) < 35:
                    mc, ml, _ = _map_albania_channel(ln)
                    if mc:
                        cur_ch, cur_link = mc, ml
                        continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
                if not mt:
                    continue
                hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                ch_here, lk_here = (cur_ch, cur_link) if cur_ch else _map_albania_channel(body)[:2]
                if not ch_here:
                    continue
                low_b = body.lower()
                if "program sportiv" in low_b or _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b) or re.search(MAGAZINE_ALWAYS_REGEX, low_b):
                    continue
                if re.search(ALBANIA_CALCIO_REGEX, low_b) and not re.search(EURO_CUPS_REGEX, low_b):
                    continue
                has_lv = bool(re.search(LIVE_WORDS_REGEX, low_b))
                if not has_lv and extract_team_pair_py(body) is None:
                    continue
                dt_it = datetime(NOW.year, NOW.month, NOW.day, hh, mm, tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    sport = classifica_sport(body, body, True, paese="Albania", canale=ch_here)
                    if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not has_lv):
                        comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Albania", dt=dt_it)
                        _emit_ev(risultati, seen_al, dt_it, sport, comp, ev_clean, "Albania", ch_here, lk_here or "https://artmotion.net/", "pay", body, has_lv)
        except Exception as e:
            _log_src("AL-TvProfil-KS", "https://tvprofil.com/ks/", f"parse {type(e).__name__}: {e}")

    print(f"✅ Albania Live (TvProfil XML + Tring + KS): {len(risultati)} eventi")
    return risultati


def _map_arena_ch(raw_ch, suffix="RS"):
    low = re.sub(r"[-_]+", " ", (raw_ch or "").lower()).strip()
    if "fight" in low:
        return ""
    m_p = re.search(r"arena\s*(?:sport\s*)?(?:premium\s*([1-5])|([1-5])\s*premium)\b", low)
    if m_p:
        p_num = int(m_p.group(1) or m_p.group(2))
        if suffix == "BA" and p_num > 3:
            return ""
        return f"Arena Premium {p_num} {suffix}"
    m_a = re.search(r"arena\s*sport\s*(10|[1-9])\b", low)
    if m_a:
        num = int(m_a.group(1))
        max_ch = 8 if suffix == "HR" else 5
        if 1 <= num <= max_ch:
            return f"Arena Sport {num} {suffix}"
    if suffix == "RS":
        if "tenis" in low or "tennis" in low:
            return "Arena Tenis RS"
        if "adrenalin" in low:
            return "Arena Adrenalin RS"
        if "1x2" in low:
            return "Arena Sport 1x2 RS"
    return ""


def _map_sk_hr_ch(raw_ch):
    low = re.sub(r"[-_]+", " ", (raw_ch or "").lower()).strip()
    m_sk = re.search(r"(?:sport\s*klub|\bsk)\s*([1-6])\b", low)
    if m_sk:
        return f"SportKlub {m_sk.group(1)} HR"
    return ""


def scarica_arena_sport_ufficiale():
    risultati, seen = [], set()
    print("🇷🇸🇭🇷 Controllo Arena Sport RS/HR(1-8)/BA & SportKlub HR(1-6)...")

    def _emit_arena(dt_ev, paese, ch_name, link, title, comp_hint="", is_live=True):
        if not ch_name or is_channel_blocked(ch_name, paese) or not (MIN_DT <= dt_ev <= MAX_DT):
            return
        title = _clean_it_title_prefix(title)
        full_t = f"{comp_hint} {title}".strip()
        low = full_t.lower()
        if _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low) or re.search(r"\b(?:klasic\w*|pregled|najava|emisija|specijal|zviždaljka|sport\s+bez\s+granica|žive\s+za)\b", low):
            return
        sport = classifica_sport(full_t, full_t, True, paese=paese, cats_text=comp_hint, canale=ch_name)
        if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and not is_live):
            comp, ev_clean = arricchisci_epg(title, comp_hint, full_t, comp_hint, sport, paese, dt=dt_ev)
            _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, paese, ch_name, link, "pay", full_t, is_live)

    for cid, dn_joined, dt_ev, tit, sub, desc, cats in _load_tvprofil_live_xml():
        low_id = f"{cid} {dn_joined}".lower()
        if "sportklub" in low_id or "sport klub" in low_id:
            if re.search(r"\bhr\b|hrvatska|croatia", low_id) or not re.search(r"\b(?:rs|sr|ba|bih|si|slo|mk|me|pl)\b", low_id):
                sk_ch = next((_map_sk_hr_ch(p) for p in dn_joined.split("|") if _map_sk_hr_ch(p)), "")
                if sk_ch:
                    _emit_arena(dt_ev, "Croazia", sk_ch, "https://sportklub.n1info.hr/", tit, sub or cats, True)
            continue
        if "arena" not in low_id:
            continue
        suffix, paese_a, lk_a = ("HR", "Croazia", "https://www.tvarenasport.hr/") if re.search(r"\bhr\b|hrvatska", low_id) else (("BA", "Bosnia", "https://www.tvarenasport.ba/") if re.search(r"\b(?:ba|bih)\b|bosna", low_id) else ("RS", "Serbia", "https://www.tvarenasport.com/"))
        ch_found = next((_map_arena_ch(p, suffix) for p in dn_joined.split("|") if _map_arena_ch(p, suffix)), "")
        if ch_found:
            _emit_arena(dt_ev, paese_a, ch_found, lk_a, tit, sub or cats, True)

    for url, paese, suffix, link in (
        ("https://www.tvarenasport.com/", "Serbia", "RS", "https://www.tvarenasport.com/"),
        ("https://www.tvarenasport.com/tv-program", "Serbia", "RS", "https://www.tvarenasport.com/"),
        ("https://www.tvarenasport.hr/tv-program", "Croazia", "HR", "https://www.tvarenasport.hr/"),
    ):
        r = _safe_get(url, src=f"Arena/{suffix}", timeout=10)
        if r is None:
            continue
        try:
            sp, parsed_any = BeautifulSoup(r.text, "html.parser"), False
            for blk in sp.find_all(["div", "article", "li", "tr", "a"]):
                txt = re.sub(r"\s+", " ", blk.get_text(" | ", strip=True)).strip()
                if not (15 <= len(txt) <= 280) or txt.count("|") > 12 or ("uživo" not in txt.lower() and "live" not in txt.lower()):
                    continue
                m_hm = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
                ch_found = next((_map_arena_ch(f"{img.get('alt', '')} {img.get('title', '')} {img.get('src', '')}", suffix) for img in blk.find_all("img") if _map_arena_ch(f"{img.get('alt', '')} {img.get('title', '')} {img.get('src', '')}", suffix)), "") or _map_arena_ch(txt, suffix)
                if not m_hm or not ch_found:
                    continue
                m_d = re.search(r"\b(\d{1,2})\.(\d{1,2})\.", txt)
                try:
                    ev_d = datetime(NOW.year + (1 if NOW.month == 12 and int(m_d.group(2)) == 1 else 0), int(m_d.group(2)), int(m_d.group(1))).date() if m_d else NOW.date()
                except Exception:
                    ev_d = NOW.date()
                parts = [p.strip() for p in txt.split("|") if p.strip() and not re.match(r"^(?:\d{1,2}\.\d{1,2}\.?|\d{1,2}:\d{2}|uživo|live|arena.*)$", p.strip(), re.I)]
                if parts:
                    title_main = _clean_it_title_prefix(next((p for p in parts if extract_team_pair_py(p) or len(p) >= 6), parts[0]))
                    _emit_arena(datetime(ev_d.year, ev_d.month, ev_d.day, int(m_hm.group(1)), int(m_hm.group(2)), tzinfo=ROME_TZ), paese, ch_found, link, title_main, " ".join(p for p in parts if p != title_main), True)
                    parsed_any = True
            if not parsed_any:
                cur_ch = ""
                for ln in _extract_html_lines(r.text):
                    if len(ln) < 35 and _map_arena_ch(ln, suffix):
                        cur_ch = _map_arena_ch(ln, suffix)
                    else:
                        mt = re.match(r"^(\d{2}):(\d{2})\s*(.+)$", ln)
                        if cur_ch and mt and re.search(LIVE_WORDS_REGEX, mt.group(3).lower()):
                            _emit_arena(NOW.replace(hour=int(mt.group(1)), minute=int(mt.group(2)), second=0, microsecond=0), paese, cur_ch, link, mt.group(3).strip(), "", True)
        except Exception as e:
            _log_src(f"Arena/{suffix}", url, f"parse {type(e).__name__}: {e}")

    for tp_url in ("https://tvprofil.com/rs/tvprogram/", "https://naslovi.net/tv-program/sport"):
        r_tp = _safe_get(tp_url, src="Arena-tp", timeout=10)
        if r_tp is None:
            continue
        cur_ch = ""
        for ln in _extract_html_lines(r_tp.text):
            if len(ln) < 40 and _map_arena_ch(ln, "RS"):
                cur_ch = _map_arena_ch(ln, "RS")
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})[.\s]+(?:sport[.\s]+)?(.+)$", ln, re.I)
            if not mt:
                continue
            body = mt.group(3).strip()
            m_end = re.search(r"\s+-\s+(Arena\s+[^-–]+)\.?$", body, re.I)
            ch_here = _map_arena_ch(m_end.group(1) if m_end else body, "RS") or cur_ch
            if m_end:
                body = body[:m_end.start()].strip()
            has_lv = bool(re.search(r"\b(?:uživo|uzivo|premijera|live)\b", body.lower()))
            if ch_here and (has_lv or extract_team_pair_py(body) is not None):
                _emit_arena(NOW.replace(hour=int(mt.group(1)), minute=int(mt.group(2)), second=0, microsecond=0), "Serbia", ch_here, "https://www.tvarenasport.com/", body, "", has_lv)

    print(f"✅ Arena Sport & SportKlub HR Ufficiale: {len(risultati)} eventi")
    return risultati


def scarica_ehf_handball_calendar(start_ref):
    out, seen_h = [], set()
    seas_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
    seas_str = f"{seas_yr}-{(seas_yr + 1) % 100:02d}"

    def add_hb(dt_h, comp_h, t1, t2, round_h=""):
        if not dt_h or not (start_ref <= dt_h <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_h.strftime("%Y-%m-%d %H:%M"), comp_h, pair)
        if uk not in seen_h:
            seen_h.add(uk)
            out.append({"dt": dt_h, "sport": "Pallamano", "comp": comp_h, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set(), "round": round_h})

    for url, comp_lbl in (
        (f"https://ehfeuro.eurohandball.com/women/{NOW.year}/matches/", "Europei Femminili"),
        (f"https://ehfcl.eurohandball.com/men/{seas_str}/matches/", "Champions League Maschile"),
        (f"https://ehfcl.eurohandball.com/women/{seas_str}/matches/", "Champions League Femminile"),
    ):
        r = _safe_get(url, src="EHF-SPA", timeout=10)
        if r is None:
            continue
        lines = _extract_html_lines(r.text)
        cur_d, cur_round = NOW.date(), ""
        for i, ln in enumerate(lines):
            low = ln.lower()
            if any(k in low for k in ("main round", "group ", "preliminary", "quarter", "semi-final", "final", "cluj", "katowice")) and len(ln) < 70:
                f_it, city = estrai_fase_it(ln, "Pallamano"), ("Cluj-Napoca" if "cluj" in low else ("Katowice" if "katowice" in low else ""))
                cur_round = " • ".join(p for p in (f_it, city) if p) or cur_round
            md_en = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(?:\s+(202\d))?\b", low)
            if md_en and len(ln) < 40:
                m_num = MESI_EN[md_en.group(2)]
                cur_d = datetime(int(md_en.group(3)) if md_en.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)), m_num, int(md_en.group(1))).date()
                continue
            m_vs = re.search(r"^(\d{1,2}):(\d{2})[^A-Za-z]*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,35}?)\s+(?:v\.?|vs\.?|-)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,35})$", ln, re.I)
            if m_vs:
                add_hb(datetime(cur_d.year, cur_d.month, cur_d.day, int(m_vs.group(1)), int(m_vs.group(2)), tzinfo=ROME_TZ), comp_lbl, m_vs.group(3), m_vs.group(4), cur_round)
            elif re.match(r"^(\d{1,2}):(\d{2})$", ln) and 1 <= i and i + 1 < len(lines):
                mt_hm = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                t1_c, t2_c = lines[i - 1], lines[i + 1]
                if 2 <= len(t1_c) <= 34 and 2 <= len(t2_c) <= 34 and not re.search(r"\d{1,2}:\d{2}|round|group", f"{t1_c} {t2_c}".lower()):
                    add_hb(datetime(cur_d.year, cur_d.month, cur_d.day, int(mt_hm.group(1)), int(mt_hm.group(2)), tzinfo=ROME_TZ), comp_lbl, t1_c, t2_c, cur_round)

    for hg_u in ("https://handball-globe.tv/hgt", "https://www.ihf.info/competitions"):
        rhg = _safe_get(hg_u, src="IHF", timeout=9)
        if rhg is None:
            continue
        lines_hg = _extract_html_lines(rhg.text)
        for i, ln in enumerate(lines_hg):
            m_vs = re.search(r"^([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,30}?)\s+[-–—]\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,30})$", ln)
            if not m_vs:
                continue
            ctx = " ".join(lines_hg[max(0, i - 3):min(len(lines_hg), i + 4)])
            md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", ctx.lower())
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", ctx)
            if md and mt:
                m_n = MESI_EN[md.group(2)]
                yr = NOW.year + (1 if NOW.month == 12 and m_n == 1 else 0)
                try:
                    dt_hg = datetime(yr, m_n, int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                    add_hb(dt_hg, "Mondiali" if "world" in ctx.lower() else ("Europei" if "euro" in ctx.lower() else "Torneo Internazionale"), m_vs.group(1), m_vs.group(2), estrai_fase_it(ctx, "Pallamano"))
                except Exception:
                    pass

    wiki_hb = (
        ([(f"https://en.wikipedia.org/wiki/{NOW.year}_European_Women%27s_Handball_Championship", "Europei Femminili")] if NOW.month in (11, 12) else [])
        + ([(f"https://en.wikipedia.org/wiki/{NOW.year}_European_Men%27s_Handball_Championship", "Europei Maschili")] if NOW.month in (1, 2) else [])
        + [
            (f"https://en.wikipedia.org/wiki/{seas_yr}%E2%80%93{(seas_yr + 1) % 100:02d}_EHF_Champions_League", "Champions League Maschile"),
            (f"https://en.wikipedia.org/wiki/{seas_yr}%E2%80%93{(seas_yr + 1) % 100:02d}_Women%27s_EHF_Champions_League", "Champions League Femminile"),
        ]
    )
    for w_url, w_comp in wiki_hb:
        rw = _safe_get(w_url, src="EHF-Wiki", headers=WIKI_HEADERS, timeout=10, impersonate=False)
        if rw is None:
            continue
        try:
            sp_w = BeautifulSoup(rw.text, "html.parser")
            boxes = sp_w.find_all(["div", "tr", "table"], class_=re.compile(r"vevent|footballbox|handballbox"))
            if not boxes:
                boxes = [tr for tb in sp_w.find_all("table", class_=re.compile(r"wikitable")) for tr in tb.find_all("tr")]
            for box in boxes:
                txt_b = re.sub(r"\s+", " ", box.get_text(" ", strip=True))
                low_b = txt_b.lower()
                md1 = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(202\d))?\b", low_b)
                md2 = None if md1 else re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})(?:,\s*(202\d))?\b", low_b)
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", low_b)
                if (not md1 and not md2) or not mt:
                    continue
                d_day, m_name, y_str = (int(md1.group(1)), md1.group(2), md1.group(3)) if md1 else (int(md2.group(2)), md2.group(1), md2.group(3))
                m_num = MESI_EN[m_name]
                try:
                    dt_w = datetime(int(y_str) if y_str else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)), m_num, d_day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                except Exception:
                    continue
                teams = list(dict.fromkeys(
                    a.get_text(" ", strip=True)
                    for a in box.find_all("a", href=True)
                    if ("national_" in a["href"].lower() or "handball" in a["href"].lower() or "hc_" in a["href"].lower() or "rk_" in a["href"].lower())
                    and 2 <= len(a.get_text(strip=True)) <= 32
                ))
                city = "Cluj-Napoca" if "cluj" in low_b else ("Katowice" if "katowice" in low_b else "")
                stage = estrai_fase_it(txt_b, "Pallamano") or ("Main Round" if "Europei" in w_comp else "Fase a gironi")
                if len(teams) >= 2:
                    add_hb(dt_w, w_comp, teams[0], teams[1], " • ".join(p for p in (stage, city) if p))
        except Exception as e:
            _log_src("EHF-Wiki", w_url, f"parse {type(e).__name__}: {e}")
    print(f"✅ EHF/IHF Handball Calendar: {len(out)} partite")
    return out


def scarica_epcr_rugby_calendar(start_ref):
    out, seen_r = [], set()
    for url, comp_lbl, tz_src in (
        ("https://www.epcrugby.com/champions-cup/matches/", "Champions Cup", ROME_TZ),
        ("https://www.epcrugby.com/challenge-cup/matches/", "Challenge Cup", ROME_TZ),
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup", LONDON_TZ),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup", LONDON_TZ),
    ):
        r = _safe_get(url, src="EPCR-Rugby", headers={"Accept-Language": "en-GB,en;q=0.9"}, timeout=10)
        if r is None:
            continue
        try:
            lines, cur_d = _extract_html_lines(r.text), NOW.astimezone(tz_src).date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
                if md and len(ln) < 42:
                    m_num = MESI_EN[md.group(2)]
                    cur_d = datetime(int(md.group(3)) if md.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)), m_num, int(md.group(1))).date()
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and 1 <= i and i + 1 < len(lines):
                    t1, t2 = lines[i - 1], (lines[i + 2] if re.match(r"^(?:vs\.?|-)$", lines[i + 1], re.I) and i + 2 < len(lines) else lines[i + 1])
                    if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|bbc|epcr", f"{t1} {t2}".lower()):
                        dt_it = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=tz_src).astimezone(ROME_TZ)
                        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
                        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                        uk = (dt_it.strftime("%Y-%m-%d"), comp_lbl, tuple(sorted((k1, k2))))
                        if start_ref <= dt_it <= MAX_DT and len(k1) >= 2 and len(k2) >= 2 and uk not in seen_r:
                            seen_r.add(uk)
                            out.append({"dt": dt_it, "sport": "Rugby", "comp": comp_lbl, "t1": t1_it, "t2": t2_it, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
        except Exception as e:
            _log_src("EPCR-Rugby", url, f"parse {type(e).__name__}: {e}")
    return out


def scarica_dazn_free_multi(real_fixtures=None):
    risultati, seen = [], set()
    print("⚡ Controllo DAZN Free & Regole DAZN Multi-Paese (PT ACB Free, CA, ES, IT + Rugby EPCR)...")
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    has_sun_nfl_19 = any(fx.get("sport") == "Football Americano" and fx.get("comp") == "NFL" and fx["dt"].weekday() == 6 and 18 <= fx["dt"].hour <= 20 for fx in all_fx)

    for fx in all_fx:
        sp, comp, dt_fx = fx.get("sport"), fx.get("comp") or "", fx["dt"]
        ev_tit = f"{fx['t1']} - {fx['t2']}" if fx.get("t1") and fx.get("t2") else ""
        if not ev_tit:
            continue
        if sp == "Basket" and comp == "Liga Endesa":
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "free")
        if (sp == "Calcio" and comp == "Bundesliga" and dt_fx.weekday() == 4) or sp == "College Football":
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "DAZN Free Canada", "DAZN Free (CA)", "https://www.dazn.com/en-CA/home", "free")
        if sp == "Calcio" and comp == "FIFA Intercontinental Cup":
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/fifaplus", "free")
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "free")
        if sp == "Rugby" and (comp == "Champions Cup" or (comp == "Challenge Cup" and re.search(r"\b(?:benetton|zebre)\b", ev_tit, re.I))):
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "Italia", "DAZN IT", "https://www.dazn.com/it-IT/home", "pay")

    if has_sun_nfl_19:
        sun_dt = next(fx["dt"].replace(hour=19, minute=0, second=0, microsecond=0) for fx in all_fx if fx.get("sport") == "Football Americano" and fx["dt"].weekday() == 6 and 18 <= fx["dt"].hour <= 20)
        _emit_ev(risultati, seen, sun_dt, "Football Americano", "NFL", "NFL RedZone", "DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home", "free", "NFL RedZone DAZN ES gratis")

    free_cfgs = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", "hl=it&gl=IT&ceid=IT:it", '"DAZN" ("gratis" OR "senza abbonamento" OR "in chiaro")', r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|freemium|free)\b"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home", "hl=es&gl=ES&ceid=ES:es", '"DAZN" ("gratis" OR "gratuito" OR "en abierto")', r"\b(?:gratis|gratuit\w*|en\s+abierto|freemium)\b"),
        ("DAZN Free Germania", "DAZN Free (DE)", "https://www.dazn.com/de-DE/home", "hl=de&gl=DE&ceid=DE:de", '"DAZN" ("kostenlos" OR "ohne Abo")', r"\b(?:kostenlos|gratis|ohne\s+abo|freemium)\b"),
        ("DAZN Free Francia", "DAZN Free (FR)", "https://www.dazn.com/fr-FR/home", "hl=fr&gl=FR&ceid=FR:fr", '"DAZN" ("gratuit" OR "en clair")', r"\b(?:gratuit\w*|en\s+clair|sans\s+abonnement)\b"),
        ("DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "hl=pt-PT&gl=PT&ceid=PT:pt-150", '"DAZN" ("grátis" OR "gratuito" OR "em aberto")', r"\b(?:gr[áa]tis|gratuit\w*|em\s+aberto|freemium)\b"),
    ]

    for idx_c, (p_lbl, c_lbl, lk_u, gl, q, f_re) in enumerate(free_cfgs):
        if idx_c > 0:
            time.sleep(0.8)
        texts = []
        rss_url = f"https://news.google.com/rss/search?q={quote_plus(q + ' when:5d')}&{gl}"
        rr = _safe_get(rss_url, src=f"DAZN-RSS/{p_lbl}", headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=9, impersonate=False)
        if rr is not None and "<item>" in rr.text:
            try:
                texts.extend(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}" for it in ET.fromstring(rr.content).findall("./channel/item")[:10])
            except Exception as e:
                _log_src(f"DAZN-RSS/{p_lbl}", "", f"parse {type(e).__name__}: {e}")
        for txt in texts:
            clean_t = re.sub(r"\s+", " ", BeautifulSoup(txt or "", "html.parser").get_text(" ")).strip()
            if not re.search(f_re, clean_t.lower(), re.I) or "dazn" not in clean_t.lower():
                continue
            t_norm, t_words = norm_team_py(clean_t), {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", clean_t)}
            for fx in all_fx:
                if not fx.get("t1") or not fx.get("t2"):
                    continue
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if ((k1 in t_norm) if len(k1) >= 4 else (len(k1) >= 2 and k1 in t_words)) and ((k2 in t_norm) if len(k2) >= 4 else (len(k2) >= 2 and k2 in t_words)):
                    _emit_ev(risultati, seen, fx["dt"], fx["sport"], fx.get("comp") or fx["sport"], f"{fx['t1']} - {fx['t2']}", p_lbl, c_lbl, lk_u, "free")

    print(f"✅ DAZN Free Multi-Paese & EPCR Rugby: {len(risultati)} eventi")
    return risultati


def scarica_sporteurope_free(): return []
def scarica_euroleague_tv_listings(real_fixtures=None): return [], []
def scarica_federscherma(): return []
