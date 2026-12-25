import concurrent.futures
import html as html_lib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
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
        "just a moment" in low or "attention required" in low
        or "cf-browser-verification" in low or "enable javascript and cookies to continue" in low
    )


def _safe_get(url, src="HTTP", timeout=14, headers=None, impersonate=True, verify=True, retry_on_403=False):
    try:
        try:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, verify=verify, retry_on_403=retry_on_403)
        except TypeError:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, verify=verify)
        if r.status_code != 200:
            _log_src(src, url, "[CF]" if _is_cf_block(r.text) else "", status=r.status_code)
            return None
        if _is_cf_block(r.text):
            _log_src(src, url, "blocco Cloudflare / JS challenge", status=r.status_code)
            return None
        return r
    except Exception as e:
        _log_src(src, url, f"{type(e).__name__}: {e}")
        return None


WIKI_HEADERS = {"User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)", "Accept-Language": "en-US,en;q=0.9"}
MESI_IT = {"gennaio": 1, "gen": 1, "febbraio": 2, "feb": 2, "marzo": 3, "mar": 3, "aprile": 4, "apr": 4, "maggio": 5, "mag": 5, "giugno": 6, "giu": 6, "luglio": 7, "lug": 7, "agosto": 8, "ago": 8, "settembre": 9, "set": 9, "sett": 9, "ottobre": 10, "ott": 10, "novembre": 11, "nov": 11, "dicembre": 12, "dic": 12}
MESI_EN = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

LAST_IT_STATS = {}
LAST_WINTER_VENUES = set()
LAST_WINTER_VENUES_BY_DATE = {}

_GENERALIST_IT_CHANS = {"Canale 5", "Italia 1", "20 Mediaset", "La7", "Nove", "DMAX", "Rai 1", "Rai 3"}
_WINTER_SPORTS_IT = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Salto con gli Sci", "Biathlon & Fondo", "Bob & Skeleton", "Slittino", "Pattinaggio"}
_WINTER_PLACEHOLDER_IT_RE = re.compile(r"^(?:sci\s+alpino(?:\s+(?:uomini|donne))?|snowboard(?:\s+(?:uomini|donne))?|biathlon\s*(?:&|e)?\s*fondo|biathlon|sci\s+di\s+fondo|salto\s+con\s+gli\s+sci|pattinaggio(?:\s+di\s+figura)?|sci\s+freestyle|slittino|bob(?:\s*&\s*skeleton)?)$", re.I)
_WINTER_TRAINING_IT_RE = re.compile(r"\b(?:prov[ae]\s+cronometrat\w*|prove\s+ufficial\w*|training|ricognizion\w*|allenament\w*)\b", re.I)
_HARD_REPLAY_IT_RE = re.compile(
    r"\b(?:replic[ah]e?|differita|replay|re-?run|re-?live|re-?air|zeitversetzt|zv\.?|hl\.?\s+|highlights?|sintesi|archivio|recap|"
    r"the\s+six\b|naver\s*x\s*hyundai|mlb\s+(?:ultimate|25)|ultimate\s+lineup|christmas\s+day\s*[-–—]?\s*(?:smg|msg)|"
    r"tutti\s+convocati|fantacalcio\s+night|washington\s+spirit|kansas\s+city\s+current|warrington\s+wolves|wakefield\s+trinity|"
    r"zo\s+z[áa]znamu|z[áa]znam\w*|repr[íi]za|sest[řr]ih\w*|rediffusion|reprise|wiederholung|powt[óo]rka|herhaling\w*|ism[ée]tl[ée]s|tekrar\w*|reluare|repetici[óo]n|diferido|repeti[çc][ãa]o|επαν[άα]ληψη|μαγνητοσκ[όο]πηση)\b",
    re.I,
)
_NA_OR_ASIA_VENUE_IT_RE = re.compile(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|park\s+city|whistler|salt\s+lake|sun\s+valley|yanqing|pechino|beijing|zhangjiakou|chongli|harbin|shanghai|sapporo|pyeongchang)\b", re.I)
_MESI_IT_PAT = r"gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|giugno|giu|luglio|lug|agosto|ago|settembre|sett?|ottobre|ott|novembre|nov|dicembre|dic"
_ITALIAN_DATE_START_RE = re.compile(rf"^(?:(?:programma|palinsesto|orari|calendario|dirett[ae]|in\s+tv)\s*[:–—-]?\s*)?(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?(\d{{1,2}})[°º]?\s+({_MESI_IT_PAT})(?:\s+(202\d))?\b", re.I)
_ITALIAN_DATE_SLASH_RE = re.compile(r"(?:(?:lun|mar|mer|gio|ven|sab|dom)[a-z.]*\s+)?\b(\d{1,2})/(\d{1,2})(?:/(202\d|\d{2}))?\b", re.I)
_ITALIAN_DATE_ANY_RE = re.compile(rf"\b(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?(\d{{1,2}})[°º]?\s+({_MESI_IT_PAT})(?:\s+(202\d))?\b", re.I)


def _winter_it_live_ok(dt_ev, txt):
    return (dt_ev.hour >= 15 or dt_ev.hour <= 12) if _NA_OR_ASIA_VENUE_IT_RE.search((txt or "").lower()) else (9 <= dt_ev.hour <= 22)


def _clean_it_title_prefix(s):
    s = re.sub(r"^\s*[•·\-–—]+\s*", "", (s or "").strip())
    s = re.sub(r"^\s*(?:il\s+big\s+match|big\s+match|esclusiva:?|in\s+diretta:?|nba|nfl|nhl|maschile|femminile|live:?|sporza:?|rechtstreeks:?)\s+", "", s, flags=re.I)
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _parse_article_pub_date(raw_str, fallback_dt):
    s = (raw_str or "").strip()
    if not s:
        return fallback_dt
    for fn in (lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")), parsedate_to_datetime):
        try:
            dt = fn(s)
            return (dt.replace(tzinfo=ROME_TZ) if dt.tzinfo is None else dt.astimezone(ROME_TZ)).replace(hour=0, minute=0, second=0, microsecond=0)
        except Exception:
            pass
    return fallback_dt


def _has_explicit_italian_date(text):
    low = (text or "").lower()
    return bool(_ITALIAN_DATE_ANY_RE.search(low) or _ITALIAN_DATE_SLASH_RE.search(low))


def _build_dt_from_dm(g, mese, yr_raw, fallback_dt):
    if not (1 <= g <= 31 and 1 <= mese <= 12):
        return None
    anno = (2000 + int(yr_raw)) if (yr_raw and len(str(yr_raw)) == 2) else (int(yr_raw) if yr_raw else fallback_dt.year)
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
        if dt:
            return dt
    ms = _ITALIAN_DATE_SLASH_RE.search(low)
    if ms:
        dt = _build_dt_from_dm(int(ms.group(1)), int(ms.group(2)), ms.group(3), fallback_dt)
        if dt:
            return dt
    return fallback_dt


def _extract_inline_it_date(line, ref_dt):
    s = re.sub(r"\s+", " ", (line or "")).strip()
    low = s.lower()
    if not s or len(s) > 120 or re.search(r"\b(?:scors[oa]|passat[oa]|precedente|record|storia|vint[oa]|battut[oa]|dal\s+\d|fino\s+al\s+\d)\b", low):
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
            for sub in blk.get_text(" | " if blk.name == "tr" else " ").splitlines():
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
        (("nba", "wnba"), "NBA"), (("basket", "pallacanestro", "eurocup", "eurolega", "lba"), "Basket"),
        (("pallamano",), "Pallamano"), (("futsal", "calcio a 5"), "Futsal"),
        (("formula e", "formula 1"), "Formula 1"), (("motogp", "superbike", "moto2", "moto3"), "MotoGP"),
        (("wec", "le mans", "indycar", "formula 2", "rally", "dakar", "wrc"), "Motorsport"),
        (("rugby",), "Rugby"), (("tennistavolo", "table tennis", "ping pong", "wtt"), "Tennistavolo"),
        (("badminton", "bwf"), "Badminton"), (("tennis", "next gen"), "Tennis"),
        (("golf", "ryder cup", "pga tour", "dp world", "masters"), "Golf"),
        (("ciclocross", "cyclo-cross", "ciclismo", "veldrijden", "azencross", "loenhout", "gavere", "namur", "zolder", "diegem"), "Ciclismo"),
        (("cross", "atletica", "diamond league"), "Atletica"),
        (("salto con gli sci", "quattro trampolini", "four hills"), "Salto con gli Sci"),
        (("ski cross", "skicross", "freestyle", "moguls", "slopestyle", "halfpipe"), "Sci Freestyle"),
        (("snowboard",), "Snowboard"), (("sci alpino", "campiglio", "3tre", "gosau", "bormio", "stelvio"), "Sci Alpino"),
        (("biathlon", "sci di fondo", "combinata nordica", "tour de ski"), "Biathlon & Fondo"),
        (("slittino", "luge"), "Slittino"), (("bob", "skeleton"), "Bob & Skeleton"),
        (("short track", "speed skating", "pattinaggio"), "Pattinaggio"),
        (("snooker", "freccette", "darts"), "Snooker & Darts"), (("boxe", "pugilato"), "Boxe"),
        (("judo", "lotta", "ijf", "uww"), "Judo & Lotta"), (("cricket",), "Cricket"), (("nuoto", "tuffi"), "Nuoto"),
    ):
        if any(k in low for k in keys):
            return sp_name
    return "Formula 1" if re.search(r"\bf1\b", low) else ("UFC & MMA" if re.search(r"\b(?:ufc|mma)\b", low) else "")


