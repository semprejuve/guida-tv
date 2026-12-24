import concurrent.futures
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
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
    scarica_df1_de,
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
    scarica_footyassist_backup,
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
    "Slittino", "Biathlon & Fondo", "Pattinaggio",
}
ALLOWED_PAY_COUNTRIES = {
    "Italia", "Germania", "Francia", "Inghilterra", "Spagna", "USA",
    "Romania", "Portogallo", "Polonia", "Turchia", "Rep. Ceca",
    "Serbia", "Croazia", "Bosnia", "Albania", "Grecia", "Bulgaria", "Danimarca",
}
SKIP_EPG_COUNTRIES = {"Emirati Arabi"}
FORCE_PAY_CHANNELS_RE = re.compile(r"\b(?:tv\s*6\s*(?:lt|lietuva)|tv6\s+lt)\b", re.I)

# Canali esteri pieni di repliche 24/7 senza tag affidabili -> richiedono match su calendario reale o tag LIVE verificato
REPLAY_HEAVY_CHANS_RE = re.compile(
    r"^(?:magenta\s*sport\s*\d+|sport\s*tv\s*[23]|sport\s+en\s+france|"
    r"sky\s*sport\s*mix\s*de|orf\s*sport\s*\+|dazn\s*laliga(?:\s*2)?)$",
    re.I,
)

STREAMING_MULTI_CHANS = {
    "NOW", "DAZN IT", "Discovery+", "HBO Max IT", "Prime Video IT", "Disney+ IT",
    "Ligue 1+", "Canal+", "RTL", "BBC iPlayer", "Prime Video UK", "CBC Sports (Stream)",
    "CBC Gem", "RaiPlay", "Tubi MX", "Tubi Centroamérica", "ESPN", "ESPN2",
    "Peacock", "ABEMA", "TVer", "ZEE5", "tabii", "ViX", "WAVES",
}
NON_SPORT_EPG_CHANNELS = {"20 mediaset", "e.tv", "rete 4", "iris", "cine34", "la5"}

# Repliche / sintesi / programmi / documentari / leak commentatori (multilingua + greco!)
HARD_REPLAY_RE = re.compile(
    r"\b(?:zv\.?|zeitversetzt|hl\.?\s+|highlights?|highlighty|features?|helden|world\s+record|"
    r"look\s+ahead|wraparound|big\s+bang\s+theory|teorema\s+del\s+football|"
    r"winning\s+moments|greatest\s+spells|ben\s+stokes\s+special|jimmy\s+anderson|"
    r"nba\s+tip\s*[-–—]?\s*off|sky\s+calcio\s+club|la\s+visione\s+di\s+orsato|"
    r"pi[ùu]\s+di\s+una\s+promessa|luigi\s+suigo|nhl[\s-]*sirkus|swimming\s+lessons|tralala|"
    r"action\s+adventure|movies?\b|films?\b|replay|re-?run|reruns?|re-?live|re-?air|"
    r"replic[ah]e?|differita|encores?|on\s*demand|gegner|zo\s+z[áa]znamu|z[áa]znam\w*|repr[íi]za|"
    r"sest[řr]ih\w*|rediffusion|redif\b|r[ée]sum[ée]|reprise|en\s+diff[ée]r[ée]|"
    r"wiederholung|zusammenfassung|powt[óo]rka|skr[óo]t\w*|"
    r"herhaling\w*|samenvatting|ism[ée]tl[ée]s|[öo]sszefoglal[óo]|"
    r"tekrar\w*|[öo]zet\w*|reluare|rezumat|repetici[óo]n|diferido|resumen|compacto|repeti[çc][ãa]o|"
    r"επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|αρχε[ίι]ο|"
    r"crouchy\s+(?:and|vs\.?)\s+cole|crouch\s+v\.?\s+cole|ebony\s+rainford[- ]*brent|my\s+icon\b|"
    r"carsten\s+fu[ßs]{1,2}|\bexperte\b|taktik\s*[-–—]\s*fans|tactical\s+feed|pub\s*[-–—]\s*feeling|"
    r"speciale\s+(?:il\s+202\d\s+)?atletica|una\s+stagione\s+da|oltre\s+l['’]oro|la\s+forza\s+dell['’]acqua|"
    r"jovens\s+talentos|eliminat[óo]rias.*ribeira\s+grande|إعادة|ملخص)\b",
    re.I,
)

BR_BASKET_EXCL_RE = re.compile(
    r"\b(?:nbb|novo\s+basquete\s+brasil|bras[ií]lia\s*[-–—]\s*sesi\s*bauru|sesi\s+bauru|"
    r"bauru\s*[-–—]\s*bras[ií]lia|unifacisa|paulistano\s+basquete|franca\s+basquete|"
    r"pinheiros\s+basquete|minas\s+t[êe]nis\s+clube)\b",
    re.I,
)
EG_COMP_EXCL_RE = re.compile(
    r"\b(?:abo\s+qir\s+semad|abu\s+qir\s+semad)\b",
    re.I,
)
UAE_EXCL_RE = re.compile(
    r"\b(?:uae\s+pro\s+league|adnoc\s+pro\s+league|arabian\s+gulf\s+league|emirati\s+arabi|"
    r"hatta\s*[-–—]\s*dubai|dubai\s+united|ajman\s*[-–—]\s*al[- ]?wasl|al[- ]?wasl\s*[-–—]\s*ajman|"
    r"al[- ]?ittihad\s+kalba|bani\s*yas|abu\s+dhabi\s+sports|\bad\s+sports\s*[1234]?\b)\b",
    re.I,
)

# Correttori classificazione sport (Basket BCL / FIBA Europe Cup — ABA League 1/2 esclusa!)
BASKET_COMP_EXPLICIT_RE = re.compile(
    r"\b(?:basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|"
    r"fiba\s+europe\s+cup|eurocup\s+basketball)\b",
    re.I,
)
BASKET_CLUBS_STRONG_RE = re.compile(
    r"\b(?:gence\s*bc|gəncə|kolossos|rilski\s+sportist|coretec\s+oostende|filou\s+oostende|"
    r"bc\s+oostende|szolnoki|olajb[áa]ny[áa]sz|zastal\s+zielona|zielona\s+g[óo]ra|"
    r"w[üu]rzburg\s+baskets|tartu\s*[-–—]\s*w[üu]rzburg|mzt\s+skopje|dziki\s+warszawa|"
    r"patrioti\s+levice|alba\s+berlin\w*|veolia\s+towers|bamberg|baberg|peristeri|"
    r"sabah\s+bc|rytas\s+vilnius|landau\s+lions|landau\b|bc\s+vienna|nitra\s+blue\s+wings|"
    r"lokomotiv\s+plovdiv|cibona|tsibona|cholet\s+basket|"
    r"nanterre\s+92|telekom\s+baskets|hamburg\s+towers|ratiopharm\s+ulm|mhp\s+riesen|"
    r"niners\s+chemnitz|unicaja\s+baloncesto|lenovo\s+tenerife|tenerifi|baxi\s+manresa|"
    r"antwerp\s+giants|adverp\s+tzaiads|fenerbachtse|bachtsesechir)\b",
    re.I,
)
BASKET_MULTISPORT_PAIR_RE = re.compile(
    r"(?:galatasaray.{0,25}(?:cibona|tsibona)|(?:cibona|tsibona).{0,25}galatasaray|"
    r"landau.{0,25}benfica|benfica.{0,25}landau|"
    r"neft[cç]h?i.{0,25}lokomotiv|lokomotiv.{0,25}neft[cç]h?i|"
    r"benfica.{0,25}basket|galatasaray.{0,25}basket|sporting.{0,25}basket|porto.{0,25}basket)",
    re.I,
)
BASKET_CLUBS_RE = re.compile(
    r"(?:" + BASKET_COMP_EXPLICIT_RE.pattern + "|" + BASKET_CLUBS_STRONG_RE.pattern + "|" + BASKET_MULTISPORT_PAIR_RE.pattern + r")",
    re.I,
)
BBL_GERMAN_BASKET_RE = re.compile(
    r"\b(?:alba\s+berlin\w*|veolia\s+towers|hamburg\s+towers|bayern\s+m[üu]nchen.*basket|"
    r"ratiopharm\s+ulm|ludwigsburg|bonn.*basket|chemnitz|oldenburg|braunschweig.*basket)\b",
    re.I,
)
FIBA_EUROPE_CUP_RE = re.compile(
    r"\b(?:fiba\s+europe\s+cup|landau|bc\s+vienna|nitra\s+blue\s+wings|neft[cç]h?i|lokomotiv\s+plovdiv|"
    r"gence|gəncə|rilski|szolnoki|olajb|zastal|zielona|dziki|levice|tartu|coretec|filou|oostende)\b",
    re.I,
)
AFL_RE = re.compile(
    r"\b(?:fremantle\s+dockers|brisbane\s+lions|collingwood|carlton\s+blues|geelong\s+cats|"
    r"hawthorn\s+hawks|sydney\s+swans|west\s+coast\s+eagles|richmond\s+tigers|essendon|"
    r"port\s+adelaide|adelaide\s+crows|st\s+kilda|western\s+bulldogs|gws\s+giants|afl\b)\b",
    re.I,
)
CX_TROFEE_RE = re.compile(
    r"\b(?:x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout|veldrijden|superprestige|exact\s+cross|ciclo[\s-]*cross|cyclo[\s-]*cross)\b",
    re.I,
)
PALLAMANO_IT_RE = re.compile(
    r"\b(?:cassano\s+magnago|albatro\s+siracusa|jomi\s+salerno|erice\s*[-–—]\s*jomi\s+salerno|"
    r"handball\s+erice|pallamano|brixen.*pallamano|fasano.*pallamano|bolzano.*pallamano)\b",
    re.I,
)
WINTER_PLACEHOLDER_RE = re.compile(
    r"^(?:sci\s+alpino(?:\s+(?:uomini|donne))?|snowboard(?:\s+(?:uomini|donne))?|"
    r"biathlon\s*(?:&|e)?\s*fondo|biathlon|sci\s+di\s+fondo|pattinaggio(?:\s+di\s+figura(?:\s+(?:uomini|donne))?)?|"
    r"sci\s+freestyle|slittino|bob(?:\s*&\s*skeleton)?)$",
    re.I,
)
NIGHT_SLALOM_VENUES_RE = re.compile(
    r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre|courchevel|flachau|schladming)\b",
    re.I,
)
ASIAN_WINTER_VENUES_RE = re.compile(
    r"\b(?:chongqing|pechino|beijing|peking|pekinie|cina|china|snow\s+ruyi|zhangjiakou|chongli|secret\s+garden|mylin|harbin|shanghai|sapporo|giappone|japan|corea|korea|pyeongchang|yanqing)\b",
    re.I,
)
NA_WINTER_VENUES_RE = re.compile(
    r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper(?:\s+mountain)?|lake\s+placid|lake\s+louise|park\s+city|whistler|salt\s+lake|milwaukee|sun\s+valley|nakiska|craigleith|breckenridge|snowmass|calgary|vermont)\b",
    re.I,
)
WINTER_KNOWN_VENUES = (
    "sölden", "solden", "levi", "gurgl", "beaver creek", "killington", "tremblant",
    "copper mountain", "aspen", "sun valley", "lake louise", "val d'isère", "val disere",
    "val gardena", "alta badia", "courchevel", "madonna di campiglio", "bormio",
    "semmering", "kranjska gora", "zagreb", "adelboden", "wengen", "kitzbühel", "kitzbuhel",
    "schladming", "cortina", "san candido", "innsbruck", "igls", "dobbiaco", "toblach",
    "val di fiemme", "davos", "ramsau", "engelberg", "oberstdorf", "garmisch",
    "bischofshofen", "titisee-neustadt", "titisee", "kontiolahti", "hochfilzen",
    "le grand-bornand", "annecy", "oberhof", "ruhpolding", "anterselva", "antholz",
    "pokljuka", "lenzerheide", "crans-montana", "st. moritz", "sestriere", "kronplatz",
    "flachau", "kvitfjell", "königssee", "konigssee", "sigulda", "altenberg", "winterberg",
    "lillehammer", "ruka", "lahti", "oslo", "holmenkollen", "falun",
    "trondheim", "tour de ski", "chongli", "zhangjiakou", "sapporo", "pyeongchang",
)
PRESHOW_RE = re.compile(
    r"\b(?:pre-?partita|post-?partita|pre-?gara|post-?gara|pre-?show|pre-?game|post-?game|"
    r"aspettando|avvicinamento|countdown|avant-?match|vorbericht\w*|nachbericht\w*|"
    r"buildup|build-up|warm-?up|grid\s+walk|paddock)\b",
    re.I,
)
OPEN_EPG_FALLBACKS = {
    "Turchia": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
}
_EPG_LOCAL = threading.local()
_EPGSHARE_SEM = threading.Semaphore(8)

LAST_WINTER_FX_DAYS = set()
LAST_WINTER_DAY_VENUES = {}
LAST_WINTER_DAY_SUBDISCS = {}


def _get_epg_session():
    s = getattr(_EPG_LOCAL, "sess", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0"})
        _EPG_LOCAL.sess = s
    return s


def _clean_ch_name(name):
    s = re.sub(r"^\s*\[[^\]]+\]\s*", "", name or "").strip()
    return re.sub(r"^(?:IT|DE|FR|ES|UK|DK|FI|NL|NO|PL|SE|CH):\s*", "", s, flags=re.I).strip()


def _clean_ev_title(s):
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", (s or "").strip(), flags=re.I)
    s = re.sub(r"^\s*[•·\-–—]+\s*", "", s)
    s = re.sub(r"^\s*\(([^()]+)\)\s*$", r"\1", s)
    s = re.sub(r"^\s*(?:le\s+semifinali|maschile|femminile|live:?|diretta:?)\s+", "", s, flags=re.I)
    s = re.sub(r"^\s*ball\s+uomini\s+", "", s, flags=re.I)
    s = re.sub(r",\s*(?:Basket|Ko[šs]arka|Fudbal|Nogomet|Rukomet|Odbojka|Tenis|Vaterpolo|Hokej)\s*$", "", s, flags=re.I)
    s = re.sub(r"\bGummerbasch\b", "Gummersbach", s, flags=re.I)
    s = re.sub(r"\bZ[öo]ld[-\s]?foki[-\s]?szigetek\b", "Capo Verde", s, flags=re.I)
    s = re.sub(r"\bTyskland\b", "Germania", s, flags=re.I)
    s = re.sub(r"\bArgent[íi]na\b", "Argentina", s, flags=re.I)
    s = re.sub(r"\bAlg[ée]ria\b", "Algeria", s, flags=re.I)
    s = re.sub(r"\bPro\s+Recco\s+Waterpolo\b", "Pro Recco", s, flags=re.I)
    s = re.sub(r"\bUemraniyespor\b", "Ümraniyespor", s, flags=re.I)
    s = re.sub(r"\bGence\s+BC\b", "Gəncə BC", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _is_foreign_domestic(ch_name, paese):
    low = (ch_name or "").lower()
    return any(home != paese and not (paese or "").startswith(home) and re.search(pat, low) for home, pat in CROSS_BORDER_DOMESTIC_RE.items())


def _fix_legacy_basket_sport(comp="", evento=""):
    txt = re.sub(r"basket\s*&\s*nba", " ", f"{comp or ''} {evento or ''}".lower())
    return "NBA" if re.search(r"\bnba\b", txt) else "Basket"


def _extract_winter_venue_tokens(txt):
    low = (txt or "").lower()
    return {v for v in WINTER_KNOWN_VENUES if v in low}


def _winter_subdisc(txt):
    low = (txt or "").lower()
    if re.search(r"combinata\s+nordica|nordic\s+combined|nordische\s+kombination", low):
        return "nordic_comb"
    if re.search(r"salto\s+con\s+gli\s+sci|ski\s+jump|skispringen", low):
        return "ski_jump"
    if "biathlon" in low:
        return "biathlon"
    if re.search(r"sci\s+di\s+fondo|cross[- ]?country|langlauf|ski\s+classics", low):
        return "xc"
    if re.search(r"short\s+track", low):
        return "short_track"
    if re.search(r"speed\s+skating|velocit[àa]", low):
        return "speed_skating"
    if re.search(r"figura|figure\s+skating|eiskunstlauf", low):
        return "figure_skating"
    if re.search(r"slittino|luge|rodeln", low):
        return "luge"
    if re.search(r"skeleton", low):
        return "skeleton"
    if re.search(r"\bbob\b|monobob|bobsleigh", low):
        return "bob"
    if re.search(r"snowboard", low):
        return "snowboard"
    if re.search(r"freestyle|skicross|ski\s+cross|moguls|halfpipe|slopestyle|big\s+air|aerials", low):
        return "freestyle"
    if re.search(r"slalom|gigante|super-?g|discesa|downhill|abfahrt|alpine|sci\s+alpino", low):
        return "alpine"
    return ""


def _fix_night_slalom_title_and_run(tit, low, dt):
    if not dt or not NIGHT_SLALOM_VENUES_RE.search(low):
        return tit
    m_camp = re.search(r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre)\b", low)
    if m_camp:
        run_lbl = "1ª Manche" if dt.hour < 19 else "2ª Manche"
        return f"Slalom Uomini ({run_lbl}) - Madonna di Campiglio"
    if "courchevel" in low and "slalom" in low:
        run_lbl = "1ª Manche" if dt.hour < 19 else "2ª Manche"
        return f"Slalom Donne ({run_lbl}) - Courchevel"
    if "flachau" in low and "slalom" in low:
        run_lbl = "1ª Manche" if dt.hour < 19 else "2ª Manche"
        return f"Slalom Donne ({run_lbl}) - Flachau"
    if "schladming" in low and "slalom" in low:
        run_lbl = "1ª Manche" if dt.hour < 19 else "2ª Manche"
        return f"Slalom Uomini ({run_lbl}) - Schladming"
    return tit


def carica_storico_match():
    past_items = []
    if not os.path.exists(STORICO_FILE):
        return past_items
    # FIX: alzato da 14 a 60 giorni per bloccare repliche di finali recenti (es. Libertadores 26gg, Sudamericana 33gg!)
    cutoff = MIN_DT - timedelta(days=60)
    try:
        with open(STORICO_FILE, "r", encoding="utf-8") as f:
            for item in json.load(f):
                try:
                    dt = datetime.strptime(f"{item['data']} {item['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
                    if cutoff <= dt <= MAX_DT and item.get("pair"):
                        sp = item.get("sport", "")
                        if sp == "Basket & NBA":
                            sp = _fix_legacy_basket_sport(item.get("comp", ""), " ".join(item.get("pair") or []))
                        past_items.append({"dt": dt, "sport": sp, "pair": tuple(item["pair"]), "comp": item.get("comp", "")})
                except Exception:
                    pass
        print(f"🗄️ Caricati {len(past_items)} match dallo storico anti-repliche (60 gg)")
    except Exception as e:
        print(f"⚠️ Errore lettura {STORICO_FILE}: {e}")
    return past_items


def salva_storico_match(real_fixtures, finali, past_history=None):
    cutoff = MIN_DT - timedelta(days=60)
    seen, out = set(), []

    def add_rec(dt_ev, sp, pair_t, comp=""):
        if not dt_ev or not sp or not pair_t or len(pair_t) != 2 or dt_ev < cutoff or dt_ev > MAX_DT:
            return
        k = (dt_ev.strftime("%Y-%m-%d"), sp, tuple(sorted(pair_t)))
        if k in seen:
            return
        seen.add(k)
        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sp, "pair": list(k[2]), "comp": comp})

    for item in (past_history or []):
        add_rec(item["dt"], item["sport"], item["pair"], item.get("comp", ""))
    for fx in real_fixtures:
        if fx.get("sport") and fx.get("keys_list") and fx.get("comp") != "__EXCLUDED__":
            add_rec(fx["dt"], fx["sport"], fx["keys_list"][0], fx.get("comp", ""))
    # Salva dallo scraped solo gli eventi già iniziati/passati (mai inquinare con date future non confermate)
    for ev in finali:
        p = extract_team_pair_py(ev.get("evento", ""))
        if p and ev.get("sport"):
            try:
                dt_ev = datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
            except Exception:
                continue
            if dt_ev <= NOW:
                add_rec(dt_ev, ev["sport"], p, ev.get("competizione", ""))
    try:
        with open(STORICO_FILE, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ Errore salvataggio {STORICO_FILE}: {e}")


def _parse_ics_volley_events(ics_text, comp_lbl, start_ref):
    out = []
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text or "")
    for blk in unfolded.split("BEGIN:VEVENT")[1:]:
        body = blk.split("END:VEVENT")[0]
        m_dt = re.search(r"DTSTART(?:;([^:\r\n]+))?:([0-9]{8}(?:T[0-9]{6}Z?)?)", body)
        m_sum = re.search(r"SUMMARY(?:;[^:\r\n]+)?:([^\r\n]+)", body)
        if not m_dt or not m_sum:
            continue
        raw_dt, params = m_dt.group(2), m_dt.group(1) or ""
        try:
            if "T" in raw_dt:
                if raw_dt.endswith("Z"):
                    dt_v = datetime.strptime(raw_dt, "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC")).astimezone(ROME_TZ)
                else:
                    m_tz = re.search(r"TZID=([^;:]+)", params)
                    tz_o = ZoneInfo(m_tz.group(1)) if m_tz else ROME_TZ
                    dt_v = datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=tz_o).astimezone(ROME_TZ)
            else:
                continue
        except Exception:
            continue
        if not (start_ref <= dt_v <= MAX_DT):
            continue
        summary = m_sum.group(1).replace("\\,", ",").replace("\\;", ";").strip()
        m_vs = re.split(r"\s*(?:[-–—]|\bvs\.?\b|\bv\.?\b)\s*", summary, maxsplit=1)
        if len(m_vs) != 2:
            continue
        t1, t2 = traduci_squadra_it(m_vs[0].strip()), traduci_squadra_it(m_vs[1].strip())
        k1, k2 = norm_team_py(t1), norm_team_py(t2)
        if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
            m_desc = re.search(r"DESCRIPTION(?:;[^:\r\n]+)?:([^\r\n]+)", body)
            rnd = estrai_fase_it(m_desc.group(1) if m_desc else summary, "Pallavolo")
            out.append({
                "dt": dt_v, "sport": "Pallavolo", "comp": comp_lbl, "t1": t1, "t2": t2,
                "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": rnd,
            })
    return out


