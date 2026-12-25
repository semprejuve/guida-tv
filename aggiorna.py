import concurrent.futures
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from bs4 import BeautifulSoup
import requests

try:
    from lxml import etree as LET
except ImportError:
    LET = None

from dati_tv import *
from fonti_italia_eu import (
    LAST_IT_STATS,
    scarica_albania_sport,
    scarica_arena_sport_ufficiale,
    scarica_ct_sport_cz,
    scarica_dazn_free_multi,
    scarica_destination_calcio,
    scarica_digisport_ro_online,
    scarica_ehf_handball_calendar,
    scarica_epcr_rugby_calendar,
    scarica_ertflix_gr,
    scarica_francia_tv,
    scarica_guide_italiane,
    scarica_orf_sport_at,
    scarica_raiplay_sport,
    scarica_rsi_play,
    scarica_rtp_play,
    scarica_rtve_play,
    scarica_suspilne_sport_ua,
    scarica_turchia_tv,
    scarica_uk_live_sources,
)
from fonti_mondo import (
    scarica_auvaromaia_br,
    scarica_cbc_sports_ca,
    scarica_centroamerica_free,
    scarica_cricket_fixtures,
    scarica_fotmob_multi_e_livesoccertv,
    scarica_futebolnatv_br,
    scarica_icc_tv_cricket,
    scarica_livesportsontv_usa_canada,
    scarica_nfl_tv_schedule,
    scarica_plus_fifa_free,
    scarica_sudafrica_free,
    scarica_tennis_fixtures,
    scarica_worldsoccertalk_usa,
    scarica_xsports_br,
    scarica_yahoo_sports_euroleague,
    scarica_youtube_streams,
)

try:
    import biathlonresults
except ImportError:
    biathlonresults = None

STORICO_FILE = "storico_eventi.json"
MANUAL_BOX_FILE = "manual_events.json"
EPG_CACHE_DIR = "/tmp/epg_cache"
os.makedirs(EPG_CACHE_DIR, exist_ok=True)

DUBAI_TZ = ZoneInfo("Asia/Dubai")
WINTER_SPORTS_GLOBAL = {
    "Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton",
    "Slittino", "Salto con gli Sci", "Biathlon & Fondo", "Pattinaggio",
}
ALLOWED_PAY_COUNTRIES = {
    "Italia", "Germania", "Austria", "Svizzera", "Francia", "Belgio", "Olanda",
    "Inghilterra", "Irlanda", "Spagna", "Portogallo", "USA", "Romania", "Polonia",
    "Turchia", "Rep. Ceca", "Serbia", "Croazia", "Bosnia", "Albania", "Grecia",
    "Bulgaria", "Danimarca", "Svezia", "Norvegia", "Ungheria", "Slovenia",
}
SKIP_EPG_COUNTRIES = {"Emirati Arabi"}
FORCE_PAY_CHANNELS_RE = re.compile(r"\b(?:tv\s*6\s*(?:lt|lietuva)|tv6\s+lt)\b", re.I)
ALWAYS_FREE_CHANNELS_LOW = {"aci sport tv", "corriere dello sport", "sportface", "pallamanotv", "vivo azzurro tv", "fisg tv"}
ALLOW_PASS_CHANNELS_LOW = {"nba league pass", "dazn nfl game pass"}

REPLAY_HEAVY_CHANS_RE = re.compile(
    r"^(?:magenta\s*sport\s*\d+|sport\s*tv\s*[23]|sport\s+en\s+france|"
    r"sky\s*sport\s*mix\s*de|orf\s*sport\s*\+|dazn\s*laliga(?:\s*2)?|sportdigital1\+?)$",
    re.I,
)
STREAMING_MULTI_CHANS = {
    "NOW", "DAZN IT", "DAZN Belgium", "DAZN NFL Game Pass", "NBA League Pass", "LBA TV",
    "Discovery+", "HBO Max IT", "Prime Video IT", "Disney+ IT", "Netflix",
    "Ligue 1+", "Canal+", "RTL", "BBC iPlayer", "Prime Video UK", "CBC Sports (Stream)",
    "CBC Gem", "RaiPlay", "Tubi MX", "ESPN", "ESPN2", "Peacock", "ABEMA", "TVer", "tabii", "ViX",
}
NON_SPORT_EPG_CHANNELS = {"20 mediaset", "e.tv", "rete 4", "iris", "cine34", "la5", "ketnet"}

HARD_REPLAY_RE = re.compile(
    r"\b(?:zv\.?|zeitversetzt|hl\.?\s+|highlights?|highlighty|features?|helden|world\s+record|"
    r"look\s+ahead|wraparound|big\s+bang\s+theory|teorema\s+del\s+football|"
    r"the\s+six\b|naver\s*x\s*hyundai|six\s+queens\s+slam|"
    r"mlb\s+(?:ultimate|classic|25)\b|ultimate\s+lineup|takes?\s+a\s+look|greatest\s+postseason|"
    r"christmas\s+day\s*[-–—]?\s*(?:smg|msg)|basket\s+room|tutti\s+convocati|fantacalcio\s+night|"
    r"washington\s+spirit|kansas\s+city\s+current|\bnwsl\b|"
    r"warrington\s+wolves|wakefield\s+trinity|wigan\s+warriors|st\.?\s*helens|leeds\s+rhinos|betfred\s+super\s+league|rugby\s+league|"
    r"winning\s+moments|greatest\s+spells|ben\s+stokes\s+special|jimmy\s+anderson|nba\s+tip\s*[-–—]?\s*off|sky\s+calcio\s+club|"
    r"movies?\b|films?\b|replay|re-?run|reruns?|re-?live|re-?air|replic[ah]e?|differita|encores?|on\s*demand|"
    r"zo\s+z[áa]znamu|z[áa]znam\w*|repr[íi]za|sest[řr]ih\w*|rediffusion|redif\b|r[ée]sum[ée]|reprise|en\s+diff[ée]r[ée]|"
    r"wiederholung|zusammenfassung|powt[óo]rka|skr[óo]t\w*|herhaling\w*|samenvatting|ism[ée]tl[ée]s|[öo]sszefoglal[óo]|"
    r"tekrar\w*|[öo]zet\w*|reluare|rezumat|repetici[óo]n|diferido|resumen|compacto|repeti[çc][ãa]o|"
    r"επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|αρχε[ίι]ο|ταιν[ίι]α|garfield|eregalerij|zappsport|aflevering|"
    r"docufilm|documentar\w*|memorial|leggende|legends|rewind|vintage|archivio|إعادة|ملخص)\b",
    re.I,
)
NON_SPORT_SHOW_CATS_RE = re.compile(r"\b(?:vide|muziek|music|jeugd|kids|children|bambini|ragazzi|animation|cartoon|film|movie|comedy|drama|thriller|horror|serial|series|show|vari[ée]t[ée]|gala|docu\w*)\b", re.I)

CX_CALENDAR_26_27 = {
    "loenhout": ("2026-12-23", "Ciclocross • X2O Trofee Azencross"),
    "azencross": ("2026-12-23", "Ciclocross • X2O Trofee Azencross"),
    "heusden": ("2026-12-25", "Ciclocross • Superprestige Heusden-Zolder"),
    "zolder": ("2026-12-25", "Ciclocross • Superprestige Heusden-Zolder"),
    "gavere": ("2026-12-26", "Coppa del Mondo di Ciclocross • Gavere"),
    "namur": ("2026-12-27", "Coppa del Mondo di Ciclocross • Namur"),
    "besancon": ("2026-12-29", "Coppa del Mondo di Ciclocross • Besançon"),
    "besançon": ("2026-12-29", "Coppa del Mondo di Ciclocross • Besançon"),
    "diegem": ("2026-12-30", "Ciclocross • Superprestige Diegem"),
    "baal": ("2027-01-01", "Ciclocross • X2O Trofee GP Sven Nys"),
    "sven nys": ("2027-01-01", "Ciclocross • X2O Trofee GP Sven Nys"),
    "zonhoven": ("2027-01-03", "Coppa del Mondo di Ciclocross • Zonhoven"),
}