def _it_paese_for_channel(ch_name):
    if ch_name == "San Marino RTV":
        return "San Marino"
    if ch_name == "DAZN App Gratis (IT)":
        return "DAZN Free Italia"
    if ch_name in ("LVF - Serie A (YouTube)", "Lega Volley Femminile (YouTube)"):
        return "Italia YouTube"
    if "(YouTube)" in ch_name:
        return "YouTube"
    if ch_name in ("ICC.tv", "Eurovision Sport", "FIFA+", "Fencing TV", "Destination Calcio TV", "Olympics.com", "UEFA.tv", "EHF TV", "TrillerTV", "Red Bull TV", "World Athletics+", "European Volleyball (YouTube)"):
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
        mp = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})[^.;,]*$", re.sub(r"\([^)]*fino\s+alle[^)]*\)", " ", prefix, flags=re.I))
        if mp and 0 <= int(mp.group(1)) <= 23 and 0 <= int(mp.group(2)) <= 59:
            return f"{int(mp.group(1)):02d}:{mp.group(2)}"
        return default_ora

    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low)
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
                seen_names.add("TV8")
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
            seen_names.add("TV8")

    channel_specs = [
        ("Corriere dello Sport", "https://www.corrieredellosport.it/", r"corriere\s+dello\s+sport", "free"),
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley(?:\s+femminile)?|lvf)|legavolleyfemminile", "free"),
        ("Skating ISU (YouTube)", "https://www.youtube.com/@SkatingISU", r"skating\s*isu|\bisu\b[^.;,]{0,20}\byoutube\b", "free"),
        ("ISSF (YouTube)", "https://www.youtube.com/@issfchannel", r"\bissf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("FIL Luge (YouTube)", "https://www.youtube.com/@FILuge", r"\bfil\s*luge\b", "free"),
        ("IBSF (YouTube)", "https://www.youtube.com/@IBSFsliding", r"\bibsf\b", "free"),
        ("FIS TV (YouTube)", "https://www.youtube.com/@skiandsnowboardworldcup", r"\bfis\s*tv\b", "free"),
        ("World Table Tennis (YouTube)", "https://www.youtube.com/@wttglobal", r"\bwtt\b[^.;,]{0,20}\byoutube\b", "free"),
        ("World Aquatics (YouTube)", "https://www.youtube.com/@WorldAquatics", r"world\s+aquatics[^.;,]{0,20}\byoutube\b", "free"),
        ("IJF Judo (YouTube)", "https://www.youtube.com/@judo", r"\bijf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("BWF TV (YouTube)", "https://www.youtube.com/@BWF", r"\bbwf\s*tv\b", "free"),
        ("Fencing TV", "https://fencingtv.com/", r"\bfencing\s*\.?\s*tv\b", "free"),
        ("EHF TV", "https://ehftv.com/", r"\behf\s*\.?\s*tv\b|\behftv\b", "free"),
        ("FEI TV", "https://www.clipmyhorse.tv/", r"\bfei\s*\.?\s*tv\b|\bclipmyhorse\b", "pay"),
        ("Olympics.com", "https://www.olympics.com/it/", r"\bolympics\.com\b|\bolympic\s*channel\b", "free"),
        ("UEFA.tv", "https://www.uefa.tv/", r"\buefa\s*\.?\s*tv\b", "free"),
        ("TrillerTV", "https://www.trillertv.com/", r"\btriller\s*tv\b|\btrillertv\b", "free"),
        ("Red Bull TV", "https://www.redbull.com/int-en/channels", r"\bred\s*bull\s*tv\b", "free"),
        ("World Athletics+", "https://worldathletics.org/watch", r"\bworld\s+athletics\s*\+", "free"),
        ("Destination Calcio TV", "https://tv.destinationcalcio.com/", r"\bdestination\s*calcio\b", "free"),
        ("ICC.tv", "https://www.icc-cricket.com/icc-tv", r"\bicc\s*\.?\s*tv\b", "free"),
        ("Como TV", "https://tv.comofootball.com/", r"\bcomo\s*tv\b", "pay"),
        ("LBA TV", "https://www.lbatv.com/", r"\blba\s*tv\b|\blbatv\b|\blega\s*basket\s*tv\b", "pay"),
        ("PallamanoTV", "https://www.federhandball.it/pallamanotv/", r"\bpallamano\s*tv\b|\bpallamanotv\b", "free"),
        ("Vivo Azzurro TV", "https://www.vivoazzurrotv.it/", r"\bvivo\s+azzurro\s*tv\b", "free"),
        ("FISG TV", "https://www.fisg.tv/", r"\bfisg\s*tv\b", "free"),
        ("San Marino RTV", "https://www.sanmarinortv.sm/programmi/web-tv", r"\bsan\s*marino\s*rtv\b|\bsmrtv\b", "free"),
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
        ("Mediaset Infinity", "https://mediasetinfinity.mediaset.it/diretta", r"\bmediaset\s+infinity\b", "free"),
        ("Eurovision Sport", "https://eurovisionsport.com/", r"\beurovision(?:\s*sport)?\b", "free"),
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
        ("Discovery+", "https://www.discoveryplus.com/it/sport", r"\bdiscovery\s*\+|\bdiscovery\s*plus\b", "pay"),
        ("Prime Video IT", "https://www.primevideo.com/", r"\bamazon\s+prime\b|\bprime\s+video\b", "pay"),
        ("Disney+ IT", "https://www.disneyplus.com/", r"\bdisney\s*\+|\bdisney\s+plus\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
        ("Apple TV", "https://tv.apple.com/", r"\bapple\s*tv\+?\b", "pay"),
        ("Netflix", "https://www.netflix.com/", r"\bnetflix\b", "pay"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*1\b|\bzona\s+dazn\b", "pay"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*2\b|\bzona\s+dazn\s*2\b", "pay"),
        ("DAZN 3 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*3\b|\bzona\s+dazn\s*3\b", "pay"),
    ]

    for ch_name, ch_link, ch_pat, ch_tipo in channel_specs:
        for m in re.finditer(ch_pat, low):
            if not _not_delayed(m):
                delays.append((sport_hint, default_ora))
                continue
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 45)]
            ora_ch = _extract_ch_time(prefix, suffix)
            tipo_eff = "free" if (ch_name == "LBA TV" and re.search(r"\b(?:free|gratis|in\s+chiaro)\b", f"{prefix} {suffix}")) else ch_tipo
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
            dirette.append(("Eurosport 1 IT", "https://www.discoveryplus.com/it/sport", default_ora, "pay"))
            seen_names.add("Eurosport 1 IT")

    m_now = re.search(r"\bNOW(?:\s*TV)?\b", raw_txt) or re.search(r"\bnow\s*tv\b|\bsu\s+now\b", low)
    if m_now and _not_delayed(m_now):
        dirette.append(("NOW", "https://www.nowtv.it/", default_ora, "pay"))

    m_dazn = re.search(r"\bdazn\b", low)
    if m_dazn and _not_delayed(m_dazn, 40, 40):
        ctx_d = f"{low[max(0, m_dazn.start() - 30):m_dazn.start()]} {low[m_dazn.end():min(len(low), m_dazn.end() + 30)]}"
        if re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|free|freemium|senza\s+abbonamento)\b", ctx_d):
            dirette.append(("DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", default_ora, "free"))
        elif not any(n in seen_names for n in ("DAZN 1 IT", "DAZN 2 IT", "DAZN 3 IT")):
            dirette.append(("DAZN IT", "https://www.dazn.com/it-IT/home", default_ora, "pay"))

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp and _not_delayed(m_rp):
        dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", default_ora, "free"))

    return dirette, delays