def _scarica_calendari_volley(start_ref):
    out, seen_v = [], set()
    mesi_it = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    def add_v(dt_v, comp_v, t1, t2, round_v=""):
        if not dt_v or not (start_ref <= dt_v <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_v.strftime("%Y-%m-%d %H:%M"), comp_v, pair)
        if uk not in seen_v:
            seen_v.add(uk)
            out.append({"dt": dt_v, "sport": "Pallavolo", "comp": comp_v, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set(), "round": round_v})

    try:
        r_ics = http_get("https://calendar.google.com/calendar/ical/7nqd1t2thot1erft82077v19ac@group.calendar.google.com/public/basic.ics", timeout=12)
        if r_ics.status_code == 200 and "BEGIN:VCALENDAR" in r_ics.text:
            for item in _parse_ics_volley_events(r_ics.text, "SuperLega", start_ref):
                add_v(item["dt"], item["comp"], item["t1"], item["t2"], item.get("round", ""))
    except Exception as e:
        print(f"⚠️ [Volley/ICS SuperLega] {type(e).__name__}: {e}")

    lv_pages = (
        ("https://www.legavolley.it/calendario/", "SuperLega"),
        ("https://www.lvf.sport/calendario/", "Serie A1 Femminile"),
        ("https://www.lvf.sport/coppa-italia/", "Coppa Italia Femminile"),
        ("https://www.legavolleyfemminile.it/calendario/", "Serie A1 Femminile"),
    )
    for lv_url, lv_comp in lv_pages:
        try:
            r = http_get(lv_url, timeout=12, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ [Volley/{lv_comp}] HTTP {r.status_code} ({lv_url})")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date, cur_round = NOW.date(), ""
            for i, ln in enumerate(lines):
                r_chk = estrai_fase_it(ln, "Pallavolo")
                if r_chk and len(ln) < 55:
                    cur_round = r_chk
                md = re.search(r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)", ln.lower())
                if md:
                    try:
                        cur_date = datetime(int(md.group(3)), mesi_it[md.group(2)], int(md.group(1))).date()
                    except Exception:
                        pass
                mt = re.search(r"\b(?:ore\s+)?(\d{1,2})[.:](\d{2})\b", ln.lower())
                if mt and i >= 2:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if 10 <= hh <= 23 and 0 <= mm <= 59:
                        ctx_blk = " ".join(lines[max(0, i - 3):min(len(lines), i + 2)])
                        m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,35})\s*(?:0\s*[-–]\s*0|[-–—]|vs\.?)\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,35})", ctx_blk)
                        if m_vs:
                            add_v(datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ), lv_comp, m_vs.group(1), m_vs.group(2), cur_round)
        except Exception as e:
            print(f"⚠️ [Volley/{lv_comp}] {type(e).__name__}: {e}")

    for vw_slug, vw_comp in (("club-world-championship-women", "Mondiale per Club Femminile"), ("club-world-championship-men", "Mondiale per Club Maschile")):
        try:
            rv = http_get(f"https://en.volleyballworld.com/volleyball/competitions/{vw_slug}/schedule/", timeout=12, impersonate=True)
            if rv.status_code != 200:
                continue
            lines_vw = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(rv.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines_vw):
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", ln.lower())
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(2)]
                    cur_d = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and 1 <= i and i + 1 < len(lines_vw):
                    t1, t2 = lines_vw[i - 1], lines_vw[i + 1]
                    if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|match", f"{t1} {t2}".lower()):
                        add_v(datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ), vw_comp, t1, t2)
        except Exception as e:
            print(f"⚠️ [VolleyWorld/{vw_slug}] {type(e).__name__}: {e}")
    print(f"✅ Volley Calendari (ICS + Lega/LVF + VW): {len(out)} partite")
    return out


def _scarica_isu_speed_calendar(start_ref):
    out = []
    yr_s = NOW.year if NOW.month >= 7 else NOW.year - 1
    try:
        r = http_get(f"https://api.isuresults.eu/events/?season={yr_s}", timeout=12)
        if r.status_code != 200 or not r.text.strip().startswith(("[", "{")):
            return out
        data = r.json()
        events = data.get("results", data) if isinstance(data, dict) else data
        for ev in (events or []):
            if ev.get("isCancelled"):
                continue
            s_d = str(ev.get("start") or "")[:10]
            e_d = str(ev.get("end") or "")[:10]
            if not s_d or not e_d or e_d < start_ref.strftime("%Y-%m-%d") or s_d > MAX_DT.strftime("%Y-%m-%d"):
                continue
            venue = str(ev.get("place") or ev.get("name") or "").strip()
            comp_url = str(ev.get("competitionsUrl") or "").strip()
            if comp_url:
                try:
                    rc = http_get(comp_url, timeout=10)
                    if rc.status_code == 200 and rc.text.strip().startswith(("[", "{")):
                        cdata = rc.json()
                        comps = cdata.get("results", cdata) if isinstance(cdata, dict) else cdata
                        for c in (comps or []):
                            st_c = str(c.get("start") or c.get("startTime") or "").strip()
                            if not st_c:
                                continue
                            try:
                                dt_c = datetime.fromisoformat(st_c.replace("Z", "+00:00")).astimezone(ROME_TZ)
                                if start_ref <= dt_c <= MAX_DT:
                                    out.append({"dt": dt_c, "sport": "Pattinaggio", "comp": "Coppa del Mondo Speed Skating", "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": "", "venue": venue, "raw": f"ISU Speed Skating {venue} {c.get('title') or ''}"})
                            except Exception:
                                pass
                except Exception:
                    pass
            else:
                try:
                    dt_s = datetime.fromisoformat(f"{s_d}T12:00:00+00:00").astimezone(ROME_TZ)
                    out.append({"dt": dt_s, "sport": "Pattinaggio", "comp": "Coppa del Mondo Speed Skating", "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": "", "venue": venue})
                except Exception:
                    pass
    except Exception as e:
        print(f"⚠️ [ISU API] {type(e).__name__}: {e}")
    print(f"✅ ISU Speed Skating API: {len(out)} gare")
    return out


def _scarica_bcl_calendar(start_ref):
    out, seen_b = [], set()
    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    yr_s = NOW.year if NOW.month >= 8 else NOW.year - 1
    fiba_urls = (
        ("https://www.championsleague.basketball/en/games", "Basketball Champions League"),
        (f"https://www.fiba.basketball/en/events/fiba-europe-cup-{yr_s % 100:02d}-{(yr_s + 1) % 100:02d}/games", "FIBA Europe Cup"),
    )
    for url, comp_lbl in fiba_urls:
        try:
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ [{comp_lbl}] HTTP {r.status_code}")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", ln.lower())
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(2)]
                    cur_d = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and 1 <= i and i + 1 < len(lines):
                    t1, t2 = lines[i - 1], lines[i + 1]
                    if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|round|group|gmt|utc", f"{t1} {t2}".lower()):
                        dt_b = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                        if start_ref <= dt_b <= MAX_DT:
                            t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
                            k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                            if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
                                pair = tuple(sorted((k1, k2)))
                                uk = (dt_b.strftime("%Y-%m-%d"), comp_lbl, pair)
                                if uk not in seen_b:
                                    seen_b.add(uk)
                                    out.append({"dt": dt_b, "sport": "Basket", "comp": comp_lbl, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set(), "round": ""})
        except Exception as e:
            print(f"⚠️ [{comp_lbl}] {type(e).__name__}: {e}")
    print(f"✅ Basket FIBA (BCL + FIBA Europe Cup): {len(out)} partite")
    return out


