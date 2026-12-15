# === dati_tv.py — PARTE 1 DI 2 ===
import json
import os
import re
import threading
from datetime import datetime, timedelta
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo
import requests

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

ROME_TZ = ZoneInfo("Europe/Rome")
LONDON_TZ = ZoneInfo("Europe/London")
ET_TZ = ZoneInfo("America/New_York")
PT_TZ = ZoneInfo("America/Los_Angeles")
BR_TZ = ZoneInfo("America/Sao_Paulo")
AR_TZ = ZoneInfo("America/Argentina/Buenos_Aires")
MX_TZ = ZoneInfo("America/Mexico_City")
GUATEMALA_TZ = ZoneInfo("America/Guatemala")
PANAMA_TZ = ZoneInfo("America/Panama")
BAKU_TZ = ZoneInfo("Asia/Baku")
BUCHAREST_TZ = ZoneInfo("Europe/Bucharest")
LISBON_TZ = ZoneInfo("Europe/Lisbon")
TIRANE_TZ = ZoneInfo("Europe/Tirane")
ATHENS_TZ = ZoneInfo("Europe/Athens")
CAIRO_TZ = ZoneInfo("Africa/Cairo")
ZA_TZ = ZoneInfo("Africa/Johannesburg")
ACCRA_TZ = ZoneInfo("Africa/Accra")
PRAGUE_TZ = ZoneInfo("Europe/Prague")
CHISINAU_TZ = ZoneInfo("Europe/Chisinau")
IL_TZ = ZoneInfo("Asia/Jerusalem")
TR_TZ = ZoneInfo("Europe/Istanbul")
ALMATY_TZ = ZoneInfo("Asia/Almaty")
JAKARTA_TZ = ZoneInfo("Asia/Jakarta")
KUALA_LUMPUR_TZ = ZoneInfo("Asia/Kuala_Lumpur")
SEOUL_TZ = ZoneInfo("Asia/Seoul")
TOKYO_TZ = ZoneInfo("Asia/Tokyo")

NOW = datetime.now(ROME_TZ)
MIN_DT = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
MAX_DT = NOW + timedelta(days=7)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}

YT_HEADERS = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+cb.20210328-17-p0.en+FX+111; SOCS=CAI",
}

_THREAD_LOCAL = threading.local()


def _get_req_session():
    sess = getattr(_THREAD_LOCAL, "req_sess", None)
    if sess is None:
        sess = requests.Session()
        _THREAD_LOCAL.req_sess = sess
    return sess


def _get_cffi_session():
    if cffi_requests is None:
        return None
    sess = getattr(_THREAD_LOCAL, "cffi_sess", None)
    if sess is None:
        sess = cffi_requests.Session(impersonate="chrome")
        _THREAD_LOCAL.cffi_sess = sess
    return sess


def http_get(url, headers=None, timeout=20, impersonate=True, verify=True):
    hdrs = headers or HEADERS
    cffi_sess = _get_cffi_session() if (impersonate and verify) else None
    if cffi_sess is not None:
        try:
            cffi_sess.cookies.clear()
            r = cffi_sess.get(url, headers=hdrs, timeout=timeout)
            if r.status_code not in (403, 429, 500, 502, 503, 504):
                return r
        except Exception as e:
            if "timed out" in str(e).lower() or "timeout" in str(e).lower():
                raise
    req_sess = _get_req_session()
    req_sess.cookies.clear()
    return req_sess.get(url, headers=hdrs, timeout=min(timeout, 12), verify=verify)


def carica_stato_canali():
    if os.path.exists("stato_canali.json"):
        try:
            with open("stato_canali.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {"auto_channels": {}}


def _ch(link, alias=None, ids=None, sport_only=False, tipo="free", override=None):
    d = {"link": link, "tipo": tipo}
    if alias:
        d["alias"] = alias
    if ids:
        d["ids"] = ids
    if sport_only:
        d["sport_only"] = True
    if override:
        d["paese_override"] = override
    return d


PAESI_TV = {
    "Italia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
        "canali": {
            "Rai 1": _ch("https://www.raiplay.it/dirette/rai1", ["rai 1", "rai1", "rai 1 hd"], ["rai1.it", "rai.1.hd..101.it"]),
            "Rai 2": _ch("https://www.raiplay.it/dirette/rai2", ["rai 2", "rai2", "rai 2 hd"], ["rai2.it", "rai.2.hd..102.it"]),
            "Rai 3": _ch("https://www.raiplay.it/dirette/rai3", ["rai 3", "rai3", "rai 3 hd"], ["rai3.it", "rai.3.hd..103.it"]),
            "Rai Sport": _ch("https://www.raiplay.it/dirette/raisport", ["rai sport", "raisport", "rai sport hd", "rai sport + hd"], ["raisport.it", "rai.sport...227.it", "rai.sport.it"], True),
            "Canale 5": _ch("https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", ["canale 5", "canale5", "canale 5 hd"], ["canale.5.it"]),
            "Italia 1": _ch("https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", ["italia 1", "italia1", "italia 1 hd"], ["italia.1.it"]),
            "20 Mediaset": _ch("https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", ["20 mediaset", "20mediaset", "20", "venti", "20 hd"], ["20.it"]),
            "TV8": _ch("https://tv8.it/streaming", ["tv8", "tv 8", "tv8 hd"], ["tv8.it"]),
            "Cielo": _ch("https://www.cielotv.it/streaming.html", ["cielo", "cielo hd"], ["cielo.it"]),
            "Nove": _ch("https://www.nove.tv/", ["nove", "nove hd"], ["nove.it"]),
            "DMAX": _ch("https://dmax.it/", ["dmax", "dmax hd"], ["dmax.it"]),
            "San Marino RTV": _ch("https://www.sanmarinortv.sm/programmi/web-tv", ["san marino rtv", "smrtv", "san marino rtv sport"], override="San Marino"),
            "SuperTennis": _ch("https://www.supertennis.tv/", ["supertennis", "super tennis", "supertennis hd"], sport_only=True),
            "Sportitalia": _ch("https://www.sportitalia.it/", ["sportitalia", "sport italia", "sportitalia hd"], sport_only=True),
            "SoloCalcio": _ch("https://www.sportitalia.it/", ["solocalcio", "solo calcio", "sportitalia solocalcio"], sport_only=True),
            "Como TV": _ch("https://tv.comofootball.com/", ["como tv", "comotv"], sport_only=True, tipo="pay"),
            "LBA TV": _ch("https://www.lbatv.com/", ["lba tv", "lbatv", "lega basket tv"], sport_only=True, tipo="pay"),
            "PallamanoTV": _ch("https://www.federhandball.it/pallamanotv.html", ["pallamanotv", "pallamano tv"], sport_only=True),
            "Vivo Azzurro TV": _ch("https://www.vivoazzurrotv.it/", ["vivo azzurro tv", "vivo azzurro"], sport_only=True),
            "Flima TV": _ch("https://flima.tv/", ["flima tv", "flima"], sport_only=True),
            "Sportface": _ch("https://www.sportface.it/", ["sportface", "sportface tv", "it: sportface"], sport_only=True),
            "The Rugby Channel": _ch("https://www.therugbychannel.it/", ["the rugby channel"], sport_only=True, tipo="pay"),
            "Sky Sport Uno": _ch("https://sport.sky.it/", ["sky sport uno", "sky sport uno hd", "sky sport 1"], ["sky.sport.uno.it"], True, "pay"),
            "Sky Sport Calcio": _ch("https://sport.sky.it/", ["sky sport calcio", "sky sport calcio hd", "sky sport serie a"], ["sky.sport.calcio.it"], True, "pay"),
            "Sky Sport F1": _ch("https://sport.sky.it/", ["sky sport f1", "sky sport f1 hd"], ["sky.sport.f1.it"], True, "pay"),
            "Sky Sport MotoGP": _ch("https://sport.sky.it/", ["sky sport motogp", "sky sport motogp hd"], ["sky.sport.motogp.it"], True, "pay"),
            "Sky Sport Tennis": _ch("https://sport.sky.it/", ["sky sport tennis", "sky sport tennis hd"], ["sky.sport.tennis.it"], True, "pay"),
            "Sky Sport Arena": _ch("https://sport.sky.it/", ["sky sport arena", "sky sport arena hd"], ["sky.sport.arena.it"], True, "pay"),
            "Sky Sport Basket": _ch("https://sport.sky.it/", ["sky sport basket", "sky sport basket hd", "sky sport nba"], ["sky.sport.basket.it"], True, "pay"),
            "Sky Sport Max": _ch("https://sport.sky.it/", ["sky sport max", "sky sport max hd"], ["sky.sport.max.it"], True, "pay"),
            "Sky Sport Mix": _ch("https://sport.sky.it/", ["sky sport mix", "sky sport mix hd"], ["sky.sport.mix.it"], True, "pay"),
            "Sky Sport Golf": _ch("https://sport.sky.it/", ["sky sport golf", "sky sport golf hd"], ["sky.sport.golf.it"], True, "pay"),
            **{f"Sky Sport {i}": _ch("https://sport.sky.it/", [f"sky sport {i}", f"sky sport {i} hd"], [f"sky.sport..{i}.it", f"sky.sport.{i}.it"], True, "pay") for i in range(251, 260)},
            "Eurosport 1 IT": _ch("https://www.discoveryplus.com/it/sport", ["eurosport 1", "eurosport 1 hd", "eurosport 1 italia", "eurosport"], ["eurosport.italia.it", "eurosport.1.it", "eurosport.1.italia.it"], True, "pay"),
            "Eurosport 2 IT": _ch("https://www.discoveryplus.com/it/sport", ["eurosport 2", "eurosport 2 hd", "eurosport 2 italia"], ["eurosport.2.italia.it", "eurosport.2.it"], True, "pay"),
            **{f"DAZN {i} IT": _ch("https://www.dazn.com/it-IT/home", [f"dazn {i}", f"dazn {i} hd", "zona dazn" if i == 1 else f"zona dazn {i}"], [f"dazn.{i}.it.it", f"dazn.{i}.it", f"dazn{i}.it"], True, "pay") for i in range(1, 4)},
        },
    },
    "Germania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz",
        "canali": {
            "Das Erste": _ch("https://www.ardmediathek.de/live", ["das erste", "das erste hd", "ard"]),
            "ZDF": _ch("https://www.zdf.de/live-tv", ["zdf", "zdf hd"]),
            "RTL": _ch("https://www.rtl.de/", ["rtl", "rtl hd", "rtl television"]),
            "Nitro": _ch("https://www.rtl.de/", ["nitro", "nitro hd", "rtl nitro"]),
            "ProSieben": _ch("https://www.prosieben.de/", ["prosieben", "prosieben hd", "pro7"]),
            "ProSieben MAXX": _ch("https://www.ran.de/", ["prosieben maxx", "prosieben maxx hd", "pro7 maxx"]),
            "Sat.1": _ch("https://www.ran.de/", ["sat.1", "sat 1", "sat1", "sat.1 hd"]),
            "Sport1": _ch("https://www.sport1.de/tv-programm", ["sport1", "sport 1", "sport1 hd"], sport_only=True),
            "DF1": _ch("https://df1.de/", ["df1", "df1 hd"]),
            "DFB Play": _ch("https://www.dfbplay.tv/", ["dfb play", "dfb.tv", "dfb tv"], sport_only=True),
            "Eurosport 1 DE": _ch("https://www.eurosport.de/", ["eurosport 1", "eurosport 1 hd", "eurosport1"], sport_only=True),
            "Eurosport 2 DE": _ch("https://www.eurosport.de/", ["eurosport 2", "eurosport 2 hd", "eurosport2"], sport_only=True, tipo="pay"),
            "DAZN 1 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 1", "dazn 1 hd", "dazn 1 bar", "dazn 1 bar hd", "dazn1"], ["dazn.1.de", "dazn.1.hd.de"], True, "pay"),
            "DAZN 2 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 2", "dazn 2 hd", "dazn 2 bar", "dazn 2 bar hd", "dazn2"], ["dazn.2.de", "dazn.2.hd.de"], True, "pay"),
            "Sportdigital": _ch("https://www.sportdigital.de/", ["sportdigital", "sportdigital fussball", "sportdigital fussball 1", "sportdigital edge"], sport_only=True, tipo="pay"),
            "Sportdigital1+": _ch("https://www.sportdigital.de/", ["sportdigital1+", "sportdigital1+ hd", "sportdigital 1+", "sportdigital fussball 2"], sport_only=True, tipo="pay"),
            "MagentaSport DE": _ch("https://www.magentasport.de/", ["magentasport", "magenta sport de"], sport_only=True, tipo="pay"),
            "Dyn": _ch("https://www.dyn.sport/", ["dyn", "dyn sport", "dyn media"], sport_only=True, tipo="pay"),
            "Sky Sport Bundesliga": _ch("https://www.skysport.de/", ["sky sport bundesliga", "sky sport bundesliga hd", "sky sport bundesliga uhd", "sky sport bundesliga 1", "sky sport bundesliga 1 hd"], sport_only=True, tipo="pay"),
            **{f"Sky Sport Bundesliga {i}": _ch("https://www.skysport.de/", [f"sky sport bundesliga {i}", f"sky sport bundesliga {i} hd"], sport_only=True, tipo="pay") for i in range(2, 6)},
            "Sky Sport Top Event": _ch("https://www.skysport.de/", ["sky sport top event", "sky sport top event hd"], ["sky.sport.top.event.de"], True, "pay"),
            "Sky Sport Premier League": _ch("https://www.skysport.de/", ["sky sport premier league", "sky sport premier league hd"], ["sky.sport.premier.league.de"], True, "pay"),
            "Sky Sport F1 DE": _ch("https://www.skysport.de/", ["sky sport f1", "sky sport f1 hd", "sky sport f1 uhd"], ["sky.sport.f1.de", "sky.sport.f1.hd.de", "sky.sport.f1.uhd.de", "sky.sport.f1.at"], True, "pay"),
            "Sky Sport Tennis DE": _ch("https://www.skysport.de/", ["sky sport tennis", "sky sport tennis hd"], ["sky.sport.tennis.de"], True, "pay"),
            "Sky Sport Mix DE": _ch("https://www.skysport.de/", ["sky sport mix", "sky sport mix hd"], ["sky.sport.mix.de"], True, "pay"),
            **{f"Sky Sport {i} DE": _ch("https://www.skysport.de/", [f"sky sport {i}", f"sky sport {i} hd"], sport_only=True, tipo="pay") for i in range(1, 4)},
        },
    },
    "Francia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FR1.xml.gz",
        "canali": {
            "TF1": _ch("https://www.tf1.fr/tf1/direct", ["tf1", "tf1 hd"], ["tf1.fr"]),
            "France 2": _ch("https://www.france.tv/france-2/direct.html", ["france 2", "france 2 hd"], ["france.2.fr", "france.2..fr"]),
            "France 3": _ch("https://www.france.tv/france-3/direct.html", ["france 3", "france 3 hd"], ["france.3.fr", "france.3..fr"]),
            "France 4": _ch("https://www.france.tv/france-4/direct.html", ["france 4", "france 4 hd"], ["france.4.fr", "france.4..fr"]),
            "France.tv Sport": _ch("https://www.france.tv/sport/", ["france.tv sport", "francetv sport"], sport_only=True),
            "M6": _ch("https://www.m6.fr/", ["m6", "m6 hd"], ["m6.fr"]),
            "W9": _ch("https://www.m6.fr/w9", ["w9", "w9 hd"], ["w9.fr"]),
            "L'Équipe": _ch("https://www.lequipe.fr/tv/", ["l'équipe", "l'equipe", "la chaîne l'équipe", "la chaine l'equipe", "lequipe"], ["lequipe.fr", "l'equipe.fr", "la.chaine.l'équipe.fr"], True),
            "L'Équipe Live": _ch("https://www.lequipe.fr/tv/", ["l'équipe live", "lequipe live", "l'equipe live"], sport_only=True),
            "Canal+": _ch("https://www.canalplus.com/", ["canal+", "canal+ hd", "canal plus"], ["canal+.fr", "canal.plus.fr"], False, "pay"),
            "Canal+ Sport": _ch("https://www.canalplus.com/sport/", ["canal+ sport", "canal+ sport hd"], ["canal+.sport.fr", "canal+sport.fr", "canal.sport.fr"], True, "pay"),
            "Canal+ Foot": _ch("https://www.canalplus.com/sport/", ["canal+ foot", "canal+ foot hd"], ["canal+.foot.fr", "canal+foot.fr", "canal.foot.fr"], True, "pay"),
            "Canal+ Sport 360": _ch("https://www.canalplus.com/sport/", ["canal+ sport 360", "canal+ sport360"], ["canal+.sport.360.fr", "canal+sport360.fr"], True, "pay"),
            **{f"Canal+ Live {i}": _ch("https://www.canalplus.com/sport/", [f"canal+ live {i}", f"canal+live {i}"], [f"canal+live.{i}.fr"], True, "pay") for i in range(1, 11)},
            **{f"beIN SPORTS {i} FR": _ch("https://www.beinsports.com/fr-fr", [f"bein sports {i}", f"bein sports {i} hd", f"bein sport {i}"], [f"bein.sports.{i}.fr", f"bein.sports.{i}..fr"], True, "pay") for i in range(1, 4)},
            **{f"beIN SPORTS MAX {i}": _ch("https://www.beinsports.com/fr-fr", [f"bein sports max {i}", f"bein max {i}", f"bein sports max {i} hd"], [f"bein.sports.max.{i}.fr", f"bein.sports.max.{i}..fr"], True, "pay") for i in range(4, 11)},
            "RMC Sport 1": _ch("https://rmcsport.bfmtv.com/", ["rmc sport 1", "rmc sport 1 hd"], ["rmc.sport.1.fr"], True, "pay"),
            "RMC Sport 2": _ch("https://rmcsport.bfmtv.com/", ["rmc sport 2", "rmc sport 2 hd", "rmc sport live 2"], ["rmc.sport.live.2.fr", "rmc.sport.2.fr"], True, "pay"),
            "DAZN 1 FR": _ch("https://www.dazn.com/fr-FR/home", ["dazn 1", "dazn 1 hd", "dazn 1 fr"], ["dazn.1.fr"], True, "pay"),
            "Ligue 1+": _ch("https://www.ligue1plus.fr/", ["ligue 1+", "ligue 1 plus", "ligue1+"], ["ligue.1+.fr", "ligue1+.fr", "ligue.1.plus.fr"], True, "pay"),
        },
    },
    "Inghilterra": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "canali": {
            "BBC One": _ch("https://www.bbc.co.uk/iplayer/live/bbcone", ["bbc one", "bbc one hd", "bbc 1"]),
            "BBC Two": _ch("https://www.bbc.co.uk/iplayer/live/bbctwo", ["bbc two", "bbc two hd", "bbc 2"]),
            "BBC Three": _ch("https://www.bbc.co.uk/iplayer/live/bbcthree", ["bbc three", "bbc three hd", "bbc 3"]),
            "BBC Four": _ch("https://www.bbc.co.uk/iplayer/live/bbcfour", ["bbc four", "bbc four hd", "bbc 4"]),
            "BBC Scotland": _ch("https://www.bbc.co.uk/iplayer/live/bbcscotland", ["bbc scotland", "bbc scotland hd"]),
            "BBC Alba": _ch("https://www.bbc.co.uk/iplayer/live/bbcalba", ["bbc alba", "bbc alba hd"]),
            "ITV1": _ch("https://www.itv.com/", ["itv1", "itv 1", "itv1 hd", "itv"]),
            "ITV4": _ch("https://www.itv.com/", ["itv4", "itv 4", "itv4 hd"]),
            "Channel 4": _ch("https://www.channel4.com/", ["channel 4", "channel 4 hd"]),
            "Channel 5": _ch("https://www.channel5.com/", ["channel 5", "channel 5 hd"]),
            "S4C": _ch("https://www.s4c.cymru/clic/", ["s4c", "s4c hd"]),
            "Sky Sports Main Event": _ch("https://www.skysports.com/", ["sky sports main event", "sky sports main event hd", "sky sports me", "skysp main ev", "sky sp main ev"], ["sky.sports.main.event.uk", "sky.sports.main.event.hd.uk", "skyspmainevhd.uk", "skyspmainev.uk"], True, "pay"),
            "Sky Sports Premier League": _ch("https://www.skysports.com/", ["sky sports premier league", "sky sports premier league hd", "sky sports pl", "skysp pl", "sky sp pl"], ["sky.sports.premier.league.uk", "skysp.pl.hd.uk", "skysp.pl.uk"], True, "pay"),
            "Sky Sports Football": _ch("https://www.skysports.com/", ["sky sports football", "sky sports football hd", "skysp fball", "skysp football", "sky sp football"], ["sky.sports.football.uk", "sky.sports.football.hd.uk", "skysp.fball.hd.uk", "skysp.fball.uk"], True, "pay"),
            "Sky Sports F1": _ch("https://www.skysports.com/", ["sky sports f1", "sky sports f1 hd", "skysp f1", "sky sp f1", "skysports f1", "sky sports darts", "skysp darts"], ["sky.sports.f1.uk", "sky.sports.f1.hd.uk", "skysp.f1.hd.uk", "skysp.f1.uk"], True, "pay"),
            "Sky Sports Cricket": _ch("https://www.skysports.com/", ["sky sports cricket", "sky sports cricket hd", "skysp cricket", "skysp cricket hd", "sky spcricket", "sky spcricket hd", "skyspcricket", "sky sp cricket", "skysports cricket"], ["sky.sports.cricket.uk", "sky.sports.cricket.hd.uk", "skysp.cricket.hd.uk", "skysp.cricket.uk"], True, "pay"),
            "Sky Sports Tennis": _ch("https://www.skysports.com/", ["sky sports tennis", "sky sports tennis hd", "skysp tennis", "sky sptennis"], ["sky.sports.tennis.uk", "skysp.tennis.hd.uk", "skysp.tennis.uk"], True, "pay"),
            "Sky Sports Action": _ch("https://www.skysports.com/", ["sky sports action", "sky sports action hd", "skysp action", "sky sp action"], ["sky.sports.action.uk", "skysp.action.hd.uk"], True, "pay"),
            "Sky Sports Arena": _ch("https://www.skysports.com/", ["sky sports arena", "sky sports arena hd", "skysp arena", "sky sp arena"], ["sky.sports.arena.uk", "skysp.arena.hd.uk"], True, "pay"),
            "Sky Sports Mix": _ch("https://www.skysports.com/", ["sky sports mix", "sky sports mix hd", "skysp mix", "sky sp mix"], ["sky.sports.mix.uk", "skysp.mix.hd.uk", "skysp.mix.uk"], True, "pay"),
            **{f"TNT Sports {i}": _ch("https://www.tntsports.co.uk/", [f"tnt sports {i}", f"tnt sports {i} hd"], [f"tnt.sports.{i}.uk", f"tnt.sports.{i}.hd.uk"], True, "pay") for i in range(1, 5)},
            "Premier Sports 1": _ch("https://www.premiersports.com/", ["premier sports 1", "premier sports 1 hd"], ["premier.sports.1.uk", "premier.sports.1.hd.uk"], True, "pay"),
            "Premier Sports 2": _ch("https://www.premiersports.com/", ["premier sports 2", "premier sports 2 hd"], ["premier.sports.2.uk", "premier.sports.2.hd.uk"], True, "pay"),
            "Viaplay Sports 1": _ch("https://www.premiersports.com/", ["viaplay sports 1", "viaplay sports 1 hd", "viaplay xtra"], ["viaplay.sports.1.uk", "viaplay.sports.1.hd.uk"], True, "pay"),
            "Viaplay Sports 2": _ch("https://www.premiersports.com/", ["viaplay sports 2", "viaplay sports 2 hd"], ["viaplay.sports.2.uk", "viaplay.sports.2.hd.uk"], True, "pay"),
        },
    },
    "Spagna": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
        "canali": {
            "La 1": _ch("https://www.rtve.es/play/videos/directo/la-1/", ["la 1", "la 1 hd", "la 1 tve", "tve 1", "tve la 1"], ["la.1.es"]),
            "La 2": _ch("https://www.rtve.es/play/videos/directo/la-2/", ["la 2", "la 2 hd", "la 2 cat", "tve 2"], ["la.2.es"]),
            "Teledeporte": _ch("https://www.rtve.es/play/videos/directo/teledeporte/", ["teledeporte", "teledeporte hd", "tdp"], ["teledeporte.es"], True),
            "RTVE Play": _ch("https://www.rtve.es/play/videos/directos/", ["rtve play", "rtve en directo", "tdp play"], ["rtve.play.es"], True),
            "Cuatro": _ch("https://www.cuatro.com/", ["cuatro", "cuatro hd"], ["cuatro.es"]),
            "Telecinco": _ch("https://www.telecinco.es/", ["telecinco", "telecinco hd"], ["telecinco.es"]),
            "Antena 3": _ch("https://www.atresplayer.com/", ["antena 3", "antena 3 hd"], ["antena.3.es"]),
            "laSexta": _ch("https://www.atresplayer.com/", ["lasexta", "la sexta"], ["lasexta.es"]),
            "Be Mad": _ch("https://www.mitele.es/directo/bemad/", ["be mad", "bemad"], ["be.mad.es"]),
            "Energy": _ch("https://www.mitele.es/directo/energy/", ["energy"], ["energy.es"]),
            "TEN": _ch("https://tentv.es/", ["ten"], ["ten.es"]),
            "GOL PLAY": _ch("https://www.golplay.com/", ["gol play", "gol", "gol television"], ["gol.play.es"], True),
            "TV3": _ch("https://www.ccma.cat/3cat/directes/tv3/", ["tv3", "tv3 cat", "3cat tv3"], ["tv3.es", "tv3cat.es"]),
            "Esport3": _ch("https://www.ccma.cat/3cat/directes/esport3/", ["esport3", "esport 3"], ["esport.3.es"], True),
            "ETB 1": _ch("https://www.eitb.eus/es/television/etb1/", ["etb 1", "etb1"], ["etb.1.es", "etb1.on.es"]),
            "ETB 2": _ch("https://www.eitb.eus/es/television/etb2/", ["etb 2", "etb2"], ["etb.2.es", "etb2.on.es"]),
            "Telemadrid": _ch("https://www.telemadrid.es/emision-en-directo/", ["telemadrid"], ["telemadrid.es"]),
            "LaOtra": _ch("https://www.telemadrid.es/emision-en-directo-laotra/", ["laotra", "la otra"], ["la.otra.es"]),
            "Canal Sur": _ch("https://www.canalsur.es/", ["canal sur", "canal sur andalucía"], ["canal.sur.es", "canal.sur.andalucía.es"]),
            "TVG": _ch("https://www.agalega.gal/", ["tvg", "tvg2"], ["tvg.es", "tvg2.es"]),
            "À Punt": _ch("https://www.apuntmedia.es/directe/", ["à punt", "a punt"], ["à.punt.es"]),
            "Aragón TV": _ch("https://www.cartv.es/aragon-tv/", ["aragón tv", "aragon tv"], ["aragón.televisión.es"]),
            "Movistar Plus+": _ch("https://www.movistarplus.es/", ["movistar plus+", "movistar+"], ["movistar.plus+.es"], False, "pay"),
            "M+ Vamos": _ch("https://www.movistarplus.es/", ["vamos", "#vamos", "m+ vamos", "vamos por m+", "m+ vamos 2", "m+ vamos 3"], ["vamos.por.m+.es", "m+.vamos.es", "m+.vamos.2.es", "m+.vamos.3.es"], True, "pay"),
            "M+ LaLiga": _ch("https://www.movistarplus.es/", ["m+ laliga", "m+ laliga tv", "movistar laliga", "laliga tv"], ["m+.laliga.tv.es", "laliga.tv.es"], True, "pay"),
            **{f"M+ LaLiga {i}": _ch("https://www.movistarplus.es/", [f"m+ laliga {i}", f"m+ laliga tv {i}", f"laliga tv bar {i}"], [f"m+.laliga.tv.{i}.es", f"laliga.tv.bar.{i}.es", f"llaliga.tv.bar.{i}.es"], True, "pay") for i in range(2, 6)},
            "M+ Liga de Campeones": _ch("https://www.movistarplus.es/", ["m+ liga de campeones", "movistar liga de campeones"], ["movistar.liga.de.campeones.es", "m+.liga.de.campeones.es", "m+.liga.de.campeones.hdr.es"], True, "pay"),
            **{f"M+ Liga de Campeones {i}": _ch("https://www.movistarplus.es/", [f"m+ liga de campeones {i}", f"movistar liga de campeones {i}"], [f"movistar.liga.de.campeones.{i}.es", f"m+.liga.de.campeones.{i}.es"], True, "pay") for i in range(2, 9)},
            **{f"M+ Deportes {i}": _ch("https://www.movistarplus.es/", [f"m+ deportes {i}", f"movistar deportes {i}", "deportes por m+" if i == 1 else f"deportes {i} por m+"], [f"movistar.deportes.{i}.es", "deportes.por.m+.es" if i == 1 else f"deportes.{i}.por.m+.es"], True, "pay") for i in range(1, 7)},
            "M+ Copa del Rey": _ch("https://www.movistarplus.es/", ["m+ copa del rey"], ["m+.copa.del.rey.es"], True, "pay"),
            "LaLiga+": _ch("https://www.laligaplus.laliga.com/", ["laliga+", "laliga plus"], ["laliga+.es"], True, "pay"),
            **{f"DAZN {i} ES": _ch("https://www.dazn.com/es-ES/home", [f"dazn {i}", f"dazn {i} hd", f"dazn {i} es", f"dazn {i} (es)", f"dazn {i} bar", f"dazn {i} m+"], [f"dazn.{i}.es", f"dazn.{i}.bar.es", f"dazn.{i}.hd.es"], True, "pay") for i in range(1, 5)},
            "DAZN F1 ES": _ch("https://www.dazn.com/es-ES/home", ["dazn f1", "dazn f1 hd"], ["dazn.f1.es"], True, "pay"),
            "DAZN LaLiga": _ch("https://www.dazn.com/es-ES/home", ["dazn laliga", "dazn laliga hd"], ["dazn.laliga.es"], True, "pay"),
            "DAZN LaLiga 2": _ch("https://www.dazn.com/es-ES/home", ["dazn laliga 2", "dazn laliga 2 hd"], ["dazn.laliga.2.es"], True, "pay"),
        },
    },
    "USA": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_US2.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_US1.xml.gz",
        "canali": {
            "Yahoo Sports Network": _ch("https://www.yahoosports.tv/", ["yahoo! sports network", "yahoo sports network", "yahoo sports"], ["yahoo!.sports.network.us2", "yahoo.sports.network.us2", "yahoo!.sports.network.plex"], True),
            "FanDuel TV Extra": _ch("https://www.fanduel.com/watch", ["fanduel tv extra", "fanduel tv", "fanduel extra"], ["fanduel.tv.extra.us2", "fanduel.tv.extra.plex", "fanduel-tv-extra"], True),
            "CBS Sports Golazo": _ch("https://www.cbssports.com/watch/cbs-sports-golazo-network/", ["cbs sports golazo network", "cbs sports golazo", "golazo network"], ["cbs.sports.golazo.network.us2", "cbs.sports.golazo.network.plex"], True),
            "beIN SPORTS XTRA": _ch("https://www.beinsports.com/en-us/bein-sports-xtra", ["bein sports xtra", "bein sports xtra hd", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], ["bein.sports.xtra.us2", "bein.sports.xtra.plex"], True),
            "FIFA+": _ch("https://www.plus.fifa.com/", ["fifa+", "fifa plus"], ["fifa+.us2", "fifa+.plex"], True),
            "Telemundo Deportes Ahora": _ch("https://www.telemundo.com/deportes", ["telemundo deportes ahora"], ["telemundo.deportes.ahora.us2"], True),
            "Fubo Sports Network": _ch("https://www.fubosportsnetwork.com/", ["fubo sports network", "fubo sports"], ["fubo.sports.network.us2", "fubo.sports.network.plex"], True),
            "Tennis Channel 2": _ch("https://www.tennischannel.com/", ["tennis channel 2", "the tennis channel 2", "t2"], ["tennis.channel.2.us2", "t2.us2"], True),
            "Roku Sports Channel": _ch("https://therokuchannel.roku.com/", ["roku sports channel", "the roku sports channel"], ["roku.sports.channel.us2"], True),
            "The CW": _ch("https://www.cwtv.com/", ["the cw", "cw", "cw network"], ["cw.us2", "the.cw.us2"]),
            "ESPN": _ch("https://www.espn.com/watch/", ["espn", "espn hd", "espn east"], ["espn.us2", "espn.hd.us2", "espn.east.us2", "espn.us"], True, "pay"),
            "ESPN2": _ch("https://www.espn.com/watch/", ["espn2", "espn 2", "espn2 hd", "espn 2 hd", "espn2 east"], ["espn2.us2", "espn.2.us2", "espn2.hd.us2", "espn2.east.us2", "espn2.us"], True, "pay"),
            "ESPN Deportes": _ch("https://www.espn.com/watch/", ["espn deportes", "espn deportes hd", "canal espn deportes"], ["espn.deportes.us2", "espndeportes.us2", "espn.deportes.us", "espndeportes.us", "espn.deportes.hd.us2", "canal.espn.deportes.sv"], True, "pay"),
            "ESPNews": _ch("https://www.espn.com/watch/", ["espnews", "espn news"], ["espnews.us2", "espnews.us"], True, "pay"),
            "FS1": _ch("https://www.foxsports.com/", ["fs1", "fox sports 1", "fs1 hd"], ["fs1.us2", "fox.sports.1.us2", "fs1.us"], True, "pay"),
            "FS2": _ch("https://www.foxsports.com/", ["fs2", "fox sports 2", "fs2 hd"], ["fs2.us2", "fox.sports.2.us2", "fs2.us"], True, "pay"),
            "FOX Deportes": _ch("https://www.foxdeportes.com/", ["fox deportes", "fox deportes hd", "fox deportes en espanol", "canal fox deportes"], ["fox.deportes.us2", "foxdeportes.us2", "fox.deportes.us", "foxdeportes.us", "canal.fox.deportes.sv"], True, "pay"),
            "NBA TV": _ch("https://www.nba.com/watch/nbatv", ["nba tv", "nbatv", "nba tv hd"], ["nba.tv.us2", "nbatv.us2", "nba.tv.hd.us2"], True, "pay"),
            "NFL Network": _ch("https://www.nfl.com/network/", ["nfl network", "nfl net", "nfl network hd"], ["nfl.network.us2", "nfl.net.us2", "nfl.network.hd.us2"], True, "pay"),
            "NHL Network": _ch("https://www.nhl.com/info/nhl-network", ["nhl network", "nhl net", "nhl network hd"], ["nhl.network.us2", "nhl.net.us2"], True, "pay"),
            "MLB Network": _ch("https://www.mlb.com/network", ["mlb network", "mlb net", "mlb network hd"], ["mlb.network.us2", "mlb.net.us2", "mlb.network.hd.us2"], True, "pay"),
        },
    },
    "Brasile (Extra)": {
        "allow_auto": False,
        "paese_label": "Brasile",
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BR2.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_BR1.xml.gz",
        "canali": {
            "TV Globo": _ch("https://globoplay.globo.com/", ["globo", "tv globo", "rede globo", "globo sp", "globo rj", "globo hd"]),
            "SBT": _ch("https://www.sbt.com.br/ao-vivo", ["sbt", "sbt hd", "sbt sp", "sbt rj"]),
            "Record": _ch("https://www.playplus.com/", ["record", "record tv", "tv record", "record sp", "record rj"]),
            "Xsports": _ch("https://www.xsports.com.br/", ["xsports", "x sports", "xsports brasil", "xsports br"], sport_only=True),
            "TV Cultura": _ch("https://cultura.uol.com.br/aovivo/", ["tv cultura", "cultura"]),
            "RedeTV!": _ch("https://www.redetv.uol.com.br/aovivo", ["redetv!", "rede tv!", "redetv"]),
            "TV Brasil": _ch("https://play.ebc.com.br/", ["tv brasil", "tv brasil hd"]),
        },
    },
    "Messico": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MX1.xml.gz",
        "canali": {
            "Azteca 7": _ch("https://www.tvazteca.com/azteca7/envivo", ["azteca 7", "azteca siete", "azteca 7 hd"], ["azteca.7.mx", "xhim-tdt.mx"]),
            "Azteca Deportes": _ch("https://www.tvazteca.com/aztecadeportes", ["azteca deportes"], sport_only=True),
            "Las Estrellas": _ch("https://www.lasestrellas.tv/", ["las estrellas", "canal de las estrellas"], ["las.estrellas.mx"]),
            "Canal 9 MX": _ch("https://www.canal9.mx/", ["canal 9", "nu9ve", "nueve"], ["canal.9.mx", "nu9ve.mx"]),
            "Imagen TV": _ch("https://www.imagentv.com/en-vivo", ["imagen tv", "imagen televisión", "imagen television"]),
            "Tubi MX": _ch("https://tubitv.com/live", ["tubi", "fox on tubi", "fox deportes en tubi"], sport_only=True),
        },
    },
    "Argentina": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AR1.xml.gz",
        "canali": {
            "Telefe": _ch("https://mitelefe.com/vivo/", ["telefe", "telefe hd"], ["telefe.ar", "telefe.hd.ar"]),
            "TV Pública AR": _ch("https://www.tvpublica.com.ar/vivo/", ["tv pública", "tv publica", "tv pública argentina", "canal 7"], ["tv.publica.ar", "tvpublica.ar"]),
            "El Trece": _ch("https://www.eltrecetv.com.ar/vivo/", ["el trece", "eltrece", "canal 13"], ["el.trece.ar", "eltrece.ar"]),
            "América TV AR": _ch("https://www.americatv.com.ar/vivo", ["américa", "america tv", "américa tv"], ["america.ar", "america.tv.ar"]),
            "El Nueve AR": _ch("https://www.elnueve.com.ar/en-vivo", ["el nueve", "elnueve", "canal 9"]),
        },
    },
    "Uruguay": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UY1.xml.gz",
        "canali": {
            "Canal 4 UY": _ch("https://www.canal4.com.uy/en-vivo", ["canal 4", "canal 4 montecarlo"]),
            "Canal 10 UY": _ch("https://www.canal10.com.uy/", ["canal 10", "canal 10 hd"]),
            "Teledoce": _ch("https://www.teledoce.com/en-vivo/", ["teledoce", "canal 12", "la tele"]),
            "TV Ciudad": _ch("https://www.tvciudad.uy/envivo/", ["tv ciudad"]),
        },
    },
    "Cile": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CL1.xml.gz",
        "canali": {
            "Chilevisión": _ch("https://www.chilevision.cl/senal-online", ["chilevisión", "chilevision", "chv"]),
            "TVN Chile": _ch("https://www.tvn.cl/en-vivo", ["tvn", "tvn chile"]),
            "Canal 13 CL": _ch("https://www.13.cl/en-vivo", ["canal 13", "13", "canal 13 hd"]),
        },
    },
    "Colombia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CO1.xml.gz",
        "canali": {
            "Caracol TV": _ch("https://www.caracoltv.com/senal-vivo", ["caracol", "caracol tv"]),
            "Canal RCN": _ch("https://www.canalrcn.com/senal-en-vivo", ["rcn", "canal rcn"]),
            "Señal Colombia": _ch("https://www.senalcolombia.tv/senal-en-vivo", ["señal colombia", "senal colombia"]),
        },
    },
    "Perù": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PE1.xml.gz",
        "canali": {
            "América TV PE": _ch("https://tvgo.americatv.com.pe/", ["américa tv", "america tv", "américa"]),
            "Latina PE": _ch("https://www.latina.pe/tvenvivo", ["latina", "latina televisión"]),
        },
    },
    "Ecuador": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EC1.xml.gz",
        "canali": {
            "Ecuavisa": _ch("https://www.ecuavisa.com/envivo", ["ecuavisa"]),
            "Teleamazonas": _ch("https://www.teleamazonas.com/envivo/", ["teleamazonas"]),
            "TC Televisión": _ch("https://www.tctelevision.com/en-vivo/", ["tc televisión", "tc television"]),
        },
    },
    "Costa Rica": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CR1.xml.gz",
        "canali": {
            "Teletica 7": _ch("https://www.teletica.com/en-vivo", ["teletica", "canal 7"]),
            "Repretel 6": _ch("https://www.repretel.com/en-vivo/", ["repretel 6", "canal 6"]),
        },
    },
    "Rep. Dominicana": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DO1.xml.gz",
        "canali": {
            "Color Visión": _ch("https://colorvision.com.do/en-vivo/", ["color visión", "color vision"]),
            "Telesistema 11": _ch("https://telesistema11.com.do/", ["telesistema", "telesistema 11"]),
        },
    },
    "El Salvador": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SV1.xml.gz",
        "canali": {
            "Canal 4 SV": _ch("https://www.tcsgo.com/", ["canal 4 de el salvador", "canal 4 sv", "canal 4 tcs"], ["canal.4.de.el.salvador.sv"]),
            "Canal 2 SV": _ch("https://www.tcsgo.com/", ["canal 2 de el salvador", "canal 2 sv", "canal 2 tcs"], ["canal.2.de.el.salvador.sv"]),
            "Canal 6 SV": _ch("https://www.tcsgo.com/", ["canal 6 de el salvador", "canal 6 sv", "canal 6 tcs"], ["canal.6.de.el.salvador.sv"]),
            "TCS GO": _ch("https://www.tcsgo.com/", ["tcs go", "tcs ahora", "tcs+"], sport_only=True),
            "TV Azteca Guate": _ch("https://tvaztecaguate.com/", ["tv azteca guate", "azteca guate"], override="Guatemala"),
            "a más Guate": _ch("https://tvaztecaguate.com/", ["a más guate", "a mas guate", "amas guate", "a+ guate"], override="Guatemala"),
            "RPC TV": _ch("https://www.rpctv.com/", ["canal 4 de panamá (rpc tv)", "rpc tv"], ["canal.4.de.panamá.(rpc.tv).sv"], override="Panama"),
            "TVMax": _ch("https://www.tvmax-9.com/", ["canal 9 de panamá (tvmax)", "tvmax"], ["canal.9.de.panamá.(tvmax).sv"], override="Panama"),
            "Canal 5 HN": _ch("https://www.televicentro.hn/", ["canal 5 el líder (honduras)", "canal 5 honduras"], ["canal.5.el.líder.(honduras).sv"], override="Honduras"),
            "Canal 3 GT": _ch("https://www.chapintv.com/", ["canal 3 de guatemala"], ["canal.3.de.guatemala.sv"], override="Guatemala"),
            "Canal 7 GT": _ch("https://www.chapintv.com/", ["canal 7 de guatemala"], ["canal.7.de.guatemala.sv"], override="Guatemala"),
        },
    },
    "Svizzera": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
        "canali": {
            "RSI La 2": _ch("https://www.rsi.ch/play/tv", ["rsi la 2", "rsi la2", "rsi la 2 hd"], ["rsi.la.2.ch", "rsi.la2.ch"]),
            "RSI Play": _ch("https://www.rsi.ch/play/tv", ["rsi play", "rsi sport", "play rsi", "rsi web"], sport_only=True),
        },
    },
    "Austria": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AT1.xml.gz",
        "canali": {
            "ServusTV": _ch("https://www.servustv.com/sport/", ["servustv", "servus tv", "servustv österreich", "servustv hd"], ["servus.tv.at", "servustv.at"]),
            "ORF 1": _ch("https://on.orf.at/live", ["orf 1", "orf1", "orf 1 hd", "orf eins", "orf eins hd"], ["orf.1.at", "orf1.at", "orf.1.hd.at"]),
            "ORF SPORT +": _ch("https://on.orf.at/live", ["orf sport +", "orf sport+", "orf sport plus", "orf sport + hd"], ["orf.sport.at", "orf.sport+.at", "orfsport.at", "orf.sport.plus.at"], True),
        },
    },
    "Belgio": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BE2.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/belgium.xml.gz",
        "canali": {
            "VRT 1": _ch("https://www.vrt.be/vrtmax/kanalen/vrt-1/", ["vrt 1", "één", "een", "een hd"], ["een.be", "vrt.1.be"]),
            "VRT Canvas": _ch("https://www.vrt.be/vrtmax/kanalen/vrt-canvas/", ["canvas", "vrt canvas", "canvas hd", "vrt 2"], ["canvas.be", "vrt.canvas.be"]),
            "Ketnet": _ch("https://www.vrt.be/vrtmax/kanalen/ketnet/", ["ketnet", "ketnet hd"], ["ketnet.be"]),
            "VTM": _ch("https://vtm.be/vtmgo/live-kijken", ["vtm", "vtm hd"], ["vtm.be", "vtm.hd.be"]),
            "VTM 2": _ch("https://vtm.be/vtmgo/live-kijken/vtm2", ["vtm 2", "vtm2", "vtm 2 hd"], ["vtm.2.be", "vtm2.be", "vtm.2.hd.be"]),
            "La Une": _ch("https://auvio.rtbf.be/", ["la une", "la une hd", "rtbf la une"], ["la.une.hd.be", "la.une.be", "laune.be"]),
            "Tipik": _ch("https://auvio.rtbf.be/", ["tipik", "tipik hd", "rtbf tipik", "la deux"], ["tipik.be", "tipik.hd.be"]),
            "Club RTL": _ch("https://www.rtlplay.be/", ["club rtl", "rtl club", "club rtl hd"], ["clubrtl.be", "club.rtl.be", "rtl.club.be"]),
            "RTL TVI": _ch("https://www.rtlplay.be/", ["rtl tvi", "rtl-tvi", "rtl tvi hd"], ["rtl-tvi.be", "rtl.tvi.be"]),
        },
    },
    "Olanda": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NL1.xml.gz",
        "canali": {
            "NPO 1": _ch("https://npo.nl/start/live/npo-1", ["npo 1", "npo 1 hd"]),
            "NPO 2": _ch("https://npo.nl/start/live/npo-2", ["npo 2", "npo 2 hd"]),
            "NPO 3": _ch("https://npo.nl/start/live/npo-3", ["npo 3", "npo 3 hd"]),
        },
    },
    "Svezia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SE1.xml.gz",
        "canali": {
            "SVT 1": _ch("https://www.svtplay.se/kanaler/svt1", ["svt1", "svt 1", "svt1 hd"]),
            "SVT 2": _ch("https://www.svtplay.se/kanaler/svt2", ["svt2", "svt 2", "svt2 hd"]),
            "SVT24": _ch("https://www.svtplay.se/kanaler/svt24", ["svt24", "svt 24"]),
            "TV4 SE": _ch("https://www.tv4play.se/", ["tv4", "tv4 hd", "tv4 se"]),
            "TV6 SE": _ch("https://www.tv6.se/", ["tv6", "tv6 se", "tv6 hd", "tv 6"]),
            "TV3 SE": _ch("https://www.tv3.se/", ["tv3", "tv3 se", "tv3 hd"]),
            "Kanal 5 SE": _ch("https://www.discoveryplus.se/", ["kanal 5", "kanal 5 se", "kanal 5 hd"]),
            "Kanal 9 SE": _ch("https://www.discoveryplus.se/", ["kanal 9", "kanal 9 se", "kanal 9 hd"]),
            "TV12 SE": _ch("https://www.tv4play.se/", ["tv12", "tv12 se", "tv 12"]),
        },
    },
    "Norvegia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NO1.xml.gz",
        "canali": {
            "NRK 1": _ch("https://tv.nrk.no/direkte/nrk1", ["nrk1", "nrk 1", "nrk1 hd"]),
            "NRK 2": _ch("https://tv.nrk.no/direkte/nrk2", ["nrk2", "nrk 2", "nrk2 hd"]),
            "NRK 3": _ch("https://tv.nrk.no/direkte/nrk3", ["nrk3", "nrk 3"]),
            "TV 2 Direkte": _ch("https://play.tv2.no/", ["tv 2 direkte", "tv 2", "tv2", "tv 2 hd", "tv2 direkte", "tv 2 norge"]),
            "TVNorge": _ch("https://www.discoveryplus.no/", ["tvnorge", "tvnorge hd", "tv norge"]),
            "TV3 NO": _ch("https://www.tv3.no/", ["tv3", "tv3 norge", "tv3 hd"]),
        },
    },
    "Danimarca": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DK1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/denmark.xml.gz",
        "canali": {
            "DR 1": _ch("https://www.dr.dk/drtv/kanal/dr1", ["dr1", "dr 1", "dr1 hd"]),
            "DR 2": _ch("https://www.dr.dk/drtv/kanal/dr2", ["dr2", "dr 2", "dr2 hd"]),
            "DRTV": _ch("https://www.dr.dk/drtv/", ["drtv", "dr tv"]),
        },
    },
    "Finlandia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FI1.xml.gz",
        "canali": {
            "Yle TV1": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv1", ["yle tv1", "tv1", "yle tv1 hd"]),
            "Yle TV2": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv2", ["yle tv2", "tv2", "yle tv2 hd"]),
            "Yle Teema & Fem": _ch("https://areena.yle.fi/tv/ohjelmat/yle-teema-fem", ["yle teema & fem", "yle teema/fem", "yle teema", "yle fem", "teema & fem"]),
            "MTV3 FI": _ch("https://www.mtv.fi/", ["mtv3", "mtv 3"]),
            "MTV Sub": _ch("https://www.mtv.fi/", ["mtv sub", "sub", "mtv sub hd"]),
            "Nelonen": _ch("https://www.ruutu.fi/", ["nelonen"]),
            "TV5 FI": _ch("https://www.discoveryplus.fi/", ["tv5", "tv5 fi", "tv5 hd"]),
            "Kutonen": _ch("https://www.discoveryplus.fi/", ["kutonen", "kutonen hd"]),
        },
    },
    "Irlanda": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IE1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/ireland.xml.gz",
        "canali": {
            "RTÉ One": _ch("https://www.rte.ie/player/onnow/66546216067", ["rté one", "rte one", "rte 1", "rté1", "rté one hd", "rte one hd"]),
            "RTÉ2": _ch("https://www.rte.ie/player/onnow/66546216068", ["rté2", "rte2", "rte 2", "rté 2", "rté2 hd", "rte2 hd", "rte 2 hd"]),
            "TG4": _ch("https://www.tg4.ie/en/player/watch-live/", ["tg4", "tg4 hd"]),
            "Virgin Media One": _ch("https://play.virginmediatelevision.ie/live", ["virgin media one", "virgin media 1", "tv3"]),
            "Virgin Media Two": _ch("https://play.virginmediatelevision.ie/live", ["virgin media two", "virgin media 2", "3e"]),
            "Virgin Media Three": _ch("https://play.virginmediatelevision.ie/live", ["virgin media three", "virgin media 3"]),
        },
    },
    "Australia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AU1.xml.gz",
        "epg_fallback_url": "https://i.mjh.nz/au/Sydney/epg.xml.gz",
        "canali": {
            "SBS": _ch("https://www.sbs.com.au/ondemand/live", ["sbs", "sbs hd", "sbs one"]),
            "SBS Viceland": _ch("https://www.sbs.com.au/ondemand/live", ["sbs viceland", "sbs viceland hd", "viceland"]),
            "NITV": _ch("https://www.sbs.com.au/ondemand/live", ["nitv", "nitv hd"]),
            "ABC TV": _ch("https://iview.abc.net.au/", ["abc tv", "abc", "abc hd"]),
            "Channel 7": _ch("https://7plus.com.au/live-tv", ["channel 7", "7", "7hd", "seven"]),
            "7mate": _ch("https://7plus.com.au/live-tv", ["7mate", "7mate hd", "7mate sydney", "7mate melbourne", "7mate brisbane", "7mate adelaide", "7mate perth", "7mate hobart"]),
            "7two": _ch("https://7plus.com.au/live-tv", ["7two", "7two hd"]),
            "Channel 9": _ch("https://www.9now.com.au/live-tv", ["channel 9", "9", "9hd", "nine"]),
            "9Gem": _ch("https://www.9now.com.au/live-tv", ["9gem", "9gem hd", "gem"]),
            "Network 10": _ch("https://10play.com.au/live", ["10", "network 10", "ten", "10 hd"]),
            "10 Drama": _ch("https://10play.com.au/live", ["10 drama", "10 bold", "10 bold drama"]),
        },
    },
    "Nuova Zelanda": {
        "allow_auto": False,
        "epg_url": "https://i.mjh.nz/nz/epg.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_NZ1.xml.gz",
        "canali": {
            "TVNZ 1": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 1", "tv1"]),
            "TVNZ 2": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 2", "tv2"]),
            "TVNZ Duke": _ch("https://www.tvnz.co.nz/livetv", ["duke", "tvnz duke"]),
            "Three": _ch("https://www.threenow.co.nz/live-tv-guide", ["three", "tv3", "three hd"]),
            "ThreeNow Sport 1": _ch("https://www.threenow.co.nz/live-tv-guide", ["threenow sport 1", "threenow sport", "three sport 1"], sport_only=True),
            "ThreeNow Sport 2": _ch("https://www.threenow.co.nz/live-tv-guide", ["threenow sport 2", "three sport 2"], sport_only=True),
            "Sky Open": _ch("https://www.skyopen.co.nz/", ["sky open", "prime", "sky open nz"]),
            "Whakaata Māori": _ch("https://www.whakaatamaori.co.nz/", ["whakaata māori", "whakaata maori", "maori tv"]),
        },
    },
    "Canada": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CA2.xml.gz",
        "canali": {
            "CBC": _ch("https://gem.cbc.ca/live", ["cbc", "cbc tv", "cbc toronto", "cbct"]),
            "ICI Télé": _ch("https://ici.tou.tv/", ["ici télé", "ici radio-canada télé", "radio-canada"]),
        },
    },
    "Giappone": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_JP2.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_JP1.xml.gz",
        "canali": {
            "NHK G": _ch("https://tver.jp/live", ["nhk g", "nhk総合"]),
            "NHK BS": _ch("https://www.nhk.jp/", ["nhk bs", "nhk bs1"]),
            "Nippon TV": _ch("https://tver.jp/live", ["ntv", "nippon tv", "日テレ"]),
            "TV Asahi": _ch("https://tver.jp/live", ["tv asahi", "テレビ朝日"]),
            "TBS JP": _ch("https://tver.jp/live", ["tbs", "tbsテレビ"]),
            "Fuji TV": _ch("https://tver.jp/live", ["fuji tv", "フジテレビ"]),
            "TV Tokyo": _ch("https://tver.jp/live", ["tv tokyo", "テレビ東京"]),
        },
    },
    "Corea del Sud": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_KR1.xml.gz",
        "canali": {
            "KBS1": _ch("https://onair.kbs.co.kr/", ["kbs1", "kbs 1", "kbs1 tv"], ["kbs1.kr"]),
            "KBS2": _ch("https://onair.kbs.co.kr/", ["kbs2", "kbs 2", "kbs2 tv"], ["kbs2.kr"]),
            "MBC KR": _ch("https://onair.imbc.com/", ["mbc", "mbc tv", "mbc kr"], ["mbc.kr"]),
            "SBS KR": _ch("https://play.sbs.co.kr/", ["sbs", "sbs tv", "sbs kr"], ["sbs.kr"]),
        },
    },
    "Indonesia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ID1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/indonesia.xml.gz",
        "canali": {
            "TVRI": _ch("https://klik.tvri.go.id/", ["tvri", "tvri nasional", "tvri hd"], ["tvri.id", "tvri.nasional.id"]),
            "TVRI Sport": _ch("https://klik.tvri.go.id/", ["tvri sport", "tvri sport hd"], ["tvri.sport.id", "tvri.sport.hd.id"], True),
            "RCTI": _ch("https://www.rctiplus.com/", ["rcti", "rcti hd"], ["rcti.id", "rcti.hd.id"]),
            "MNCTV": _ch("https://www.rctiplus.com/", ["mnctv", "mnc tv", "mnctv hd"], ["mnctv.id"]),
            "GTV ID": _ch("https://www.rctiplus.com/", ["gtv", "gtv hd", "global tv"], ["gtv.id", "gtv.hd.id"]),
            "iNews": _ch("https://www.rctiplus.com/", ["inews", "inews tv", "inews hd"], ["inews.id"]),
            "Indosiar": _ch("https://www.vidio.com/", ["indosiar", "indosiar hd"], ["indosiar.id", "indosiar.hd.id"]),
            "SCTV": _ch("https://www.vidio.com/", ["sctv", "sctv hd"], ["sctv.id", "sctv.hd.id"]),
            "MOJI": _ch("https://www.vidio.com/", ["moji", "moji tv", "moji hd", "o channel"], ["moji.id"]),
            "Trans7": _ch("https://www.transtv.co.id/live/trans7", ["trans7", "trans 7", "trans7 hd"], ["trans7.id"]),
        },
    },
    "Malesia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MY1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/malaysia.xml.gz",
        "canali": {
            "TV1 MY": _ch("https://rtmklik.rtm.gov.my/", ["tv1", "rtm tv1", "tv1 hd"], ["tv1.my", "tv1.hd.my"]),
            "TV2 MY": _ch("https://rtmklik.rtm.gov.my/", ["tv2", "rtm tv2", "tv2 hd"], ["tv2.my", "tv2.hd.my"]),
            "TV Okey": _ch("https://rtmklik.rtm.gov.my/", ["tv okey", "okey", "rtm okey"], ["tv.okey.my", "okey.my"]),
            "Sukan RTM": _ch("https://rtmklik.rtm.gov.my/", ["sukan rtm", "tv sukan", "rtm sukan"], ["sukan.rtm.my", "tv.sukan.my"], True),
            "TV3 MY": _ch("https://www.tonton.com.my/", ["tv3", "tv3 malaysia", "tv3 hd"], ["tv3.my", "tv3.hd.my"]),
            "8TV MY": _ch("https://www.tonton.com.my/", ["8tv", "8tv hd"], ["8tv.my", "8tv.hd.my"]),
        },
    },
    "Singapore": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SG1.xml.gz",
        "canali": {
            "Channel 5 SG": _ch("https://www.mewatch.sg/channels/channel-5/97098", ["channel 5", "channel 5 sg", "mediacorp channel 5", "ch 5"], ["channel.5.sg", "channel.5.hd.sg"]),
            "Channel 8 SG": _ch("https://www.mewatch.sg/channels/channel-8/97104", ["channel 8", "channel 8 sg", "mediacorp channel 8"], ["channel.8.sg", "channel.8.hd.sg"]),
            "Channel U SG": _ch("https://www.mewatch.sg/channels/channel-u/97129", ["channel u", "channel u sg"], ["channel.u.sg", "channel.u.hd.sg"]),
            "Suria": _ch("https://www.mewatch.sg/channels/suria/97084", ["suria", "mediacorp suria"], ["suria.sg", "suria.hd.sg"]),
        },
    },
    "Hong Kong": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HK1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/hongkong.xml.gz",
        "canali": {
            "HOY TV": _ch("https://hoy.tv/live?channel=77", ["hoy tv", "hoy", "hk open tv", "ch 77"], ["hoy.tv.hk", "hoytv.hk"]),
            "HOY Infotainment": _ch("https://hoy.tv/live?channel=78", ["hoy infotainment", "hoy 78", "ch 78"], ["hoy.infotainment.hk"]),
            "RTHK 32": _ch("https://www.rthk.hk/tv", ["rthk 32", "rthk tv 32", "港台電視32"], ["rthk.32.hk", "rthk.tv.32.hk"]),
            "ViuTV": _ch("https://viu.tv/ch/99", ["viutv", "viu tv", "viutv 99"], ["viutv.hk"]),
            "TVB Jade": _ch("https://www.mytvsuper.com/", ["tvb jade", "jade", "翡翠台"], ["tvb.jade.hk", "jade.hk"]),
        },
    },
    "Thailandia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/thailand.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TH1.xml.gz",
        "canali": {
            "PPTV HD 36": _ch("https://www.pptvhd36.com/live", ["pptv", "pptv hd", "pptv hd 36", "pptv 36"], ["pptv.hd.36.th", "pptv.36.th", "pptv.th"]),
            "Thairath TV": _ch("https://www.thairath.co.th/tv/live", ["thairath tv", "thairath", "thairath tv 32"], ["thairath.tv.th"]),
            "Channel 7 TH": _ch("https://www.ch7.com/live.html", ["ch7", "channel 7", "ch7 hd", "7hd"], ["ch7.hd.th", "channel.7.th"]),
            "MCOT 9": _ch("https://www.mcot.net/", ["mcot", "mcot hd", "9 mcot hd"], ["mcot.hd.th", "9.mcot.hd.th"]),
            "T Sports 7": _ch("https://www.tsports7.com/", ["t sports 7", "t-sports 7", "t sports"], ["t.sports.7.th"], True),
            "True4U": _ch("https://true4u.com/live/", ["true4u", "true 4u", "true4u 24"], ["true4u.th"]),
        },
    },
    "Kazakistan": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_KZ1.xml.gz",
        "canali": {
            "Qazsport": _ch("https://qazsporttv.kz/ru/live", ["qazsport", "kazsport", "qazsport hd"], ["qazsport.kz", "kazsport.kz"], True),
            "Qazaqstan": _ch("https://qazaqstan.tv/live", ["qazaqstan", "kazakhstan", "qazaqstan.kz", "qazaqstan tv"], ["qazaqstan.kz", "qazaqstan.tv.kz"]),
        },
    },
    "Romania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RO2.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_RO1.xml.gz",
        "canali": {
            "TVR 1": _ch("https://www.tvrplus.ro/", ["tvr 1", "tvr1", "tvr 1 hd"], ["tvr.1.hd.ro", "tvr.1.ro"]),
            "TVR 2": _ch("https://www.tvrplus.ro/", ["tvr 2", "tvr2", "tvr 2 hd"], ["tvr.2.hd.ro", "tvr.2.ro"]),
            "TVR Sport": _ch("https://www.tvrplus.ro/", ["tvr sport", "tvr sport hd"], ["tvr.sport.hd.ro", "tvr.sport.ro"], True),
            "Pro TV": _ch("https://voyo.ro/", ["pro tv", "protv", "pro tv hd"], ["pro.tv.hd.ro", "pro.tv.ro"]),
            **{f"Digi Sport {i}": _ch(f"https://www.digisport.ro/live/digisport-{i}", [f"digi sport {i}", f"digi sport {i} hd", f"digisport {i}", f"digisport{i}"], [f"digi.sport.{i}.hd.ro", f"digi.sport.{i}.ro", f"digisport.{i}.ro"], True, "free") for i in range(1, 5)},
            **{f"Prima Sport {i}": _ch("https://www.primaplay.ro/", [f"prima sport {i}", f"prima sport {i} hd"], [f"prima.sport.{i}.hd.ro", f"prima.sport.{i}.ro"], True, "free") for i in range(1, 6)},
            "TV5MONDE Europe": _ch("https://www.tv5monde.com/", ["tv5monde europe", "tv5 monde europe", "tv5monde"], ["tv5.monde.europe.ro", "tv5monde.europe.ro"], override="Europa"),
        },
    },
    "Moldavia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/moldova.xml.gz",
        "canali": {
            "Moldova 1": _ch("https://moldova1.md/", ["moldova 1", "moldova1", "trm moldova 1", "m1"]),
            "Moldova 2": _ch("https://trm.md/", ["moldova 2", "moldova2", "trm moldova 2", "m2"]),
            "We Sport": _ch("https://wesport.md/", ["we sport", "wesport", "we sport tv", "we sport md"], sport_only=True),
            "TVR Moldova": _ch("https://tvrmoldova.md/", ["tvr moldova"]),
        },
    },
    "Portogallo": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PT1.xml.gz",
        "canali": {
            "RTP 1": _ch("https://www.rtp.pt/play/direto/rtp1", ["rtp 1", "rtp1", "rtp 1 hd"], ["rtp.1.pt", "rtp.1.hd.pt"]),
            "RTP 2": _ch("https://www.rtp.pt/play/direto/rtp2", ["rtp 2", "rtp2", "rtp 2 hd"], ["rtp.2.pt", "rtp.2.hd.pt"]),
            "RTP 3": _ch("https://www.rtp.pt/play/direto/rtp3", ["rtp 3", "rtp3"], ["rtp.3.pt"]),
            "RTP Internacional": _ch("https://www.rtp.pt/play/direto/rtpinternacional", ["rtp internacional"], ["rtp.internacional.pt"]),
            "RTP África": _ch("https://www.rtp.pt/play/direto/rtpafrica", ["rtp áfrica", "rtp africa"], ["rtp.africa.pt", "rtp.áfrica.pt"]),
            "SIC": _ch("https://sic.pt/", ["sic", "sic hd"], ["sic.pt", "sic.hd.pt"]),
            "SIC Notícias": _ch("https://sicnoticias.pt/", ["sic notícias", "sic noticias"], ["sic.noticias.pt", "sic.notícias.pt"]),
            "TVI": _ch("https://tviplayer.iol.pt/direto/TVI", ["tvi", "tvi hd"], ["tvi.pt", "tvi.hd.pt"]),
            "V+ TVI": _ch("https://tviplayer.iol.pt/direto/VMAIS", ["v+ tvi", "v+"], ["v+.tvi.pt", "tvi.ficcao.pt"]),
            "CMTV": _ch("https://www.cmjornal.pt/cmtv", ["cmtv", "cmtv hd"], ["cmtv.pt", "cmtv.hd.pt"]),
            "News Now PT": _ch("https://www.nowcanal.pt/", ["now", "canal now"], ["now.pt"]),
            **{f"Sport TV {i}": _ch("https://www.sporttv.pt/", [f"sport tv {i}", f"sport tv{i}", f"sport tv {i} hd", f"sport.tv {i}"], [f"sport.tv{i}.pt", f"sport.tv.{i}.pt", f"sport.tv{i}.hd.pt", f"sport.tv.{i}.hd.pt"], True, "pay") for i in range(1, 8)},
            "Sport TV NBA": _ch("https://www.sporttv.pt/", ["sport tv nba", "nba tv pt"], ["sport.tv.nba.pt"], True, "pay"),
            **{f"DAZN {i} PT": _ch("https://www.dazn.com/pt-PT/home", [f"dazn {i}", f"dazn {i} hd", f"dazn {i} pt", f"eleven sports {i}", f"eleven {i}"], [f"dazn.{i}.pt", f"dazn.{i}.hd.pt", f"eleven.sports.{i}.pt"], True, "pay") for i in range(1, 7)},
        },
    },
    "Polonia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PL1.xml.gz",
        "canali": {
            "TVP 1": _ch("https://sport.tvp.pl/", ["tvp 1", "tvp 1 hd", "tvp1"], ["tvp.1.pl", "tvp.1.hd.pl"]),
            "TVP 2": _ch("https://sport.tvp.pl/", ["tvp 2", "tvp 2 hd", "tvp2"], ["tvp.2.pl", "tvp.2.hd.pl"]),
            "TVP 3": _ch("https://sport.tvp.pl/", ["tvp 3", "tvp3", "tvp 3 hd"], ["tvp.3.pl", "tvp3.pl", "tvp.3.hd.pl"]),
            "TVP Sport": _ch("https://sport.tvp.pl/", ["tvp sport", "tvp sport hd"], ["tvp.sport.pl", "tvp.sport.hd.pl"], True),
            "TVP Polonia": _ch("https://sport.tvp.pl/", ["tvp polonia"], ["tvp.polonia.pl"]),
            "Polsat": _ch("https://www.polsatsport.pl/", ["polsat", "polsat hd"], ["polsat.pl", "polsat.hd.pl"]),
            "Super Polsat": _ch("https://www.polsatsport.pl/", ["super polsat", "super polsat hd"], ["super.polsat.pl", "super.polsat.hd.pl"]),
            "TV4 PL": _ch("https://www.polsatsport.pl/", ["tv4", "tv 4"], ["tv4.pl", "tv4.hd.pl"]),
            "TV6 PL": _ch("https://www.polsatsport.pl/", ["tv6", "tv 6"], ["tv6.pl", "tv6.hd.pl"]),
            "TVN": _ch("https://player.pl/", ["tvn", "tvn hd"], ["tvn.pl", "tvn.hd.pl"]),
            "TVN 7": _ch("https://player.pl/", ["tvn 7", "tvn7", "tvn 7 hd"], ["tvn.7.pl", "tvn.7.hd.pl"]),
            "TTV": _ch("https://player.pl/", ["ttv", "ttv hd"], ["ttv.pl", "ttv.hd.pl"]),
            "Metro": _ch("https://player.pl/", ["metro", "metro hd"], ["metro.pl", "metro.hd.pl"]),
            "TV Puls": _ch("https://tvpuls.pl/", ["tv puls", "tv puls hd"], ["tv.puls.pl", "tv.puls.hd.pl"]),
            "Canal+ Sport PL": _ch("https://www.canalplus.com/pl/", ["canal+ sport", "canal+ sport hd"], ["canal+.sport.pl", "canal+.sport.hd.pl"], True, "pay"),
            **{f"Canal+ Sport {i} PL": _ch("https://www.canalplus.com/pl/", [f"canal+ sport {i}", f"canal+ sport {i} hd"], [f"canal+.sport.{i}.pl", f"canal+.sport.{i}.hd.pl"], True, "pay") for i in range(2, 6)},
            **{f"Canal+ Extra {i} PL": _ch("https://www.canalplus.com/pl/", [f"canal+ extra {i}", f"canal+ extra {i} hd"], [f"canal+.extra.{i}.hd.pl", f"canal+.extra.{i}.pl"], True, "pay") for i in range(1, 19)},
            "Canal+ Premium PL": _ch("https://www.canalplus.com/pl/", ["canal+ premium", "canal+ premium hd"], ["canal+.premium.hd.pl", "canal+.premium.pl"], False, "pay"),
            "Canal+ 360 PL": _ch("https://www.canalplus.com/pl/", ["canal+ 360", "canal+ 360 hd"], ["canal+.360.hd.pl", "canal+.360.pl"], True, "pay"),
            **{f"Eleven Sports {i} PL": _ch("https://www.elevensports.pl/", [f"eleven sports {i}", f"eleven sports {i} hd", f"eleven sports {i} 4k"], [f"eleven.sports.{i}.pl", f"eleven.sports.{i}.hd.pl", f"eleven.sports.{i}.4k.pl"], True, "pay") for i in range(1, 5)},
            "Polsat Sport 1": _ch("https://www.polsatsport.pl/", ["polsat sport", "polsat sport hd", "polsat sport 1", "polsat sport 1 hd"], ["polsat.sport.pl", "polsat.sport.hd.pl", "polsat.sport.1.pl"], True, "pay"),
            "Polsat Sport 2": _ch("https://www.polsatsport.pl/", ["polsat sport extra", "polsat sport extra hd", "polsat sport 2", "polsat sport 2 hd"], ["polsat.sport.extra.pl", "polsat.sport.extra.hd.pl", "polsat.sport.2.pl"], True, "pay"),
            "Polsat Sport 3": _ch("https://www.polsatsport.pl/", ["polsat sport news", "polsat sport news hd", "polsat sport 3", "polsat sport 3 hd"], ["polsat.sport.news.pl", "polsat.sport.news.hd.pl", "polsat.sport.3.pl"], True, "pay"),
            "Polsat Sport Fight": _ch("https://www.polsatsport.pl/", ["polsat sport fight", "polsat sport fight hd"], ["polsat.sport.fight.pl", "polsat.sport.fight.hd.pl"], True, "pay"),
            **{f"Polsat Sport Premium {i}": _ch("https://www.polsatsport.pl/", [f"polsat sport premium {i}", f"polsat sport premium {i} hd"], [f"polsat.sport.premium.{i}.pl", f"polsat.sport.premium.{i}.hd.pl"], True, "pay") for i in range(1, 7)},
            "TVN Turbo": _ch("https://player.pl/", ["tvn turbo", "tvn turbo hd"], ["tvn.turbo.pl", "tvn.turbo.hd.pl"], False, "pay"),
            "Motowizja": _ch("https://motowizja.pl/", ["motowizja", "motowizja hd"], ["motowizja.pl", "motowizja.hd.pl"], True, "pay"),
            "FightKlub PL": _ch("https://www.fightklub.pl/", ["fightklub", "fightklub hd"], ["fightklub.pl", "fightklub.hd.pl"], True, "pay"),
            "Extreme Sports PL": _ch("https://www.extremesportschannel.com/", ["extreme sports", "extreme sports channel"], ["extreme.sports.channel.pl", "extreme.sports.pl"], True, "pay"),
        },
    },
    "Grecia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_GR1.xml.gz",
        "canali": {
            "ERT 1": _ch("https://www.ertflix.gr/", ["ert 1", "ert1", "ερτ 1", "ερτ1", "ετ1"], ["ert.1.gr", "ert1.gr", "ert.1.hd.gr"]),
            "ERT 2": _ch("https://www.ertflix.gr/", ["ert 2", "ert2", "ερτ 2", "ερτ2", "ερτ 2 σπορ", "ερτ2 σπορ", "ert 2 spor", "επτ 2", "ετ2"], ["ert.2.gr", "ert2.gr", "ert.2.hd.gr", "ert.2.spor.gr"]),
            "ERT 3": _ch("https://www.ertflix.gr/", ["ert 3", "ert3", "ερτ 3", "ερτ3"], ["ert.3.gr", "ert3.gr", "ert.3.hd.gr"]),
            "ERT Sports 1": _ch("https://www.ertflix.gr/", ["ert sports", "ert sports 1", "ερτ sports", "ερτ sports 1", "ερτ σπορ"], ["ert.sports.1.live.gr", "ert.sports.1.gr", "ert.sports.gr"], True),
            "ERT Sports 2": _ch("https://www.ertflix.gr/", ["ert sports 2", "ερτ sports 2"], ["ert.sports.2.gr"], True),
            "ERT Sports 3": _ch("https://www.ertflix.gr/", ["ert sports 3", "ερτ sports 3"], ["ert.sports.3.gr"], True),
            **{
                f"Magenta Sport {i}": _ch(
                    "https://www.magentatv.gr/",
                    [
                        f"magenta sport {i}", f"magenta sport {i} hd", f"magenta sport {i} 4k", f"magenta sport {i} l",
                        f"magentasport {i}", f"magenta sports {i}", f"magenta sport {i} league",
                        f"cosmote sport {i}", f"cosmote sport {i} hd", f"cosmote sport {i} 4k",
                    ],
                    [
                        f"magenta.sport.{i}.gr", f"magenta.sport.{i}.l.gr", f"magenta.sport.{i}.hd.gr",
                        *(["magenta.sport.4k.gr"] if i == 4 else []),
                        f"cosmote.sport.{i}.gr", f"cosmote.sport.{i}.hd.gr",
                    ],
                    True,
                    "pay",
                )
                for i in range(1, 6)
            },
            "Action 24": _ch("https://www.action24.gr/live-tv/", ["action 24", "action24"], ["action.24.gr", "action24.gr"]),
            "OPEN": _ch("https://www.tvopen.gr/live", ["open", "open beyond", "open tv"], ["open.gr", "open.beyond.gr"]),
            "MEGA": _ch("https://www.megatv.com/live/", ["mega", "mega channel", "mega tv"], ["mega.gr"]),
            "ALPHA": _ch("https://www.alphatv.gr/live/", ["alpha", "alpha tv"], ["alpha.gr"]),
            "STAR": _ch("https://www.star.gr/tv/live-stream", ["star", "star channel"], ["star.gr"]),
            "SKAI": _ch("https://www.skaitv.gr/live", ["skai", "σκαι"], ["skai.gr"]),
            "ANT1": _ch("https://www.antenna.gr/live", ["ant1", "ant1 hd", "αντ1"], ["ant1.gr", "ant1.hd.gr"]),
        },
    },
    "Bulgaria": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BG1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/bulgaria.xml.gz",
        "canali": {
            "BNT 1": _ch("https://tv.bnt.bg/bnt1", ["bnt 1", "бнт 1", "bnt1", "bnt 1 hd", "бнт 1 hd"]),
            "BNT 2": _ch("https://tv.bnt.bg/bnt2", ["bnt 2", "бнт 2", "bnt2", "bnt 2 hd"]),
            "BNT 3": _ch("https://tv.bnt.bg/bnt3", ["bnt 3", "бнт 3", "bnt3", "bnt 3 hd", "бнт 3 hd", "bnt hd"], sport_only=True),
            "bTV BG": _ch("https://btvplus.bg/live/", ["btv", "бтв", "btv hd"]),
            "NOVA BG": _ch("https://nova.bg/live", ["nova", "nova tv", "нова", "нова тв"]),
        },
    },
    "Malta": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MT1.xml.gz",
        "canali": {
            "TVM": _ch("https://tvmi.mt/live/1", ["tvm", "tvm hd"]),
            "TVMsport+": _ch("https://tvmi.mt/live/2", ["tvmsport+", "tvm sport+", "tvmsport"], sport_only=True),
        },
    },
    "Israele": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IL1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/israel.xml.gz",
        "canali": {
            "Kan 11": _ch("https://www.kan.org.il/live/", ["kan 11", "kan 11 hd", "\u05db\u05d0\u05df 11", "\u05db\u05d0\u05df 11 hd", "channel 11", "kan"], ["kan.11.il", "kan.11.hd.il"]),
            "Keshet 12": _ch("https://www.mako.co.il/mako-vod-live-tv/VOD-6540b8dcb64fd31006.htm", ["keshet 12", "channel 12", "\u05e7\u05e9\u05ea 12", "\u05e2\u05e8\u05d5\u05e5 12"]),
            "Reshet 13": _ch("https://13tv.co.il/live/", ["reshet 13", "channel 13", "\u05e8\u05e9\u05ea 13", "\u05e2\u05e8\u05d5\u05e5 13"]),
            "Channel 14 IL": _ch("https://www.now14.co.il/", ["channel 14", "\u05e2\u05e8\u05d5\u05e5 14", "now 14"]),
        },
    },
    "Turchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "canali": {
            "TRT 1": _ch("https://www.trtizle.com/canli/tv/trt-1", ["trt 1", "trt1", "trt 1 hd"], ["trt.1.tr", "trt1.tr", "trt.1.hd.tr"]),
            "TRT Spor": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", ["trt spor", "trt spor hd"], ["trt.spor.hd.tr", "trt.spor.tr", "trtspor.tr"], True),
            "TRT Spor Yıldız": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr", "trtsporyildiz.tr"], True),
            "HT Spor": _ch("https://www.htspor.com/yayin-akisi", ["ht spor", "ht spor hd"], ["ht.spor.tr"], True),
            "A Spor": _ch("https://www.aspor.com.tr/webtv/canli-yayin", ["a spor", "aspor", "a spor hd"], ["a.spor.tr", "a.spor.hd.tr"], True),
            "TV8,5": _ch("https://www.tv8bucuk.com/", ["tv8,5", "tv8.5", "tv 8,5", "tv8,5 hd"], ["tv8.5.tr"]),
            "ATV": _ch("https://www.atv.com.tr/canli-yayin", ["atv", "atv hd"], ["atv.tr", "atv.hd.tr"]),
            "S Sport": _ch("https://www.ssportplus.com/", ["s sport", "s sport hd", "s sport 1", "s sport1"], ["s.sport.tr", "s.sport.hd.tr", "s.sport.1.tr"], True, "pay"),
            "S Sport 2": _ch("https://www.ssportplus.com/", ["s sport 2", "s sport 2 hd", "s sport2"], ["s.sport.2.tr", "s.sport.2.hd.tr"], True, "pay"),
        },
    },
    "Rep. Ceca": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
        "canali": {
            "ČT sport": _ch("https://sport.ceskatelevize.cz/", ["čt sport", "ct sport", "čt sport hd", "ct sport hd", "ct4 sport"], ["ct.sport.cz", "ctsport.cz", "ct.sport.hd.cz"], True),
            "ČT2": _ch("https://www.ceskatelevize.cz/ivysilani/", ["čt2", "ct2", "čt 2", "ct 2", "čt2 hd"], ["ct2.cz", "ct.2.cz"]),
            **{f"Sport {i} CZ": _ch("https://www.sport1tv.cz/", [f"sport {i}", f"sport{i}", f"sport {i} hd", f"sport{i} hd", f"sport {i} cz"], [f"sport{i}.cz", f"sport.{i}.cz", f"sport{i}.hd.cz"], True, "pay") for i in (1, 2)},
        },
    },
    "Slovacchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SK1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/slovakia.xml.gz",
        "canali": {
            "Jednotka": _ch("https://www.stvr.sk/televizia/live-1", ["jednotka", "jednotka hd", "stvr jednotka"], ["jednotka.hd.sk", "jednotka.sk"]),
            "Dvojka": _ch("https://www.stvr.sk/televizia/live-2", ["dvojka", "dvojka hd", "stvr dvojka"], ["dvojka.hd.sk", "dvojka.sk"]),
            "Markíza": _ch("https://voyo.markiza.sk/", ["markíza", "tv markíza", "markiza", "markíza hd"], ["markíza.hd.sk", "markiza.sk"]),
            "Dajto": _ch("https://voyo.markiza.sk/", ["dajto", "tv dajto", "dajto hd"], ["dajto.hd.sk", "dajto.sk"]),
            "TV JOJ": _ch("https://videoportal.joj.sk/", ["joj", "tv joj", "joj hd"], ["joj.hd.sk", "joj.sk"]),
        },
    },
    "Lussemburgo": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/luxembourg.xml.gz",
        "canali": {
            "RTL Télé Lëtzebuerg": _ch("https://www.rtl.lu/tele", ["rtl télé lëtzebuerg", "rtl tele letzebuerg", "rtl letzebuerg", "rtl télé", "rtl tele", "rtl télé lëtzebuerg hd"]),
            "RTL Zwee": _ch("https://www.rtl.lu/tele", ["rtl zwee", "rtl 2 letzebuerg", "rtl zwee hd"]),
        },
    },
    "Lituania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LT1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/lithuania.xml.gz",
        "canali": {
            "LRT Televizija": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", ["lrt televizija", "lrt", "lrt tv", "lrt hd", "lrt televizija hd"], ["lrt.televizija.lt", "lrt.lt"]),
            "LRT Plius": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", ["lrt plius", "lrt plius hd", "lrt kultūra", "lrt kultura"], ["lrt.plius.lt"]),
            "LNK": _ch("https://lnk.lt/", ["lnk", "lnk hd"], ["lnk.lt", "lnk.hd.lt"]),
            "TV3 LT": _ch("https://play.tv3.lt/", ["tv3", "tv3 lt", "tv3 hd", "tv3 lietuva"], ["tv3.lt", "tv3.hd.lt"]),
            "TV6 LT": _ch("https://play.tv3.lt/", ["tv6", "tv6 lt", "tv6 hd", "tv6 lietuva"], ["tv6.lt", "tv6.hd.lt"]),
            "BTV LT": _ch("https://lnk.lt/", ["btv", "btv lt", "btv hd"], ["btv.lt"]),
        },
    },
    "Lettonia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LV1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/latvia.xml.gz",
        "canali": {
            "LTV1": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv1", ["ltv1", "ltv 1", "ltv1 hd"], ["ltv1.lv", "ltv.1.lv"]),
            "LTV7": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv7", ["ltv7", "ltv 7", "ltv7 hd"], ["ltv7.lv", "ltv.7.lv"]),
            "TV3 LV": _ch("https://play.tv3.lv/", ["tv3", "tv3 lv", "tv3 hd", "tv3 latvija"], ["tv3.lv", "tv3.hd.lv"]),
            "TV6 LV": _ch("https://play.tv3.lv/", ["tv6", "tv6 lv", "tv6 hd", "tv6 latvija"], ["tv6.lv", "tv6.hd.lv"]),
        },
    },
    "Ucraina": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UA1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/ukraine.xml.gz",
        "canali": {
            "Suspilne Sport": _ch("https://suspilne.media/sport/", ["suspilne sport", "суспільне спорт", "суспільне. спорт", "pershyi sport"], sport_only=True),
            "Pershyi": _ch("https://suspilne.media/", ["pershyi", "перший", "suspilne pershyi", "ua: перший", "перший (суспільне)"]),
            "MEGOGO Sport": _ch("https://megogo.net/", ["megogo sport", "мегого спорт", "megogo спорт"], sport_only=True),
        },
    },
    "Russia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/russia.xml.gz",
        "canali": {
            "Match TV": _ch("https://matchtv.ru/on-air", ["match tv", "match!", "матч!", "матч тв", "матч! тв", "матч-тв"], sport_only=True),
        },
    },
    "Slovenia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/slovenia.xml.gz",
        "canali": {
            "TV Slovenija 1": _ch("https://www.rtvslo.si/tv/vzivo/tvs1", ["tv slovenija 1", "slo 1", "tv slo 1", "slovenija 1", "tvs 1"]),
            "TV Slovenija 2": _ch("https://www.rtvslo.si/tv/vzivo/tvs2", ["tv slovenija 2", "slo 2", "tv slo 2", "slovenija 2", "tvs 2"]),
            "Kanal A": _ch("https://www.24ur.com/", ["kanal a", "kanal a slovenija", "kanal a hd"]),
            "POP TV": _ch("https://www.24ur.com/", ["pop tv", "pop tv hd"]),
            "Planet TV": _ch("https://www.planet-tv.si/", ["planet tv", "planet"]),
        },
    },
    "Estonia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/estonia.xml.gz",
        "canali": {
            "ETV": _ch("https://etv.err.ee/", ["etv", "etv hd"]),
            "ETV2": _ch("https://etv2.err.ee/", ["etv2", "etv 2", "etv2 hd"]),
            "ETV+": _ch("https://etvpluss.err.ee/", ["etv+", "etv pluss"]),
            "Kanal 2 EE": _ch("https://kanal2.postimees.ee/", ["kanal 2", "kanal 2 hd"]),
            "TV3 EE": _ch("https://play.tv3.ee/", ["tv3", "tv3 ee", "tv3 eesti"]),
        },
    },
    "Islanda": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/iceland.xml.gz",
        "canali": {
            "RÚV": _ch("https://www.ruv.is/sjonvarp", ["rúv", "ruv", "ruv 1"]),
            "RÚV 2": _ch("https://www.ruv.is/sjonvarp", ["rúv 2", "ruv 2"]),
        },
    },
    "Georgia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/georgia.xml.gz",
        "canali": {
            "1TV Sport": _ch("https://1tv.ge/", ["1tv sport", "pirveli arkhi sport", "1 არხი სპორტი"], sport_only=True),
            "1TV Georgia": _ch("https://1tv.ge/", ["1tv", "1tv georgia", "პირველი არხი"]),
        },
    },
    "Macedonia del Nord": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/macedonia.xml.gz",
        "canali": {
            "MRT 1": _ch("https://play.mrt.com.mk/", ["mrt 1", "mtv 1", "мрт 1", "мтв 1", "mrt 1 hd"]),
            "MRT 3": _ch("https://play.mrt.com.mk/", ["mrt 3", "mtv 3", "мрт 3", "мтв 3"], sport_only=True),
        },
    },
    "Montenegro": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/montenegro.xml.gz",
        "canali": {
            "RTCG 1": _ch("https://rtcg.me/", ["rtcg 1", "tvcg 1", "rtcg1", "tvcg1"]),
            "RTCG 2": _ch("https://rtcg.me/", ["rtcg 2", "tvcg 2", "rtcg2", "tvcg2"]),
        },
    },
    "Ungheria": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HU1.xml.gz",
        "canali": {
            "M4 Sport": _ch("https://mediaklikk.hu/m4-sport/", ["m4 sport", "m4 sport hd", "m4", "m4 sport+"], ["m4.sport.hu", "m4sport.hu", "m4.hu"], True),
            "Duna": _ch("https://mediaklikk.hu/duna/", ["duna", "duna tv", "duna hd"], ["duna.hu"]),
            **{f"Sport {i} HU": _ch("https://www.sport1tv.hu/", [f"sport {i}", f"sport{i}", f"sport {i} hd", f"sport{i} hu"], [f"sport{i}.hu", f"sport.{i}.hu", f"sport{i}.hd.hu"], True, "pay") for i in (1, 2)},
        },
    },
    "Serbia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/serbia.xml.gz",
        "canali": {
            "RTS 1": _ch("https://rtsplaneta.rs/", ["rts 1", "rts1", "rts 1 hd", "ртс 1"], ["rts.1.hd.rs", "rts.1.rs", "rts1.rs"]),
            "RTS 2": _ch("https://rtsplaneta.rs/", ["rts 2", "rts2", "rts 2 hd", "ртс 2"], ["rts.2.hd.rs", "rts.2.rs", "rts2.rs"]),
            "RTS 3": _ch("https://rtsplaneta.rs/", ["rts 3", "rts3", "ртс 3"], ["rts.3.rs"]),
            **{
                f"Arena Premium {i} RS": _ch(
                    "https://www.tvarenasport.com/",
                    [f"arena premium {i}", f"arena premium {i} hd", f"arena sport premium {i}", f"arena {i} premium", f"arena {i} premium hd", f"arena sport {i} premium"],
                    [f"arena.premium.{i}.hd.(rs).rs", f"arena.premium.{i}.rs", f"arena.sport.premium.{i}.rs", f"arena.sport.{i}.premium.rs"],
                    True,
                    "pay",
                )
                for i in range(1, 6)
            },
            **{
                f"Arena Sport {i} RS": _ch(
                    "https://www.tvarenasport.com/",
                    [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} rs"],
                    [f"arena.sport.{i}.hd.(rs).rs", f"arena.sport.{i}.rs", f"arena.sport.{i}.hd.rs"],
                    True,
                    "pay",
                )
                for i in range(1, 11)
            },
            "Arena Tenis RS": _ch("https://www.tvarenasport.com/", ["arena tenis", "arena tennis", "tv arena tenis", "arena sport tenis"], ["arena.tenis.rs", "arena.tennis.rs"], True, "pay"),
            "Arena Adrenalin RS": _ch("https://www.tvarenasport.com/", ["arena adrenalin", "arena sport adrenalin", "arena adrenalin rs"], ["arena.adrenalin.rs", "arena.sport.adrenalin.rs"], True, "pay"),
            "Arena Sport 1x2 RS": _ch("https://www.tvarenasport.com/", ["arena sport 1x2", "arena 1x2"], ["arena.sport.1x2.rs", "arena.1x2.rs"], True, "pay"),
            "Arena Fight RS": _ch("https://www.tvarenasport.com/", ["arena fight", "arena fight hd"], ["arena.fight.hd.(rs).rs", "arena.fight.rs"], True, "pay"),
        },
    },
    "Croazia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/croatia.xml.gz",
        "canali": {
            "HRT 1": _ch("https://hrti.hrt.hr/", ["hrt 1", "hrt1", "htv 1", "hrt 1 hd", "htv 1 hd"], ["hrt.1.hd.hr", "hrt.1.hr", "hrt1.hr", "htv1.hr"]),
            "HRT 2": _ch("https://hrti.hrt.hr/", ["hrt 2", "hrt2", "htv 2", "hrt 2 hd", "htv 2 hd"], ["hrt.2.hd.hr", "hrt.2.hr", "hrt2.hr", "htv2.hr", "hrt.2..hr"]),
            "SPTV": _ch("https://www.sptv.hr/", ["sptv", "sportska televizija"], ["sptv.hr", "sportska.televizija.hr"], True),
            **{f"Arena Sport {i} HR": _ch("https://www.tvarenasport.hr/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} hr"], [f"arena.sport.{i}.hd.hr", f"arena.sport.{i}.hr"], True, "pay") for i in range(1, 7)},
            "Arena Fight HR": _ch("https://www.tvarenasport.hr/", ["arena fight", "arena fight hd", "arena fight hr"], ["arena.fight.hd.hr", "arena.fight.hr"], True, "pay"),
        },
    },
    "Bosnia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BA1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/bosnia.xml.gz",
        "canali": {
            "BHT 1": _ch("https://www.bhrt.ba/", ["bht 1", "bht1", "bht 1 hd"], ["bht.1.hd.ba", "bht.1.ba", "bht1.ba"]),
            "FTV": _ch("https://www.federalna.ba/", ["ftv", "federalna tv", "federalna televizija"], ["ftv.ba"]),
            "RTRS": _ch("https://www.rtrs.tv/", ["rtrs", "rtrs tv", "ртрс"], ["rtrs.ba", "rtrs.tv.ba"]),
            **{f"Arena Premium {i} BA": _ch("https://www.tvarenasport.ba/", [f"arena premium {i}", f"arena premium {i} hd", f"arena sport premium {i}", f"arena {i} premium"], [f"arena.premium.{i}.hd.(bih).ba", f"arena.premium.{i}.(bih).ba", f"arena.premium.{i}.ba", f"arena.sport.premium.{i}.ba"], True, "pay") for i in range(1, 4)},
            **{f"Arena Sport {i} BA": _ch("https://www.tvarenasport.ba/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} ba", f"arena sport {i} bh", f"arena sport {i} bih"], [f"arena.sport.{i}.hd.(bih).ba", f"arena.sport.{i}.(bih).ba", f"arena.sport.{i}.ba", f"arena.sport.{i}.bih.ba"], True, "pay") for i in range(1, 7)},
        },
    },
    "Albania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AL1.xml.gz",
        "canali": {
            **{f"SuperSport {i}": _ch("https://www.digitalb.al/", [f"supersport {i}", f"supersport {i} hd", f"super sport {i}"], [f"supersport.{i}.al", f"supersport.{i}.hd.al"], True, "pay") for i in range(1, 8)},
            **{f"Tring Sport {i}": _ch("https://tring.al/", [f"tring sport {i}", f"tring sport {i} hd"], [f"tring.sport.{i}.hd.al", f"tring.sport.{i}.al"], True, "pay") for i in range(1, 8)},
            **{
                f"Art Sport {i}": _ch(
                    "https://artmotion.net/",
                    [f"art sport {i}", f"artsport {i}", f"art sport {i} hd", f"sport {i} ks", f"art sport {i} ks", f"artmotion sport {i}", f"art motion sport {i}"],
                    [f"art.sport.{i}.al", f"artsport.{i}.al", f"art.sport.{i}.ks", f"sport.{i}.ks"],
                    True,
                    "pay",
                )
                for i in range(1, 7)
            },
            "RTSH Sport": _ch("https://tvsh.rtsh.al/", ["rtsh sport", "rtsh sport hd"], ["rtsh.sport.al", "rtsh.sport.hd.al"], True),
        },
    },
    "Sudafrica": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ZA1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/southafrica.xml.gz",
        "canali": {
            "SABC Sport": _ch("https://www.sabcsport.com/", ["sabc sport", "sabc sport hd", "sabc sports"], sport_only=True),
            "SABC 1": _ch("https://www.sabcplus.com/", ["sabc 1", "sabc1", "sabc 1 hd"]),
            "SABC 2": _ch("https://www.sabcplus.com/", ["sabc 2", "sabc2", "sabc 2 hd"]),
            "SABC 3": _ch("https://www.sabcplus.com/", ["sabc 3", "sabc3", "sabc 3 hd", "s3"]),
            "e.tv": _ch("https://www.etv.co.za/", ["e.tv", "etv", "e.tv hd"]),
            "SportyTV": _ch("https://tvguide.etv.co.za/guide/SportyTV%20SA", ["sportytv", "sporty tv", "sportytv sa", "sporty tv sa", "sportytv hd"], sport_only=True),
        },
    },
    "Ghana": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_GH1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/ghana.xml.gz",
        "canali": {
            "GTV Sports+": _ch("https://www.gbcghanaonline.com/", ["gtv sports+", "gtv sports +", "gtv sports plus", "gtv sport+"], ["gtv.sports+.gh", "gtv.sports.plus.gh"], True),
            "GTV GH": _ch("https://www.gbcghanaonline.com/", ["gtv", "gtv ghana", "gbc gtv"], ["gtv.gh"]),
            "TV3 Ghana": _ch("https://3news.com/", ["tv3", "tv3 ghana"], ["tv3.gh"]),
            "Max TV GH": _ch("https://max.tv/", ["max tv", "max tv ghana"], ["max.tv.gh"]),
        },
    },
    "Senegal": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/senegal.xml.gz",
        "canali": {
            "RTS 1 SN": _ch("https://www.rts.sn/", ["rts 1", "rts1", "rts 1 senegal"], ["rts1.sn"]),
            "RTS 2 SN": _ch("https://www.rts.sn/", ["rts 2", "rts2", "rts 2 senegal"], ["rts2.sn"]),
        },
    },
    "Nigeria": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NG1.xml.gz",
        "canali": {
            "AfroSport TV": _ch("https://afrosport.tv/", ["afrosport", "afrosport tv", "afrosport hd"], sport_only=True),
            "SportyTV": _ch("https://www.sportytv.com/", ["sportytv", "sporty tv", "sportytv ng", "sportytv hd"], sport_only=True),
            "NTA Sports 24": _ch("https://nta.ng/", ["nta sports 24", "nta sports"], sport_only=True),
            "Channels TV": _ch("https://www.channelstv.com/", ["channels tv"]),
        },
    },
    "Kenya": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_KE1.xml.gz",
        "canali": {
            "KBC Channel 1": _ch("https://www.kbc.co.ke/", ["kbc", "kbc channel 1", "kbc1"]),
        },
    },
    "Emirati Arabi": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AE1.xml.gz",
        "canali": {
            "AD Sports 1": _ch("https://adsports.ae/", ["ad sports 1", "abu dhabi sports 1", "ad sports 1 hd"], sport_only=True),
            "AD Sports 2": _ch("https://adsports.ae/", ["ad sports 2", "abu dhabi sports 2", "ad sports 2 hd"], sport_only=True),
            "Dubai Sports 1": _ch("https://www.awaan.ae/", ["dubai sports 1", "dubai sports", "dubai sports hd"], sport_only=True),
            "Dubai Sports 2": _ch("https://www.awaan.ae/", ["dubai sports 2", "dubai sports 2 hd"], sport_only=True),
            "Dubai Sports 3": _ch("https://www.awaan.ae/", ["dubai sports 3", "dubai sports 3 hd"], sport_only=True),
            "Sharjah Sports": _ch("https://maraya.sba.net.ae/", ["sharjah sports", "sharjah sports hd"], sport_only=True),
        },
    },
    "Egitto": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EG1.xml.gz",
        "canali": {
            "ON Sport 1": _ch("https://www.youtube.com/@OnTimeSports", ["on sport", "on sport 1", "on time sports", "on time sports 1", "ontime sports 1"], sport_only=True),
            "ON Sport 2": _ch("https://www.youtube.com/@OnTimeSports", ["on sport 2", "on time sports 2", "ontime sports 2"], sport_only=True),
        },
    },
    "India": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IN1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/india.xml.gz",
        "canali": {
            "DD Sports": _ch("https://prasarbharati.gov.in/", ["dd sports", "dd sports hd"], sport_only=True),
        },
    },
}

# === dati_tv.py — PARTE 2 DI 3 ===

CANALI_BR_INFO = [
    (nome, f"https://www.youtube.com/@{handle}", pats)
    for nome, handle, pats in [
        ("CazéTV (YouTube)", "CazeTV", [r"\bcaz[ée]\s*tv\b", r"\bcaz[ée]\b"]),
        ("GE TV (YouTube)", "getv", [r"\bge\s*tv\b"]),
        ("Canal GOAT (YouTube)", "canalgoatbr", [r"\bcanal\s*goat\b"]),
        ("Xsports (YouTube)", "xsports.brasil", [r"\bx\s*sports\b", r"\bxsports\b", r"youtube\s+da\s+xsports", r"xsports\s*\(youtube\)"]),
        ("SportyNet (YouTube)", "SportyNetBrasil", [r"\bsportynet\b"]),
        ("Romário TV (YouTube)", "RomarioTVoficial", [r"\brom[áa]rio\s*tv\b", r"\btv\s*rom[áa]rio\b"]),
        ("Time Brasil (YouTube)", "TimeBrasil", [r"\btime\s*brasil\b"]),
        ("NBA Brasil (YouTube)", "nbabrasil", [r"\bnba\s*brasil\b"]),
        ("SBT Sports (YouTube)", "SBTSports", [r"\bsbt\s*sports\b", r"youtube.*\bsbt\b"]),
        ("CNN Esportes (YouTube)", "cnnesportes", [r"\bcnn\s*esportes?\b"]),
        ("Itatiaia Esporte (YouTube)", "itatiaiaesporte", [r"\bitatiaia\s*esportes?\b", r"youtube.*\bitatiaia\b"]),
        ("Desimpedidos (YouTube)", "desimpedidos", [r"\bdesimpedidos\b"]),
        ("TNT Sports (YouTube)", "TNTSportsBR", [r"tnt\s*sports.*youtube", r"youtube.*tnt\s*sports", r"\btnt\s*sports\s*brasil\b"]),
        ("ESPN Brasil (YouTube)", "espnbrasil", [r"espn.*youtube", r"youtube.*espn"]),
        ("Canal GOL Brasil (YouTube)", "canalgolbrasil", [r"canal\s*gol\s*br", r"golbrasil\s*youtube"]),
        ("Jovem Pan Esportes (YouTube)", "jovempanesportes", [r"\bjovem\s*pan\b.*youtube", r"youtube.*\bjovem\s*pan\b", r"\bjovem\s*pan\s*esportes\b"]),
        ("UOL Esporte (YouTube)", "UOLEsporte", [r"\buol\s*esporte\b", r"\buol\b.*youtube", r"youtube.*\buol\b"]),
        ("CONCACAF (YouTube)", "concacaf", [r"concacaf.*youtube", r"youtube.*concacaf"]),
    ]
]

CANALI_BR_ESCLUSI_REGEX = r"\b(?:metr[óo]poles|fpef|disney\s*\+|sportv|bandsports|band\s+sports|esporte\s+na\s+band|band(?:\s*tv)?|n\s*sports|premiere|onefootball|ppv|claro\s*sports)\b"

REMOVED_CHANNELS = {
    "RSI La 1", "SRF 1", "SRF zwei", "SRF info", "RTS 1", "RTS 2", "RTS Un", "RTS Deux",
    "Magenta Sport 6", "Magenta Sport 7", "Magenta Sport 8", "Magenta Sport 9",
    "Disney+ BR", "SporTV", "SporTV 2", "SporTV 3", "Prime Video BR",
    "ESPN BR", "ESPN 2 BR", "ESPN 3 BR", "ESPN 4 BR", "ESPN Brasil", "BandSports",
    "Band", "Esporte na Band (YouTube)", "N Sports", "N Sports (YouTube)", "Red Bull TV",
    "Premiere", "Premiere 2", "Premiere 3",
    "ESPN+", "ESPN MX", "ESPN 2 MX", "ESPN 3 MX", "ESPNU", "Peacock", "DAZN UK",
    "TSN", "Sportsnet", "Sportsnet One", "Sportsnet 360", "RDS", "RDS2", "RDS Info",
    "Unbeaten", "On Patrol: Live", "Sports Illustrated TV", "SI TV",
    "FOX", "Fox Cricket", "Fox Soccer Plus", "FOX Sports", "CHSN", "MSG", "MSG 2", "MSG Sportsnet", "Willow", "Willow Sports", "Altitude",
    "Monumental Sports Network", "Gulf Coast Sports and Entertainment Network", "SPACE",
    "NBA League Pass", "CNBC", "NBC", "NBC Sports NOW", "NBC Universo", "Universo", "Univision",
    "CBS", "CBS Sports HQ", "CBS Sports Network", "Paramount+ US", "Paramount+ BR", "Telemundo",
    "ABC", "TNT", "UniMás", "truTV", "USA Network", "Fast Sports", "ViX Premium", "TUDN",
    "Claro Sports", "Claro Sports 1", "Claro Sports 2", "Claro Sports (YouTube)", "A Bola TV",
    "Vôlei Brasil / CBV (YouTube)", "NBB (YouTube)", "CEV Volleyball (YouTube)", "LFCTV", "Gallop TV",
    "STVR :Šport", "TV 2 DK", "EHF TV", "Ayozat TV",
    "ČT sport Plus", "CT sport Plus",
    "Tennis+", "PFL MMA", "Team USA TV", "Azteca Deportes Network", "Canela.TV Deportes", "Estrella TV Deportes", "FUEL TV",
    "RYZ Sports Network", "HBCUGO SPORTS", "ACC Digital Network", "Big 12 Studios", "Speed Sport 1", "Racing America", "FloRacing 24/7",
    "Scripps Sports Network", "ONE Championship TV", "NFL Channel", "F1 Channel", "PGA TOUR", "UEFA Champions League", "MLB", "NBA", "NHL",
    "Sportklub PL", "SportsGrid", "Qello Concerts", "M+ Golf", "Canal 11",
    "Eurosport 1 PT", "Eurosport 2 PT", "Eurosport 1 FR", "Eurosport 2 FR", "Eurosport 1 ES", "Eurosport 2 ES", "Eurosport 1 PL", "Eurosport 2 PL",
    "Sport TV+", "Sky Sports+", "JOJ Sport", "JOJ Sport 1", "JOJ Sport 2", "JOJ Šport",
    "RTP Desporto 1", "RTP Desporto 2", "RTP Desporto 3", "RTP Desporto 4", "RTP Desporto 5",
    "BBC R5SX", "Inter TV", "BTV", "BTV1", "Sporting TV", "Porto Canal", "MUTV", "One Soccer", "TV4 Tennis", "NHL Centre Ice",
    "Match! Football 1", "Match! Football 2", "Match! Football 3", "Match! Premier", "Match! Arena", "Match! Game", "Match! Strana",
    "SPOTV", "SPOTV 2", "One Sports+", "One Sports", "RPTV", "TV5 PH", "PTV 4",
    "VTV1", "VTV2", "VTV3", "VTV5", "VTV Cần Thơ",
    "Outside", "Outside TV", "Outside+", "Canal 5 MX", "BWF TV (YouTube)",
    "RIK 1", "RIK 2", "Omega CY", "Sigma CY", "ANT1 CY", "Alpha CY",
    "MASL+",
}
REMOVED_CHANNELS_LOW = {c.lower() for c in REMOVED_CHANNELS}

HARD_BLOCKED_RE = re.compile(
    r"^(?:abc(?:\s+(?:east|west|hd|network|news|\d+))?|tnt(?:\s+(?:east|west|hd|drama))?|unim[áa]s|trutv|usa\s*network|espnu|espn\s*u|"
    r"cbs\s*sports?\s*(?:network|net|hq)|nfl\s*channel|f1\s*channel|pga\s*tour|uefa\s*champions\s*league|mlb(?:\s*channel)?|"
    r"nba(?:\s*fast)?(?:\s*channel)?|nhl(?:\s*channel)?|fox\s*sports?(?:\s*now)?|si\s*tv|tennis\+|pfl(?:\s+mma)?|team\s+usa\s+tv|"
    r"azteca\s+deportes\s+network|canela(?:\.tv)?\s*deportes?|estrella(?:\s*tv)?\s*deportes?|fuel\s*tv|ryz\b.*|hbcugo\b.*|"
    r"acc\s*(?:digital|network)\b.*|big\s*12\b.*|speed\s*sport\b.*|racing\s*america\b.*|floracing\b.*|scripps\s*sports?\b.*|"
    r"one\s+championship\s+tv|vix\s+premium|fast\s*sports?|outside(?:\s*(?:tv|\+))?|canal\s*5\s*mx|masl\+?|"
    r"rsi\s*la\s*1(?:\s*hd)?|srf\s*(?:1|2|zwei|info)(?:\s*hd)?|rts\s*(?:un|deux)(?:\s*hd)?|"
    r"band(?:\s*tv|\s*sp)?|rptv|tv5\s*ph|ptv\s*4)$|"
    r"\b(?:a\s*bola\s*tv|univision|tudn|stvr\s*:?[šs]port|tv\s*2\s*dk|ehf\s*\.?\s*tv|ayozat\w*|claro\s*sports?|v[ôo]lei\s*brasil|"
    r"cev\s*volleyball\s*\(youtube\)|bwf\s*tv|bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfctv|gallop\s*tv|"
    r"btv\d*|sporting\s*tv|porto\s*canal|one\s*soccer|fox\s*(?:cricket|soccer)|monumental\s*sports|gulf\s*coast|space\b|game\s*\d+|"
    r"nhl\s*cent(?:re|er)\s*ice|rds\d*|msg\w*|chsn|willow\w*|altitude|nba\s*league\s*pass|espn\s*(?:mx|\+)|espn\s*brasil(?!\s*\(youtube\))|"
    r"espn\s*u\b|espnu|nbc\w*|cnbc|universo|peacock|joj\s*[sš]port|cosmote|magenta\s*sports?\s*[6-9]|novasports?|nova\s*sport|sportklub|sportsgrid|qello|"
    r"telemundo(?!\s+deportes\s+ahora)|unbeaten|on\s*patrol|sports\s+illustrated|paramount|diema\s*sport|max\s*sport|ring\.bg|"
    r"cytavision|cablenet|primetel|rik\s*[12]|tsn\d*|sportsnet|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|m\+\s*golf|movistar\s+golf|"
    r"match!\s*(?:football|premier|arena|game|strana)|матч!\s*(?:футбол|премьер|арена|игра|страна)|spotv\w*|one\s*sports\+?|"
    r"esporte\s+na\s+band|n\s*sports|red\s*bull\s*tv|[čc]t\s*sport\s*plus|vtv\s*(?:[12356]|c[aầ]n\s*th[oơ]))\b",
    re.I,
)

AUTO_EXCLUDE_CHANNEL_RE = (
    r"\b(?:a\s*bola\s*tv|univision|tudn|stvr\s*:?[šs]port|tv\s*2\s*dk|ehf\s*\.?\s*tv|ayozat\w*|claro\s*sports?|sportklub|sportsgrid|qello|draftkings|m\+\s*golf|movistar\s+golf|canal\s*11|"
    r"rsi\s*la\s*1|srf\s*(?:1|2|zwei|info)|rts\s*(?:un|deux)|masl\+?|"
    r"outside(?:\s*(?:tv|\+))?|bwf\s*tv|canal\s*5\s*mx|band(?:\s*tv|\s*sp)?|esporte\s+na\s+band|n\s*sports|red\s*bull\s*tv|[čc]t\s*sport\s*plus|"
    r"sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|rtp\s*desporto(?!\s*\(youtube\))|sportv|bandsports|band\s*sports|premiere|cev\s*volleyball|"
    r"espn(?:\s*\+|\s*mx|\s*brasil(?!\s*\(youtube\))|\s*u)?\d*|fox\s*(?:cricket|soccer|league|footy|sports?)|"
    r"msg\w*|chsn|chicago\s*sports\s*network|gulf\s*coast|monumental|willow\w*|altitude|nba\s*league\s*pass|nba\s*lp|"
    r"nhl\s*cent(?:re|er)\s*ice|mlb\s*extra|game\s*\d+|nbc\w*|cnbc|universo|telemundo(?!\s+deportes\s+ahora)|joj\s*[sš]port|"
    r"cosmote|magenta\s*sports?\s*[6-9]|novasports?|nova\s*sport|peacock|tsn\d*|sportsnet|rds\d*|unbeaten|on\s*patrol|sports\s+illustrated|paramount|one\s*soccer|"
    r"bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfctv|lfc\s*tv|gallop\s*tv|arsenal\s*tv|real\s+madrid\s+tv|chelsea|bar[çc]a\s*tv|man\s*city|inter\s*24|"
    r"diema\s*sport|max\s*sport|ring\.bg|cytavision|cablenet|primetel|rik\s*[12]|tv4\s*(?:tennis|hockey|fotboll|motor)|c\s*more|v\s*sport|viaplay|"
    r"match!\s*(?:football|premier|arena|game|strana)|матч!\s*(?:футбол|премьер|арена|игра|страна)|spotv\w*|one\s*sports\+?|"
    r"rptv|tv5\s*ph|ptv\s*4|vtv\s*(?:[12356]|c[aầ]n\s*th[oơ])|"
    r"poker|wpt|tna|wwe|impact|billiard|cornhole|fishing|hunting|fubo(?!\s*sports?\s*network)|nascar|pbr|rodeo|golfpass|pickleball|"
    r"news|weather|fox\s+soul|the\s+ultimate\s+fighter|\btuf\b|space\b|ctv\s+two|wcvb|komo|cftk|cjdc|cfpl|mctv|"
    r"concert|music|mtv|vh1|comedy|cartoon|nickelodeon|disney\s+(?:channel|junior|xd)|teleshop|qvc|"
    r"cnn|bbc\s+news|sky\s+news|euronews|france\s*24|al\s*jazeera|bloomberg|cgtn|cctv|adult|xxx)\b"
)

PAY_NETWORK_RE = (
    r"\b(?:sky\s*sp\w*(?!\s*open)|dazn\d*|espn\w*|eurosport\w*|bein(?!\s*sports?\s*xtra)|tnt\s*sports?|premier\s*sports?|"
    r"arena\s*(?:sport|premium|fight|tenis|adrenalin)|supersport\w*|tring\s*sport|art\s*sport|art\s*motion|artmotion|magentasport|magenta\s*sport|"
    r"como\s*tv|comotv|lba\s*tv|lbatv|"
    r"canal\+|movistar|m\+\s*\w+|sport\s*tv|eleven\s*sports?|polsat\s*sport|fox\s*(?:sports?\d*|cricket|soccer|deportes|league|footy)|"
    r"fs[12]|nfl\s*network|nba\s*tv|nhl\s*network|mlb\s*network|tennis\s*channel(?!\s*2)|golf\s*channel|"
    r"nesn|yes\s*network|masn|marquee|bally|fanduel\s*sports|monumental\s*sports|spectrum|optus|stan\s*sport|kayo|foxtel|"
    r"o2\s*tv|oneplay|magenta|dyn\b|s\s*sport|ziggo|viaplay|v\s*sport|tyc\s*sports|directv|dsports|win\s*sports|afizzionados|tudn|"
    r"futv|td\+|td\s*m[áa]s|deportes\s*tvc|"
    r"btv\d*|sporting\s*tv|porto\s*canal|sportdigital\w*|motowizja|fightklub|cosmote|novasports?|nova\s*sport|joj\s*[sš]port|"
    r"mutv|inter\s*tv|one\s*soccer|rds\d*|tsn\d*|sportsnet|diema\s*sport|max\s*sport|cytavision|cablenet|primetel|ssc\s*sport|osn|space|vix\s+premium|"
    r"match!\s*(?:football|premier|arena|game|strana)|spotv\w*|one\s*sports\+|mio\s*stadium|astro\s*(?:super)?sport|the\s*rugby\s*channel)\b"
)

CROSS_BORDER_DOMESTIC_RE = {
    "Germania": r"^(?:rtl(?!\s*(?:t[ée]l[ée]|zwee|club|tvi))|nitro|sat\.?1|prosieben|das\s*erste|zdf|sport1|df1|magentasport\s*de|dyn)\b",
    "Inghilterra": r"^(?:bbc\s*(?:one|two|three|four|scotland|alba)|itv\s*[1-4]?|channel\s*4|channel\s*5(?!\s*(?:sg|mx))|s4c)\b",
    "Francia": r"^(?:tf1|france\s*[2-5]|france\.tv|m6|w9|l'[ée]quipe)\b",
    "Italia": r"^(?:rai\s*(?:1|2|3|sport|play)|canale\s*5|italia\s*1|20\s*mediaset|tv8(?!,5|\.5|\s*tr)|cielo|nove|dmax|supertennis|sportitalia|sportface|como\s*tv|lba\s*tv|pallamanotv|vivo\s*azzurro|flima)\b",
    "Spagna": r"^(?:la\s*[12]|teledeporte|rtve|cuatro|telecinco|antena\s*3|lasexta|gol\s*play)\b",
    "Portogallo": r"^(?:rtp\s*[1-3]|sic|tvi|cmtv)\b",
}


def is_channel_blocked(ch_name, paese=""):
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", ch_name or "").strip()
    clean = re.sub(r"^(?:IT|DE|FR|ES|UK|DK|FI|NL|NO|PL|SE|CH):\s*", "", clean, flags=re.I).strip()
    p_low = (paese or "").strip().lower()
    if not clean or p_low in ("armenia", "cipro", "filippine", "vietnam") or "filippine" in p_low or "vietnam" in p_low:
        return True
    low = clean.lower()
    if low in REMOVED_CHANNELS_LOW or re.search(r"\bmagenta\s*sports?\s*[6-9]\b", low):
        return True
    if p_low == "svizzera" and re.match(r"^(?:rsi\s*la\s*1|srf\b|rts\b)", low):
        return True
    if "outside" in low or "bwf" in low or "red bull tv" in low:
        return True
    if p_low == "messico" and re.search(r"\bcanal\s*5\b", low):
        return True
    if "eurosport" in low and paese not in ("Italia", "Germania"):
        return True
    if low in ("tv6", "tv6 se") and paese not in ("Svezia", "Lituania", "Lettonia"):
        return True
    if low == "match tv" and paese != "Russia":
        return True
    if HARD_BLOCKED_RE.search(low):
        return True
    if any(home != paese and re.search(pat, low) for home, pat in CROSS_BORDER_DOMESTIC_RE.items()):
        return True
    return False


def infer_auto_channel_meta(nome_canale, paese, cats_text=""):
    low = (nome_canale or "").lower()
    is_sport_ch = bool(re.search(
        r"\b(?:sport\w*|esport\w*|deport\w*|spor|futbol|f[úu]tbol|calcio|gol|yahoo\s*sports|fanduel\s*tv|fifa\+|eurovision|"
        r"fubo\s*sports?\s*network|tennis\s*channel\s*2|roku\s*sports?|rugbypass|telemundo\s*deportes\s*ahora|destination\s*calcio|fencing\s*tv|olympics|persiana\s*sports?|"
        r"lba\s*tv|como\s*tv|pallamanotv|vivo\s*azzurro|flima|dfb\s*play|dyn|fis\s*tv|ibsf|livemode|artmotion|art\s*motion|"
        r"svt|nrk|dr\d|drtv|yle|rt[ée]|tg4|npo|sbs|nitv|7mate|7two|9gem|10\s*drama|tvnz|three|sky\s*open|whakaata|cbc|chilevisi[óo]n|caracol|rcn|azteca|telefe|tv\s*p[úu]blica|"
        r"ert|ερτ|magenta\s*sport|m4\s*sport|[čc]t\s*sport(?!\s*plus)|rtsh|trt\s*1|trt\s*spor|ht\s*spor|a\s*spor|tv8,5|teledeporte|rtve|supertennis|sportitalia|pluto|bnt|sabc|sportytv|afrosport|we\s*sport|"
        r"ad\s*sports|dubai\s*sports|on\s*time\s*sports|on\s*sport|dd\s*sports|tvm|la\s*une|tipik|vtm\s*2?|club\s*rtl|tvr|pro\s*tv|hrt|rts|bht|lrt|ltv|etv|slovenija|kanal\s*a|r[úu]v|suspilne|megogo|kan\s*11|moldova|"
        r"qazsport|idman|tvri|sukan\s*rtm|pptv|gtv\s*sports|tubi|match\s*tv|abema|fin\s*tv|sportface|the\s*rugby\s*channel|fil\s*luge|tcs\s*go|a\s*m[áa]s\s*guate)\b",
        low,
    )) or ("sports" in (cats_text or "").lower())
    is_pay = bool(re.search(PAY_NETWORK_RE, low))
    if "eurosport" in low and paese not in ("Italia", "Germania"):
        is_pay = True
    tipo = "pay" if is_pay else "free"
    link_map = (
        (r"\blba\s*tv\b", "https://www.lbatv.com/"),
        (r"\bcomo\s*tv\b", "https://tv.comofootball.com/"),
        (r"\bpallamano\s*tv\b", "https://www.federhandball.it/pallamanotv.html"),
        (r"\bvivo\s*azzurro\b", "https://www.vivoazzurrotv.it/"),
        (r"\bflima\b", "https://flima.tv/"),
        (r"\bdyn\b", "https://www.dyn.sport/"),
        (r"\bdfb\s*play\b", "https://www.dfbplay.tv/"),
        (r"\bsportdigital", "https://www.sportdigital.de/"),
        (r"\bfis\s*tv\b|\bski\s*&\s*snowboard", "https://www.youtube.com/@skiandsnowboardworldcup"),
        (r"\bibsf\b", "https://www.youtube.com/@IBSFsliding"),
        (r"\byahoo\b", "https://www.yahoosports.tv/"),
        (r"\bfanduel\s*tv\b", "https://www.fanduel.com/watch"),
        (r"\bgolazo\b", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        (r"\bbein\s+sports\s+xtra\b", "https://www.beinsports.com/en-us/bein-sports-xtra"),
        (r"\bfifa\+", "https://www.plus.fifa.com/"),
        (r"\bfox\s*deportes\b", "https://www.foxdeportes.com/"),
        (r"\bespn\s*deportes\b", "https://www.espn.com/watch/"),
        (r"\bmagentasport\b", "https://www.magentasport.de/"),
        (r"\bmagenta\s*sport\b", "https://www.magentatv.gr/"),
        (r"\barena\s*(?:sport|premium|tenis|adrenalin|fight)\b", "https://www.tvarenasport.com/"),
        (r"\bart\s*sport|\bart\s*motion|\bartmotion", "https://artmotion.net/"),
        (r"\babema\b", "https://abema.tv/"),
        (r"\bcbc\s*sports\b", "https://www.cbc.ca/sports/streaming-schedule"),
        (r"\bfin\s*tv\b", "https://www.federnuoto.it/"),
        (r"\bsportface\b", "https://www.sportface.it/"),
        (r"\bthe\s*rugby\s*channel\b", "https://www.therugbychannel.it/"),
        (r"\bfil\s*luge\b", "https://www.youtube.com/@FILuge"),
        (r"\beurovision\b", "https://eurovisionsport.com/"),
        (r"\bolympics\b", "https://www.olympics.com/it/"),
        (r"\bfubo\s*sports?\s*network\b", "https://www.fubosportsnetwork.com/"),
        (r"\btennis\s*channel\s*2\b", "https://www.tennischannel.com/"),
        (r"\broku\s*sports\b", "https://therokuchannel.roku.com/"),
        (r"\brugbypass\b", "https://rugbypass.tv/"),
        (r"\bdestination\s*calcio\b", "https://tv.destinationcalcio.com/"),
        (r"\bfencing\s*tv\b", "https://fencingtv.com/"),
        (r"\bxsports\b", "https://www.xsports.com.br/"),
        (r"\blivemode\b", "https://www.youtube.com/@LiveModeTV_PT"),
        (r"\bpersiana\s*sports?\b", "https://www.google.com/search?q=Persiana+Sports+live"),
        (r"\bafrosport\b", "https://afrosport.tv/"),
        (r"\bsportytv\b", "https://tvguide.etv.co.za/guide/SportyTV%20SA"),
        (r"\bsabc\b", "https://www.sabcsport.com/"),
        (r"\bon\s*(?:time\s*)?sports?\b", "https://www.youtube.com/@OnTimeSports"),
        (r"\btcs\s*go\b|\bcanal\s*[246]\s*sv\b", "https://www.tcsgo.com/"),
        (r"\bazteca\s*guate|\ba\s*m[áa]s\s*guate\b", "https://tvaztecaguate.com/"),
        (r"\bgtv\s*sports", "https://www.gbcghanaonline.com/"),
        (r"\bqazsport\b", "https://qazsporttv.kz/ru/live"),
        (r"\bidman\b", "https://idmantv.az/"),
        (r"\btvri\b", "https://klik.tvri.go.id/"),
        (r"\bsukan\s*rtm\b", "https://rtmklik.rtm.gov.my/"),
        (r"\bpptv\b", "https://www.pptvhd36.com/live"),
        (r"\bhoy", "https://hoy.tv/live?channel=77"),
        (r"\btubi\b", "https://tubitv.com/live"),
        (r"\bmatch\s*tv\b", "https://matchtv.ru/on-air"),
        (r"\bwe\s*sport\b", "https://wesport.md/"),
        (r"\bmoldova\b", "https://moldova1.md/"),
        (r"\bkan\s*11\b", "https://www.kan.org.il/live/"),
        (r"\bht\s*spor\b", "https://www.htspor.com/yayin-akisi"),
        (r"\ba\s*spor\b", "https://www.aspor.com.tr/webtv/canli-yayin"),
        (r"\btrt\s*1\b", "https://www.trtizle.com/canli/tv/trt-1"),
        (r"\btv8,5\b", "https://www.tv8bucuk.com/"),
        (r"\bthreenow\b|\bthree\b", "https://www.threenow.co.nz/live-tv-guide"),
        (r"\bsky\s*open\b", "https://www.skyopen.co.nz/"),
        (r"\bvtm", "https://vtm.be/vtmgo/live-kijken"),
        (r"\bclub\s*rtl\b|\brtl\s*tvi\b", "https://www.rtlplay.be/"),
        (r"\btelemundo\s*deportes\s*ahora\b", "https://www.telemundo.com/deportes"),
        (r"\bpluto\b", "https://pluto.tv/"),
        (r"\bplex\b", "https://watch.plex.tv/live-tv"),
        (r"\broku\b", "https://therokuchannel.roku.com/"),
        (r"\brakuten\b", "https://www.rakuten.tv/"),
        (r"\bsamsung\b", "https://www.samsung.com/us/televisions-home-theater/tvs/tvplus/"),
        (r"\bert(?:\s*[123]|\s*sports?|\s*flix)?\b|\bερτ", "https://www.ertflix.gr/"),
        (r"\baction\s*24\b", "https://www.action24.gr/live-tv/"),
        (r"\bm4\b", "https://mediaklikk.hu/m4-sport/"),
        (r"\b[čc]t\s*sport\b|\b[čc]t2\b", "https://sport.ceskatelevize.cz/"),
        (r"\bsvt", "https://www.svtplay.se/"),
        (r"\btv6\b", "https://www.tv6.se/"),
        (r"\bnrk", "https://tv.nrk.no/"),
        (r"\btv\s*2\s*direkte\b", "https://play.tv2.no/"),
        (r"\bdr\s*[12]\b|\bdrtv\b", "https://www.dr.dk/drtv"),
        (r"\byle\b", "https://areena.yle.fi/"),
        (r"\brt[ée]", "https://www.rte.ie/player/"),
        (r"\btg4\b", "https://www.tg4.ie/en/player/watch-live/"),
        (r"\bnpo\b", "https://npo.nl/start/"),
        (r"\bla\s*une\b|\btipik\b", "https://auvio.rtbf.be/"),
        (r"\btvr\b", "https://www.tvrplus.ro/"),
        (r"\bhrt\b", "https://hrti.hrt.hr/"),
        (r"\brts\s*[123]\b", "https://rtsplaneta.rs/"),
        (r"\bbht\b", "https://www.bhrt.ba/"),
        (r"\blrt\b", "https://www.lrt.lt/mediateka"),
        (r"\bltv\b", "https://ltv.lsm.lv/"),
        (r"\bslovenija\b", "https://www.rtvslo.si/tv/"),
        (r"\betv", "https://etv.err.ee/"),
        (r"\br[úu]v\b", "https://www.ruv.is/sjonvarp"),
        (r"\b(?:channel\s*7|7mate|7two|7plus)\b", "https://7plus.com.au/live-tv"),
        (r"\b(?:channel\s*9|9gem|9now)\b", "https://www.9now.com.au/live-tv"),
        (r"\b(?:sbs|nitv)\b", "https://www.sbs.com.au/ondemand/live"),
        (r"\btvnz\b", "https://www.tvnz.co.nz/livetv"),
        (r"\bcbc\b", "https://gem.cbc.ca/live"),
        (r"\bazteca\b", "https://www.tvazteca.com/aztecadeportes"),
        (r"\btelefe\b", "https://mitelefe.com/vivo/"),
        (r"\btv\s*p[úu]blica\b", "https://www.tvpublica.com.ar/vivo/"),
        (r"\bchilevisi[óo]n\b", "https://www.chilevision.cl/senal-online"),
        (r"\bcaracol\b", "https://www.caracoltv.com/senal-vivo"),
        (r"\brcn\b", "https://www.canalrcn.com/senal-en-vivo"),
        (r"\b(?:teledeporte|rtve)\b", "https://www.rtve.es/play/videos/directos/"),
        (r"\bbnt\b", "https://tv.bnt.bg/"),
        (r"\b(?:ad\s*sports|abu\s*dhabi\s*sports)\b", "https://adsports.ae/"),
        (r"\bdubai\s*sports\b", "https://www.awaan.ae/"),
        (r"\btvm\b", "https://tvmi.mt/"),
    )
    link = next((u for pat, u in link_map if re.search(pat, low)), f"https://www.google.com/search?q={quote_plus(nome_canale + ' live streaming')}")
    return is_sport_ch, tipo, link


MASL_EXCL_REGEX = r"\b(?:masl\+?|major\s+arena\s+soccer|arena\s+soccer|empire\s+strykers|san\s+diego\s+sockers|milwaukee\s+wave|baltimore\s+blast|chihuahua\s+savage|kansas\s+city\s+comets|st\.?\s*louis\s+ambush|tacoma\s+stars|dallas\s+sidekicks|texas\s+outlaws|utica\s+city|harrisburg\s+heat)\b"

BANNED_EVENT_RE = re.compile(
    r"\b(?:hyrox|badminton|bwf|triathlon|ironman|t100|liga\s+betclic|ta[çc]a\s+das\s+favelas|taca\s+das\s+favelas|super\s+league\s+basketball|maratona|marathon|"
    r"vela|sailing|sailgp|america'?s?\s*cup|regat[ae]|regatta|segeln|voile|velerismo|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|"
    r"riunione\s+internazionale|ekaterinburg|"
    r"masl\+?|major\s+arena\s+soccer|arena\s+soccer|empire\s+strykers|san\s+diego\s+sockers|milwaukee\s+wave|baltimore\s+blast|chihuahua\s+savage|kansas\s+city\s+comets|st\.?\s*louis\s+ambush|tacoma\s+stars|dallas\s+sidekicks|texas\s+outlaws|utica\s+city|harrisburg\s+heat|"
    r"chevalier\s+au\s+prince|prince[-\s]+chevalier|migali|l'épée\s+ou\s+la\s+plume|"
    r"bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers|manchester\s+basketball|"
    r"daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar|balingen|erlangen|ostrowia|"
    r"nedbank\s+golf\s+challenge|hero\s+world\s+challenge|golf\s+challenge|afrasia\s+bank|millennium\s+open|mauritius\s+open|"
    r"cricket\s+reload|tnt\s+sports\s+reload|the\s+ultimate\s+fighter|wbbl\s*hlts|radiocronaca|pre\s*-\s*game|football\s*-\s*b[üu]hne|"
    r"im\s+west|hinnehmen|gelingt\s+zuhause|wiedergutmachung|remis\s*[-–—]|vorbericht\w*|nachbericht\w*|kader|alle\s+infos|so\s+l[äa]uft|"
    r"agenda\s+setters|unfiltered:|multichampions|rob\s*&\s*romesh|zin\s+in\s+zappelin|kinderen\s+avontuur|entertainment\s+factual|"
    r"evropi\s*-\s*uefa\s+ligi|estudio\s+estadio|tablero\s+deportivo|gala\s+de\s+la\s+uni[óo]n\s+ciclista|liga\s*f\s*moeve|deportivo\s+abanca|"
    r"members[\s-]*only|claro\s*sports|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily|football\s+goes\s+retro|"
    r"30\s+years\s+of|date\s+with\s+destiny|higlights|outre\s*-\s*atlantique|ange\s*-\s*yoan|futebol\s+de\s+base|calcio\s+de\s+base|"
    r"sport\s+review|pro\s+football|pro\s+hockey|"
    r"a-?league(?:\s+(?:men|women))?|australian\s+a-?league|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix|macarthur|central\s+coast|western\s+sydney|newcastle\s+jets|"
    r"delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra)\b",
    re.I,
)

PAROLE_DA_ESCLUDERE = [
    "riunione internazionale", "empire strykers", "major arena soccer", "chevalier au prince", "prince-chevalier", "prince chevalier", "migali",
    "program sportiv", "aspettando la serie a", "fussball talk", "fußball talk", "fussball-talk", "sport talk", "canal rugby club", "jour de rugby", "les meilleurs moments", "sailgp",
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal", "meteo", "previsioni", "teleshopping", "quizshow", "reality", "blab",
    "bienvenue chez les", "admiral quiz", "gimnastica de dimineata", "stirile digi sport", "știrile digi sport", "digi gol", "digi show", "digi sport special",
    "fotbal club", "futbol club", "fotbal european", "avancronica", "liga digi sport", "superliga show", "fotbal show", "inside serie a", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the big interview", "the ultimate fighter", "the agenda setters", "agenda setters", "unfiltered:",
    "gündem spor", "gundem spor", "gündem futbol", "gundem futbol", "aktüel futbol", "aktuel futbol", "ilk baskı", "ilk baski", "dünyadan spor",
    "set sayısı", "hedef süper lig", "avrupa'dan futbol", "maç özel", "maç sonu", "rico momento", "nova era", "tragedia heysel", "heysel", "docufilm",
    "welt zu gast", "die tuning profis", "lewis moody", "our future football", "playing for our future", "shriners children", "mini-golf", "minigolf",
    "nedbank golf challenge", "hero world challenge", "golf challenge", "afrasia bank", "millennium open", "mauritius open",
    "tnt sports reload", "tnt sports cricket reload", "cricket reload", "taça das favelas", "taca das favelas", "liga betclic", "super league basketball",
    "doc. sport", "doc sport", "sport doc", "alle spiele, alle punkte", "desporto - rtp antena", "rtp antena 1", "najava programa", "sport bez granica",
    "arena specijal", "zviždaljka", "mi živimo za nogomet", "zona zdravog sporta", "kilencnyilasok", "konkurrenz durch", "die konkurrenz",
    "further coverage", "coverage from the", "sierra canyon", "archbishop stepinac", "spire academy", "hoop hall", "comedyserie", "dauerwerbesendung", "storage wars",
    "azərbaycan kinosu", "bədii film", "cizgi serial", "новости", "o meu clube", "transmissão do programa", "titulares - informação", "wbbl hlts",
    "radiocronaca", "pre-game", "pre - game", "football - bühne", "the big break", "tea break", "multichampions", "multiliga",
    "rob & romesh", "zin in zappelin", "ondersteboven", "kinderen avontuur", "entertainment factual", "evropi - uefa ligi",
    "estudio estadio", "tablero deportivo", "liga f moeve", "deportivo abanca", "sportyshow", "sporty football daily", "beat the clock", "sportynews",
    "football goes retro", "members only", "members-only", "claro sports", "30 years of", "date with destiny", "higlights", "outre-atlantique", "outre - atlantique",
    "ange-yoan", "ange - yoan", "futebol de base", "calcio de base", "sport review",
    "gelingt zuhause", "wiedergutmachung", "hinnehmen", "badminton", "triathlon",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|nachbericht\w*|analyse\w*|losowanie|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|"
    r"ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava|punkte|reload|hlts|higlights|antevis[ãa]o|informa[çc][ãa]o|magazyn|radiocronaca|wrap|premios|programa)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:film|movie|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|"
    r"feuilleton|t[ée]l[ée]film|dessin\s*anim[ée]?|com[ée]die|aventure|drame|jeunesse|enfants|animation|carton[ei]|bambini|ragazzi|kinder\w*|jeugd\w*|avontuur|factual|entertainment|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|doc\.?\s*sport|sport\s+doc|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|"
    r"comedy|commedia|show|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|premios|programa|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|magazyn\w*|"
    r"music\s*&\s*radio|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\(\s*l\s*\)|\(\s*[\u0396\u03b6]\s*\)|"
    r"\b(?:diretta|live|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|v\s+živo|prenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|na\s+żywo|ζωνταν[άα]|пряко|на\s+живо|во\s+живо|"
    r"пряма\s+трансляція|прямий\s+ефір|наживо|прямой\s+эфир|"
    r"otseülekanne|otse|tiesiogiai|tiesiogin[ėe]\s+transliacija|tiešraid[ēe]|bein\s+útsending|\u05e9\u05d9\u05d3\u05d5\u05e8\s+\u05d7\u05d9|\u05d1\u05e9\u05d9\u05d3\u05d5\u05e8\s+\u05d7\u05d9|"
    r"siaran\s+langsung|langsung|tường\s+thuật\s+trực\s+tiếp|trực\s+tiếp|ถ่ายทอดสด|생중계)\b"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|\(\s*[\u0395\u03b5]\s*\)|(?:[-–—:|]\s*vt\b|\(\s*vt\s*\)|\bvt\s*[-–—:])|"
    r"\b(?:replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"action\s+from|reload|reluare|înregistrat|înregistrare|rezumat\w*|compacto|resumo|herhaling|samenvatting|tekrar[ıi]?|[öo]zet\w*|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"repr[íi]za|z[áa]znam|sest[řr]ih|zostrih|posnetek|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|repriza|snimak|pregled\s+kola|rishikim|p[ëe]rs[ëe]ritje|perseritje|p[ëe]rmbledhje|"
    r"powt[óo]rka|skr[óo]t|retransmisja|"
    r"реприза|снимак|повтор\w*|запис\w*|обзор|итоги|t[əe]krar|icmal|partita\s+storica|partite\s+storiche|match\s+storico|classic\s+match|archivio|amarcord|vintage|rewind|throwback|retro|memory\s*-\s*rai|memorial|kordus|siaran\s+ulang\w*)\b"
)

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b", r"\bta[çc]a\s+das\s+favelas\b", r"\bliga\s+betclic\b", r"\bsuper\s+league\s+basketball\b",
    r"\b(?:badminton|bwf|triathlon|ironman|t100)\b",
    r"\b(?:vela|sailing|sailgp|america'?s?\s*cup|regat[ae]|regatta|segeln|voile|velerismo)\b",
    MASL_EXCL_REGEX,
    r"\b(?:a-?league(?:\s+(?:men|women))?|australian\s+a-?league|campeonato\s+australian[oa]|campionato\s+australian[oa]|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix|macarthur|central\s+coast|western\s+sydney|newcastle\s+jets)\b",
    r"\b(?:lusitanos|delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra|rugby\s+portugal|campionato\s+portoghese\s+(?:di\s+)?rugby|cdul|direito|belenenses\s+rugby|cascais\s+rugby|t[ée]cnico\s+rugby|agronomia\s+rugby)\b",
    r"\b(?:bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers|manchester\s+basketball)\b",
    r"\b(?:daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar|balingen|erlangen|ostrowia|budakal[áa]sz|balatonf[üu]red|tatab[áa]nya)\b",
    r"\bufc\s*(?:[1-9]\d?|1\d\d|2\d\d|3[01]\d)\b", r"\b(?:maratona|marathon|half\s*marathon|mezza\s+maratona)\b",
    r"\b(?:college\s+basket\w*|men'?s\s+college\s+basket\w*|women'?s\s+college\s+basket\w*|ncaa\s+basket\w*|ncaab|ncaaw|march\s+madness|sec/acc|big\s*10|big\s*ten|big\s*12|big\s*east|3x3)\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|archbishop\s*stepinac|spire\s*academy|montverde\s*academy|oak\s*hill\s*academy|hoop\s*hall|eybl|ot7)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links|new\s+york\s+golf)\b",
    r"\b(?:j-?league|j[123]\s+league|we\s+league|campeonato\s+japon[êe]s|liga\s+japonesa|b\.?\s*league|sanfrecce|vissel\s+kobe|urawa\s+reds|kashima\s+antlers|yokohama\s+f|kawasaki\s+frontale|machida\s+zelvia|gamba\s+osaka|cerezo\s+osaka|nagoya\s+grampus|fc\s+tokyo)\b",
    r"\b(?:afl|aussie\s+rules|australian\s+rules|nrl|rugby\s+league|netball|gaa|gaelic\s+football|hurling|camogie|bandy|floorball|florbal|innebandy|salibandy|sepak\s+takraw|pencak\s+silat)\b",
    r"\bcurling\b|керлинг|кёрлинг",
    r"\b(?:equitazione|ippica|horse racing|h[íi]pica|equestrian|pferdesport|pferderennen|reitsport|springreiten|dressur|galopp|gallop|binicilik|show jumping|salto ostacoli|lovagl[áa]s|dostihy|hipodrom|at[çc][ıi]l[ıi]q|c[ıi]d[ıi]r|конный\s+спорт|скачки)\b",
    r"\bp[áa]del\b", r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs|șah|sakk|šachy|шахмат\w*|σκάκι)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl|tsurigasaki|s\.one|s\.two)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b|\bsls\s+skate\b|скейтборд",
    r"\bkings?\s*(?:league|cup|world)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football|пляжный\s+футбол)\b",
    r"\b(?:tennistavolo|table\s+tennis|t[êe]nis\s+de\s+mesa|ping\s+pong|\bwtt\b)\b|настольный\s+теннис",
    r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala|cbfs|\blnf\b|mini-?fotbal|hallenfu[ßs]{1,2}ball|kleinfeld|indoor\s+soccer|soccer\s+six)\b|мини-?футбол",
    r"\b(?:formula\s*2|\bf2\b|fia\s+f2)\b", r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato|skaterhockey|rollhockey)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+(?:europeia|do\s+mundo)\s+feminin[ao]\b|\bwomen'?s?\s+(?:europa\s+cup|world\s+cup)\b", r"\bnations\s+championship\b",
    r"\bsuperliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei|1x?bet|banco\s+do\s+brasil)\b|\bcopa\s+brasil\s+(?:de\s+)?v[ôo]lei\b",
    r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|t[üu]rkiye\s+kupas[ıi]\s+basketbol|sultanlar\s+ligi|efeler\s+ligi)\b",
    r"\b(?:boxe|boxing|boxeo|boxen|pugilato|bare\s*knuckle|bkfc|matchroom|queensberry|boks|öklözés|πυγμαχία)\b|бокс\w*",
    r"\b(?:karate|judo|taekwondo|wrestling|grappling|muay\s*thai|kickboxing|rws|kok\s*fight|küreş|güreş|güləş|πάλη)\b|борьб\w*|дзюдо|таеквондо|карате",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge|sportkegeln)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|copa\s+s[ãa]o\s+paulo|ta[çc]a\s+bh|aspirantes|(?:uefa\s+)?youth\s*league|juniores|berretti|"
    r"junior|junioren|juniorky|juniorzy|"
    r"serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|serie\s*a3|lega\s+pro|serie\s*c\d?|serie\s*c\s*now|coppa\s+italia\s+serie\s+c|"
    r"2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|2\.?\s*bl|zweite\s+liga|2\.?\s*fu[ßs]ball-?bundesliga|3\.?\s*liga|dritte\s*liga|"
    r"admiral\s*2\.?\s*liga|2\.?\s*liga|erste\s*liga|regionalliga|oberliga|segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|la\s*liga\s*2|primera\s*federaci[óo]n|primera\s*rfef|segunda\s*rfef|"
    r"ligue\s*2|ligue\s*3|ligue\s*b|(?:efl|sky\s*bet)\s*championship|league\s*one|league\s*two|challenge\s*league|challenger\s*pro\s*league|1b\s*pro\s*league|"
    r"eerste\s*divisie|keuken\s*kampioen|liga\s*portugal\s*2|segunda\s*liga|liga\s+2|liga\s+a\s+2-a|tff\s*[123]\.?\s*lig|trendyol\s*1\.?\s*lig|nesine\s*[23]\.?\s*lig|turska\s*2\.?\s*liga|nb\s*ii|фнл|первая\s+лига|"
    r"betclic\s*1\s*liga|1\.?\s*liga\s+polska|fortuna\s*1\s*liga|superliga\s*b|superliga\s*2|liga\s+u|proa|prob|lnb\s*pro\s*b|2\.\s*basketball|"
    r"leb\s*oro|primera\s*feb|segunda\s*feb|g[\s-]*league|\bdel2?\b|swiss\s*league|sv\.?\s*league|daido\s*life|s[ée]rie\s*[cd]|serie\s*[cd]|(?:brasileir[ãa]o|campeonato\s+brasileiro|ecuatoriano|liga\s+pro)\s*s[ée]rie\s*b|série\s*b|"
    r"seconda\s*divisione|second\s*division|2a\s*divisione|2nd\s*division|divisi[óo]n\s*de\s*plata|brasileir[ãa]o\s*(?:s[ée]rie\s*)?b|paulist[ãa]o\s*a2|paulista\s*a2|futebol\s+de\s+base)\b"
)

TR_MINOR_CALCIO_REGEX = (
    r"\b(?:1\.?\s*lig|trendyol\s*1\.?\s*lig|2\.?\s*lig|nesine|[çc]orum|erzurumspor|pendikspor|band[ıi]rmaspor|sakaryaspor|kocaelispor|"
    r"boluspor|amedspor|ankarag[üu]c[üu]|gen[çc]lerbirli[ğg]i|manisa\s*f(?:k|utbol)|ke[çc]i[öo]reng[üu]c[üu]|eski[șs]ehirspor|ümit|ümraniyespor|"
    r"istanbulspor|ı[ğg]dır|iğdır|igdir|sar[ıi]yer|sariyer|mardin\s*1969|van\s*spor|vanspor|bursaspor|bodrum\s*fk|adanaspor|hatayspor|"
    r"esenler\s+erokspor|serik\s+belediyespor|sivasspor)\b"
)
POLAND_CALCIO_REGEX = (
    r"\b(?:ekstraklasa|pko\s+bp|puchar\s+polski|polska\s+liga|poljska\s+liga|betclic\s*[12]\s*liga|pogo[ńn]\s+szczecin|g[óo]rnik\s+zabrze|"
    r"legia\s+wars\w*|lech\s+pozna[ńn]|rak[óo]w|jagiellonia|widzew|cracovia|piast\s+gliwice|zag[łl][ęe]bie|korona\s+kielce|motor\s+lublin|"
    r"radomiak|gks\s+katowice|gks\s+tychy|arka\s+gdynia|odra\s+opole|zawisza\s+bydgoszcz|wis[łl]a\s+krak[óo]w|ruch\s+chorz[óo]w|"
    r"[łl]ks\s+[łl][óo]d[źz]|polonia\s+warszawa|mied[źz]\s+legnica|stal\s+rzesz[óo]w|chrobry\s+g[łl]og[óo]w|znicz\s+pruszk[óo]w|"
    r"bruk-?bet|termalica|kotwica\s+ko[łl]obrzeg|pogo[ńn]\s+siedlce|warta\s+pozna[ńn])\b"
)
DANISH_CALCIO_REGEX = (
    r"\b(?:3f\s+superliga|superligaen|nordicbet\s+liga|dbu\s+pokalen|pokalen|viborg|s[øo]nderjyske|randers|silkeborg|"
    r"vejle|lyngby|aab\s+aalborg|aalborg\s+bk|ob\s+odense|esbjerg|horsens|fc\s+fredericia|hobro|kolding)\b"
)
CYPRUS_CALCIO_REGEX = (
    r"\b(?:cyta\s+championship|cyprus\s+first|cypriot\s+(?:first|cup|league)|campionato\s+cipriota|"
    r"apoel(?:\s+nicosia)?|omonia(?:\s+nicosia)?|pafos(?:\s+fc)?|anorthosis|aek\s+larnaca|apollon\s+limassol|ael\s+limassol|"
    r"aris\s+limassol|nea\s+salamina|enosis\s+neon|ethnikos\s+achnas|karmiotissa|doxa\s+katokopias|omonia\s+aradippou|"
    r"akritas|olympiakos\s+nicosia|krasava)\b"
)
SLOVAKIA_CALCIO_REGEX = (
    r"\b(?:nik[eé]\s+liga|slovnaft\s+cup|slovak\s+(?:super\s+liga|cup)|campionato\s+slovacco|"
    r"[žz]ilina|msk\s+[žz]ilina|podbrezov[áa]|zeleziarne\s+podbrezov[áa]|slovan\s+bratislava|spartak\s+trnava|"
    r"dunajsk[áa]\s+streda|\bdac\s*1904\b|fc\s+ko[šs]ice|as\s+tren[čc][íi]n|ru[žz]omberok|michalovce|skalica|kom[áa]rno|"
    r"dukla\s+bansk[áa]\s+bystrica|tatran\s+pre[šs]ov|zlat[ée]\s+moravce)\b"
)
CZECH_CALCIO_REGEX = (
    r"\b(?:chance\s+liga|fortuna\s+liga|mol\s+cup|1\.?\s*(?:[čc]esk[áa]|ceska)\s+liga|1\.?\s*liga\s+(?:ceca|czech)|"
    r"campionato\s+ceco|campeonato\s+(?:t)?checo|[čc]esk[áa]\s+liga|slavia\s+prag\w*|slavia\s+praha|"
    r"sparta\s+prag\w*|sparta\s+praha|viktoria\s+plze[ňn]|ban[íi]k\s+ostrava|slovan\s+liberec|"
    r"mlad[áa]\s+boleslav|sigma\s+olomouc|fk\s+jablonec|jablonec|bohemians\s*(?:1905|praha)?|"
    r"hradec\s+kr[áa]lov[ée]|fk\s+teplice|teplice|karvin[áa]|fk\s+pardubice|pardubice|"
    r"slov[áa]cko|dukla\s+praha|fc\s+zl[íi]n|[čc]esk[ée]\s+bud[ěe]jovice)\b"
)
HUNGARY_CALCIO_REGEX = (
    r"\b(?:otp\s+bank\s+liga|fizz\s+liga|\bnb\s*(?:i|1)\b|magyar\s+kupa|campionato\s+ungherese|campeonato\s+h[úu]ngaro|nemzeti\s+bajnoks[áa]g|"
    r"ferencv[áa]ros|gy[őo]ri\s+eto|eto\s+fc|zalaegerszeg|honv[ée]d|mtk\s+budapest|\bmtk\b|debrecen|\bdvsc\b|[úu]jpest|paks|"
    r"di[óo]sgy[őo]r|feh[ée]rv[áa]r|kisv[áa]rda|ny[íi]regyh[áa]za|kecskem[ée]t|pusk[áa]s\s+akad[ée]mia|kazincbarcika)\b"
)
CROATIA_CALCIO_REGEX = (
    r"\b(?:supersport\s+hnl|\bhnl\b|prva\s+hnl|hrvatski\s+nogometni\s+kup|campionato\s+croato|campeonato\s+croata|"
    r"hajduk\s+split|hajduk|rijeka|osijek|dinamo\s+zagreb|dinamo\s+zagabria|slaven\s+belupo|istra\s+1961|lokomotiva\s+zagreb|gorica|vara[žz]din|[šs]ibenik|vukovar\s+1991)\b"
)
RUSSIA_CALCIO_REGEX = r"\b(?:russian\s+premier|ruska\s+liga|\brpl\b|\bрпл\b|чемпионат\s+россии|кубок\s+россии|zenit|spartak\s+mosc\w*|cska\s+mosc\w*|dinamo\s+mosc\w*|lokomotiv\s+mosc\w*|krasnodar|rubin\s+kazan|baltika|rostov|akhmat|krylia\s+sovetov|orenburg|fakel|sochi|pari\s+nn|торпедо)\b"
AUSTRIA_CALCIO_REGEX = r"\b(?:admiral\s+bundesliga|[öo]sterreichische\s+bundesliga|austrijska\s+liga|[öo]fb[\s-]*cup|rapid\s+wien|austria\s+wien|sturm\s+graz|wolfsberger|hartberg|altach|wsg\s+tirol|bw\s+linz|grazer\s+ak|\bgak\b|\blask\b|salzburg|ried)\b"
AUSTRIA_BASKET_REGEX = r"\b(?:win2day\s+basketball|basketball\s+superliga|austrian\s+basketball|dukes\s+klosterneuburg|klosterneuburg|gunners\s+oberwart|oberwart|kapfenberg\s+bulls|swans\s+gmunden|trajskirchen|wels\s+flyers|ubsc\s+graz|st\.\s*p[öo]lten|eisenstadt)\b"
SERBIA_CALCIO_REGEX = r"\b(?:mozzart\s+bet\s+super|superliga\s+srbije|prva\s+liga\s+srbije|kup\s+srbije|srpska\s+liga|vojvodina|[čc]ukari[čc]ki|radni[čc]ki|spartak\s+subotica|napredak|mladost\s+lu[čc]ani|tsc\s+ba[čc]ka|novi\s+pazar|zeleznicar|imt\s+belgrade|tekstilac|partizan|stella\s+rossa|crvena\s+zvezda)\b"
ALBANIA_CALCIO_REGEX = (
    r"\b(?:kategoria\s+superiore|abissnet\s+superiore|kategoria\s+e\s+par[ëe]|kupa\s+e\s+shqip[ëe]ris[ëe]|albanska\s+liga|"
    r"superliga\s+e\s+kosov[ëe]s|kosovo\s+superliga|albi\s+mall|\btirana\b|partizani|dinamo\s+city|vllaznia|egnatia|"
    r"teuta|la[çc]i|sk[ëe]nderbeu|elbasani|bylis|flamurtari|af\s+elbasani|feronikeli|drenica|ballkani|llapi|prishtina|pristina|drita|gjilani|malisheva|dukagjini|ferizaj|suhareka)\b"
)
MONTENEGRO_CALCIO_REGEX = r"\b(?:prva\s+crnogorska|meridianbet\s+1\.?\s*cfl|1\.?\s*cfl|crnogorska\s+liga|kup\s+crne\s+gore|sutjeska|budu[ćc]nost\s+podgorica|de[čc]i[ćc]|jezero|mornar|petrovac|bokelj|arsenal\s+tivat|jedinstvo\s+bijelo\s+polje|otrant)\b"
COLOMBIA_CALCIO_REGEX = r"\b(?:liga\s+betplay|categor[íi]a\s+primera\s*a|copa\s+colombia|copa\s+betplay|dimayor|atl[ée]tico\s+nacional|millonarios|am[ée]rica\s+de\s+cali|deportivo\s+cali|junior\s+de\s+barranquilla|independiente\s+medell[íi]n|independiente\s+santa\s+fe|santa\s+fe|once\s+caldas|deportes\s+tolima|atl[ée]tico\s+bucaramanga|bucaramanga|fortaleza\s+ceif|[áa]guilas\s+doradas|envigado|la\s+equidad|deportivo\s+pereira|boyac[áa]\s+chic[óo]|patriotas|jaguares\s+de\s+c[óo]rdoba|deportivo\s+pasto)\b"
UK_MINOR_CALCIO_REGEX = r"\b(?:nifl|irish\s+premiership|irish\s+cup|cymru\s+premier|welsh\s+(?:cup|premier)|scottish\s+(?:championship|league\s+(?:one|two)|challenge\s+cup)|bangor|linfield|glentoran|larne|cliftonville|crusaders|coleraine|ballymena|dungannon|portadown|glenavon|carrick\s+rangers|penybont|holyhead|the\s+new\s+saints|\btns\b|connah'?s?\s+quay|bala\s+town|barry\s+town|caernarfon|haverfordwest|newtown|flint\s+town)\b"
SPAIN_MINOR_CALCIO_REGEX = r"\b(?:celta\s+fortuna|villarreal\s+(?:cf\s+)?b\b|bar[çc]a\s+atl[èe]tic|real\s+madrid\s+castilla|atl[ée]tico\s+madrile[ñn]o|\b[áa]guilas\s+fc\b|primera\s+rfef|segunda\s+rfef)\b"
BOSNIA_CALCIO_REGEX = r"\b(?:premijer\s+liga\s+bih|wwin\s+liga|[šs]iroki\s+brijeg|vele[žz]\s+mostar|zrinjski|sloga\s+doboj|[žz]eljezni[čc]ar|radnik\s+bijeljina|borac\s+banja\s+luka|fk\s+sarajevo|[čc]elik\s+zenica|sloboda\s+tuzla|posu[šs]je|igman\s+konjic|go[šs]k\s+gabela)\b"
CENTROAMERICA_CALCIO_REGEX = (
    r"\b(?:liga\s+(?:nacional|bantrab)(?:\s+(?:de\s+)?(?:guatemala|honduras))?|xelaj[úu]|comunicaciones|antigua\s+gfc|guastatoya|cob[áa]n\s+imperial|"
    r"malacateco|marquense|deportivo\s+mixco|achuapa|xinabajul|cd\s+municipal|csd\s+municipal|cd\s+motagua|cd\s+marath[óo]n|real\s+espa[ñn]a|"
    r"deportivo\s+saprissa|alajuelense|herediano|cartagin[ée]s|real\s+estel[íi]|diriang[ée]n|tauro\s+fc|plaza\s+amador|alianza\s+fc|metap[áa]n)\b"
)

SERBIA_BASKET_REGEX = r"\b(?:\bkls\b|ko[šs]arka[šs]ka\s+liga\s+srbije|kup\s+radivoja\s+kora[ćc]a|mega\s+(?:mis|superbet)|fmp\s+beograd|borac\s+[čc]a[čc]ak|spartak\s+subotica|vojvodina|partizan|stella\s+rossa|crvena\s+zvezda)\b"
GREEK_BASKET_REGEX = r"\b(?:stoiximan\s+gbl|greek\s+basket|basket\s+league\s+greece|gr[čc]ka\s+liga|a1\s+ethniki|esake|promitheas|peristeri|kolossos|lavrio|karditsa|maroussi|panionios)\b"
TURKISH_BASKET_REGEX = (
    r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|turska\s+liga|t[üu]rk\s+telekom|tofa[şs]|kar[şs][ıi]yaka|"
    r"dar[üu][şs][şs]afaka|bah[çc]e[şs]ehir|petkim|merkezefendi|bursaspor|manisa|b[üu]y[üu]k[çc]ekmece|yalovaspor|mersin\s+msk|"
    r"band[ıi]rma|banvit|be[şs]ikta[şs]|besiktas|anadolu\s+efes|\befes\b|fenerbah[çc]e|galatasaray|onvo|alia[ğg]a|trabzonspor)\b"
)
BASKET_EURO_CUPS_REGEX = r"\b(?:eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|basketball\s+champions\s+league|\bbcl\b|fiba\s+(?:world\s+cup|eurobasket|europei|mondiali)|europei|mondiali|eurobasket|world\s+cup|liga\s+endesa|acb|nba)\b"

BR_STATALE_CALCIO_REGEX = (
    r"\b(?:paulist[ãa]o|campeonato\s+paulista|copa\s+paulista|carioca|campeonato\s+carioca|ta[çc]a\s+guanabara|ta[çc]a\s+rio|"
    r"mineiro|campeonato\s+mineiro|m[óo]dulo\s*ii|ga[úu]cho|gauch[ãa]o|campeonato\s+ga[úu]cho|recopa\s+ga[úu]cha|paranaense|catarinense|baiano|cearense|pernambucano|goiano|"
    r"candang[ãa]o|potiguar|paraibano|alagoano|sergipano|maranhense|piauiense|capixaba|amazonense|paraense|matogrossense|sul-matogrossense|copa\s+fares\s+lopes|copa\s+rio|copa\s+do\s+nordeste|copa\s+verde|estadual|estaduais)\b"
)
BR_VOLLEY_EXCL_REGEX = r"\b(?:superliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei|1x?bet|banco\s+do\s+brasil)|v[ôo]lei\s+masculin[ao]|copa\s+brasil\s+(?:de\s+)?v[ôo]lei|sada\s+cruzeiro|mackenzie\s*[-–—x]\s*pinheiros|pinheiros\s*[-–—x]\s*mackenzie|minas\s+t[êe]nis\s+clube)\b"
POLAND_VOLLEY_REGEX = (
    r"\b(?:plusliga|tauron\s+liga|puchar\s+polski\s+(?:w\s+pi[łl]ce\s+siatkowej|siatk)|"
    r"zaksa|jastrz[ęe]bski|asseco\s+resovia|resovia|projekt\s+warszawa|zawiercie|"
    r"skra\s+be[łl]chat[óo]w|bogdanka\s+luk|trefl\s+gda[ńn]sk|indykpol\s+azs|"
    r"cuprum|chemik\s+police|developres|budowlani\s+[łl][óo]d[źz]|bks\s+bielsko)\b"
)
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
PERU_CALCIO_REGEX = r"\b(?:per[uùú]|liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|copa\s+(?:da\s+liga|do\s+peru|bicentenario)|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal|fbc\s+melgar|cienciano|sport\s+huancayo)\b"
ROMANIA_CALCIO_REGEX = (
    r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|"
    r"rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|universitatea\s+cluj|"
    r"fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|metaloglobus|csikszereda|cs[íi]ks\w*|fc\s+arge[șs]|voluntari|corvinul|chindia|"
    r"gloria\s+bistri[țt]a|bistri[țt]a|politehnica\s+timi[șs]oara|poli\s+timi[șs]oara|timi[șs]oara|csm\s+re[șs]i[țt]a|csm\s+slatina|metalul\s+buz[ăa]u|bihor\s+oradea|afuma[țt]i|dumbr[ăa]vi[țt]a|selimbar)\b"
)
US_SOCCER_REGEX = r"\b(?:mls|major\s+league\s+soccer|usl\s+championship|usl\s+league|usl\s+super\s+league|us\s+open\s+cup|mls\s+next\s+pro|nwsl|canadian\s+premier\s+league|\bcpl\b|canadian\s+championship|leagues\s+cup|concacaf\s+w)\b"
AFRICA_ARAB_CALCIO_REGEX = (
    r"\b(?:saudi\s+pro\s+league|roshn\s+saudi|king'?s?\s+cup\s+(?:saudi|of\s+champions)|calcio\s+arabo|campionato\s+saudita|campeonato\s+saudita|uae\s+pro\s+league|adnoc\s+pro\s+league|"
    r"qatar\s+stars\s+league|\bqsl\b|amir\s+cup|oman\s+professional|egyptian\s+premier\s+league|botola\s+pro|caf\s+champions|caf\s+confederation|psl\s+south\s+africa|betway\s+premiership|nedbank\s+cup|"
    r"ligue\s+1\s+(?:algeria|tunisia|morocco)|al[\s-]?(?:hilal|nassr|ittihad|ahli|ahly|ettifaq|ittifaq|taawoun|shabab|fateh|fayha|qadsiah|qadisiyah|khaleej|riyadh|okhdood|kholood|orubah|raed|wehda|damac|sadd|duhail|rayyan|gharrafa|ain|jazira|wahda|nasr|wasl)|"
    r"zamalek|pyramids\s+fc|wydad|raja\s+casablanca|esp[ée]rance\s+tunis|[ée]toile\s+du\s+sahel|club\s+africain|mamelodi\s+sundowns|orlando\s+pirates|kaizer\s+chiefs|usm\s+alger|cr\s+belouizdad|mc\s+alger|tp\s+mazembe)\b"
)
UZBEK_CALCIO_REGEX = r"\b(?:uzbek\w*|uzbekistan|o['’]?zbekiston|campeonato\s+uzbeque|liga\s+uzbeque|pakhtakor|nasaf|navbahor|neftchi\s+fergana|bunyodkor|okmk|agmk|sogdiana|qizilqum|lokomotiv\s+tashkent|узбекистан\w*|пахтакор)\b"
INDIAN_CALCIO_REGEX = r"\b(?:indian\s+super\s+league|i-?league|campeonato\s+indiano|liga\s+indiana|indian\s+football|super\s+cup\s+india|durand\s+cup|santosh\s+trophy|mohun\s+bagan|east\s+bengal|mumbai\s+city|kerala\s+blasters|bengaluru|jamshedpur|chennaiyin|odisha\s+fc|punjab\s+fc|hyderabad\s+fc|индийск\w*\s+суперлиг\w*)\b"
VENEZUELA_CALCIO_REGEX = r"\b(?:liga\s+futve|futve|campeonato\s+venezuelan[oa]|liga\s+venezuelan[oa]|copa\s+venezuela|primera\s+divisi[óo]n\s+de\s+venezuela|venezuelan\s+(?:primera|league|football)|venezuela\s+(?:primera|apertura|clausura)|caracas\s+fc|deportivo\s+t[áa]chira|carabobo\s+fc|monagas\s+sc|zamora\s+fc|metropolitanos\s+fc|puerto\s+cabello)\b"
ITALIAN_WATERPOLO_REGEX = r"\b(?:italia|italy|italien|italie|serie\s*a1|pro\s+recco|brescia|savona|ortigia|trieste|posillipo|sis\s+roma|orizzonte|plebiscito|padova|rapallo|bogliasco|florentia|quinto|telimar|salerno|de\s+akker|olimpic\s+roma|coppa\s+italia)\b"

HANDBALL_EURO_REGEX = (
    r"\b(?:ehf|ihf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|europeu|euro\s*202\d|handball-?em|h[åa]ndbold-?em|evropsko\s+prvenstvo|europsko\s+prvenstvo|svetsko\s+prvenstvo|svjetsko\s+prvenstvo|final\s*4|"
    r"qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|liga\s+mistr[ůu]|liga\s+prvaka|e[uv]ropska\s+liga|европ\w*|лига\s+чемпионов|лига\s+европы|"
    r"danimarca|danemark|dinamarca|d[äa]nemark|danmark|d[áa]nia|d[áa]nsko|dania|danska|"
    r"spagna|spania|espana|espa[ñn]a|spanien|spanyolorsz[áa]g|[šs]panjolska|[šs]panija|[šs]pan[ěe]lsko|hiszpania|"
    r"francia|france|franca|fran[çc]a|frankreich|frankrig|franciaorsz[áa]g|francuska|francija|francie|francja|"
    r"norvegia|norway|norwegen|norge|norv[ée]gia|norve[šs]ka|norsko|norwegia|"
    r"svezia|sweden|suecia|schweden|sverige|sv[ée]dorsz[áa]g|[šs]vedska|[šs]v[ée]dsko|szwecja|"
    r"olanda|netherlands|niederlande|holanda|hollandia|holandija|nizozemska|nizozemsko|holandia|pa[íi]ses\s+baixos|"
    r"germania|germany|deutschland|alemania|n[ée]metorsz[áa]g|nema[čc]ka|njema[čc]ka|n[ěe]mecko|niemcy|"
    r"ungheria|hungary|hungria|ungarn|magyarorsz[áa]g|ma[đd]arska|ma[ďd]arsko|w[ęe]gry|"
    r"polonia|pol[óo]nia|polen|polska|polsko|lengyelorsz[áa]g|"
    r"slovenia|eslov[ée]nia|slowenien|slovenija|s[łl]owenia|szlov[ée]nia|"
    r"montenegro|crna\s+gora|montenegru|[čc]ern[áa]\s+hora|islanda|isl[âa]ndia|island|izland|turchia|turquia|turqu[íi]a|t[üu]rkei|t[öo]r[öo]korsz[áa]g|turska|"
    r"ucraina|ucr[âa]nia|ukraine|ukrajna|ukrajina|grecia|gr[ée]cia|griechenland|gr[čc]ka|croazia|hrvatska|horv[áa]torsz[áa]g|"
    r"romania|rom[âa]nia|rum[äa]nien|rom[áa]nia|rumunija|rumunjska|rumunsko|serbia|srbija|serbien|szerbia|austria|austrija|[öo]sterreich|svizzera|schweiz|suisse|[šs]vajcarska|[šs]vicarska|cechia|czech|tschechien|[čc]esko|[čc]e[šs]ka|slovacchia|slovakia|slovensko|slova[čc]ka|"
    r"farska\s+ostrva|farski\s+otoci|egipat|tunis|angola|japan|brazil|ju[žz]na\s+koreja|"
    r"magdeburg|flensburg|kiel|f[üu]chse|f[üu]sche|veszpr[ée]m|szeged|gy[őo]r\w*|ferencv[áa]ros|\bftc\b|kielce|wis[łl]a|p[łl]ock|"
    r"aalborg|\bgog\b|esbjerg|odense|ikast|kolstad|storhamar|sola|pelister|zagreb|nex[eè]|dinamo\s+bucure|csm\s+bucure|bistri[țt]a|valcea|"
    r"krim|budu[ćc]nost|metz|brest|nantes|montpellier|psg|bar[çc]a|bidasoa|granollers|sporting\s+cp|porto|"
    r"δανία|ελλάδα|ισπανία|χάντμπολ)\b"
)
HANDBALL_NAT_OR_CUP_RE = HANDBALL_EURO_REGEX
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|\blnh\b|champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl|hockey.*champions\s+league|liga\s+mistr[ůu].*hokej|liga\s+prvaka.*hokej)\b|нхл"
GOLF_MAJORS_REGEX = r"\b(?:the\s+masters|masters\s+tournament|augusta\s+national|pga\s+championship|u\.?s\.?\s+open|the\s+open(?:\s+championship)?|british\s+open|ryder\s+cup|solheim\s+cup|presidents\s+cup)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|magazyn\w*|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|\b(?:fim\s+gala|gala\s+fim|gala\s+de\s+la\s+uni[óo]n|awards?|premios|programa|ceremon\w*|premiazione|playing\s+for\s+our\s+future|doc\.?\s*sport|sport\s+doc|punkte|reload|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|antevis[ãa]o|transmiss[ãa]o\s+do\s+programa|informa[çc][ãa]o|titulares|resumo\s+da\s+temporada|"
    r"pre-?game|post-?game|pre\s*-\s*game|post\s*-\s*game|b[üu]hne|day\s+\d+\s+wrap|the\s+big\s+break|tea\s+break|radiocronaca|agenda\s+setters|unfiltered:|multichampions|multiliga|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|hlts|higlights|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|welt\s+zu\s+gast|emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"pregled\s+kola|emisija|najava\s+programa|sport\s+bez\s+granica|arena\s+specijal|zvi[žz]daljka|g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|match\s+of\s+the\s+day|sportscene|программа|журнал|ток-шоу|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto|canal\s+football\s+club|jour\s+de\s+foot|telefoot|t[ée]l[ée]foot|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption|losowanie|studio|"
    r"estudio\s+estadio|tablero\s+deportivo|rob\s*&\s*romesh|zin\s+in\s+zappelin|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily|football\s+goes\s+retro|"
    r"30\s+years\s+of|date\s+with\s+destiny|outre\s*-\s*atlantique|sport\s+review|pro\s+football|pro\s+hockey)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = r"[a-zäöüß]*sportstudio|\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|london\s+city\s+lionesses|uwcl|wsl|nwsl|d1\s+arkema|frauenfu[ßs]ball|женщин|γυναικ[ώω]ν)\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*|çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|женщин|γυναικ[ώω]ν)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|ta[çc]a\s+de\s+portugal\s+(?:de\s+)?basquetebol|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|ligue\s+des\s+champions|europa\s+league|ligue\s+europa|conference\s+league|ligue\s+(?:europa\s+)?conf[eé]rence|nations\s+league|liga\s+dos\s+campe[õo]es|mundial\s+de\s+clubes|club\s+world|cev(?:\s+cup|\s+challenge)?|vnl|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|liga\s+konferencija|\bucl\b|\buel\b|\buecl\b|mondiali|world\s+cup|europei|euro\s*202\d|amichevol[ei]|testspiel|friendly)\b"
BASKET_INTL_REGEX = r"\b(?:nba|eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|basketball\s+champions\s+league|\bbcl\b|fiba|mondiali|world\s+cup|europei|eurobasket|olimp)\b"

REGOLE_SPORT = [
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b", r"\bipl\b", r"\bbig\s*bash\b", r"\bkfc\s*bbl\b", r"\bbbl\b", r"\b(?:renegades|scorchers|sixers|hurricanes|strikers)\b", r"\btest\s+match\b", r"\btest\s+cricket\b", r"\btest\s+series\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b(?=.*\b(?:10|25|50|metr|aria|sportiv|automatic|tiro|issf|world\s+cup|coppa|olimp)\b)", r"\bfossa\s+olimpica\b", r"\b(?:skeet|trap)\b(?=.*\b(?:issf|tiro|shooting|coppa\s+del\s+mondo|world\s+cup|olimp|mondiali|europei)\b)", r"\bsportovn[íi]\s+st[řr]elb[aě]\b", r"\bsportschie[ßs]en\b"]),
    ("Bob & Skeleton", [r"\bbob\s+a\s+[24]\b", r"\bbob\b(?=.*\b(?:ibsf|skeleton|slittino|coppa\s+del\s+mondo|world\s+cup|weltcup|igls|innsbruck|cortina|winterberg|altenberg|sigulda|st\.?\s*moritz|lake\s+placid|manche|lauf)\b)", r"\bbobsleigh\b", r"\bskeleton\b", r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\brennrodeln\b", r"\bmonobob\b", r"\b(?:2er|4er)[\s-]*bob\b", r"\bzweierbob\b", r"\bviererbob\b", r"\bfil\s+luge\b", r"\bsanki\b", r"\bsan[ěe]\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"red\s*zone", r"американский футбол"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"\bformula\s*e\b", r"\be-?prix\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto2\b", r"\bmoto3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Snowboard", [r"\bsnowboard\w*\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"\bparallel-?riesenslalom\b", r"\bgigante\s+parallelo\b", r"\bslalom\s+parallelo\b", r"сноуборд"]),
    ("Sci Freestyle", [r"\bski[\s-]*cross\b", r"\bskicross\b", r"\bfreestyle[\s-]*ski\w*\b", r"\bfreeski\w*\b", r"\bsci\s+freestyle\b", r"\bski\s+acrobatique\b", r"\bmoguls\b", r"\bdual\s+moguls\b", r"\baerials\b", r"\bslopestyle\b", r"\bhalf[-\s]*pipe\b", r"\bbig\s*air\b", r"\bfreestyle\b(?=.*\b(?:coppa\s+del\s+mondo|world\s+cup|weltcup|mondiali|olimp|fis|val\s+thorens|innichen|san\s+candido|arosa|reiteralm|idre|nakiska|craigleith|ruka|copper|breckenridge|secret\s+garden|zhangjiakou|chongli|laax|aspen|bakuriani)\b)", r"ски[\s-]*кросс|фристайл"]),
    ("Sci Alpino", [r"\bsci\s+alpino\b", r"\bski\s+alpin\w*\b", r"\balpine\s+ski\w*\b", r"\bski[\s-]*weltcup\b", r"\bschi\s+alpin\b", r"\balpesi\s+s[íi]\b", r"\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b", r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée]\s+ly[žz]ovanie\b", r"\balpsko\s+skijanje\b", r"\bnarciarstwo\s+alpejskie\b", r"\bslalom\b", r"\bdiscesa(?:\s+libera)?\b", r"\bdescente\b", r"\bdownhill\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\bslalom\s+g[ée]ant\b", r"\bgiant\s+slalom\b", r"\bslalom\s+gigante\b", r"\babfahrt\b", r"\bcoppa\s+del\s+mondo\s+di\s+sci\b", r"горн\w*\s+лыж\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|biatlon|sci\s+di\s+fondo|langlauf|ski\s+de\s+fond|cross[\s-]*country(?:\s+ski\w*)?|b[ěe]h\s+na\s+ly[žz][íi]ch|biegi\s+narciarskie|salto\s+con\s+gli\s+sci|skispringen|ski\s+jumping|saut\s+[àa]\s+ski|skoki(?:\s+narciarskie)?|skoky\s+na\s+ly[žz][íi]ch|combinata\s+nordica|nordic\s+combined|nordische\s+kombination|combin[ée]\s+nordique|seversk[áa]\s+kombinace|gundersen|ski\s+classics|tour\s+de\s+ski)\b|биатлон|лыжные\s+гонки"]),
    ("Pattinaggio", [r"\b(?:short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|skating\s+isu|isu\s+(?:world\s+cup|grand\s+prix|championship)|eiskunstlauf|eisschnelllauf|kunstschaatsen|patinage(?:\s+artistique|\s+de\s+vitesse)?|krasobruslen[íi]|rychlobruslen[íi]|[łl]y[żz]wiarstwo)\b|шорт-трек|коньк\w*|фигурное\s+катание"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"водное\s+поло", r"ватерполо", r"πόλο|υδατοσφαίριση"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleyball\b", r"\bbeach\s*volley\b", r"\bbeachvolley\b", r"\bbeach\s+pro\s+tour\b", r"\bitapema\b", r"\bv[ôo]lei\b", r"\bv[óo]leibol\b", r"\bvolei\b", r"\bvolejboll\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bsiatk[óo]wka\b", r"\bcev\b", r"\bsuperlega\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ|πετοσφαίριση", r"\u05db\u05d3\u05d5\u05e8\u05e2\u05e3"]),
    ("Basket & NBA", [r"\bnba\b", r"\bwnba\b", r"\bbasket\b", r"\bbasketboll\b", r"\bb[áa]squet\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bbasketbal\b", r"\bkrep[šs]inis\b", r"\bkoripallo\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\b(?:thy\s+)?avrupa\s+ligi\b", r"\beurocup\b", r"\beuroliga\b", r"\bnbb\b", r"\bfiba\b", r"\blega basket\b", r"\blba(?:\s*tv)?\b", r"\bserie a unipol\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bacb\b", r"\baba liga\b", r"\bbasketball champions league\b", r"баскетбол", r"кошарка", r"нба", r"евролига", r"μπάσκετ|καλαθοσφαίριση", r"\u05db\u05d3\u05d5\u05e8\u05e1\u05dc"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"\bunited cup\b", r"\bopen\s+bls\b", r"тенис", r"теннис", r"τένις|αντισφαίριση", r"\u05d8\u05e0\u05d9\u05e1"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|eishockey|hokej|jégkorong|nhl|lnh|chl)\b|хоккей|нхл"]),
    ("Pallamano", [r"\b(?:pallamano(?:tv)?|handball|handbal|handboll|h[åa]ndbold|hendboll|rukomet|k[ée]zilabda|h[áa]zen[áa]|h[áa]dzan[áa]|andebol|balonmano|hentbol|k[äa]sipall[o]?|rankinis|rokasbumba|ehf\s*euro|pi[łl]ka\s+r[ęe]czna)\b|гандбол|рукомет|χάντμπολ|χειροσφαίριση|\u05db\u05d3\u05d5\u05e8\u05d9\u05d3"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby|serie\s*a\s*[eé]lite|the\s+rugby\s+channel|viadana|valorugby|rovigo|petrarca|colorno|mogliano|fiamme\s+oro|lyons\s+piacenza|parabiago|biella\s+rugby|rangers\s+vicenza)\b|ράγκμπι|регби"]),
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|úszás|natação|tuffi|diving|κολύμβηση)\b|плавание"]),
    ("Atletica", [r"\b(?:atletica|athletics|atlétika|atletism|leichtathletik|diamond league|corsa\s+campestre|cross\s*country|europei\s+di\s+cross|στίβος)\b|легкая\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|ciclo[\s-]*cross|cyclo[\s-]*cross|giro d'italia|tour de france|vuelta|ποδηλασία)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga|ryder cup|the masters|masters tournament)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette|pikado)\b|снукер|дартс"]),
    ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten|esgrima|escrime|szermierka|fioretto|sciabola|federscherma|fencing\s*tv|\bfie\b)\b", r"\b(?:spada|[eé]p[eé]e|foil|sabre)\b(?=.*\b(?:scherma|fencing|escrime|fie|coppa\s+del\s+mondo|world\s+cup|grand\s*prix|mondiali|europei|olimp|shanghai|plovdiv|cairo|orleans|tashkent|tbilisi|berne|bogota|fukuoka|doha)\b)", r"фехтование"]),
    ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\w*\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b", r"\bsepak\s*bola\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b", r"\bchampions league\b", r"\bligue des champions\b", r"\beuropa league\b", r"\bligue europa\b", r"\bconference league\b", r"\bligue conf[eé]rence\b", r"\bnations league\b",
        r"\bscottish\s+premiership\b", r"\bchance\s+liga\b", r"\bfortuna\s+liga\b", r"\bsuper\s+league\s*2\b", r"\bintercontinental\s+cup\b", r"\bchallenger\s+cup\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b", r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b", r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\b(?:celta|villarr?eal|sevilla|sevilha|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|celtic|rangers|anderlecht|club\s+brugge|gent|gantoise|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\u05db\u05d3\u05d5\u05e8\u05d2\u05dc", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
    ]),
]

# === dati_tv.py — PARTE 3 DI 4 ===

WINTER_VENUES = [
    ("Snow Ruyi", "Snow Ruyi (Cina)"), ("Zhangjiakou", "Snow Ruyi (Cina)"), ("Chongli", "Snow Ruyi (Cina)"),
    ("Bergisel", "Innsbruck"), ("Airdrenaline", "Innsbruck"), ("Tirol", "Innsbruck"), ("Tirolo", "Innsbruck"), ("Igls", "Innsbruck"),
    ("Secret Garden", "Secret Garden (Cina)"), ("Mylin", "Mylin (Cina)"), ("Beijing", "Pechino"), ("Peking", "Pechino"), ("Pekinie", "Pechino"),
    ("Yanqing", "Yanqing (Cina)"), ("Chongqing", "Chongqing (Cina)"), ("Harbin", "Harbin (Cina)"), ("Innichen", "San Candido"), ("San Candido", "San Candido"),
    ("Östersund", "Östersund"), ("Ostersund", "Östersund"),
    ("Le Grand-Bornand", "Annecy"), ("Le Grand Bornand", "Annecy"), ("Le Grand Bornard", "Annecy"), ("Grand Bornand", "Annecy"), ("Grand-Bornand", "Annecy"),
    ("Nové Město", "Nové Město"), ("Nove Mesto", "Nové Město"),
    ("Anterselva", "Anterselva"), ("Antholz", "Anterselva"), ("Wisła", "Wisla"), ("Val d'Isère", "Val d'Isère"), ("Val d'Isere", "Val d'Isère"),
    ("Idre Fjäll", "Idre Fjäll"), ("Idre", "Idre Fjäll"), ("Alpe d'Huez", "Alpe d'Huez"),
    ("Titisee-Neustadt", "Titisee-Neustadt"), ("Titisee", "Titisee-Neustadt"), ("Toblach", "Dobbiaco"), ("Sankt Moritz", "St. Moritz"),
    ("Val di Fiemme", "Val di Fiemme"), ("Lago di Tesero", "Val di Fiemme"), ("Plan de Corones", "Kronplatz"),
    ("Königssee", "Königssee"), ("Konigssee", "Königssee"), ("PyeongChang", "PyeongChang"), ("Pyeongchang", "PyeongChang"),
    *[(v, v) for v in (
        "Val Thorens", "Arosa", "Reiteralm", "Nakiska", "Craigleith", "Bakuriani", "Engadin", "Lake Placid", "Lake Louise", "Sapporo", "Whistler",
        "Innsbruck", "Killington", "Vermont", "Copper Mountain", "Copper", "Colorado", "Beaver Creek", "Tremblant", "Gurgl", "Sölden", "Levi",
        "Courchevel", "Val Gardena", "Alta Badia", "Madonna di Campiglio", "Bormio", "St. Moritz", "Adelboden", "Wengen",
        "Kitzbühel", "Schladming", "Garmisch", "Cortina d'Ampezzo", "Cortina", "Kronplatz", "Zauchensee", "Tarvisio", "Kranjska Gora",
        "Flachau", "Lienz", "Semmering", "Åre", "Kvitfjell", "Soldeu", "Crans-Montana", "Saalbach", "Sun Valley", "Chur", "Carezza", "Davos",
        "Bad Gastein", "Scuol", "Rogla", "Bansko", "Sierra Nevada", "Laax", "Calgary", "Aspen", "Breckenridge", "Veysonnaz", "Mont-Sainte-Anne", "Cervinia",
        "Zermatt", "Klosters", "Lillehammer", "Ruka", "Kuusamo", "Kontiolahti", "Pechino", "Sigulda", "Winterberg", "Altenberg", "La Plagne",
        "Hochfilzen", "Annecy", "Pokljuka", "Oslo", "Holmenkollen", "Heerenveen", "Shanghai", "Wisla", "Engelberg", "Willingen", "Klingenthal",
        "Zakopane", "Vikersund", "Planica", "Oberhof", "Ruhpolding", "Lenzerheide", "Stavanger", "Dobbiaco", "Cogne", "Sappada", "Seefeld",
        "Lahti", "Falun", "Gällivare", "Goms", "Drammen", "Otepää", "Montafon", "Ramsau", "Schonach", "Park City", "Snowmass",
        "Hamar", "Nagano", "Salt Lake City", "Milwaukee", "Gdansk", "Dordrecht", "Saitama", "Angers", "Grenoble", "Espoo",
    )],
]

MOTORS_VENUES = [
    (r"\bvalencian?[ao]?\b|\bricardo\s+tormo\b", "GP Valencia"), (r"\bqatar\b|\bkatar\b|\blusail\b|\blosail\b", "GP Qatar"),
    (r"\babu\s*dhabi\b|\byas\s*marina\b", "GP Abu Dhabi"), (r"\bportim[ãa]o\b|\bportugal\b|\bportogallo\b", "GP Portogallo"),
    (r"\bmisano\b|\bsan\s+marino\b", "GP San Marino"), (r"\bmugello\b", "GP Italia (Mugello)"), (r"\bmonza\b", "GP Italia (Monza)"),
    (r"\bimola\b", "GP Emilia-Romagna"), (r"\bsilverstone\b", "GP Gran Bretagna"), (r"\bcatalu[nñ]a\b|\bbarcell?ona\b|\bmontmel[óo]\b", "GP Catalogna"),
    (r"\bjerez\b", "GP Spagna (Jerez)"), (r"\bassen\b", "GP Olanda (Assen)"), (r"\bsachsenring\b", "GP Germania"),
    (r"\bspielberg\b|\bred\s+bull\s+ring\b", "GP Austria"), (r"\bmotegi\b|\bjapan\b|\bgiappone\b", "GP Giappone"),
    (r"\bphillip\s+island\b", "GP Australia"), (r"\bsepang\b|\bmalaysia\b", "GP Malesia"), (r"\bburiram\b|\bthailand\b", "GP Thailandia"),
    (r"\bmandalika\b|\bindonesia\b", "GP Indonesia"), (r"\baustin\b|\bamericas\b", "GP delle Americhe"), (r"\blas\s+vegas\b", "GP Las Vegas"),
    (r"\binterlagos\b|\bs[ãa]o\s+paulo\b|\bbrasil\b", "GP Brasile"), (r"\bmexico\b|\bmessico\b", "GP Messico"),
    (r"\bsuzuka\b", "GP Giappone (Suzuka)"), (r"\bmonaco\b|\bmontecarlo\b", "GP Monaco"), (r"\bspa[-\s]*francorchamps\b|\bbelgi\w+\b", "GP Belgio"),
    (r"\bzandvoort\b", "GP Olanda"), (r"\bhungaroring\b|\bungaria\b", "GP Ungheria"), (r"\bbaku\b|\bazerbaijan\b", "GP Azerbaijan"),
    (r"\bsingapore\b", "GP Singapore"), (r"\bbahrain\b|\bsakhir\b", "GP Bahrain"), (r"\bjeddah\b|\barabia\b", "GP Arabia Saudita"),
    (r"\bmelbourne\b|\baustralia\b", "GP Australia"), (r"\bshanghai\b|\bchina\b|\bcina\b", "GP Cina"),
    (r"\bmiami\b", "GP Miami"), (r"\bmontreal\b|\bcanada\b", "GP Canada"), (r"\bmadrid\b", "GP Spagna (Madrid)"),
]

COMP_PATTERNS = [
    (r"\bufc\b", "UFC"),
    (r"\b(?:kfc\s+)?(?:big\s*bash(?:\s+league)?|\bbbl\b)\b", "Big Bash League"),
    (r"\bt20\s+world\s+cup\b", "ICC T20 World Cup"), (r"\bicc\b", "ICC Cricket"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+odi\b|\bone\s+day\s+international\b", "One Day International"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+test\b|\btest\s+(?:series|match|cricket)\b", "Test Series"),
    (r"\bbeach\s+pro\s+tour(?:\s+elite)?\b|\bitapema\b", "Beach Pro Tour Elite16"),
    (r"\bopen\s+bls(?:\s+de\s+limoges)?\b|\bwta\s*125\s+limoges\b", "WTA 125 Limoges • Open BLS"),
    (r"\beuropei(?:\s+di)?\s+(?:corsa\s+campestre|cross)\b|\beuropean\s+cross\s+country\b", "Europei di Cross 2026"),
    (r"\b(?:coppa\s+del\s+mondo\s+di\s+)?ciclo[\s-]*cross\b|\bcyclo[\s-]*cross(?:\s+world\s+cup)?\b", "Coppa del Mondo di Ciclocross"),
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"), (r"\bunited\s+cup\b", "United Cup"),
    (r"\bnext\s+gen\s+atp\s+finals\b", "Next Gen ATP Finals"), (r"\batp\s+finals\b", "ATP Finals"), (r"\bwta\s+finals\b", "WTA Finals"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\b(?:the\s+masters|masters\s+tournament)\b", "The Masters"), (r"\bpga\s+championship\b", "PGA Championship"),
    (r"\b(?:the\s+open(?:\s+championship)?|british\s+open)\b", "The Open Championship"), (r"\bryder\s+cup\b", "Ryder Cup"),
    (r"\bisu\s+(?:speed\s+skating|short\s+track|figure\s+skating)?\s*world\s*cup\b|\b(?:speed\s+skating|short\s+track|ski|alpine|biathlon|snowboard|freestyle|luge|bobsleigh|skeleton|fencing|issf|shooting)\s+world\s+cup\b", "Coppa del Mondo"),
    (r"\b(?:mondiali|world\s+cup|copa\s+(?:del\s+)?mundo|coppa\s+del\s+mondo|cto\.?\s*mundo)[^.\n]{0,30}(?:under\s*17|u-?17|sub[-\s]?17)|\bfifa\s+u-?17\b", "Mondiali Under 17"),
    (r"\b(?:mondiali|world\s+cup|coppa\s+del\s+mondo)[^.\n]{0,30}(?:under\s*20|u-?20|sub[-\s]?20)|\bfifa\s+u-?20\b", "Mondiali Under 20"),
    (r"\b(?:champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl)\b", "Champions Hockey League"),
    (r"\bfivb[^.\n]{0,25}(?:club\s+world|kul[üu]pler)|\bclub\s+world\s+championship|\bmundial\s+(?:de\s+)?clubes|\bmondiale\s+per\s+club|\bms\s+klub[ůu]\b|\b(?:kad[ıi]nlar\s+)?d[üu]nya\s+kul[üu]pler\s+[şs]ampiyonas[ıi]\b", "Mondiale per Club"),
    (r"\bbasketball\s+champions\s+league\b|\bbcl\b", "Basketball Champions League"),
    (r"\bcev\s+cup\b|\bcoppa\s+cev\b|\bpuchar\s+cev\b|\bpokal\s+cev\b", "CEV Cup"),
    (r"\bcev\s+challenge\s+cup\b", "CEV Challenge Cup"),
    (r"\beuropa\s+(?:e|and|&)\s+conference\s+league\b", "Europa & Conference League"),
    (r"\b(?:machineseeker\s+|delo\s+|ehf\s+|cev\s+)?champions\s+league\b|\bligue\s+des\s+champions\b|\bchampions\s+v[ôo]lei\b|\bliga\s+dos\s+campe[õo]es(?:\s+de\s+v[ôo]lei)?|liga\s+campionilor|liga\s+mistr[ůu]|liga\s+prvaka|liga\s+[šs]ampiona|liga\s+mistrz[óo]w|лига\s+чемпионов|\bлч\b", "Champions League"),
    (r"\b(?:uefa\s+|ehf\s+)?europa\s+league\b|\bligue\s+europa(?!\s+conf)\b|\b(?:ehf\s+)?european\s+league\b|e[uv]ropska\s+liga|liga\s+europy|лига\s+европы|\bле\b", "Europa League"),
    (r"\b(?:ehf\s+)?european\s+cup\b|\bkup\s+evrope\b|\beuropapokal\b", "European Cup"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b|\bligue\s+(?:europa\s+)?conf[eé]rence\b|konferencijska\s+liga|liga\s+konferencija|liga\s+konferencji|лига\s+конференций|\bлк\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b|liga\s+nacija|liga\s+narod[óo]w|лига\s+наций", "Nations League"),
    (r"\b(?:urc|united\s+rugby\s+championship)\b", "United Rugby Championship"), (r"\b(?:investec\s+champions|champions\s+cup)\b", "Champions Cup"),
    (r"\b(?:epcr\s+challenge|challenge\s+cup)\b", "Challenge Cup"), (r"\btop\s*14\b", "Top 14"), (r"\b(?:gallagher\s+)?premiership\s+rugby\b", "Premiership Rugby"),
    (r"\bserie\s*a\s*[eé]lite\b", "Serie A Élite"),
    (r"\bliga\s+endesa\b|\bliga\s+acb\b|\bacb\b", "Liga Endesa"),
    (r"\b(?:scottish\s+premiership|william\s+hill\s+premiership|cinch\s+premiership|campionato\s+scozzese|campeonato\s+escoc[êe]s)\b", "Scottish Premiership"),
    (r"\bsuper\s+league\s*2\b", "Super League 2 (Grecia)"),
    (r"\bgreek\s+cup\b|\bcoppa\s+di\s+grecia\b|\bkypello\s+elladas\b", "Coppa di Grecia"),
    (r"\bvolley\s+league\b", "Volley League (Grecia)"),
    (r"\bstoiximan\s+gbl\b|\bgreek\s+basket\s+league\b|\ba1\s+ethniki\b", "Basket League GBL (Grecia)"),
    (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1?\s+maschile\b", "SuperLega"), (r"\bsuper\s*lega\b", "SuperLega"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bserie\s*a\b|\bcampeonato\s+italiano\b|\b(?:talijanska|italijanska)\s+liga\b|\bliga\s+w[łl]oska\b|серия\s+а|campionatul\s+italiei", "Serie A"),
    (r"\bcoppa\s+italia\b|\bcopa\s+da\s+it[áa]lia\b|\bkup\s+italije\b|кубок\s+италии", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|\bcampeonato\s+alem[ãa]o\b|\b(?:nema[čc]ka|njema[čc]ka)\s+liga\b|бундеслига\w*", "Bundesliga"), (r"\bdfb[-\s]*pokal\b|\bcopa\s+da\s+alemanha\b|\bkup\s+nema[čc]ke\b", "Coppa di Germania"),
    (r"\bla\s*liga\b|\bcampeonato\s+espanhol\b|\b[šs]pan(?:sk|jolsk)a\s+liga\b|\bliga\s+hiszpa[ńn]ska\b|ла\s+лига\w*", "LaLiga"),
    (r"\bpremier\s+league\b|\bcampeonato\s+ingl[êe]s\b|\bengleska\s+liga\b|\bliga\s+angielska\b|\bапл\b|чемпионат\s+англии", "Premier League"),
    (r"\bfa\s+cup\b|\bfa\s+kup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"), (r"\bcopa\s+del\s+rey\b|\bcopa\s+do\s+rei\b|\bkup\s+(?:kralja|[šs]panije)\b|кубок\s+испании", "Coppa del Re"),
    (r"\bligue\s*1\b|\bcampeonato\s+franc[êe]s\b|\bfrancuska\s+liga\b|\bliga\s+francuska\b|лига\s+1", "Ligue 1"), (r"\bcoupe\s+de\s+france\b|\bcopa\s+da\s+fran[çc]a\b|\bkup\s+francuske\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b|\bcampeonato\s+portugu[êe]s\b", "Liga Portugal"), (r"\bta[çc]a\s+de\s+portugal\b", "Coppa di Portogallo"),
    (r"\beredivisie\b|\bcampeonato\s+holand[êe]s\b", "Eredivisie"), (r"\bknvb\s+(?:beker|cup)\b", "Coppa d'Olanda"),
    (r"\bjupiler\b|\bcampeonato\s+belga\b", "Campionato Belga"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b|\bcampeonato\s+turco\b", "Campionato Turco"), (r"\bt[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\bliga\s+profesional\b|\bcampionato\s+argentino\b|\bcampeonato\s+argentino\b", "Campionato Argentino"), (r"\bcopa\s+argentina\b", "Coppa d'Argentina"),
    (r"\bbrasileir[ãa]o\b", "Brasileirão"), (r"\bcopa\s+do\s+brasil\b", "Coppa del Brasile"),
    (r"\blibertadores\b|кубок\s+либертадорес", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bqualificazioni\s+mondial\w*|\beliminatorias?\b|\bworld\s+cup\s+qual\w*", "Qualificazioni Mondiali"),
    (r"\b(?:fifa\s+)?(?:intercontinental\s+cup|challenger\s+cup|derby\s+of\s+the\s+americas)\b", "FIFA Intercontinental Cup"),
    (r"\bformula\s*e\b|\be-?prix\b", "Formula E"), (r"\bformula\s*1\b|\bf1\b|формула[\s-]?1", "Formula 1"), (r"\bmotogp\b|мотогп", "MotoGP"), (r"\bmoto3\b", "Moto3"),
    (r"\bnfl\b|нфл", "NFL"), (r"\bnba\b|нба", "NBA"), (r"\b(?:nhl|lnh)\b|нхл", "NHL"), (r"\bnbb\b", "NBB Brasile"),
    (r"\beurolega\b|\beuroleague\b|\bevroliga\b|\b(?:thy\s+)?avrupa\s+ligi\b|евролига", "Eurolega"), (r"\beurocup\b", "Eurocup"),
    (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:ehf\s+euro|handball-?em|h[åa]ndbold-?em|ep\s+(?:u\s+)?rukomet\w*|evropsko\s+prvenstvo|europsko\s+prvenstvo|european\s+(?:women'?s\s+|men'?s\s+)?handball\s+championship|european\s+championships?|campionati\s+europei|europei|campeonato\s+(?:de\s+)?europa|mistrzostwa\s+europy)\b", "Europei"),
    (r"\b(?:ihf\s+world|world\s+championships?|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei]|mundial|svjetsko\s+prvenstvo|svetsko\s+prvenstvo)\b", "Mondiali"),
    (r"\bчемпионат\s+азии\b", "Campionati Asiatici"),
    (r"\b(?:coppa\s+del\s+mondo|weltcup|coupe\s+du\s+monde|world\s+cup)\b|кубок\s+мира|puchar\s+[śs]wiata|pucharu\s+[śs]wiata|sv[ěe]tov[ýy]\s+poh[áa]r", "Coppa del Mondo"),
]


def _exp_map(groups):
    return {k: v for v, ks in groups.items() for k in ks}


SQUADRE_IT = _exp_map({
    "Germania": ["germany", "deutschland", "allemagne", "alemanha", "alemania", "německo", "nemecko", "niemcy", "germania", "nemačka", "nemacka", "njemačka", "njemacka", "γερμανία", "németország"],
    "Spagna": ["spain", "spanien", "espagne", "espanha", "espana", "españa", "španělsko", "hiszpania", "spania", "španija", "spanija", "ισπανία", "spanyolország", "španjolska"],
    "Francia": ["france", "frankreich", "franca", "frança", "francie", "francja", "franta", "franța", "francija", "γαλλία", "franciaország", "francuska", "frankrig"],
    "Inghilterra": ["england", "angleterre", "inglaterra", "anglia", "engleska", "eng"],
    "Italia": ["italy", "italien", "italie", "itália", "itálie", "włochy", "ιταλία", "olaszország", "italija"],
    "Olanda": ["netherlands", "niederlande", "pays-bas", "holanda", "holland", "nizozemsko", "holandia", "paesi bassi", "olanda", "holandija", "nizozemska", "tarile de jos", "țările de jos", "ολλανδία", "hollandia", "países baixos", "paises baixos"],
    "Belgio": ["belgium", "belgien", "belgique", "belgica", "bélgica", "belgia", "belgija"],
    "Svizzera": ["switzerland", "schweiz", "suisse", "suica", "suíça", "švýcarsko", "elvetia", "elveția", "švajcarska", "svajcarska", "švicarska", "svicarska", "ελβετία", "svájc", "szwajcaria"],
    "Portogallo": ["portugal", "portugalia", "portugalija", "πορτογαλία", "portugália"],
    "Austria": ["austria", "áustria", "österreich", "autriche", "rakousko", "austrija", "αυστρία", "ausztria"],
    "Turchia": ["turkey", "türkiye", "turkiye", "türkei", "turquia", "turquía", "turecko", "turcja", "turcia", "turska", "τουρκία", "törökország"],
    "Polonia": ["poland", "polen", "pologne", "polônia", "polónia", "polonia", "polsko", "polska", "poljska", "πολωνία", "lengyelország"],
    "Svezia": ["sweden", "schweden", "sverige", "suécia", "suecia", "švédsko", "szwecja", "suedia", "švedska", "svedska", "σουηδία", "svédország"],
    "Norvegia": ["norway", "norwegen", "norge", "noruega", "norsko", "norvegia", "norveška", "norveska", "νορβηγία", "norvégia"],
    "Danimarca": ["denmark", "dänemark", "danmark", "dinamarca", "dánsko", "dania", "danemarca", "danska", "δανία", "dánia"],
    "Finlandia": ["finland", "finnland", "suomi", "finsko", "finlanda", "finska"],
    "Scozia": ["scotland", "schottland", "écosse", "escócia", "szkocja", "škotska", "skotska", "sco"],
    "Galles": ["wales", "vels"],
    "Irlanda": ["ireland", "irland", "irlandia", "irska", "ire"],
    "Rep. Ceca": ["czech republic", "czechia", "tschechien", "república tcheca", "česko", "češka", "ceska", "chéquia", "cehia", "csehország"],
    "Ungheria": ["hungary", "ungarn", "magyarország", "hungria", "hungría", "maďarsko", "węgry", "ungaria", "mađarska", "madjarska", "madarska", "ουγγαρία"],
    "Croazia": ["croatia", "kroatien", "croácia", "hrvatska", "chorvatsko", "chorwacja", "κροατία", "horvátország"],
    "Serbia": ["serbia", "serbien", "srbija", "sérvia", "srbsko", "σερβία", "szerbia"],
    "Grecia": ["greece", "griechenland", "grécia", "grecia", "grčka", "grcka", "ελλάδα", "görögország"],
    "Slovacchia": ["slovakia", "slovensko", "eslováquia", "eslovaquia", "slovacia", "slovačka", "slovacka", "szlovákia"],
    "Romania": ["romenia", "roménia", "românia", "rumunia", "rumunija", "rumunjska", "ρουμανία", "románia", "rumänien", "rumunsko"],
    "Slovenia": ["eslovénia", "eslovenia", "slowenien", "słowenia", "σλοβενία", "szlovénia", "slovenija"],
    "Montenegro": ["μαυροβούνιο", "muntenegru", "crna gora", "montenegru", "montenegró", "černá hora", "cerna hora"],
    "Islanda": ["islândia", "islandia", "island", "islande", "islanda", "ισλανδία", "izland"],
    "Ucraina": ["ucrânia", "ucrania", "ukraine", "ukraina", "ukrajina", "ουκρανία", "ukrajna"],
    "Macedonia del Nord": ["north macedonia", "macedónia do norte", "macedonia de nord", "severna makedonija", "sjeverna makedonija"],
    "Isole Faroe": ["faroe islands", "ilhas faroé", "ilhas faroe", "faroe", "feröer", "wyspy owcze", "farska ostrva", "farski otoci"],
    "Egitto": ["egypt", "egipat", "ägypten", "egipto", "égypte"],
    "Tunisia": ["tunisia", "tunis", "tunisie", "tunesien"],
    "Algeria": ["algeria", "alžir", "alzir", "algérie"],
    "Angola": ["angola"],
    "Brasile": ["brazil", "brasil", "brasilien", "brésil"],
    "Stati Uniti": ["united states", "usa", "etats-unis", "etats unis", "états-unis", "sad"],
    "Messico": ["mexico", "méxico", "meksiko"],
    "Giamaica": ["jamaica"],
    "Giappone": ["japan", "japão"],
    "Corea del Sud": ["south korea", "južna koreja", "juzna koreja"],
    "Cina": ["china", "kina"],
    "Gran Bretagna": ["great britain", "velika britanija"],
    "Sudafrica": ["sa", "rsa", "south africa", "južna afrika"],
    "Bangladesh": ["ban"], "India": ["ind"], "Australia": ["aus"],
    "Nuova Zelanda": ["nz", "nzl", "new zealand", "novi zeland"], "Pakistan": ["pak"], "Sri Lanka": ["sl"], "West Indies": ["wi"], "Afghanistan": ["afg"], "Zimbabwe": ["zim"],
    "Emirati Arabi Uniti": ["uae", "united arab emirates", "emirati arabi"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "fc bayern münchen", "bayern de munique", "b. munique", "munique", "bajern", "fcb"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "bayer leverkusen", "b04"],
    "Schalke 04": ["s04", "fc schalke 04", "schalke 04", "schalke", "šalke 04"],
    "Lipsia": ["rb leipzig", "rb lipsk", "rbl", "lajpcig"],
    "Stoccarda": ["vfb stuttgart", "estugarda", "štutgart"],
    "Borussia Dortmund": ["bvb", "borusija dortmund"],
    "Eintracht Francoforte": ["eintracht frankfurt", "ajntraht", "sge"],
    "Colonia": ["1. fc köln", "1. fc koln", "fc cologne", "keln", "koe"],
    "Friburgo": ["sc freiburg", "frajburg", "scf", "fribourg-gotteron"],
    "Magonza": ["1. fsv mainz 05", "fsv mainz 05", "mainz 05", "mainz", "majnc", "m05"],
    "Werder Brema": ["sv werder bremen", "werder bremen", "svw"],
    "Union Berlino": ["1. fc union berlin", "union berlin", "fcu"],
    "Borussia M'gladbach": ["borussia mönchengladbach", "borussia monchengladbach", "bmg"],
    "Augusta": ["fc augsburg", "fca"],
    "Amburgo": ["hamburger sv", "hamburg sv", "hsv"],
    "St. Pauli": ["fc st. pauli"],
    "Paderborn": ["sc paderborn", "sc paderborn 07", "paderborn 07", "scp"],
    "Barcellona": ["fc barcelona", "barcelona", "barca", "barça", "barselona"],
    "Real Madrid": ["real madryt", "real madryt cf"],
    "Real Zaragoza": ["real zaragoza", "zaragoza", "saragozza", "real saragosa"],
    "Real Sociedad": ["real sociedad", "real sosijedad"],
    "Alavés": ["deportivo alavés", "deportivo alaves", "alavés", "alaves"],
    "Atlético Madrid": ["atlético madrid", "atletico madrid", "atlético de madrid", "atletico de madrid", "at. madrid", "atletiko madrid"],
    "Siviglia": ["sevilla fc", "sevilla", "sevilha", "sevilja"],
    "Athletic Bilbao": ["athletic club", "ath. bilbao", "athletic bilbao", "atletik bilbao"],
    "Betis Siviglia": ["real betis", "betis séville", "betis seville"],
    "Celta Vigo": ["rc celta", "selta", "celta de vigo"],
    "Villarreal": ["villareal", "villarreal cf", "viljareal"],
    "Getafe": ["hetafe"],
    "Valencia": ["valensiya", "valencia basket", "valensija"],
    "Andorra": ["morabanc andorra", "bc andorra"],
    "Girona": ["basquet girona", "fiatc girona", "đirona"],
    "Coruña": ["leyma coruña", "leyma coruna"],
    "Lleida": ["força lleida", "forca lleida", "icg força lleida"],
    "PSG": ["paris saint-germain", "paris sg", "paris saint - germain", "paris-sg", "psž"],
    "Paris": ["paris basketball", "pariz"],
    "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille", "marselha", "olympique marsylia", "marsej"],
    "Lione": ["olympique lyonnais", "lyon", "lion"],
    "Strasburgo": ["rc strasbourg alsace", "strasbourg", "strazbur"],
    "Nizza": ["ogc nice", "nice", "nica"],
    "Lilla": ["losc lille", "lille", "losc", "lil"],
    "Tolosa": ["toulouse fc", "toulouse", "tuluz"],
    "Auxerre": ["aj auxerre", "auxerre"],
    "Gent": ["la gantoise", "kaa gent", "k.a.a. gent", "gantoise", "gent", "γάνδη"],
    "ASVEL Lyon-Villeurbanne": ["asvel", "ldlc asvel", "asvel lyon-villeurbanne", "asvel lyon villeurbanne", "asvel lyon", "ldlc asvel villeurbanne"],
    "Salon Vilpas": ["salon vilpas", "vilpas", "vilpas vikings", "salon vilpas vikings", "σαλόν βίλπας", "σαλον βιλπας"],
    "AEK": ["aek", "aek athens", "aek bc", "aek betsson", "aek betsson bc", "αεκ"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale", "inter milano"],
    "Milan": ["ac milan"], "Roma": ["as roma"], "Napoli": ["ssc napoli", "naples"], "Lazio": ["ss lazio", "lacio"],
    "Fiorentina": ["acf fiorentina"], "Verona": ["hellas verona", "rana verona"], "Parma": ["parma calcio 1913"],
    "Lecce": ["us lecce", "leče"], "Bologna": ["bologna fc", "bolonja"], "Genoa": ["genoa cfc", "genoa 1893", "janov", "đenova"],
    "Torino": ["torino fc", "ac torino", "fc torino"], "Juventus": ["juventus torino", "fc juventus"],
    "Venezia": ["venetsiya", "venezia fc", "venecija"], "Como": ["como 1907", "côme", "komo"], "Cremonese": ["us cremonese", "kremoneze"],
    "Udinese": ["udinese calcio", "udineze"], "Cagliari": ["cagliari calcio", "kaljari"], "Atalanta": ["atalanta bc"],
    "Virtus Bologna": ["virtus olidata bologna", "virtus segafredo bologna"],
    "Olimpia Milano": ["ea7 emporio armani milan", "armani milano", "olimpia milano"],
    "Sporting Lisbona": ["sporting cp", "sporting club portugal", "sporting lisboa"],
    "Benfica": ["sl benfica", "benfika"], "Porto": ["fc porto"], "Estoril": ["estoril praia"],
    "Académico de Viseu": ["académico viseu", "academico viseu", "academico de viseu"],
    "Vitória Guimarães": ["vitória guimarães", "vitoria guimaraes", "vitória de guimarães", "vitoria de guimaraes", "vitória sc", "vitoria sc"],
    "Union St.-Gilloise": ["union st.-gilloise", "union st. gilloise", "union saint-gilloise", "les saint-gillois", "les saint gillois", "royale union saint-gilloise"],
    "Sint-Truiden": ["saint-trond", "st. truiden", "sint-truidense"],
    "Ajax": ["afc ajax", "ajax amsterdam", "ajax amterdam", "ajaks"], "PSV": ["psv eindhoven"], "Feyenoord": ["feyenoord rotterdam", "fejenord"],
    "Copenaghen": ["f.c. københavn", "fc kobenhavn", "københavn"],
    "Stella Rossa": ["crvena zvezda", "red star belgrade", "crvena zvezda meridianbet", "crvena zvezda meridianbet belgrade", "kk crvena zvezda"],
    "Partizan": ["partizan mozzart bet belgrade", "partizan belgrade"],
    "Slavia Praga": ["sk slavia praha", "slavia praha"],
    "Sparta Praga": ["ac sparta praha", "sparta praha", "hc sparta praha"], "Dinamo Zagabria": ["gnk dinamo zagreb", "dinamo zagreb"],
    "Dinamo Bucarest": ["dinamo bucaresti", "dinamo bucurești", "dinamo bucuresti", "cs dinamo bucuresti"],
    "Shakhtar Donetsk": ["szachtar donieck", "sahtior donetk", "sahtar", "chakhtior donetsk"], "Slovan Bratislava": ["slovan bratysława", "slovan"],
    "Galatasaray": ["galatasaray madeş", "galatasaray hdi sigorta", "galatasaraj"],
    "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor", "panathinaikos aktor athens", "panatinaikos"],
    "Olympiacos": ["olympiacos piraeus", "olympiacos s.f.p", "olympiacos sfp", "olimpijakos"],
    "Anadolu Efes": ["anadolu efes istanbul", "anadolu efes", "anadoloy efes", "anadolou efes", "efes"],
    "Türk Telekom": ["turk telekom ankara", "türk telekom ankara", "turk telekom", "tourk telekom", "türk telekom"],
    "Fenerbahçe": ["fenerbahce tarkin istanbul", "fenerbahce beko istanbul", "fenerbahce beko", "fenerbahce", "fenerbahçe", "fenerbahče"],
    "Hapoel Tel Aviv": ["hapoel ibi tel aviv", "l'hapoël tel-aviv", "hapoel tel-aviv", "hapoel tel aviv"],
    "Maccabi Tel Aviv": ["maccabi rapyd tel aviv", "maccabi tel-aviv", "maccabi tel aviv", "makabi tel aviv"],
    "Dubai Basketball": ["dubai", "bc dubai", "dubai basketball"],
    "Besiktas": ["besiktas fuzul", "besiktas gain", "besiktas", "bešiktaš"],
    "Tottenham": ["tottenham hotspur", "totenhem"], "Wolverhampton": ["wolverhampton wanderers", "vulverhempton"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd", "mančester junajted"], "Manchester City": ["man. city", "man city", "mančester siti"],
    "Newcastle": ["newcastle united", "njukasl"], "West Ham": ["west ham united", "vest hem"], "Brighton": ["brighton & hove albion", "brajton"], "Bournemouth": ["afc bournemouth", "bornmut"],
    "St. Louis Blues": ["st. louis blues"], "ZSC Lions Zurigo": ["zsc lions"], "Losanna": ["lausanne hc"], "Lugano": ["hc lugano"],
    "Zugo": ["ev zug"], "Berna": ["sc bern"], "Ginevra Servette": ["geneve-servette"],
    "Eisbären Berlino": ["eisbaren berlin"], "Red Bull Monaco": ["red bull munich"], "Red Bull Salisburgo": ["red bull salzburg"],
    "Klagenfurt": ["ec kac"], "Pardubice": ["hc dynamo pardubice"], "Kometa Brno": ["kometa brno"], "Třinec": ["ocelari trinec"],
    "Frölunda": ["frolunda"], "Luleå": ["lulea"], "Färjestad": ["farjestad"], "Füchse Berlino": ["fusche berlino", "fuchse berlino", "füsche berlino"],
    "Atletico Paso": ["atl. paso", "atl paso"], "Zebre": ["zebre parma"], "Benetton Treviso": ["benetton rugby", "benetton"],
    "Petrarca Padova": ["petrarca rugby", "petrarca padova", "petrarca"], "Rugby Rovigo": ["femi cz rugby rovigo", "femi-cz rugby rovigo", "femi cz rovigo", "rugby rovigo", "rovigo"],
    "Rugby Viadana": ["rugby viadana 1970", "rugby viadana", "viadana"], "Valorugby Emilia": ["valorugby emilia", "valorugby"],
    "Fiamme Oro": ["fiamme oro rugby", "fiamme oro"], "Rugby Colorno": ["rugby colorno", "colorno"],
    "Mogliano Veneto": ["mogliano veneto rugby", "mogliano"], "Lyons Piacenza": ["sitav rugby lyons", "sitav lyons", "lyons piacenza"],
    "Rangers Vicenza": ["rangers rugby vicenza", "rangers vicenza", "vicenza"], "Biella Rugby": ["biella rugby", "biella"], "Rugby Parabiago": ["rugby parabiago", "parabiago"],
    "Bordeaux-Bègles": ["ubb", "union bordeaux-bègles", "bordeaux begles", "bordeaux-bègles"],
    "Stormers": ["dhl stormers", "stormers"],
    "Pau": ["section paloise", "pau"],
    "Stade Français": ["stade francais paris", "stade francais", "stade français"],
    "Tortona": ["derthona", "bertram derthona"], "Civitanova": ["cucine lube civitanova", "lube civitanova", "lube j.p. myne civitanova", "lube j.p. mynè civitanova", "lube"],
    "Trento": ["itas trentino", "trentino", "trentino itas", "dolomiti energia trentino"],
    "Milano": ["numia vero volley milano", "vero volley milano", "allianz milano"],
    "Conegliano": ["prosecco doc imoco conegliano", "imoco conegliano"], "Scandicci": ["savino del bene scandicci"],
    "Novara": ["igor gorgonzola novara"], "Busto Arsizio": ["eurotek uyba busto arsizio", "uyba busto arsizio"],
    "Perugia": ["sir susa vim perugia", "sir susa scai perugia"], "Modena": ["valsa group modena"], "Piacenza": ["gas sales bluenergy piacenza", "gas sales piacenza"],
    "OK Štip": ["stip", "štip", "ok stip", "ok štip", "ok stip ugd", "ok štip ugd"],
    "Eczacıbaşı": ["ezcacibasi peron istanbul", "eczacibasi peron istanbul", "eczacibasi dynavit", "eczacıbaşı", "eczacibasi"],
    "VakıfBank": ["vakifbank", "vakifbank sk istanbul", "vakıfbank"],
    "Al Ahly": ["eal ahly", "al-ahly", "al ahly sc"],
    "Alianza Lima": ["club alianza", "alianza lima"],
    "SESI Bauru": ["sesi volei bauru", "sesi bauru", "bauru"],
    "Zhetysu": ["žetysu vc taldykorgan", "zhetysu vc taldykorgan", "žetysu", "zhetysu"],
    "Karlovarsko": ["vk čez karlovarsko", "vk cez karlovarsko"],
    "Lietkabelis": ["7bet-lietkabelis panevezys", "7bet lietkabelis", "lietkabelis panevezys", "lietkabelis"],
    "Slask Wroclaw": ["wks slask wroclaw", "slask wroclaw", "śląsk wrocław"],
    "Cluj-Napoca": ["u-bt cluj-napoca", "u bt cluj napoca", "cluj-napoca", "cluj"],
    "Baskonia": ["baskonia", "saski baskonia", "cazoo baskonia", "td systems baskonia", "kosner baskonia vitoria-gasteiz", "baskonia vitoria-gasteiz"],
    "Zalgiris": ["zalgiris", "žalgiris", "zalgiris kaunas", "žalgiris kaunas"],
    "PAOK": ["paok f&u", "paok mateco", "paok saloniki"],
    "AE Larisa": ["ael", "ael larissa", "larisa", "ae larisa"],
    "Apollon Kalamarias": ["apollon kalamaria"],
})

# === dati_tv.py — PARTE 4 DI 4 ===

CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ј": "j", "љ": "lj", "њ": "nj", "ћ": "c", "џ": "dz", "ђ": "dj",
}

GRE_MAP = {
    "α": "a", "ά": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "έ": "e", "ζ": "z", "η": "i", "ή": "i",
    "θ": "th", "ι": "i", "ί": "i", "ϊ": "i", "ΐ": "i", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "x",
    "ο": "o", "ό": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "y", "ύ": "y", "ϋ": "y",
    "ΰ": "y", "φ": "f", "χ": "ch", "ψ": "ps", "ω": "o", "ώ": "o",
}

GRE_PHRASES_IT = [
    (r"\(\s*[\u0396\u03b6\u0395\u03b5]\s*\)", ""),
    (r"\b(?:ζωντανά|ζωντανή\s+μετάδοση|απευθείας(?:\s+μετάδοση)?|μαγνητοσκόπηση|αγώνας)\b", ""),
    (r"\b(?:χάντμπολ|χειροσφαίριση)\b", "Pallamano"), (r"\bποδόσφαιρο\b", "Calcio"), (r"\bμπάσκετ|καλαθοσφαίριση\b", "Basket"),
    (r"\bβόλεϊ|πετοσφαίριση\b", "Pallavolo"), (r"\bτένις|αντισφαίριση\b", "Tennis"), (r"\bυδατοσφαίριση\b|\bπόλο\b", "Pallanuoto"),
    (r"\bγυναικών\b", "Donne"), (r"\bανδρών\b", "Uomini"), (r"\b(\d{1,2})η\s+αγωνιστική\b", r"\1ª Giornata"),
    (r"\bφάση\s+(?:των\s+)?ομίλων\b", "Fase a gironi"), (r"\bτελικ[όά][ί]?\b", "Finale"), (r"\bημιτελικ[όά][ί]?\b", "Semifinale"), (r"\bπροημιτελικ[όά][ί]?\b", "Quarti di finale"),
    (r"\bκύπελλο\s+ελλάδας\b", "Coppa di Grecia"), (r"\bκύπελλο\s+ισπανίας\b", "Coppa del Re"), (r"\bκύπελλο\s+ιταλίας\b", "Coppa Italia"),
    (r"\bκύπελλο\s+αγγλίας\b", "FA Cup"), (r"\bκύπελλο\s+γερμανίας\b", "Coppa di Germania"), (r"\bκύπελλο\s+γαλλίας\b", "Coppa di Francia"),
    (r"\bπρέμιερ\s+λιγκ\b", "Premier League"), (r"\bλα\s+λίγκα\b", "LaLiga"), (r"\bμπουντεσλίγκα\b", "Bundesliga"), (r"\bσέριε\s+α\b", "Serie A"), (r"\bλιγκ\s+1\b", "Ligue 1"),
    (r"\bτσάμπιονς\s+λιγκ\b", "Champions League"), (r"\bγιουρόπα\s+λιγκ\b", "Europa League"), (r"\bκόνφερανς\s+λιγκ\b", "Conference League"), (r"\bευρωλίγκα\b", "Eurolega"),
    (r"\bσούπερ\s+λιγκ\s*2\b", "Super League 2 (Grecia)"), (r"\bσούπερ\s+λιγκ\b", "Super League (Grecia)"),
    (r"\bευρωπαϊκό\s+(?:πρωτάθλημα|κύπελλο)\b", "Europei"), (r"\bπαγκόσμιο\s+(?:πρωτάθλημα|κύπελλο)\b", "Mondiali"),
    (r"\bελλάδα\b", "Grecia"), (r"\bδανία\b", "Danimarca"), (r"\bισπανία\b", "Spagna"), (r"\bγαλλία\b", "Francia"),
    (r"\bγερμανία\b", "Germania"), (r"\bιταλία\b", "Italia"), (r"\bτουρκία\b", "Turchia"), (r"\bουγγαρία\b", "Ungheria"),
    (r"\bπολωνία\b", "Polonia"), (r"\bουκρανία\b", "Ucraina"), (r"\bσλοβενία\b", "Slovenia"), (r"\bμαυροβούνιο\b", "Montenegro"),
    (r"\bισλανδία\b", "Islanda"), (r"\bσουηδία\b", "Svezia"), (r"\bνορβηγία\b", "Norvegia"), (r"\bκροατία\b", "Croazia"),
    (r"\bσερβία\b", "Serbia"), (r"\bρουμανία\b", "Romania"), (r"\bολλανδία\b", "Olanda"), (r"\bπορτογαλία\b", "Portogallo"),
    (r"\bσαλ[όο]ν\s+β[ίι]λπας\b", "Salon Vilpas"), (r"\bγ[άα]νδη\b", "Gent"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"), (r"\bαεκ\b", "AEK"), (r"\bπαοκ\b", "PAOK"),
    (r"\bαπόλλων\s+καλαμαριάς\b", "Apollon Kalamarias"), (r"\bαελ\b", "AE Larisa"), (r"\bπανιώνιος\b", "Panionios"),
    (r"\bελλάς\s+σύρου\b", "Ellas Syrou"), (r"\bηρακλής\b", "Iraklis"), (r"\bκαλαμάτα\b", "Kalamata"), (r"\bμίλων\b", "Milon"),
    (r"\bφοίνικας\s+σύρου\b", "Foinikas Syrou"), (r"\bκηφισιά\b", "Kifisia"), (r"\bπεριστέρι\b", "Peristeri"), (r"\bπρομηθέας\b", "Promitheas"), (r"\bάρης\b", "Aris"),
    (r"\bαναντολού\s+εφές\b", "Anadolu Efes"), (r"\bτουρκ\s+τέλεκομ\b", "Türk Telekom"), (r"\bφενερμπαχτσέ\b", "Fenerbahçe"), (r"\bγαλατασαρ[άα][ϊι]\b", "Galatasaray"),
    (r"\bάρσεναλ\b", "Arsenal"), (r"\bλίβερπουλ\b", "Liverpool"), (r"\bμάντσεστερ\s+σίτι\b", "Manchester City"), (r"\bμάντσεστερ\s+γιουνάιτεντ\b", "Manchester Utd"),
    (r"\bτσέλσι\b", "Chelsea"), (r"\bτότεναμ\b", "Tottenham"), (r"\bγουλβς\b", "Wolverhampton"), (r"\bνιουκάστλ\b", "Newcastle"),
    (r"\bμπράιτον\b", "Brighton"), (r"\bάστο[νμ]\s+βίλα\b", "Aston Villa"), (r"\bγου[έε]στ\s+χαμ\b", "West Ham"),
    (r"\bρεάλ\s+μαδρίτης\b", "Real Madrid"), (r"\bμπαρτσελόνα\b", "Barcellona"), (r"\bατλέτικο\s+μαδρίτης\b", "Atlético Madrid"),
    (r"\bμπ[έε]τις\b", "Betis Siviglia"), (r"\bσεβ[ίι]λλη\b", "Siviglia"), (r"\bβιγιαρε[άα]λ\b", "Villarreal"), (r"\bβαλένθια\b", "Valencia"),
    (r"\bγιρ[όο]να\b", "Girona"), (r"\bσοσιεδ[άα]δ\b", "Real Sociedad"), (r"\bσαραγ[όο]σα\b", "Real Zaragoza"),
    (r"\bμπάγερν(?:\s+μονάχου)?\b", "Bayern Monaco"), (r"\bντόρτμουντ\b", "Borussia Dortmund"), (r"\bλεβερκούζεν\b", "Bayer Leverkusen"),
    (r"\bστουτγκ[άα]ρδη\b", "Stoccarda"), (r"\bλειψ[ίι]α\b", "Lipsia"),
    (r"\bίντερ\b", "Inter"), (r"\bμίλαν\b", "Milan"), (r"\bγιουβέντους\b", "Juventus"), (r"\bνάπολι\b", "Napoli"),
    (r"\bρόμα\b", "Roma"), (r"\bλάτσιο\b", "Lazio"), (r"\bαταλάντα\b", "Atalanta"), (r"\bφιορεντίνα\b", "Fiorentina"), (r"\bμπολόνια\b", "Bologna"), (r"\bπαλ[έε]ρμο\b", "Palermo"),
    (r"\bπαρί\s+σεν\s+ζερμέν\b", "PSG"), (r"\bλι[όο]ν\b", "Lione"), (r"\bμαρσ[έε]ιγ\b", "Marsiglia"), (r"\bμον[αά]κο\b", "Monaco"), (r"\bλιλ\b", "Lilla"),
    (r"\bπόρτο\b", "Porto"), (r"\bμπενφίκα\b", "Benfica"), (r"\bσπόρτινγκ\b", "Sporting Lisbona"), (r"\bάγιαξ\b", "Ajax"),
]

CYR_PHRASES_IT = [
    (r"\b(?:футбол|хоккей|баскетбол|волейбол|теннис|гандбол|прямой\s+эфир|пряко|на\s+живо|во\s+живо|наживо)\b\.?", ""),
    (r"\bконькобежный\s+спорт\b", "Pattinaggio di velocità"), (r"\bфигурное\s+катание\b", "Pattinaggio di figura"), (r"\bшорт-трек\b", "Short Track"),
    (r"\bлыжные\s+гонки\b", "Sci di fondo"), (r"\bгорные\s+лыжи\b", "Sci alpino"), (r"\bбиатлон\b", "Biathlon"), (r"\bвелоспорт\b", "Ciclismo"), (r"\bплавание\b", "Nuoto"),
    (r"\bкубок\s+италии\b", "Coppa Italia"), (r"\bсерия\s+а\b", "Serie A"), (r"\bчемпионат\s+англии\b|\bапл\b", "Premier League"),
    (r"\bлига\s+чемпионов\b", "Champions League"), (r"\bлига\s+европы\b", "Europa League"), (r"\bлига\s+конференций\b", "Conference League"), (r"\bлига\s+наций\b", "Nations League"),
    (r"\bэтап\s+кубка\s+мира\b|\bкубок\s+мира\b", "Coppa del Mondo"), (r"\bчемпионат\s+азии\b", "Campionati Asiatici"), (r"\bнхл\b", "NHL"), (r"\bнба\b", "NBA"),
    (r"\b1/8\s+финал\w*\b", "Ottavi di finale"), (r"\b1/4\s+финал\w*\b", "Quarti di finale"), (r"\b1/2\s+финал\w*\b", "Semifinale"), (r"\bфинал\b", "Finale"),
    (r"\bженщины\b", "Donne"), (r"\bмужчины\b", "Uomini"),
    (r"\bинтер\b", "Inter"), (r"\bдженоа\b", "Genoa"), (r"\bювентус\b", "Juventus"), (r"\bмилан\b", "Milan"), (r"\bнаполи\b", "Napoli"), (r"\bрома\b", "Roma"),
    (r"\bлацио\b", "Lazio"), (r"\bаталанта\b", "Atalanta"), (r"\bфиорентина\b", "Fiorentina"), (r"\bболонья\b", "Bologna"), (r"\bторино\b", "Torino"),
    (r"\bпарма\b", "Parma"), (r"\bлечче\b", "Lecce"), (r"\bкомо\b", "Como"), (r"\bкремонезе\b", "Cremonese"), (r"\bфрозиноне\b", "Frosinone"), (r"\bвенеция\b", "Venezia"),
    (r"\bбавария\b", "Bayern Monaco"), (r"\bборуссия\b", "Borussia"), (r"\bбайер\b", "Bayer Leverkusen"), (r"\bлейпциг\b", "Lipsia"),
    (r"\bбарселона\b", "Barcellona"), (r"\bреал\s+мадрид\b", "Real Madrid"), (r"\bатлетико\b", "Atlético Madrid"),
    (r"\bливерпуль\b", "Liverpool"), (r"\bбрентфорд\b", "Brentford"), (r"\bарсенал\b", "Arsenal"), (r"\bчелси\b", "Chelsea"),
    (r"\bманчестер\s+сити\b", "Manchester City"), (r"\bманчестер\s+юнайтед\b", "Manchester Utd"), (r"\bтоттенхэм\b", "Tottenham"), (r"\bпсж\b", "PSG"), (r"\bкайрат\b", "Kairat"),
    (r"\bиндия\b", "India"), (r"\bиталия\b", "Italia"), (r"\bкитай\b", "Cina"), (r"\bюжная\s+корея\b", "Corea del Sud"),
    (r"\bяпония\b", "Giappone"), (r"\bшвеция\b", "Svezia"), (r"\bпольша\b", "Polonia"), (r"\bгермания\b", "Germania"), (r"\bиспания\b", "Spagna"), (r"\bфранция\b", "Francia"), (r"\bанглия\b", "Inghilterra"),
]

TUR_PHRASES_IT = [
    (r"\bfivb\s+kad[ıi]nlar\s+d[üu]nya\s+kul[üu]pler\s+[şs]ampiyonas[ıi]\b|\bkad[ıi]nlar\s+d[üu]nya\s+kul[üu]pler\s+[şs]ampiyonas[ıi]\b|\bd[üu]nya\s+kul[üu]pler\s+[şs]ampiyonas[ıi]\b", "Mondiale per Club Femminile"),
    (r"\bthy\s+avrupa\s+ligi\b|\bavrupa\s+ligi\b", "Eurolega"), (r"\bvoleybol\b", "Pallavolo"), (r"\bbasketbol\b", "Basket"), (r"\bfutbol\b", "Calcio"), (r"\bhentbol\b", "Pallamano"),
    (r"\bkad[ıi]nlar\b", "Donne"), (r"\berkekler\b", "Uomini"), (r"\bcanl[ıi]\b", ""),
    (r"\byar[ıi]\s+final\b", "Semifinale"), (r"\b[çc]eyrek\s+final\b", "Quarti di finale"), (r"\bgrup\s+ma[çc][ıi]\b", "Fase a gironi"),
]

EURO_PHRASES_IT = [
    (r"\bamerican\s+football\b", "Football Americano"), (r"\bledn[íi]\s+hokej\b|\bhokej\b|\bhokej\s+na\s+lodzie\b", "Hockey su ghiaccio"),
    (r"\bh[áa]zen[áa]\b|\bh[áa]dzan[áa]\b|\brukomet\b|\bhendboll\b|\bh[åa]ndbold\b|\bhandboll\b|\bpi[łl]ka\s+r[ęe]czna\b|\bandebol\b|\bbalonmano\b", "Pallamano"),
    (r"\bfutebol\s+de\s+base\b", "Calcio Giovanile"), (r"\bfotbal\b|\bfudbal\b|\bnogomet\b|\bfutboll\w*\b|\bpi[łl]ka\s+no[żz]na\b|\bfutebol\b|\bf[úu]tbol\b|\bfu[ßs]ball\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bkosarka\b|\bbasketboll\b|\bkoszyk[óo]wka\b|\bbasket-?ball\b|\bbasquetebol\b|\bbasquete\b|\bbaloncesto\b|\bbasketbol\b|\bkrep[šs]inis\b", "Basket"),
    (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b|\bvoleybol\b|\bsiatk[óo]wka\b|\bvoleibol\b|\bv[ôo]lei\b", "Pallavolo"), (r"\bvaterpolo\b", "Pallanuoto"),
    (r"\bsportovn[íi]\s+st[řr]elb[aě]\b", "Tiro a Segno"),
    (r"\beiskunstlauf\b|\bkrasobruslen[íi]\b|\bpatinage\s+artistique\b", "Pattinaggio di figura"), (r"\beisschnelllauf\b|\brychlobruslen[íi]\b|\bpatinage\s+de\s+vitesse\b", "Pattinaggio di velocità"),
    (r"\bkurzprogramm\b", "programma corto"), (r"\bpaare\b", "coppie"), (r"\beistanz\b", "danza sul ghiaccio"),
    (r"\brhythmustanz\b", "rhythm dance"), (r"\bk[üu]rtanz\b", "free dance"), (r"\bk[üu]r\b", "programma libero"),
    (r"\bherren\b|\bm[äa]nner\b|\bmu[šs]karci\b", "uomini"), (r"\bdamen\b|\bfrauen\b|\b[žz]ene\b", "donne"),
    (r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b|\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b|\bski\s+alpin\b", "Sci Alpino"), (r"\bski\s+acrobatique\b", "Sci Freestyle"),
    (r"\bseversk[áa]\s+kombinace\b|\bcombin[ée]\s+nordique\b|\bnordische\s+kombination\b", "Combinata Nordica"),
    (r"\bskoky\s+na\s+ly[žz][íi]ch\b|\bsaut\s+[àa]\s+ski\b|\bskispringen\b", "Salto con gli Sci"), (r"\bb[ěe]h\s+na\s+ly[žz][íi]ch\b|\bski\s+de\s+fond\b|\blanglauf\b", "Sci di Fondo"),
    (r"\brennrodeln\b|\brodeln\b|\bluge\b", "Slittino"), (r"\bbobsleigh\b", "Bob"),
    (r"\bglavna\s+(?:faza|runda)\b|\bhauptrunde\b|\bzwischenrunde\b|\bmellemrunde\b|\btour\s+principal\b", "Main Round"),
    (r"\bgrupna\s+faza\b|\bvorrunde\b|\bgruppespil\b|\btour\s+pr[ée]liminaire\b|\bfaza\s+preliminar[ăa]\b", "Fase a gironi"),
    (r"\bza\s+3\.?\s*m[je]sto\b|\butakmica\s+za\s+3\.?\s*m[je]sto\b", "Finale 3° posto"), (r"\bbara[žz]\b|\bdoigravanje\b", "Playoff"),
    (r"\b(?:[ée]l[őo]\s+)?k[öo]zvet[íi]t[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\s+m[ée]rk[őo]z[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\b|\bm[ée]rk[őo]z[ée]s\b|\bcsoportm[ée]rk[őo]z[ée]s\b", ""),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b|\bna\s+[żz]ywo\b|\bu[žz]ivo\b|\bpremijera\b|\bprenos\b", ""),
    (r"\(\s*skupina\s+([a-z0-9]+)\s*\)", r"(Gruppo \1)"), (r"\bskupina\s+([a-z0-9]+)\b", r"Gruppo \1"),
    (r"\bmistrovstv[íi]\s+sv[ěe]ta\b|\bms\s+klub[ůu]\b|\bmundial\s+de\s+clubes\b", "Mondiale per Club"),
    (r"\bsvetsko\s+prvenstvo\b|\bsvjetsko\s+prvenstvo\b", "Mondiali"), (r"\bevrop?sko\s+prvenstvo\b|\beuropsko\s+prvenstvo\b", "Europei"),
    (r"\bsv[ěe]tov[ýy]\s+poh[áa]r\b|\bsp\s+ve\b", "Coppa del Mondo"), (r"\bzawody\s+pucharu\s+[śs]wiata\s+w\s+hochfilzen\b", "Coppa del Mondo Hochfilzen"),
    (r"\bzawody\s+pucharu\s+[śs]wiata\b", "Coppa del Mondo"), (r"\bzawody\s+world\s+tour\s+w\s+pekinie\b", "World Tour Pechino"),
    (r"\bsztafeta\s+kobiet\b", "Staffetta Donne"), (r"\bsztafeta\s+m[ęe][żz]czyzn\b", "Staffetta Uomini"),
    (r"\bbieg\s+na\s+dochodzenie\s+kobiet\b", "Inseguimento Donne"), (r"\bbieg\s+na\s+dochodzenie\s+m[ęe][żz]czyzn\b", "Inseguimento Uomini"),
    (r"\bbieg\s+sprinterski\s+kobiet\b", "Sprint Donne"), (r"\bbieg\s+sprinterski\s+m[ęe][żz]czyzn\b", "Sprint Uomini"),
    (r"\bbieg\s+(?:masowy|ze\s+startu\s+wsp[óo]lnego)\s+kobiet\b", "Mass Start Donne"), (r"\bbieg\s+(?:masowy|ze\s+startu\s+wsp[óo]lnego)\s+m[ęe][żz]czyzn\b", "Mass Start Uomini"),
    (r"\bbieg\s+indywidualny\s+kobiet\b", "Individuale Donne"), (r"\bbieg\s+indywidualny\s+m[ęe][żz]czyzn\b", "Individuale Uomini"),
    (r"\bpuchar\s+nba\b", "NBA Cup"), (r"\bturniej\s+", ""), (r"\bmecz\s+fina[łl]owy\b", "Finale"), (r"\bmecz\s+p[óo][łl]fina[łl]owy\b", "Semifinale"),
    (r"\b(\d+)\.\s*dzie[ńn]\b", r"\1ª Giornata"), (r"\bdia\s+(\d+)\b", r"\1ª Giornata"), (r"\bsess[aãá]o\s*(\d+)\b", r"Sessione \1"), (r"\bronda\s*(\d+)\b", r"\1° Turno"),
    (r"\bliga\s+w[łl]oska\b|\bitalijanska\s+liga\b", "Serie A"), (r"\bliga\s+hiszpa[ńn]ska\b|\b[šs]pan(?:sk|jolsk)a\s+liga\b", "LaLiga"),
    (r"\bliga\s+niemiecka\b|\bnema[čc]ka\s+liga\b", "Bundesliga"), (r"\bliga\s+francuska\b|\bfrancuska\s+liga\b", "Ligue 1"), (r"\bliga\s+angielska\b|\bengleska\s+liga\b", "Premier League"),
    (r"\bkup\s+italije\b", "Coppa Italia"), (r"\bkup\s+(?:kralja|[šs]panije)\b", "Coppa del Re"), (r"\bkup\s+nema[čc]ke\b", "Coppa di Germania"), (r"\bkup\s+francuske\b", "Coppa di Francia"),
    (r"\b[čc]tvrtfin[áa]le\b|\bctvrtfinale\b|\bcvrtfinale\b|\bviertelfinale\b|\bnegyedd[öo]nt[őo]\b|\bquart\s+de\s+finale\b|\bsferturi\b|\b[çc]eyrek\s+final\b|\bquarter-?final\w*\b|\bčetvrtfinale\b|\b[ćc]wier[ćc]fina[łl]\b", "Quarti di finale"),
    (r"\bosmifin[áa]le\b|\bachtelfinale\b|\bnyolcadd[öo]nt[őo]\b|\bhuiti[èe]me\s+de\s+finale\b|\boptimi\b|\boitavas\b|\bosmina\s+finala\b", "Ottavi di finale"),
    (r"\bsemifin[áa]le\b|\bhalbfinale\b|\bel[őo]d[öo]nt[őo]\b|\bdemi-?finale\b|\bmeias?-?fina(?:is|l)\b|\byar[ıi]\s+final\b|\bpolufinale\b|\bp[óo][łl]fina[łl]\b", "Semifinale"),
    (r"\bz[áa]kladn[íi]\s+[čc][áa]st\b|\balapszakasz\b", "Regular Season"),
    (r"\bliga\s+dos\s+campe[õo]es(?:\s+de\s+v[ôo]lei)?\b|\bliga\s+mistr[ůu]\b|\bliga\s+campionilor\b|\b[şs]ampiyonlar\s+ligi\b|\bliga\s+prvaka\b|\bliga\s+[šs]ampiona\b|\bliga\s+mistrz[óo]w\b|\bligue\s+des\s+champions\b", "Champions League"),
    (r"\bevropsk[áa]\s+liga\b|\be[uv]ropska\s+liga\b|\bliga\s+europy\b|\bligue\s+europa\b", "Europa League"),
    (r"\bligue\s+(?:europa\s+)?conf[eé]rence\b|\bkonferencijska\s+liga\b|\bliga\s+konferencija\b", "Conference League"),
    (r"\bmnichov\b|\bm[üu]nchen\b|\bmonachium\b", "Monaco"), (r"\bv[íi]de[ňn]\b|\bwien\b|\bwiede[ńn]\b", "Vienna"),
    (r"\bcurych\b|\bz[üu]rich\b|\bzurych\b", "Zurigo"), (r"\b[žz]eneva\b|\bgen[èe]ve\b|\bgenewa\b", "Ginevra"),
    (r"\bberl[íi]n\b|\bberl[íi]n[ěe]\b", "Berlino"), (r"\bkol[íi]n\b|\bk[öo]ln\b|\bkolonia\b", "Colonia"), (r"\bpraha\b|\bprague\b|\bpraga\b", "Praga"),
    (r"\b[řr][íi]m\b|\b[řr][íi]m[ěe]\b|\brzym\b", "Roma"), (r"\bmil[áa]n\b|\bmediolan\b", "Milan"), (r"\btur[íi]n\b|\bturyn\b", "Torino"), (r"\bneapol\b", "Napoli"), (r"\bjanov\b|\bgenua\b", "Genoa"),
]

CRICKET_TEAMS_IT = {
    "sa": "Sudafrica", "rsa": "Sudafrica", "ban": "Bangladesh", "eng": "Inghilterra", "aus": "Australia", "ind": "India",
    "nz": "Nuova Zelanda", "nzl": "Nuova Zelanda", "pak": "Pakistan", "sl": "Sri Lanka", "wi": "West Indies", "afg": "Afghanistan",
    "zim": "Zimbabwe", "ire": "Irlanda", "sco": "Scozia", "ned": "Olanda", "nam": "Namibia", "nep": "Nepal", "usa": "Stati Uniti",
    "uae": "Emirati Arabi Uniti", "ita": "Italia", "kuw": "Kuwait", "uga": "Uganda", "can": "Canada",
}

TEAM_PY_ALIASES = _exp_map({
    "inter": ["inter", "internazionale", "intermilan", "internazionalemilano", "intermilano"], "milan": ["acmilan", "milan"],
    "olimpiamilano": ["olimpiamilano", "ea7emporioarmanimilan", "armanimilano", "milano"], "virtusbologna": ["virtusolidatabologna", "virtussegafredobologna", "virtusbologna"],
    "genoa": ["genoa", "genua", "genoa1893", "janov", "denova"], "juventus": ["juventus", "juventustorino"], "napoli": ["napoli", "naples"], "roma": ["roma", "asroma"],
    "atalanta": ["atalanta"], "lazio": ["lazio", "lacio"], "fiorentina": ["fiorentina"], "bologna": ["bologna", "bolonja"], "torino": ["torino", "turin", "actorino"],
    "udinese": ["udinese", "udinesecalcio", "udineze"], "parma": ["parma", "parmacalcio", "parmacalcio1913"], "lecce": ["lecce", "lece"],
    "verona": ["verona", "hellasverona", "ranaverona"], "cagliari": ["cagliari", "kaljari"], "como": ["como", "come", "komo"], "cremonese": ["cremonese", "kremoneze"],
    "frosinone": ["frosinone"], "venezia": ["venezia", "venetsiya", "venecija", "reyervenezia", "umanareyervenezia"], "empoli": ["empoli"], "monza": ["monza"], "sassuolo": ["sassuolo"], "pisa": ["pisa"],
    "italiau17": ["italiau17", "italyu17"], "spagnau17": ["spagnau17", "spainu17"], "franciau17": ["franciau17", "franceu17"], "germaniau17": ["germaniau17", "germanyu17"],
    "inghilterrau17": ["inghilterrau17", "englandu17"], "brasileu17": ["brasileu17", "brazilu17"], "argentinau17": ["argentinau17"], "portogallou17": ["portogallou17", "portugalu17"],
    "barcelona": ["barcellona", "barcelona", "barca", "fcbarca", "barselona"], "realmadrid": ["realmadrid", "realmadryt", "realmadrytcf"],
    "realzaragoza": ["realzaragoza", "zaragoza", "saragozza", "realsaragosa"], "realsociedad": ["realsociedad", "realsosijedad"], "alaves": ["alaves", "deportivoalaves"],
    "atleticomadrid": ["atleticomadrid", "atleticodemadrid", "atmadrid", "atletikomadrid"], "sevilla": ["siviglia", "sevilla", "sevilha", "sevilja"], "villarreal": ["villareal", "villarreal", "viljareal"],
    "realbetis": ["realbetis", "betissiviglia", "betisseville", "betis"], "athleticbilbao": ["athleticbilbao", "athleticclub", "athbilbao", "atletikbilbao"],
    "getafe": ["getafe", "hetafe"], "valencia": ["valencia", "valensiya", "valensija", "valenciabasket"], "estoril": ["estoril", "estorilpraia"],
    "celtavigo": ["celta", "celtavigo", "celtadevigo", "rccelta", "selta"], "jaen": ["realjaen", "jaen"], "atleticopaso": ["atleticopaso", "atlpaso"],
    "andorra": ["andorra", "morabancandorra", "bcandorra"], "girona": ["girona", "basquetgirona", "fiatcgirona", "dirona"], "coruna": ["coruna", "leymacoruna"], "lleida": ["lleida", "forcalleida", "icgforcalleida"],
    "baskonia": ["baskonia", "saskibaskonia", "cazoobaskonia", "tdsystemsbaskonia", "kosnerbaskoniavitoriagasteiz", "baskoniavitoriagasteiz"],
    "bayern": ["bayernmonaco", "bayernmunich", "bayernmunchen", "bayerndemunique", "bmunique", "munique", "bayern", "bajern", "fcb"],
    "schalke04": ["schalke04", "fcschalke04", "s04", "schalke", "salke04"], "dortmund": ["borussiadortmund", "borusijadortmund", "dortmund", "bvb"], "leverkusen": ["bayerleverkusen", "bayer04leverkusen", "leverkusen", "b04"],
    "leipzig": ["rblipsia", "rbleipzig", "rblipsk", "lipsia", "leipzig", "lajpcig", "rbl"], "stuttgart": ["stuttgart", "stoccarda", "estugarda", "stutgart", "vfb"],
    "eintrachtfrankfurt": ["eintrachtfrankfurt", "eintrachtfrancoforte", "ajntraht", "sge"], "freiburg": ["friburgo", "freiburg", "frajburg", "scf"],
    "mainz": ["magonza", "mainz", "mainz05", "majnc", "m05"], "koln": ["colonia", "koln", "keln", "koe"], "werderbremen": ["werderbrema", "werderbremen", "svw"],
    "unionberlin": ["unionberlino", "unionberlin", "fcu"], "hamburger": ["amburgo", "hamburg", "hamburgsv", "hamburgersv", "hsv"],
    "augsburg": ["augsburg", "augusta", "fca"], "paderborn": ["paderborn", "scpaderborn", "scpaderborn07", "paderborn07", "scp"], "gladbach": ["bmg", "borussiamonchengladbach", "borussiamgladbach"],
    "mancity": ["manchestercity", "mancity", "mancestersiti"], "manunited": ["manunited", "manchesterunited", "manutd", "mancesterjunajted"],
    "liverpool": ["liverpool"], "arsenal": ["arsenal"], "chelsea": ["chelsea"], "tottenham": ["tottenham", "tottenhamhotspur", "totenhem"],
    "psg": ["psg", "parissaintgermain", "parissg", "psz"], "paris": ["paris", "parisbasketball", "pariz"],
    "lyon": ["lione", "olympiquelyonnais", "lyon", "lion"], "marseille": ["marsiglia", "marselha", "olympiquedemarseille", "olympiquemarsylia", "marseille", "marsej"],
    "nice": ["nizza", "nice", "nica"], "lille": ["lilla", "lille", "losc", "losclille", "lil"], "auxerre": ["auxerre", "ajauxerre"],
    "gent": ["gent", "kaagent", "lagantoise", "gantoise", "gandi"], "asvel": ["asvel", "ldlcasvel", "asvellyonvilleurbanne", "asvellyon", "ldlcasvelvilleurbanne"],
    "salonvilpas": ["salonvilpas", "vilpas", "vilpasvikings", "salonvilpasvikings"], "aek": ["aek", "aekathens", "aekbc", "aekbetsson", "aekbetssonbc"],
    "ajax": ["ajax", "ajaxamsterdam", "ajaxamterdam", "ajaks"], "feyenoord": ["feyenoord", "feyenoordrotterdam", "fejenord"], "psv": ["psv", "psveindhoven"],
    "copenaghen": ["kobenhavn", "fckobenhavn", "copenaghen", "copenhagen"], "sporting": ["sporting", "sportingcp", "sportinglisbona", "sportingclubportugal"],
    "academicoviseu": ["academicoviseu", "academicodeviseu"], "vitoriaguimaraes": ["vitoriaguimaraes", "vitoriadeguimaraes", "vitoriasc"],
    "stellarossa": ["stellarossa", "crvenazvezda", "redstarbelgrade", "crvenazvezdameridianbet", "crvenazvezdameridianbetbelgrade", "kkcrvenazvezda"],
    "partizan": ["partizan", "partizanmozzartbetbelgrade", "partizanbelgrade"], "anadoluefes": ["anadoluefes", "anadoluefesistanbul", "anadoloyefes", "anadolouefes", "efes"],
    "fenerbahce": ["fenerbahce", "fenerbahcebeko", "fenerbahcebekoistanbul", "fenerbahcetarkinistanbul"],
    "panathinaikos": ["panathinaikos", "panathinaikosathens", "panathinaikosaktor", "panathinaikosaktorathens", "panatinaikos"],
    "olympiacos": ["olympiacos", "olympiacospiraeus", "olympiacossfp", "olimpijakos"], "hapoeltelaviv": ["hapoeltelaviv", "hapoelibitelaviv", "lhapoeltelaviv"],
    "maccabitelaviv": ["maccabitelaviv", "maccabirapydtelaviv", "makabitelaviv"], "dubaibasketball": ["dubai", "bcdubai", "dubaibasketball"],
    "besiktas": ["besiktas", "besiktasfuzul", "besiktasgain", "besiktasfuzulistanbul"], "slaviapraga": ["slaviapraga", "slaviapraha"], "spartapraga": ["spartapraga", "spartapraha"],
    "shakhtardonetsk": ["shakhtardonetsk", "szachtardonieck", "sahtiordonetk", "sahtar", "chakhtiordonetsk"], "slovanbratislava": ["slovanbratislava", "slovanbratyslawa", "slovan"],
    "unionstgilloise": ["unionstgilloise", "unionsaintgilloise", "lessaintgillois"], "sinttruiden": ["sinttruiden", "sainttrond", "sttruiden", "sinttruidense"],
    "fuchseberlin": ["fuchseberlin", "fuchseberlino", "fuscheberlino", "fuscheberlin"], "stlouisblues": ["stlouisblues", "stlouis"],
    "nyrangers": ["nyrangers", "newyorkrangers", "rangers"], "nyislanders": ["nyislanders", "newyorkislanders"], "colorado": ["coloradoavalanche", "colorado"],
    "browns": ["clevelandbrowns", "browns"], "raiders": ["lasvegasraiders", "raiders"], "buccaneers": ["tampabaybuccaneers", "buccaneers"],
    "panthers": ["carolinapanthers", "panthers"], "rams": ["losangelesrams", "rams"], "chiefs": ["kansascitychiefs", "chiefs"],
    "atlantahawks": ["atlantahawks", "atlanta", "hawks"], "bostonceltics": ["bostonceltics", "boston", "celtics"],
    "brooklynnets": ["brooklynnets", "brooklyn", "nets"], "charlottehornets": ["charlottehornets", "charlotte", "hornets", "sarlot"],
    "chicagobulls": ["chicagobulls", "chicago", "bulls", "cikago"], "clevelandcavaliers": ["clevelandcavaliers", "cleveland", "cavaliers", "cavs", "klivlend"],
    "dallasmavericks": ["dallasmavericks", "dallas", "mavericks", "mavs", "dalas"], "denvernuggets": ["denvernuggets", "denver", "nuggets"],
    "detroitpistons": ["detroitpistons", "detroit", "pistons"], "goldenstatewarriors": ["goldenstatewarriors", "goldenstate", "warriors", "gsw"],
    "houstonrockets": ["houstonrockets", "houston", "rockets", "hjuston"], "indianapacers": ["indianapacers", "indiana", "pacers", "indijana"],
    "losangelesclippers": ["losangelesclippers", "laclippers", "clippers", "klipersi"], "losangeleslakers": ["losangeleslakers", "lalakers", "lakers", "lejkersi"],
    "memphisgrizzlies": ["memphisgrizzlies", "memphis", "grizzlies", "memfis"], "miamiheat": ["miamiheat", "miami", "heat", "majami"],
    "milwaukeebucks": ["milwaukeebucks", "milwaukee", "bucks", "milvoki"], "minnesotatimberwolves": ["minnesotatimberwolves", "minnesota", "timberwolves", "wolves", "minesota"],
    "neworleanspelicans": ["neworleanspelicans", "neworleans", "pelicans"], "newyorkknicks": ["newyorkknicks", "newyork", "knicks", "nyknicks", "njujork"],
    "oklahomacitythunder": ["oklahomacitythunder", "oklahoma", "oklahomacity", "thunder", "okc"], "orlandomagic": ["orlandomagic", "orlando", "magic"],
    "philadelphia76ers": ["philadelphia76ers", "philadelphia", "philadephia", "76ers", "sixers", "filadelfija"], "phoenixsuns": ["phoenixsuns", "phoenix", "suns", "finiks"],
    "portlandtrailblazers": ["portlandtrailblazers", "portland", "trailblazers", "blazers"], "sacramentokings": ["sacramentokings", "sacramento", "kings", "sakramento"],
    "sanantoniospurs": ["sanantoniospurs", "sanantonio", "spurs"], "torontoraptors": ["torontoraptors", "toronto", "raptors"],
    "utahjazz": ["utahjazz", "utah", "jazz", "juta"], "washingtonwizards": ["washingtonwizards", "washington", "wizards", "vasington"],
    "cuneo": ["cuneo", "grandavolleycuneo"], "scandicci": ["scandicci", "savinodelbenescandicci"], "conegliano": ["conegliano", "imococonegliano"],
    "milano": ["milano", "verovolleymilano", "allianzmilano", "numiaverovolleymilano"], "novara": ["novara", "igorgorgonzolanovara"],
    "civitanova": ["civitanova", "lubecivitanova", "cucinelubecivitanova", "lubejpmynecivitanova", "lube"], "trento": ["trentino", "trento", "itastrentino", "trentinoitas", "aquilatrento", "dolomitienergiatrentino"],
    "perugia": ["perugia", "sirsusascaiperugia", "sirsusavimperugia"], "modena": ["modena", "valsagroupmodena"], "piacenza": ["piacenza", "gassalespiacenza", "gassalesbluenergypiacenza"],
    "okstip": ["okstip", "stip", "okstipugd"], "bustoarsizio": ["bustoarsizio", "uybabustoarsizio"], "chieri": ["chieri", "realemutuafenerachieri"], "vallefoglia": ["vallefoglia", "megaboxvallefoglia"],
    "eczacibasi": ["eczacibasi", "ezcacibasi", "ezcacibasiperonistanbul", "eczacibasiperonistanbul", "eczacibasidynavit"], "vakifbank": ["vakifbank", "vakifbankskistanbul"],
    "alahly": ["alahly", "ealahly", "alahlysc"], "alianzalima": ["alianzalima", "clubalianza"], "zhetysu": ["zhetysu", "zetysuvctaldykorgan", "zhetysuvctaldykorgan"],
    "sesibauru": ["sesibauru", "sesivoleibauru", "bauru"], "karlovarsko": ["karlovarsko", "vkcezkarlovarsko"],
    "lietkabelis": ["lietkabelis", "7betlietkabelis", "7betlietkabelispanevezys", "lietkabelispanevezys"], "turktelekom": ["turktelekom", "turktelekomankara", "tourktelekom"],
    "slaskwroclaw": ["slaskwroclaw", "wksslaskwroclaw"], "clujnapoca": ["clujnapoca", "ubtclujnapoca", "cluj"],
    "zebre": ["zebre", "zebreparma"], "benetton": ["benetton", "benettontreviso", "benettonrugby"], "munster": ["munster", "munsterrugby"],
    "leinster": ["leinster", "leinsterrugby"], "glasgow": ["glasgow", "glasgowwarriors"], "derthona": ["derthona", "tortona", "bertramderthona"],
    "petrarca": ["petrarca", "petrarcarugby", "petrarcapadova"], "rovigo": ["rovigo", "femiczrovigo", "rugbyrovigo"], "viadana": ["viadana", "rugbyviadana", "rugbyviadana1970"],
    "valorugby": ["valorugby", "valorugbyemilia"], "fiammeoro": ["fiammeoro", "fiammeororugby"], "colorno": ["colorno", "rugbycolorno"],
    "mogliano": ["mogliano", "moglianovenetorugby", "moglianoveneto"], "lyonspiacenza": ["lyons", "lyonspiacenza", "sitavlyons", "sitavrugbylyons"],
    "vicenza": ["vicenza", "rangersvicenza", "rugbyvicenza", "rangersrugbyvicenza"], "biellarugby": ["biella", "biellarugby"], "parabiago": ["parabiago", "rugbyparabiago"],
    "bordeauxbegles": ["bordeauxbegles", "bordeaux", "ubb", "unionbordeauxbegles"], "stormers": ["stormers", "dhlstormers"],
    "bulls": ["bulls", "vodacombulls"], "lions": ["lions", "emirateslions", "10betlions"], "sharks": ["sharks", "hollywoodbetssharks", "cellcsharks"],
    "pau": ["pau", "sectionpaloise"], "larochelle": ["larochelle", "staderochelais"], "stadefrancais": ["stadefrancais", "stadefrancaisparis"],
    "toulouse": ["toulouse", "stadetoulousain", "tolosa"], "clermont": ["clermont", "clermontauvergne", "asmclermontauvergne"],
    "northampton": ["northampton", "northamptonsaints"], "leicester": ["leicester", "leicestertigers"], "racing92": ["racing92", "racing"],
    "gloucester": ["gloucester", "gloucesterrugby"], "bristol": ["bristol", "bristolbears"], "bath": ["bath", "bathrugby"], "exeter": ["exeter", "exeterchiefs"],
    "connacht": ["connacht", "connachtrugby"], "ulster": ["ulster", "ulsterrugby"], "bayonne": ["bayonne", "avironbayonnais"],
    "montpellier": ["montpellier", "montpellierheraultrugby"], "toulon": ["toulon", "rctoulon"], "cardiff": ["cardiff", "cardiffrugby"],
    "sale": ["sale", "salesharks"], "castres": ["castres", "castresolympique"], "edinburgh": ["edinburgh", "edinburghrugby"],
    "preston": ["prestonnorthend", "preston"], "burnley": ["burnley", "bernli"],
    "switzerland": ["switzerland", "svizzera", "schweiz", "suisse", "suica", "elvetia", "szwajcaria", "svajcarska", "svicarska"],
    "sweden": ["sweden", "svezia", "suecia", "szwecja", "suede", "schweden", "souidia", "suedia", "svedorszag", "svedska"],
    "germany": ["germany", "germania", "alemania", "alemanha", "deutschland", "allemagne", "niemcy", "nemetorszag", "nemacka", "njemacka"],
    "spain": ["spain", "spagna", "espana", "espanha", "spanien", "espagne", "hiszpania", "ispania", "spania", "spanyolorszag", "spanija", "spanjolska"],
    "france": ["france", "francia", "franca", "frankreich", "francja", "gallia", "franta", "franciaorszag", "francija", "francuska"],
    "england": ["england", "inghilterra", "inglaterra", "angleterre", "anglia", "engleska", "eng"],
    "italy": ["italy", "italia", "italien", "italie", "wlochy", "olaszorszag", "italija"],
    "netherlands": ["netherlands", "olanda", "holanda", "holandia", "niederlande", "paesibassi", "tariledejos", "holland", "paisesbaixos", "nizozemsko", "holandija", "nizozemska"],
    "turkey": ["turkey", "turchia", "turkiye", "turquia", "turkei", "turcja", "tourkia", "turcia", "turska"],
    "ukraine": ["ukraine", "ucraina", "ucrania", "ukraina", "ukrajina"], "slovenia": ["slovenia", "eslovenia", "slowenien", "slowenia", "slovenija"],
    "slovakia": ["slovakia", "slovacchia", "eslovakia", "slovensko", "slovacia", "slovacka"],
    "faroe": ["faroe", "faroeislands", "ilhasfaroe", "isolefaroe", "wyspyowcze", "farskaostrva", "farskiotoci"],
    "iceland": ["iceland", "islanda", "islandia", "island", "islande"], "montenegro": ["montenegro", "crnagora", "montenegru", "cernahora"],
    "hungary": ["hungary", "ungheria", "hungria", "ungarn", "wegry", "magyarorszag", "oungaria", "ungaria", "madjarska", "madarska"],
    "denmark": ["denmark", "danimarca", "dinamarca", "danemark", "dania", "danemarca", "danska"],
    "norway": ["norway", "norvegia", "norwegen", "norge", "noruega", "norvegia", "norveska"],
    "greece": ["greece", "grecia", "griechenland", "grecja", "ellada", "grcka"],
    "poland": ["poland", "polonia", "polen", "pologne", "polska", "lengyelorszag", "poljska"], "austria": ["austria", "osterreich", "autriche", "rakousko", "austrija"],
    "scotland": ["scotland", "scozia", "szkocja", "schottland", "escocia", "skotska", "sco"], "ireland": ["ireland", "irlanda", "irlandia", "irska", "ire"],
    "romania": ["romania", "romenia", "rumunia", "rumunsko", "rumunija", "rumunjska"],
    "czechia": ["repc", "repceca", "czechrepublic", "czechia", "ceska", "cesko", "tschechien"],
    "egypt": ["egitto", "egypt", "egipat", "egipto"], "tunisia": ["tunisia", "tunis", "tunisie"], "algeria": ["algeria", "alzir"],
    "jamaica": ["jamaica", "giamaica"], "australia": ["australia", "australian", "aus"],
    "newzealand": ["newzealand", "nuovazelanda", "novizeland", "nz", "nzl"], "southafrica": ["southafrica", "sudafrica", "sa", "rsa"], "bangladesh": ["bangladesh", "ban"],
    "uae": ["uae", "unitedarabemirates", "emiratiarabiuniti", "emiratiarabi"],
})


def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


def translit_cyrillic(text):
    return "".join((CYR_MAP[c.lower()].capitalize() if c.isupper() and CYR_MAP[c.lower()] else CYR_MAP[c.lower()]) if c.lower() in CYR_MAP else c for c in (text or ""))


def translit_greek(text):
    s = text or ""
    for g, lat in ((r"ο[υύ]", "ou"), (r"α[υύ]", "av"), (r"ε[υύ]", "ev"), ("μπ", "b"), ("ντ", "d"), ("γκ", "g"), ("τσ", "ts"), ("τζ", "tz")):
        s = re.sub(g, lat, s, flags=re.I)
    return "".join((GRE_MAP[c.lower()].capitalize() if c.isupper() and GRE_MAP[c.lower()] else GRE_MAP[c.lower()]) if c.lower() in GRE_MAP else c for c in s)


def _strip_match_scores(s):
    s = re.sub(r"\(\s*\d{1,2}\s*[-:]\s*\d{1,2}\s*\)", "", s or "")
    s = re.sub(r"\s+\d{1,2}\s*[-:]\s*\d{1,2}\s*$", "", s)
    s = re.sub(r"\s+(?!04\b|05\b|07\b|92\b|96\b|98\b)\d{1,2}\s*[-:]\s*(?!04\b|05\b|07\b|92\b|96\b|98\b)\d{1,2}(?=\s|$)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _protect_hyphen_names(s):
    res = re.sub(
        r"\b(?:ASVEL\s+Lyon|Lyon|Les\s+Saint|Saint|St\.?|Ste|Clermont|Bordeaux|Union\s+St\.?|Al|Bruk|North\s+Rhine|Rhine|Lunda|Baden|Pre|Post|Football|"
        r"Tel|Cluj|Bourg|Chalon|Aix|Outre|Ange|Biel|Sankt|Rhein|Vitoria|Bosna|Pyeong|Crans|Le\s+Grand|Grand|Titisee|Kranjska|Bad|Femi|Sint)\s*[-–—]\s*"
        r"(Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Gillois|Hilal|Nassr|Ittihad|Ahli|Ahly|Sadd|Duhail|Rayyan|Gharrafa|"
        r"Bet|Villeurbanne|Westphalia|Sul|W[üu]rttemberg|Game|B[üu]hne|Aviv|Trond|Napoca|Bresse|Sa[ôo]ne|Provence|Maurienne|"
        r"Atlantique|Yoan|Bienne|Gallen|P[öo]lten|Neckar|Gasteiz|Sarajevo|Chang|Montana|Bornand|Neustadt|Moritz|Gora|Gastein|CZ|Truiden)\b",
        lambda m: re.sub(r"\s*[-–—]\s*", " ", m.group(0)), s or "", flags=re.I,
    )
    return re.sub(r"\b(Bourg|Chalon|Aix)\s*[-–—]\s*(en|sur)\s*[-–—]\s*(Bresse|Sa[ôo]ne|Provence)\b", r"\1 \2 \3", res, flags=re.I)


def traduci_testo_it(text):
    s = _norm_apos(text).strip()
    if not s:
        return s
    if re.search(r"[а-яА-ЯёЁіІїЇєЄґҐ]", s):
        for pat, repl in CYR_PHRASES_IT:
            s = re.sub(pat, repl, s, flags=re.I)
        s = translit_cyrillic(s)
    if re.search(r"[α-ωΑ-ΩάέήίόύώΆΈΉΊΌΎΏ]", s):
        for pat, repl in GRE_PHRASES_IT:
            s = re.sub(pat, repl, s, flags=re.I)
        s = translit_greek(s)
    for pat, repl in TUR_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    for pat, repl in EURO_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r":(?=\S)", ": ", s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—:")


def traduci_squadra_it(nome, is_cricket=False):
    n = re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5]|ž|z|m|w)\s*\)\s*$", "", nome or "", flags=re.I).strip()
    n = re.sub(r"\s+", " ", traduci_testo_it(_strip_match_scores(n))).strip()
    if not n:
        return n
    n = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|volley|voleibol|voleybol|basket|basketball|handball|pallamano|pallavolo|pallanuoto|rukomet|ko[šs]arka|kosarka|fudbal|odbojka|vaterpolo|direktan\s+prenos|prenos|u[žz]ivo)\s*:?\s*", "", n, flags=re.I).strip()
    n = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]+$", "", n).strip()
    n = re.sub(r",\s*flutlicht.*$", "", n, flags=re.I).strip()
    n = re.sub(r"\(\s*Gruppo\s+[A-Z0-9]+\s*\)", "", n, flags=re.I).strip()
    low = n.lower()
    if is_cricket and low in CRICKET_TEAMS_IT:
        return CRICKET_TEAMS_IT[low]
    m_u = re.match(r"^(.+?)\s+(u-?(?:17|19|20|21|23))$", low)
    if m_u:
        base_it = SQUADRE_IT.get(m_u.group(1).strip(), m_u.group(1).strip().title())
        return f"{base_it} {m_u.group(2).upper().replace('-', '')}"
    if low in SQUADRE_IT:
        return SQUADRE_IT[low]
    low_clean = re.sub(r"\s+", " ", re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk|bc|aj|kk|rk)\b", "", low)).strip()
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str, is_cricket=False):
    s = re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5])\s*\)\s*", " ", ev_str or "").strip()
    s = traduci_testo_it(_strip_match_scores(s))
    if not s:
        return s
    s = _protect_hyphen_names(s)
    s = re.sub(r"^(?:Atletica\s+Leggera|Nuoto|Sci\s+di\s+Fondo|Ciclismo|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET|RUKOMET|KO[ŠS]ARKA|KOSARKA|FUDBAL|ODBOJKA|VATERPOLO|DIREKTAN\s+PRENOS|U[ŽZ]IVO)\s*:?\s*", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:Europei(?:\s+(?:femminili|maschili|Uomini|Donne))?|Mondiali(?:\s+(?:femminili|maschili|per\s+Club))?|Qualificazioni\s+Mondiali|ICC\s+(?:Cricket|T20\s+World\s+Cup)|Champions\s+League(?:\s+(?:Maschile|Femminile))?|Europa\s+League|Conference\s+League|Liga\s+Endesa|Serie\s+A)\s*[,:-]\s*(?=.+\s+[-–—]\s+.+)", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2})\s+", "", s).strip()
    s = re.sub(r",\s*flutlicht.*$", "", s, flags=re.I).strip()
    s = re.sub(r"\s*\(\s*Gruppo\s+[A-Z0-9]+\s*\)\s*$", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante|sessione|biathlon|slittino|bob|skeleton|combinata|salto|freestyle|snowboard|pattinaggio|short\s*track|speed\s+skating|fioretto|spada|sciabola|ciclocross|cross|open\s+bls|beach\s+pro\s+tour)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2), is_cricket)} - {traduci_squadra_it(m.group(3), is_cricket)}"
    return s


def norm_team_py(raw):
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|pallavolo|pallamano|pallanuoto|rukomet|kosarka|fudbal|odbojka|basket)\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ø", "o"), ("đ", "d"), ("æ", "ae"), ("œ", "oe"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e"), ("ź", "z"), ("ż", "z"), ("ą", "a"), ("ę", "e"), ("ć", "c"), ("ś", "s"), ("ő", "o"), ("ű", "u"), ("ě", "e"), ("ů", "u")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:turul\s*\d+|etapa\s*\d+|kolo|kozepdonto|merkozes|handbal|baschet|volei|voleybol|fotbal|calcio|basquet|baloncesto|ao\s+vivo|direto|flutlicht.*|reyer|bertram|umana|cucine|lube|itas|sir\s+susa|rana|valsa\s+group|gas\s+sales|bluenergy|allianz|numia|vero\s+volley|prosecco\s+doc|imoco|savino\s+del\s+bene|honda\s+olivero|igor\s+gorgonzola|eurotek|uyba|ilerna|morabanc|fiatc|hiopos|leyma|casademont|7bet|ugd|tarkin|beko|aktor|kosner|ibi|rapyd|olidata|segafredo|ea7|emporio|armani|meridianbet|mozzart|bet|ldlc|piraeus|istanbul|belgrade|beograd|vitoria|gasteiz|basketball|fuzul|sitav|femi\s*cz|rangers)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|bc|ok|aj|kk|rk|1|rb)\b", " ", s)
    s = re.sub(r"\b(?:05|07|96|98|18\d{2}|19\d{2})\b", " ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return TEAM_PY_ALIASES.get(s, s)


def extract_team_pair_py(text):
    m = estrai_match_da_testo(text)
    if not m:
        return None
    parts = re.split(r"\s+[-–—]\s+", m, maxsplit=1)
    if len(parts) != 2:
        return None
    k1, k2 = norm_team_py(parts[0]), norm_team_py(parts[1])
    return tuple(sorted((k1, k2))) if len(k1) >= 2 and len(k2) >= 2 else None


def match_pair_senza_trattino(titolo, by_pair):
    words = re.sub(r"[^\w\sÀ-ÿ]", " ", titolo or "").split()
    if not (2 <= len(words) <= 6):
        return None, None
    for i in range(1, len(words)):
        l_str, r_str = " ".join(words[:i]), " ".join(words[i:])
        k1, k2 = norm_team_py(l_str), norm_team_py(r_str)
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2 and tuple(sorted((k1, k2))) in by_pair:
            return tuple(sorted((k1, k2))), f"{traduci_squadra_it(l_str)} - {traduci_squadra_it(r_str)}"
    return None, None


def ha_anno_passato(testo):
    for m in re.finditer(r"\b(19[5-9]\d|20[0-2]\d)\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1:
            return True
        if yr == NOW.year - 1 and not re.match(rf"^\s*[-/]\s*(?:{str(NOW.year)[-2:]}|{NOW.year})\b", (testo or "")[m.end():m.end() + 6]):
            return True
    return False


def estrai_match_da_testo(testo):
    s_raw = _strip_match_scores(re.sub(r"\s+", " ", _norm_apos(testo)).strip())
    if not s_raw:
        return None
    s_raw = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\b(?:com\s+imagens(?:\s+e\s+narra[çc][ãa]o[^|]*)?|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", s_raw).strip()
    s_raw = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2}|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|HANDBALL|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET|RUKOMET|KO[ŠS]ARKA|KOSARKA|FUDBAL|ODBOJKA|VATERPOLO|DIREKTAN\s+PRENOS|U[ŽZ]IVO)\s*:?\s*", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s*\((?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|l|[\u0396\u03b6\u0395\u03b5]|skupina\s+[a-z0-9]+|gruppo\s+[a-z0-9]+)\)\s*$", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\s+[-–—]\s+(?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|en\s+direct|în\s+direct|canl[ıi]|živě|naživo|élő|na\s+[żz]ywo|u[žz]ivo)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r",\s*flutlicht.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,25}$", "", s_raw).strip()
    s_raw = _protect_hyphen_names(re.sub(r"\b[ÉE]tats[-\s]+Unis\b", "Stati Uniti", s_raw, flags=re.I))
    if not s_raw:
        return None

    uc = r"A-ZÀ-ÖØ-ÞĀČĎĚĞİŁŃŐŘŠŞȘŤŢŮŰŽËĆŹŻŚÓА-ЯЁІЇЄҐЈЉЊЋЏΑ-ΩΆΈΉΊΌΎΏ"
    lc = r"a-zà-öø-ÿāčďěğıłńőřšşșťţůűžëćźżśóßăâîșțđа-яёіїєґјљњћџα-ωςάέήίόύώ"
    al = uc + lc + r"0-9.'’/"
    team_pat = rf"(?:1\.\s*)?[{uc}][{al}]{{1,22}}(?:\s+(?:di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{al}]{{0,20}})){{0,4}}"
    sep_pat, sep_v_pat, sep_slash_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bgegen\b|\bcontro\b|\bat\b)\s+", r"\s+[vV]\.?\s+", r"\s+/\s+"
    stage_prefix_re = r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi(?:\s+di\s+finale)?|sedicesimi|16-avos|osmifin[áa]le|[čc]tvrtfin[áa]le|semifin[áa]le|fin[áa]le|achtelfinale|viertelfinale|halbfinale|endspiel|round\s+of\s+\d+|last\s+\d+|quarter-?finals?|semi-?finals?|1/\d+\s*(?:de\s+)?fin[aá]l\w*|\d+[aª°.]?\s*(?:giornata|kolo|spieltag|jornada|etapa|turul|rodada|kolejka)|week\s*\d+|thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|diretta|live|directo|ao\s+vivo|u[žz]ivo|direktan\s+prenos|(?:1st|2nd|3rd|4th|5th)\s+(?:odi|test|t20i?)|test\s+(?:series|match)|h\d{2}|football|calcio|volley|basket|rukomet|ko[šs]arka|kosarka|fudbal|odbojka|europei(?:\s+(?:femminili|maschili))?|mondiali(?:\s+(?:femminili|maschili))?|qualificazioni\s+mondiali)(?:\s*[-–—:,]\s*|\s+)"
    bad_side = (
        r"^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag|kolo|kolejka)?$|\b(?:\d+[aª°]\s*g\.?|etapa|tur|turul|kolo|kolejka|giornata|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|champions|europa|conference|"
        r"stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|flutlicht|qualifiche|prove|sprint|gara|premier|laliga|bundesliga|ligue\s*1|eredivisie|"
        r"pallavolo|pallanuoto|tennis|calcio|basket|basketball|rugby|liga|kup|rukomet|kosarka|fudbal|odbojka|vaterpolo|svetsko|evropsko|prvenstvo|uživo|uzivo|direktan|prenos|snimak|baden|w[üu]rttemberg|b[üu]hne|pre|game|wrap|diretta|live|ao\s+vivo|em\s+direto|direto|"
        r"rai|supertennis|202\d|coverage|arena|stadion|stadium|pavilion|road|park|lane|gate|trafford|moor|molineux|anfield|bridge|emirates|wembley|field|ground|court|hall|center|centre|challenge|academy|mnd|"
        r"meias?|meia-?final|meias-?finais|semifinal\w*|quarter-?final\w*|final[ei]?|quarti|ottavi|sedicesimi|16-avos|etats|unis|campeonato|nacional|ta[çc]a|mecz|losowanie|studio|"
        r"highlights|hlts|higlights|relive|replay|sess[aáã]o|ronda|skupina|gruppo|evropi|uefa\s+ligi|in\s+[a-zäöüßà-ÿ]+(?:,\s*[a-zäöüßà-ÿ]+)?|prima|seconda|terza|quarta|giorno|"
        r"today|tomorrow|itapema|ciclocross|cross|belgrado|glasgow|open\s+bls|limoges|freccette|darts|snooker|remis|reihe|west|hinnehmen|gelingt|zuhause|wiedergutmachung|kader|tag|session|sessione|"
        r"biathlon|biatlon|fondo|sci|ski|snowboard|bob|bobsleigh|skeleton|slittino|luge|rodeln|combinata|nordica|nordic|salto|skispringen|jumping|"
        r"pattinaggio|skating|freestyle|moguls|aerials|slopestyle|halfpipe|big\s*air|parallelo|gundersen|staffetta|relay|inseguimento|pursuit|mass\s*start|individuale|"
        r"short\s*track|speed\s+skating|figure\s+skating|scherma|fencing|fioretto|spada|sciabola|carabina|pistola|skeet|trap|nuoto|atletica|ginnastica|ciclismo|"
        r"pyeongchang|annecy|hochfilzen|oberhof|ruhpolding|davos|dobbiaco|toblach|bormio|cortina|val\s+gardena|alta\s+badia|st\.?\s*moritz|wengen|adelboden|"
        r"kitzb[üu]hel|schladming|s[öo]lden|garmisch|oberstdorf|innsbruck|bischofshofen|engelberg|willingen|klingenthal|zakopane|planica|ruka|lillehammer|oslo|"
        r"holmenkollen|lahti|falun|heerenveen|shanghai|secret\s+garden|zhangjiakou|chongli|val\s+thorens|arosa|san\s+candido|innichen|reiteralm|val\s+d['’]?is[èe]re|"
        r"kronplatz|beaver\s+creek|killington|tremblant|copper|aspen|lake\s+placid|wisla|sigulda|winterberg|altenberg|fiemme|slalom|discesa|super-?g|gigante)\b|\bin$|\b(?:outre|saint|ange)$"
    )
    trail_noise_re = r"(?:,\s*\d{1,2}|\s+(?:etapa|turul|kolo|giornata|spieltag|jornada|kolejka)\s*\d{0,2}|\s+\d{1,2}[.ª°]?\s*(?:etapa|kolo|giornata|spieltag|jornada|kolejka)|\s+(?:prima|seconda|terza|quarta)\s+giornata|\s+(?:k[öo]z[ée]pd[öo]nt[őo]|m[ée]rk[őo]z[ée]s|el[őo]d[öo]nt[őo]|d[öo]nt[őo]|csoportm[ée]rk[őo]z[ée]s)|\s+(?:handbal|baschet|volei|fotbal|hokej|futsal|test\s+match|test\s+series)|\s*\(\s*(?:skupina|gruppo)\s+[a-z0-9]+\s*\))+\s*$"

    def clean_side(side, is_right=False):
        s = re.sub(stage_prefix_re, "", side.strip(" -–—:.,"), flags=re.I).strip()
        return re.sub(trail_noise_re, "", s, flags=re.I).strip(" -–—:.,") if is_right else s

    def side_ok(side):
        if not (2 <= len(side) <= 45) or len(side.split()) > 5:
            return False
        if re.search(r"(?<!\bSt)(?<!\bSte)(?<!\b1)(?<!\bU\.S)(?<!\bF\.C)(?<!\bC\.D)\.\s+[A-Za-z]", side):
            return False
        return not re.search(bad_side, side, re.I)

    for frase in re.split(r"[\n!?|]+|\.\s+(?=(?:Diretta|Live|In\s+diretta|Ore\s+\d|Top\s+14|Coppa))", s_raw):
        for chunk in reversed([c.strip() for c in frase.split(":") if c.strip()]):
            cc = re.sub(stage_prefix_re, "", chunk, flags=re.I).strip()
            if not re.search(sep_pat, cc, flags=re.I) and not re.search(sep_slash_pat, cc, flags=re.I) and not re.search(sep_v_pat, cc, flags=re.I):
                cc = re.sub(rf"\b([{uc}][{lc}]{{2,20}})-([{uc}][{lc}]{{2,20}})\b", r"\1 - \2", cc)
                cc = re.sub(r"\b([A-Z0-9]{2,4})-([A-Z0-9]{2,4})\b", r"\1 - \2", cc)
            for active_sep in (sep_pat, sep_v_pat, sep_slash_pat):
                if active_sep != sep_pat and re.search(sep_pat, cc, flags=re.I):
                    continue
                partes = re.split(active_sep, cc, flags=re.I)
                if len(partes) >= 2:
                    a, b = clean_side(partes[-2], False), clean_side(partes[-1], True)
                    if a.lower() != b.lower() and side_ok(a) and side_ok(b):
                        return f"{a} - {b}"
                for m in re.finditer(rf"({team_pat}){active_sep}({team_pat})", cc):
                    a, b = clean_side(m.group(1), False), clean_side(m.group(2), True)
                    if a.lower() != b.lower() and side_ok(a) and side_ok(b):
                        return f"{a} - {b}"
    return None


def estrai_fase_it(testo, sport=""):
    low = (testo or "").lower()
    if re.search(r"\b(?:sedicesimi(?:\s+di\s+finale)?|16-?avos|1/16)\b", low):
        return "Sedicesimi di finale"
    if re.search(r"\b(?:ottavi(?:\s+di\s+finale)?|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le|nyolcadd[öo]nt[őo]|oim[ea]s|oitavas|huiti[èe]me|osmina\s+finala)\b", low):
        return "Ottavi di finale"
    if re.search(r"\b(?:quarti(?:\s+di\s+finale)?|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|ctvrtfinale|cvrtfinale|negyedd[öo]nt[őo]|quartas|sferturi|quarts|[çc]eyrek\s+final|četvrtfinale|четвертьфинал)\b", low):
        return "Quarti di finale"
    if re.search(r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|el[őo]d[öo]nt[őo]|meias?-?fina(?:is|l)|demi-?finale|yar[ıi]\s+final|polufinale|полуфинал)\b", low):
        return "Semifinale"
    if re.search(r"\b(?:finale\s*3[°º]|3rd\s*place|3\.?\s*platz|za\s+3\.?\s*m[je]sto|utakmica\s+za\s+3\.?\s*m[je]sto|tre[ćc]e\s+m[je]sto)\b", low):
        return "Finale 3° posto"
    if re.search(r"\b(?:main\s+round|glavna\s+(?:faza|runda)|hauptrunde|zwischenrunde|mellemrunde|tour\s+principal|runda\s+principal[ăa]|faza\s+principal[ăa])\b", low):
        m_grp = re.search(r"\b(?:skupina|gruppo|group|grupa)\s+([a-z0-9]+)\b", low)
        return f"Main Round • Gruppo {m_grp.group(1).upper()}" if m_grp else "Main Round"
    if re.search(r"\b(?:play-?off\w*|bar[áa][žz]|razigravanje|doigravanje|eliminator\w*)\b", low):
        return "Playoff"
    if re.search(r"\bplay-?in\b", low):
        return "Play-In"
    m_grp = re.search(r"\b(?:skupina|gruppo|group|grupa)\s+([a-z0-9])\b", low)
    if m_grp:
        return f"Fase a gironi • Gruppo {m_grp.group(1).upper()}"
    if re.search(r"\b(?:fase\s+a\s+gironi|gironi|group\s+stage|gruppenphase|fase\s+de\s+grupos|skupina|csoportk[öo]r|league\s+phase|fase\s+campionato|grupna\s+faza|faza\s+grup\w*|vorrunde|gruppespil|tour\s+pr[ée]liminaire|faza\s+preliminar[ăa]|preliminar\w*)\b", low):
        return "Fase a gironi"
    m_fa = ((re.search(r"\b(?:1st|first)\s+round\b", low) and "1° Turno") or (re.search(r"\b(?:2nd|second)\s+round\b", low) and "2° Turno") or (re.search(r"\b(?:3rd|third)\s+round\b", low) and "3° Turno") or (re.search(r"\b(?:4th|fourth)\s+round\b", low) and "4° Turno") or (re.search(r"\b(?:5th|fifth)\s+round\b", low) and "5° Turno"))
    if m_fa:
        return m_fa
    m_g = re.search(r"\b(\d{1,2})\s*[.ª°a]?\s*(?:giornata|spieltag|jornada|journ[ée]e|kolo|fordul[óo]|rodada|etapa|matchday|round|kolejka)(?:\s+(?:di\s+)?(andata|ritorno))?\b", low) or re.search(r"\b(?:giornata|matchday|round|jornada|etapa|kolo|week|ronda)\s+(\d{1,2})\b", low)
    if m_g and 1 <= int(m_g.group(1)) <= 46:
        suf = f" {m_g.group(2).title()}" if len(m_g.groups()) >= 2 and m_g.group(2) else ""
        return f"Week {int(m_g.group(1))}" if sport in ("Football Americano", "College Football") else f"{int(m_g.group(1))}ª Giornata{suf}"
    if re.search(r"\b(?:regular\s+season|z[áa]kladn[íi]\s+[čc][áa]st|alapszakasz|fase\s+regular)\b", low):
        return "Regular Season"
    low_clean = re.sub(r"\b(?:atp|wta|next\s+gen|world|grand\s+prix)\s+finals?\b", "", low)
    if re.search(r"(?:^|[\s•:\-(])(?:final[ea]?|fin[áa]le|d[öo]nt[őo]|endspiel|mecz\s+fina[łl]owy)\b", low_clean):
        return "Finale"
    return ""


def estrai_winter_dettagli(sport, full_text, title_text="", dt=None):
    t = _norm_apos(full_text)
    low_title, low_all = _norm_apos(title_text or full_text).lower(), t.lower()

    def detect_spec(low):
        if sport == "Pattinaggio":
            if re.search(r"\bshort[\s-]*track\b", low):
                return "Short Track"
            if re.search(r"\b(?:speed\s+skating|pattinaggio\s+di\s+velocit[àa]|eisschnelllauf|rychlobruslen[íi]|500m|1000m|1500m|3000m|5000m|10000m)\b", low):
                m_dist = re.search(r"\b(500|1000|1500|3000|5000|10000)\s*m\b", low)
                return f"Speed Skating • {m_dist.group(1)}m" if m_dist else "Speed Skating"
            if re.search(r"\b(?:danza\s+(?:sul\s+ghiaccio|ritmica|libera)|rhythm\s+dance|free\s+dance|eistanz|rhythmustanz|k[üu]rtanz)\b", low):
                seg = "Danza Ritmica" if re.search(r"rhythm|ritmic", low) else ("Danza Libera" if re.search(r"free|liber|k[üu]rtanz", low) else "Danza sul Ghiaccio")
                return f"Pattinaggio di Figura • {seg}"
            if re.search(r"\b(?:coppie|pairs|paare)\b", low):
                seg = "Programma Corto" if re.search(r"short|corto|kurz", low) else ("Programma Libero" if re.search(r"free|libero|k[üu]r", low) else "")
                return f"Pattinaggio di Figura • Coppie{' - ' + seg if seg else ''}"
            if re.search(r"\b(?:figure\s+skating|pattinaggio\s+artistico|pattinaggio\s+di\s+figura|eiskunstlauf|krasobruslen[íi]|patinage\s+artistique|patinaj\s+artistic)\b", low):
                seg = "Programma Corto" if re.search(r"short|corto|kurz", low) else ("Programma Libero" if re.search(r"free|libero|k[üu]r", low) else ("Gala" if "gala" in low else ""))
                return f"Pattinaggio di Figura{' • ' + seg if seg else ''}"
            return "Pattinaggio"
        if sport == "Bob & Skeleton":
            if re.search(r"\bskeleton\b", low):
                return "Skeleton"
            if re.search(r"\bslittino|\bluge\b|\brennrodeln\b|\brodeln\b|\bsanki\b|\bsan[ěe]\b", low):
                kind = "Doppio" if re.search(r"\b(?:doppio|doubles|doppelsitzer)\b", low) else ("Staffetta" if re.search(r"\b(?:staffetta|relay)\b", low) else ("Singolo" if re.search(r"\b(?:singolo|singles|einsitzer)\b", low) else ""))
                return f"Slittino{' • ' + kind if kind else ''}"
            if re.search(r"\bmonobob\b", low):
                return "Monobob"
            if re.search(r"\bbob\s*a\s*4|\bfour-?man|\bviererbob\b|\b4er[\s-]*bob\b", low):
                return "Bob a 4"
            return "Bob a 2" if re.search(r"\bbob\s*a\s*2|\btwo-?man|\bzweierbob\b|\b2er[\s-]*bob\b", low) else "Bob"
        if sport == "Snowboard":
            for kw, lbl in ((r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe"), (r"\b(?:snowboard\s*cross|boardercross|sbx)\b", "Snowboard Cross"), (r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", "Gigante Parallelo"), (r"\bslalom\b", "Slalom Parallelo")):
                if re.search(kw, low):
                    return lbl
            return "Snowboard"
        if sport == "Sci Freestyle":
            for kw, lbl in ((r"\bski[\s-]*cross|\bskicross\b", "Ski Cross"), (r"\bdual\s+moguls\b", "Dual Moguls"), (r"\bmoguls\b", "Moguls"), (r"\baerials\b", "Aerials"), (r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe")):
                if re.search(kw, low):
                    return lbl
            return "Sci Freestyle"
        if sport == "Biathlon & Fondo":
            is_xc = bool(re.search(r"\b(?:sci\s+di\s+fondo|fondo|langlauf|ski\s+de\s+fond|cross[\s-]*country|bieg\s+narciarski|b[ěe]h\s+na\s+ly[žz][íi]ch|tour\s+de\s+ski|davos|dobbiaco|toblach|val\s+di\s+fiemme|engadin|lahti|falun|cogne|drammen|goms|tecnica\s+(?:libera|classica)|tl\b|tc\b)\b", low))
            is_biat = bool(re.search(r"\b(?:biathlon|biatlon|inseguimento|pursuit|verfolgung|poursuite|annecy|grand[-\s]*bornand|hochfilzen|oberhof|ruhpolding|antholz|anterselva|pokljuka|ostersund|östersund|nove\s+mesto|nové\s+město|kontiolahti|lenzerheide)\b", low))
            if re.search(r"\bski\s+classics\b", low):
                return "Ski Classics"
            if re.search(r"\bsalto\s+con\s+gli\s+sci|\bskispringen\b|\bski\s+jumping\b|\bsaut\s+[àa]\s+ski\b|\bskoki|\bskoky\b", low):
                return "Salto con gli Sci"
            if re.search(r"\bcombinata\s+nordica|\bnordic\s+combined\b|\bnordische\s+kombination\b|\bcombin[ée]\s+nordique\b|\bseversk[áa]\s+kombinace\b|\bgundersen\b", low):
                seg_cn = "Salto" if re.search(r"\b(?:hs\d+|salto|trampolino|sprung|saut)\b", low) else ("Fondo" if re.search(r"\b(?:10\s*km|7[.,]5\s*km|5\s*km|fondo|lauf|gundersen)\b", low) else "")
                return f"Combinata Nordica{' • ' + seg_cn if seg_cn else ''}"
            if re.search(r"\bskiathlon\b", low):
                return "Sci di Fondo • Skiathlon"
            if re.search(r"\bteam\s+sprint|\bsprint\s+a\s+squadre|\bteamsprint\b", low):
                return "Sci di Fondo • Team Sprint"
            if re.search(r"\bstaffetta\s+mista|\bmixed\s+relay\b|\bmixed[-\s]*staffel\b|\brelais\s+mixte\b", low):
                return "Biathlon • Staffetta Mista"
            if re.search(r"\bstaffetta|\brelay\b|\bstaffel\b|\brelais\b|\bsztafeta\b", low):
                return "Sci di Fondo • Staffetta" if is_xc and not is_biat else "Biathlon • Staffetta"
            if re.search(r"\binseguimento|\bpursuit\b|\bverfolgung\b|\bpoursuite\b|\bna\s+dochodzenie\b", low):
                return "Sci di Fondo • Inseguimento" if is_xc and not is_biat else "Biathlon • Inseguimento"
            if re.search(r"\bmass\s*start|\bmassenstart\b|\bmassen\s*start\b|\bstartu\s+wsp[óo]lnego\b|\bmasowy\b", low):
                return "Sci di Fondo • Mass Start" if is_xc and not is_biat else "Biathlon • Mass Start"
            if re.search(r"\bsprint\b|\bsprinterski\b", low):
                tech = " (Tecnica Libera)" if re.search(r"\b(?:tecnica\s+libera|free\s+technique|freistil|\btl\b|skating)\b", low) else (" (Tecnica Classica)" if re.search(r"\b(?:tecnica\s+classica|classic|\btc\b|klassisch)\b", low) else "")
                return f"Sci di Fondo • Sprint{tech}" if is_xc and not is_biat else "Biathlon • Sprint"
            m_km = re.search(r"\b(10|15|20|30|50)\s*km\b", low)
            if m_km and is_xc:
                tech = " TL" if re.search(r"\b(?:tecnica\s+libera|free\s+technique|freistil|\btl\b)\b", low) else (" TC" if re.search(r"\b(?:tecnica\s+classica|classic|\btc\b)\b", low) else "")
                return f"Sci di Fondo • {m_km.group(1)} km{tech}"
            if re.search(r"\bindividuale|\bindividual\b|\beinzel\b|\bindividuel\b|\bindywidualny\b", low):
                return "Biathlon • Individuale"
            return "Sci di Fondo" if is_xc else ("Biathlon" if is_biat else "")
        if re.search(r"\b(?:riesenslalom|slalom\s+g[ée]ant|giant\s+slalom|slalom\s+gigante|gigante)\b", low):
            return "Slalom Gigante"
        if re.search(r"\bsuper[-\s]*g\b", low):
            return "Super-G"
        if re.search(r"\b(?:discesa|abfahrt|descente|downhill)\b", low):
            return "Discesa Libera"
        return "Slalom" if re.search(r"\bslalom\b", low) else ("Combinata" if re.search(r"\bkombinat|combin\b", low) else "Sci Alpino")

    spec = detect_spec(low_title) or detect_spec(low_all) or sport
    is_dp = bool(re.search(r"\b(?:danza|dance|coppie|pairs)\b", spec, re.I))
    has_w = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women|kobiet|ženy|zeny|žene)\b|\(\s*f\s*\)", low_all))
    has_m = bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men|m[ęe][żz]czyzn|muži|muzi|muškarci)\b|\(\s*[mh]\s*\)", low_all))
    gen = "" if is_dp else ("Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ("Misto" if re.search(r"\b(?:misto|mista|mixed)\b", low_all) else ""))))
    tier_jr = "Juniores" if re.search(r"\b(?:junior|juniores)\b", low_all) else ""
    manche = "(1ª Manche)" if re.search(r"\b(?:1\.?\s*(?:lauf|manche|durchgang)|1[aª]\s*manche|1[èe]re\s*manche)\b", low_all) else ("(2ª Manche)" if re.search(r"\b(?:2\.?\s*(?:lauf|manche|durchgang)|2[aª]\s*manche|2[èe]me\s*manche)\b", low_all) else ("(Qualificazioni)" if re.search(r"\bqualif", low_all) else ""))
    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t, re.I)), "")
    if not luogo:
        mv = re.search(r"\b(?:a|in|aus|da|dalle\s+nevi\s+di|sulle\s+nevi\s+di|from|à|au|en|w)\s+([A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,22}(?:\s+[A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,18})?)", t)
        if mv and not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo|skating|slalom|tecnica|libera|classica|velocit[àa]|ghiaccio|figura)\b", mv.group(1), re.I):
            luogo = re.sub(r"\b(\w+)\s+\1\b", r"\1", mv.group(1).strip(" .,:-/()"), flags=re.I)
    if not manche and sport == "Sci Alpino" and spec in ("Slalom", "Slalom Gigante") and dt is not None and not re.search(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|sun\s+valley|mont)\b", (luogo or "").lower()):
        mins_d = dt.hour * 60 + dt.minute
        manche = "(1ª Manche)" if 480 <= mins_d < 705 else ("(2ª Manche)" if 720 <= mins_d <= 930 else "")
    base_comp = ("Grand Prix (Finali)" if "final" in low_all else "Grand Prix") if (sport == "Pattinaggio" and "grand prix" in low_all) else ("World Tour" if (sport == "Pattinaggio" and "short track" in spec.lower() and "world tour" in low_all) else "Coppa del Mondo")
    comp, ev = (f"{base_comp} • {luogo}" if luogo else base_comp), " ".join(p for p in (spec, tier_jr, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low, classe = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower(), sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low):
        classe = "Formula E"
    elif sport == "MotoGP":
        for src in (head_low, all_low):
            for pat, lbl in ((r"\bmoto\s*3\b", "Moto3"), (r"\bmoto\s*2\b", "Moto2"), (r"\bsuperbike\b|\bwsbk\b", "Superbike"), (r"\bmoto\s*gp\b", "MotoGP")):
                if re.search(pat, src):
                    classe = lbl
                    break
            if classe != sport:
                break
    sess = ""
    for src in (head_low, all_low):
        for pat, lbl in ((r"\b(?:test\w*|shakedown|prove\s+test)\b", "Test"), (r"\b(?:qualif\w*|qp|q[123]|grid)\b", "Qualifiche"), (r"\bsprint\w*", "Gara Sprint"), (r"\b(?:gara|gare|race|course|carrera|e-?prix|grand\s+prix|gro[ßs]er\s+preis)\b|[a-zäöüß]*rennen\b", "Gara"), (r"\b(?:prove\s*libere|libere|free\s*practice|practice|training|essai|fp[1234]|ft[123]|warm\s*up)\b", "Prove Libere")):
            if re.search(pat, src):
                sess = lbl
                break
        if sess:
            break
    if not sess and sport == "MotoGP" and dt is not None and "test" not in all_low:
        sess = "Gara" if (dt.weekday() == 6 and 9 <= dt.hour <= 16) else ("Qualifiche" if (dt.weekday() == 5 and 10 <= dt.hour <= 14) else "")
    gp = next((label for pat, label in MOTORS_VENUES if re.search(pat, all_low)), "")
    if sess == "Test" and gp:
        luogo = gp.replace("GP ", "")
        return f"{classe} • Test {luogo}", f"{classe} - Test ({luogo})"
    comp, ev = (f"{classe} • {gp}" if gp else classe), " - ".join(p for p in (classe, sess) if p)
    return comp, (f"{ev} ({gp})" if gp else ev)


def _estrai_dettaglio_desc(desc, sport):
    for frase in re.split(r"[.\n!]+", desc or ""):
        f = re.sub(r"\s+", " ", frase).strip(" -–—:•")
        if 5 <= len(f) <= 85 and not re.search(r"\b(?:telecronaca|commento|a\s+cura\s+di|replica|regia|rai\s*sport|coverage\s+from|further\s+coverage|action\s+from)\b", f, re.I) and f.lower() != sport.lower():
            return traduci_testo_it(f)
    return ""


def arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=None):
    t, st, d = _norm_apos(title).strip(), _norm_apos(sub_title).strip(), _norm_apos(desc).strip()
    head_info, all_info = f"{t} {st} {cats}".strip(), f"{t} {st} {d}".strip()
    if sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton", "Biathlon & Fondo", "Pattinaggio"):
        return estrai_winter_dettagli(sport, all_info, title_text=f"{t} {st}".strip(), dt=dt)
    if sport in ("MotoGP", "Formula 1"):
        return estrai_motori_dettagli(sport, t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, f"{head_info} {d[:180]}", re.I)), "")
    if not comp:
        c_clean = traduci_testo_it((cats or "").strip())
        is_gen = bool(re.match(r"^(?:sport\w*(?:\s+[a-z\s-]+)?|sports\w*(?:\s+[a-z\s-]+)?|esporte\w*(?:\s+[a-z\s-]+)?|:?[šs]port|altro|altri|evento|tv|spor|fotbal|nogomet|fudbal|labdarúgás|[ée]l[őo]\s*k[öo]zvet[íi]t[ée]s|k[öo]zvet[íi]t[ée]s|p[řr]enos|transmisja|calcio|basket(?:\s*&\s*nba)?|basketbol|pallavolo|voleybol|volejbal|odbojka|siatk[óo]wka|pallamano|hentbol|rukomet|handball|k[ée]zilabda|pallanuoto|atletica|tennis|tenis|rugby|nuoto|ciclismo|golf|scherma|pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?|eiskunstlauf|eisschnelllauf|entertainment.*|kinderen.*|factual|futbolli.*|match\s+sconosciuto)$", c_clean or "", re.I))
        comp = c_clean if (c_clean and not is_gen) else sport

    if sport == "Tiro a Segno":
        low_s = all_info.lower()
        comp = "Coppa del Mondo • Finale" if re.search(r"\bfinal[ei]\b", f"{t} {st}".lower()) else "Coppa del Mondo"
        weapon = next((lbl for kw, lbl in (("automatica", "pistola automatica"), ("sportiva", "pistola sportiva"), ("aria compressa", "pistola ad aria compressa"), ("pistola", "pistola"), ("carabina", "carabina"), ("trap", "trap"), ("skeet", "skeet")) if kw in low_s), "")
        dist = "25 metri" if "25" in low_s else ("50 metri" if "50" in low_s else ("10 metri" if "10" in low_s else ""))
        gen = "femminile" if re.search(r"\b(?:donne|femminile|women)\b", low_s) else ("maschile" if re.search(r"\b(?:uomini|maschile|men)\b", low_s) else "")
        if weapon:
            prefix = "Tiro a segno, Finali Coppa del Mondo:" if "Finale" in comp else "Tiro a segno, Coppa del Mondo:"
            return comp, f"{prefix} {' '.join(p for p in ('finale' if 'Finale' in comp else '', gen, weapon, dist) if p)}"

    if sport == "Tennis" and re.search(r"\bopen\s+bls(?:\s+de\s+limoges)?\b|\bwta\s*125\s+limoges\b", all_info, re.I):
        comp = "WTA 125 Limoges • Open BLS (Francia)"
        if not (estrai_match_da_testo(t) or estrai_match_da_testo(st)):
            return comp, f"Open BLS Limoges ({'Singolare/Doppio' if re.search(r'singolar|doppio|final', all_info, re.I) else 'Tabellone Principale'} • Francia)"

    if sport == "Atletica" and re.search(r"\beuropei(?:\s+di)?\s+(?:corsa\s+campestre|cross)\b|\beuropean\s+cross\s+country\b", all_info, re.I):
        city = next((x for x in ("Antalya", "Lagoa", "Bruxelles") if x.lower() in all_info.lower()), "Belgrado (Serbia)")
        comp = f"Europei di Cross 2026 • {city}"
        if re.search(r"\bunder\s*20\b|\bu-?20\b", all_info, re.I) and dt is not None and 9 <= dt.hour <= 11:
            return comp, f"U20 / U23 / Staffetta Mista / Senior - {city}"
        if not re.search(r"\bsenior|u23|staffetta\b", all_info, re.I):
            return comp, f"Europei di Corsa Campestre - {city}"

    if sport == "Ciclismo" and re.search(r"\b(?:ciclo[\s-]*cross|cyclo[\s-]*cross)\b", all_info, re.I):
        cx_city = next((v for v in ("Glasgow", "Namur", "Hulst", "Antwerp", "Zonhoven", "Dendermonde", "Benidorm", "Hoogerheide", "Maasmechelen", "Gavere", "Flamanville", "Koksijde", "Tabor", "Dublin", "Besançon", "Sardegna", "Val di Sole") if re.search(rf"\b{re.escape(v)}\b", all_info, re.I)), "Glasgow (Scozia)" if dt and dt.strftime("%m-%d") == "12-13" else "")
        comp = f"Coppa del Mondo di Ciclocross • {cx_city}" if cx_city else "Coppa del Mondo di Ciclocross"
        gen_cx = "Donne Élite" if re.search(r"\b(?:donne|femminil|women)\b", all_info, re.I) else ("Uomini Élite" if re.search(r"\b(?:uomini|maschil|men)\b", all_info, re.I) else "")
        if not estrai_match_da_testo(t):
            return comp, f"Ciclocross{' ' + gen_cx if gen_cx else ''}{' - ' + cx_city if cx_city else ''}"

    if sport == "Snooker & Darts" and re.search(r"\b(?:pdc|world\s+darts|svetsko\s+prvenstvo|darts\s*wm|freccette|pikado)\b", all_info, re.I):
        comp = "Mondiali PDC Darts"
        return comp, (f"Mondiali PDC • {'Sessione Pomeridiana' if dt.hour < 17 else 'Sessione Serale'}" if dt is not None else "Mondiali PDC Darts")

    if paese == "Grecia" and comp in (sport, "Calcio", "Pallavolo", "Basket & NBA", "Pallanuoto"):
        low_gr = all_info.lower()
        if sport == "Calcio":
            if re.search(r"\b(?:apollon\s+kalamaria|laris|panionios|ellas\s+syrou|kalamata|iraklis|pas\s+giannina|chania|ilioupoli|makedonikos|niki\s+volou|aigaleo|kavala|kampaniakos|olympiacos\s*b|paok\s*b)\b", low_gr):
                comp = "Super League 2 (Grecia)"
            elif re.search(r"\b(?:olympiacos|panathinaikos|aek|paok|aris|ofi|asteras|atromitos|panetolikos|levadiakos|lamia|volos|kallithea|panserraikos)\b", low_gr):
                comp = "Coppa di Grecia" if re.search(r"cup|coppa|kypello", low_gr) else "Super League (Grecia)"
        elif sport == "Pallavolo":
            comp = "Volley League (Grecia)"
        elif sport == "Basket & NBA" and not re.search(r"\b(?:eurolega|euroleague|eurocup|nba|bcl)\b", low_gr):
            comp = "Basket League GBL (Grecia)"
        elif sport == "Pallanuoto":
            comp = "A1 Pallanuoto (Grecia)"

    if sport == "Cricket":
        m_odi = re.search(r"\b(1st|2nd|3rd|4th|5th)\s+(odi|test|t20i?)\b", head_info, re.I)
        if m_odi:
            ord_it = {"1st": "1°", "2nd": "2°", "3rd": "3°", "4th": "4°", "5th": "5°"}[m_odi.group(1).lower()]
            kind = "One Day International" if m_odi.group(2).lower() == "odi" else ("Test Match" if m_odi.group(2).lower() == "test" else m_odi.group(2).upper())
            comp = f"{kind} • {ord_it} Match"
        elif comp in ("Cricket", "T20") and re.search(r"\b(?:big\s*bash|\bbbl\b|melbourne|perth|renegades|scorchers|sixers|thunder|heat|strikers|hurricanes)\b", all_info, re.I):
            comp = "Big Bash League"

    if sport == "Basket & NBA":
        low_b = all_info.lower()
        if re.search(r"\b(?:le\s+mans|galatasaray|paok|murcia|bilbao|unicaja|tenerife|aek|promitheas|peristeri|reggio\s+emilia|tortona|derthona|trieste|sassari|brindisi|bursaspor|karşıyaka|karsiyaka|n[yý]mburk|slavia\s+praha|ostende|bonn|ludwigsburg|chemnitz|manresa|szombathely|igokea|w[üu]rzburg|vechta|nanterre|saint-quentin|salon\s+vilpas|vilpas)\b", low_b) and comp in ("Serie A", "Basket & NBA", "Champions League"):
            if re.search(r"\b(?:champions\s+league|\bbcl\b|basketball\s+champions)\b", low_b) or (re.search(r"\ble\s+mans\b", low_b) and re.search(r"\btortona\b|\bderthona\b", low_b)):
                comp = "Basketball Champions League"
        if comp in ("Basket & NBA", "Sports Basketball") and re.search(r"\b(?:serie\s*a|lba|lega\s+basket|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|brescia|trento|sassari|varese|trieste|reggio\s+emilia|treviso|pistoia|scafati|cremona|napoli)\b", all_info, re.I):
            if paese in ("Italia", "DAZN Free Italia") or re.search(r"\b(?:serie\s*a|lba|lega\s+basket)\b", all_info, re.I):
                comp = "Serie A"

    if sport == "Rugby" and comp in ("Rugby", "Sports Rugby"):
        urc_teams = re.findall(r"\b(?:benetton|treviso|zebre|glasgow|leinster|munster|ulster|connacht|cardiff|ospreys|scarlets|dragons|edinburgh|stormers|bulls|sharks|lions)\b", all_info, re.I)
        top14_teams = re.findall(r"\b(?:stade\s+fran[çc]ais|toulouse|tolosa|racing\s*92|la\s+rochelle|clermont|bordeaux|ubb|toulon|lyon|castres|montpellier|perpignan|bayonne|pau|section\s+paloise)\b", all_info, re.I)
        prem_teams = re.findall(r"\b(?:northampton|leicester|saracens|harlequins|exeter|bristol|bath|gloucester|sale|newcastle)\b", all_info, re.I)
        it_elite = re.findall(r"\b(?:petrarca|rovigo|viadana|valorugby|fiamme\s+oro|colorno|mogliano|lyons|vicenza|biella|parabiago)\b", all_info, re.I)
        if len({x.lower() for x in it_elite}) >= 2 or re.search(r"\bserie\s*a\s*[eé]lite\b", all_info, re.I):
            comp = "Serie A Élite"
        elif len({x.lower() for x in urc_teams}) >= 2 and not top14_teams and not prem_teams:
            comp = "United Rugby Championship"
        elif len({x.lower() for x in top14_teams}) >= 2 and not urc_teams and not prem_teams:
            comp = "Top 14"
        elif (urc_teams and top14_teams) or (urc_teams and prem_teams) or (top14_teams and prem_teams):
            comp = "Champions Cup"

    if sport == "Pallavolo":
        low_v = f"{all_info} {cats}".lower()
        if re.search(r"\b(?:beach\s*volley|beachvolley|beach\s+pro\s+tour|itapema)\b", low_v):
            comp = "Beach Pro Tour Elite16 • Itapema (Brasile)" if "itapema" in low_v else "Beach Pro Tour Elite16"
            if "itapema" in low_v and not estrai_match_da_testo(re.sub(r"\btoday\b", "", t, flags=re.I)):
                m_day = re.search(r"\bday\s*(\d+)\b", low_v)
                day_lbl = f" (Giorno {m_day.group(1)} • Finali)" if m_day and int(m_day.group(1)) >= 5 else (f" (Giorno {m_day.group(1)})" if m_day else "")
                return comp, f"Beach Pro Tour Elite16 - Itapema (Brasile){day_lbl}"
        cw_w = r"\b(?:vak[ıi]fbank|eczac[ıi]ba[şs][ıi]|ezcacibasi|zhetysu|žetysu|nec\s+red\s+rockets|sesi\s+(?:volei\s+)?bauru|bauru|dentil\s+praia|praia\s+clube|osasco|orlando\s+valkyries|alianza\s+lima|club\s+alianza|al[\s-]*ahly|eal\s+ahly)\b"
        cw_m = r"\b(?:sada\s+cruzeiro|praia\s+clube\s*\(m\)|foulad\s+sirjan|shahdab\s+yazd|al\s+rayyan|foolad)\b"
        if (re.search(cw_w, low_v) or re.search(cw_m, low_v) or re.search(r"\b(?:club\s+world|mundial\s+de\s+clubes|mondiale\s+per\s+club|ms\s+klub[ůu]|d[üu]nya\s+kul[üu]pler)\b", low_v)) and not re.search(r"\b(?:sultanlar|efeler|serie\s+a1|superlega|cev\s+champions)\b", low_v):
            comp = "Mondiale per Club Femminile" if (re.search(cw_w, low_v) or re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|kad[ıi]nlar|conegliano|scandicci)\b", low_v)) else ("Mondiale per Club Maschile" if re.search(r"\b(?:maschil[ei]|uomini|masculino|men|erkekler|perugia|civitanova|trento|cruzeiro)\b", low_v) else "Mondiale per Club")
        elif re.search(r"\b(?:cev\s+cup|coppa\s+cev|puchar\s+cev|pokal\s+cev)\b", low_v) or (re.search(r"\bpiacenza\b", low_v) and re.search(r"\b(?:[šs]tip|stip|ugd)\b", low_v)):
            comp = "CEV Cup Maschile" if re.search(r"\b(?:maschil[ei]|uomini|men|piacenza|[šs]tip|stip)\b", low_v) else ("CEV Cup Femminile" if re.search(r"\b(?:femminil[ei]|donne|women)\b", low_v) else "CEV Cup")
        elif comp in ("Serie A", "Pallavolo"):
            comp = "Serie A1 Femminile" if re.search(r"\bfemminil[ei]|donne|fineco\b", low_v) else ("SuperLega" if re.search(r"\bmaschil[ei]|uomini\b", low_v) else comp)
        elif comp == "Champions League":
            if re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|frauen|damen|kobiet|ženy|conegliano|milano|scandicci|novara|vak[ıi]fbank|eczac[ıi]ba[şs][ıi]|ezcacibasi|developres|chemik|schweriner|mulhouse)\b", low_v) and not re.search(r"\ballianz\s+milano\b", low_v):
                comp = "Champions League Femminile"
            elif re.search(r"\b(?:maschil[ei]|uomini|masculino|men|herren|m[äa]nner|civitanova|lube|trento|trentino|perugia|verona|tours|montpellier|ziraat|panathinaikos|zawiercie|guaguas|lüneburg|luneburg|karlovarsko|jastrz[ęe]bski|resovia|knack|berlin)\b", low_v):
                comp = "Champions League Maschile"

    if sport == "Pallanuoto" and comp in ("Serie A", "Pallanuoto"):
        comp = "Serie A1 Femminile" if re.search(r"\bfemminil[ei]|donne\b", all_info, re.I) else ("Serie A1 Maschile" if re.search(r"\bmaschil[ei]|uomini\b", all_info, re.I) else comp)

    if sport == "Pallamano":
        low_all = f"{all_info} {cats}".lower()
        if comp in ("Pallamano", "Sports Handball", "Rukomet", "Handball", "Kézilabda"):
            if re.search(r"\b(?:evropsko|europsko|ehf\s+euro|handball-?em|h[åa]ndbold-?em|europei)\b", low_all):
                comp = "Europei"
            elif re.search(r"\b(?:champions\s+league|liga\s+prvaka|liga\s+[šs]ampiona)\b", low_all):
                comp = "Champions League"
            elif re.search(r"\b(?:european\s+league|europa\s+league|evropska\s+liga|europska\s+liga)\b", low_all):
                comp = "Europa League"
            elif re.search(r"\b(?:european\s+cup|kup\s+evrope|europapokal)\b", low_all):
                comp = "European Cup"
            elif re.search(r"\b(?:world|svjetsko|svetsko|mondiali|ihf)\b", low_all):
                comp = "Mondiali"
        if not re.search(r"\b(?:femminil[ei]|maschil[ei])\b", comp, re.I):
            is_f = bool(re.search(r"\(\s*[žz]\s*\)|\b(?:femminil[ei]|donne|feminino|women|frauen|damen|dames|femmes|feminin|femenin|n[őo]i|[žz]eny|zeny|[žz]ene|[žz]enski|kvinder|naiset|delo|gy[őo]ri|esbjerg|metz|csm\s+bucure|odense|brest|γυναικ[ώω]ν)\b|женщин", low_all))
            is_m = bool(re.search(r"\(\s*m\s*\)|\b(?:maschil[ei]|uomini|men|herren|m[äa]nner|hommes|masculin|f[ée]rfi|mu[žz]i|muzi|mu[šs]karci|mu[šs]ki|herrer|m[æa]nd|miehet|kiel|magdeburg|veszpr[ée]m|aalborg|f[üu]chse|f[üu]sche|wis[łl]a|szeged|bar[çc]a|ανδρ[ώω]ν)\b|мужчин", low_all))
            if is_f and not is_m:
                comp = f"{comp} Femminile"
            elif is_m and not is_f:
                comp = f"{comp} Maschile"

    if sport == "Pallamano" and "europei femminili" in comp.lower() and "cluj" not in comp.lower() and "katowice" not in comp.lower():
        if re.search(r"\bkatowice\b|\bpolonia\b", all_info, re.I):
            comp = f"{comp} • Katowice (Polonia)" if "•" in comp else f"{comp} • Main Round (Katowice)"
        elif re.search(r"\bcluj\b|\bromania\b", all_info, re.I):
            comp = f"{comp} • Cluj-Napoca (Romania)" if "•" in comp else f"{comp} • Main Round (Cluj-Napoca)"

    fase = estrai_fase_it(f"{head_info} {d[:180]}" if sport == "Pallamano" else head_info, sport=sport)
    if fase and fase.lower() not in comp.lower():
        comp = f"{comp} • {fase}"

    is_crk = sport == "Cricket"
    match_desc = estrai_match_da_testo(d) if len(re.findall(r"\s+(?:vs\.?|[-–—x×])\s+", d)) <= 2 else None
    match_str = estrai_match_da_testo(t) or estrai_match_da_testo(st) or match_desc
    if sport == "UFC & MMA" and ":" in t and "(" in t:
        ev = t
    elif match_str:
        match_str = traduci_evento_it(match_str, is_cricket=is_crk)
        ev = f"NFL: {match_str}" if comp.startswith("NFL") and "nfl" not in match_str.lower() else match_str
    elif st and len(st) >= 4 and st.lower() not in t.lower() and not re.match(r"^(?:sport|202\d|live|diretta|ao\s+vivo|em\s+direto)$", st, re.I):
        ev = traduci_evento_it(f"{t}: {st}" if len(t) < 28 else st, is_cricket=is_crk)
    else:
        ev = traduci_evento_it(t, is_cricket=is_crk)

    if re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|calcio|fotbal|fudbal|nogomet|basket|pallavolo|pallamano|nuoto|ciclismo|hockey|rugby|golf|scherma|sport|pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?)$", ev.strip(), re.I):
        extra_d = _estrai_dettaglio_desc(d, sport)
        if extra_d:
            ev = extra_d
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    tl, cl = _norm_apos(title_text).lower(), _norm_apos(cats_text).lower()
    tl_with_cats, t = f"{tl} {cl}".strip(), _norm_apos(full_text_for_checks or title_text).lower()
    t_norm = re.sub(r"\s*[-–—]\s*", " ", t)

    if re.match(r"^(?:liga\s+\w+|eurocup)\s*[-–—]\s*mecz$", tl.strip()) or (cl and re.search(NON_SPORT_CATS_REGEX, cl, re.I)):
        return None
    if re.search(r"\b(?:chevalier|princesse|dessin\s*anim[ée]|feuilleton|t[ée]l[ée]film|s\d+\s*e\d+|s[ée]rie\s+tv|jeunesse)\b", t):
        return None
    if canale in ("Sportitalia", "SoloCalcio"):
        if re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1)\b", t) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", t):
            return None
        if re.search(r"\b(?:aspettando|diretta\s+stadio|sportitalia\s+live|cronaca|speciale\s+serie\s+a)\b", tl):
            return None

    if (re.search(r"\baustralian\s+open\b", t) and NOW.month not in (1, 2)) or (re.search(r"\broland\s+garros\b", t) and NOW.month not in (5, 6)) or (re.search(r"\bwimbledon\b", t) and NOW.month not in (6, 7)):
        return None
    if (canale == "SuperTennis") or re.search(r"\b(?:tennis|atp|wta|slam|federer|nadal|djokovic|sinner|alcaraz|sabalenka|swiatek|rybakina|gauff|paolini)\b", t):
        for pat, m_ok in ((r"\bus\s+open\b", (8, 9)), (r"\b(?:atp\s+finals|wta\s+finals|nitto\s+atp)\b", (11,)), (r"\bnext\s+gen\s+atp\b", (11, 12)), (r"\b(?:internazionali(?:\s+d['’]italia|\s+bnl)?|foro\s+italico)\b", (5,)), (r"\b(?:indian\s+wells|miami\s+open)\b", (3,)), (r"\bmonte[-\s]*carlo\b", (4,)), (r"\bmadrid\s+open\b", (4, 5)), (r"\bcincinnati\b", (8,)), (r"\bshanghai\b", (10,)), (r"\b(?:rolex\s+)?paris\s+masters\b", (10, 11))):
            if re.search(pat, t) and NOW.month not in m_ok:
                return None

    if any(p in t or p in t_norm for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl) or BANNED_EVENT_RE.search(t):
        return None
    if re.search(REPLAY_REGEX, tl) or (re.search(REPLAY_REGEX, t) and not re.search(LIVE_WORDS_REGEX, tl)):
        return None
    if ha_anno_passato(tl) or any(re.search(pat, t) for pat in ESCLUDI_SPORT_REGEX) or re.search(CANALI_BR_ESCLUSI_REGEX, t) or re.search(BR_VOLLEY_EXCL_REGEX, t):
        return None
    is_u17_u20_wc = bool(re.search(r"\b(?:fifa\s+u-?(?:17|20)|(?:mondiali|coppa\s+del\s+mondo|world\s+cup|copa\s+(?:del\s+)?mundo|copa\s+mundial|campionato\s+del\s+mondo|cto\.?\s*mundo|europei|euro\s*202\d)[^.\n]{0,35}(?:under\s*(?:17|19|20|21)|u-?(?:17|19|20|21)|sub[-\s]?(?:17|19|20|21))|(?:under\s*(?:17|20)|u-?(?:17|20)|sub[-\s]?(?:17|20))[^.\n]{0,35}(?:mondiali|world\s+cup|coppa\s+del\s+mondo|copa\s+mundial)|(?:italia|italy|spagna|spain)[^.\n]{0,20}(?:u-?17|under\s*17))\b", t))
    if not is_u17_u20_wc and re.search(SECONDA_DIVISIONE_REGEX, t):
        return None
    if re.search(CALCIO_FEMMINILE_REGEX, t) and not re.search(r"\b(?:pallavolo|volley|v[ôo]lei|v[óo]leibol|voleybol|pallamano|handball|andebol|h[áa]zen[áa]|pallanuoto|water\s*polo|waterpolo|sci\s+freestyle|freestyle|skicross|ski\s+cross|sci|snowboard|bob|skeleton|slittino|short\s*track|speed\s+skating|biathlon|nuoto|atletica|scherma|fioretto|spada|sciabola)\b", t):
        return None
    if re.search(TR_MINOR_CALCIO_REGEX, t) and not re.search(EURO_CUPS_REGEX, t):
        return None
    if not re.search(EURO_CUPS_REGEX, t):
        if re.search(CZECH_CALCIO_REGEX, t) or re.search(HUNGARY_CALCIO_REGEX, t) or re.search(CROATIA_CALCIO_REGEX, t) or re.search(POLAND_CALCIO_REGEX, t) or re.search(DANISH_CALCIO_REGEX, t) or re.search(CYPRUS_CALCIO_REGEX, t) or re.search(SLOVAKIA_CALCIO_REGEX, t) or re.search(RUSSIA_CALCIO_REGEX, t) or re.search(AUSTRIA_CALCIO_REGEX, t) or re.search(SERBIA_CALCIO_REGEX, t) or re.search(ALBANIA_CALCIO_REGEX, t) or re.search(MONTENEGRO_CALCIO_REGEX, t) or re.search(UK_MINOR_CALCIO_REGEX, t) or re.search(SPAIN_MINOR_CALCIO_REGEX, t) or re.search(BOSNIA_CALCIO_REGEX, t):
            return None
        if re.search(ROMANIA_CALCIO_REGEX, t) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid|bistri[țt]a|timi[șs]oara)\b", t)):
            return None
        if re.search(COLOMBIA_CALCIO_REGEX, t) and not re.search(r"\b(?:libertadores|sudamericana|mondiali|world\s+cup|copa\s+am[ée]rica)\b", t):
            return None
    if re.search(AUSTRIA_BASKET_REGEX, t) or re.search(US_SOCCER_REGEX, t) or re.match(r"^\s*canada\s*$", tl):
        return None
    if not re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|concacaf\s+champions|asian\s+cup|olimp)\b", t):
        if re.search(AFRICA_ARAB_CALCIO_REGEX, t) or re.search(BR_STATALE_CALCIO_REGEX, t) or re.search(UZBEK_CALCIO_REGEX, t) or re.search(INDIAN_CALCIO_REGEX, t) or re.search(VENEZUELA_CALCIO_REGEX, t) or re.search(MEXICO_CALCIO_REGEX, t) or re.search(PERU_CALCIO_REGEX, t) or re.search(CENTROAMERICA_CALCIO_REGEX, t):
            return None

    is_match_or_race = bool(re.search(
        r"(\s+-\s+|\s+–\s+|\bvs?\.?\b|×|\s+x\s+|\s+@\s+|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto3|formula\s*1|f1|formula\s*e|superbike|ufc|qualif\w*|gara|race|rennen|sprint\w*|test|"
        r"slalom|riesenslalom|abfahrt|descente|discesa|super-?g|gigante|bob|bobsleigh|skeleton|slittino|luge|rodeln|rennrodeln|manche|semifinale|finale|quarti|ottavi|[čc]tvrtfin[áa]le|osmifin[áa]le|"
        r"ski[\s-]*cross|skicross|biathlon|biatlon|langlauf|ski\s+de\s+fond|sci\s+di\s+fondo|skispringen|ski\s+jumping|saut\s+[àa]\s+ski|nordische\s+kombination|combinata\s+nordica|combin[ée]\s+nordique|"
        r"snowboard|halfpipe|slopestyle|moguls|big\s*air|eiskunstlauf|eisschnelllauf|short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|weltcup|world\s+cup|coppa\s+del\s+mondo|"
        r"ciclo[\s-]*cross|cyclo[\s-]*cross|europei\s+di\s+cross|open\s+bls|beach\s*volley|beach\s+pro\s+tour|itapema|big\s*bash|\bbbl\b|fioretto|spada|sciabola|scherma|fencing)\b)",
        tl,
    ))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t) or re.search(MAGAZINE_NO_MATCH_REGEX, tl) or re.search(MAGAZINE_NO_MATCH_REGEX, t))):
        return None
    if canale in ("Sky Sport F1", "Sky Sports F1", "Sky Sport F1 DE", "DAZN F1 ES") and re.search(r"\b(?:grand\s+prix|gro[ßs]er\s+preis|gp|qualif\w*|sprint|race|rennen|practice|free\s+practice|training)\b", tl):
        return "Formula 1"
    if canale in ("Sky Sports Cricket", "Sky SpCricket") and is_match_or_race:
        return "Cricket"

    def valida_sport(sport_name):
        if sport_name == "Calcio":
            if re.search(r"\b(?:gp|gran\s+premio|grand\s+prix|motogp|moto\s*[23]|formula\s*1|f1|formula\s*e|rennen|trofeo\s+pirelli|superbike|liga\s+endesa|liga\s+acb|\bacb\b|v[ôo]lei|v[óo]leibol|voleybol|pallavolo|volley|andebol|handball|basquet|basquetebol|basketball|h[óo]quei|futsal|serie\s*a\s*[eé]lite|the\s+rugby\s+channel)\b", t):
                return None
            if re.search(r"\b(?:çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|eurocup\s+women|euroleague\s+women)\b", t):
                return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t) and (paese not in ("Italia", "DAZN Free Italia", "", "Europa") or re.search(r"\b(?:brasil|brasileir|argentin|ecuador|colombia|chile|rugby|basket|volley|pallavolo)\b", t)):
                return None
            if not re.search(EURO_CUPS_REGEX, t) and (re.search(SWISS_LEAGUE_REGEX, t) or re.search(SWISS_CLUBS_REGEX, t)):
                return None
        elif sport_name == "Basket & NBA":
            if re.search(BASKET_FEMMINILE_REGEX, t) or re.search(r"\b(?:college\s+basket\w*|ncaab|ncaaw|ncaa\s+basket\w*|big\s*10|big\s*ten|big\s*12|big\s*east|sec/acc)\b", t) or re.search(AUSTRIA_BASKET_REGEX, t):
                return None
            if paese == "Turchia" and not re.search(r"\b(?:nba|eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|mondiali|europei|eurobasket|world\s+cup)\b", t):
                return None
            if not re.search(BASKET_EURO_CUPS_REGEX, t) and (re.search(SERBIA_BASKET_REGEX, t) or re.search(GREEK_BASKET_REGEX, t) or re.search(TURKISH_BASKET_REGEX, t) or paese in ("Polonia", "Turchia")):
                return None
            if (paese == "Portogallo" or re.search(PT_BASKET_REGEX, t)) and not re.search(r"\b(?:nba|eurolega|euroleague|eurocup|acb|endesa|fiba|champions\s+league|mondiali|europei)\b", t):
                return None
        elif sport_name == "Golf":
            if not re.search(GOLF_MAJORS_REGEX, t) or re.search(r"\b(?:tennis|atp|wta|vw|volkswagen|tuning|schraubersoap|gti|tdi|automobil\w*|mini-?golf|minigolf|challenge|afrasia|millennium|mauritius|tgl)\b", t):
                return None
        elif sport_name == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, t):
            return None
        elif sport_name == "Pallanuoto" and paese != "Grecia" and not re.search(ITALIAN_WATERPOLO_REGEX, t):
            return None
        elif sport_name == "Pallamano" and not re.search(HANDBALL_EURO_REGEX, t):
            return None
        elif sport_name == "Pallavolo":
            if re.search(BR_VOLLEY_EXCL_REGEX, t) or re.search(AUSTRIA_BASKET_REGEX, t) or re.search(r"\bserie\s*b(?:kt)?\b", t):
                return None
            if paese == "Brasile YouTube" and not re.search(r"\b(?:champions\s+league|liga\s+dos\s+campe[õo]es|cev|vnl|mondial\w*|mundial\w*|club\s+world|world\s+cup|olimp|europei|europeu|beach\s*volley|beach\s+pro\s+tour|itapema)\b", t):
                return None
            if (paese in ("Portogallo", "Polonia") or re.search(POLAND_VOLLEY_REGEX, t)) and not re.search(r"\b(?:champions\s+league|liga\s+dos\s+campe[õo]es|cev|vnl|world\s+cup|mondiali|world\s+championship|europei|club\s+world|mundial|beach\s*volley|beach\s+pro\s+tour)\b", t):
                return None
        elif re.search(r"\bserie\s*b(?:kt)?\b", t):
            return None
        return sport_name

    if cl:
        for sport, patterns in REGOLE_SPORT:
            if sport != "Calcio" and any(re.search(pat, cl) for pat in patterns):
                res = valida_sport(sport)
                if res is not None:
                    return res
    for sport, patterns in REGOLE_SPORT:
        if any(re.search(pat, tl) for pat in patterns):
            res = valida_sport(sport)
            if res is not None:
                return res
    if cl:
        for sport, patterns in REGOLE_SPORT:
            if any(re.search(pat, tl_with_cats) for pat in patterns):
                res = valida_sport(sport)
                if res is not None:
                    return res
    if canale_solo_sport and re.search(r"(\bx\b|vs\.?|×|\s-\s|\s–\s|\s—\s|\s·\s|\s@\s|\s/\s|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}-[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,})", tl):
        if re.search(r"\bserie\s*b(?:kt)?\b", t) or re.search(BASKET_FEMMINILE_REGEX, t) or re.search(BR_VOLLEY_EXCL_REGEX, t):
            return None
        return "Match Sconosciuto"
    return None