DN_COMP_RE = re.compile(
    r"^(Serie A Enilive|Serie A2 \(M\)|LVF A2|LVF A1|Liga Portugal|LaLiga|Serie A Unipol|Lega Basket Serie A|LBA Serie A|NFL|UFC|Campionato Italiano|Serie A|"
    r"PDC World Darts Championship|Serie A Women|Serie A Femminile|UEFA Women'?s Champions League|UWCL|"
    r"Rugby European Challenge Cup|European Rugby Champions Cup|Matchroom Boxing|Queensberry Boxing|Boxe|Coppa Italia Frecciarossa)\s+(.+)$",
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
            m_ln = re.match(r"^(\d{2}/\d{2}/\d{4}\s*[-–]\s*\d{2}:\d{2})\s+(.+)$", re.sub(r"\s+", " ", sub).strip())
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
        if _HARD_REPLAY_IT_RE.search(txt_all) or re.search(REPLAY_REGEX, txt_all.lower()):
            continue
        ch_name, paese_ev, tipo_ev = ("DAZN App Gratis (IT)", "DAZN Free Italia", "free") if is_free_feed else (
            ("DAZN 3 IT" if re.search(r"dazn\s*3|zona\s+dazn\s*3", txt_all.lower()) else ("DAZN 2 IT" if re.search(r"dazn\s*2|zona\s+dazn\s*2", txt_all.lower()) else ("DAZN 1 IT" if re.search(r"dazn\s*1|zona\s+dazn", txt_all.lower()) else "DAZN IT"))),
            "Italia", "pay"
        )
        if is_channel_blocked(ch_name, paese_ev):
            continue
        sport = classifica_sport(txt_all, txt_all, True, paese=paese_ev, cats_text="", canale=ch_name)
        if not sport or sport == "Match Sconosciuto":
            continue
        comp, ev_clean = arricchisci_epg(ev_raw, comp_raw, txt_all, comp_raw, sport, paese_ev, dt=dt_ev)
        ev_clean = _clean_it_title_prefix(ev_clean)
        if ev_clean:
            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": "https://www.dazn.com/it-IT/home", "tipo": tipo_ev, "_live": True, "_raw": txt_all, "_src": "digitalnews"})
    return out


def _register_extra_fixture(extra_fx, dt_ev, sport, comp, ev_desc, round_str="", venue="", raw_override=None):
    pair = extract_team_pair_py(ev_desc)
    if pair:
        parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(ev_desc) or ev_desc, maxsplit=1)
        if len(parts) == 2:
            extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set(pair), "nets": set(), "round": round_str, "venue": venue})
            return
    if sport in _WINTER_SPORTS_IT | {"Ciclismo", "Atletica", "Equitazione"}:
        if venue and sport in _WINTER_SPORTS_IT:
            v_norm = re.sub(r"\s*\([^)]*\)\s*", "", venue).strip().lower()
            if len(v_norm) >= 3:
                LAST_WINTER_VENUES_BY_DATE.setdefault(dt_ev.strftime("%Y-%m-%d"), set()).add(v_norm)
                if dt_ev.date() == NOW.date():
                    LAST_WINTER_VENUES.add(v_norm)
        extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": round_str, "raw": ev_desc if raw_override is None else raw_override, "venue": venue})