BR_BASKET_EXCL_RE = re.compile(r"\b(?:nbb|novo\s+basquete\s+brasil|sesi\s+bauru|unifacisa|paulistano\s+basquete)\b", re.I)
EG_COMP_EXCL_RE = re.compile(r"\b(?:abo\s+qir\s+semad|abu\s+qir\s+semad)\b", re.I)
UAE_EXCL_RE = re.compile(r"\b(?:uae\s+pro\s+league|adnoc\s+pro\s+league|arabian\s+gulf\s+league|dubai\s+united|al[- ]?wasl|bani\s*yas)\b", re.I)
BASKET_CLUBS_RE = re.compile(r"(?:\b(?:basketball\s+champions\s+league|fiba\s+europe\s+cup|eurocup\s+basketball|alba\s+berlin\w*|veolia\s+towers|bamberg|peristeri|rytas\s+vilnius|cibona|cholet\s+basket|nanterre\s+92)\b|galatasaray.{0,25}cibona|landau.{0,25}benfica)", re.I)
BBL_GERMAN_BASKET_RE = re.compile(r"\b(?:alba\s+berlin\w*|veolia\s+towers|hamburg\s+towers|bayern\s+m[üu]nchen.*basket|ratiopharm\s+ulm|ludwigsburg|chemnitz|oldenburg)\b", re.I)
FIBA_EUROPE_CUP_RE = re.compile(r"\b(?:fiba\s+europe\s+cup|landau|bc\s+vienna|nitra\s+blue\s+wings|lokomotiv\s+plovdiv|coretec\s+oostende|dziki|levice)\b", re.I)
AFL_RE = re.compile(r"\b(?:fremantle\s+dockers|brisbane\s+lions|collingwood|carlton\s+blues|geelong\s+cats|hawthorn\s+hawks|sydney\s+swans|afl\b)\b", re.I)
CX_TROFEE_RE = re.compile(r"\b(?:x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout|heusden-?zolder|zolder|gavere|namur|besan[çc]on|diegem|baal|zonhoven|veldrijden|superprestige|exact\s+cross|ciclo[\s-]*cross|cyclo[\s-]*cross)\b", re.I)
PALLAMANO_IT_RE = re.compile(r"\b(?:cassano\s+magnago|albatro\s+siracusa|jomi\s+salerno|handball\s+erice|pallamano)\b", re.I)
PALLANUOTO_IT_RE = re.compile(r"\b(?:pallanuoto|water\s*polo|waterpolo|pro\s+recco|an\s+brescia|rn\s+savona|posillipo|ortigia|sis\s+roma)\b", re.I)
VOLLEY_A1F_RE = re.compile(r"\b(?:macerata|consolini|san\s+giovanni|conegliano|talmassons|novara|scandicci|chieri|cuneo|vallefoglia|bergamo|busto\s+arsizio|uyba|vero\s+volley)\b", re.I)
TOP_SOCCER_CLUBS_RE = re.compile(r"\b(?:inter|milan|juventus|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|udinese|genoa|parma|verona|lecce|cagliari|como|venezia|real\s+madrid|barcellona|barcelona|atletico\s+madrid|siviglia|sevilla|betis|villarreal|athletic\s+bilbao|real\s+sociedad|arsenal|chelsea|liverpool|manchester\s+city|manchester\s+utd|manchester\s+united|tottenham|newcastle|aston\s+villa|brighton|everton|fulham|brentford|west\s+ham|bayern|dortmund|leverkusen|lipsia|leipzig|stoccarda|stuttgart|psg|marsiglia|marseille|lione|lyon|monaco|benfica|porto|sporting|ajax|psv|feyenoord|celtic|rangers|galatasaray|fenerbahce|besiktas|trabzonspor)\b", re.I)
WINTER_PLACEHOLDER_RE = re.compile(r"^(?:sci\s+alpino|snowboard|biathlon|sci\s+di\s+fondo|salto\s+con\s+gli\s+sci|pattinaggio|sci\s+freestyle|slittino|bob)$", re.I)
NIGHT_SLALOM_VENUES_RE = re.compile(r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre|courchevel|flachau|schladming)\b", re.I)
ASIAN_WINTER_VENUES_RE = re.compile(r"\b(?:chongqing|pechino|beijing|zhangjiakou|chongli|harbin|shanghai|sapporo|pyeongchang|yanqing)\b", re.I)
NA_WINTER_VENUES_RE = re.compile(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|park\s+city|whistler|salt\s+lake|sun\s+valley|calgary|vermont)\b", re.I)
WINTER_KNOWN_VENUES = ("sölden", "solden", "levi", "gurgl", "beaver creek", "killington", "tremblant", "copper mountain", "aspen", "sun valley", "val d'isère", "val gardena", "alta badia", "courchevel", "madonna di campiglio", "bormio", "gosau", "semmering", "kranjska gora", "adelboden", "wengen", "kitzbühel", "schladming", "cortina", "san candido", "innsbruck", "dobbiaco", "val di fiemme", "davos", "engelberg", "oberstdorf", "garmisch", "bischofshofen", "kontiolahti", "hochfilzen", "annecy", "oberhof", "ruhpolding", "anterselva", "pokljuka", "lenzerheide", "st. moritz", "kronplatz", "flachau", "kvitfjell", "sigulda", "altenberg", "winterberg", "lillehammer", "ruka", "lahti", "oslo", "falun", "tour de ski", "sapporo")
PRESHOW_RE = re.compile(r"\b(?:pre-?partita|post-?partita|pre-?gara|post-?gara|pre-?show|pre-?game|post-?game|aspettando|countdown|avant-?match|vorbericht\w*|nachbericht\w*|build-?up|warm-?up|paddock)\b", re.I)
OPEN_EPG_FALLBACKS = {
    "Turchia": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
    "Bosnia": "https://epgshare01.online/epgshare01/epg_ripper_BA1.xml.gz",
    "Polonia": "https://epgshare01.online/epgshare01/epg_ripper_PL1.xml.gz",
    "Rep. Ceca": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
    "Serbia": "https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz",
    "Svizzera": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
}
_EPG_LOCAL = threading.local()
_EPGSHARE_SEM = threading.Semaphore(5)

LAST_WINTER_FX_DAYS, LAST_WINTER_RACE_DAYS, LAST_WINTER_DAY_VENUES, LAST_WINTER_DAY_SUBDISCS = set(), set(), {}, {}

EXTRA_CANON_MAP = {
    "lalakers": "losangeleslakers", "laclippers": "losangelesclippers",
    "dreigiau": "dragons", "caerdydd": "cardiffrugby", "cardiff": "cardiffrugby", "cardiffblues": "cardiffrugby", "gweilch": "ospreys",
    "sydneys": "sydneysixers", "sydneyt": "sydneythunder", "brisbaneh": "brisbaneheat", "brisbane": "brisbaneheat",
    "perths": "perthscorchers", "perth": "perthscorchers", "melbournes": "melbournestars",
    "melbourner": "melbournerenegades", "hobarth": "hobarthurricanes", "adelaides": "adelaidestrikers",
    "olemiss": "mississippi", "olemissrebels": "mississippi", "southerncal": "usc", "usctrojans": "usc",
    "blackburnrovers": "blackburn", "birminghamcity": "birmingham",
    "cbfbalduccihrmacerata": "macerata", "omagconsolinivolley": "consolini", "sangiovanni": "consolini",
    "choruslifebergamo": "bergamo", "laicacioccolatouyba": "bustoarsizio", "uyba": "bustoarsizio",
    "armaniolimpiamilano": "olimpiamilano", "armaniolimpiamilan": "olimpiamilano", "fenerbahcetarfin": "fenerbahce",
}


