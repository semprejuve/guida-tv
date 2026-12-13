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
BAKU_TZ = ZoneInfo("Asia/Baku")
BUCHAREST_TZ = ZoneInfo("Europe/Bucharest")
LISBON_TZ = ZoneInfo("Europe/Lisbon")
TIRANE_TZ = ZoneInfo("Europe/Tirane")
ATHENS_TZ = ZoneInfo("Europe/Athens")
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


def http_get(url, headers=None, timeout=20, impersonate=True):
    hdrs = headers or HEADERS
    cffi_sess = _get_cffi_session() if impersonate else None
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
    return req_sess.get(url, headers=hdrs, timeout=min(timeout, 12))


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
            "La 1": _ch("https://www.rtve.es/play/videos/directo/la-1/", ["la 1", "la 1 hd", "tve 1"], ["la.1.es"]),
            "La 2": _ch("https://www.rtve.es/play/videos/directo/la-2/", ["la 2", "la 2 hd", "tve 2"], ["la.2.es"]),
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
            "TV3": _ch("https://www.ccma.cat/3cat/directes/tv3/", ["tv3", "tv3 cat"], ["tv3.es", "tv3cat.es"]),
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
            **{f"DAZN {i} ES": _ch("https://www.dazn.com/es-ES/home", [f"dazn {i}", f"dazn {i} hd", f"dazn {i} es", f"dazn {i} bar"], [f"dazn.{i}.es", f"dazn.{i}.bar.es"], True, "pay") for i in range(1, 5)},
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