def _scarica_fisi_calendario():
    out, extra_fx, seen = [], [], set()
    LAST_WINTER_VENUES.clear()
    LAST_WINTER_VENUES_BY_DATE.clear()
    fisi_sector_map = {
        "sci alpino": "Sci Alpino", "sci di fondo": "Biathlon & Fondo", "biathlon": "Biathlon & Fondo",
        "salto con gli sci": "Salto con gli Sci", "salto": "Salto con gli Sci", "combinata nordica": "Biathlon & Fondo",
        "snowboard": "Snowboard", "freestyle": "Sci Freestyle", "slittino": "Slittino", "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton",
    }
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
                raw_ovr = f"{spec} {denom} {loc}".strip() if d_ini == d_fin else ""
                cur_d, end_d = max(d_ini, MIN_DT.date()), min(d_fin, MAX_DT.date())
                while cur_d <= end_d:
                    _register_extra_fixture(extra_fx, datetime(cur_d.year, cur_d.month, cur_d.day, 12, 0, tzinfo=ROME_TZ), sport_f, "Coppa del Mondo", f"{spec} {denom} {loc}".strip(), venue=loc, raw_override=raw_ovr)
                    cur_d += timedelta(days=1)
        except Exception as e:
            _log_src("FISI-DB", "parse", f"{type(e).__name__}: {e}")

    bodies, seen_fisi, sample_titles = [], set(), []
    for wp_q in (
        "https://www.fisi.org/wp-json/wp/v2/posts?search=programma&per_page=10&orderby=date&order=desc",
        "https://www.fisi.org/wp-json/wp/v2/posts?per_page=12&orderby=date&order=desc",
    ):
        rw = _safe_get(wp_q, src="FISI-WP", timeout=12)
        if rw is None or not rw.text.strip().startswith("["):
            continue
        try:
            for p in rw.json():
                pid = p.get("id") or (p.get("link") or "")
                t_p = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                pub_dt = _parse_article_pub_date(p.get("date") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                if (NOW.date() - pub_dt.date()).days > 5 or pid in seen_fisi:
                    continue
                if len(sample_titles) < 6 and t_p:
                    sample_titles.append(t_p[:70])
                body_p = p.get("content", {}).get("rendered", "")
                low_all = f"{t_p} {BeautifulSoup(body_p, 'html.parser').get_text(' ')[:2000]}".lower()
                if not re.search(r"\b(?:rai\s*sport|eurosport|discovery|dirett[ae]|palinsesto|in\s+tv|ore\s+\d{1,2}[.:]\d{2})\b", low_all):
                    continue
                seen_fisi.add(pid)
                bodies.append((t_p, body_p, pub_dt))
        except Exception as e:
            _log_src("FISI-WP", wp_q, f"{type(e).__name__}: {e}")

    for t_art, html_body, pub_dt in bodies[:5]:
        cur_date, cur_disc = pub_dt.date(), _hint_sport_from_title(t_art)
        for ln in _extract_html_lines(html_body):
            low = ln.lower()
            m_hd = re.match(r"^(PARA\s+[A-Z ]+|SCI\s+ALPINO|SCI\s+DI\s+FONDO|BIATHLON|SALTO(?:\s+CON\s+GLI\s+SCI)?|COMBINATA\s+NORDICA|SNOWBOARD|FREESTYLE|SLITTINO|BOB|SKELETON)\b", ln, re.I)
            if m_hd and len(ln) <= 45:
                cur_disc = m_hd.group(1).strip().title()
                continue
            if (cur_disc or "").lower().startswith("para "):
                continue
            d_inl = _extract_inline_it_date(ln, NOW)
            if d_inl is not None:
                cur_date = d_inl.date()
                if not re.search(r"\b\d{1,2}[.:]\d{2}\b", ln):
                    continue
            if _WINTER_TRAINING_IT_RE.search(low) or _HARD_REPLAY_IT_RE.search(low):
                continue
            times_found = re.findall(r"\b(\d{1,2})[.:](\d{2})\b", re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", "", low))
            if not times_found:
                continue
            full_ln = f"{cur_disc} {ln}".strip() if cur_disc and cur_disc.lower() not in low else ln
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
                        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": co, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": p_ev, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_fx_confirmed": True, "_raw": full_ln, "_src": "fisi"})
    if not out:
        _log_src("FISI-TV", "", f"0 articoli TV matchati (post visti: {len(bodies)}, esempi: {sample_titles[:3]})")
    print(f"✅ FISI Calendario (+FISI-DB): {len(out)} eventi TV, {len(extra_fx)} gare, {len(LAST_WINTER_VENUES)} sedi OGGI")
    return out, extra_fx


def _scarica_sportitalia_ufficiale():
    out, seen = [], set()
    urls = [("https://www.staseraintv.com/programmi_stasera_sportitalia.html", "Sportitalia", "https://www.sportitalia.it/")]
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
                if re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|liga\s+portugal)\b", low) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", low):
                    continue
                # FIX: rimosso il finto has_live su argentin/river/boca -> richiede SEMPRE tag LIVE reale!
                if not re.search(LIVE_WORDS_REGEX, low):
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
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": True, "_raw": tit, "_src": "sportitalia"})
        except Exception as e:
            _log_src(f"Sportitalia/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Sportitalia (StaseraInTV): {len(out)} eventi")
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
        r = _safe_get(f"https://www.raiplay.it/palinsesto/app/{slug}/{d_cur.strftime('%d-%m-%Y')}.json", src=f"RaiPlay/{ch_name}", timeout=10)
        if r is None or not r.text.strip().startswith("{"):
            return local
        try:
            data = r.json()
            for ev in (data.get("events") or (data.get("palinsesto") or [{}])[0].get("events") or []):
                tit = _clean_it_title_prefix(ev.get("name") or ev.get("title") or "")
                desc = (ev.get("description") or ev.get("webeditorial") or "").strip()
                mh = re.match(r"^(\d{1,2})[:.](\d{2})$", (ev.get("hour") or ev.get("time") or "").strip())
                if not tit or not mh:
                    continue
                hh, mm = int(mh.group(1)), int(mh.group(2))
                if not (8 <= hh <= 23):
                    continue
                full_t = f"{tit} {desc}".strip()
                if _HARD_REPLAY_IT_RE.search(full_t) or re.search(REPLAY_REGEX, tit.lower()):
                    continue
                if not re.search(LIVE_WORDS_REGEX, f"{tit} {desc[:180]}".lower()):
                    continue
                sport = classifica_sport(tit, full_t, sport_only, paese="Italia", canale=ch_name)
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                if sport in _WINTER_SPORTS_IT and not _winter_it_live_ok(dt_ev, full_t):
                    continue
                if MIN_DT <= dt_ev <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                    ev_clean = _clean_it_title_prefix(ev_clean)
                    if ev_clean and not (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                        local.append({"data": d_cur.strftime("%Y-%m-%d"), "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": True, "_raw": full_t, "_epg": True})
        except Exception as e:
            _log_src(f"RaiPlay/{ch_name}", "", f"parse {type(e).__name__}: {e}")
        return local

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done, _ = concurrent.futures.wait([ex.submit(fetch_rai_slot, off, sl, cn, cl, so) for off in range(DAYS_WINDOW) for sl, cn, cl, so in ch_specs], timeout=24)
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
    print(f"✅ RaiPlay Palinsesto JSON: {len(out)} eventi")
    return out


def _scarica_questaseratv_it():
    out, seen_all = [], set()
    sgtv_specs = {
        "rai sport": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", True, ["rai-sport", "raisport"]),
        "supertennis": ("SuperTennis", "https://www.supertennis.tv/", True, ["supertennis"]),
        "rai 1": ("Rai 1", "https://www.raiplay.it/dirette/rai1", False, ["rai-1", "rai1"]),
        "rai 2": ("Rai 2", "https://www.raiplay.it/dirette/rai2", False, ["rai-2", "rai2"]),
        "tv8": ("TV8", "https://tv8.it/streaming", False, ["tv8"]),
        "cielo": ("Cielo", "https://www.cielotv.it/streaming.html", False, ["cielo"]),
    }
    r_home = _safe_get("https://www.superguidatv.it/canali/", src="SuperGuidaTV-list", timeout=12) or _safe_get("https://www.superguidatv.it/", src="SuperGuidaTV-home", timeout=12)
    ch_urls = {}
    if r_home is not None:
        for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
            href = urljoin("https://www.superguidatv.it/", a["href"])
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
            if "/programmazione-" not in href.lower():
                continue
            for key, (_, _, _, slugs) in sgtv_specs.items():
                if txt.startswith(key) or any(f"programmazione-{sl}" in href.lower() for sl in slugs):
                    ch_urls.setdefault(key, [])
                    if href not in ch_urls[key]:
                        ch_urls[key].append(href)
                    break

    def fetch_sgtv(key, urls_list):
        ch_name, ch_link, sport_only, _ = sgtv_specs[key]
        local, seen_l = [], set()
        for url in urls_list[:2]:
            rp = _safe_get(url, src=f"SuperGuidaTV/{ch_name}", timeout=10)
            if rp is None:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(rp.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = (NOW + timedelta(days=1)).date() if "/domani" in url.lower() else NOW.date()
            prev_hh, rollover = None, 0
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{1,2})[:.](\d{2})\.?\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                body = _clean_it_title_prefix(mt.group(3) or (lines[i + 1] if i + 1 < len(lines) else ""))
                if not (0 <= hh <= 23 and 0 <= mm <= 59) or len(body) < 4:
                    continue
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                ev_date = cur_date + timedelta(days=rollover)
                if not (MIN_DT.date() <= ev_date <= MAX_DT.date()):
                    continue
                if _HARD_REPLAY_IT_RE.search(body) or re.search(REPLAY_REGEX, body.lower()) or not re.search(LIVE_WORDS_REGEX, body.lower()):
                    continue
                sport = classifica_sport(body, body, sport_only, paese="Italia", canale=ch_name)
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_ev = datetime(ev_date.year, ev_date.month, ev_date.day, hh, mm, tzinfo=ROME_TZ)
                comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Italia", dt=dt_ev)
                ev_clean = _clean_it_title_prefix(ev_clean)
                k = (ev_date.strftime("%Y-%m-%d"), f"{hh:02d}:{mm:02d}", ev_clean.lower())
                if ev_clean and k not in seen_l:
                    seen_l.add(k)
                    local.append({"data": ev_date.strftime("%Y-%m-%d"), "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": True, "_raw": body, "_epg": True})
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
    print(f"✅ SuperGuidaTV IT: {len(out)} eventi")
    return out


def _scarica_supertennis_palinsesto(real_fixtures=None):
    out, seen = [], set()
    r = _safe_get("https://www.staseraintv.com/programmi_stasera_supertennis.html", src="SuperTennis", timeout=10)
    if r is not None:
        for ln in _extract_html_lines(r.text):
            mt = re.match(r"^(\d{1,2})[:.](\d{2})\s*[-–—]?\s*(.+)$", ln)
            if not mt:
                continue
            hh, mm, body = int(mt.group(1)), int(mt.group(2)), _clean_it_title_prefix(mt.group(3))
            low = body.lower()
            if not body or _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low):
                continue
            if not re.search(LIVE_WORDS_REGEX, low) or classifica_sport(body, body, True, paese="Italia", canale="SuperTennis") != "Tennis":
                continue
            dt_ev = NOW.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if MIN_DT <= dt_ev <= MAX_DT:
                comp, ev_clean = arricchisci_epg(body, "", body, "", "Tennis", "Italia", dt=dt_ev)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                if ev_clean and k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Tennis", "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/", "tipo": "free", "_live": True, "_raw": body})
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
            if tit:
                items.append((cid, ch_names.get(cid, cid), dt_ev, tit, (pr.findtext("sub-title") or "").strip(), (pr.findtext("desc") or "").strip(), " ".join((c.text or "") for c in pr.findall("category"))))
    except Exception as e:
        _log_src("TvProfil-XML", "parse", f"{type(e).__name__}: {e}")
    _TVPROFIL_XML_CACHE["items"] = items
    if items:
        print(f"✅ TvProfil Live Sport XML: {len(items)} programmi letti")
    return items