def _get_epg_session():
    s = getattr(_EPG_LOCAL, "sess", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0"})
        _EPG_LOCAL.sess = s
    return s


def _clean_ch_name(name):
    return re.sub(r"^(?:IT|DE|FR|ES|PT|UK|DK|FI|NL|NO|PL|SE|CH):\s*", "", re.sub(r"^\s*\[[^\]]+\]\s*", "", name or "").strip(), flags=re.I).strip()


def _clean_ev_title(s):
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", (s or "").strip(), flags=re.I)
    s = re.sub(r"^\s*(?:kfc\s+)?(?:bbl|wbbl)\s*[:\-–—]?\s*", "", s, flags=re.I)
    s = re.sub(r"^\s*(?:il\s+big\s+match|big\s+match|live:?|diretta:?|nba|nfl|nhl|maschile|femminile)\s+", "", re.sub(r"^\s*[•·\-–—]+\s*", "", s), flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _canon_team(raw):
    k = norm_team_py(raw)
    if k in EXTRA_CANON_MAP:
        return EXTRA_CANON_MAP[k]
    s = unicodedata.normalize("NFKD", str(raw or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(?:cbf|balducci|hr|omag|volley|laica|cioccolato|choruslife|eurotek|armani|ea7|fc|fk|sk|ac|as|us|ss|sc|rovers|city|united)\b", " ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return EXTRA_CANON_MAP.get(s, EXTRA_CANON_MAP.get(k, k or s))


def _is_foreign_domestic(ch_name, paese):
    low = (ch_name or "").lower()
    return any(home != paese and not (paese or "").startswith(home) and re.search(pat, low) for home, pat in CROSS_BORDER_DOMESTIC_RE.items())


def _is_channel_blocked_agg(ch_name, paese):
    return False if (ch_name or "").strip().lower() in ALLOW_PASS_CHANNELS_LOW else is_channel_blocked(ch_name, paese)


def _extract_winter_venue_tokens(txt):
    low = (txt or "").lower()
    return {v for v in WINTER_KNOWN_VENUES if v in low}


def _winter_subdisc(txt):
    low = (txt or "").lower()
    for pat, lbl in (
        (r"combinata\s+nordica|nordic\s+combined", "nordic_comb"), (r"salto\s+con\s+gli\s+sci|ski\s+jump|skispringen", "ski_jump"),
        (r"biathlon", "biathlon"), (r"sci\s+di\s+fondo|cross[- ]?country|langlauf|tour\s+de\s+ski", "xc"),
        (r"short\s+track", "short_track"), (r"speed\s+skating", "speed_skating"), (r"figura|figure\s+skating", "figure_skating"),
        (r"slittino|luge", "luge"), (r"skeleton", "skeleton"), (r"\bbob\b|bobsleigh", "bob"), (r"snowboard", "snowboard"),
        (r"freestyle|skicross|moguls|halfpipe|slopestyle", "freestyle"), (r"slalom|gigante|super-?g|discesa|downhill|alpine|sci\s+alpino", "alpine"),
    ):
        if re.search(pat, low):
            return lbl
    return ""


def _fix_night_slalom_title_and_run(tit, low, dt):
    if not dt or not NIGHT_SLALOM_VENUES_RE.search(low):
        return tit
    if re.search(r"madonna\s+di\s+campiglio|campiglio|3\s*tre", low):
        return f"Slalom Uomini ({'1ª Manche' if dt.hour < 19 else '2ª Manche'}) - Madonna di Campiglio"
    return tit


def carica_storico_match():
    past_items = []
    if not os.path.exists(STORICO_FILE):
        return past_items
    cutoff = MIN_DT - timedelta(days=60)
    try:
        with open(STORICO_FILE, "r", encoding="utf-8") as f:
            for item in json.load(f):
                try:
                    dt = datetime.strptime(f"{item['data']} {item['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
                    if cutoff <= dt <= MAX_DT and item.get("pair"):
                        past_items.append({"dt": dt, "sport": item.get("sport", ""), "pair": tuple(sorted(_canon_team(x) for x in item["pair"])), "comp": item.get("comp", "")})
                except Exception:
                    pass
        print(f"🗄️ Caricati {len(past_items)} match dallo storico anti-repliche (60 gg)")
    except Exception as e:
        print(f"⚠️ Errore lettura {STORICO_FILE}: {e}")
    return past_items


def salva_storico_match(real_fixtures, confirmed_events, past_history=None):
    cutoff = MIN_DT - timedelta(days=60)
    seen, out = set(), []

    def add_rec(dt_ev, sp, pair_t, comp=""):
        if not dt_ev or not sp or not pair_t or len(pair_t) != 2 or dt_ev < cutoff or dt_ev > MAX_DT:
            return
        k = (dt_ev.strftime("%Y-%m-%d"), sp, tuple(sorted(_canon_team(x) for x in pair_t)))
        if k not in seen:
            seen.add(k)
            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sp, "pair": list(k[2]), "comp": comp})

    for item in (past_history or []):
        add_rec(item["dt"], item["sport"], item["pair"], item.get("comp", ""))
    for fx in real_fixtures:
        if fx.get("sport") and fx.get("keys_list") and fx.get("comp") != "__EXCLUDED__":
            add_rec(fx["dt"], fx["sport"], fx["keys_list"][0], fx.get("comp", ""))
    for ev in (confirmed_events or []):
        p = _extract_pair_safe(ev.get("evento", ""))
        if p and ev.get("sport"):
            try:
                dt_ev = datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
                if dt_ev <= NOW:
                    add_rec(dt_ev, ev["sport"], p, ev.get("competizione", ""))
            except Exception:
                pass
    try:
        with open(STORICO_FILE, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _parse_ics_volley_events(ics_text, comp_lbl, start_ref):
    out = []
    for blk in re.sub(r"\r?\n[ \t]", "", ics_text or "").split("BEGIN:VEVENT")[1:]:
        body = blk.split("END:VEVENT")[0]
        m_dt, m_sum = re.search(r"DTSTART(?:;([^:\r\n]+))?:([0-9]{8}(?:T[0-9]{6}Z?)?)", body), re.search(r"SUMMARY(?:;[^:\r\n]+)?:([^\r\n]+)", body)
        if not m_dt or not m_sum or "T" not in m_dt.group(2):
            continue
        raw_dt, params = m_dt.group(2), m_dt.group(1) or ""
        try:
            dt_v = datetime.strptime(raw_dt, "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC")).astimezone(ROME_TZ) if raw_dt.endswith("Z") else datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=ZoneInfo(re.search(r"TZID=([^;:]+)", params).group(1)) if "TZID=" in params else ROME_TZ).astimezone(ROME_TZ)
        except Exception:
            continue
        if not (start_ref <= dt_v <= MAX_DT):
            continue
        m_vs = re.split(r"\s*(?:[-–—]|\bvs\.?\b|\bv\.?\b)\s*", m_sum.group(1).replace("\\,", ",").strip(), maxsplit=1)
        if len(m_vs) == 2:
            t1, t2 = traduci_squadra_it(m_vs[0].strip()), traduci_squadra_it(m_vs[1].strip())
            k1, k2 = _canon_team(t1), _canon_team(t2)
            if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
                out.append({"dt": dt_v, "sport": "Pallavolo", "comp": comp_lbl, "t1": t1, "t2": t2, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": ""})
    return out


def _scarica_calendari_volley(start_ref):
    out, seen_v = [], set()
    mesi_it = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}

    def add_v(dt_v, comp_v, t1, t2, round_v=""):
        if not dt_v or not (start_ref <= dt_v <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = _canon_team(t1_it), _canon_team(t2_it)
        if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
            uk = (dt_v.strftime("%Y-%m-%d %H:%M"), comp_v, tuple(sorted((k1, k2))))
            if uk not in seen_v:
                seen_v.add(uk)
                out.append({"dt": dt_v, "sport": "Pallavolo", "comp": comp_v, "t1": t1_it, "t2": t2_it, "keys_list": [uk[2]], "team_keys": {k1, k2}, "nets": set(), "round": round_v})

    try:
        r_ics = http_get("https://calendar.google.com/calendar/ical/7nqd1t2thot1erft82077v19ac@group.calendar.google.com/public/basic.ics", timeout=12)
        if r_ics.status_code == 200 and "BEGIN:VCALENDAR" in r_ics.text:
            for it in _parse_ics_volley_events(r_ics.text, "SuperLega", start_ref):
                add_v(it["dt"], it["comp"], it["t1"], it["t2"])
    except Exception:
        pass
    # Rimosso URL 404 https://www.lvf.sport/coppa-italia/
    for lv_url, lv_comp in (("https://www.legavolley.it/calendario/", "SuperLega"), ("https://www.lvf.sport/calendario/", "Serie A1 Femminile"), ("https://www.legavolleyfemminile.it/calendario/", "Serie A1 Femminile")):
        try:
            r = http_get(lv_url, timeout=12, impersonate=True)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = None
            for i, ln in enumerate(lines):
                md = re.search(r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)", ln.lower())
                if md:
                    cur_date = datetime(int(md.group(3)), mesi_it[md.group(2)], int(md.group(1))).date()
                mt = re.search(r"\b(?:ore\s+)?(\d{1,2})[.:](\d{2})\b", ln.lower())
                if cur_date and mt and i >= 2:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if 10 <= hh <= 23 and 0 <= mm <= 59:
                        m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,48})\s*(?:\|\s*)?(?:[-–—]|vs\.?)\s*(?:\|\s*)?([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,48})", " | ".join(lines[max(0, i - 3):min(len(lines), i + 2)]))
                        if m_vs:
                            add_v(datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ), lv_comp, m_vs.group(1).strip(" |"), m_vs.group(2).strip(" |"))
        except Exception:
            pass
    print(f"✅ Volley Calendari: {len(out)} partite")
    return out


def _scarica_biathlon_calendar(start_ref):
    out = []
    if biathlonresults is None:
        return out
    yr0 = NOW.year if NOW.month >= 8 else NOW.year - 1
    try:
        for ev in (biathlonresults.events(f"{yr0 % 100:02d}{(yr0 + 1) % 100:02d}", level=1) or []):
            ev_id, s_d, e_d = ev.get("EventId"), str(ev.get("StartDate") or "")[:10], str(ev.get("EndDate") or "")[:10]
            if not ev_id or (e_d and e_d < start_ref.strftime("%Y-%m-%d")) or (s_d and s_d > MAX_DT.strftime("%Y-%m-%d")):
                continue
            venue = str(ev.get("ShortDescription") or ev.get("Organizer") or "")
            for comp in (biathlonresults.competitions(ev_id) or []):
                st_raw = str(comp.get("StartTime") or "").strip()
                if st_raw:
                    try:
                        dt_b = datetime.fromisoformat(st_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        if start_ref <= dt_b <= MAX_DT:
                            out.append({"dt": dt_b, "sport": "Biathlon & Fondo", "comp": "Coppa del Mondo Biathlon", "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "venue": venue, "raw": f"Biathlon {comp.get('ShortDescription') or ''} {venue}"})
                    except Exception:
                        pass
    except Exception:
        pass
    return out


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (finestra 3 giorni + buffer)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"), ("soccer/ita.2", "Calcio", "Serie BKT"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/fra.coupe_de_france", "Calcio", "Coppa di Francia"),
        ("soccer/por.1", "Calcio", "Liga Portugal"), ("soccer/ned.1", "Calcio", "Eredivisie"),
        ("soccer/bel.1", "Calcio", "Campionato Belga"), ("soccer/sco.1", "Calcio", "Scottish Premiership"),
        ("soccer/tur.1", "Calcio", "Campionato Turco"), ("soccer/tur.cup", "Calcio", "Coppa di Turchia"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.wchampions", "Calcio", "Champions League Femminile"),
        ("soccer/uefa.europa", "Calcio", "Europa League"), ("soccer/uefa.europa.conf", "Calcio", "Conference League"),
        ("soccer/uefa.nations", "Calcio", "Nations League"), ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/arg.1", "Calcio", "Campionato Argentino"),
        ("basketball/nba", "NBA", "NBA"), ("basketball/mens-college-basketball", "College Basket (NCAA)", "NCAA Basket"),
        ("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"), ("rugby/270557", "Rugby", "United Rugby Championship"),
        ("rugby/271937", "Rugby", "Champions Cup"), ("rugby/272073", "Rugby", "Challenge Cup"),
        ("rugby/270559", "Rugby", "Top 14"), ("rugby/267979", "Rugby", "Premiership Rugby"), ("rugby/180659", "Rugby", "Sei Nazioni"),
        ("mma/ufc", "UFC & MMA", "UFC"), ("racing/f1", "Formula 1", "Formula 1"),
    ]
    start_ref = MIN_DT - timedelta(days=2)
    date_range_str = f"{start_ref.strftime('%Y%m%d')}-{(MAX_DT + timedelta(days=1)).strftime('%Y%m%d')}"
    fixtures, sess = [], requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            dt_raw, comps = ev.get("date") or "", ev.get("competitions") or []
            if not dt_raw or not comps:
                continue
            try:
                dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception:
                continue
            if not (start_ref <= dt_rome <= MAX_DT):
                continue
            c0 = comps[0]
            if sport in ("Formula 1", "UFC & MMA"):
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": (ev.get("name") or "").strip(), "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": ""})
                continue
            competitors = c0.get("competitors") or []
            if len(competitors) < 2:
                continue
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1, t2 = (ht.get("displayName") or ht.get("name") or "").strip(), (at.get("displayName") or at.get("name") or "").strip()
            if not t1 or not t2 or "TBD" in (t1.upper(), t2.upper()):
                continue
            nets = {str(nm).strip().upper() for br in (c0.get("broadcasts") or []) for nm in (br.get("names") or []) if nm} | {((gb.get("media") or {}).get("shortName") or "").strip().upper() for gb in (c0.get("geoBroadcasts") or []) if ((gb.get("media") or {}).get("shortName") or "").strip()}
            wk_num, season_type = (ev.get("week") or {}).get("number"), (ev.get("season") or {}).get("type")
            round_str = "Bowl / Playoff" if (sport == "College Football" and season_type == 3) else (f"Week {wk_num}" if wk_num and sport in ("Football Americano", "College Football") else ("Regular Season" if sport in ("NBA", "NHL") else ""))
            s1, s2 = (ht.get("shortDisplayName") or t1), (at.get("shortDisplayName") or t2)
            keys_set = {tuple(sorted((_canon_team(t1), _canon_team(t2)))), tuple(sorted((_canon_team(s1), _canon_team(s2))))}
            t_keys = {_canon_team(t1), _canon_team(t2), _canon_team(s1), _canon_team(s2)}
            h_rec, a_rec, v_info = ((home.get("records") or [{}])[0] or {}).get("summary") or "", ((away.get("records") or [{}])[0] or {}).get("summary") or "", (c0.get("venue") or {}).get("fullName") or ""
            extra_note = " • ".join(p for p in (f"Record: {t1} ({h_rec}) vs {t2} ({a_rec})" if (h_rec and a_rec) else "", f"Impianto: {v_info}" if v_info else "") if p)
            out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list(keys_set), "team_keys": t_keys, "nets": nets, "round": round_str, "extra_note": extra_note})
        return out

    def fetch_espn(path, sport, comp_lbl, date_param, extra_q="", limit=200):
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={date_param}&limit={limit}{extra_q}", timeout=(6, 10))
            return parse_espn_events(r.json(), sport, comp_lbl) if r.ok else []
        except Exception:
            return []

    # Solo giorni necessari per la finestra a 3 giorni (+1 giorno buffer UTC)
    espn_tasks = []
    for p, s, c in leagues:
        if p in ("basketball/nba", "hockey/nhl"):
            for d in range(-1, DAYS_WINDOW + 1):
                espn_tasks.append((p, s, c, (NOW + timedelta(days=d)).strftime("%Y%m%d"), "", 80))
        elif p == "basketball/mens-college-basketball":
            espn_tasks.append((p, s, c, date_range_str, "&groups=50", 200))
        else:
            espn_tasks.append((p, s, c, date_range_str, "", 200))

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    done, _ = concurrent.futures.wait([ex.submit(fetch_espn, *t) for t in espn_tasks], timeout=60)
    for fut in done:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    # FotMob solo 5 giorni invece di 18!
    def fetch_fotmob_day(day_dt):
        out = []
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matches?date={day_dt.strftime('%Y%m%d')}&timezone=UTC", timeout=12, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                return out
            for lg in (r.json().get("leagues") or []):
                lg_name, ccode = (lg.get("name") or "").strip(), (lg.get("ccode") or "").upper()
                low_lg = lg_name.lower()
                is_ita_b = ccode == "ITA" and bool(re.search(r"\bserie\s*b(?:kt)?\b", low_lg))
                is_excl = (not is_ita_b and bool(re.search(SECONDA_DIVISIONE_REGEX, low_lg))) or (ccode == "ENG" and bool(re.search(r"\b(?:championship|league\s+one|league\s+two|national\s+league|wsl)\b", low_lg)))
                comp_it = "__EXCLUDED__" if is_excl else ("Serie BKT" if is_ita_b else next((lbl for pat, lbl in COMP_PATTERNS if re.search(pat, low_lg, re.I)), lg_name))
                for mt in (lg.get("matches") or []):
                    h, a, utc_s = ((mt.get("home") or {}).get("name") or "").strip(), ((mt.get("away") or {}).get("name") or "").strip(), ((mt.get("status") or {}).get("utcTime") or "").strip()
                    if h and a and "T" in utc_s:
                        dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        if start_ref <= dt_rome <= MAX_DT:
                            k1, k2 = _canon_team(h), _canon_team(a)
                            out.append({"dt": dt_rome, "sport": "Calcio", "comp": comp_it, "t1": traduci_squadra_it(h), "t2": traduci_squadra_it(a), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": ""})
        except Exception:
            pass
        return out

    ex_fm = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    done_fm, _ = concurrent.futures.wait([ex_fm.submit(fetch_fotmob_day, start_ref + timedelta(days=d)) for d in range(DAYS_WINDOW + 2)], timeout=35)
    for fut in done_fm:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    ex_fm.shutdown(wait=False, cancel_futures=True)

    seas_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
    for code, comp_lbl in (("E", "Eurolega"), ("U", "Eurocup")):
        try:
            r = http_get(f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{seas_yr}/games?limit=500", timeout=12)
            if r.status_code == 200 and r.text.strip().startswith(("{", "[")):
                for g in (r.json().get("data", []) if isinstance(r.json(), dict) else r.json()):
                    dt_s, h, a = (g.get("utcDate") or g.get("date") or "").strip(), ((g.get("local") or {}).get("club") or {}).get("name") or "", ((g.get("road") or {}).get("club") or {}).get("name") or ""
                    if dt_s and h and a:
                        dt_rome = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ) if ("Z" in dt_s or "+" in dt_s) else datetime.fromisoformat(dt_s[:19]).replace(tzinfo=ROME_TZ)
                        if start_ref <= dt_rome <= MAX_DT:
                            k1, k2 = _canon_team(h), _canon_team(a)
                            fixtures.append({"dt": dt_rome, "sport": "Basket", "comp": comp_lbl, "t1": traduci_squadra_it(h), "t2": traduci_squadra_it(a), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": ""})
        except Exception:
            pass

    fixtures.extend(_scarica_calendari_volley(start_ref))
    fixtures.extend(_scarica_biathlon_calendar(start_ref))
    fixtures.extend(scarica_tennis_fixtures(start_ref))
    fixtures.extend(scarica_epcr_rugby_calendar(start_ref))
    fixtures.extend(scarica_cricket_fixtures(start_ref))
    scarica_nfl_tv_schedule(fixtures)

    LAST_WINTER_FX_DAYS.clear()
    LAST_WINTER_RACE_DAYS.clear()
    LAST_WINTER_DAY_VENUES.clear()
    LAST_WINTER_DAY_SUBDISCS.clear()
    for fx in fixtures:
        if fx.get("sport") in WINTER_SPORTS_GLOBAL and fx.get("dt"):
            d_s = fx["dt"].strftime("%Y-%m-%d")
            w_txt = f"{fx.get('venue', '')} {fx.get('comp', '')} {fx.get('raw', '')}"
            LAST_WINTER_FX_DAYS.add((d_s, fx["sport"]))
            if (fx.get("raw") or "").strip():
                LAST_WINTER_RACE_DAYS.add((d_s, fx["sport"]))
            LAST_WINTER_DAY_VENUES.setdefault(d_s, set()).update(_extract_winter_venue_tokens(w_txt))
            sd = _winter_subdisc(w_txt)
            if sd:
                LAST_WINTER_DAY_SUBDISCS.setdefault((d_s, fx["sport"]), set()).add(sd)

    nba_cnt = sum(1 for f in fixtures if f.get("sport") == "NBA" and MIN_DT <= f["dt"] <= MAX_DT)
    nfl_cnt = sum(1 for f in fixtures if f.get("sport") == "Football Americano" and MIN_DT <= f["dt"] <= MAX_DT)
    print(f"✅ Calendari reali base (3gg): {len(fixtures)} (NBA:{nba_cnt}, NFL:{nfl_cnt})")
    return fixtures


def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati, tv8_differite, tv8_dirette, it_events = [], tv8_differite or [], tv8_dirette or [], it_events or []
    STRICT_TITLE_LIVE_CHANS = {"SuperTennis", "SuperTennis+", "Sky Sports F1", "Sky Sport F1", "Sky Sport MotoGP", "Sky Sport Tennis", "Sky Sport Tennis DE", "FightKlub PL", "Polsat Sport Fight"}

    def _fetch_epg_bytes(epg_url, stop_event, max_age_sec=14400):
        if not epg_url or not str(epg_url).startswith(("http://", "https://")):
            return None
        cache_path = os.path.join(EPG_CACHE_DIR, hashlib.md5(epg_url.encode()).hexdigest() + ".xml.gz")
        if os.path.exists(cache_path) and (time.time() - os.path.getmtime(cache_path)) < max_age_sec:
            try:
                with open(cache_path, "rb") as cf:
                    return cf.read()
            except Exception:
                pass
        is_epgshare, acquired = "epgshare01.online" in epg_url, False
        if is_epgshare:
            end_w = time.monotonic() + 50.0
            while not stop_event.is_set() and time.monotonic() < end_w:
                if _EPGSHARE_SEM.acquire(timeout=0.3):
                    acquired = True
                    break
            if not acquired:
                return None
        try:
            deadline = time.monotonic() + 26.0
            with _get_epg_session().get(epg_url, timeout=(6, 18), stream=True) as resp:
                if resp.status_code != 200:
                    return None
                buf = io.BytesIO()
                for chunk in resp.iter_content(chunk_size=131072):
                    if stop_event.is_set() or time.monotonic() > deadline:
                        return None
                    if chunk:
                        buf.write(chunk)
                data = buf.getvalue()
                if data:
                    try:
                        with open(cache_path, "wb") as cf:
                            cf.write(data)
                    except Exception:
                        pass
                return data
        except Exception:
            return None
        finally:
            if acquired:
                _EPGSHARE_SEM.release()

    def _clear_el(elem, root):
        elem.clear()
        if LET is not None:
            parent = elem.getparent()
            if parent is not None:
                while elem.getprevious() is not None:
                    del parent[0]
        elif root is not None:
            root.clear()

    def parse_single_feed(paese_key, cfg, epg_url, stop_event, out_list, out_lock):
        if stop_event.is_set():
            return 0
        paese_base, is_fast = cfg.get("paese_label", paese_key), cfg.get("is_fast", False)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            paese_eff0 = info.get("paese_override", paese_base)
            if _is_channel_blocked_agg(nome_can, paese_eff0) or nome_can.lower() in NON_SPORT_EPG_CHANNELS:
                continue
            tipo_eff0 = "free" if nome_can.lower() in ALWAYS_FREE_CHANNELS_LOW else ("pay" if FORCE_PAY_CHANNELS_RE.search(nome_can) else info.get("tipo", "free"))
            val = (nome_can, info["link"], paese_eff0, info.get("sport_only", False), tipo_eff0)
            for cid_raw in info.get("ids", []):
                ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []):
                alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val
        raw_bytes = _fetch_epg_bytes(epg_url, stop_event)
        if not raw_bytes or stop_event.is_set():
            return 0
        matched_ids, count, root, batch = {}, 0, None, []
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
                xml_iter = ((("end", el) for _, el in LET.iterparse(gz, events=("end",), tag=("channel", "programme"), recover=True)) if LET is not None else ET.iterparse(gz, events=("start", "end")))
                for ev_xml, elem in xml_iter:
                    if stop_event.is_set():
                        break
                    if ev_xml == "start":
                        if root is None:
                            root = elem
                        continue
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        if cid.strip().lower() in ids_map:
                            matched_ids[cid] = ids_map[cid.strip().lower()]
                        else:
                            for dn in elem.findall("display-name"):
                                k = re.sub(r"\s+", " ", _clean_ch_name(dn.text or "").lower())
                                if k in alias_map:
                                    matched_ids[cid] = alias_map[k]
                                    break
                        _clear_el(elem, root)
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid not in matched_ids:
                            _clear_el(elem, root)
                            continue
                        s = (elem.attrib.get("start") or "").strip()
                        if s and " " not in s:
                            s = s[:14] + " +0000"
                        try:
                            dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
                        except Exception:
                            dt = None
                        if dt and MIN_DT <= dt <= MAX_DT:
                            title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
                            cats = " ".join((c.text or "") for c in elem.findall("category"))
                            nc, lk, paese_eff, sport_only, tipo_ch = matched_ids[cid]
                            full_text = f"{title} {sub_title} {cats} {desc}".strip() if sport_only else f"{title} {sub_title} {cats}".strip()
                            low_txt = full_text.lower()
                            if elem.find("previously-shown") is None and not HARD_REPLAY_RE.search(full_text) and not NON_SPORT_SHOW_CATS_RE.search(cats):
                                has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:220]}".lower()))
                                if not (nc in STRICT_TITLE_LIVE_CHANS and not has_live):
                                    sport = classifica_sport(f"{title} {sub_title}", full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                    if sport and title and sport != "Match Sconosciuto":
                                        is_cx = sport == "Ciclismo" and bool(CX_TROFEE_RE.search(low_txt))
                                        if not (sport == "Ciclismo" and is_cx and (dt.hour < 12 or dt.hour >= 19 or re.search(REPLAY_REGEX, low_txt))):
                                            comp, ev_fin = arricchisci_epg(title, sub_title, desc if sport_only else "", cats, sport, paese_eff, dt=dt)
                                            ev_fin = _clean_ev_title(ev_fin)
                                            if ev_fin and len(ev_fin) >= 4 and not HARD_REPLAY_RE.search(f"{comp} {ev_fin}"):
                                                batch.append({
                                                    "data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"),
                                                    "sport": sport, "competizione": comp, "evento": ev_fin,
                                                    "paese": paese_eff, "canale": nc, "link": lk, "tipo": tipo_ch,
                                                    "_live": has_live or is_cx, "_raw": full_text[:300], "_epg": True, "_fast": is_fast,
                                                })
                                                count += 1
                        _clear_el(elem, root)
        except Exception as e:
            print(f"⚠️ EPG parse errore ({paese_key}): {type(e).__name__}: {e}")
        if batch:
            with out_lock:
                out_list.extend(batch)
        return count

    all_feeds = {k: v for k, v in PAESI_TV.items() if k not in SKIP_EPG_COUNTRIES}
    # Feed dedicato LU1 così Eurosport 1/2 FR e PT entrano SEMPRE anche se FR1/PT1 non li elencano!
    all_feeds["Eurosport FR/PT (LU1)"] = {
        "paese_label": "Europa", "allow_auto": False, "is_fast": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LU1.xml.gz",
        "canali": {
            "Eurosport 1 FR": {"link": "https://www.eurosport.fr/", "tipo": "pay", "sport_only": True, "paese_override": "Francia", "ids": ["eurosport.1.france.lu"], "alias": ["eurosport 1 france"]},
            "Eurosport 2 FR": {"link": "https://www.eurosport.fr/", "tipo": "pay", "sport_only": True, "paese_override": "Francia", "ids": ["eurosport.2.france.lu"], "alias": ["eurosport 2 france"]},
            "Eurosport 1 PT": {"link": "https://www.eurosport.pt/", "tipo": "pay", "sport_only": True, "paese_override": "Portogallo", "ids": ["eurosport.1.portugal.lu"], "alias": ["eurosport 1 portugal"]},
            "Eurosport 2 PT": {"link": "https://www.eurosport.pt/", "tipo": "pay", "sport_only": True, "paese_override": "Portogallo", "ids": ["eurosport.2.portugal.lu"], "alias": ["eurosport 2 portugal"]},
        },
    }
    all_feeds["USA (Plex Free)"] = {"paese_label": "USA", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz", "canali": FAST_GLOBAL_CHANNELS}
    all_feeds["Rakuten TV Free"] = {"paese_label": "Europa", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz", "canali": FAST_GLOBAL_CHANNELS}

    out_lock = threading.Lock()
    stop_ev = threading.Event()

    def process_feed(paese_key, cfg):
        t_f = time.monotonic()
        primary = (cfg.get("epg_url") or "").strip()
        fb = (cfg.get("epg_fallback_url") or OPEN_EPG_FALLBACKS.get(paese_key) or "").strip()
        cnt = parse_single_feed(paese_key, cfg, primary, stop_ev, risultati, out_lock) if primary else 0
        if cnt == 0 and fb and fb != primary and not stop_ev.is_set():
            cnt = parse_single_feed(paese_key, cfg, fb, stop_ev, risultati, out_lock)
        if cnt > 0:
            print(f"✅ {paese_key}: {cnt} eventi ({time.monotonic() - t_f:.1f}s)")

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(process_feed, k, v): k for k, v in all_feeds.items()}
    _, not_done = concurrent.futures.wait(futs, timeout=180)
    stop_ev.set()
    if not_done:
        print(f"⚠️ Timeout EPG ({len(not_done)}): {', '.join(sorted(futs[f] for f in not_done))}")
    ex.shutdown(wait=False, cancel_futures=True)
    return risultati


def _extract_pair_safe(titolo):
    p = extract_team_pair_py(titolo)
    if p:
        return tuple(sorted(_canon_team(x) for x in p))
    core = (titolo or "").split(":")[-1].strip()
    if re.search(r"\b(?:chaban-?delmas|jean-?bouin|parc-?des-?princes|san-?siro|allianz-?arena|al-?wasl|st-?etienne|saint-?etienne)\b", core, re.I):
        return None
    m = re.match(r"^([A-Za-zÀ-ÿ0-9.' ]{3,32})\s*(?:-|–|—|\bvs\.?\b)\s*([A-Za-zÀ-ÿ0-9.' ]{3,32})$", core, re.I)
    if m:
        k1, k2 = _canon_team(m.group(1)), _canon_team(m.group(2))
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
            return tuple(sorted((k1, k2)))
    return None


def _normalize_event_sport_and_comp(ev, dt=None):
    sport, comp, tit = ev.get("sport", ""), (ev.get("competizione") or "").strip(), _clean_ev_title(ev.get("evento", ""))
    ev["evento"] = tit
    low = f"{comp} {tit}".lower()
    if PALLANUOTO_IT_RE.search(low):
        sport = ev["sport"] = "Pallanuoto"
    if sport == "Rugby" and re.search(r"\bnfl\b", low):
        sport = ev["sport"] = "Football Americano"
        comp = ev["competizione"] = "NFL"
    if sport in ("Calcio", "Cricket", "Match Sconosciuto", "Basket") and BASKET_CLUBS_RE.search(low):
        sport = ev["sport"] = "Basket"
        comp = ev["competizione"] = "BBL Bundesliga (Basket)" if BBL_GERMAN_BASKET_RE.search(low) else ("FIBA Europe Cup" if FIBA_EUROPE_CUP_RE.search(low) else "Basketball Champions League")
    if sport == "Calcio" and CX_TROFEE_RE.search(low):
        sport = ev["sport"] = "Ciclismo"
    if sport == "Sci Alpino":
        ev["evento"] = _fix_night_slalom_title_and_run(ev["evento"], low, dt)
    return ev


def carica_manuali():
    eventi, nascosti = [], []
    today_s, max_s = NOW.strftime("%Y-%m-%d"), MAX_DT.strftime("%Y-%m-%d")

    def _add_if_valid(ev):
        if not (today_s <= ev.get("data", "") <= max_s) or ev.get("sport") == "Programmi & Magazine":
            return
        if BANNED_EVENT_RE.search(f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}") or _is_channel_blocked_agg(ev.get("canale", ""), ev.get("paese", "")):
            return
        ev.setdefault("tipo", "free")
        ev["_live"] = True
        eventi.append(ev)

    if os.path.exists(MANUAL_BOX_FILE):
        try:
            with open(MANUAL_BOX_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                for ev in (data.get("aggiunti") or []):
                    if isinstance(ev, dict):
                        _add_if_valid(ev)
                for h in (data.get("nascosti") or []):
                    if isinstance(h, dict) and (not h.get("data") or h.get("data") >= today_s):
                        nascosti.append(h)
        except Exception as e:
            print(f"⚠️ Errore lettura {MANUAL_BOX_FILE}: {e}")
    return eventi, nascosti


def _is_hidden_by_box(ev, hidden_rules):
    d_ev, sp_ev, tit_ev, ch_ev = ev.get("data", ""), (ev.get("sport") or "").lower(), (ev.get("evento") or "").lower(), (ev.get("canale") or "").lower()
    for h in (hidden_rules or []):
        if (h.get("data") and h["data"] != d_ev) or (h.get("sport") and h["sport"].lower() != sp_ev) or (h.get("canale") and h["canale"].lower() not in ch_ev):
            continue
        ht = (h.get("evento") or "").lower().strip()
        if ht and (ht in tit_ev or tit_ev in ht or _canon_team(ht) == _canon_team(tit_ev)):
            return True
    return False


def _risolvi_multiplex_e_conflitti(eventi):
    """Impedisce che uno stesso canale lineare (ANCHE FREE come TV 2 Direkte!) trasmetta 2 partite diverse alla stessa ora."""
    by_slot_ch = {}
    for ev in eventi:
        ch, paese = ev.get("canale", ""), ev.get("paese", "")
        if not ch or ch in STREAMING_MULTI_CHANS or "(YouTube)" in ch or "Diretta Gol" in ev.get("evento", "") or "RedZone" in ev.get("evento", ""):
            continue
        pair = _extract_pair_safe(ev.get("evento", ""))
        if not pair:
            continue
        bucket = (int(ev["ora"][:2]) * 60 + int(ev["ora"][3:]) + 7) // 15
        by_slot_ch.setdefault((ev["data"], bucket, paese, ch, ev.get("sport")), []).append((pair, ev))
    drop_ids = set()
    for items in by_slot_ch.values():
        uniq_pairs = {p for p, _ in items}
        if len(uniq_pairs) >= 2:
            # Tiene solo il primo evento confermato o quello più forte; scarta gli altri conflitti sul medesimo canale lineare
            ordered = sorted(items, key=lambda it: (0 if it[1].get("_fx_confirmed") else 1, -len(it[1].get("competizione", ""))))
            keep_pair = ordered[0][0]
            for p, ev in ordered[1:]:
                if p != keep_pair:
                    drop_ids.add(id(ev))
    return [ev for ev in eventi if id(ev) not in drop_ids]


def genera_descrizione_evento(ev, extra_note=""):
    sport, comp, tit = ev.get("sport", ""), (ev.get("competizione") or "").strip(), (ev.get("evento") or "").strip()
    low = f"{comp} {tit}".lower()
    if sport == "Ciclismo" and CX_TROFEE_RE.search(low):
        base = "Ciclocross internazionale: gara ufficiale su circuito tecnico di fango, sabbia e ostacoli."
    elif sport == "Salto con gli Sci":
        base = "FIS Continental Cup: gara di salto con gli sci." if "continental" in low else "Salto con gli Sci FIS: punteggio combinato tra lunghezza e stile."
    elif sport == "NBA":
        base = "NBA Regular Season: diretta TV/streaming."
    elif sport == "Football Americano":
        base = "NFL: Regular Season / Corsa ai Playoff."
    elif sport == "Hockey su ghiaccio":
        base = "Mondiali IIHF Under 20 (World Juniors)." if "u20" in low else "NHL: Regular Season verso la Stanley Cup."
    else:
        base = f"Diretta {comp or sport}."
    return f"{base} {extra_note}.".strip() if extra_note else base


LAST_DROP_TOP = {}


def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=None, tv8_differite=None, tv8_dirette=None, past_history=None, hidden_rules=None):
    manual_ids = {id(m) for m in manuali}
    STRICT_ZERO_OK_COMPS = {
        "Champions League", "Champions League Femminile", "Europa League", "Conference League",
        "Serie A", "Serie BKT", "Coppa Italia", "Supercoppa", "Supercoppa Italiana",
        "Premier League", "FA Cup", "Coppa di Lega Inglese", "LaLiga", "Coppa del Re",
        "Bundesliga", "Coppa di Germania", "Ligue 1", "Coppa di Francia", "Eredivisie",
        "Liga Portugal", "Scottish Premiership", "Coppa di Turchia", "Campionato Argentino",
        "Mondiali Under 17", "Mondiali Under 20", "Mondiali Femminili", "Nations League", "Europei",
        "Coppa Libertadores", "Coppa Sudamericana", "Coppa del Mondo",
        "Basketball Champions League", "FIBA Europe Cup", "Liga Endesa", "Eurolega", "Eurocup",
        "NBA", "NFL", "NHL", "MLB", "Baseball", "NCAA Basket",
        "United Rugby Championship", "Top 14", "Champions Cup", "Challenge Cup", "Premiership Rugby", "Sei Nazioni",
    }
    NON_PAIR_SPORTS = WINTER_SPORTS_GLOBAL | {"Equitazione", "Scherma", "Tiro a Segno", "Nuoto", "Atletica", "Ginnastica", "Ciclismo", "UFC & MMA", "Motorsport", "Golf", "Vela", "Triathlon"}
    MATCH_SPORTS = {"Calcio", "NBA", "Basket", "College Basket (NCAA)", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball", "Futsal"}

    by_pair, excluded_pairs_by_day = {}, set()
    for fx in real_fixtures:
        if fx.get("comp") == "__EXCLUDED__":
            for pk in fx.get("keys_list", []):
                excluded_pairs_by_day.add((fx["dt"].strftime("%Y-%m-%d"), fx.get("sport") or "Calcio", tuple(sorted(_canon_team(x) for x in pk))))
            continue
        for pk in fx.get("keys_list", []):
            by_pair.setdefault(tuple(sorted(_canon_team(x) for x in pk)), []).append(fx)

    drop_reasons, puliti = Counter(), []
    for ev in tutti:
        ev.setdefault("tipo", "free")
        paese, canale = ev.get("paese", ""), _clean_ch_name(ev.get("canale", ""))
        ev["canale"] = canale
        ch_low = canale.lower()
        if "art sport" in ch_low or "artmotion" in ch_low:
            paese = ev["paese"] = "Albania"
        if _is_channel_blocked_agg(canale, paese) or _is_foreign_domestic(canale, paese) or _is_hidden_by_box(ev, hidden_rules):
            drop_reasons["canale_bloccato"] += 1
            continue
        if ev.get("sport") == "Programmi & Magazine":
            drop_reasons["magazine_bloccato"] += 1
            continue
        if not (ev.get("link") or "").startswith("http") or "google.com/search?" in (ev.get("link") or ""):
            drop_reasons["link_invalido"] += 1
            continue
        if id(ev) in manual_ids:
            puliti.append(ev)
            continue

        if ch_low in ALWAYS_FREE_CHANNELS_LOW:
            ev["tipo"] = "free"
        elif ch_low in ALLOW_PASS_CHANNELS_LOW or FORCE_PAY_CHANNELS_RE.search(ch_low):
            ev["tipo"] = "pay"
        elif ev.get("tipo") != "notv" and not ev.get("_force_free") and not paese.startswith(("DAZN Free", "Giappone ABEMA")) and "(youtube)" not in ch_low and re.search(PAY_NETWORK_RE, ch_low):
            ev["tipo"] = "pay"
        if ev.get("tipo") == "pay" and paese not in ALLOWED_PAY_COUNTRIES:
            drop_reasons["pay_paese"] += 1
            continue

        try:
            dt = datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
        except Exception:
            drop_reasons["data_invalida"] += 1
            continue
        if not (MIN_DT <= dt <= MAX_DT):
            drop_reasons["fuori_finestra_3gg"] += 1
            continue

        _normalize_event_sport_and_comp(ev, dt=dt)
        sport, comp_base, titolo = ev.get("sport", ""), (ev.get("competizione") or "").split(" • ", 1)[0].strip(), ev.get("evento", "")
        txt_check = f"{ev.get('competizione', '')} {titolo} {ev.get('_raw', '')}"
        if not titolo or len(titolo) < 4 or HARD_REPLAY_RE.search(f"{comp_base} {titolo}") or BANNED_EVENT_RE.search(txt_check):
            drop_reasons["replica_o_bannato"] += 1
            continue
        if sport in ("Formula 1", "MotoGP") and dt.month in (12, 1, 2) and not ev.get("_fx_confirmed"):
            drop_reasons["motori_fuori_stagione"] += 1
            continue
        if sport == "Ciclismo" and CX_TROFEE_RE.search(txt_check.lower()):
            for tok, (d_ok, comp_ok) in CX_CALENDAR_26_27.items():
                if tok in txt_check.lower() and ev["data"] != d_ok:
                    drop_reasons["ciclocross_replica"] += 1
                    break
            else:
                pass
            if any(tok in txt_check.lower() and ev["data"] != d_ok for tok, (d_ok, _) in CX_CALENDAR_26_27.items()):
                continue

        pair = None if sport in NON_PAIR_SPORTS else _extract_pair_safe(titolo)
        if pair and (ev["data"], sport, pair) in excluded_pairs_by_day:
            drop_reasons["excluded_blocklist"] += 1
            continue

        confirmed = bool(ev.get("_fx_confirmed"))
        if pair and pair in by_pair:
            tol_m = 90 if sport in ("NBA", "Basket", "College Basket (NCAA)", "Pallavolo", "Hockey su ghiaccio", "Cricket") else 45
            fx_now = [fx for fx in by_pair[pair] if (not fx["sport"] or fx["sport"] == sport) and -tol_m <= (dt - fx["dt"]).total_seconds() / 60 <= tol_m]
            if fx_now:
                fx0 = fx_now[0]
                confirmed = ev["_fx_confirmed"] = True
                if fx0.get("extra_note"):
                    ev["_extra_note"] = fx0["extra_note"]
                ev["data"], ev["ora"] = fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M")
                if fx0.get("comp"):
                    ev["competizione"] = f"{fx0['comp']} • {fx0['round']}" if fx0.get("round") else fx0["comp"]
                if fx0.get("t1") and fx0.get("t2"):
                    ev["evento"] = f"{fx0['t1']} - {fx0['t2']}"
            elif not confirmed:
                drop_reasons["replica_fuori_finestra_fixture"] += 1
                continue

        is_special_multi = ("Diretta Gol" in ev.get("evento", "") or "RedZone" in ev.get("evento", "") or "Crunch Time" in ev.get("evento", ""))
        if not confirmed and not is_special_multi and pair:
            if comp_base in STRICT_ZERO_OK_COMPS:
                drop_reasons["strict_no_fixture"] += 1
                continue
            if sport == "Calcio" and TOP_SOCCER_CLUBS_RE.search(titolo.lower()):
                drop_reasons["top_calcio_no_fixture"] += 1
                continue
        if REPLAY_HEAVY_CHANS_RE.match(canale) and not confirmed and not ev.get("_live"):
            drop_reasons["replay_heavy_no_fixture"] += 1
            continue
        if sport in MATCH_SPORTS and not pair and not is_special_multi and not re.search(r"\b(?:red\s*zone|diretta\s+gol|crunch\s*time)\b", txt_check, re.I):
            drop_reasons["match_sport_no_pair"] += 1
            continue
        ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
        ev["evento"] = _clean_ev_title(traduci_evento_it(ev.get("evento", ""), is_cricket=(sport == "Cricket")))
        puliti.append(ev)

    puliti = _risolvi_multiplex_e_conflitti(puliti)
    LAST_DROP_TOP.clear()
    LAST_DROP_TOP.update(dict(drop_reasons.most_common(12)))
    print(f"🛡️ Anti-repliche (3gg): tenuti {len(puliti)} / {len(tutti)} | scarti: {dict(LAST_DROP_TOP)}")
    return puliti


def deduplica(eventi, manuali=None):
    manual_ids = {id(m) for m in (manuali or [])}
    seen, puliti, confirmed_only = set(), [], []
    ordinati = sorted(eventi, key=lambda x: (0 if id(x) in manual_ids else (1 if x.get("_fx_confirmed") else 2), x.get("data", ""), x.get("ora", ""), x.get("canale", "")))
    for ev in ordinati:
        pair = _extract_pair_safe(ev.get("evento", ""))
        k = (ev.get("data", ""), ev.get("paese", ""), ev.get("canale", "").lower(), ev.get("sport", ""), pair or re.sub(r"[^a-z0-9]", "", ev.get("evento", "").lower())[:48])
        if k in seen:
            continue
        seen.add(k)
        is_conf = bool(ev.get("_fx_confirmed")) or id(ev) in manual_ids
        extra_note = ev.get("_extra_note", "")
        for kp in [kp for kp in ev if kp.startswith("_")]:
            ev.pop(kp, None)
        ev["descrizione"] = genera_descrizione_evento(ev, extra_note=extra_note)
        puliti.append(ev)
        if is_conf:
            confirmed_only.append(ev)
    puliti.sort(key=lambda x: (x.get("data", ""), x.get("ora", ""), x.get("paese", ""), x.get("canale", "")))
    return puliti, confirmed_only


def carica_oggi_passati(real_fixtures, hidden_rules=None):
    oggi_str, ora_now, out = NOW.strftime("%Y-%m-%d"), NOW.strftime("%H:%M"), []
    valid_pairs = {(fx.get("sport", ""), tuple(sorted(_canon_team(x) for x in pk))) for fx in real_fixtures if fx.get("comp") != "__EXCLUDED__" and fx["dt"].strftime("%Y-%m-%d") == oggi_str for pk in fx.get("keys_list", [])}
    if os.path.exists("eventi.json"):
        try:
            with open("eventi.json", "r", encoding="utf-8") as f:
                for ev in json.load(f):
                    if ev.get("data") != oggi_str or ev.get("ora", "99:99") >= ora_now or ev.get("sport") == "Programmi & Magazine" or _is_hidden_by_box(ev, hidden_rules):
                        continue
                    p = _extract_pair_safe(ev.get("evento", ""))
                    if p and (ev.get("sport", ""), p) in valid_pairs:
                        ev["_live"], ev["_fx_confirmed"] = True, True
                        out.append(ev)
        except Exception:
            pass
    return out


def genera_serie_b_it(real_fixtures):
    return [{"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": "Serie BKT", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "DAZN IT", "link": "https://www.dazn.com/it-IT/home", "tipo": "pay", "_live": True, "_fx_confirmed": True, "_extra_note": fx.get("extra_note", "")} for fx in real_fixtures if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") == "Serie BKT"]


def genera_disney_it(real_fixtures):
    espn_nets = {"ABC", "ESPN", "ESPN2", "ESPNU", "ESPN+", "ACC", "SECN"}
    return [{"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": fx["comp"], "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "Disney+ IT", "link": "https://www.disneyplus.com/", "tipo": "pay", "_live": True, "_fx_confirmed": True, "_extra_note": fx.get("extra_note", "")} for fx in real_fixtures if MIN_DT <= fx["dt"] <= MAX_DT and (fx.get("comp") == "NHL" or (fx.get("sport") == "College Football" and (fx.get("nets", set()) & espn_nets)))]


def genera_nba_nfl_completi(real_fixtures):
    out, seen = [], set()

    def _add(fx, paese, canale, link, tipo):
        d_s, o_s, tit = fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), f"{fx['t1']} - {fx['t2']}"
        k = (d_s, o_s, paese, canale, tit.lower())
        if k not in seen:
            seen.add(k)
            out.append({"data": d_s, "ora": o_s, "sport": fx["sport"], "competizione": f"{fx['comp']} • {fx['round']}" if fx.get("round") else fx["comp"], "evento": tit, "paese": paese, "canale": canale, "link": link, "tipo": tipo, "_live": True, "_fx_confirmed": True, "_extra_note": fx.get("extra_note", "")})

    for fx in real_fixtures:
        if not fx.get("dt") or not (MIN_DT <= fx["dt"] <= MAX_DT) or not fx.get("t1") or not fx.get("t2"):
            continue
        nets_u = {str(n).upper() for n in (fx.get("nets") or set())}
        if fx.get("comp") == "NBA":
            for net_k, ch, lk, tp in (("ABC", "ABC", "https://abc.com/", "free"), ("NBC", "NBC", "https://www.nbcsports.com/", "free"), ("ESPN", "ESPN", "https://www.espn.com/watch/", "pay"), ("ESPN2", "ESPN2", "https://www.espn.com/watch/", "pay"), ("TNT", "TNT", "https://www.tntdrama.com/", "pay"), ("PEACOCK", "Peacock", "https://www.peacocktv.com/sports", "pay"), ("NBA TV", "NBA TV", "https://www.nba.com/watch/nbatv", "pay")):
                if net_k in nets_u:
                    _add(fx, "USA", ch, lk, tp)
            _add(fx, "Italia", "NBA League Pass", "https://www.nba.com/watch/league-pass-stream", "pay")
        elif fx.get("comp") == "NFL":
            if any("NETFLIX" in n for n in nets_u):
                _add(fx, "Italia", "Netflix", "https://www.netflix.com/", "pay")
            if any("PRIME" in n or "AMAZON" in n for n in nets_u):
                _add(fx, "Italia", "Prime Video IT", "https://www.primevideo.com/", "pay")
            for net_k, ch, lk, tp in (("FOX", "FOX", "https://www.foxsports.com/", "free"), ("CBS", "CBS", "https://www.cbssports.com/", "free"), ("NBC", "NBC", "https://www.nbcsports.com/", "free"), ("ABC", "ABC", "https://abc.com/", "free"), ("ESPN", "ESPN", "https://www.espn.com/watch/", "pay")):
                if net_k in nets_u:
                    _add(fx, "USA", ch, lk, tp)
            if any("NFL" in n for n in nets_u):
                _add(fx, "USA", "NFL Network", "https://www.nfl.com/network/", "pay")
            _add(fx, "Italia", "DAZN NFL Game Pass", "https://www.dazn.com/it-IT/home", "pay")
    print(f"🏀🏈 Generati NBA/NFL completi (3gg): {len(out)} slot")
    return out


def genera_mondiale_volley_e_wbd_3gg(real_fixtures):
    return []


def main():
    t0 = time.monotonic()
    manuali, hidden_rules = carica_manuali()
    past_history = carica_storico_match()
    real_fixtures = scarica_calendari_reali()
    it_events, tv8_differite, tv8_dirette, it_dates = scarica_guide_italiane(real_fixtures)
    uk_events, uk_fx = scarica_uk_live_sources()
    real_fixtures = real_fixtures + uk_fx
    oggi_passati = carica_oggi_passati(real_fixtures, hidden_rules=hidden_rules)
    epg_eventi = scarica_epg_paesi(tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, it_events=it_events, it_dates=it_dates)
    fm_evs = scarica_fotmob_multi_e_livesoccertv(real_fixtures)
    yt_evs = scarica_youtube_streams()
    icc_evs = scarica_icc_tv_cricket(real_fixtures)

    tutti = (
        it_events + scarica_raiplay_sport() + uk_events + scarica_destination_calcio(real_fixtures)
        + scarica_dazn_free_multi(real_fixtures) + scarica_cbc_sports_ca() + scarica_yahoo_sports_euroleague(real_fixtures)
        + genera_serie_b_it(real_fixtures) + genera_disney_it(real_fixtures) + genera_nba_nfl_completi(real_fixtures)
        + genera_mondiale_volley_e_wbd_3gg(real_fixtures) + scarica_plus_fifa_free(real_fixtures)
        + scarica_livesportsontv_usa_canada(real_fixtures) + fm_evs + scarica_worldsoccertalk_usa(real_fixtures)
        + scarica_xsports_br() + scarica_futebolnatv_br() + scarica_auvaromaia_br() + epg_eventi
        + scarica_digisport_ro_online() + scarica_rsi_play() + scarica_rtp_play() + scarica_rtve_play(real_fixtures)
        + scarica_francia_tv() + scarica_turchia_tv(real_fixtures) + scarica_ct_sport_cz() + scarica_orf_sport_at()
        + scarica_ertflix_gr() + scarica_suspilne_sport_ua() + scarica_albania_sport() + scarica_arena_sport_ufficiale()
        + scarica_sudafrica_free(real_fixtures) + scarica_centroamerica_free(real_fixtures)
        + icc_evs + yt_evs + oggi_passati + manuali
    )
    tutti_live = filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=it_events, tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, past_history=past_history, hidden_rules=hidden_rules)
    finali, confirmed_only = deduplica(tutti_live, manuali)
    salva_storico_match(real_fixtures, confirmed_only, past_history=past_history)

    winter_cnt = sum(1 for e in finali if e.get("sport") in WINTER_SPORTS_GLOBAL)
    nba_cnt = len({(e["data"], _extract_pair_safe(e["evento"])) for e in finali if e.get("sport") == "NBA"})
    nfl_cnt = len({(e["data"], _extract_pair_safe(e["evento"])) for e in finali if e.get("sport") == "Football Americano"})
    if finali:
        with open("eventi.json", "w", encoding="utf-8") as f:
            json.dump(finali, f, ensure_ascii=False, indent=2)
        with open("meta.json", "w", encoding="utf-8") as f:
            json.dump({
                "ultimo_aggiornamento": NOW.strftime("%d/%m/%Y alle %H:%M"),
                "totale_eventi": len(finali),
                "salute_fonti": {
                    "calendari_base": len(real_fixtures), **LAST_IT_STATS, "epg": len(epg_eventi),
                    "fotmob_livesoccer": len(fm_evs), "youtube": len(yt_evs), "icc_tv": len(icc_evs),
                    "sport_invernali_finali": winter_cnt, "nba_unici_3gg": nba_cnt, "nfl_unici_3gg": nfl_cnt,
                    "scarti_top": LAST_DROP_TOP, "durata_sec": round(time.monotonic() - t0, 1),
                },
            }, f, ensure_ascii=False, indent=2)
        print(f"🎉 Salvati {len(finali)} eventi (3gg) in eventi.json (NBA:{nba_cnt}, NFL:{nfl_cnt}, Invernali:{winter_cnt}) in {time.monotonic() - t0:.1f}s!")


if __name__ == "__main__":
    main()