def _scarica_biathlon_calendar(start_ref):
    out = []
    if biathlonresults is None:
        return out
    yr0 = NOW.year if NOW.month >= 8 else NOW.year - 1
    ibu_seas = f"{yr0 % 100:02d}{(yr0 + 1) % 100:02d}"
    try:
        for ev in (biathlonresults.events(ibu_seas, level=1) or []):
            ev_id = ev.get("EventId")
            ev_end, ev_start = str(ev.get("EndDate") or "")[:10], str(ev.get("StartDate") or "")[:10]
            if not ev_id or (ev_end and ev_end < start_ref.strftime("%Y-%m-%d")) or (ev_start and ev_start > MAX_DT.strftime("%Y-%m-%d")):
                continue
            venue = str(ev.get("ShortDescription") or ev.get("Organizer") or "")
            for comp in (biathlonresults.competitions(ev_id) or []):
                st_raw = str(comp.get("StartTime") or "").strip()
                if not st_raw:
                    continue
                try:
                    dt_b = datetime.fromisoformat(st_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if start_ref <= dt_b <= MAX_DT:
                        comp_desc = str(comp.get("ShortDescription") or comp.get("Description") or "").strip()
                        out.append({"dt": dt_b, "sport": "Biathlon & Fondo", "comp": "Coppa del Mondo Biathlon", "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": "", "venue": venue, "raw": f"Biathlon {comp_desc} {venue}".strip()})
                except Exception:
                    pass
    except Exception as e:
        print(f"⚠️ [Biathlon] {type(e).__name__}: {e}")
    return out


def _parse_euroleague_dt(dt_s, home_team=""):
    s = (dt_s or "").strip()
    if not s:
        return None
    if re.search(r"(?:Z|[+-]\d{2}:?\d{2})$", s):
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception:
            return None
    try:
        naive = datetime.fromisoformat(s[:19])
    except Exception:
        return None
    hl = (home_team or "").lower()
    tz_src = DUBAI_TZ if "dubai" in hl else (TR_TZ if any(k in hl for k in ("fenerbah", "efes", "besiktas", "beşiktaş", "turk telekom")) else (ATHENS_TZ if any(k in hl for k in ("panathinaikos", "olympiacos", "aris", "paok", "zalgiris", "maccabi", "hapoel")) else ROME_TZ))
    return naive.replace(tzinfo=tz_src).astimezone(ROME_TZ)


def _scarica_acb_calendar(start_ref):
    out, seen_acb = [], set()
    mesi_es = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}

    def _add_acb(dt_a, h_a, a_a, rnd=""):
        if not dt_a or not (start_ref <= dt_a <= MAX_DT):
            return
        h_a, a_a = (h_a or "").strip(), (a_a or "").strip()
        k1, k2 = norm_team_py(h_a), norm_team_py(a_a)
        if len(k1) < 3 or len(k2) < 3 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_a.strftime("%Y-%m-%d %H:%M"), pair)
        if uk not in seen_acb:
            seen_acb.add(uk)
            out.append({
                "dt": dt_a, "sport": "Basket", "comp": "Liga Endesa",
                "t1": traduci_squadra_it(h_a), "t2": traduci_squadra_it(a_a),
                "keys_list": [pair], "team_keys": {k1, k2}, "nets": set(), "round": rnd,
            })

    def _extract_team_name(obj):
        if isinstance(obj, str):
            return obj.strip()
        if isinstance(obj, dict):
            return str(obj.get("name") or obj.get("nombre") or obj.get("fullName") or obj.get("shortName") or obj.get("clubName") or "").strip()
        return ""

    def _walk_next_acb(obj):
        if isinstance(obj, dict):
            dt_raw = obj.get("date") or obj.get("matchDate") or obj.get("startDate") or obj.get("fecha") or obj.get("utcDate") or ""
            h_obj = obj.get("home") or obj.get("homeTeam") or obj.get("local") or obj.get("equipoLocal") or obj.get("teamA")
            a_obj = obj.get("away") or obj.get("awayTeam") or obj.get("visitor") or obj.get("equipoVisitante") or obj.get("teamB")
            if dt_raw and h_obj and a_obj:
                h_n, a_n = _extract_team_name(h_obj), _extract_team_name(a_obj)
                dt_a = None
                s_dt = str(dt_raw).strip()
                if "T" in s_dt:
                    try:
                        dt_a = datetime.fromisoformat(s_dt.replace("Z", "+00:00"))
                        dt_a = dt_a.replace(tzinfo=ROME_TZ) if dt_a.tzinfo is None else dt_a.astimezone(ROME_TZ)
                    except Exception:
                        dt_a = None
                else:
                    m_d = re.search(r"(\d{1,2})/(\d{1,2})/(202\d)", s_dt)
                    m_h = re.search(r"(\d{1,2}):(\d{2})", f"{s_dt} {obj.get('time') or obj.get('hora') or ''}")
                    if m_d and m_h:
                        try:
                            dt_a = datetime(int(m_d.group(3)), int(m_d.group(2)), int(m_d.group(1)), int(m_h.group(1)), int(m_h.group(2)), tzinfo=ROME_TZ)
                        except Exception:
                            dt_a = None
                if dt_a and h_n and a_n:
                    r_val = obj.get("round") or obj.get("matchday") or obj.get("jornada") or ""
                    rnd = f"{int(r_val)}ª Giornata" if str(r_val).isdigit() else (str(r_val).strip() if r_val and len(str(r_val)) < 25 else "")
                    _add_acb(dt_a, h_n, a_n, rnd)
            for v in obj.values():
                _walk_next_acb(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk_next_acb(v)

    for url in ("https://www.acb.com/calendario",):
        try:
            r_acb = http_get(url, timeout=14, impersonate=True)
            if r_acb.status_code != 200:
                print(f"⚠️ [ACB] HTTP {r_acb.status_code} ({url})")
                continue
            sp = BeautifulSoup(r_acb.text, "html.parser")
            nd = sp.find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                try:
                    _walk_next_acb(json.loads(nd.string))
                except Exception as e_nd:
                    print(f"⚠️ [ACB/__NEXT_DATA__] {type(e_nd).__name__}: {e_nd}")
            if not out:
                for blk in sp.find_all(["article", "tr", "div"]):
                    txt = re.sub(r"\s+", " ", blk.get_text(" | ", strip=True)).strip()
                    if not (18 <= len(txt) <= 220) or txt.count("|") > 12:
                        continue
                    md_a = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", txt)
                    mt_a = re.search(r"\b(\d{1,2}):(\d{2})\b", txt)
                    if not md_a or not mt_a:
                        continue
                    try:
                        dt_a = datetime(int(md_a.group(3)), int(md_a.group(2)), int(md_a.group(1)), int(mt_a.group(1)), int(mt_a.group(2)), tzinfo=ROME_TZ)
                    except Exception:
                        continue
                    parts = [p.strip() for p in txt.split("|") if p.strip() and not re.search(r"^\d+$|\d{1,2}/\d{1,2}/202\d|\d{1,2}:\d{2}|jornada|final|dazn|movistar|ver", p.lower())]
                    if len(parts) >= 2:
                        m_j = re.search(r"jornada\s+(\d{1,2})", txt.lower())
                        _add_acb(dt_a, parts[0], parts[1], f"{int(m_j.group(1))}ª Giornata" if m_j else "")
            if not out:
                lines_acb = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
                cur_d, cur_rnd = NOW.date(), ""
                for i, ln in enumerate(lines_acb):
                    m_j = re.search(r"\bjornada\s+(\d{1,2})\b", ln.lower())
                    if m_j and len(ln) < 30:
                        cur_rnd = f"{int(m_j.group(1))}ª Giornata"
                    md_a = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", ln)
                    md_es = re.search(r"\b(\d{1,2})\s+(?:de\s+)?(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)(?:\s+(?:de\s+)?(202\d))?\b", ln.lower())
                    if md_a:
                        cur_d = datetime(int(md_a.group(3)), int(md_a.group(2)), int(md_a.group(1))).date()
                        continue
                    if md_es:
                        m_n = mesi_es[md_es.group(2)]
                        cur_d = datetime(int(md_es.group(3)) if md_es.group(3) else (NOW.year + (1 if NOW.month == 12 and m_n == 1 else 0)), m_n, int(md_es.group(1))).date()
                        continue
                    mt_a = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                    if mt_a and 1 <= i and i + 1 < len(lines_acb):
                        h_a, a_a = lines_acb[i - 1], lines_acb[i + 1]
                        if 2 <= len(h_a) <= 35 and 2 <= len(a_a) <= 35 and not re.search(r"^\d+$|\d{1,2}:\d{2}|jornada|final|movistar|dazn", f"{h_a} {a_a}".lower()):
                            _add_acb(datetime(cur_d.year, cur_d.month, cur_d.day, int(mt_a.group(1)), int(mt_a.group(2)), tzinfo=ROME_TZ), h_a, a_a, cur_rnd)
        except Exception as e:
            print(f"⚠️ [ACB] {type(e).__name__}: {e}")
    print(f"✅ ACB Liga Endesa (DAZN PT Free): {len(out)} partite")
    return out


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (ESPN + OpenLigaDB + FotMob + EuroLeague/ACB/BCL/FIBA-EC + Tennis + Volley + EHF + EPCR + Biathlon + ISU + Cricket)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"), ("soccer/ita.2", "Calcio", "Serie BKT"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/fra.coupe_de_france", "Calcio", "Coppa di Francia"),
        ("soccer/por.1", "Calcio", "Liga Portugal"), ("soccer/por.taca.portugal", "Calcio", "Coppa di Portogallo"),
        ("soccer/ned.1", "Calcio", "Eredivisie"), ("soccer/ned.cup", "Calcio", "Coppa d'Olanda"),
        ("soccer/bel.1", "Calcio", "Campionato Belga"), ("soccer/sco.1", "Calcio", "Scottish Premiership"),
        ("soccer/tur.1", "Calcio", "Campionato Turco"), ("soccer/tur.cup", "Calcio", "Coppa di Turchia"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.wchampions", "Calcio", "Champions League Femminile"),
        ("soccer/uefa.europa", "Calcio", "Europa League"), ("soccer/uefa.europa.conf", "Calcio", "Conference League"),
        ("soccer/uefa.nations", "Calcio", "Nations League"), ("soccer/uefa.euro", "Calcio", "Europei"),
        ("soccer/uefa.euroq", "Calcio", "Qualificazioni Europei"), ("soccer/fifa.worldq.uefa", "Calcio", "Qualificazioni Mondiali"),
        ("soccer/fifa.friendly", "Calcio", "Amichevole"), ("soccer/fifa.world", "Calcio", "Mondiali"),
        ("soccer/fifa.wwc", "Calcio", "Mondiali Femminili"), ("soccer/fifa.world.u17", "Calcio", "Mondiali Under 17"),
        ("soccer/fifa.world.u20", "Calcio", "Mondiali Under 20"), ("soccer/fifa.intercontinental", "Calcio", "FIFA Intercontinental Cup"),
        ("soccer/fifa.cwc", "Calcio", "FIFA Intercontinental Cup"),
        ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/bra.copa_do_brasil", "Calcio", "Coppa del Brasile"),
        ("soccer/arg.1", "Calcio", "Campionato Argentino"), ("soccer/arg.copa", "Calcio", "Coppa d'Argentina"),
        ("soccer/conmebol.libertadores", "Calcio", "Coppa Libertadores"), ("soccer/conmebol.sudamericana", "Calcio", "Coppa Sudamericana"),
        ("basketball/nba", "NBA", "NBA"),
        ("basketball/mens-college-basketball", "College Basket (NCAA)", "NCAA Basket"),
        ("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"), ("tennis/atp", "Tennis", "ATP"), ("tennis/wta", "Tennis", "WTA"),
        ("rugby/270557", "Rugby", "United Rugby Championship"), ("rugby/271937", "Rugby", "Champions Cup"), ("rugby/272073", "Rugby", "Challenge Cup"),
        ("rugby/270559", "Rugby", "Top 14"), ("rugby/267979", "Rugby", "Premiership Rugby"), ("rugby/180659", "Rugby", "Sei Nazioni"),
        ("mma/ufc", "UFC & MMA", "UFC"),
        ("racing/f1", "Formula 1", "Formula 1"),
        ("racing/irl", "Motorsport", "IndyCar"),
    ]
    start_ref = MIN_DT - timedelta(days=10)
    date_range_str = f"{start_ref.strftime('%Y%m%d')}-{(MAX_DT + timedelta(days=1)).strftime('%Y%m%d')}"

    def _build_chunks(step_days):
        out_r, cur_c = [], start_ref.date()
        end_c = (MAX_DT + timedelta(days=1)).date()
        while cur_c <= end_c:
            nxt_c = min(cur_c + timedelta(days=step_days - 1), end_c)
            out_r.append(f"{cur_c.strftime('%Y%m%d')}-{nxt_c.strftime('%Y%m%d')}")
            cur_c = nxt_c + timedelta(days=1)
        return out_r

    chunks_7d = _build_chunks(7)
    chunks_4d = _build_chunks(4)
    fixtures, sess = [], requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            if sport == "UFC & MMA":
                dt_raw, ev_name = ev.get("date") or "", (ev.get("name") or ev.get("shortName") or "").strip()
                comps = ev.get("competitions") or []
                if not dt_raw or not ev_name:
                    continue
                try:
                    dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                except Exception:
                    continue
                if start_ref <= dt_rome <= MAX_DT:
                    main_comp = comps[-1] if comps else {}
                    venue_d = main_comp.get("venue") or {}
                    v_name, v_addr = (venue_d.get("fullName") or "").strip(), venue_d.get("address") or {}
                    v_city = ", ".join(p for p in (v_addr.get("city") or "", v_addr.get("state") or "", v_addr.get("country") or "") if p)
                    venue_str = " • ".join(p for p in (v_name, v_city) if p)
                    me_names = [((c.get("athlete") or {}).get("displayName") or "").strip() for c in (main_comp.get("competitors") or []) if ((c.get("athlete") or {}).get("displayName") or "").strip()]
                    me_str = " - ".join(me_names[:2]) if len(me_names) >= 2 else ""
                    ufc_title = f"{ev_name}: {me_str}" if (me_str and me_str.split(" - ")[0].lower() not in ev_name.lower()) else ev_name
                    if venue_str:
                        ufc_title = f"{ufc_title} ({venue_str})"
                    out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": ufc_title, "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "venue": venue_str, "ufc_title": ufc_title, "round": ""})
                continue

            if sport in ("Formula 1", "Motorsport"):
                dt_raw, ev_name = ev.get("date") or "", (ev.get("name") or "").strip()
                if dt_raw and ev_name:
                    try:
                        dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        if start_ref <= dt_rome <= MAX_DT:
                            out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": ev_name, "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": ""})
                    except Exception:
                        pass
                continue

            if sport == "Tennis" and ev.get("groupings"):
                tourn_name = (ev.get("name") or comp_lbl).strip()
                for grp in ev.get("groupings", []):
                    for comp in grp.get("competitions", []):
                        dt_raw, competitors = comp.get("date") or ev.get("date") or "", comp.get("competitors") or []
                        if not dt_raw or len(competitors) < 2:
                            continue
                        t1, t2 = ((competitors[0].get("athlete") or {}).get("displayName") or "").strip(), ((competitors[1].get("athlete") or {}).get("displayName") or "").strip()
                        if not t1 or not t2:
                            continue
                        try:
                            dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        if start_ref <= dt_rome <= MAX_DT:
                            ln1, ln2 = norm_team_py(t1.split()[-1]), norm_team_py(t2.split()[-1])
                            keys_t = {tuple(sorted((norm_team_py(t1), norm_team_py(t2))))}
                            if len(ln1) >= 3 and len(ln2) >= 3 and ln1 != ln2:
                                keys_t.add(tuple(sorted((ln1, ln2))))
                            out.append({"dt": dt_rome, "sport": "Tennis", "comp": tourn_name, "t1": t1, "t2": t2, "keys_list": list(keys_t), "team_keys": {ln1, ln2}, "nets": set(), "round": ""})
                continue

            dt_raw, comps = ev.get("date") or "", ev.get("competitions") or []
            if not dt_raw or not comps or len(comps[0].get("competitors") or []) < 2:
                continue
            c0 = comps[0]
            competitors = c0["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1, t2 = (ht.get("displayName") or ht.get("shortDisplayName") or ht.get("name") or "").strip(), (at.get("displayName") or at.get("shortDisplayName") or at.get("name") or "").strip()
            if not t1 or not t2 or t1.upper() == "TBD" or t2.upper() == "TBD":
                continue
            nets = {str(nm).strip().upper() for br in (c0.get("broadcasts") or []) for nm in (br.get("names") or []) if nm} | {((gb.get("media") or {}).get("shortName") or "").strip().upper() for gb in (c0.get("geoBroadcasts") or []) if ((gb.get("media") or {}).get("shortName") or "").strip()}
            wk_num = (ev.get("week") or {}).get("number")
            season_type = (ev.get("season") or {}).get("type")
            h_rec = ((home.get("records") or [{}])[0] or {}).get("summary") or ""
            a_rec = ((away.get("records") or [{}])[0] or {}).get("summary") or ""
            v_info = (c0.get("venue") or {}).get("fullName") or ""
            if sport == "College Football" and season_type == 3:
                round_str = "Bowl / Playoff"
            elif season_type == 3:
                round_str = "Playoff"
            elif wk_num and sport in ("Football Americano", "College Football"):
                round_str = f"Week {wk_num}"
            elif sport in ("NBA", "NHL"):
                round_str = "Regular Season"
            else:
                round_str = ""
            extra_note = ""
            if h_rec and a_rec:
                extra_note = f"Record: {t1} ({h_rec}) vs {t2} ({a_rec})"
            if v_info:
                extra_note = f"{extra_note} • Impianto: {v_info}" if extra_note else f"Impianto: {v_info}"
            try:
                dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception:
                continue
            if start_ref <= dt_rome <= MAX_DT:
                s1, s2 = (ht.get("shortDisplayName") or ht.get("name") or t1), (at.get("shortDisplayName") or at.get("name") or t2)
                keys_set = {tuple(sorted((norm_team_py(t1), norm_team_py(t2)))), tuple(sorted((norm_team_py(s1), norm_team_py(s2))))}
                t_keys = {norm_team_py(t1), norm_team_py(t2), norm_team_py(s1), norm_team_py(s2)}
                if sport in ("NBA", "Basket", "Hockey su ghiaccio", "Football Americano"):
                    loc1, loc2 = norm_team_py(ht.get("location") or ""), norm_team_py(at.get("location") or "")
                    if len(loc1) >= 3 and len(loc2) >= 3 and loc1 != loc2:
                        keys_set.add(tuple(sorted((loc1, loc2))))
                        t_keys.update({loc1, loc2})
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list(keys_set), "team_keys": t_keys, "nets": nets, "round": round_str, "extra_note": extra_note})
        return out

    def fetch_espn(path, sport, comp_lbl, date_param, extra_q=""):
        out = []
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={date_param}&limit=500{extra_q}", timeout=(6, 12))
            if r.ok:
                out.extend(parse_espn_events(r.json(), sport, comp_lbl))
            if not out and (path.startswith(("rugby/", "mma/", "racing/")) or date_param == date_range_str):
                r2 = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=250{extra_q}", timeout=(6, 12))
                if r2.ok:
                    out.extend(parse_espn_events(r2.json(), sport, comp_lbl))
        except Exception:
            pass
        return out

    espn_tasks = []
    for p, s, c in leagues:
        if p == "basketball/mens-college-basketball":
            for dp in chunks_4d:
                espn_tasks.append((p, s, c, dp, "&groups=50"))
        elif p in ("basketball/nba", "hockey/nhl"):
            for dp in chunks_7d:
                espn_tasks.append((p, s, c, dp, ""))
        else:
            espn_tasks.append((p, s, c, date_range_str, ""))

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=16)
    futs = {ex.submit(fetch_espn, p, s, c, dp, eq): f"{p}({dp})" for p, s, c, dp, eq in espn_tasks}
    done, _ = concurrent.futures.wait(futs, timeout=95)
    for fut in done:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    for ol_slug, ol_comp in (("bl1", "Bundesliga"), ("dfb", "Coppa di Germania")):
        try:
            r = sess.get(f"https://api.openligadb.de/getmatchdata/{ol_slug}", timeout=(6, 12))
            if r.ok:
                for mt in r.json():
                    utc_s, t1, t2 = mt.get("matchDateTimeUTC") or "", ((mt.get("team1") or {}).get("teamName") or "").strip(), ((mt.get("team2") or {}).get("teamName") or "").strip()
                    if utc_s and t1 and t2:
                        dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        if start_ref <= dt_rome <= MAX_DT:
                            k1, k2 = norm_team_py(t1), norm_team_py(t2)
                            grp_ord = (mt.get("group") or {}).get("groupOrderID")
                            fixtures.append({"dt": dt_rome, "sport": "Calcio", "comp": ol_comp, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": f"{grp_ord}ª Giornata" if grp_ord else ""})
        except Exception:
            pass

    def fetch_fotmob_day(day_dt):
        out = []
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matches?date={day_dt.strftime('%Y%m%d')}&timezone=UTC", timeout=14, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                return out
            for lg in (r.json().get("leagues") or []):
                lg_name, ccode = (lg.get("name") or "").strip(), (lg.get("ccode") or "").upper()
                low_lg = lg_name.lower()
                is_ita_b = ccode == "ITA" and bool(re.search(r"\bserie\s*b(?:kt)?\b", low_lg))
                is_women_top = bool(re.search(CALCIO_FEMMINILE_TOP_RE, low_lg))
                is_women_excl = bool(re.search(CALCIO_FEMMINILE_REGEX, low_lg)) and not is_women_top
                is_excl = (
                    (not is_ita_b and re.search(SECONDA_DIVISIONE_REGEX, low_lg) and not re.search(r"\b(?:u-?17|under\s*17|u-?20|under\s*20)\b", low_lg))
                    or (ccode in ("CZE", "HUN", "HRV", "POL", "DEN", "CYP", "SVK", "ROU", "COL", "MNE", "SUI", "BIH", "NIR", "WAL", "ALB", "KOS", "SRB", "AUT", "RUS", "GTM", "HND", "SLV", "CRI", "AZE", "IND", "EGY", "ARE", "UAE") and not re.search(EURO_CUPS_REGEX, low_lg) and not re.search(r"\b(?:libertadores|sudamericana|copa\s+am[ée]rica|intercontinental|challenger\s+cup)\b", low_lg))
                    or (ccode == "AUS" and "a-league" in low_lg)
                    or (ccode == "BRA" and bool(re.search(r"\b(?:serie|série)\s*[bc]\b", low_lg)))
                    or (ccode == "ENG" and re.search(r"\b(?:championship|league\s+one|league\s+two|national\s+league|wsl)\b", low_lg))
                    or (ccode == "ESP" and re.search(r"\b(?:primera\s+federaci|segunda\s+federaci|rfef)\b", low_lg))
                    or (ccode == "TUR" and re.search(r"\b(?:1\.\s*lig|2\.\s*lig|3\.\s*lig)\b", low_lg))
                    or (ccode == "INT" and re.search(r"\b(?:youth\s+league|u-?19|u-?21|u-?23)\b", low_lg))
                    or is_women_excl
                    or bool(UAE_EXCL_RE.search(low_lg))
                )
                if is_excl:
                    comp_it = "__EXCLUDED__"
                elif is_ita_b:
                    comp_it = "Serie BKT"
                elif is_women_top:
                    if re.search(r"\b(?:uwcl|women'?s?\s+champions|uefa\s+women'?s?\s+champions)\b", low_lg):
                        comp_it = "Champions League Femminile"
                    elif re.search(r"\bserie\s*a\b", low_lg):
                        comp_it = "Serie A Femminile"
                    elif re.search(r"\b(?:world\s+cup|mondiali|copa\s+mundial)\b", low_lg):
                        comp_it = "Mondiali Femminili"
                    elif re.search(r"\beuro", low_lg):
                        comp_it = "Europei Femminili"
                    else:
                        comp_it = next((lbl for pat, lbl in COMP_PATTERNS if re.search(pat, low_lg, re.I)), lg_name)
                elif re.search(r"intercontinental|challenger\s+cup", low_lg):
                    comp_it = "FIFA Intercontinental Cup"
                else:
                    comp_it = next((lbl for pat, lbl in COMP_PATTERNS if re.search(pat, low_lg, re.I)), lg_name)

                for mt in (lg.get("matches") or []):
                    h, a = ((mt.get("home") or {}).get("name") or "").strip(), ((mt.get("away") or {}).get("name") or "").strip()
                    utc_s = ((mt.get("status") or {}).get("utcTime") or mt.get("time") or "").strip()
                    if not h or not a or "T" not in utc_s:
                        continue
                    try:
                        dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    except Exception:
                        continue
                    if start_ref <= dt_rome <= MAX_DT:
                        r_val = str(mt.get("round") or mt.get("roundName") or "").strip()
                        r_str = f"{r_val}ª Giornata" if r_val.isdigit() and 1 <= int(r_val) <= 46 else estrai_fase_it(r_val, "Calcio")
                        k1, k2 = norm_team_py(h), norm_team_py(a)
                        if len(k1) >= 2 and len(k2) >= 2:
                            out.append({"dt": dt_rome, "sport": "Calcio", "comp": comp_it, "t1": traduci_squadra_it(h), "t2": traduci_squadra_it(a), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": r_str})
        except Exception:
            pass
        return out

    ex_fm = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    done_fm, _ = concurrent.futures.wait([ex_fm.submit(fetch_fotmob_day, start_ref + timedelta(days=d)) for d in range(18)], timeout=45)
    for fut in done_fm:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    ex_fm.shutdown(wait=False, cancel_futures=True)

    seas_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
    for code, comp_lbl in (("E", "Eurolega"), ("U", "Eurocup")):
        try:
            r = http_get(f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{seas_yr}/games?limit=500", timeout=14)
            if r.status_code == 200 and r.text.strip().startswith(("{", "[")):
                data = r.json()
                for g in (data.get("data", []) if isinstance(data, dict) else data):
                    dt_s = (g.get("utcDate") or g.get("date") or "").strip()
                    h, a = ((g.get("local") or {}).get("club") or {}).get("name") or "", ((g.get("road") or {}).get("club") or {}).get("name") or ""
                    dt_rome = _parse_euroleague_dt(dt_s, h) if (dt_s and h and a) else None
                    if dt_rome and start_ref <= dt_rome <= MAX_DT:
                        t1_it, t2_it = traduci_squadra_it(h), traduci_squadra_it(a)
                        k1, k2, k1r, k2r = norm_team_py(t1_it), norm_team_py(t2_it), norm_team_py(h), norm_team_py(a)
                        rnd = g.get("round")
                        r_lbl = f"{rnd}ª Giornata" if isinstance(rnd, int) or (isinstance(rnd, str) and rnd.isdigit()) else ""
                        fixtures.append({"dt": dt_rome, "sport": "Basket", "comp": comp_lbl, "t1": t1_it, "t2": t2_it, "keys_list": list({tuple(sorted((k1, k2))), tuple(sorted((k1r, k2r)))}), "team_keys": {k1, k2, k1r, k2r}, "nets": set(), "round": r_lbl})
        except Exception as e:
            print(f"⚠️ [Euroleague/{code}] {type(e).__name__}: {e}")

    fixtures.extend(_scarica_acb_calendar(start_ref))
    fixtures.extend(_scarica_bcl_calendar(start_ref))
    fixtures.extend(_scarica_calendari_volley(start_ref))
    fixtures.extend(_scarica_biathlon_calendar(start_ref))
    fixtures.extend(_scarica_isu_speed_calendar(start_ref))
    fixtures.extend(scarica_tennis_fixtures(start_ref))
    fixtures.extend(scarica_ehf_handball_calendar(start_ref))
    fixtures.extend(scarica_epcr_rugby_calendar(start_ref))
    fixtures.extend(scarica_cricket_fixtures(start_ref))
    scarica_nfl_tv_schedule(fixtures)

    LAST_WINTER_FX_DAYS.clear()
    LAST_WINTER_DAY_VENUES.clear()
    LAST_WINTER_DAY_SUBDISCS.clear()
    for fx in fixtures:
        if fx.get("sport") in WINTER_SPORTS_GLOBAL and fx.get("dt"):
            d_s = fx["dt"].strftime("%Y-%m-%d")
            LAST_WINTER_FX_DAYS.add((d_s, fx["sport"]))
            w_txt = f"{fx.get('venue', '')} {fx.get('comp', '')} {fx.get('raw', '')}"
            v_toks = _extract_winter_venue_tokens(w_txt)
            if v_toks:
                LAST_WINTER_DAY_VENUES.setdefault(d_s, set()).update(v_toks)
            sd = _winter_subdisc(w_txt)
            if sd:
                LAST_WINTER_DAY_SUBDISCS.setdefault((d_s, fx["sport"]), set()).add(sd)

    print(f"✅ Calendari reali base caricati: {len(fixtures)} partite")
    return fixtures


def _is_tv8_differita(date_str, sport, title_low, has_live, dt, tv8_differite, tv8_dirette):
    if re.search(r"\bdifferit|\breplica\b|\bsintesi\b|\bhighlights\b|\bhiglights\b", title_low):
        return True
    mins = dt.hour * 60 + dt.minute
    for d_str, sp_l, o_l in tv8_dirette:
        if d_str == date_str and (not sp_l or sp_l == sport) and abs(mins - (int(o_l[:2]) * 60 + int(o_l[3:]))) <= 60:
            return False
    for d_str, sp_d, o_d, info_d in tv8_differite:
        if d_str == date_str and ((o_d and abs(mins - (int(o_d[:2]) * 60 + int(o_d[3:]))) <= 75) or (sport in ("Formula 1", "MotoGP") and sp_d == sport) or (sport == "Calcio" and any(k in info_d for k in ("calcio", "europa league", "conference")))):
            return True
    return (sport in ("Formula 1", "MotoGP") and not has_live) or (sport == "Calcio" and not has_live and (dt.hour >= 22 or dt.hour < 18))


def _winter_live_hour_ok(dt, low_txt):
    if ASIAN_WINTER_VENUES_RE.search(low_txt):
        return 1 <= dt.hour <= 12
    if NA_WINTER_VENUES_RE.search(low_txt):
        return dt.hour >= 15 or dt.hour <= 3
    if NIGHT_SLALOM_VENUES_RE.search(low_txt):
        return 16 <= dt.hour <= 22
    return 9 <= dt.hour <= 21


def _build_it_winter_slots(it_events):
    slots = {}
    for e in (it_events or []):
        sp = e.get("sport", "")
        if sp not in WINTER_SPORTS_GLOBAL:
            continue
        if e.get("_epg"):
            continue
        d_s, o_s = e.get("data", ""), e.get("ora", "")
        if not d_s or not re.match(r"^\d{2}:\d{2}$", o_s):
            continue
        mins = int(o_s[:2]) * 60 + int(o_s[3:])
        txt = f"{e.get('competizione', '')} {e.get('evento', '')} {e.get('_raw', '')}"
        sd = _winter_subdisc(txt)
        vt = _extract_winter_venue_tokens(txt)
        slots.setdefault((d_s, sp), []).append((mins, sd, vt))
    return slots


def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati, tv8_differite, tv8_dirette, it_events, it_dates = [], tv8_differite or [], tv8_dirette or [], it_events or [], it_dates or set()
    it_winter_slots = _build_it_winter_slots(it_events)
    TRUSTED_WINTER_EPG_CHANS = {
        "Rai 1", "Rai 2", "Rai Sport", "FISG TV", "Eurosport 1 IT", "Eurosport 2 IT", "Eurosport 1 DE", "Eurosport 2 DE",
        "Das Erste", "ZDF", "ORF 1", "ORF SPORT +", "ServusTV", "RSI La 2", "NRK 1", "NRK 2", "SVT 1", "SVT 2",
        "Yle TV2", "TVP Sport", "ČT sport", "ČT sport Plus", "STVR :Šport", "HRT 2", "TV Slovenija 2", "CBC", "CBC Gem", "TVer", "ABEMA", "CCTV-5", "CCTV-5+",
    }
    STRICT_TITLE_LIVE_CHANS = {
        "SuperTennis", "SuperTennis+", "Sky Sports F1", "Sky Sports Darts", "Sky Sport F1", "Sky Sport MotoGP", "Sky Sport Tennis", "Sky Sport Tennis DE",
        "DAZN 1 PT", "DAZN 2 PT", "DAZN 3 PT", "DAZN 4 PT", "DAZN 5 PT", "DAZN 6 PT",
        "DAZN 1 ES", "DAZN 2 ES", "DAZN 3 ES", "DAZN 4 ES", "DAZN F1 ES",
        "DAZN 1 DE", "DAZN 2 DE", "DAZN 1 IT", "DAZN 2 IT",
        "FightKlub PL", "Polsat Sport Fight", "Sky Sports Action", "Sky Sports Arena",
        "Dubai Sports 2", "Dajto",
    }

    def _winter_slot_verified(dt, sport, low_txt):
        d_s = dt.strftime("%Y-%m-%d")
        mins = dt.hour * 60 + dt.minute
        sd = _winter_subdisc(low_txt)
        vt = _extract_winter_venue_tokens(low_txt)
        day_slots = it_winter_slots.get((d_s, sport), [])
        for s_mins, s_sd, s_vt in day_slots:
            if abs(mins - s_mins) <= 75:
                if sd and s_sd and sd != s_sd:
                    continue
                if vt and s_vt and not (vt & s_vt):
                    continue
                return True
        if (d_s, sport) in LAST_WINTER_FX_DAYS and _winter_live_hour_ok(dt, low_txt):
            fx_sds = LAST_WINTER_DAY_SUBDISCS.get((d_s, sport), set())
            fx_vts = LAST_WINTER_DAY_VENUES.get(d_s, set())
            if sd and fx_sds and sd not in fx_sds:
                return False
            if vt and fx_vts and not (vt & fx_vts):
                return False
            return True
        return False

    def _fetch_epg_bytes(epg_url, stop_event, max_age_sec=14400):
        if not epg_url or not str(epg_url).strip().startswith(("http://", "https://")):
            return None
        cache_path = os.path.join(EPG_CACHE_DIR, hashlib.md5(epg_url.encode()).hexdigest() + ".xml.gz")
        if os.path.exists(cache_path) and (time.time() - os.path.getmtime(cache_path)) < max_age_sec:
            try:
                with open(cache_path, "rb") as cf:
                    cached = cf.read()
                if cached:
                    return cached
            except Exception:
                pass

        is_epgshare = "epgshare01.online" in epg_url
        acquired = False
        if is_epgshare:
            wait_deadline = time.monotonic() + 45.0
            while not stop_event.is_set() and time.monotonic() < wait_deadline:
                if _EPGSHARE_SEM.acquire(timeout=0.4):
                    acquired = True
                    break
            if not acquired:
                print(f"⚠️ EPG semaphore timeout: {epg_url}")
                return None
        try:
            if stop_event.is_set():
                return None
            sess = _get_epg_session()
            deadline = time.monotonic() + 18.0
            with sess.get(epg_url, timeout=(5, 12), stream=True) as resp:
                if resp.status_code != 200:
                    print(f"⚠️ EPG HTTP {resp.status_code}: {epg_url}")
                    return None
                buf = io.BytesIO()
                for chunk in resp.iter_content(chunk_size=131072):
                    if stop_event.is_set() or time.monotonic() > deadline:
                        print(f"⚠️ EPG download timeout (>18s): {epg_url}")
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
        except Exception as e:
            print(f"⚠️ EPG errore {type(e).__name__}: {epg_url}")
            return None
        finally:
            if acquired:
                _EPGSHARE_SEM.release()

    def parse_single_feed(paese_key, cfg, epg_url, stop_event):
        if stop_event.is_set() or not epg_url or not str(epg_url).strip().startswith(("http://", "https://")):
            return [], 0
        paese_base, allow_auto, is_fast = cfg.get("paese_label", paese_key), cfg.get("allow_auto", True), cfg.get("is_fast", False)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            paese_eff0 = info.get("paese_override", paese_base)
            if is_channel_blocked(nome_can, paese_eff0) or nome_can.lower() in NON_SPORT_EPG_CHANNELS or UAE_EXCL_RE.search(nome_can):
                continue
            tipo_eff0 = "pay" if FORCE_PAY_CHANNELS_RE.search(nome_can) else info.get("tipo", "free")
            val = (nome_can, info["link"], paese_eff0, info.get("sport_only", False), tipo_eff0, False)
            for cid_raw in info.get("ids", []):
                ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []):
                alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val
        local_res, raw_bytes = [], _fetch_epg_bytes(epg_url, stop_event)
        if not raw_bytes or stop_event.is_set():
            return local_res, 0

        matched_ids, count, root, auto_chans = {}, 0, None, set()
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
                xml_iter = (
                    (("end", el) for _, el in LET.iterparse(gz, events=("end",), tag=("channel", "programme"), recover=True))
                    if LET is not None
                    else ET.iterparse(gz, events=("start", "end"))
                )
                for event_xml, elem in xml_iter:
                    if stop_event.is_set():
                        return local_res, 0
                    if event_xml == "start":
                        if root is None:
                            root = elem
                        continue
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        if cid.strip().lower() in ids_map:
                            matched_ids[cid] = ids_map[cid.strip().lower()]
                        else:
                            found_dn = ""
                            for dn in elem.findall("display-name"):
                                raw_dn_orig = re.sub(r"^\s*\[[^\]]+\]\s*", "", dn.text or "").strip()
                                raw_dn = _clean_ch_name(raw_dn_orig)
                                k = re.sub(r"\s+", " ", raw_dn.lower())
                                found_dn = found_dn or raw_dn
                                if k in alias_map:
                                    if re.match(r"^(?:DE|FR|ES|UK|DK|FI|NL|NO|PL|SE|CH):\s*", raw_dn_orig, re.I) and paese_base == "Europa":
                                        break
                                    matched_ids[cid] = alias_map[k]
                                    break
                            if cid not in matched_ids and allow_auto and found_dn:
                                clean_dn = re.sub(r"\s+(?:hd|fhd|uhd|4k)\s*$", "", found_dn, flags=re.I).strip()
                                if (
                                    clean_dn.lower() not in NON_SPORT_EPG_CHANNELS
                                    and not UAE_EXCL_RE.search(clean_dn)
                                    and not FORCE_PAY_CHANNELS_RE.search(clean_dn)
                                    and not is_channel_blocked(clean_dn, paese_base)
                                    and not re.search(AUTO_EXCLUDE_CHANNEL_RE, f"{clean_dn} {found_dn}".lower())
                                    and not _is_foreign_domestic(clean_dn, paese_base)
                                ):
                                    is_sp, tipo_a, link_a = infer_auto_channel_meta(clean_dn, paese_base)
                                    if tipo_a == "free" and is_sp:
                                        matched_ids[cid] = (clean_dn, link_a, paese_base, is_sp, "free", True)
                        elem.clear()
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid in matched_ids:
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
                                head_chk = f"{title} {sub_title}".lower()
                                if (
                                    elem.find("previously-shown") is None
                                    and not HARD_REPLAY_RE.search(f"{title} {sub_title} {cats}")
                                    and not re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower())
                                ):
                                    nc, lk, paese_eff, sport_only, tipo_ch, is_auto = matched_ids[cid]
                                    if is_channel_blocked(nc, paese_eff) or nc.lower() in NON_SPORT_EPG_CHANNELS or (is_auto and is_fast and not sport_only and "sports" not in cats.lower()):
                                        elem.clear()
                                        if root is not None:
                                            root.clear()
                                        continue
                                    title_sub, full_text = f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip()
                                    low_txt = full_text.lower()
                                    is_replay_heavy = bool(REPLAY_HEAVY_CHANS_RE.match(nc))
                                    live_src = head_chk if (nc in STRICT_TITLE_LIVE_CHANS or is_replay_heavy) else f"{title} {sub_title} {desc[:220]}".lower()
                                    has_live = bool(re.search(LIVE_WORDS_REGEX, live_src))
                                    skip = (
                                        (is_auto and not has_live)
                                        or (paese_eff == "Portogallo" and nc.startswith("DAZN ") and not has_live)
                                        or (nc == "TVP Sport" and (re.search(REPLAY_REGEX, low_txt) or not has_live))
                                        or (nc in STRICT_TITLE_LIVE_CHANS and not has_live)
                                    )
                                    if not skip:
                                        sport = classifica_sport(title_sub, full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                        if BASKET_CLUBS_RE.search(low_txt) and sport in ("Calcio", "Cricket", "Match Sconosciuto"):
                                            sport = "Basket"
                                        if sport and title and not (is_auto and sport == "Match Sconosciuto"):
                                            if sport == "Boxe" and (not has_live or re.search(REPLAY_REGEX, low_txt) or BOXE_EXCL_RE.search(low_txt)):
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            if sport == "Judo & Lotta" and not has_live:
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            is_cx = sport == "Ciclismo" and bool(CX_TROFEE_RE.search(low_txt))
                                            is_tr_winter = False
                                            if sport in WINTER_SPORTS_GLOBAL and nc in TRUSTED_WINTER_EPG_CHANS:
                                                if not re.search(REPLAY_REGEX, low_txt) and not HARD_REPLAY_RE.search(low_txt):
                                                    is_tr_winter = _winter_slot_verified(dt, sport, low_txt)
                                            if sport in WINTER_SPORTS_GLOBAL and not has_live and not is_tr_winter:
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            if nc in ("Eurosport 1 DE", "Eurosport 2 DE", "Eurosport 1 IT", "Eurosport 2 IT"):
                                                if not has_live and not is_cx and not is_tr_winter:
                                                    elem.clear()
                                                    if root is not None:
                                                        root.clear()
                                                    continue
                                            if sport == "Ciclismo" and not is_cx and (not has_live or dt.hour < 9 or dt.hour >= 20):
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            if sport == "Ciclismo" and is_cx and (dt.hour < 12 or dt.hour >= 19 or re.search(REPLAY_REGEX, low_txt)):
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            if nc == "TV8" and _is_tv8_differita(dt.strftime("%Y-%m-%d"), sport, low_txt, has_live, dt, tv8_differite, tv8_dirette):
                                                elem.clear()
                                                if root is not None:
                                                    root.clear()
                                                continue
                                            comp, ev_fin = arricchisci_epg(title, sub_title, desc, cats, sport, paese_eff, dt=dt)
                                            ev_fin = _clean_ev_title(ev_fin)
                                            if sport == "Sci Alpino":
                                                ev_fin = _fix_night_slalom_title_and_run(ev_fin, f"{comp} {ev_fin} {low_txt}", dt)
                                            if ev_fin and len(ev_fin) >= 4 and not HARD_REPLAY_RE.search(f"{comp} {ev_fin}"):
                                                if is_auto:
                                                    auto_chans.add(nc)
                                                local_res.append({
                                                    "data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"),
                                                    "sport": sport, "competizione": comp, "evento": ev_fin,
                                                    "paese": paese_eff, "canale": nc, "link": lk, "tipo": tipo_ch,
                                                    "_live": has_live or is_tr_winter or is_cx,
                                                    "_raw": full_text, "_epg": True, "_fast": is_fast,
                                                    "_winter_verified": is_tr_winter,
                                                    "_strict_live_check": is_replay_heavy,
                                                })
                                                count += 1
                        elem.clear()
                        if root is not None:
                            root.clear()
        except Exception as e:
            print(f"⚠️ EPG parse errore ({paese_key} / {epg_url}): {type(e).__name__}: {e}")
        if auto_chans and not stop_event.is_set():
            print(f"🆕 Auto-scoperti canali FREE ({paese_key}): {sorted(auto_chans)}")
        return local_res, count

    # Spostata Grecia in TIER1A_HEAVY così non blocca mai Croazia/Serbia/Polonia/Rep. Ceca/Romania/Svizzera!
    TIER1A_CORE = [
        "Germania", "Austria", "Svizzera", "Francia", "Inghilterra",
        "Polonia", "Romania", "Turchia", "Rep. Ceca", "Serbia", "Croazia", "Bosnia",
    ]
    TIER1A_HEAVY = ["Italia", "Spagna", "Portogallo", "Grecia"]
    TIER1B_COUNTRIES = [
        "Albania", "USA", "Canada", "Olanda", "Svezia", "Norvegia",
        "Danimarca", "Finlandia", "Slovenia", "Ungheria", "Irlanda", "Slovacchia", "Belgio", "Bulgaria", "Malta",
    ]
    all_feeds = {k: v for k, v in PAESI_TV.items() if k not in SKIP_EPG_COUNTRIES}
    all_feeds["FanDuel Free USA"] = {"paese_label": "USA", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FANDUEL1.xml.gz", "canali": {"FanDuel TV Extra": FAST_GLOBAL_CHANNELS["FanDuel TV Extra"]}}
    all_feeds["USA (Plex Free)"] = {"paese_label": "USA", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz", "canali": FAST_GLOBAL_CHANNELS}
    all_feeds["Rakuten TV Free"] = {"paese_label": "Europa", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz", "canali": FAST_GLOBAL_CHANNELS}

    tier1a_core_feeds = {pk: all_feeds[pk] for pk in TIER1A_CORE if pk in all_feeds}
    tier1a_heavy_feeds = {pk: all_feeds[pk] for pk in TIER1A_HEAVY if pk in all_feeds}
    tier1b_feeds = {pk: all_feeds[pk] for pk in TIER1B_COUNTRIES if pk in all_feeds}
    tier2_feeds = {pk: cfg for pk, cfg in all_feeds.items() if pk not in tier1a_core_feeds and pk not in tier1a_heavy_feeds and pk not in tier1b_feeds}

    def run_tier(label, tier_feeds, timeout_sec, workers=8):
        if not tier_feeds:
            return
        stop_ev = threading.Event()

        def process_feed(paese_key, cfg):
            if stop_ev.is_set():
                return paese_key, []
            t_f = time.monotonic()
            primary = (cfg.get("epg_url") or "").strip()
            fb_url = (cfg.get("epg_fallback_url") or OPEN_EPG_FALLBACKS.get(paese_key) or "").strip()
            if not primary.startswith(("http://", "https://")) and not fb_url.startswith(("http://", "https://")):
                return paese_key, []
            res, cnt = (parse_single_feed(paese_key, cfg, primary, stop_ev) if primary.startswith(("http://", "https://")) else ([], 0))
            if cnt == 0 and fb_url.startswith(("http://", "https://")) and fb_url != primary and not stop_ev.is_set():
                res, cnt = parse_single_feed(paese_key, cfg, fb_url, stop_ev)
            dt_f = time.monotonic() - t_f
            if cnt > 0 and not stop_ev.is_set():
                print(f"✅ {paese_key}: {cnt} eventi ({dt_f:.1f}s)")
            elif not stop_ev.is_set():
                print(f"ℹ️ {paese_key}: 0 eventi ({dt_f:.1f}s)")
            return paese_key, res

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=workers)
        futs = {ex.submit(process_feed, k, v): k for k, v in tier_feeds.items()}
        done, not_done = concurrent.futures.wait(futs, timeout=timeout_sec)
        stop_ev.set()
        for fut in done:
            try:
                _, res = fut.result()
                risultati.extend(res)
            except Exception:
                pass
        if not_done:
            print(f"⚠️ Timeout EPG {label} ({len(not_done)}): {', '.join(sorted(futs[f] for f in not_done))}")
        ex.shutdown(wait=False, cancel_futures=True)

    run_tier("Tier 1A Core", tier1a_core_feeds, 140, workers=10)
    run_tier("Tier 1A Heavy (IT/ES/PT/GR)", tier1a_heavy_feeds, 180, workers=4)
    run_tier("Tier 1B", tier1b_feeds, 100, workers=8)
    run_tier("Tier 2", tier2_feeds, 80, workers=8)
    return risultati

_NBA_FRANCHISES_RE = re.compile(
    r"\b(?:hawks|celtics|nets|hornets|bulls|cavaliers|cavs|mavericks|mavs|nuggets|pistons|warriors|"
    r"rockets|pacers|clippers|lakers|grizzlies|heat|bucks|timberwolves|wolves|pelicans|knicks|"
    r"thunder|magic|76ers|sixers|suns|trail\s*blazers|blazers|kings|spurs|raptors|jazz|wizards|"
    r"seltiks|maveriks|ouizards|filadelfeia|ouoriors|nagets|leikers|niks|spers|tibergoulvs|thader|choks|chornets|adonio|maiami|chit|"
    r"boston|dallas|denver|atlanta|charlotte|memphis|phoenix|houston|toronto|minnesota|portland|"
    r"san\s+antonio|new\s+york|brooklyn|washington|cleveland|chicago|detroit|indiana|miami|"
    r"milwaukee|orlando|philadelphia|sacramento|utah|oklahoma|golden\s+state|los\s+angeles|new\s+orleans)\b",
    re.I,
)
_NBA_TEAMS_STRICT_RE = re.compile(
    r"\b(?:hawks|celtics|nets|hornets|bulls|cavaliers|cavs|mavericks|mavs|nuggets|pistons|warriors|"
    r"rockets|pacers|clippers|lakers|grizzlies|heat|bucks|timberwolves|wolves|pelicans|knicks|"
    r"thunder|magic|76ers|sixers|suns|trail\s*blazers|blazers|kings|spurs|raptors|jazz|wizards|"
    r"seltiks|maveriks|ouizards|filadelfeia|ouoriors|nagets|leikers|niks|spers|tibergoulvs|thader|choks|chornets|maiamichit)\b",
    re.I,
)
_EXPLICIT_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b")
_STALE_WINTER_VENUES_RE = re.compile(
    r"\b(?:sölden|solden|kvitfjell|königssee|konigssee|montafon|kontiolahti|dobbiaco|toblach|"
    r"val\s+di\s+fiemme|titisee[-\s]*neustadt|innsbruck|igls|levi|gurgl|beaver\s+creek|killington|"
    r"oberhof|ruhpolding|anterselva|antholz|pokljuka|kitzbühel|kitzbuhel|adelboden|wengen|schladming|"
    r"alta\s+badia|copper\s+mountain|davos|val\s+gardena|val\s+d['’]is[èe]re|st\.?\s*moritz|ramsau|courchevel)\b",
    re.I,
)
_REMOVED_LEAGUES_AGG_RE = re.compile(
    r"\b(?:azerbaijan|azerbaigian|misli\s+premyer|indian\s+super\s+league|\bi-?league\b|\bisl\b.*india)\b",
    re.I,
)
_BCL_CLUBS_RE = re.compile(
    r"\b(?:sabah\s+bc|rytas\s+vilnius|bamberg|baberg|peristeri|varese|murcia|antwerp\s+giants|adverp\s+tzaiads|aek\s+atene|"
    r"alba\s+berlin\w*|slavia\s+praga|galatasaray|cibona|tsibona|unicaja|tenerife|tenerifi|manresa|cholet|nanterre|"
    r"telekom\s+baskets|basketball\s+champions\s+league|\bbcl\b)\b",
    re.I,
)
_EUROPE_SAIL_VENUES_RE = re.compile(
    r"\b(?:dubai|abu\s+dhabi|ginevra|genev\w*|napoli|naples|cadice|cadiz|sassnitz|europe|taranto|saint[- ]tropez)\b",
    re.I,
)
_LIVE_VERIFIED_FALLBACK_COMPS = {
    "Coppa di Germania", "Nations League", "Mondiali", "Mondiali Femminili", "Europei", "Amichevole",
}
_HYPHEN_KEEP_CLUBS_RE = re.compile(
    r"\b(?:al-?wasl|al-?ittihad|al-?hilal|al-?nassr|al-?ahli|al-?sadd|al-?ain|"
    r"st-?etienne|saint-?etienne|bodo-?glimt|paris-?sg|clermont-?foot|red-?bull|"
    r"wba-?west|hamburg-?sv|1-?fc|as-?roma|ss-?lazio|sk-?rapid)\b",
    re.I,
)
_VOLLEY_COPPA_IT_PAIRS_RE = re.compile(
    r"(?:milano.{0,12}bergamo|chieri.{0,12}novara|conegliano.{0,12}consolini|vallefoglia.{0,12}scandicci)",
    re.I,
)


def _extract_pair_safe(titolo):
    p = extract_team_pair_py(titolo)
    if p:
        return p
    if not titolo:
        return None
    core = titolo.split(":")[-1].strip()
    if _HYPHEN_KEEP_CLUBS_RE.search(core):
        return None
    m = re.match(r"^([A-Za-zÀ-ÿ0-9.' ]{3,28})-([A-Za-zÀ-ÿ0-9.' ]{3,28})$", core)
    if m:
        k1, k2 = norm_team_py(m.group(1)), norm_team_py(m.group(2))
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
            return tuple(sorted((k1, k2)))
    return None


def _normalize_event_sport_and_comp(ev, dt=None):
    sport = ev.get("sport", "")
    comp = (ev.get("competizione") or "").strip()
    tit = _clean_ev_title(ev.get("evento", ""))
    ev["evento"] = tit
    paese = ev.get("paese", "")
    ch_low = (ev.get("canale") or "").lower()
    low = f"{comp} {tit}".lower()
    low_lat = translit_greek(translit_cyrillic(low))

    # 0. Promozione Basket -> NBA (su Sky IT/DE/UK e Magenta Sport 4 restava "Basket" saltando filtri NBA!)
    if sport == "Basket" and not re.search(r"\b(?:wnba|g[\s-]*league|2k|eurolega|euroleague|eurocup|endesa|acb|bcl|fiba|ncaa|college)\b", low_lat):
        if comp.lower().startswith("nba") or _NBA_TEAMS_STRICT_RE.search(low_lat):
            sport = ev["sport"] = "NBA"
            if not comp or comp.lower() in ("basket", "basketball") or comp.lower().startswith("nba"):
                comp = ev["competizione"] = "NBA"

    # 1. Override prioritario BASKET EU (BCL, FIBA Europe Cup, polisportive — ABA League 1/2 esclusa!)
    if sport in ("Calcio", "Cricket", "Match Sconosciuto", "Basket") and BASKET_CLUBS_RE.search(low_lat) and not re.search(ABA_EXCL_REGEX, low_lat, re.I):
        if sport != "Basket":
            sport = ev["sport"] = "Basket"
        if BBL_GERMAN_BASKET_RE.search(low_lat):
            comp = ev["competizione"] = "BBL Bundesliga (Basket)"
        elif FIBA_EUROPE_CUP_RE.search(low_lat):
            comp = ev["competizione"] = "FIBA Europe Cup"
        elif _BCL_CLUBS_RE.search(low_lat) or "champions league" in low_lat:
            comp = ev["competizione"] = "Basketball Champions League"
        elif comp.lower() in ("calcio", "champions league", "europe cup", ""):
            comp = ev["competizione"] = "Basket"

    # Evita etichetta errata "Basket League GBL (Grecia)" sulle partite turche!
    if sport == "Basket" and comp == "Basket League GBL (Grecia)" and re.search(TURKISH_BASKET_REGEX, low_lat, re.I):
        comp = ev["competizione"] = "Basket"

    # Evita collisioni di nome lega tra sport/paesi diversi
    if sport != "Calcio" and comp in ("Ligue 1", "Premier League", "LaLiga", "Liga Portugal", "Eredivisie"):
        comp = ev["competizione"] = sport
    if sport == "Calcio" and paese == "Algeria" and comp == "Ligue 1":
        comp = ev["competizione"] = "Ligue 1 (Algeria)"

    # 2. Collisione BBL (Big Bash League Cricket vs Basketball Bundesliga Germania)
    if sport == "Cricket" and BBL_GERMAN_BASKET_RE.search(low_lat):
        sport = ev["sport"] = "Basket"
        comp = ev["competizione"] = "BBL Bundesliga (Basket)"

    # 3. AFL australiano classificato come Calcio
    if sport == "Calcio" and AFL_RE.search(low_lat):
        sport = ev["sport"] = "Football Australiano"
        comp = ev["competizione"] = "AFL"

    # 4. Ciclocross (X2O Badkamers Trofee / Azencross Loenhout / Veldrijden) classificato come Calcio
    if sport == "Calcio" and CX_TROFEE_RE.search(low_lat):
        sport = ev["sport"] = "Ciclismo"
        comp = ev["competizione"] = (
            "Coppa del Mondo di Ciclocross"
            if ("world cup" in low_lat or "coppa del mondo" in low_lat)
            else "Ciclocross • X2O Trofee"
        )

    # 5. Pallamano italiana classificata come Calcio
    if sport in ("Calcio", "Match Sconosciuto") and PALLAMANO_IT_RE.search(low_lat):
        sport = ev["sport"] = "Pallamano"
        if "supercoppa" in low_lat or "cassano" in low_lat or "erice" in low_lat or "salerno" in low_lat:
            comp = ev["competizione"] = "Supercoppa Italiana"

    # 6. Premier League egiziana vs inglese
    if sport == "Calcio" and paese == "Egitto" and comp.lower() == "premier league":
        comp = ev["competizione"] = "Egyptian Premier League"

    # 7. Pallavolo italiana — Coppa Italia Femminile Quarti
    if sport == "Pallavolo" and _VOLLEY_COPPA_IT_PAIRS_RE.search(low_lat):
        if comp.lower() in ("pallavolo", "coppa italia", ""):
            comp = ev["competizione"] = "Coppa Italia Femminile • Quarti"
        if "-" in ev["evento"] and " - " not in ev["evento"]:
            ev["evento"] = re.sub(r"\s*-\s*", " - ", ev["evento"])

    # 8. Mondiali PDC Darts: correzione "Sessione Pomeridiana" quando inizia alle 18:00+
    if sport == "Snooker & Darts" and "pomeridiana" in low and dt and dt.hour >= 18:
        ev["evento"] = re.sub(r"pomeridiana", "Serale", ev["evento"], flags=re.I)

    # 9. FIX BUG GRAVISSIMO: "a spor" faceva match dentro "aren[a spor]t" e "magent[a spor]t"!!
    #    Con \b ora matcha SOLO il canale turco "A Spor" (e non Scozia / Championship / National League!)
    if sport == "Calcio" and (re.search(r"\ba\s+spor\b", ch_low) or re.search(r"\b(?:t[üu]rkiye\s+kupas[ıi]|ziraat|turski\s+kup)\b", low)):
        if comp.lower() in ("calcio", "calcio turski kup", ""):
            comp = ev["competizione"] = "Coppa di Turchia"

    # 10. Slalom notturni (Madonna di Campiglio / 3Tre, Courchevel, Flachau, Schladming)
    if sport == "Sci Alpino":
        ev["evento"] = _fix_night_slalom_title_and_run(ev["evento"], low, dt)
        if re.search(r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre)\b", low):
            ev["competizione"] = "Coppa del Mondo • Madonna di Campiglio"

    return ev


def _strip_fake_winter_venue(ev, real_venues_low):
    d_str = ev.get("data", "")
    day_venues = LAST_WINTER_DAY_VENUES.get(d_str)
    ref_venues = day_venues if day_venues else real_venues_low
    if not ref_venues or len(ref_venues) < 1:
        return
    comp = ev.get("competizione") or ""
    if " • " not in comp:
        return
    base_c, venue_c = comp.split(" • ", 1)
    v_clean = re.sub(r"\s*\([^)]*\)\s*", "", venue_c).strip().lower()
    if not v_clean or not _STALE_WINTER_VENUES_RE.search(v_clean):
        return
    if any(rv in v_clean or v_clean in rv for rv in ref_venues):
        return
    ev["competizione"] = base_c.strip()
    tit = ev.get("evento") or ""
    tit = re.sub(rf"\s*[-–—]\s*{re.escape(venue_c.strip())}\s*$", "", tit, flags=re.I)
    tit = re.sub(rf"\s*[-–—]\s*{re.escape(v_clean)}\s*$", "", tit, flags=re.I)
    ev["evento"] = _clean_ev_title(tit)


def _is_stale_winter_venue_event(ev, it_day_venues=None):
    txt = f"{ev.get('competizione', '')} {ev.get('evento', '')}"
    ev_venues = _extract_winter_venue_tokens(txt)
    if not ev_venues:
        return False
    d_str = ev.get("data", "")
    allowed_today = set(LAST_WINTER_DAY_VENUES.get(d_str, set()))
    if it_day_venues and d_str in it_day_venues:
        allowed_today.update(it_day_venues[d_str])
    if allowed_today:
        return not any(ev_v in rv or rv in ev_v for ev_v in ev_venues for rv in allowed_today)
    return False


def carica_manuali():
    eventi, nascosti = [], []
    today_s = NOW.strftime("%Y-%m-%d")

    def _add_if_valid(ev):
        if ev.get("data", "") < today_s:
            return
        if ev.get("sport") == "Basket & NBA":
            ev["sport"] = _fix_legacy_basket_sport(ev.get("competizione", ""), ev.get("evento", ""))
        if ev.get("sport") == "Programmi & Magazine" and ev.get("paese") != "DAZN Free Italia":
            return
        if BANNED_EVENT_RE.search(f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}"):
            return
        if is_channel_blocked(ev.get("canale", ""), ev.get("paese", "")):
            return
        ev.setdefault("tipo", "free")
        if ev.get("tipo") == "free":
            ev["_force_free"] = True
        ev["_live"] = True
        eventi.append(ev)

    for fname in ("eventi_manuali.json", MANUAL_BOX_FILE):
        if not os.path.exists(fname):
            continue
        try:
            with open(fname, "r", encoding="utf-8") as f:
                data = json.load(f)
                if fname == "eventi_manuali.json" and isinstance(data, list):
                    for ev in data:
                        if isinstance(ev, dict):
                            _add_if_valid(ev)
                elif fname == MANUAL_BOX_FILE and isinstance(data, dict):
                    for ev in (data.get("aggiunti") or []):
                        if isinstance(ev, dict):
                            _add_if_valid(ev)
                    for h in (data.get("nascosti") or []):
                        if isinstance(h, dict) and (not h.get("data") or h.get("data") >= today_s):
                            nascosti.append(h)
        except Exception as e:
            print(f"⚠️ Errore lettura {fname}: {e}")

    if eventi or nascosti:
        print(f"✍️ Manuali caricati: {len(eventi)} aggiunti, {len(nascosti)} regole nascoste")
    return eventi, nascosti


def _is_hidden_by_box(ev, hidden_rules):
    if not hidden_rules:
        return False
    d_ev, sp_ev, tit_ev, ch_ev = ev.get("data", ""), (ev.get("sport") or "").lower(), (ev.get("evento") or "").lower(), (ev.get("canale") or "").lower()
    for h in hidden_rules:
        if h.get("data") and h.get("data") != d_ev:
            continue
        if h.get("sport") and h.get("sport").lower() != sp_ev:
            continue
        if h.get("canale") and h.get("canale").lower() not in ch_ev:
            continue
        h_tit = (h.get("evento") or "").lower().strip()
        if h_tit and (h_tit in tit_ev or tit_ev in h_tit or norm_team_py(h_tit) == norm_team_py(tit_ev)):
            return True
    return False


def _non_team_anchor_key(ev):
    sport, comp, tit = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
    low = f"{comp} {tit}".lower()
    if sport == "Snooker & Darts":
        try:
            hh = int(ev.get("ora", "12:00")[:2])
        except Exception:
            hh = 12
        sess = "pom" if hh < 17 else "ser"
        if re.search(r"\b(?:pdc|world\s+darts|mondiali\s+pdc|svetsko\s+prvenstvo|darts\s*wm|freccette|pikado)\b", low):
            return ("darts", "pdc", sess)
        m_snk = re.search(r"\b(scottish\s+open|uk\s+championship|masters|world\s+championship|welsh\s+open|english\s+open|northern\s+ireland\s+open|german\s+masters|players\s+championship|tour\s+championship|shoot\s+out|champion\s+of\s+champions|grand\s+prix)\b", low)
        if m_snk or "snooker" in low:
            return ("snooker", re.sub(r"\s+", "", m_snk.group(1)) if m_snk else "snooker", sess)
    if sport == "Equitazione":
        disc = "dressage" if "dressage" in low else ("jumping" if re.search(r"salto|jumping", low) else "equi")
        phase = "freestyle" if "freestyle" in low else ("gp" if "grand prix" in low else "event")
        return ("equi", disc, phase)
    if sport in ("Formula 1", "MotoGP", "Motorsport"):
        cls = "fe" if "formula e" in low else ("f1" if sport == "Formula 1" else ("moto3" if "moto 3" in low or "moto3" in low else ("moto2" if "moto 2" in low or "moto2" in low else ("sbk" if "superbike" in low or "wsbk" in low else ("motogp" if sport == "MotoGP" else ("f2" if "formula 2" in low or re.search(r"\bf2\b", low) else ("wec" if "wec" in low or "le mans" in low else ("indycar" if "indycar" in low or "indy 500" in low else ("dakar" if "dakar" in low else ("wrc" if "wrc" in low or "rally" in low else "motorsport"))))))))))
        if cls == "wrc":
            m_ps = re.search(r"\b(?:ps|ss)\s*(\d{1,2})\b", low)
            m_tap = re.search(r"\btappa\s*(\d{1,2})\b", low)
            w_st = f"ps{m_ps.group(1)}" if m_ps else ("power" if "power stage" in low else ("shakedown" if "shakedown" in low else (f"t{m_tap.group(1)}" if m_tap else "stage")))
            return ("motor", "wrc", w_st)
        sess = "gara" if (re.search(r"\b(?:gara|feature\s+race|race|e-?prix)\b", low) and "sprint" not in low) else ("quali" if "qualif" in low else ("sprint" if "sprint" in low else ("test" if "test" in low else "")))
        if sess:
            return ("motor", cls, sess)
    elif sport == "Ciclismo" and CX_TROFEE_RE.search(low):
        gen = "F" if re.search(r"\b(?:donne|femminil|women)\b", low) else ("M" if re.search(r"\b(?:uomini|maschil|men)\b", low) else "")
        return ("cx", "ciclocross", gen)
    elif sport == "Tiro a Segno":
        weapon = next((w for w in ("carabina", "pistola", "trap", "skeet") if w in low), "")
        gen = "F" if "femminil" in low else ("M" if "maschil" in low else "")
        m_d = re.search(r"\b(10|25|50)\s*metr", low)
        if weapon:
            return ("shoot", weapon, gen, m_d.group(1) if m_d else "")
    elif sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton", "Slittino"):
        if sport == "Sci Alpino" and NIGHT_SLALOM_VENUES_RE.search(low):
            try:
                mins_n = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
            except Exception:
                mins_n = 1065
            gen_n = "F" if re.search(r"\b(?:courchevel|flachau|donne|femmin|women)\b", low) else "M"
            manche_n = "1" if mins_n < 1140 else "2"
            return ("winter", "Sci Alpino", "sl", gen_n, manche_n)

        disc = next((lbl for kw, lbl in (
            ("ski cross", "skicross"), ("skicross", "skicross"), ("dual moguls", "dualmoguls"), ("moguls", "moguls"), ("aerials", "aerials"),
            ("big air", "bigair"), ("slopestyle", "slopestyle"), ("halfpipe", "halfpipe"), ("snowboard cross", "sbx"),
            ("gigante parallelo", "pgs"), ("slalom parallelo", "psl"), ("slalom gigante", "gs"), ("super-g", "sg"),
            ("discesa", "dh"), ("slalom", "sl"), ("combinata", "comb"), ("skeleton", "skeleton"),
            ("slittino • doppio", "lugedouble"), ("slittino • staffetta", "lugerelay"), ("slittino", "luge"),
            ("monobob", "bob"), ("bob a 4", "bob4"), ("bob a 2", "bob2"), ("bob", "bob"),
        ) if kw in low), "race")
        gen = "MF" if "uomini & donne" in low else ("F" if "donne" in low else ("M" if "uomini" in low else ""))
        m_man = re.search(r"\b([1-4])[ªa]\s*manche\b", low)
        m_gar = re.search(r"\bgara\s*([12])\b", low)
        manche = m_man.group(1) if m_man else (f"g{m_gar.group(1)}" if m_gar else ("Q" if "qualif" in low else ""))
        if not manche and sport == "Sci Alpino" and disc in ("sl", "gs") and not NA_WINTER_VENUES_RE.search(low):
            try:
                mins_d = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
                if 480 <= mins_d < 705:
                    manche = "1"
                elif 720 <= mins_d <= 930:
                    manche = "2"
            except Exception:
                pass
        if disc != "race":
            return ("winter", sport, disc, gen, manche)
    elif sport == "Biathlon & Fondo":
        disc = next((lbl for kw, lbl in (
            ("staffetta mista", "mixrelay"), ("staffetta", "relay"), ("inseguimento", "pursuit"), ("team sprint", "teamsprint"),
            ("sprint", "sprint"), ("skiathlon", "skiathlon"), ("mass start", "mass"), ("individuale", "ind"),
            ("combinata nordica • salto", "nordic_jump"), ("combinata nordica • mass", "nordic_mass"), ("combinata nordica • fondo", "nordic_xc"), ("combinata nordica", "nordic"),
            ("salto con gli sci", "jump"), ("ski classics", "classics"), ("sci di fondo", "xc"),
        ) if kw in low), "race")
        gen = "MF" if "mista" in low else ("F" if re.search(r"\b(?:donne|femminile)\b", low) else ("M" if re.search(r"\b(?:uomini|maschile)\b", low) else ""))
        hill = "nh" if re.search(r"\bnh\b", low) else ("lh" if re.search(r"\blh\b", low) else "")
        manche = "Q" if "qualif" in low else hill
        if disc != "race":
            return ("winter", sport, disc, gen, manche)
    elif sport == "Pattinaggio":
        tier = "jr" if "junior" in low else "sr"
        if re.search(r"\b(?:short\s+track|shor\s*track)\b", low):
            return ("winter", "Pattinaggio", f"shorttrack_{tier}", "", "")
        if re.search(r"\b(?:speed\s+skating|velocit[àa]|500m|1000m|1500m|3000m|5000m|10000m)\b", low):
            m_dist = re.search(r"\b(500|1000|1500|3000|5000|10000)\s*m\b", low)
            return ("winter", "Pattinaggio", f"speed_{m_dist.group(1) if m_dist else 'd'}", "", "")
        seg = "rhythm" if re.search(r"rhythm|ritmic|rhythmustanz", low) else ("freedance" if re.search(r"free\s*dance|danza\s+libera|k[üu]rtanz", low) else ("short" if re.search(r"short|corto|kurzprogramm", low) else ("free" if re.search(r"free|libero|k[üu]r", low) else ("gala" if "gala" in low else ""))))
        cat = "pairs" if re.search(r"coppie|pairs|paare", low) else ("dance" if "danza" in low or "dance" in low or "eistanz" in low else ("F" if re.search(r"donne|femminil|women|ladies|damen|frauen", low) else ("M" if re.search(r"uomini|maschil|men|herren|m[äa]nner", low) else "")))
        if seg and (cat or seg in ("rhythm", "freedance", "gala")):
            return ("winter", "Pattinaggio", f"fig_{tier}_{seg}", cat, "")
    elif sport == "Nuoto" and ("mondiali" in low or "vasca corta" in low):
        return ("swim", "mondiali", "matt" if "mattutina" in low else "ser")
    return None


NOISE_TOKENS = {"city", "united", "utd", "real", "club", "sport", "sports", "team", "athletic", "atletico", "dinamo", "dynamo", "st", "new", "york", "los", "san", "las", "de", "la", "el", "fc", "sc", "ac"}


def _side_tokens(side):
    s = norm_team_py(side)
    toks = {w for w in re.findall(r"[a-z]{4,}", translit_greek(translit_cyrillic((side or "").lower()))) if w not in NOISE_TOKENS}
    if len(s) >= 4:
        toks.add(s)
    return s, toks


def _sides_match_fuzzy(a1, a2, b1, b2):
    sa1, ta1 = _side_tokens(a1)
    sa2, ta2 = _side_tokens(a2)
    sb1, tb1 = _side_tokens(b1)
    sb2, tb2 = _side_tokens(b2)
    if not (sa1 and sa2 and sb1 and sb2):
        return False
    one = lambda s1, t1, s2, t2: s1 == s2 or (len(s1) >= 4 and len(s2) >= 4 and (s1 in s2 or s2 in s1 or SequenceMatcher(None, s1, s2).ratio() >= 0.76)) or bool(t1 & t2)
    return (one(sa1, ta1, sb1, tb1) and one(sa2, ta2, sb2, tb2)) or (one(sa1, ta1, sb2, tb2) and one(sa2, ta2, sb1, tb1))


def _fuzzy_find_fixture(titolo, sport, dt, real_fixtures):
    parts = re.split(r"\s*[-–—]\s*", estrai_match_da_testo(titolo) or titolo, maxsplit=1)
    if len(parts) != 2:
        return None
    tol = 70 if sport in ("NBA", "Basket", "College Basket (NCAA)", "Pallavolo", "Pallamano") else 45
    cands = [fx for fx in real_fixtures if fx.get("comp") != "__EXCLUDED__" and fx.get("t1") and fx.get("t2") and (not fx["sport"] or not sport or fx["sport"] == sport) and -tol <= (dt - fx["dt"]).total_seconds() / 60 <= tol and _sides_match_fuzzy(parts[0].strip(), parts[1].strip(), fx["t1"], fx["t2"])]
    uniq = {(fx["t1"], fx["t2"]): fx for fx in cands}
    return list(uniq.values())[0] if len(uniq) == 1 else None


def _resolve_single_team_fixture(titolo, sport, dt, real_fixtures):
    t_key = norm_team_py(titolo)
    if len(t_key) < 4:
        return None
    tol = 70 if sport in ("NBA", "Basket", "College Basket (NCAA)", "Pallavolo", "Pallamano") else 45
    cands = [fx for fx in real_fixtures if fx.get("comp") != "__EXCLUDED__" and fx.get("t1") and fx.get("t2") and (not fx["sport"] or not sport or fx["sport"] == sport) and -tol <= (dt - fx["dt"]).total_seconds() / 60 <= tol and any(tk == t_key or (len(tk) >= 5 and (t_key in tk or tk in t_key)) for tk in fx.get("team_keys", set()))]
    uniq = {(fx["t1"], fx["t2"]): fx for fx in cands}
    return list(uniq.values())[0] if len(uniq) == 1 else None


def _pick_anchor_time(cands, is_epg_only=False):
    if not cands:
        return None
    buckets = Counter((dt.replace(second=0, microsecond=0) - timedelta(minutes=dt.minute % 5)) for dt in cands)
    max_cnt = max(buckets.values())
    top_dts = sorted(k for k, v in buckets.items() if v == max_cnt)
    chosen_b = top_dts[-1] if (is_epg_only and len(top_dts) >= 2 and (top_dts[-1] - top_dts[0]).total_seconds() <= 4500) else top_dts[0]
    in_bucket = [dt for dt in cands if abs((dt - chosen_b).total_seconds()) <= 300]
    return min(in_bucket) if in_bucket else chosen_b


def _arena_channel_priority(ch_name):
    low = (ch_name or "").lower()
    m_num = re.search(r"(\d+)", low)
    num = int(m_num.group(1)) if m_num else 99
    if "arena premium" in low:
        return (0, num)
    if "arena sport" in low:
        return (1, num)
    if "arena tenis" in low or "arena adrenalin" in low:
        return (2, num)
    return (3, num)


def _unifica_competizioni_match(eventi):
    def comp_score(c, sp):
        cl = (c or "").strip().lower()
        if not cl or cl == (sp or "").lower() or cl in ("calcio", "basket", "pallavolo", "pallamano"):
            return 0
        if "supercoppa italiana" in cl or "coppa italia femminile" in cl:
            return 10
        if "supercoppa" in cl or "fiba europe cup" in cl or "basketball champions league" in cl or "bbl bundesliga" in cl:
            return 9
        if " • " in cl:
            return 8
        if cl in ("egyptian premier league", "coppa di turchia"):
            return 7
        return 5

    best_by_key = {}
    for ev in eventi:
        sp = ev.get("sport", "")
        pair = None if sp in WINTER_SPORTS_GLOBAL else _extract_pair_safe(ev.get("evento", ""))
        if not pair:
            continue
        k = (ev.get("data", ""), sp, pair)
        c = (ev.get("competizione") or "").strip()
        sc = comp_score(c, sp)
        if k not in best_by_key or sc > best_by_key[k][0]:
            best_by_key[k] = (sc, c)
    for ev in eventi:
        sp = ev.get("sport", "")
        pair = None if sp in WINTER_SPORTS_GLOBAL else _extract_pair_safe(ev.get("evento", ""))
        if not pair:
            continue
        k = (ev.get("data", ""), sp, pair)
        if k in best_by_key and best_by_key[k][0] >= 5:
            cur_c = (ev.get("competizione") or "").strip()
            if comp_score(cur_c, sp) < best_by_key[k][0]:
                ev["competizione"] = best_by_key[k][1]
    return eventi


def _risolvi_multiplex_e_conflitti(eventi):
    MULTI_OK_SPORTS = {"Calcio", "NBA", "Basket", "College Basket (NCAA)", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball", "Tennis", "Futsal", "Curling"}
    by_slot_ch = {}
    for ev in eventi:
        sp, ch, paese = ev.get("sport"), ev.get("canale", ""), ev.get("paese", "")
        if sp not in MULTI_OK_SPORTS or not ch or ch in STREAMING_MULTI_CHANS or "(YouTube)" in ch or paese.startswith(("DAZN Free", "Giappone ABEMA")) or "Diretta Gol" in ev.get("evento", "") or "RedZone" in ev.get("evento", "") or "Crunch Time" in ev.get("evento", "") or ev.get("tipo") == "notv":
            continue
        pair = _extract_pair_safe(ev.get("evento", ""))
        if not pair:
            continue
        bucket = (int(ev["ora"][:2]) * 60 + int(ev["ora"][3:]) + 7) // 15
        by_slot_ch.setdefault((ev["data"], bucket, paese, ch, sp), []).append((pair, ev))
    drop_ids, extra_multiplex, pair_channels = set(), [], {}
    for (d_str, bucket, paese, ch, sp), items in by_slot_ch.items():
        if len({p for p, _ in items}) >= 3:
            for _, ev in items:
                drop_ids.add(id(ev))
            if sp == "Calcio" and (ch in ("M+ Liga de Campeones 4", "Canal+ Extra 4 PL", "Sky Sport 251", "Sky Sport Uno") or ("M+ Liga de Campeones" in ch and "Europa" in items[0][1].get("competizione", ""))):
                first = items[0][1]
                comp_base = first.get("competizione", "Calcio").split(" • ")[0]
                extra_multiplex.append({"data": d_str, "ora": first["ora"], "sport": "Calcio", "competizione": comp_base, "evento": f"Diretta Gol • {comp_base}", "paese": paese, "canale": ch, "link": first.get("link", "#"), "tipo": first.get("tipo", "pay"), "_live": True})
        else:
            for p, ev in items:
                pair_channels.setdefault((d_str, bucket, paese, sp, p), []).append(ev)
    for (d_str, bucket, paese, ch, sp), items in by_slot_ch.items():
        if len({p for p, _ in items}) == 2:
            for p, ev in items:
                if ev.get("tipo") == "pay" and any(id(alt) not in drop_ids and alt.get("canale") != ch for alt in pair_channels.get((d_str, bucket, paese, sp, p), [])):
                    drop_ids.add(id(ev))

    arena_seen = {}
    for ev in eventi:
        if id(ev) in drop_ids:
            continue
        ch_l = (ev.get("canale") or "").lower()
        if "arena" not in ch_l or ev.get("paese") not in ("Serbia", "Croazia", "Bosnia"):
            continue
        pair = _extract_pair_safe(ev.get("evento", ""))
        ntk = None if pair else _non_team_anchor_key(ev)
        sig = pair or ntk or norm_team_py(ev.get("evento", ""))
        if not sig:
            continue
        ak = (ev.get("data"), ev.get("paese"), ev.get("sport"), sig)
        mins = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
        prev = arena_seen.get(ak)
        if prev and abs(mins - prev[0]) <= 60:
            prev_ev = prev[1]
            if _arena_channel_priority(ev.get("canale")) < _arena_channel_priority(prev_ev.get("canale")):
                drop_ids.add(id(prev_ev))
                arena_seen[ak] = (mins, ev)
            else:
                drop_ids.add(id(ev))
        else:
            arena_seen[ak] = (mins, ev)

    darts_seen = {}
    for ev in eventi:
        if id(ev) in drop_ids or ev.get("sport") != "Snooker & Darts":
            continue
        ntk = _non_team_anchor_key(ev)
        if not ntk or ntk[0] != "darts":
            continue
        ch_l = (ev.get("canale") or "").lower()
        b_grp = "skysports" if "sky sports" in ch_l else ("skysport" if "sky sport" in ch_l else ("arena" if "arena" in ch_l else ("dazn" if "dazn" in ch_l else ch_l)))
        dk = (ev.get("data"), ev.get("paese"), b_grp, ntk)
        mins = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
        prev = darts_seen.get(dk)
        if prev and abs(mins - prev[0]) <= 45:
            prev_ev = prev[1]
            cur_prio = 0 if ("darts" in ch_l or "main event" in ch_l or "adrenalin" in ch_l) else 1
            prev_prio = 0 if ("darts" in prev_ev.get("canale", "").lower() or "main event" in prev_ev.get("canale", "").lower() or "adrenalin" in prev_ev.get("canale", "").lower()) else 1
            if cur_prio < prev_prio:
                drop_ids.add(id(prev_ev))
                darts_seen[dk] = (mins, ev)
            else:
                drop_ids.add(id(ev))
        else:
            darts_seen[dk] = (mins, ev)
    return [ev for ev in eventi if id(ev) not in drop_ids] + extra_multiplex


def _filtra_boxe_solo_main_event(eventi, manual_ids=None):
    manual_ids = manual_ids or set()
    boxe = [e for e in eventi if e.get("sport") == "Boxe"]
    if len(boxe) <= 1:
        return eventi

    def ch_grp(e):
        ch = (e.get("canale") or "").lower()
        for k in ("dazn", "sky sport", "rai", "espn", "polsat", "fightklub", "tnt", "triller", "rmc", "canal+"):
            if k in ch:
                return f"{e.get('paese', '')}:{k}"
        return f"{e.get('paese', '')}:{ch}"

    def bout_score(e):
        txt = f"{e.get('competizione', '')} {e.get('evento', '')} {e.get('_raw', '')}".lower()
        mins = int(e["ora"][:2]) * 60 + int(e["ora"][3:])
        return (100 if id(e) in manual_ids else 0) + (40 if "main event" in txt else 0) + (30 if "mondiale" in txt else (20 if "europeo" in txt else (10 if "titolo" in txt else 0))) + mins / 100.0

    drop_ids, by_grp = set(), {}
    for e in boxe:
        by_grp.setdefault((e.get("data", ""), ch_grp(e)), []).append(e)
    for items in by_grp.values():
        items.sort(key=lambda x: int(x["ora"][:2]) * 60 + int(x["ora"][3:]))
        clusters = []
        for it in items:
            m_it = int(it["ora"][:2]) * 60 + int(it["ora"][3:])
            if not clusters or m_it - int(clusters[-1][-1]["ora"][:2]) * 60 - int(clusters[-1][-1]["ora"][3:]) > 240:
                clusters.append([it])
            else:
                clusters[-1].append(it)
        for cl in clusters:
            best = max(cl, key=bout_score)
            best_pair = _extract_pair_safe(best.get("evento", ""))
            for it in cl:
                if id(it) in manual_ids or it is best:
                    continue
                it_pair = _extract_pair_safe(it.get("evento", ""))
                if not (best_pair and it_pair and best_pair == it_pair):
                    drop_ids.add(id(it))
    return [e for e in eventi if id(e) not in drop_ids]


def _rimuovi_nessuna_tv_ridondante(eventi):
    real_keys = set()
    for e in eventi:
        if e.get("tipo") == "notv":
            continue
        p = _extract_pair_safe(e.get("evento", ""))
        ntk = None if p else _non_team_anchor_key(e)
        real_keys.add((e.get("data", ""), e.get("sport", ""), p or ntk or norm_team_py(e.get("evento", ""))))
    return [
        e for e in eventi
        if e.get("tipo") != "notv"
        or (e.get("data", ""), e.get("sport", ""), _extract_pair_safe(e.get("evento", "")) or _non_team_anchor_key(e) or norm_team_py(e.get("evento", ""))) not in real_keys
    ]


def genera_descrizione_evento(ev, extra_note=""):
    sport, comp, tit = ev.get("sport", ""), (ev.get("competizione") or "").strip(), (ev.get("evento") or "").strip()
    paese = (ev.get("paese") or "").strip()
    low = f"{comp} {tit}".lower()
    if sport == "Calcio":
        if paese == "Egitto" or "egyptian" in low:
            base = "Egyptian Premier League: massima divisione del campionato egiziano di calcio."
        elif "inter" in low and "lazio" in low and "supercoppa" in low:
            base = "Supercoppa Italiana in gara secca tra campioni d'Italia e finalista di Coppa (supplementari e rigori in caso di parità)."
        else:
            cal_map = (
                ("serie a femminile", "Serie A eBay/Women: massima serie italiana femminile a girone unico."),
                ("serie a", "Serie A Enilive: massima divisione italiana a 20 squadre (girone all'italiana andata/ritorno)."),
                ("serie bkt", "Serie BKT: campionato cadetto italiano a 20 squadre che vale la promozione in Serie A."),
                ("coppa italia", "Coppa Italia Frecciarossa: torneo ad eliminazione diretta (in caso di parità si decide ai rigori nei turni secchi)."),
                ("supercoppa italiana", "Supercoppa Italiana: trofeo stagionale deciso in gara secca tra le vincitrici nazionali."),
                ("supercoppa", "Supercoppa nazionale tra le migliori squadre di campionato e coppa."),
                ("champions league femminile", "UEFA Women's Champions League: massima competizione europea femminile per club."),
                ("champions league", "UEFA Champions League: massima competizione europea per club (format a girone unico da 36 squadre, poi fase a eliminazione diretta)."),
                ("europa league", "UEFA Europa League: seconda coppa europea per club (girone unico a 36 squadre + playoff)."),
                ("conference league", "UEFA Conference League: terza competizione UEFA per club, trampolino europeo per molte piazze emergenti."),
                ("premier league", "Premier League: massima serie inglese, il campionato più seguito al mondo (38 giornate senza pausa invernale)."),
                ("fa cup", "FA Cup: la competizione calcistica più antica del mondo (nata nel 1871), aperta a centinaia di club inglesi."),
                ("coppa di lega inglese", "EFL Carabao Cup: coppa di lega inglese a eliminazione diretta riservata ai club di Premier ed EFL."),
                ("laliga", "LaLiga EA Sports: massima divisione spagnola a 20 squadre, storica casa di Real Madrid e Barcellona."),
                ("coppa del re", "Copa del Rey: coppa nazionale spagnola con gare secche fino ai quarti e semifinali andata/ritorno."),
                ("bundesliga", "Bundesliga: massima divisione tedesca a 18 squadre, celebre per stadi pieni e ritmi altissimi."),
                ("coppa di germania", "DFB-Pokal: coppa nazionale tedesca in gara secca con finale fissa all'Olympiastadion di Berlino."),
                ("ligue 1 (algeria)", "Ligue 1 Mobilis: massima divisione algerina."),
                ("ligue 1", "Ligue 1 McDonald's: massima divisione francese a 18 squadre."),
                ("coppa di francia", "Coupe de France: coppa nazionale francese aperta a tutti i club, anche dilettantistici e dei territori d'oltremare."),
                ("eredivisie", "Eredivisie: massima serie olandese, storicamente tra i campionati con la media gol più alta d'Europa."),
                ("liga portugal", "Liga Portugal Betclic: massima divisione portoghese dominata storicamente da Benfica, Porto e Sporting."),
                ("scottish premiership", "Scottish Premiership: massima serie scozzese con prima fase a 33 giornate e successivo split finale."),
                ("coppa di turchia", "Ziraat Türkiye Kupası: coppa nazionale turca (turni preliminari a eliminazione diretta, poi fase a gironi e turni finali)."),
                ("libertadores", "Copa Libertadores: la 'Champions League' del Sudamerica, il trofeo per club più prestigioso del continente."),
                ("sudamericana", "Copa Sudamericana: seconda coppa CONMEBOL per club sudamericani."),
                ("fifa intercontinental", "FIFA Intercontinental Cup: sfida globale tra le squadre campioni delle confederazioni continentali."),
                ("mondiali under 17", "Mondiali FIFA Under 17: vetrina mondiale dei talenti più giovani."),
                ("mondiali under 20", "Mondiali FIFA Under 20: massimo torneo giovanile FIFA per nazionali."),
                ("nations league", "UEFA Nations League: competizione europea per nazionali divisa in leghe con promozioni e Final Four."),
                ("qualificazioni mondiali", "Gara di qualificazione alla fase finale dei Mondiali FIFA."),
            )
            base = next((d for k, d in cal_map if k in low), f"Incontro di {comp or 'calcio'} in diretta.")
    elif sport == "NBA":
        if "crunch time" in low or "simulcast" in low:
            base = "Diretta simulcast NBA gratuita su YouTube con collegamenti rapidi dai campi in corso."
        elif "cup" in low:
            base = "NBA Cup: torneo in-season a eliminazione diretta con finale in campo neutro a Las Vegas."
        elif "playoff" in low:
            base = "Playoff NBA: serie al meglio delle 7 partite per il titolo."
        else:
            base = "NBA Regular Season: 82 partite a squadra per conquistare i Playoff (top 6 dirette, 7ª–10ª al Play-In)."
    elif sport == "Basket":
        base = next((d for k, d in (
            ("eurolega", "Turkish Airlines EuroLeague: massima competizione europea per club di basket (stagione regolare a girone unico, poi Play-In, Playoff e Final Four)."),
            ("eurocup", "BKT EuroCup: seconda coppa europea di pallacanestro, mette in palio il pass per la prossima Eurolega."),
            ("fiba europe cup", "FIBA Europe Cup: coppa continentale FIBA per club europei (gironi, secondo turno e playoff andata/ritorno)."),
            ("champions league", "Basketball Champions League (BCL): massima coppa europea organizzata dalla FIBA, con gironi seguiti da Play-In e Top 16."),
            ("bbl bundesliga", "easyCredit BBL: massima serie tedesca di pallacanestro con playoff finali."),
            ("endesa", "Liga Endesa (ACB): considerata uno dei campionati nazionali di basket più competitivi d'Europa."),
            ("serie a", "LBA Serie A Unipol: massimo campionato italiano di pallacanestro a 16 squadre."),
        ) if k in low), f"Incontro ufficiale di pallacanestro ({comp or 'torneo internazionale'}).")
    elif sport == "College Basket (NCAA)":
        base = "NCAA Division I Men's Basketball: basket universitario USA che porta alla celebre March Madness di marzo."
    elif sport == "Football Americano":
        base = "NFL: massima lega USA di football americano; ogni partita di Regular Season pesa tantissimo nella corsa ai Playoff verso il Super Bowl."
    elif sport == "College Football":
        base = "NCAA College Football: Bowl/Playoff di fine stagione tra i migliori programmi universitari americani, spesso davanti a oltre 70.000 spettatori." if "bowl" in low or "playoff" in low else "NCAA College Football: campionato universitario americano."
    elif sport == "Hockey su ghiaccio":
        base = "NHL: massima lega mondiale di hockey su ghiaccio (82 gare di Regular Season prima della corsa alla Stanley Cup)." if "nhl" in low else f"Incontro ufficiale di hockey su ghiaccio ({comp or 'torneo internazionale'})."
    elif sport == "Football Australiano":
        base = "Australian Football League (AFL): massima lega di football australiano su campi ovali da 18 giocatori per squadra."
    elif sport == "Sci Alpino":
        if re.search(r"madonna\s+di\s+campiglio|campiglio|3\s*tre", low):
            base = "3Tre di Madonna di Campiglio: leggendario slalom notturno sul Canalone Miramonti (dal 1950), deciso in due manche per somma dei tempi."
        elif "courchevel" in low and "slalom" in low:
            base = "Slalom notturno femminile di Coppa del Mondo FIS a Courchevel (due manche: somma dei tempi)."
        else:
            base = next((d for k, d in (
                ("super-g", "Supergigante di Coppa del Mondo FIS: gara veloce in manche unica che unisce velocità da discesa e curve tecniche."),
                ("discesa", "Discesa Libera di Coppa del Mondo FIS: prova regina della velocità su neve, oltre 130 km/h su manche unica."),
                ("gigante", "Slalom Gigante di Coppa del Mondo FIS: due manche su porte ampie, somma dei tempi (solo i migliori 30 accedono alla 2ª)."),
                ("slalom", "Slalom Speciale di Coppa del Mondo FIS: due manche tra pali snodati ravvicinati; in 2ª si parte in ordine inverso per i primi 30."),
            ) if k in low), "Tappa ufficiale di Coppa del Mondo FIS di Sci Alpino.")
    elif sport == "Sci Freestyle":
        base = next((d for k, d in (("ski cross", "Ski Cross FIS: batterie a eliminazione diretta con 4 atleti insieme tra salti e paraboliche."), ("skicross", "Ski Cross FIS: batterie a eliminazione diretta con 4 atleti insieme tra salti e paraboliche."), ("halfpipe", "Halfpipe FIS: evoluzioni acrobatiche valutate dai giudici sul mezzo tubo di neve."), ("slopestyle", "Slopestyle FIS: discesa acrobatica su rail e salti giudicata per difficoltà ed esecuzione."), ("big air", "Big Air FIS: trick spettacolari da un unico grande trampolino."), ("moguls", "Moguls FIS: discesa cronometrata sulle gobbe con due salti acrobatici.")) if k in low), "Prova ufficiale di Coppa del Mondo FIS Sci Freestyle.")
    elif sport == "Snowboard":
        base = "Tappa di Coppa del Mondo FIS Snowboard valida per la sfera di cristallo di specialità."
    elif sport == "Biathlon & Fondo":
        if "combinata nordica" in low:
            base = "Combinata Nordica FIS: unisce salto con gli sci e sci di fondo (i distacchi del trampolino diventano secondi di handicap in partenza)."
        elif "salto con gli sci" in low:
            base = "Salto con gli Sci FIS: punteggio combinato tra lunghezza del salto e stile di volo (NH = trampolino normale, LH = lungo)."
        elif "biathlon" in low:
            base = "Coppa del Mondo IBU di Biathlon: sci di fondo e tiro con carabina a terra e in piedi (ogni errore costa giro di penalità o minuto)."
        else:
            base = "Coppa del Mondo FIS di Sci di Fondo (tecnica classica o libera)."
    elif sport == "Slittino":
        if "doppio" in low:
            base = "Coppa del Mondo FIL Slittino Doppio: due manche ad oltre 130 km/h sul budello ghiacciato."
        elif "staffetta" in low:
            base = "Staffetta a squadre FIL: singolo uomini, singolo donne e doppio si passano il testimone toccando un pannello sul ghiaccio."
        else:
            base = "Coppa del Mondo FIL di Slittino: due manche cronometrate al millesimo su pista artificiale ghiacciata."
    elif sport == "Bob & Skeleton":
        if "monobob" in low:
            base = "Monobob femminile IBSF: discesa individuale su bob monoposto in due manche per somma dei tempi."
        elif "skeleton" in low:
            base = "Skeleton IBSF: discesa individuale prona a testa in avanti su pista ghiacciata in due manche."
        elif "bob a 4" in low:
            base = "Bob a 4 IBSF: equipaggi di 4 atleti (pilota e 3 spingitori) su due manche cronometrate."
        else:
            base = "Bob a 2 IBSF: sfida in due manche tra pilota e frenatore per somma dei tempi."
    elif sport == "Pattinaggio":
        base = "Short Track ISU: batterie a eliminazione diretta su anello corto da 111m, celebri per sorpassi e colpi di scena." if "short track" in low else ("Speed Skating ISU: sfide cronometrate sul classico anello lungo da 400m." if ("velocit" in low or "speed skating" in low) else "Pattinaggio di Figura ISU: programma corto e libero valutati su tecnica ed espressività.")
    elif sport == "Pallavolo":
        if "coppa italia femminile" in low:
            base = "Coppa Italia Frecciarossa Serie A1 femminile: quarto di finale in gara secca che assegna il pass per la Final Four."
        elif "superlega" in low:
            base = "SuperLega Credem Banca: massima serie italiana maschile, considerata tra i campionati più forti al mondo."
        elif "lvf a1" in low or "serie a1 femminile" in low:
            base = "Serie A1 Tigotà: massima serie italiana femminile, casa delle stelle olimpiche azzurre."
        else:
            base = f"Incontro ufficiale di pallavolo ({comp or 'torneo internazionale'})."
    elif sport == "Pallanuoto":
        if "coppa italia" in low and "pro recco" in low and "brescia" in low:
            base = "Finale Coppa Italia maschile di pallanuoto: il grande classico italiano tra Pro Recco e AN Brescia."
        else:
            base = "Torneo internazionale World Aquatics di pallanuoto tra nazionali." if "world cup" in low else "Incontro ufficiale di pallanuoto."
    elif sport == "Pallamano":
        if "supercoppa italiana" in low:
            base = "Supercoppa Italiana FIGH di pallamano: trofeo assegnato in gara secca."
        else:
            base = "Campionato Europeo EHF di pallamano tra nazionali." if "europei" in low else f"Incontro ufficiale EHF di pallamano ({comp or 'torneo europeo'})."
    elif sport == "Snooker & Darts":
        if "pdc" in low:
            base = "PDC World Darts Championship: il mondiale di freccette dall'iconica Alexandra Palace di Londra (eliminazione diretta)."
        else:
            base = f"Evento ufficiale di {comp or sport}."
    elif sport == "Equitazione":
        base = "Coppa del Mondo FEI Dressage: Grand Prix Freestyle su base musicale." if "dressage" in low else "Competizione equestre internazionale del circuito ufficiale FEI."
    elif sport == "Boxe":
        base = f"Main event in diretta valida per {comp}." if comp and comp != "Boxe Internazionale" else "Main event internazionale di pugilato professionistico in diretta."
    elif sport == "Motorsport":
        if "wrc" in low or "rally" in low:
            base = "FIA World Rally Championship (WRC): prove speciali su strada e sterrato cronometrate al decimo di secondo."
        elif "dakar" in low:
            base = "Rally Dakar: la maratona motoristica più estrema del mondo tra deserto, dune e navigazione a roadbook."
        else:
            base = f"Evento motoristico internazionale ({comp or 'Motorsport'})."
    elif sport in ("Formula 1", "MotoGP"):
        base = f"Sessione ufficiale del Campionato del Mondo ({comp or sport})."
    elif sport == "Ciclismo":
        if "azencross" in low or "loenhout" in low or CX_TROFEE_RE.search(low):
            base = "Ciclocross X2O Badkamers Trofee (tappa di Azencross a Loenhout, Belgio): circuito tecnico di fango, sabbia e ostacoli a tempo."
        else:
            base = "Corsa ufficiale del calendario ciclistico internazionale."
    else:
        base = f"Evento ufficiale di {sport}" + (f" ({comp})" if comp and comp.lower() != sport.lower() else "") + "."

    parts = [base]
    fase = estrai_fase_it(f"{comp} {tit}", sport)
    if fase and fase.lower() not in base.lower() and fase.lower() != "regular season":
        parts.append(f"Fase: {fase}.")
    if extra_note and extra_note.lower() not in base.lower():
        parts.append(f"{extra_note}.")
    return " ".join(parts)


LAST_DROP_TOP = {}


def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=None, tv8_differite=None, tv8_dirette=None, past_history=None, hidden_rules=None):
    manual_ids = {id(m) for m in manuali}
    tv8_differite, tv8_dirette, hidden_rules = tv8_differite or [], tv8_dirette or [], hidden_rules or []
    try:
        from fonti_italia_eu import LAST_WINTER_VENUES as real_venues_low
    except ImportError:
        real_venues_low = set()

    it_winter_slots = _build_it_winter_slots(it_events)
    it_day_venues = {}
    for (d_s, _sp), sl_list in it_winter_slots.items():
        for _m, _sd, vt in sl_list:
            if vt:
                it_day_venues.setdefault(d_s, set()).update(vt)

    FULL_CALENDAR_COMPS = {
        "Serie A", "Coppa Italia", "Supercoppa", "Supercoppa Italiana", "Serie BKT",
        "Premier League", "FA Cup", "Coppa di Lega Inglese", "LaLiga", "Coppa del Re",
        "Bundesliga", "Coppa di Germania", "Ligue 1", "Coppa di Francia", "Eredivisie",
        "Liga Portugal", "Scottish Premiership", "Coppa di Turchia",
        "Champions League", "Champions League Femminile", "Europa League", "Conference League",
        "Coppa Libertadores", "Coppa Sudamericana", "Coppa del Mondo",
        "Nations League", "Mondiali", "Mondiali Femminili", "Europei",
        "NBA", "NCAA Basket", "NFL", "NHL", "Eurolega", "Eurocup",
        "Basketball Champions League", "Basket Champions League", "FIBA Europe Cup", "Liga Endesa",
    }
    # Leghe che vanno in FAIL-CLOSED anche se oggi hanno 0 partite in calendario (pausa natalizia!)
    STRICT_ZERO_OK_COMPS = {
        "Champions League", "Europa League", "Conference League",
        "LaLiga", "Serie A", "Serie BKT", "Bundesliga", "Ligue 1", "Premier League",
        "Liga Portugal", "Scottish Premiership",
        "Coppa Libertadores", "Coppa Sudamericana", "Coppa del Mondo", "Mondiali",
        "Basketball Champions League", "Basket Champions League", "FIBA Europe Cup",
        "Liga Endesa", "Eurolega", "Eurocup",
    }
    BACK_TO_BACK_SPORTS = {"NBA", "Basket", "Hockey su ghiaccio", "Baseball", "College Basket (NCAA)"}
    STRICT_FREE_WORLD = {
        "Svezia", "Norvegia", "Danimarca", "Finlandia", "Irlanda", "Olanda", "Slovacchia", "Lussemburgo", "Lituania", "Lettonia", "Ucraina",
        "Slovenia", "Estonia", "Islanda", "Georgia", "Macedonia del Nord", "Montenegro", "Moldavia", "Israele", "Russia", "Azerbaigian",
        "Australia", "Nuova Zelanda", "Canada", "Giappone", "Cina", "Corea del Sud", "Indonesia", "Malesia", "Singapore", "Hong Kong",
        "Thailandia", "Kazakistan", "India", "Iran", "Messico", "Argentina", "Cile", "Colombia", "Perù", "Uruguay", "Ecuador",
        "Costa Rica", "Rep. Dominicana", "El Salvador", "Panama", "Honduras", "Guatemala",
        "Sudafrica", "Marocco", "Algeria", "Tunisia", "Costa d'Avorio", "Togo", "Ghana", "Senegal", "Nigeria", "Kenya",
        "Emirati Arabi", "Qatar", "Kuwait", "Bahrein", "Oman", "Giordania", "Egitto", "Bulgaria", "Malta",
    }
    LATAM_COUNTRIES = {"Messico", "Argentina", "Cile", "Colombia", "Perù", "Uruguay", "Ecuador", "Costa Rica", "Rep. Dominicana", "El Salvador", "Panama", "Honduras", "Guatemala"}
    NON_PAIR_SPORTS = WINTER_SPORTS_GLOBAL | {"Equitazione", "Scherma", "Tiro a Segno", "Nuoto", "Atletica", "Ginnastica", "Ciclismo", "UFC & MMA", "Motorsport", "Golf", "Vela", "Triathlon"}
    MATCH_SPORTS = {"Calcio", "NBA", "Basket", "College Basket (NCAA)", "Football Americano", "College Football", "Football Australiano", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball", "Futsal"}

    by_pair, by_comp, tennis_fx, past_match_dts, winter_fx_dts = {}, {}, [], {}, []
    handball_fx_count = 0
    for fx in real_fixtures:
        if fx.get("comp") == "__EXCLUDED__":
            continue
        if fx.get("sport") == "Pallamano":
            handball_fx_count += 1
        if fx.get("sport") in WINTER_SPORTS_GLOBAL or (fx.get("sport") == "Ciclismo" and "ciclocross" in (fx.get("comp") or "").lower()):
            winter_fx_dts.append(fx["dt"])
        for pk in fx["keys_list"]:
            by_pair.setdefault(pk, []).append(fx)
            if fx.get("sport"):
                past_match_dts.setdefault((fx["sport"], pk), []).append(fx["dt"])
        if fx["comp"]:
            by_comp.setdefault((fx["sport"], fx["comp"]), []).append(fx)
        if fx["sport"] == "Tennis" and fx.get("t1") and fx.get("t2"):
            tennis_fx.append(fx)
    for h in (past_history or []):
        past_match_dts.setdefault((h["sport"], h["pair"]), []).append(h["dt"])

    tennis_active_players = {tk for fx in tennis_fx if MIN_DT - timedelta(days=1) <= fx["dt"] <= MAX_DT for tk in fx.get("team_keys", set()) if len(tk) >= 3}
    ev_dt = lambda ev: datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
    f1_real_dts = [fx["dt"] for fx in real_fixtures if fx.get("sport") == "Formula 1"]
    IT_WINTER_CHANS = {
        "Discovery+", "HBO Max IT", "Eurosport 1 IT", "Eurosport 2 IT", "Eurosport 1 DE", "Eurosport 2 DE",
        "Rai 1", "Rai Sport", "Rai 2", "RaiPlay", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3", "FISG TV", "DAZN IT",
        "Skating ISU (YouTube)", "FIL Luge (YouTube)", "FIS TV (YouTube)", "Ski & Snowboard World Cup (YouTube)", "IBSF (YouTube)", "IBU Biathlon (YouTube)",
        "CBC Sports (Stream)", "CBC", "CBC Gem", "TVer", "ABEMA", "Eurovision Sport", "RSI La 2", "RSI Play", "Suspilne Sport",
        "ORF 1", "ORF SPORT +", "ServusTV", "Das Erste", "ZDF", "SVT 1", "SVT 2", "NRK 1", "NRK 2", "Yle TV2",
        "TVP Sport", "ČT sport", "ČT sport Plus", "STVR :Šport", "HRT 2", "TV Slovenija 2", "CCTV-5", "CCTV-5+", "Nessuna TV / Streaming",
    }

    def _winter_today_ok(dt_e, sport_e, txt_e):
        d_s = dt_e.strftime("%Y-%m-%d")
        mins_e = dt_e.hour * 60 + dt_e.minute
        sd_e = _winter_subdisc(txt_e)
        vt_e = _extract_winter_venue_tokens(txt_e)
        for s_m, s_sd, s_vt in it_winter_slots.get((d_s, sport_e), []):
            if abs(mins_e - s_m) <= 75:
                if sd_e and s_sd and sd_e != s_sd:
                    continue
                if vt_e and s_vt and not (vt_e & s_vt):
                    continue
                return True
        if (d_s, sport_e) in LAST_WINTER_FX_DAYS and _winter_live_hour_ok(dt_e, txt_e.lower()):
            fx_sds = LAST_WINTER_DAY_SUBDISCS.get((d_s, sport_e), set())
            fx_vts = LAST_WINTER_DAY_VENUES.get(d_s, set())
            if sd_e and fx_sds and sd_e not in fx_sds:
                return False
            if vt_e and fx_vts and not (vt_e & fx_vts):
                return False
            return True
        return False

    drop_reasons, fase1, it_trusted_dropped = Counter(), [], []
    for ev in tutti:
        ev.setdefault("tipo", "free")
        paese, canale = ev.get("paese", ""), _clean_ch_name(ev.get("canale", ""))
        ev["canale"] = canale
        ch_low = canale.lower()
        if "art sport" in ch_low or "artmotion" in ch_low or "art motion" in ch_low:
            paese = ev["paese"] = "Albania"
        if is_channel_blocked(canale, paese) or _is_foreign_domestic(canale, paese):
            drop_reasons["canale_bloccato"] += 1
            continue
        if _is_hidden_by_box(ev, hidden_rules):
            drop_reasons["nascosto_da_box"] += 1
            continue
        if id(ev) in manual_ids:
            fase1.append(ev)
            continue

        if FORCE_PAY_CHANNELS_RE.search(ch_low):
            ev["tipo"] = "pay"
        elif ev.get("tipo") != "notv" and not ev.get("_force_free") and not paese.startswith(("DAZN Free", "Giappone ABEMA")) and "(youtube)" not in ch_low and re.search(PAY_NETWORK_RE, ch_low):
            ev["tipo"] = "pay"
        if ev.get("tipo") == "pay" and paese not in ALLOWED_PAY_COUNTRIES:
            drop_reasons["pay_paese"] += 1
            continue

        dt = ev_dt(ev)
        _normalize_event_sport_and_comp(ev, dt=dt)
        sport, comp = ev.get("sport", ""), ev.get("competizione", "")
        titolo = _clean_ev_title(ev.get("evento", ""))
        ev["evento"] = titolo
        if not titolo or len(titolo) < 4:
            drop_reasons["titolo_vuoto"] += 1
            continue
        if ch_low in NON_SPORT_EPG_CHANNELS:
            drop_reasons["canale_film_non_sport"] += 1
            continue

        is_it_trusted = (not ev.get("_epg")) and bool(ev.get("_live")) and (paese in ("Italia", "Italia YouTube", "DAZN Free Italia"))

        raw_txt = (ev.get("_raw") or titolo).lower()
        txt_check = f"{comp} {titolo} {raw_txt}"
        txt_check_lat = translit_greek(translit_cyrillic(txt_check))

        if BR_BASKET_EXCL_RE.search(txt_check_lat):
            drop_reasons["basket_brasiliano_escluso"] += 1
            continue
        if EG_COMP_EXCL_RE.search(txt_check_lat):
            drop_reasons["egitto_escluso"] += 1
            continue
        if UAE_EXCL_RE.search(txt_check_lat):
            drop_reasons["uae_league_esclusa"] += 1
            continue
        if re.search(ABA_EXCL_REGEX, txt_check_lat, re.I):
            drop_reasons["aba_league_esclusa"] += 1
            continue
        if HARD_REPLAY_RE.search(f"{comp} {titolo}") or HARD_REPLAY_RE.search(raw_txt):
            drop_reasons["replica_o_spazzatura_hard"] += 1
            continue
        if sport in WINTER_SPORTS_GLOBAL and WINTER_PLACEHOLDER_RE.match(titolo.strip()):
            drop_reasons["winter_placeholder"] += 1
            continue
        if sport in WINTER_SPORTS_GLOBAL and not is_it_trusted:
            if _is_stale_winter_venue_event(ev, it_day_venues=it_day_venues):
                drop_reasons["winter_venue_fuori_calendario"] += 1
                continue
            if ev.get("_epg") and not ev.get("_winter_verified") and not _winter_today_ok(dt, sport, txt_check):
                drop_reasons["winter_no_today_conf"] += 1
                continue
        if _REMOVED_LEAGUES_AGG_RE.search(txt_check_lat):
            drop_reasons["lega_rimossa_az_in"] += 1
            continue
        if dt.month in (11, 12, 1, 2) and re.search(r"\bindy\s*car\b", txt_check_lat, re.I):
            drop_reasons["indycar_fuori_stagione"] += 1
            continue
        # Dakar parte a gennaio -> a dicembre sono solo speciali/repliche!
        if sport == "Motorsport" and re.search(r"\bdakar\b", txt_check_lat, re.I) and dt.month == 12 and not ev.get("_fx_confirmed"):
            drop_reasons["motori_fuori_stagione"] += 1
            continue
        if sport == "Motorsport" and re.search(r"\bwrc\b", txt_check_lat, re.I) and ev.get("_epg"):
            if (NOW.month == 12 or (NOW.month == 1 and NOW.day < 18)) and not ev.get("_fx_confirmed"):
                drop_reasons["wrc_fuori_stagione"] += 1
                continue
        if (sport == "Judo & Lotta" or canale in ("Dubai Sports 2", "Dajto")) and ev.get("_epg") and not ev.get("_live"):
            drop_reasons["replica_senza_live"] += 1
            continue

        if sport == "Pallamano" and ev.get("_epg") and handball_fx_count == 0 and not is_it_trusted:
            if (not ev.get("_live")) or dt.hour < 11:
                drop_reasons["pallamano_no_live_no_fx"] += 1
                continue

        if sport == "Vela":
            if (ev.get("_epg") and not ev.get("_live")) or (
                re.search(r"\b(?:sail\s*gp|america['’]?s\s+cup)\b", txt_check, re.I)
                and (_EUROPE_SAIL_VENUES_RE.search(txt_check) and (dt.hour < 9 or dt.hour >= 21))
                and not ev.get("_fx_confirmed")
            ):
                drop_reasons["vela_replica"] += 1
                continue
            if re.search(r"\b(?:sail\s*gp|america['’]?s\s+cup)\b", txt_check, re.I) and not ev.get("_live"):
                drop_reasons["vela_replica"] += 1
                continue

        m_dt_exp = _EXPLICIT_DATE_RE.search(titolo)
        if m_dt_exp:
            try:
                if datetime(int(m_dt_exp.group(3)), int(m_dt_exp.group(2)), int(m_dt_exp.group(1))).date() < (NOW.date() - timedelta(days=1)):
                    drop_reasons["data_passata_titolo"] += 1
                    continue
            except Exception:
                pass
        if (
            BANNED_EVENT_RE.search(txt_check_lat)
            or re.search(MASL_EXCL_REGEX, txt_check_lat, re.I)
            or re.search(r"\b(?:chevalier|princesse|migali)\b", txt_check_lat, re.I)
            or re.search(BR_VOLLEY_EXCL_REGEX, txt_check_lat, re.I)
            or (re.search(BR_VOLLEY_DOMESTIC_CLUBS_RE, txt_check_lat, re.I) and not VOLLEY_INTL_ALLOW_RE.search(txt_check_lat))
            or re.search(AUSTRIA_BASKET_REGEX, txt_check_lat, re.I)
            or re.search(r"\b(?:further\s+coverage|coverage\s+from\s+the)\b", txt_check_lat, re.I)
        ):
            drop_reasons["evento_bannato"] += 1
            continue
        if re.search(REPLAY_REGEX, txt_check_lat, re.I) and not ev.get("_fx_confirmed"):
            if not ev.get("_live") or re.search(r"\b(?:zv\.?|zeitversetzt|replay|differita|replica|highlights?|hl\s+)\b", txt_check_lat, re.I):
                drop_reasons["replica_titolo"] += 1
                continue
        if sport == "Boxe" and (not ev.get("_live") or BOXE_EXCL_RE.search(txt_check_lat) or re.search(REPLAY_REGEX, txt_check_lat, re.I)):
            drop_reasons["boxe_non_diretta_o_undercard"] += 1
            continue
        if sport == "NBA" and not _NBA_FRANCHISES_RE.search(translit_greek(titolo)) and "crunch time" not in txt_check.lower() and "simulcast" not in txt_check.lower():
            sport = ev["sport"] = "Basket"
            if comp == "NBA":
                comp = ev["competizione"] = "Basket"
        if sport == "Football Americano" and "lmc" in comp.lower():
            sport = ev["sport"] = "UFC & MMA"
        if sport == "Football Americano" and "laliga" in comp.lower():
            comp = ev["competizione"] = "Football Americano"

        is_u17_u20 = bool(re.search(r"\b(?:fifa\s+u-?(?:17|20)|(?:mondiali|world\s+cup|copa\s+mundial)[^.\n]{0,30}(?:u-?(?:17|20)|under\s*(?:17|20))|(?:italia|italy|spagna|spain)[^.\n]{0,20}(?:u-?17|under\s*17))\b", txt_check_lat, re.I))
        if not is_u17_u20 and re.search(SECONDA_DIVISIONE_REGEX, txt_check_lat, re.I) and not (sport == "Calcio" and re.search(r"\bserie\s*b(?:kt)?\b", txt_check_lat, re.I) and paese in ("Italia", "DAZN Free Italia", "Europa")):
            drop_reasons["seconda_divisione"] += 1
            continue
        if sport == "Calcio" and not re.search(EURO_CUPS_REGEX, txt_check_lat, re.I) and any(re.search(rx, txt_check_lat, re.I) for rx in (CZECH_CALCIO_REGEX, HUNGARY_CALCIO_REGEX, CROATIA_CALCIO_REGEX, ALBANIA_CALCIO_REGEX, UK_MINOR_CALCIO_REGEX, CYPRUS_CALCIO_REGEX, SLOVAKIA_CALCIO_REGEX, CENTROAMERICA_CALCIO_REGEX)):
            drop_reasons["calcio_minore"] += 1
            continue
        if sport == "Calcio" and re.search(CALCIO_FEMMINILE_REGEX, txt_check_lat, re.I) and not re.search(CALCIO_FEMMINILE_TOP_RE, txt_check_lat, re.I):
            drop_reasons["calcio_femm_minore"] += 1
            continue
        if re.match(r"^(?:direct|diretta|live)$", titolo.strip(), re.I) or (sport == "Golf" and not re.search(GOLF_ALLOWED_REGEX, txt_check_lat, re.I)):
            drop_reasons["generico_o_golf"] += 1
            continue
        if canale == "TV8" and ev.get("_epg") and _is_tv8_differita(ev.get("data", ""), sport, raw_txt, bool(ev.get("_live")), dt, tv8_differite, tv8_dirette):
            drop_reasons["tv8_differita"] += 1
            continue
        if (sport == "MotoGP" and ev.get("_epg") and NOW.month in (12, 1)) or (sport == "Formula 1" and ev.get("_epg") and "formula e" not in txt_check.lower() and not any(abs((dt - fdt).total_seconds()) <= 86400 * 3 for fdt in f1_real_dts) and NOW.month in (12, 1) and NOW.day >= 9):
            drop_reasons["motori_fuori_stagione"] += 1
            continue

        comp_parts = comp.split(" • ", 1)
        comp_base = comp_parts[0].strip()
        if comp_base == "Match Sconosciuto" or re.match(r"^(?:sport\w*|sports\w*|esporte\w*|:?[šs]port|basquete|voleibol|v[ôo]lei|voleybol|futebol|fu[ßs]ball|futbolli.*|[ée]l[őo]\s*k[öo]zvet[íi]t[ée]s|entertainment.*|kinderen.*)$", comp_base, re.I):
            comp_base = sport
            comp = ev["competizione"] = f"{sport}{f' • {comp_parts[1].strip()}' if len(comp_parts) > 1 else ''}"
        comp_stage = f" • {comp_parts[1].strip()}" if len(comp_parts) > 1 else ""

        if sport == "UFC & MMA":
            ufc_cands = [fx for fx in by_comp.get(("UFC & MMA", "UFC"), []) if -60 <= (dt - fx["dt"]).total_seconds() / 60 <= 360]
            if ufc_cands:
                ufc0 = ufc_cands[0]
                if ufc0.get("ufc_title"):
                    ev["evento"] = ufc0["ufc_title"]
                if ufc0.get("venue"):
                    ev["competizione"] = f"UFC • {ufc0['venue']}"
                ev["_fx_confirmed"] = True
            elif ev.get("_epg") and not ev.get("_live"):
                drop_reasons["ufc_fuori_finestra"] += 1
                continue

        if sport == "Pallavolo" and not is_it_trusted and (dt.hour < 13 or dt.hour >= 23) and not re.search(r"\b(?:vnl|mondial|mundial|club\s+world|champions|beach\s*volley|beach\s+pro\s+tour|itapema)\b", txt_check.lower()):
            drop_reasons["volley_orario"] += 1
            continue
        if sport == "Ciclismo" and ev.get("_epg") and not CX_TROFEE_RE.search(txt_check) and (not ev.get("_live") or dt.hour < 9 or dt.hour >= 20):
            drop_reasons["ciclismo_epg"] += 1
            continue

        is_americas_asia_oceania = bool(re.search(
            r"\b(?:river|belgrano|boca|racing|libertadores|sudamericana|argentin|brasil|mexic|liga\s+mx|mls|copa\s+am[ée]rica|conmebol|a-?league|j-?league|k-?league)\b",
            txt_check.lower(),
        ))
        if sport in ("Calcio", "Rugby") and 0 <= dt.hour < 10 and not is_americas_asia_oceania and not is_it_trusted:
            drop_reasons["replica_notturna_calcio_rugby"] += 1
            continue

        pair = None if sport in NON_PAIR_SPORTS else _extract_pair_safe(titolo)
        if not pair and sport not in NON_PAIR_SPORTS:
            pair, rescued_ev = match_pair_senza_trattino(titolo, by_pair)
            if pair and rescued_ev:
                ev["evento"] = rescued_ev

        if (not pair or pair not in by_pair) and (sport in MATCH_SPORTS or sport in ("Tennis", "Match Sconosciuto")):
            fuzzy_fx = _fuzzy_find_fixture(titolo, "" if sport == "Match Sconosciuto" else sport, dt, real_fixtures) or (_resolve_single_team_fixture(titolo, sport, dt, real_fixtures) if not pair and sport in ("Calcio", "NBA", "Basket", "College Basket (NCAA)", "Pallamano") else None)
            if fuzzy_fx and fuzzy_fx.get("keys_list"):
                if sport == "Match Sconosciuto" and fuzzy_fx["sport"]:
                    sport = ev["sport"] = fuzzy_fx["sport"]
                pair, ev["evento"] = fuzzy_fx["keys_list"][0], f"{fuzzy_fx['t1']} - {fuzzy_fx['t2']}"
                if fuzzy_fx.get("extra_note"):
                    ev["_extra_note"] = fuzzy_fx["extra_note"]
                if fuzzy_fx["comp"]:
                    comp_base = fuzzy_fx["comp"]
                    rnd_s = f" • {fuzzy_fx['round']}" if fuzzy_fx.get("round") and not comp_stage else comp_stage
                    comp = ev["competizione"] = f"{comp_base}{rnd_s}"

        if sport == "Match Sconosciuto":
            if pair and pair in by_pair:
                fx_cands = [x for x in by_pair[pair] if -45 <= (dt - x["dt"]).total_seconds() / 60 <= 45]
                if not fx_cands or not fx_cands[0].get("sport") or fx_cands[0].get("comp") == "__EXCLUDED__":
                    drop_reasons["match_sconosciuto_non_risolto"] += 1
                    continue
                fx0 = fx_cands[0]
                sport = ev["sport"] = fx0["sport"]
                comp_base = fx0["comp"] or sport
                rnd_s = f" • {fx0['round']}" if fx0.get("round") and not comp_stage else comp_stage
                comp = ev["competizione"] = f"{comp_base}{rnd_s}"
                if fx0.get("extra_note"):
                    ev["_extra_note"] = fx0["extra_note"]
                if fx0.get("t1") and fx0.get("t2"):
                    ev["evento"] = f"{fx0['t1']} - {fx0['t2']}"
            else:
                drop_reasons["match_sconosciuto_non_risolto"] += 1
                continue

        if not pair and not is_it_trusted and sport not in NON_PAIR_SPORTS and sport != "Boxe" and (sport, comp_base) in by_comp and "crunch time" not in txt_check.lower() and "simulcast" not in txt_check.lower():
            cand_fx = list({tuple(fx["keys_list"][0]): fx for fx in by_comp[(sport, comp_base)] if fx.get("keys_list") and -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45}.values())
            if not cand_fx and sport != "UFC & MMA":
                drop_reasons["comp_senza_match_ora"] += 1
                continue
            if len(cand_fx) == 1:
                ev["evento"], pair = f"{cand_fx[0]['t1']} - {cand_fx[0]['t2']}", cand_fx[0]["keys_list"][0]
                if cand_fx[0].get("extra_note"):
                    ev["_extra_note"] = cand_fx[0]["extra_note"]
            elif len(cand_fx) > 1 and re.search(r"\b(?:konferenz|multiplex|simulcast|diretta\s+gol|multi|red\s*zone)\b", raw_txt):
                ev["evento"] = "NFL RedZone" if (sport in ("Football Americano", "College Football") or "red" in raw_txt) else f"Diretta Gol • {comp_base}"
            elif len(cand_fx) > 1:
                drop_reasons["comp_ambigua_no_pair"] += 1
                continue

        # === NUOVA VERIFICA FAIL-CLOSED (tolto il vecchio elif che saltava full_calendar_no_match!) ===
        confirmed_by_espn, best_fx = False, None
        if pair and pair in by_pair:
            fx_list = [fx for fx in by_pair[pair] if not fx["sport"] or fx["sport"] == sport]
            tol_m = 90 if sport in ("NBA", "Basket", "College Basket (NCAA)", "Pallavolo", "Pallamano", "Hockey su ghiaccio") else 45
            fx_now = [fx for fx in fx_list if -tol_m <= (dt - fx["dt"]).total_seconds() / 60 <= tol_m] if fx_list else []
            if fx_list and not fx_now and not is_it_trusted:
                drop_reasons["replica_fuori_finestra_fixture"] += 1
                continue
            best_fx = next((fx for fx in fx_now if fx.get("comp")), fx_now[0]) if fx_now else None
            if best_fx:
                confirmed_by_espn = True
                ev["_fx_confirmed"] = True
                if best_fx.get("extra_note"):
                    ev["_extra_note"] = best_fx["extra_note"]
                if abs((best_fx["dt"] - dt).total_seconds()) <= 5400:
                    dt = best_fx["dt"]
                    ev["data"], ev["ora"] = dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
                if best_fx["comp"]:
                    comp_base = best_fx["comp"]
                    rnd_s = f" • {best_fx['round']}" if best_fx.get("round") else ""
                    comp = ev["competizione"] = f"{comp_base}{rnd_s}"
                if best_fx.get("t1") and best_fx.get("t2") and "Diretta Gol" not in ev.get("evento", "") and "RedZone" not in ev.get("evento", ""):
                    ev["evento"] = f"{best_fx['t1']} - {best_fx['t2']}"

        # Controllo storico 60gg SEPARATO (non più elif!)
        if not confirmed_by_espn and pair and (sport, pair) in past_match_dts:
            deltas = [(dt - pdt).total_seconds() for pdt in past_match_dts[(sport, pair)] if (dt - pdt).total_seconds() > 7200]
            if deltas:
                if sport in BACK_TO_BACK_SPORTS:
                    if ev.get("_epg") or any(d <= 64800 for d in deltas):
                        drop_reasons["replica_storico_60gg"] += 1
                        continue
                elif ev.get("_epg") or any(d <= 5184000 for d in deltas):
                    if not (not ev.get("_epg") and ev.get("_live") and min(deltas) >= 518400):
                        drop_reasons["replica_storico_60gg"] += 1
                        continue

        # FAIL-CLOSED sulle leghe con calendario reale (anche se oggi hanno 0 partite!)
        is_special_multi = ("Diretta Gol" in ev.get("evento", "") or "RedZone" in ev.get("evento", "") or "Crunch Time" in ev.get("evento", ""))
        if not confirmed_by_espn and not is_it_trusted and not is_special_multi and pair:
            if comp_base in STRICT_ZERO_OK_COMPS:
                drop_reasons["full_calendar_no_match"] += 1
                continue
            if comp_base in FULL_CALENDAR_COMPS and len(by_comp.get((sport, comp_base), [])) >= 1:
                drop_reasons["full_calendar_no_match"] += 1
                continue

        # Blocco stretto sui canali esteri pieni di repliche 24/7 (Magenta GR, Sport TV 2/3 PT, Sport en France, Sky Sport Mix DE, ORF SPORT +, DAZN LaLiga)
        if (ev.get("_strict_live_check") or REPLAY_HEAVY_CHANS_RE.match(canale)) and not confirmed_by_espn and not ev.get("_winter_verified"):
            if not ev.get("_live") or ch_low.startswith(("magenta sport", "sport tv 2", "sport tv 3", "sky sport mix de", "sport en france", "dazn laliga")):
                drop_reasons["replay_heavy_no_fixture"] += 1
                continue

        # Anti-replica fasce orarie impossibili (Eurolega, Basket EU, NBA, NHL)
        if sport == "Basket" and dt.hour < 11 and not confirmed_by_espn:
            drop_reasons["basket_mattina_replica"] += 1
            continue
        if sport == "Basket" and ("eurolega" in comp_base.lower() or "euroleague" in txt_check.lower()) and dt.hour < 15 and not confirmed_by_espn:
            drop_reasons["eurolega_mattina_replica"] += 1
            continue
        if sport == "NBA" and 7 <= dt.hour < 17 and not confirmed_by_espn:
            drop_reasons["nba_mattina_replica"] += 1
            continue
        if sport == "Hockey su ghiaccio" and 6 <= dt.hour < 12 and not confirmed_by_espn:
            drop_reasons["hockey_mattina_replica"] += 1
            continue
        if sport == "Calcio" and not confirmed_by_espn and not is_it_trusted and (comp_base in _LIVE_VERIFIED_FALLBACK_COMPS or canale in ("DFB Play", "M4 Sport")):
            if canale in ("DFB Play", "M4 Sport") or (ev.get("_epg") and comp_base in _LIVE_VERIFIED_FALLBACK_COMPS):
                drop_reasons["calcio_coppa_o_naz_replica"] += 1
                continue

        if sport == "Football Americano" and best_fx and best_fx.get("nets") and paese == "USA":
            nets_u = best_fx["nets"]
            if (canale == "ESPN" and "ESPN" not in nets_u) or (canale == "ESPN2" and "ESPN2" not in nets_u and "manning" not in raw_txt) or (canale == "ESPN Deportes" and "ESPN DEPORTES" not in nets_u and "ESPN" not in nets_u) or (canale == "ESPNews" and "ESPNEWS" not in nets_u) or (canale == "NFL Network" and not any("NFL" in n for n in nets_u)) or (canale == "FOX" and "FOX" not in nets_u) or (canale == "CBS" and "CBS" not in nets_u) or (canale == "NBC" and "NBC" not in nets_u):
                drop_reasons["nfl_espn_no_net"] += 1
                continue

        if sport == "Tennis":
            if ev.get("_epg") and not ev.get("_live") and not confirmed_by_espn:
                drop_reasons["tennis_epg_no_live"] += 1
                continue
            if pair and not confirmed_by_espn:
                if not any(pk in tennis_active_players for pk in pair) and (tennis_fx or not ev.get("_live")):
                    drop_reasons["tennis_replay_no_fixture"] += 1
                    continue
            elif not pair and ev.get("_epg") and not re.search(r"\b(?:open\s+bls|limoges|next\s+gen|united\s+cup|davis|billie\s+jean)\b", txt_check, re.I):
                if not ev.get("_live") or not tennis_fx:
                    drop_reasons["tennis_replay_no_fixture"] += 1
                    continue

        if canale in ("Sportitalia", "SoloCalcio") and sport == "Calcio":
            full_post = f"{comp} {ev.get('evento', '')} {raw_txt}"
            if (comp_base in ("Serie A", "Coppa Italia", "Supercoppa", "Champions League", "Europa League", "Conference League", "Premier League", "LaLiga", "Bundesliga", "Ligue 1") or re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1)\b", full_post, re.I)) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", full_post, re.I):
                drop_reasons["sportitalia_no_diritti"] += 1
                continue

        if sport == "Calcio" and not re.search(EURO_CUPS_REGEX, comp_base, re.I) and re.search(CZECH_CALCIO_REGEX, f"{comp_base} {ev.get('evento', '')}", re.I):
            drop_reasons["calcio_minore"] += 1
            continue
        if sport == "Pallamano" and not confirmed_by_espn and not is_it_trusted and not PALLAMANO_IT_RE.search(txt_check) and not re.search(HANDBALL_NAT_OR_CUP_RE, f"{comp} {ev.get('evento', '')} {raw_txt}", re.I):
            drop_reasons["pallamano_non_eu"] += 1
            continue
        if paese == "Romania" and sport == "Calcio" and not confirmed_by_espn:
            drop_reasons["ro_calcio_no_fixture"] += 1
            continue
        if ev.get("_fast") and not ev.get("_live") and not confirmed_by_espn and sport not in WINTER_SPORTS_GLOBAL:
            drop_reasons["fast_non_live"] += 1
            continue
        if ev.get("_epg") and not confirmed_by_espn:
            if paese in ("Inghilterra", "Albania") and sport == "Calcio":
                drop_reasons["epg_calcio_no_fx"] += 1
                continue
            if paese in STRICT_FREE_WORLD and sport in ("Calcio", "Basket", "NBA") and not re.search(EURO_CUPS_REGEX if sport == "Calcio" else BASKET_INTL_REGEX, raw_txt) and not (paese in LATAM_COUNTRIES and re.search(r"libertadores|sudamericana|eliminat|mondiali|u-?17|copa\s+del\s+rey|coppa\s+del\s+re", raw_txt)):
                drop_reasons["world_calcio_minore"] += 1
                continue
            if sport in ("Golf", "Equitazione", "Snooker & Darts", "Scherma", "Tiro a Segno") and not ev.get("_live"):
                drop_reasons["epg_non_live"] += 1
                continue
        if not is_it_trusted and sport in MATCH_SPORTS and not pair and not is_special_multi and not re.search(r"\b(?:red\s*zone|crunch\s*time|simulcast|coppa\s+davis|billie\s+jean\s+king|sei\s+nazioni|beach\s+pro\s+tour|itapema)\b", txt_check, re.I):
            drop_reasons["match_sport_no_pair"] += 1
            if is_it_trusted:
                it_trusted_dropped.append(f"{ev.get('sport')} | {ev.get('evento')}")
            continue

        ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
        ev["evento"] = _clean_ev_title(traduci_evento_it(ev.get("evento", ""), is_cricket=(sport == "Cricket")))
        if sport == "Sci Alpino":
            ev["evento"] = _fix_night_slalom_title_and_run(ev["evento"], f"{ev['competizione']} {ev['evento']}", dt)
        if sport in WINTER_SPORTS_GLOBAL:
            _strip_fake_winter_venue(ev, real_venues_low)
        if not ev["evento"] or len(ev["evento"]) < 4:
            drop_reasons["titolo_vuoto"] += 1
            continue
        fase1.append(ev)

    match_times, non_team_times = {}, {}
    for ev in fase1:
        dt, sp = ev_dt(ev), ev.get("sport", "")
        is_lv = bool(ev.get("_live")) or (id(ev) in manual_ids)
        is_preshow = bool(PRESHOW_RE.search(f"{ev.get('evento', '')} {ev.get('_raw', '')}"))
        pair = None if sp in NON_PAIR_SPORTS else _extract_pair_safe(ev.get("evento", ""))
        if pair:
            tier = 0 if (id(ev) in manual_ids or ev.get("_fx_confirmed")) else (1 if (not ev.get("_epg") and is_lv and not is_preshow) else (2 if (is_lv and not is_preshow) else (3 if not is_preshow else 4)))
            match_times.setdefault((sp, pair), []).append((dt, tier))
        else:
            ntk = _non_team_anchor_key(ev)
            if ntk:
                nt_tier = 0 if (id(ev) in manual_ids or (not ev.get("_epg") and is_lv and not is_preshow)) else (1 if (ntk[0] in ("winter", "cx") and ev.get("canale") in IT_WINTER_CHANS and is_lv and not is_preshow) else (2 if (is_lv and not is_preshow) else (3 if not is_preshow else 4)))
                non_team_times.setdefault((ev["data"], ntk), []).append((dt, nt_tier, ev))

    anchors = {}
    for mk, entries in match_times.items():
        min_t_all = min(t for _, t in entries)
        # Gap di 72h per repliche EPG non confermate (così 24/25/26 dic non creano 3 ancore separate!)
        gap_sec = 64800 if min_t_all <= 1 else 259200
        clusters = []
        for dt_e, t_e in sorted(entries, key=lambda x: x[0]):
            if not clusters or (dt_e - clusters[-1][-1][0]).total_seconds() > gap_sec:
                clusters.append([(dt_e, t_e)])
            else:
                clusters[-1].append((dt_e, t_e))
        anchors[mk] = [anc for cl in clusters if (anc := _pick_anchor_time([dt_c for dt_c, t in cl if t == min(t for _, t in cl)], is_epg_only=(min(t for _, t in cl) >= 2)))]

    nt_anchors = {}
    for (d_str, ntk), items in non_team_times.items():
        best_t = min(t for _, t, _ in items)
        if ntk[0] == "winter":
            valid_w = sorted(
                dt_c for dt_c, t, ev_c in items
                if t == best_t and _winter_live_hour_ok(dt_c, f"{ev_c.get('competizione', '')} {ev_c.get('evento', '')} {ev_c.get('_raw', '')}")
            )
            if valid_w:
                nt_anchors[(d_str, ntk)] = [valid_w[0]]
        else:
            anc_nt = _pick_anchor_time([dt_c for dt_c, t, _ in items if t == best_t], is_epg_only=(best_t >= 2))
            if anc_nt:
                nt_anchors[(d_str, ntk)] = (anc_nt, best_t)

    puliti = []
    for ev in fase1:
        if id(ev) not in manual_ids:
            dt, sp = ev_dt(ev), ev.get("sport", "")
            pair = None if sp in NON_PAIR_SPORTS else _extract_pair_safe(ev.get("evento", ""))
            if pair and (sp, pair) in anchors and anchors[(sp, pair)]:
                nearest_anc = min(anchors[(sp, pair)], key=lambda a: abs((dt - a).total_seconds()))
                diff_m = (dt - nearest_anc).total_seconds() / 60
                if diff_m > 45:
                    drop_reasons["anchor_replica_match"] += 1
                    continue
                if ev.get("_epg") and diff_m < -50:
                    drop_reasons["anchor_prepartita"] += 1
                    continue
            elif not pair:
                ntk = _non_team_anchor_key(ev)
                if ntk:
                    d_str = ev["data"]
                    if ntk[0] == "winter":
                        raw_full = f"{ev.get('competizione', '')} {ev.get('evento', '')} {ev.get('_raw', '')}"
                        if not _winter_live_hour_ok(dt, raw_full):
                            drop_reasons["anchor_winter_notte"] += 1
                            continue
                        anc_list = nt_anchors.get((d_str, ntk), [])
                        if anc_list and not any(abs((dt - ldt).total_seconds()) / 60 <= 75 for ldt in anc_list):
                            drop_reasons["anchor_replica_non_team"] += 1
                            continue
                        if not ev.get("_live") and dt.hour < 12:
                            prev_d = (dt.date() - timedelta(days=1)).strftime("%Y-%m-%d")
                            if nt_anchors.get((prev_d, ntk)):
                                drop_reasons["anchor_replica_non_team"] += 1
                                continue
                    elif ntk[0] in ("motor", "darts", "snooker", "cx", "swim", "shoot", "equi"):
                        max_after = 45 if ntk[0] in ("motor", "shoot") else 90
                        cur_anc = nt_anchors.get((d_str, ntk))
                        if cur_anc:
                            anc_dt, _ = cur_anc
                            diff_m = (dt - anc_dt).total_seconds() / 60
                            if diff_m > max_after:
                                drop_reasons["anchor_replica_non_team"] += 1
                                continue
                            if ev.get("_epg") and diff_m < -60:
                                drop_reasons["anchor_prepartita"] += 1
                                continue
                        if ev.get("_epg") and not ev.get("_live") and dt.hour < 11:
                            prev_d = (dt.date() - timedelta(days=1)).strftime("%Y-%m-%d")
                            prev_anc = nt_anchors.get((prev_d, ntk))
                            if prev_anc and (not cur_anc or cur_anc[1] >= 2) and 10800 <= (dt - prev_anc[0]).total_seconds() <= 64800:
                                drop_reasons["anchor_replica_non_team"] += 1
                                continue
        puliti.append(ev)

    puliti = _unifica_competizioni_match(puliti)
    puliti = _risolvi_multiplex_e_conflitti(puliti)
    puliti = _filtra_boxe_solo_main_event(puliti, manual_ids=manual_ids)
    puliti = _rimuovi_nessuna_tv_ridondante(puliti)
    LAST_DROP_TOP.clear()
    LAST_DROP_TOP.update(dict(drop_reasons.most_common(12)))
    sp_counts = Counter(ev.get("sport", "") for ev in puliti)
    drop_str = ", ".join(f"{k}:{v}" for k, v in LAST_DROP_TOP.items())
    print(f"🛡️ Anti-repliche: tenuti {len(puliti)} eventi su {len(tutti)} ({', '.join(f'{k}:{v}' for k, v in sp_counts.most_common(14))}) | scarti: {drop_str}")
    if it_trusted_dropped:
        print(f"⚠️ IT Trusted scartati ({len(it_trusted_dropped)}): {', '.join(it_trusted_dropped[:10])}")
    return puliti


def deduplica(eventi, manuali=None):
    manual_ids = {id(m) for m in (manuali or [])}
    manual_slots = {(m.get("data", ""), m.get("sport", ""), m.get("canale", "")) for m in (manuali or [])}
    NON_PAIR_DEDUP = WINTER_SPORTS_GLOBAL | {"Equitazione", "Scherma", "Ciclismo", "UFC & MMA", "Motorsport", "Golf", "Vela", "Triathlon", "Tiro a Segno", "Nuoto", "Atletica", "Ginnastica"}
    ordinati = sorted(eventi, key=lambda x: (0 if id(x) in manual_ids else (5 if x.get("tipo") == "notv" else (1 if not x.get("_epg") and x.get("_live") else (2 if not x.get("_epg") else (3 if x.get("_live") else 4)))), x.get("data", ""), x.get("ora", ""), -len(x.get("evento", ""))))
    visti_exact, visti_canale_match, visti_ch_pair_anyday, visti_ch_slot_basket, puliti = set(), {}, set(), {}, []
    for ev in ordinati:
        is_man = id(ev) in manual_ids
        if not is_man and (ev.get("data", ""), ev.get("sport", ""), ev.get("canale", "")) in manual_slots:
            continue
        ch_norm = re.sub(r"[^\w]", "", (ev.get("canale") or "").lower(), flags=re.UNICODE)
        tb_norm = re.sub(r"[^\w]", "", re.sub(r"\b(fc|sc|ec|cr|ca|sv|vfb)\b", "", ev.get("evento", "").split(":", 1)[-1].lower()), flags=re.UNICODE)[:64]
        k_exact = (ev.get("data", ""), ev.get("ora", ""), ev.get("paese", ""), ch_norm, tb_norm)
        if k_exact in visti_exact:
            continue
        mins = int(ev.get("ora", "00:00")[:2]) * 60 + int(ev.get("ora", "00:00")[3:])
        sp = ev.get("sport", "")
        if sp in ("Basket", "NBA") and not is_man:
            bk = (ev.get("data", ""), ev.get("paese", ""), ch_norm)
            if any(abs(mins - pm) <= 25 for pm in visti_ch_slot_basket.get(bk, [])):
                continue
            visti_ch_slot_basket.setdefault(bk, []).append(mins)
        pair = None if sp in NON_PAIR_DEDUP else _extract_pair_safe(ev.get("evento", ""))
        ntk = None if pair else _non_team_anchor_key(ev)
        sig_key = pair if pair else (ntk if ntk else tb_norm)
        has_manche_key = isinstance(ntk, tuple) and ntk[0] == "winter" and len(ntk) >= 5 and bool(ntk[4])
        win_mins = 75 if has_manche_key else (180 if sp in WINTER_SPORTS_GLOBAL else 100)
        if sig_key and not is_man:
            ck = (ev.get("data", ""), ev.get("paese", ""), ch_norm, sp, sig_key)
            if any(abs(mins - pm) <= win_mins for pm in visti_canale_match.get(ck, [])):
                continue
            visti_canale_match.setdefault(ck, []).append(mins)
        # Dedup CROSS-DAY sullo stesso canale per repliche non confermate da ESPN/calendario reale!
        if pair and not is_man and not ev.get("_fx_confirmed"):
            ak_day = (ev.get("paese", ""), ch_norm, sp, pair)
            if ak_day in visti_ch_pair_anyday:
                continue
            visti_ch_pair_anyday.add(ak_day)
        elif pair:
            visti_ch_pair_anyday.add((ev.get("paese", ""), ch_norm, sp, pair))
        visti_exact.add(k_exact)
        extra_note = ev.get("_extra_note", "")
        for kp in [k for k in ev if k.startswith("_")]:
            ev.pop(kp, None)
        ev["descrizione"] = genera_descrizione_evento(ev, extra_note=extra_note)
        puliti.append(ev)
    puliti.sort(key=lambda x: (x.get("data", ""), x.get("ora", ""), x.get("paese", ""), x.get("canale", "")))
    return puliti


def _sanitize_saved_event(ev, hidden_rules=None):
    ch, paese = _clean_ch_name(ev.get("canale", "")), ev.get("paese", "")
    if "art sport" in ch.lower() or "artmotion" in ch.lower():
        paese = ev["paese"] = "Albania"
    if not ch or ch.lower() in NON_SPORT_EPG_CHANNELS or is_channel_blocked(ch, paese) or _is_foreign_domestic(ch, paese) or _is_hidden_by_box(ev, hidden_rules or []):
        return None
    if FORCE_PAY_CHANNELS_RE.search(ch):
        ev["tipo"] = "pay"
    if ev.get("tipo") == "pay" and paese not in ALLOWED_PAY_COUNTRIES:
        return None
    if ev.get("sport") == "Basket & NBA":
        ev["sport"] = _fix_legacy_basket_sport(ev.get("competizione", ""), ev.get("evento", ""))
    if ev.get("sport") == "Programmi & Magazine" and paese != "DAZN Free Italia":
        return None
    try:
        dt_ev = datetime.strptime(f"{ev.get('data')} {ev.get('ora')}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
    except Exception:
        dt_ev = None
    _normalize_event_sport_and_comp(ev, dt=dt_ev)
    if not ev.get("evento") or len(ev["evento"]) < 4:
        return None
    # Non rendere appiccicose eventuali repliche di oggi già entrate su canali replay-heavy!
    if REPLAY_HEAVY_CHANS_RE.match(ch):
        return None
    full_t = f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}"
    full_t_lat = translit_greek(translit_cyrillic(full_t))
    if (
        BR_BASKET_EXCL_RE.search(full_t_lat)
        or EG_COMP_EXCL_RE.search(full_t_lat)
        or UAE_EXCL_RE.search(full_t_lat)
        or re.search(ABA_EXCL_REGEX, full_t_lat, re.I)
        or re.search(AUSTRIA_BASKET_REGEX, full_t_lat, re.I)
        or HARD_REPLAY_RE.search(full_t_lat)
        or _REMOVED_LEAGUES_AGG_RE.search(full_t_lat)
        or BANNED_EVENT_RE.search(full_t_lat)
        or re.search(MASL_EXCL_REGEX, full_t_lat, re.I)
        or re.search(r"\b(?:chevalier|princesse|migali)\b", full_t_lat, re.I)
        or ha_anno_passato(full_t_lat.lower())
        or re.search(REPLAY_REGEX, full_t_lat, re.I)
    ):
        return None
    if ev.get("sport") == "Motorsport" and "dakar" in full_t_lat.lower() and dt_ev and dt_ev.month == 12:
        return None
    if ev.get("sport") in WINTER_SPORTS_GLOBAL and WINTER_PLACEHOLDER_RE.match(ev["evento"].strip()):
        return None
    if ev.get("sport") == "Boxe" and BOXE_EXCL_RE.search(full_t_lat):
        return None
    if ev.get("sport") == "Golf" and not re.search(GOLF_ALLOWED_REGEX, full_t_lat, re.I):
        return None
    if ev.get("sport") == "Calcio" and re.search(CALCIO_FEMMINILE_REGEX, full_t_lat, re.I) and not re.search(CALCIO_FEMMINILE_TOP_RE, full_t_lat, re.I):
        return None
    if not re.search(EURO_CUPS_REGEX, full_t_lat, re.I) and (re.search(CZECH_CALCIO_REGEX, full_t_lat, re.I) or re.search(HUNGARY_CALCIO_REGEX, full_t_lat, re.I) or re.search(CROATIA_CALCIO_REGEX, full_t_lat, re.I)):
        return None
    if ch in ("Sportitalia", "SoloCalcio") and ev.get("sport") == "Calcio" and re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|bundesliga|ligue\s*1)\b", full_t_lat, re.I) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", full_t_lat, re.I):
        return None
    if ch == "SuperTennis" and re.search(r"\bus\s+open\b", full_t_lat, re.I) and NOW.month not in (8, 9):
        return None
    ev["canale"], ev["competizione"], ev["evento"] = ch, traduci_testo_it(ev.get("competizione", "")), _clean_ev_title(traduci_evento_it(ev.get("evento", ""), is_cricket=(ev.get("sport") == "Cricket")))
    ev["descrizione"] = genera_descrizione_evento(ev)
    return ev


def carica_oggi_passati(hidden_rules=None):
    oggi_str, ora_now, out, seen = NOW.strftime("%Y-%m-%d"), NOW.strftime("%H:%M"), [], set()
    if os.path.exists("eventi.json"):
        try:
            with open("eventi.json", "r", encoding="utf-8") as f:
                for raw_ev in json.load(f):
                    if raw_ev.get("data") != oggi_str or raw_ev.get("ora", "99:99") >= ora_now:
                        continue
                    ev = _sanitize_saved_event(dict(raw_ev), hidden_rules=hidden_rules)
                    if ev:
                        k = (ev.get("data"), ev.get("ora"), ev.get("paese"), ev.get("canale"), ev.get("evento"))
                        if k not in seen:
                            seen.add(k)
                            out.append(ev)
        except Exception as e:
            print(f"⚠️ Errore lettura eventi.json passati: {e}")
    return out


def genera_serie_b_it(real_fixtures):
    return [{"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": f"Serie BKT • {fx['round']}" if fx.get("round") else "Serie BKT", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "DAZN IT", "link": "https://www.dazn.com/it-IT/home", "tipo": "pay", "_live": True, "_extra_note": fx.get("extra_note", ""), "_raw": f"Serie BKT {fx['t1']} - {fx['t2']}"} for fx in real_fixtures if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") == "Calcio" and fx.get("comp") == "Serie BKT"]


def genera_disney_it(real_fixtures):
    espn_nets = {"ABC", "ESPN", "ESPN2", "ESPNU", "ESPN+", "ACC", "SECN"}
    return [{"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": f"{fx['comp']} • {fx['round']}" if fx.get("round") else fx["comp"], "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "Disney+ IT", "link": "https://www.disneyplus.com/", "tipo": "pay", "_live": True, "_extra_note": fx.get("extra_note", ""), "_raw": f"{fx['comp']} {fx['t1']} - {fx['t2']}"} for fx in real_fixtures if MIN_DT <= fx["dt"] <= MAX_DT and ((fx.get("sport") == "Hockey su ghiaccio" and fx.get("comp") == "NHL") or (fx.get("sport") == "College Football" and (fx.get("nets", set()) & espn_nets)))]


def genera_prime_video_it(real_fixtures):
    return [{"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "NBA", "competizione": "NBA", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "Prime Video IT", "link": "https://www.primevideo.com/", "tipo": "pay", "_live": True, "_extra_note": fx.get("extra_note", ""), "_raw": f"NBA {fx['t1']} - {fx['t2']}"} for fx in real_fixtures if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") == "NBA" and fx.get("comp") == "NBA" and any("PRIME" in n or "AMAZON" in n for n in fx.get("nets", set()))]


def genera_mondiale_volley_e_wbd_3gg(real_fixtures):
    out, seen = [], set()
    end_3d = NOW + timedelta(days=3)
    for fx in real_fixtures:
        dt_fx = fx.get("dt")
        if not dt_fx or not (MIN_DT <= dt_fx <= MAX_DT):
            continue
        sp, comp = fx.get("sport", ""), fx.get("comp") or ""
        t1, t2 = fx.get("t1", ""), fx.get("t2", "")
        if sp == "Pallavolo" and "mondiale per club" in comp.lower() and t1 and t2:
            ev_tit = f"{t1} - {t2}"
            extras = [
                ("Europa", "VBTV", "https://tv.volleyballworld.com/", "pay"),
                ("Italia", "DAZN IT", "https://www.dazn.com/it-IT/home", "pay"),
                ("Polonia", "Polsat Sport 3", "https://www.polsatsport.pl/", "pay"),
                ("Albania", "SuperSport 1", "https://www.digitalb.al/", "pay"),
                ("Bulgaria", "MAX Sport 1", "https://www.a1.bg/max-sport", "pay"),
            ]
            if "femminil" in comp.lower():
                extras.append(("Turchia", "HT Spor", "https://www.htspor.com/", "free"))
                extras.append(("Perù", "Latina PE", "https://www.latina.pe/tvenvivo", "free"))
            for p_e, ch_e, lk_e, tp_e in extras:
                k = (dt_fx.strftime("%Y-%m-%d"), dt_fx.strftime("%H:%M"), ch_e, ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_fx.strftime("%Y-%m-%d"), "ora": dt_fx.strftime("%H:%M"), "sport": sp, "competizione": comp, "evento": ev_tit, "paese": p_e, "canale": ch_e, "link": lk_e, "tipo": tp_e, "_live": True, "_fx_confirmed": True, "_raw": f"{comp} {ev_tit}"})
        # FIX: richiede raw_w NON vuoto così le righe venue-only di FISI-DB/Sportpress non creano gare finte sui giorni di prova (es. Bormio 26/12)!
        if sp in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Slittino") and dt_fx <= end_3d:
            raw_w = (fx.get("raw") or "").strip()
            venue_w = (fx.get("venue") or "").strip()
            if not raw_w:
                continue
            comp_w, ev_w = arricchisci_epg(raw_w or comp, "", f"{raw_w} {venue_w}".strip(), "", sp, "Italia", dt=dt_fx)
            ev_w = _clean_ev_title(ev_w)
            if sp == "Sci Alpino":
                ev_w = _fix_night_slalom_title_and_run(ev_w, f"{comp_w} {ev_w} {raw_w}".lower(), dt_fx)
            if not ev_w or WINTER_PLACEHOLDER_RE.match(ev_w.strip()):
                continue
            for ch_w, lk_w in (("Discovery+", "https://www.discoveryplus.com/it/sport"), ("HBO Max IT", "https://www.max.com/")):
                k = (dt_fx.strftime("%Y-%m-%d"), dt_fx.strftime("%H"), sp, ch_w, ev_w.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_fx.strftime("%Y-%m-%d"), "ora": dt_fx.strftime("%H:%M"), "sport": sp, "competizione": comp_w, "evento": ev_w, "paese": "Italia", "canale": ch_w, "link": lk_w, "tipo": "pay", "_live": True, "_winter_verified": True, "_raw": f"{raw_w} {venue_w}".strip()})
    return out


def main():
    t0 = time.monotonic()
    manuali, hidden_rules = carica_manuali()
    oggi_passati, past_history = carica_oggi_passati(hidden_rules=hidden_rules), carica_storico_match()
    real_fixtures = scarica_calendari_reali()
    it_events, tv8_differite, tv8_dirette, it_dates = scarica_guide_italiane(real_fixtures)
    uk_events, uk_fx = scarica_uk_live_sources()
    real_fixtures = real_fixtures + uk_fx

    epg_eventi = scarica_epg_paesi(tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, it_events=it_events, it_dates=it_dates)
    it_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events if not e.get("_epg")}
    epg_filtrati = [ev for ev in epg_eventi if not (ev.get("paese") == "Italia" and any(d == ev["data"] and c == ev["canale"] and abs((int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])) - m_it) <= 30 for d, c, m_it in it_slots))]

    fm_evs = scarica_fotmob_multi_e_livesoccertv(real_fixtures)
    yt_evs = scarica_youtube_streams()
    icc_evs = scarica_icc_tv_cricket(real_fixtures)

    tutti = (
        it_events + scarica_raiplay_sport() + uk_events
        + scarica_destination_calcio(real_fixtures) + scarica_dazn_free_multi(real_fixtures)
        + scarica_cbc_sports_ca() + scarica_yahoo_sports_euroleague(real_fixtures)
        + genera_serie_b_it(real_fixtures) + genera_disney_it(real_fixtures) + genera_prime_video_it(real_fixtures)
        + genera_mondiale_volley_e_wbd_3gg(real_fixtures)
        + scarica_plus_fifa_free(real_fixtures) + scarica_livesportsontv_usa_canada(real_fixtures)
        + fm_evs + scarica_footyassist_backup(real_fixtures) + scarica_worldsoccertalk_usa(real_fixtures)
        + scarica_xsports_br() + scarica_futebolnatv_br() + scarica_auvaromaia_br()
        + epg_filtrati + scarica_digisport_ro_online() + scarica_rsi_play() + scarica_rtp_play()
        + scarica_rtve_play(real_fixtures) + scarica_francia_tv() + scarica_turchia_tv(real_fixtures)
        + scarica_ct_sport_cz() + scarica_orf_sport_at()
        + scarica_ertflix_gr() + scarica_df1_de() + scarica_suspilne_sport_ua()
        + scarica_albania_sport() + scarica_arena_sport_ufficiale()
        + scarica_sudafrica_free(real_fixtures) + scarica_centroamerica_free(real_fixtures)
        + icc_evs + yt_evs + oggi_passati + manuali
    )

    tutti_live = filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=it_events, tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, past_history=past_history, hidden_rules=hidden_rules)
    finali = deduplica(tutti_live, manuali)
    salva_storico_match(real_fixtures, finali, past_history=past_history)

    winter_cnt = sum(1 for e in finali if e.get("sport") in WINTER_SPORTS_GLOBAL)
    if finali:
        with open("eventi.json", "w", encoding="utf-8") as f:
            json.dump(finali, f, ensure_ascii=False, indent=2)
        with open("meta.json", "w", encoding="utf-8") as f:
            json.dump({
                "ultimo_aggiornamento": NOW.strftime("%d/%m/%Y alle %H:%M"),
                "totale_eventi": len(finali),
                "salute_fonti": {
                    "calendari_base": len(real_fixtures), **LAST_IT_STATS,
                    "epg": len(epg_filtrati), "fotmob_livesoccer": len(fm_evs),
                    "youtube": len(yt_evs), "icc_tv": len(icc_evs),
                    "sport_invernali_finali": winter_cnt,
                    "winter_fx_days": len(LAST_WINTER_FX_DAYS),
                    "winter_day_venues": len(LAST_WINTER_DAY_VENUES),
                    "scarti_top": LAST_DROP_TOP,
                    "durata_sec": round(time.monotonic() - t0, 1),
                },
            }, f, ensure_ascii=False, indent=2)
        print(f"🎉 Salvati {len(finali)} eventi in eventi.json (Sport Invernali: {winter_cnt}) in {time.monotonic() - t0:.1f}s!")


if __name__ == "__main__":
    main()