def scarica_lba_tv_free(real_fixtures=None):
    out, extra_fx, seen = [], [], set()
    print("🏀 Controllo LBA TV & Cielo (legabasket.it)...")
    for hub in ("https://www.legabasket.it/calendario",):
        r = _safe_get(hub, src="LBA", timeout=10)
        if r is None:
            continue
        cur_date, cur_round = None, ""
        for ln in _extract_html_lines(r.text):
            low = ln.lower()
            if _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low):
                continue
            d_m = _extract_inline_it_date(ln, NOW)
            if d_m is not None and MIN_DT.date() <= d_m.date() <= MAX_DT.date():
                cur_date = d_m.date()
            m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,36}?)\s+[-–—]\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,36})", ln)
            m_hm = re.search(r"\b(\d{1,2})[.:](\d{2})\b", low)
            if not (cur_date and m_vs and m_hm):
                continue
            hh, mm = int(m_hm.group(1)), int(m_hm.group(2))
            if not (11 <= hh <= 23 and 0 <= mm <= 59):
                continue
            dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
            if not (MIN_DT <= dt_ev <= MAX_DT):
                continue
            t1, t2 = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
            k1, k2 = norm_team_py(t1), norm_team_py(t2)
            if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
                extra_fx.append({"dt": dt_ev, "sport": "Basket", "comp": "Serie A", "t1": t1, "t2": t2, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": cur_round})
                if "cielo" in low:
                    k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "Cielo", f"{t1} - {t2}".lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket", "competizione": "Serie A", "evento": f"{t1} - {t2}", "paese": "Italia", "canale": "Cielo", "link": "https://www.cielotv.it/streaming.html", "tipo": "free", "_live": True, "_fx_confirmed": True, "_raw": ln})
    if real_fixtures is not None and extra_fx:
        real_fixtures.extend(extra_fx)
    print(f"✅ LBA TV / Cielo IT: {len(out)} eventi")
    return out


def scarica_pallamanotv(real_fixtures=None):
    print("🤾 Controllo PallamanoTV (federhandball.it/pallamanotv/)...")
    out, r = [], _safe_get("https://www.federhandball.it/pallamanotv/", src="PallamanoTV", timeout=10)
    if r is None:
        print("✅ PallamanoTV: 0 eventi")
        return out
    seen = set()
    for ln in _extract_html_lines(r.text):
        for m in re.finditer(r"(\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))[^.\n]{0,45}?\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*[-–—]\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*(?:ore|h\.?)\s*(\d{1,2})[.:](\d{2})", ln, re.I):
            dt_ev = _parse_italian_article_date(m.group(1), NOW).replace(hour=int(m.group(4)), minute=int(m.group(5)), second=0, microsecond=0)
            if not (MIN_DT <= dt_ev <= MAX_DT):
                continue
            ev_tit = f"{traduci_squadra_it(m.group(2))} - {traduci_squadra_it(m.group(3))}"
            k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_tit.lower())
            if k not in seen:
                seen.add(k)
                out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Pallamano", "competizione": "Pallamano", "evento": ev_tit, "paese": "Italia", "canale": "PallamanoTV", "link": "https://www.federhandball.it/pallamanotv/", "tipo": "free", "_live": True, "_raw": ln})
    print(f"✅ PallamanoTV: {len(out)} eventi")
    return out


def scarica_eurovisionsport():
    print("🇪🇺 Controllo Eurovision Sport (dirette gratuite)...")
    print("✅ Eurovision Sport Free: 0 eventi")
    return []


def _parse_datasport_article(art_dt, lines, has_title_date=True):
    return [], [], []


def _scan_dazn_it_free_articles(real_fixtures):
    out, seen = [], set()
    fx_it = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("t1") and fx.get("t2")]
    if not fx_it:
        return out
    texts = []
    if os.path.exists("diritti_tv.json"):
        try:
            with open("diritti_tv.json", "r", encoding="utf-8") as f:
                for n in (json.load(f).get("notizie") or [])[:25]:
                    texts.append(f"{n.get('titolo', '')} {n.get('riassunto', '')}")
        except Exception:
            pass
    # FIX: sostituito calcioefinanza.it/feed/ (ConnectTimeout su GitHub Actions) con Google News RSS + Digital-News + Sport in TV!
    for rss_u in (
        "https://news.google.com/rss/search?q=" + quote_plus('site:calcioefinanza.it DAZN (gratis OR chiaro OR free) when:4d') + "&hl=it&gl=IT&ceid=IT:it",
        "https://www.digital-news.it/rss/",
        "https://www.sportintv.eu/feed/",
    ):
        r = _safe_get(rss_u, src="DAZN-Free-RSS", timeout=9, impersonate=False)
        if r is not None and "<item>" in r.text:
            try:
                for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                    texts.append(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}")
            except Exception as e:
                _log_src("DAZN-Free-RSS", rss_u, f"parse {type(e).__name__}: {e}")
    for txt in texts:
        for chunk in re.split(r"[\n.!]+", BeautifulSoup(txt, "html.parser").get_text(" ")):
            low = re.sub(r"\s+", " ", chunk).strip().lower()
            if "dazn" not in low or not re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|free)\b", low):
                continue
            t_norm = norm_team_py(low)
            for fx in fx_it:
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if len(k1) >= 4 and len(k2) >= 4 and k1 in t_norm and k2 in t_norm:
                    ev_tit = f"{fx['t1']} - {fx['t2']}"
                    k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": fx.get("comp") or fx["sport"], "evento": ev_tit, "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home", "tipo": "free", "_live": True, "_fx_confirmed": True, "_raw": chunk[:200], "_src": "dazn_free_news"})
    return out


def scarica_federugby_serie_a_elite():
    print("🏉 Controllo Federugby (Soladria Serie A Élite Maschile)...")
    r = _safe_get("https://www.federugby.it/feed/", src="Federugby-RSS", timeout=6, impersonate=True)
    if r is None:
        print("✅ Federugby Serie A Élite Maschile: 0 eventi")
        return [], []
    print("✅ Federugby Serie A Élite Maschile: 0 eventi")
    return [], []


def scarica_guide_italiane(real_fixtures=None):
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + FISI + Sportitalia + LBA + RaiPlay + SuperGuidaTV + DigitalNews)...")
    CH_HINT_RE = r"(?:diretta|differita|streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|la\s*7|supertennis|sportitalia|eurosport|discovery|prime|disney|hbo|apple\s*tv|netflix|corriere\s+dello\s+sport|eurovision|fifa|icc|fisg|como\s*tv|lba\s*tv|pallamanotv|the\s+rugby\s+channel|ehf\s*tv|fei\s*tv)"
    OA_SKIP_TIT_RE = re.compile(r"\b(?:quando\s+ricomincia|dopo\s+le\s+feste|calendario\s+completo|risultati|classifica|cronaca|pagelle|voti|trionfa|vince\b|battut[oa]|sconfitt[oa]|buon\s+natale)\b", re.I)
    _STRIP_LEAD_DATE_RE = re.compile(rf"^(?:(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)[.,]?\s+)?(?:\d{{1,2}}[°º]?\s+(?:{_MESI_IT_PAT})(?:\s+202\d)?|\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?)\s*[-–—:,]?\s*", re.I)

    def parse_article_lines(art_dt, lines, sport_hint="", track_date=False, has_title_date=False):
        added_count, cur_sport, saw_daytime = 0, sport_hint, False
        cur_dt, saw_inline_date = art_dt, has_title_date
        for line in lines:
            line_work = line
            d_inl = _extract_inline_it_date(line, art_dt)
            if d_inl is not None:
                cur_dt, saw_inline_date, saw_daytime = d_inl, True, False
                line_work = _STRIP_LEAD_DATE_RE.sub("", line_work).strip()
                if not line_work or not re.search(r"\b\d{1,2}[.:]\d{2}\b", line_work):
                    continue
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+|circa\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?(?:\s+circa)?\s*[,:\-–—]?\s+(.+)$", line_work, re.I)
            if not m_time:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line_work):
                    cur_sport = line_work.rstrip(".")
                continue
            if not saw_inline_date:
                continue
            hh, mm = int(m_time.group(1)), int(m_time.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if hh >= 12:
                saw_daytime = True
            rest = m_time.group(3).strip()
            m_par = re.search(rf"\s*\(([^)]*{CH_HINT_RE}[^)]*)\)\s*\.?$", rest, re.I)
            if m_par:
                ev_desc, canali_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
            else:
                m_last = re.search(rf"\s+[–—-]\s+([^–—-]*{CH_HINT_RE}[^–—-]*)$", rest, re.I)
                if not m_last:
                    continue
                ev_desc, canali_txt = rest[:m_last.start()].strip(), m_last.group(1).strip()
            ev_desc = _clean_it_title_prefix(ev_desc)
            if not ev_desc or _HARD_REPLAY_IT_RE.search(ev_desc) or (re.search(r"\b(?:differita|replica)\b", canali_txt.lower()) and "diretta" not in canali_txt.lower()):
                continue
            ev_dt_eff = (cur_dt + timedelta(days=1) if (hh < 6 and saw_daytime) else cur_dt).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if not (MIN_DT <= ev_dt_eff <= MAX_DT):
                continue
            ev_full = ev_desc if classifica_sport(ev_desc, ev_desc, False, paese="Italia") else f"{cur_sport} {ev_desc}".strip()
            sport = classifica_sport(ev_full, ev_full, False, paese="Italia")
            if not sport or sport == "Match Sconosciuto" or (sport in _WINTER_SPORTS_IT and _WINTER_TRAINING_IT_RE.search(f"{ev_full} {line_work}")):
                continue
            dirette, delays = _extract_it_channels_and_delays(canali_txt, f"{hh:02d}:{mm:02d}", sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower():
                    tv8_differite.append((ev_dt_eff.strftime("%Y-%m-%d"), sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia", dt=ev_dt_eff)
            ev_clean = _clean_it_title_prefix(ev_clean)
            if not ev_clean or (sport in _WINTER_SPORTS_IT and _WINTER_PLACEHOLDER_IT_RE.match(ev_clean.strip())):
                continue
            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                if ch_name == "TV8":
                    tv8_dirette.append((ev_dt_eff.strftime("%Y-%m-%d"), sport, ora_ch))
                paese_ev = _it_paese_for_channel(ch_name)
                if not is_channel_blocked(ch_name, paese_ev):
                    eventi.append({"data": ev_dt_eff.strftime("%Y-%m-%d"), "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_full, "_src": "oasport"})
                    added_count += 1
        if track_date and has_title_date and added_count >= 5:
            it_dates.add(art_dt.strftime("%Y-%m-%d"))
        return added_count

    OA_TIT_RE = r"sport in tv|sport invernali|oggi|domani|dove vedere|orari|programma|ciclocross|sci|slalom|salto|biathlon|volley|basket|rugby|cricket|hockey|supercoppa"
    seen_oa_urls, oa_count = set(), 0
    for rss_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/", "https://www.oasport.it/feed/"):
        r_rss = _safe_get(rss_url, src="OASport-RSS", timeout=12)
        if r_rss is None or "<item>" not in r_rss.text:
            continue
        try:
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:20]:
                link_it = (it.findtext("link") or "").strip().split("#")[0]
                tit = html_lib.unescape(it.findtext("title") or "")
                if not link_it or link_it in seen_oa_urls or not re.search(OA_TIT_RE, tit.lower()) or OA_SKIP_TIT_RE.search(tit.lower()):
                    continue
                pub_dt = _parse_article_pub_date(it.findtext("pubDate") or "", NOW.replace(hour=0, minute=0, second=0, microsecond=0))
                has_t_date = _has_explicit_italian_date(tit)
                art_dt = _parse_italian_article_date(tit, pub_dt)
                if (NOW.date() - pub_dt.date()).days > 2 and not has_t_date:
                    continue
                body = it.findtext("c:encoded", namespaces=ns) or ""
                if len(body) < 350:
                    rp_oa = _safe_get(link_it, src="OASport-art", timeout=10)
                    body = rp_oa.text if rp_oa is not None else body
                if len(body) >= 180:
                    cnt = parse_article_lines(art_dt, _extract_html_lines(body), sport_hint=_hint_sport_from_title(tit), track_date=("sport in tv" in tit.lower()), has_title_date=has_t_date)
                    if cnt > 0:
                        seen_oa_urls.add(link_it)
                        oa_count += cnt
        except Exception as e:
            _log_src("OASport-RSS", rss_url, f"parse {type(e).__name__}: {e}")
    print(f"✅ OA Sport IT: {oa_count} eventi")

    fisi_evs, fisi_fx = _scarica_fisi_calendario()
    si_evs = _scarica_sportitalia_ufficiale()
    eventi.extend(fisi_evs + si_evs)
    if real_fixtures is not None:
        real_fixtures.extend(fisi_fx)

    dn_before = len(eventi)
    r_dn = _safe_get("https://www.digital-news.it/news/dazn", src="DigitalNews-DAZN", timeout=10)
    if r_dn is not None:
        dn_gratis, dn_other, seen_dn = [], [], set()
        for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
            h, txt_a = urljoin("https://www.digital-news.it/", a["href"]), (a.get_text(" ", strip=True) or "").lower()
            if h in seen_dn or "/news/" not in h.lower():
                continue
            seen_dn.add(h)
            if re.search(r"gratis|free|senza abbonamento|in chiaro", f"{txt_a} {h.lower()}"):
                dn_gratis.append(h)
            elif any(k in txt_a for k in ("palinsest", "programmazione", "dazn", "basket", "volley")):
                dn_other.append(h)
        for u_dn, is_free_dn in [(u, True) for u in dn_gratis[:4]] + [(u, False) for u in dn_other[:4]]:
            rp = _safe_get(u_dn, src="DigitalNews-art", timeout=9)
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

    LAST_IT_STATS.clear()
    LAST_IT_STATS.update({"oa_sport": oa_count, "fisi": len(fisi_evs), "sportitalia": len(si_evs), "digital_news_dazn": len(eventi) - dn_before, "lba_cielo": len(lba_evs), "raiplay_html": len(rp_json_evs), "questaseratv": len(qstv_evs)})
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    r_dir = _safe_get("https://www.raiplay.it/dirette.json", src="RaiPlay-dirette", timeout=10)
    out = []
    if r_dir is not None and r_dir.text.strip().startswith("{"):
        try:
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport|rai\s*sport|rai\s*[12]\b", ch_name, re.I):
                    continue
                cur = item.get("currentItem") or {}
                tit = _clean_it_title_prefix(cur.get("name") or cur.get("title") or "")
                desc = (cur.get("description") or "").strip()
                if tit and re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower()) and not _HARD_REPLAY_IT_RE.search(f"{tit} {desc}"):
                    sport = classifica_sport(tit, f"{tit} {desc}", "sport" in ch_name.lower(), paese="Italia", canale=ch_name)
                    if sport and sport != "Match Sconosciuto":
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=NOW)
                        out.append({"data": NOW.strftime("%Y-%m-%d"), "ora": NOW.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": "https://www.raiplay.it/dirette", "tipo": "free", "_live": True, "_raw": tit})
        except Exception:
            pass
    print(f"✅ RaiPlay dirette.json: {len(out)} eventi")
    return out


def scarica_digisport_ro_online():
    risultati, seen = [], set()
    r = _safe_get("https://www.digisport.ro/program-tv/exclusiv-online", src="DigiSportRO", timeout=10)
    if r is not None:
        now_ro = NOW.astimezone(BUCHAREST_TZ).date()
        for ln in _extract_html_lines(r.text):
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", ln)
            if not mt:
                continue
            titolo = _clean_it_title_prefix(re.sub(r"\b\d{1,2}:\d{2}\b", "", ln).strip(" -–—•|"))
            if len(titolo) < 5 or _HARD_REPLAY_IT_RE.search(titolo):
                continue
            sport = classifica_sport(titolo, titolo, True, paese="Romania", canale="Digi Sport Online")
            if sport and sport != "Match Sconosciuto":
                dt_it = datetime(now_ro.year, now_ro.month, now_ro.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Romania", "Digi Sport Online", "https://www.digisport.ro/live", "free", titolo)
    print(f"✅ Digi Sport RO Ufficiale: {len(risultati)} eventi")
    return risultati


def _emit_ev(risultati, seen, dt_ev, sport, comp, ev_tit, paese, canale, link, tipo="free", raw="", live=True, extra=None):
    ev_tit = _clean_it_title_prefix(ev_tit)
    if not ev_tit or len(ev_tit) < 4:
        return
    if _HARD_REPLAY_IT_RE.search(f"{comp} {ev_tit} {raw}") or BANNED_EVENT_RE.search(f"{comp} {ev_tit} {raw}"):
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
    r = _safe_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", src="RSI-API", headers={"Accept": "application/json"}, timeout=12)
    if r is not None and r.text.strip().startswith("{"):
        for it in r.json().get("mediaList", []):
            title, raw_dt = _norm_apos(it.get("title") or "").strip(), it.get("validFrom") or it.get("startDate") or ""
            if not title or not raw_dt:
                continue
            ch_meta = json.dumps(it.get("channel") or "", ensure_ascii=False).lower()
            if re.search(r"\bla\s*1\b", ch_meta):
                continue
            ch_name = "RSI La 2" if re.search(r"\bla\s*2\b", ch_meta) else "RSI Play"
            try:
                dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception:
                continue
            sport = classifica_sport(title, title, True, paese="Svizzera", canale=ch_name)
            if sport and sport != "Match Sconosciuto":
                comp, ev_clean = arricchisci_epg(title, "", "", "", sport, "Svizzera", dt=dt)
                _emit_ev(risultati, seen, dt, sport, comp, ev_clean, "Svizzera", ch_name, "https://www.rsi.ch/play/tv", "free", title)
    print(f"✅ Svizzera RSI (RSI La 2 / RSI Play): {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    print("✅ RTP Play: 0 eventi")
    return []


def scarica_destination_calcio(real_fixtures=None):
    print("✅ Destination Calcio TV (Serie BKT): 0 eventi")
    return []


def scarica_rtve_play(real_fixtures=None):
    risultati, seen = [], set()
    print("🇪🇸 Controllo Spagna TV (SincroGuia / RTVE: solo LIVE/DIRECTO)...")
    for sg_url in ("https://sincroguia-tv.expansion.com/programacion-tv/deportes/", "https://www.sincroguia.tv/"):
        r_sg = _safe_get(sg_url, src="ES-SincroGuia", timeout=10)
        if r_sg is None:
            continue
        lines = _extract_html_lines(r_sg.text)
        print(f"ℹ️ [ES-SincroGuia] {len(r_sg.text)} byte, {len(lines)} righe ({sg_url})")
        for ln in lines:
            low = ln.lower()
            if _HARD_REPLAY_IT_RE.search(low) or re.search(REPLAY_REGEX, low) or not re.search(LIVE_WORDS_REGEX, low):
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\b", ln)
            if not mt:
                continue
            ch_n, ch_lk, ch_tp = (
                ("Teledeporte", "https://www.rtve.es/play/videos/directo/teledeporte/", "free") if "teledeporte" in low
                else (("Eurosport 1 ES", "https://www.eurosport.es/", "pay") if "eurosport 1" in low
                      else (("Eurosport 2 ES", "https://www.eurosport.es/", "pay") if "eurosport 2" in low
                            else (("DAZN 1 ES", "https://www.dazn.com/es-ES/home", "pay") if "dazn 1" in low
                                  else (None, None, None))))
            )
            if not ch_n:
                continue
            sport = classifica_sport(ln, ln, True, paese="Spagna", canale=ch_n)
            if sport and sport != "Match Sconosciuto":
                dt_ev = NOW.replace(hour=int(mt.group(1)), minute=int(mt.group(2)), second=0, microsecond=0)
                comp, ev_clean = arricchisci_epg(ln, "", ln, "", sport, "Spagna", dt=dt_ev)
                _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Spagna", ch_n, ch_lk, ch_tp, ln, True)
    print(f"✅ Spagna TV (SincroGuia): {len(risultati)} eventi")
    return risultati


def _map_francia_ch(raw_ch):
    low = (raw_ch or "").lower().strip()
    if re.search(r"eurosport\s*1", low):
        return "Eurosport 1 FR", "https://www.eurosport.fr/", "pay"
    if re.search(r"eurosport\s*2", low):
        return "Eurosport 2 FR", "https://www.eurosport.fr/", "pay"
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
        (r"dazn\s*1(?:\s*fr)?\b", "DAZN 1 FR", "https://www.dazn.com/fr-FR/home", "pay"),
        (r"l['’]?[ée]quipe", "L'Équipe", "https://www.lequipe.fr/tv/", "free"),
    ):
        if re.search(pat, low):
            return cn, lk, tp
    return None, None, None


def scarica_francia_tv():
    risultati, seen = [], set()
    print("🇫🇷 Controllo Francia Sport TV (beIN Sports + Canal+ + Eurosport FR)...")
    for url in ("https://www.programme-tv.net/programme/sport/", "https://www.tv-programme.com/programme-tv-sport/", "https://www.tvsports.fr/"):
        r = _safe_get(url, src="FR-TV", timeout=10)
        if r is None:
            continue
        lines = _extract_html_lines(r.text)
        print(f"ℹ️ [FR-TV] {len(r.text)} byte, {len(lines)} righe ({url})")
        cur_ch = (None, None, None)
        for ln in lines:
            if len(ln) < 35:
                mc, ml, mtp = _map_francia_ch(ln)
                if mc:
                    cur_ch = (mc, ml, mtp)
                    continue
            mt = re.search(r"\b(\d{1,2})[h:](\d{2})\b", ln)
            if not mt:
                continue
            low = ln.lower()
            if _HARD_REPLAY_IT_RE.search(low) or "rediffusion" in low or not re.search(r"\b(?:direct|en\s+direct|live)\b", low):
                continue
            ch_n, ch_lk, ch_tp = cur_ch if cur_ch[0] else _map_francia_ch(ln)
            if not ch_n:
                continue
            sport = classifica_sport(ln, ln, True, paese="Francia", canale=ch_n)
            if sport and sport != "Match Sconosciuto":
                dt_ev = NOW.replace(hour=int(mt.group(1)), minute=int(mt.group(2)), second=0, microsecond=0)
                comp, ev_clean = arricchisci_epg(ln, "", ln, "", sport, "Francia", dt=dt_ev)
                _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Francia", ch_n, ch_lk, ch_tp, ln, True)
    print(f"✅ Francia Sport TV (beIN + Canal+ + Eurosport FR): {len(risultati)} eventi")
    return risultati


def scarica_turchia_tv(real_fixtures=None):
    print("✅ Turchia Free: 0 eventi")
    return []


def scarica_ct_sport_cz():
    """FIX: cicla TUTTI e 3 i giorni (DD.MM.YYYY) così trova i Mondiali U20 Hockey del 26/12+ su ČT sport / iVysílání!"""
    risultati, seen = [], set()
    print("🇨🇿 Controllo ČT sport & ČT sport Plus / iVysílání (3 giorni)...")
    urls = [
        (f"https://www.ceskatelevize.cz/tv-program/{(NOW + timedelta(days=d)).strftime('%d.%m.%Y')}/", (NOW + timedelta(days=d)).date(), "ČT sport", "https://sport.ceskatelevize.cz/")
        for d in range(DAYS_WINDOW)
    ] + [
        ("https://www.ceskatelevize.cz/sport/zive-vysilani/", NOW.date(), "ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/"),
        ("https://www.ceskatelevize.cz/ivysilani/zive/", NOW.date(), "ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/"),
    ]
    for u_cz, d_cz, default_ch, default_lk in urls:
        r = _safe_get(u_cz, src="CTSport", timeout=10)
        if r is None:
            continue
        lines = _extract_html_lines(r.text)
        print(f"ℹ️ [CTSport] {d_cz} {len(r.text)} byte, {len(lines)} righe ({u_cz})")
        for ln in lines:
            mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
            if not mt:
                continue
            hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            low_b = body.lower()
            if _HARD_REPLAY_IT_RE.search(low_b) or re.search(REPLAY_REGEX, low_b):
                continue
            is_u20 = bool(re.search(HOCKEY_U20_ALLOW_RE, low_b))
            has_lv = bool(re.search(LIVE_WORDS_REGEX, low_b)) or is_u20
            if not has_lv:
                continue
            is_plus = ("plus" in low_b or "ivys" in low_b or "zive" in u_cz)
            ch_cz = "ČT sport Plus" if is_plus else default_ch
            lk_cz = "https://www.ceskatelevize.cz/ivysilani/" if is_plus else default_lk
            dt_it = datetime(d_cz.year, d_cz.month, d_cz.day, hh, mm, tzinfo=PRAGUE_TZ).astimezone(ROME_TZ)
            sport = "Hockey su ghiaccio" if is_u20 else classifica_sport(body, body, True, paese="Rep. Ceca", canale=ch_cz)
            if sport and sport != "Match Sconosciuto":
                comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Rep. Ceca", dt=dt_it)
                if is_u20:
                    comp = "Mondiali Hockey U20"
                _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Rep. Ceca", ch_cz, lk_cz, "free", body, has_lv)
    print(f"✅ ČT sport / iVysílání CZ: {len(risultati)} eventi")
    return risultati


def scarica_orf_sport_at():
    return []


def scarica_ertflix_gr():
    print("✅ ERTFlix / ERT Grecia: 0 eventi")
    return []


def scarica_suspilne_sport_ua():
    return []


def _parse_uk_channels(txt, comp_hint=""):
    low, found, seen = (txt or "").lower(), [], set()
    specs = [
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*(?:one|1)"),
        ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*(?:two|2)"),
        ("S4C", "https://www.s4c.cymru/clic/", "free", r"\bs4c\b"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"),
        ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"),
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"),
        ("Sky Sports Mix", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*mix"),
        ("Sky Sports+", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*(?:\+|plus)"),
        *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"),
        ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
    ]
    for name, link, tipo, pat in specs:
        if re.search(pat, low) and name not in seen and not is_channel_blocked(name, "Inghilterra"):
            seen.add(name)
            found.append((name, link, tipo))
    return found


def scarica_uk_live_sources():
    eventi, extra_fx = [], []
    print("🇬🇧 Controllo fonti UK (Live-FootballOnTV)...")
    r = _safe_get("https://www.live-footballontv.com/", src="UK-LFOTV", timeout=14)
    if r is not None:
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
        print(f"ℹ️ [UK-LFOTV] {len(r.text)} byte, {len(lines)} righe")
        cur_date = NOW.astimezone(LONDON_TZ).date()
        for i, ln in enumerate(lines):
            md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
            if md:
                cur_date = datetime(int(md.group(3)), MESI_EN[md.group(2)], int(md.group(1))).date()
                continue
            mt = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I)
            if not mt:
                continue
            dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
            if not (MIN_DT <= dt_r <= MAX_DT):
                continue
            t1, t2 = mt.group(3).strip(), mt.group(4).strip()
            ch_text = " ".join(lines[i + 1:min(len(lines), i + 5)])
            if classifica_sport(f"football {t1} vs {t2}", f"football {t1} vs {t2} {ch_text}", True, paese="Inghilterra") != "Calcio":
                continue
            comp, ev_clean = arricchisci_epg(f"{t1} - {t2}", ch_text[:80], "", "", "Calcio", "Inghilterra", dt=dt_r)
            for cname, clink, ctipo in _parse_uk_channels(ch_text, comp):
                eventi.append({"data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": "Inghilterra", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{t1} - {t2}"})
    print(f"✅ UK Live Sources: {len(eventi)} eventi")
    return eventi, extra_fx


def _map_albania_channel(raw_ch):
    low = (raw_ch or "").lower().strip()
    m_art = re.search(r"\b(?:art\s*sport|artsport|artmotion\s*sport)\s*([1-6])\b|\bsport\s*([1-6])\s*ks\b", low)
    if m_art:
        return f"Art Sport {m_art.group(1) or m_art.group(2)}", "https://artmotion.net/", "pay"
    m_ss = re.search(r"\bsuper\s*sport\s*([1-7])\b", low)
    if m_ss:
        return f"SuperSport {m_ss.group(1)}", "https://www.digitalb.al/", "pay"
    m_tr = re.search(r"\btring\s*sport\s*([1-7])\b", low)
    if m_tr:
        return f"Tring Sport {m_tr.group(1)}", "https://tring.al/", "pay"
    if "rtsh sport" in low:
        return "RTSH Sport", "https://tvsh.rtsh.al/", "free"
    if "tv klan" in low:
        return "TV Klan", "https://tvklan.al/", "free"
    return None, None, None


def scarica_albania_sport():
    risultati, seen_al, unmatched = [], set(), []
    for _, dn_joined, dt_ev, tit, sub, desc, cats in _load_tvprofil_live_xml():
        ch_name = ch_link = ch_tipo = None
        for part_dn in dn_joined.split("|"):
            cn, cl, ct = _map_albania_channel(part_dn)
            if cn:
                ch_name, ch_link, ch_tipo = cn, cl, ct
                break
        if not ch_name:
            if len(unmatched) < 5:
                unmatched.append(dn_joined[:40])
            continue
        full_t = f"{tit} {sub} {cats}".strip()
        is_lv = bool(re.search(LIVE_WORDS_REGEX, f"{tit} {sub} {desc[:160]}".lower()))
        sport = classifica_sport(f"{tit} {sub}", f"{full_t} {desc}", True, paese="Albania", cats_text=cats, canale=ch_name)
        if sport and sport != "Match Sconosciuto":
            comp, ev_clean = arricchisci_epg(tit, sub, desc, cats, sport, "Albania", dt=dt_ev)
            _emit_ev(risultati, seen_al, dt_ev, sport, comp, ev_clean, "Albania", ch_name, ch_link, ch_tipo or "pay", full_t, is_lv)
    if not risultati and unmatched:
        print(f"ℹ️ [AL-TvProfil] canali non mappati (esempi): {unmatched}")
    print(f"✅ Albania Live (TvProfil XML): {len(risultati)} eventi")
    return risultati


def _map_arena_ch(raw_ch, suffix="RS"):
    low = re.sub(r"[-_]+", " ", (raw_ch or "").lower()).strip()
    if "fight" in low:
        return ""
    m_p = re.search(r"arena\s*(?:sport\s*)?(?:premium\s*([1-5])|([1-5])\s*premium)\b", low)
    if m_p:
        p_num = int(m_p.group(1) or m_p.group(2))
        return "" if (suffix == "BA" and p_num > 3) else f"Arena Premium {p_num} {suffix}"
    m_a = re.search(r"arena\s*sport\s*(10|[1-9])\b", low)
    if m_a:
        num = int(m_a.group(1))
        max_ch = 10 if suffix == "RS" else (8 if suffix == "HR" else 6)
        if 1 <= num <= max_ch:
            return f"Arena Sport {num} {suffix}"
    if suffix == "RS":
        if "tenis" in low or "tennis" in low:
            return "Arena Tenis RS"
        if "adrenalin" in low:
            return "Arena Adrenalin RS"
    return ""


def _map_sk_hr_ch(raw_ch):
    m_sk = re.search(r"(?:sport\s*klub|\bsk)\s*([1-6])\b", re.sub(r"[-_]+", " ", (raw_ch or "").lower()))
    return f"SportKlub {m_sk.group(1)} HR" if m_sk else ""


def scarica_arena_sport_ufficiale():
    risultati, seen = [], set()
    print("🇷🇸🇭🇷 Controllo Arena Sport RS(1-10)/HR(1-8)/BA(1-6) & SportKlub HR(1-6)...")

    def _emit_arena(dt_ev, paese, ch_name, link, title, comp_hint="", is_live=False):
        if not ch_name or is_channel_blocked(ch_name, paese) or not (MIN_DT <= dt_ev <= MAX_DT):
            return
        full_t = f"{comp_hint} {title}".strip()
        if _HARD_REPLAY_IT_RE.search(full_t) or re.search(REPLAY_REGEX, full_t.lower()):
            return
        sport = classifica_sport(title, full_t, True, paese=paese, cats_text="", canale=ch_name)
        if sport and sport != "Match Sconosciuto":
            comp, ev_clean = arricchisci_epg(title, comp_hint, full_t, comp_hint, sport, paese, dt=dt_ev)
            _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, paese, ch_name, link, "pay", full_t, is_live)

    for cid, dn_joined, dt_ev, tit, sub, desc, cats in _load_tvprofil_live_xml():
        low_id = f"{cid} {dn_joined}".lower()
        is_lv = bool(re.search(LIVE_WORDS_REGEX, f"{tit} {sub} {desc[:160]}".lower()))
        if "sportklub" in low_id or "sport klub" in low_id:
            sk_ch = next((_map_sk_hr_ch(p) for p in dn_joined.split("|") if _map_sk_hr_ch(p)), "")
            if sk_ch:
                _emit_arena(dt_ev, "Croazia", sk_ch, "https://sportklub.n1info.hr/", tit, sub or cats, is_lv)
            continue
        if "arena" not in low_id:
            continue
        suffix, paese_a, lk_a = ("HR", "Croazia", "https://www.tvarenasport.hr/") if re.search(r"\bhr\b|hrvatska", low_id) else (("BA", "Bosnia", "https://www.tvarenasport.ba/") if re.search(r"\b(?:ba|bih)\b|bosna", low_id) else ("RS", "Serbia", "https://www.tvarenasport.com/"))
        ch_found = next((_map_arena_ch(p, suffix) for p in dn_joined.split("|") if _map_arena_ch(p, suffix)), "")
        if ch_found:
            _emit_arena(dt_ev, paese_a, ch_found, lk_a, tit, sub or cats, is_lv)
    print(f"✅ Arena Sport & SportKlub HR Ufficiale: {len(risultati)} eventi")
    return risultati


def scarica_ehf_handball_calendar(start_ref):
    print("✅ EHF/IHF Handball Calendar: 0 partite")
    return []


def scarica_epcr_rugby_calendar(start_ref):
    out, seen_r = [], set()
    for url, comp_lbl, tz_src in (
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup", LONDON_TZ),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup", LONDON_TZ),
    ):
        r = _safe_get(url, src="EPCR-Rugby", headers={"Accept-Language": "en-GB,en;q=0.9"}, timeout=10)
        if r is None:
            continue
        lines, cur_d = _extract_html_lines(r.text), None
        for i, ln in enumerate(lines):
            md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
            if md and len(ln) < 42:
                m_num = MESI_EN[md.group(2)]
                cur_d = datetime(int(md.group(3)) if md.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)), m_num, int(md.group(1))).date()
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
            if cur_d and mt and 1 <= i and i + 1 < len(lines):
                t1, t2 = lines[i - 1], (lines[i + 2] if re.match(r"^(?:vs\.?|-)$", lines[i + 1], re.I) and i + 2 < len(lines) else lines[i + 1])
                if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|bbc", f"{t1} {t2}".lower()):
                    dt_it = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=tz_src).astimezone(ROME_TZ)
                    k1, k2 = norm_team_py(t1), norm_team_py(t2)
                    uk = (dt_it.strftime("%Y-%m-%d"), comp_lbl, tuple(sorted((k1, k2))))
                    if start_ref <= dt_it <= MAX_DT and len(k1) >= 2 and len(k2) >= 2 and uk not in seen_r:
                        seen_r.add(uk)
                        out.append({"dt": dt_it, "sport": "Rugby", "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
    return out


def scarica_dazn_free_multi(real_fixtures=None):
    risultati, seen = [], set()
    print("⚡ Controllo DAZN Free & Regole DAZN Multi-Paese...")
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    for fx in all_fx:
        sp, comp, dt_fx = fx.get("sport"), fx.get("comp") or "", fx["dt"]
        ev_tit = f"{fx['t1']} - {fx['t2']}" if fx.get("t1") and fx.get("t2") else ""
        if not ev_tit:
            continue
        if sp == "Basket" and comp == "Liga Endesa":
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "free", extra={"_fx_confirmed": True})
        if sp == "Rugby" and (comp == "Champions Cup" or (comp == "Challenge Cup" and re.search(r"\b(?:benetton|zebre)\b", ev_tit, re.I))):
            _emit_ev(risultati, seen, dt_fx, sp, comp, ev_tit, "Italia", "DAZN IT", "https://www.dazn.com/it-IT/home", "pay", extra={"_fx_confirmed": True})
    print(f"✅ DAZN Free Multi-Paese & EPCR Rugby: {len(risultati)} eventi")
    return risultati
