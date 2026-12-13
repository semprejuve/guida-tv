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
    REGOLE_SPORT = [
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b", r"\bipl\b", r"\bbig\s*bash\b", r"\bkfc\s*bbl\b", r"\bbbl\b", r"\b(?:renegades|scorchers|sixers|hurricanes|strikers)\b", r"\btest\s+match\b", r"\btest\s+cricket\b", r"\btest\s+series\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b", r"\bfossa\s+olimpica\b", r"\bskeet\b", r"\btrap\b", r"\bsportovn[íi]\s+st[řr]elb[aě]\b", r"\bsportschie[ßs]en\b"]),
    ("Bob & Skeleton", [r"\bbob\b", r"\bbobsleigh\b", r"\bskeleton\b", r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\brennrodeln\b", r"\bmonobob\b", r"\bbob\s+a\s+[24]\b", r"\b(?:2er|4er)[\s-]*bob\b", r"\bzweierbob\b", r"\bviererbob\b", r"\bfil\s+luge\b", r"\bsanki\b", r"\bsan[ěe]\b"]),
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
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette)\b|снукер|дартс"]),
    ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten|esgrima|escrime|szermierka|fioretto|spada|sciabola|foil|sabre|[eé]p[eé]e|federscherma|fencing\s*tv|\bfie\b)\b|фехтование"]),
    ("Vela", [r"\b(?:vela|sailing)\b"]),
    ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\w*\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b", r"\bsepak\s*bola\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b", r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b",
        r"\bscottish\s+premiership\b", r"\bchance\s+liga\b", r"\bfortuna\s+liga\b", r"\bsuper\s+league\s*2\b", r"\bintercontinental\s+cup\b", r"\bchallenger\s+cup\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b", r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b", r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\b(?:celta|villarr?eal|sevilla|sevilha|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|celtic|rangers|anderlecht|club\s+brugge|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\u05db\u05d3\u05d5\u05e8\u05d2\u05dc", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
    ]),
]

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
    (r"\b(?:ehf\s+|cev\s+)?champions\s+league\b|\bchampions\s+v[ôo]lei\b|\bliga\s+dos\s+campe[õo]es(?:\s+de\s+v[ôo]lei)?|liga\s+campionilor|liga\s+mistr[ůu]|liga\s+prvaka|liga\s+[šs]ampiona|liga\s+mistrz[óo]w|лига\s+чемпионов|\bлч\b", "Champions League"),
    (r"\b(?:uefa\s+|ehf\s+)?europa\s+league\b|\beuropean\s+league\b|e[uv]ropska\s+liga|liga\s+europy|лига\s+европы|\bле\b", "Europa League"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b|konferencijska\s+liga|liga\s+konferencija|liga\s+konferencji|лига\s+конференций|\bлк\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b|liga\s+nacija|liga\s+narod[óo]w|лига\s+наций", "Nations League"),
    (r"\b(?:urc|united\s+rugby\s+championship)\b", "United Rugby Championship"), (r"\b(?:investec\s+champions|champions\s+cup)\b", "Champions Cup"),
    (r"\b(?:epcr\s+challenge|challenge\s+cup)\b", "Challenge Cup"), (r"\btop\s*14\b", "Top 14"), (r"\b(?:gallagher\s+)?premiership\s+rugby\b", "Premiership Rugby"),
    (r"\bserie\s*a\s*[eé]lite\b", "Serie A Élite"),
    (r"\bliga\s+endesa\b|\bliga\s+acb\b|\bacb\b", "Liga Endesa"),
    (r"\b(?:chance\s+liga|fortuna\s+liga|1\.?\s*liga\s+(?:ceca|czech)|campionato\s+ceco|campeonato\s+(?:t)?checo|česk[áa]\s+liga|\bcheco\b)\b", "Chance Liga (Rep. Ceca)"),
    (r"\b(?:scottish\s+premiership|william\s+hill\s+premiership|cinch\s+premiership|campionato\s+scozzese|campeonato\s+escoc[êe]s)\b", "Scottish Premiership"),
    (r"\bsuper\s+league\s*2\b", "Super League 2 (Grecia)"),
    (r"\bgreek\s+cup\b|\bcoppa\s+di\s+grecia\b|\bkypello\s+elladas\b", "Coppa di Grecia"),
    (r"\bvolley\s+league\b", "Volley League (Grecia)"),
    (r"\bstoiximan\s+gbl\b|\bgreek\s+basket\s+league\b|\ba1\s+ethniki\b", "Basket League GBL (Grecia)"),
    (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1?\s+maschile\b", "SuperLega"), (r"\bsuper\s*lega\b", "SuperLega"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bserie\s*a\b|\bcampeonato\s+italiano\b|\b(?:talijanska|italijanska)\s+liga\b|\bliga\s+w[łl]oska\b|серия\s+а|campionatul\s+italiei", "Serie A"),
    (r"\bcoppa\s+italia\b|\bcopa\s+da\s+it[áa]lia\b|кубок\s+италии", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|\bcampeonato\s+alem[ãa]o\b|\b(?:nema[čc]ka|njema[čc]ka)\s+liga\b|бундеслига\w*", "Bundesliga"), (r"\bdfb[-\s]*pokal\b|\bcopa\s+da\s+alemanha\b", "Coppa di Germania"),
    (r"\bla\s*liga\b|\bcampeonato\s+espanhol\b|\b[šs]pan(?:sk|jolsk)a\s+liga\b|\bliga\s+hiszpa[ńn]ska\b|ла\s+лига\w*", "LaLiga"),
    (r"\bpremier\s+league\b|\bcampeonato\s+ingl[êe]s\b|\bengleska\s+liga\b|\bliga\s+angielska\b|\bапл\b|чемпионат\s+англии", "Premier League"),
    (r"\bfa\s+cup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"), (r"\bcopa\s+del\s+rey\b|\bcopa\s+do\s+rei\b|кубок\s+испании", "Coppa del Re"),
    (r"\bligue\s*1\b|\bcampeonato\s+franc[êe]s\b|\bfrancuska\s+liga\b|\bliga\s+francuska\b|лига\s+1", "Ligue 1"), (r"\bcoupe\s+de\s+france\b|\bcopa\s+da\s+fran[çc]a\b", "Coppa di Francia"),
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
    (r"\b(?:ehf\s+euro|handball-?em|h[åa]ndbold-?em|ep\s+(?:u\s+)?rukomet\w*|european\s+(?:women'?s\s+|men'?s\s+)?handball\s+championship|european\s+championships?|campionati\s+europei|europei|e[uv]ropsko\s+prvenstvo|campeonato\s+(?:de\s+)?europa|mistrzostwa\s+europy)\b", "Europei"),
    (r"\b(?:world\s+championships?|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei]|mundial|svjetsko\s+prvenstvo|svetsko\s+prvenstvo)\b", "Mondiali"),
    (r"\bчемпионат\s+азии\b", "Campionati Asiatici"),
    (r"\b(?:coppa\s+del\s+mondo|weltcup|coupe\s+du\s+monde|world\s+cup)\b|кубок\s+мира|puchar\s+[śs]wiata|pucharu\s+[śs]wiata|sv[ěe]tov[ýy]\s+poh[áa]r", "Coppa del Mondo"),
]


def _exp_map(groups):
    return {k: v for v, ks in groups.items() for k in ks}


SQUADRE_IT = _exp_map({
    "Germania": ["germany", "deutschland", "allemagne", "alemanha", "alemania", "německo", "nemecko", "niemcy", "germania", "γερμανία", "németország"],
    "Spagna": ["spain", "spanien", "espagne", "espanha", "espana", "españa", "španělsko", "hiszpania", "spania", "ισπανία", "spanyolország", "španjolska"],
    "Francia": ["france", "frankreich", "franca", "frança", "francie", "francja", "franta", "franța", "γαλλία", "franciaország", "francuska", "frankrig"],
    "Inghilterra": ["england", "angleterre", "inglaterra", "anglia", "eng"],
    "Italia": ["italy", "italien", "italie", "itália", "itálie", "włochy", "ιταλία", "olaszország", "italija"],
    "Olanda": ["netherlands", "niederlande", "pays-bas", "holanda", "holland", "nizozemsko", "holandia", "paesi bassi", "olanda", "tarile de jos", "țările de jos", "ολλανδία", "hollandia", "países baixos", "paises baixos"],
    "Belgio": ["belgium", "belgien", "belgique", "belgica", "bélgica", "belgia"],
    "Svizzera": ["switzerland", "schweiz", "suisse", "suica", "suíça", "švýcarsko", "elvetia", "elveția", "ελβετία", "svájc", "szwajcaria"],
    "Portogallo": ["portugal", "portugalia", "πορτογαλία", "portugália"], "Austria": ["austria", "áustria", "österreich", "autriche", "rakousko", "αυστρία", "ausztria"],
    "Turchia": ["turkey", "türkiye", "turkiye", "türkei", "turquia", "turquía", "turecko", "turcja", "turcia", "τουρκία", "törökország"],
    "Polonia": ["poland", "polen", "pologne", "polônia", "polónia", "polonia", "polsko", "polska", "πολωνία", "lengyelország"],
    "Svezia": ["sweden", "schweden", "sverige", "suécia", "suecia", "švédsko", "szwecja", "suedia", "σουηδία", "svédország", "švedska"],
    "Norvegia": ["norway", "norwegen", "norge", "noruega", "norsko", "norvegia", "νορβηγία", "norvégia", "norveška"],
    "Danimarca": ["denmark", "dänemark", "danmark", "dinamarca", "dánsko", "dania", "danemarca", "δανία", "dánia", "danska"],
    "Finlandia": ["finland", "finnland", "suomi", "finsko", "finlanda"],
    "Scozia": ["scotland", "schottland", "écosse", "escócia", "szkocja", "sco"], "Galles": ["wales"], "Irlanda": ["ireland", "irland", "irlandia", "ire"],
    "Rep. Ceca": ["czech republic", "czechia", "tschechien", "república tcheca", "česko", "chéquia", "cehia", "csehország"],
    "Ungheria": ["hungary", "ungarn", "magyarország", "hungria", "hungría", "maďarsko", "węgry", "ungaria", "ουγγαρία", "mađarska"],
    "Croazia": ["croatia", "kroatien", "croácia", "hrvatska", "chorvatsko", "chorwacja", "croatia", "κροατία", "horvátország"],
    "Serbia": ["serbia", "serbien", "srbija", "sérvia", "srbsko", "σερβία", "szerbia"],
    "Grecia": ["greece", "griechenland", "grécia", "grecia", "ελλάδα", "görögország"], "Slovacchia": ["slovakia", "slovensko", "eslováquia", "eslovaquia", "slovacia", "szlovákia"],
    "Romania": ["romenia", "roménia", "românia", "rumunia", "ρουμανία", "románia", "rumänien", "rumunsko"],
    "Slovenia": ["eslovénia", "eslovenia", "slowenien", "słowenia", "σλοβενία", "szlovénia", "slovenija"],
    "Montenegro": ["μαυροβούνιο", "muntenegru", "crna gora", "montenegru", "montenegró", "černá hora", "cerna hora"],
    "Islanda": ["islândia", "islandia", "island", "islande", "islanda", "ισλανδία", "izland"],
    "Ucraina": ["ucrânia", "ucrania", "ukraine", "ukraina", "ουκρανία", "ukrajna"],
    "Macedonia del Nord": ["north macedonia", "macedónia do norte", "macedonia de nord", "severna makedonija"],
    "Isole Faroe": ["faroe islands", "ilhas faroé", "ilhas faroe", "faroe", "feröer", "wyspy owcze"],
    "Brasile": ["brazil", "brasil", "brasilien", "brésil"], "Stati Uniti": ["united states", "usa", "etats-unis", "etats unis", "états-unis"],
    "Messico": ["mexico", "méxico"], "Giamaica": ["jamaica"], "Giappone": ["japan", "japão"], "Corea del Sud": ["south korea"], "Cina": ["china"], "Gran Bretagna": ["great britain"],
    "Sudafrica": ["sa", "rsa", "south africa"], "Bangladesh": ["ban"], "India": ["ind"], "Australia": ["aus"],
    "Nuova Zelanda": ["nz", "nzl", "new zealand"], "Pakistan": ["pak"], "Sri Lanka": ["sl"], "West Indies": ["wi"], "Afghanistan": ["afg"], "Zimbabwe": ["zim"],
    "Emirati Arabi Uniti": ["uae", "united arab emirates", "emirati arabi"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "fc bayern münchen", "bayern de munique", "b. munique", "munique", "fcb"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "bayer leverkusen", "b04"],
    "Schalke 04": ["s04", "fc schalke 04", "schalke 04", "schalke"],
    "Lipsia": ["rb leipzig", "rb lipsk", "rbl"], "Stoccarda": ["vfb stuttgart", "estugarda"], "Borussia Dortmund": ["bvb"],
    "Eintracht Francoforte": ["eintracht frankfurt", "sge"], "Colonia": ["1. fc köln", "1. fc koln", "fc cologne", "koe"],
    "Friburgo": ["sc freiburg", "scf", "fribourg-gotteron"], "Magonza": ["1. fsv mainz 05", "fsv mainz 05", "mainz 05", "mainz", "m05"],
    "Werder Brema": ["sv werder bremen", "werder bremen", "svw"], "Union Berlino": ["1. fc union berlin", "union berlin", "fcu"],
    "Borussia M'gladbach": ["borussia mönchengladbach", "borussia monchengladbach", "bmg"], "Augusta": ["fc augsburg", "fca"],
    "Amburgo": ["hamburger sv", "hamburg sv", "hsv"], "St. Pauli": ["fc st. pauli"], "Paderborn": ["sc paderborn", "sc paderborn 07", "paderborn 07", "scp"],
    "Barcellona": ["fc barcelona", "barcelona", "barca", "barça", "barselona"],
    "Real Madrid": ["real madryt", "real madryt cf"],
    "Atlético Madrid": ["atlético madrid", "atletico madrid", "atlético de madrid", "atletico de madrid", "at. madrid"],
    "Siviglia": ["sevilla fc", "sevilla", "sevilha"], "Athletic Bilbao": ["athletic club", "ath. bilbao"], "Betis Siviglia": ["real betis", "betis séville", "betis seville"],
    "Celta Vigo": ["rc celta", "selta", "celta de vigo"], "Villarreal": ["villareal", "villarreal cf"], "Getafe": ["hetafe"], "Valencia": ["valensiya", "valencia basket"],
    "Andorra": ["morabanc andorra", "bc andorra"], "Girona": ["basquet girona", "fiatc girona"], "Coruña": ["leyma coruña", "leyma coruna"],
    "Lleida": ["força lleida", "forca lleida", "icg força lleida"],
    "PSG": ["paris saint-germain", "paris sg", "paris saint - germain", "paris-sg"],
    "Paris": ["paris basketball", "pariz"],
    "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille", "marselha", "olympique marsylia"],
    "Lione": ["olympique lyonnais", "lyon"], "Strasburgo": ["rc strasbourg alsace", "strasbourg"],
    "Nizza": ["ogc nice", "nice"], "Lilla": ["losc lille", "lille", "losc"], "Tolosa": ["toulouse fc", "toulouse"],
    "Auxerre": ["aj auxerre", "auxerre"],
    "ASVEL Lyon-Villeurbanne": ["asvel", "ldlc asvel", "asvel lyon-villeurbanne", "asvel lyon villeurbanne", "asvel lyon", "ldlc asvel villeurbanne"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale", "inter milano"], "Milan": ["ac milan"], "Roma": ["as roma"],
    "Napoli": ["ssc napoli", "naples"], "Lazio": ["ss lazio"], "Fiorentina": ["acf fiorentina"], "Verona": ["hellas verona", "rana verona"],
    "Parma": ["parma calcio 1913"], "Lecce": ["us lecce"], "Bologna": ["bologna fc"], "Genoa": ["genoa cfc", "genoa 1893", "janov"],
    "Torino": ["torino fc", "ac torino", "fc torino"], "Juventus": ["juventus torino", "fc juventus"],
    "Venezia": ["venetsiya", "venezia fc"], "Como": ["como 1907", "côme"], "Cremonese": ["us cremonese"], "Udinese": ["udinese calcio"], "Cagliari": ["cagliari calcio"], "Atalanta": ["atalanta bc"],
    "Virtus Bologna": ["virtus olidata bologna", "virtus segafredo bologna"],
    "Olimpia Milano": ["ea7 emporio armani milan", "armani milano", "olimpia milano"],
    "Sporting Lisbona": ["sporting cp", "sporting club portugal", "sporting lisboa"], "Benfica": ["sl benfica"], "Porto": ["fc porto"], "Estoril": ["estoril praia"],
    "Académico de Viseu": ["académico viseu", "academico viseu", "academico de viseu"],
    "Vitória Guimarães": ["vitória guimarães", "vitoria guimaraes", "vitória de guimarães", "vitoria de guimaraes", "vitória sc", "vitoria sc"],
    "Union St.-Gilloise": ["union st.-gilloise", "union st. gilloise", "union saint-gilloise", "les saint-gillois", "les saint gillois", "royale union saint-gilloise"],
    "Sint-Truiden": ["saint-trond", "st. truiden", "sint-truidense"],
    "Ajax": ["afc ajax", "ajax amsterdam", "ajax amterdam"], "PSV": ["psv eindhoven"], "Feyenoord": ["feyenoord rotterdam"], "Copenaghen": ["f.c. københavn", "fc kobenhavn", "københavn"],
    "Stella Rossa": ["crvena zvezda", "red star belgrade", "crvena zvezda meridianbet", "crvena zvezda meridianbet belgrade"],
    "Partizan": ["partizan mozzart bet belgrade", "partizan belgrade"],
    "Slavia Praga": ["sk slavia praha", "slavia praha"],
    "Sparta Praga": ["ac sparta praha", "sparta praha", "hc sparta praha"], "Dinamo Zagabria": ["gnk dinamo zagreb", "dinamo zagreb"],
    "Dinamo Bucarest": ["dinamo bucaresti", "dinamo bucurești", "dinamo bucuresti", "cs dinamo bucuresti"],
    "Shakhtar Donetsk": ["szachtar donieck", "sahtior donetk", "sahtar", "chakhtior donetsk"], "Slovan Bratislava": ["slovan bratysława", "slovan"],
    "Galatasaray": ["galatasaray madeş", "galatasaray hdi sigorta"],
    "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor", "panathinaikos aktor athens"],
    "Olympiacos": ["olympiacos piraeus", "olympiacos s.f.p", "olympiacos sfp"],
    "Anadolu Efes": ["anadolu efes istanbul", "anadolu efes", "anadoloy efes", "anadolou efes", "efes"],
    "Türk Telekom": ["turk telekom ankara", "türk telekom ankara", "turk telekom", "tourk telekom", "türk telekom"],
    "Fenerbahçe": ["fenerbahce tarkin istanbul", "fenerbahce beko istanbul", "fenerbahce beko", "fenerbahce", "fenerbahçe"],
    "Hapoel Tel Aviv": ["hapoel ibi tel aviv", "l'hapoël tel-aviv", "hapoel tel-aviv", "hapoel tel aviv"],
    "Maccabi Tel Aviv": ["maccabi rapyd tel aviv", "maccabi tel-aviv", "maccabi tel aviv"],
    "Dubai Basketball": ["dubai", "bc dubai", "dubai basketball"],
    "Besiktas": ["besiktas fuzul", "besiktas gain", "besiktas"],
    "Tottenham": ["tottenham hotspur"], "Wolverhampton": ["wolverhampton wanderers"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd"], "Manchester City": ["man. city", "man city"],
    "Newcastle": ["newcastle united"], "West Ham": ["west ham united"], "Brighton": ["brighton & hove albion"], "Bournemouth": ["afc bournemouth"],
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
    (r"\b(?:ζωντανά|ζωντανή\s+μετάδοση|απευθείας)\b", ""),
    (r"\b(?:χάντμπολ|χειροσφαίριση)\b", "Pallamano"), (r"\bποδόσφαιρο\b", "Calcio"), (r"\bμπάσκετ|καλαθοσφαίριση\b", "Basket"),
    (r"\bβόλεϊ|πετοσφαίριση\b", "Pallavolo"), (r"\bτένις|αντισφαίριση\b", "Tennis"), (r"\bυδατοσφαίριση\b|\bπόλο\b", "Pallanuoto"),
    (r"\bγυναικών\b", "Donne"), (r"\bανδρών\b", "Uomini"),
    (r"\bτελικός\b", "Finale"), (r"\bημιτελικός\b", "Semifinale"), (r"\bπροημιτελικός\b", "Quarti di finale"),
    (r"\bκύπελλο\s+ελλάδας\b", "Coppa di Grecia"),
    (r"\bευρωπαϊκό\s+(?:πρωτάθλημα|κύπελλο)\b", "Europei"), (r"\bπαγκόσμιο\s+(?:πρωτάθλημα|κύπελλο)\b", "Mondiali"),
    (r"\bελλάδα\b", "Grecia"), (r"\bδανία\b", "Danimarca"), (r"\bισπανία\b", "Spagna"), (r"\bγαλλία\b", "Francia"),
    (r"\bγερμανία\b", "Germania"), (r"\bιταλία\b", "Italia"), (r"\bτουρκία\b", "Turchia"), (r"\bουγγαρία\b", "Ungheria"),
    (r"\bπολωνία\b", "Polonia"), (r"\bουκρανία\b", "Ucraina"), (r"\bσλοβενία\b", "Slovenia"), (r"\bμαυροβούνιο\b", "Montenegro"),
    (r"\bισλανδία\b", "Islanda"), (r"\bσουηδία\b", "Svezia"), (r"\bνορβηγία\b", "Norvegia"), (r"\bκροατία\b", "Croazia"),
    (r"\bσερβία\b", "Serbia"), (r"\bρουμανία\b", "Romania"), (r"\bολλανδία\b", "Olanda"), (r"\bπορτογαλία\b", "Portogallo"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"), (r"\bαεκ\b", "AEK"), (r"\bπαοκ\b", "PAOK"),
    (r"\bαπόλλων\s+καλαμαριάς\b", "Apollon Kalamarias"), (r"\bαελ\b", "AE Larisa"), (r"\bπανιώνιος\b", "Panionios"),
    (r"\bελλάς\s+σύρου\b", "Ellas Syrou"), (r"\bηρακλής\b", "Iraklis"), (r"\bκαλαμάτα\b", "Kalamata"),
    (r"\bμίλων\b", "Milon"), (r"\bφοίνικας\s+σύρου\b", "Foinikas Syrou"), (r"\bκηφισιά\b", "Kifisia"),
    (r"\bπεριστέρι\b", "Peristeri"), (r"\bπρομηθέας\b", "Promitheas"), (r"\bάρης\b", "Aris"),
    (r"\bαναντολού\s+εφές\b", "Anadolu Efes"), (r"\bτουρκ\s+τέλεκομ\b", "Türk Telekom"), (r"\bφενερμπαχτσέ\b", "Fenerbahçe"), (r"\bγαλατασαράι\b", "Galatasaray"),
    (r"\bάρσεναλ\b", "Arsenal"), (r"\bλίβερπουλ\b", "Liverpool"), (r"\bμάντσεστερ\s+σίτι\b", "Manchester City"),
    (r"\bμάντσεστερ\s+γιουνάιτεντ\b", "Manchester Utd"), (r"\bτσέλσι\b", "Chelsea"), (r"\bτότεναμ\b", "Tottenham"),
    (r"\bγουλβς\b", "Wolverhampton"), (r"\bνιουκάστλ\b", "Newcastle"), (r"\bμπράιτον\b", "Brighton"), (r"\bάστο[νμ]\s+βίλα\b", "Aston Villa"),
    (r"\bρεάλ\s+μαδρίτης\b", "Real Madrid"), (r"\bμπαρτσελόνα\b", "Barcellona"), (r"\bατλέτικο\s+μαδρίτης\b", "Atlético Madrid"),
    (r"\bμπάγερν(?:\s+μονάχου)?\b", "Bayern Monaco"), (r"\bντόρτμουντ\b", "Borussia Dortmund"), (r"\bλεβερκούζεν\b", "Bayer Leverkusen"),
    (r"\bίντερ\b", "Inter"), (r"\bμίλαν\b", "Milan"), (r"\bγιουβέντους\b", "Juventus"), (r"\bνάπολι\b", "Napoli"),
    (r"\bρόμα\b", "Roma"), (r"\bλάτσιο\b", "Lazio"), (r"\bαταλάντα\b", "Atalanta"), (r"\bφιορεντίνα\b", "Fiorentina"), (r"\bμπολόνια\b", "Bologna"),
    (r"\bπαρί\s+σεν\s+ζερμέν\b", "PSG"), (r"\bπόρτο\b", "Porto"), (r"\bμπενφίκα\b", "Benfica"), (r"\bσπόρτινγκ\b", "Sporting Lisbona"), (r"\bάγιαξ\b", "Ajax"),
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
    (r"\bthy\s+avrupa\s+ligi\b|\bavrupa\s+ligi\b", "Eurolega"),
    (r"\bvoleybol\b", "Pallavolo"), (r"\bbasketbol\b", "Basket"), (r"\bfutbol\b", "Calcio"), (r"\bhentbol\b", "Pallamano"),
    (r"\bkad[ıi]nlar\b", "Donne"), (r"\berkekler\b", "Uomini"), (r"\bcanl[ıi]\b", ""),
    (r"\byar[ıi]\s+final\b", "Semifinale"), (r"\b[çc]eyrek\s+final\b", "Quarti di finale"), (r"\bgrup\s+ma[çc][ıi]\b", "Fase a gironi"),
]

EURO_PHRASES_IT = [
    (r"\bamerican\s+football\b", "Football Americano"),
    (r"\bledn[íi]\s+hokej\b|\bhokej\b|\bhokej\s+na\s+lodzie\b", "Hockey su ghiaccio"),
    (r"\bh[áa]zen[áa]\b|\bh[áa]dzan[áa]\b|\brukomet\b|\bhendboll\b|\bh[åa]ndbold\b|\bhandboll\b|\bpi[łl]ka\s+r[ęe]czna\b|\bandebol\b|\bbalonmano\b", "Pallamano"),
    (r"\bfutebol\s+de\s+base\b", "Calcio Giovanile"),
    (r"\bfotbal\b|\bfudbal\b|\bnogomet\b|\bfutboll\w*\b|\bpi[łl]ka\s+no[żz]na\b|\bfutebol\b|\bf[úu]tbol\b|\bfu[ßs]ball\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bbasketboll\b|\bkoszyk[óo]wka\b|\bbasket-?ball\b|\bbasquetebol\b|\bbasquete\b|\bbaloncesto\b|\bbasketbol\b|\bkrep[šs]inis\b", "Basket"),
    (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b|\bvoleybol\b|\bsiatk[óo]wka\b|\bvoleibol\b|\bv[ôo]lei\b", "Pallavolo"),
    (r"\bsportovn[íi]\s+st[řr]elb[aě]\b", "Tiro a Segno"),
    (r"\beiskunstlauf\b|\bkrasobruslen[íi]\b|\bpatinage\s+artistique\b", "Pattinaggio di figura"),
    (r"\beisschnelllauf\b|\brychlobruslen[íi]\b|\bpatinage\s+de\s+vitesse\b", "Pattinaggio di velocità"),
    (r"\bkurzprogramm\b", "programma corto"),
    (r"\bpaare\b", "coppie"),
    (r"\beistanz\b", "danza sul ghiaccio"),
    (r"\brhythmustanz\b", "rhythm dance"),
    (r"\bk[üu]rtanz\b", "free dance"),
    (r"\bk[üu]r\b", "programma libero"),
    (r"\bherren\b|\bm[äa]nner\b", "uomini"),
    (r"\bdamen\b|\bfrauen\b", "donne"),
    (r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b|\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b|\bski\s+alpin\b", "Sci Alpino"),
    (r"\bski\s+acrobatique\b", "Sci Freestyle"),
    (r"\bseversk[áa]\s+kombinace\b|\bcombin[ée]\s+nordique\b|\bnordische\s+kombination\b", "Combinata Nordica"),
    (r"\bskoky\s+na\s+ly[žz][íi]ch\b|\bsaut\s+[àa]\s+ski\b|\bskispringen\b", "Salto con gli Sci"),
    (r"\bb[ěe]h\s+na\s+ly[žz][íi]ch\b|\bski\s+de\s+fond\b|\blanglauf\b", "Sci di Fondo"),
    (r"\brennrodeln\b|\brodeln\b|\bluge\b", "Slittino"),
    (r"\bbobsleigh\b", "Bob"),
    (r"\b(?:[ée]l[őo]\s+)?k[öo]zvet[íi]t[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\s+m[ée]rk[őo]z[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\b|\bm[ée]rk[őo]z[ée]s\b|\bcsoportm[ée]rk[őo]z[ée]s\b", ""),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b|\bna\s+[żz]ywo\b", ""),
    (r"\(\s*skupina\s+([a-z0-9]+)\s*\)", r"(Gruppo \1)"),
    (r"\bskupina\s+([a-z0-9]+)\b", r"Gruppo \1"),
    (r"\bmistrovstv[íi]\s+sv[ěe]ta\b|\bms\s+klub[ůu]\b|\bmundial\s+de\s+clubes\b", "Mondiale per Club"),
    (r"\bsv[ěe]tov[ýy]\s+poh[áa]r\b|\bsp\s+ve\b", "Coppa del Mondo"),
    (r"\bzawody\s+pucharu\s+[śs]wiata\s+w\s+hochfilzen\b", "Coppa del Mondo Hochfilzen"),
    (r"\bzawody\s+pucharu\s+[śs]wiata\b", "Coppa del Mondo"),
    (r"\bzawody\s+world\s+tour\s+w\s+pekinie\b", "World Tour Pechino"),
    (r"\bsztafeta\s+kobiet\b", "Staffetta Donne"), (r"\bsztafeta\s+m[ęe][żz]czyzn\b", "Staffetta Uomini"),
    (r"\bbieg\s+na\s+dochodzenie\s+kobiet\b", "Inseguimento Donne"), (r"\bbieg\s+na\s+dochodzenie\s+m[ęe][żz]czyzn\b", "Inseguimento Uomini"),
    (r"\bbieg\s+sprinterski\s+kobiet\b", "Sprint Donne"), (r"\bbieg\s+sprinterski\s+m[ęe][żz]czyzn\b", "Sprint Uomini"),
    (r"\bbieg\s+(?:masowy|ze\s+startu\s+wsp[óo]lnego)\s+kobiet\b", "Mass Start Donne"),
    (r"\bbieg\s+(?:masowy|ze\s+startu\s+wsp[óo]lnego)\s+m[ęe][żz]czyzn\b", "Mass Start Uomini"),
    (r"\bbieg\s+indywidualny\s+kobiet\b", "Individuale Donne"), (r"\bbieg\s+indywidualny\s+m[ęe][żz]czyzn\b", "Individuale Uomini"),
    (r"\bpuchar\s+nba\b", "NBA Cup"), (r"\bturniej\s+", ""), (r"\bmecz\s+fina[łl]owy\b", "Finale"), (r"\bmecz\s+p[óo][łl]fina[łl]owy\b", "Semifinale"),
    (r"\b(\d+)\.\s*dzie[ńn]\b", r"\1ª Giornata"), (r"\bdia\s+(\d+)\b", r"\1ª Giornata"),
    (r"\bsess[aãá]o\s*(\d+)\b", r"Sessione \1"), (r"\bronda\s*(\d+)\b", r"\1° Turno"),
    (r"\bliga\s+w[łl]oska\b", "Serie A"), (r"\bliga\s+hiszpa[ńn]ska\b", "LaLiga"), (r"\bliga\s+niemiecka\b", "Bundesliga"),
    (r"\bliga\s+francuska\b", "Ligue 1"), (r"\bliga\s+angielska\b", "Premier League"),
    (r"\b[čc]tvrtfin[áa]le\b|\bctvrtfinale\b|\bcvrtfinale\b|\bviertelfinale\b|\bnegyedd[öo]nt[őo]\b|\bquart\s+de\s+finale\b|\bsferturi\b|\b[çc]eyrek\s+final\b|\bquarter-?final\w*\b|\bčetvrtfinale\b|\b[ćc]wier[ćc]fina[łl]\b", "Quarti di finale"),
    (r"\bosmifin[áa]le\b|\bachtelfinale\b|\bnyolcadd[öo]nt[őo]\b|\bhuiti[èe]me\s+de\s+finale\b|\boptimi\b|\boitavas\b|\bosmina\s+finala\b", "Ottavi di finale"),
    (r"\bsemifin[áa]le\b|\bhalbfinale\b|\bel[őo]d[öo]nt[őo]\b|\bdemi-?finale\b|\bmeias?-?fina(?:is|l)\b|\byar[ıi]\s+final\b|\bpolufinale\b|\bp[óo][łl]fina[łl]\b", "Semifinale"),
    (r"\bz[áa]kladn[íi]\s+[čc][áa]st\b|\balapszakasz\b", "Regular Season"),
    (r"\bliga\s+dos\s+campe[õo]es(?:\s+de\s+v[ôo]lei)?\b|\bliga\s+mistr[ůu]\b|\bliga\s+campionilor\b|\b[şs]ampiyonlar\s+ligi\b|\bliga\s+prvaka\b|\bliga\s+[šs]ampiona\b|\bliga\s+mistrz[óo]w\b", "Champions League"),
    (r"\bevropsk[áa]\s+liga\b|\be[uv]ropska\s+liga\b|\bliga\s+europy\b", "Europa League"),
    (r"\bmnichov\b|\bm[üu]nchen\b|\bmonachium\b", "Monaco"), (r"\bv[íi]de[ňn]\b|\bwien\b|\bwiede[ńn]\b", "Vienna"),
    (r"\bcurych\b|\bz[üu]rich\b|\bzurych\b", "Zurigo"), (r"\b[žz]eneva\b|\bgen[èe]ve\b|\bgenewa\b", "Ginevra"),
    (r"\bberl[íi]n\b|\bberl[íi]n[ěe]\b", "Berlino"), (r"\bkol[íi]n\b|\bk[öo]ln\b|\bkolonia\b", "Colonia"), (r"\bpraha\b|\bprague\b|\bpraga\b", "Praga"),
    (r"\b[řr][íi]m\b|\b[řr][íi]m[ěe]\b|\brzym\b", "Roma"), (r"\bmil[áa]n\b|\bmediolan\b", "Milan"), (r"\btur[íi]n\b|\bturyn\b", "Torino"), (r"\bneapol\b", "Napoli"), (r"\bjanov\b|\bgenua\b", "Genoa"),
]

CRICKET_TEAMS_IT = {
    "sa": "Sudafrica", "rsa": "Sudafrica", "ban": "Bangladesh", "eng": "Inghilterra",
    "aus": "Australia", "ind": "India", "nz": "Nuova Zelanda", "nzl": "Nuova Zelanda", "pak": "Pakistan",
    "sl": "Sri Lanka", "wi": "West Indies", "afg": "Afghanistan", "zim": "Zimbabwe",
    "ire": "Irlanda", "sco": "Scozia", "ned": "Olanda", "nam": "Namibia", "nep": "Nepal", "usa": "Stati Uniti",
    "uae": "Emirati Arabi Uniti", "ita": "Italia", "kuw": "Kuwait", "uga": "Uganda", "can": "Canada",
}

TEAM_PY_ALIASES = _exp_map({
    "inter": ["inter", "internazionale", "intermilan", "internazionalemilano", "intermilano"], "milan": ["acmilan", "milan"],
    "olimpiamilano": ["olimpiamilano", "ea7emporioarmanimilan", "armanimilano", "milano"],
    "virtusbologna": ["virtusolidatabologna", "virtussegafredobologna", "virtusbologna"],
    "genoa": ["genoa", "genua", "genoa1893", "janov"], "juventus": ["juventus", "juventustorino"], "napoli": ["napoli", "naples"], "roma": ["roma", "asroma"],
    "atalanta": ["atalanta"], "lazio": ["lazio"], "fiorentina": ["fiorentina"], "bologna": ["bologna"], "torino": ["torino", "turin", "actorino"],
    "udinese": ["udinese", "udinesecalcio"], "parma": ["parma", "parmacalcio", "parmacalcio1913"], "lecce": ["lecce"],
    "verona": ["verona", "hellasverona", "ranaverona"], "cagliari": ["cagliari"], "como": ["como", "come"], "cremonese": ["cremonese"],
    "frosinone": ["frosinone"], "venezia": ["venezia", "venetsiya", "reyervenezia", "umanareyervenezia"], "empoli": ["empoli"], "monza": ["monza"], "sassuolo": ["sassuolo"], "pisa": ["pisa"],
    "italiau17": ["italiau17", "italyu17"], "spagnau17": ["spagnau17", "spainu17"],
    "franciau17": ["franciau17", "franceu17"], "germaniau17": ["germaniau17", "germanyu17"],
    "inghilterrau17": ["inghilterrau17", "englandu17"], "brasileu17": ["brasileu17", "brazilu17"],
    "argentinau17": ["argentinau17"], "portogallou17": ["portogallou17", "portugalu17"],
    "barcelona": ["barcellona", "barcelona", "barca", "fcbarca", "barselona"], "realmadrid": ["realmadrid", "realmadryt", "realmadrytcf"],
    "atleticomadrid": ["atleticomadrid", "atleticodemadrid", "atmadrid"], "sevilla": ["siviglia", "sevilla", "sevilha"], "villarreal": ["villareal", "villarreal"],
    "realbetis": ["realbetis", "betissiviglia", "betisseville", "betis"], "athleticbilbao": ["athleticbilbao", "athleticclub", "athbilbao"],
    "getafe": ["getafe", "hetafe"], "valencia": ["valencia", "valensiya", "valenciabasket"], "estoril": ["estoril", "estorilpraia"],
    "celtavigo": ["celta", "celtavigo", "celtadevigo", "rccelta", "selta"], "jaen": ["realjaen", "jaen"], "atleticopaso": ["atleticopaso", "atlpaso"],
    "andorra": ["andorra", "morabancandorra", "bcandorra"], "girona": ["girona", "basquetgirona", "fiatcgirona"], "coruna": ["coruna", "leymacoruna"],
    "lleida": ["lleida", "forcalleida", "icgforcalleida"], "baskonia": ["baskonia", "saskibaskonia", "cazoobaskonia", "tdsystemsbaskonia", "kosnerbaskoniavitoriagasteiz", "baskoniavitoriagasteiz"],
    "bayern": ["bayernmonaco", "bayernmunich", "bayernmunchen", "bayerndemunique", "bmunique", "munique", "bayern", "fcb"],
    "schalke04": ["schalke04", "fcschalke04", "s04", "schalke"],
    "dortmund": ["borussiadortmund", "dortmund", "bvb"], "leverkusen": ["bayerleverkusen", "bayer04leverkusen", "leverkusen", "b04"],
    "leipzig": ["rblipsia", "rbleipzig", "rblipsk", "lipsia", "leipzig", "rbl"], "stuttgart": ["stuttgart", "stoccarda", "estugarda", "vfb"],
    "eintrachtfrankfurt": ["eintrachtfrankfurt", "eintrachtfrancoforte", "sge"], "freiburg": ["friburgo", "freiburg", "scf"],
    "mainz": ["magonza", "mainz", "mainz05", "m05"], "koln": ["colonia", "koln", "koe"], "werderbremen": ["werderbrema", "werderbremen", "svw"],
    "unionberlin": ["unionberlino", "unionberlin", "fcu"], "hamburger": ["amburgo", "hamburg", "hamburgsv", "hamburgersv", "hsv"],
    "augsburg": ["augsburg", "augusta", "fca"], "paderborn": ["paderborn", "scpaderborn", "scpaderborn07", "paderborn07", "scp"],
    "gladbach": ["bmg", "borussiamonchengladbach", "borussiamgladbach"],
    "mancity": ["manchestercity", "mancity"], "manunited": ["manunited", "manchesterunited", "manutd"],
    "liverpool": ["liverpool"], "arsenal": ["arsenal"], "chelsea": ["chelsea"], "tottenham": ["tottenham", "tottenhamhotspur"],
    "psg": ["psg", "parissaintgermain", "parissg"], "paris": ["paris", "parisbasketball", "pariz"],
    "lyon": ["lione", "olympiquelyonnais", "lyon"], "marseille": ["marsiglia", "marselha", "olympiquedemarseille", "olympiquemarsylia", "marseille"],
    "nice": ["nizza", "nice"], "lille": ["lilla", "lille", "losc", "losclille"], "auxerre": ["auxerre", "ajauxerre"],
    "asvel": ["asvel", "ldlcasvel", "asvellyonvilleurbanne", "asvellyon", "ldlcasvelvilleurbanne"],
    "ajax": ["ajax", "ajaxamsterdam", "ajaxamterdam"], "feyenoord": ["feyenoord", "feyenoordrotterdam"], "psv": ["psv", "psveindhoven"],
    "copenaghen": ["kobenhavn", "fckobenhavn", "copenaghen", "copenhagen"],
    "sporting": ["sporting", "sportingcp", "sportinglisbona", "sportingclubportugal"],
    "academicoviseu": ["academicoviseu", "academicodeviseu"],
    "vitoriaguimaraes": ["vitoriaguimaraes", "vitoriadeguimaraes", "vitoriasc"],
    "stellarossa": ["stellarossa", "crvenazvezda", "redstarbelgrade", "crvenazvezdameridianbet", "crvenazvezdameridianbetbelgrade"],
    "partizan": ["partizan", "partizanmozzartbetbelgrade", "partizanbelgrade"],
    "anadoluefes": ["anadoluefes", "anadoluefesistanbul", "anadoloyefes", "anadolouefes", "efes"],
    "fenerbahce": ["fenerbahce", "fenerbahcebeko", "fenerbahcebekoistanbul", "fenerbahcetarkinistanbul"],
    "panathinaikos": ["panathinaikos", "panathinaikosathens", "panathinaikosaktor", "panathinaikosaktorathens"],
    "olympiacos": ["olympiacos", "olympiacospiraeus", "olympiacossfp"],
    "hapoeltelaviv": ["hapoeltelaviv", "hapoelibitelaviv", "lhapoeltelaviv"],
    "maccabitelaviv": ["maccabitelaviv", "maccabirapydtelaviv"],
    "dubaibasketball": ["dubai", "bcdubai", "dubaibasketball"],
    "besiktas": ["besiktas", "besiktasfuzul", "besiktasgain", "besiktasfuzulistanbul"],
    "slaviapraga": ["slaviapraga", "slaviapraha"], "spartapraga": ["spartapraga", "spartapraha"],
    "shakhtardonetsk": ["shakhtardonetsk", "szachtardonieck", "sahtiordonetk", "sahtar", "chakhtiordonetsk"], "slovanbratislava": ["slovanbratislava", "slovanbratyslawa", "slovan"],
    "unionstgilloise": ["unionstgilloise", "unionsaintgilloise", "lessaintgillois"],
    "sinttruiden": ["sinttruiden", "sainttrond", "sttruiden", "sinttruidense"],
    "fuchseberlin": ["fuchseberlin", "fuchseberlino", "fuscheberlino", "fuscheberlin"],
    "stlouisblues": ["stlouisblues", "stlouis"], "nyrangers": ["nyrangers", "newyorkrangers", "rangers"], "nyislanders": ["nyislanders", "newyorkislanders"],
    "colorado": ["coloradoavalanche", "colorado"], "browns": ["clevelandbrowns", "browns"], "raiders": ["lasvegasraiders", "raiders"],
    "buccaneers": ["tampabaybuccaneers", "buccaneers"], "panthers": ["carolinapanthers", "panthers"], "rams": ["losangelesrams", "rams"], "chiefs": ["kansascitychiefs", "chiefs"],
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
    "okstip": ["okstip", "stip", "okstipugd"],
    "bustoarsizio": ["bustoarsizio", "uybabustoarsizio"], "chieri": ["chieri", "realemutuafenerachieri"], "vallefoglia": ["vallefoglia", "megaboxvallefoglia"],
    "eczacibasi": ["eczacibasi", "ezcacibasi", "ezcacibasiperonistanbul", "eczacibasiperonistanbul", "eczacibasidynavit"],
    "vakifbank": ["vakifbank", "vakifbankskistanbul"],
    "alahly": ["alahly", "ealahly", "alahlysc"],
    "alianzalima": ["alianzalima", "clubalianza"],
    "zhetysu": ["zhetysu", "zetysuvctaldykorgan", "zhetysuvctaldykorgan"],
    "sesibauru": ["sesibauru", "sesivoleibauru", "bauru"],
    "karlovarsko": ["karlovarsko", "vkcezkarlovarsko"],
    "lietkabelis": ["lietkabelis", "7betlietkabelis", "7betlietkabelispanevezys", "lietkabelispanevezys"],
    "turktelekom": ["turktelekom", "turktelekomankara", "tourktelekom"],
    "slaskwroclaw": ["slaskwroclaw", "wksslaskwroclaw"],
    "clujnapoca": ["clujnapoca", "ubtclujnapoca", "cluj"],
    "zebre": ["zebre", "zebreparma"], "benetton": ["benetton", "benettontreviso", "benettonrugby"], "munster": ["munster", "munsterrugby"],
    "leinster": ["leinster", "leinsterrugby"], "glasgow": ["glasgow", "glasgowwarriors"], "derthona": ["derthona", "tortona", "bertramderthona"],
    "petrarca": ["petrarca", "petrarcarugby", "petrarcapadova"], "rovigo": ["rovigo", "femiczrovigo", "rugbyrovigo"],
    "viadana": ["viadana", "rugbyviadana", "rugbyviadana1970"], "valorugby": ["valorugby", "valorugbyemilia"], "fiammeoro": ["fiammeoro", "fiammeororugby"],
    "colorno": ["colorno", "rugbycolorno"], "mogliano": ["mogliano", "moglianovenetorugby", "moglianoveneto"], "lyonspiacenza": ["lyons", "lyonspiacenza", "sitavlyons", "sitavrugbylyons"],
    "vicenza": ["vicenza", "rangersvicenza", "rugbyvicenza", "rangersrugbyvicenza"], "biellarugby": ["biella", "biellarugby"], "parabiago": ["parabiago", "rugbyparabiago"],
    "bordeauxbegles": ["bordeauxbegles", "bordeaux", "ubb", "unionbordeauxbegles"], "stormers": ["stormers", "dhlstormers"],
    "bulls": ["bulls", "vodacombulls"], "lions": ["lions", "emirateslions", "10betlions"], "sharks": ["sharks", "hollywoodbetssharks", "cellcsharks"],
    "pau": ["pau", "sectionpaloise"], "larochelle": ["larochelle", "staderochelais"], "stadefrancais": ["stadefrancais", "stadefrancaisparis"],
    "toulouse": ["toulouse", "stadetoulousain", "tolosa"], "clermont": ["clermont", "clermontauvergne", "asmclermontauvergne"],
    "northampton": ["northampton", "northamptonsaints"], "leicester": ["leicester", "leicestertigers"], "racing92": ["racing92", "racing"],
    "gloucester": ["gloucester", "gloucesterrugby"], "bristol": ["bristol", "bristolbears"], "bath": ["bath", "bathrugby"],
    "exeter": ["exeter", "exeterchiefs"], "connacht": ["connacht", "connachtrugby"], "ulster": ["ulster", "ulsterrugby"],
    "bayonne": ["bayonne", "avironbayonnais"], "montpellier": ["montpellier", "montpellierheraultrugby"], "toulon": ["toulon", "rctoulon"],
    "cardiff": ["cardiff", "cardiffrugby"], "sale": ["sale", "salesharks"], "castres": ["castres", "castresolympique"], "edinburgh": ["edinburgh", "edinburghrugby"],
    "preston": ["prestonnorthend", "preston"], "burnley": ["burnley"],
    "switzerland": ["switzerland", "svizzera", "schweiz", "suisse", "suica", "elvetia", "szwajcaria"],
    "sweden": ["sweden", "svezia", "suecia", "szwecja", "suede", "schweden", "souidia", "suedia", "svedorszag"],
    "germany": ["germany", "germania", "alemania", "alemanha", "deutschland", "allemagne", "niemcy", "nemetorszag"],
    "spain": ["spain", "spagna", "espana", "espanha", "spanien", "espagne", "hiszpania", "ispania", "spania", "spanyolorszag"],
    "france": ["france", "francia", "franca", "frankreich", "francja", "gallia", "franta", "franciaorszag"],
    "england": ["england", "inghilterra", "inglaterra", "angleterre", "anglia", "eng"],
    "italy": ["italy", "italia", "italien", "italie", "wlochy", "olaszorszag"],
    "netherlands": ["netherlands", "olanda", "holanda", "holandia", "niederlande", "paesibassi", "tariledejos", "holland", "paisesbaixos", "nizozemsko"],
    "turkey": ["turkey", "turchia", "turkiye", "turquia", "turkei", "turcja", "tourkia", "turcia"],
    "ukraine": ["ukraine", "ucraina", "ucrania", "ukraina"],
    "slovenia": ["slovenia", "eslovenia", "slowenien", "slowenia"],
    "slovakia": ["slovakia", "slovacchia", "eslovakia", "slovensko", "slovacia"],
    "faroe": ["faroe", "faroeislands", "ilhasfaroe", "isolefaroe", "wyspyowcze"],
    "iceland": ["iceland", "islanda", "islandia", "island", "islande"],
    "montenegro": ["montenegro", "crnagora", "montenegru", "cernahora"],
    "hungary": ["hungary", "ungheria", "hungria", "ungarn", "wegry", "magyarorszag", "oungaria", "ungaria"],
    "denmark": ["denmark", "danimarca", "dinamarca", "danemark", "dania", "danemarca"],
    "norway": ["norway", "norvegia", "norwegen", "norge", "noruega", "norvegia"],
    "greece": ["greece", "grecia", "griechenland", "grecja", "ellada"],
    "poland": ["poland", "polonia", "polen", "pologne", "polska", "lengyelorszag"],
    "austria": ["austria", "osterreich", "autriche", "rakousko"],
    "scotland": ["scotland", "scozia", "szkocja", "schottland", "escocia", "sco"],
    "ireland": ["ireland", "irlanda", "irlandia", "ire"],
    "romania": ["romania", "romenia", "rumunia", "rumunsko"],
    "jamaica": ["jamaica", "giamaica"], "australia": ["australia", "australian", "aus"],
    "newzealand": ["newzealand", "nuovazelanda", "nz", "nzl"], "southafrica": ["southafrica", "sudafrica", "sa", "rsa"], "bangladesh": ["bangladesh", "ban"],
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
        r"Tel|Cluj|Bourg|Chalon|Aix|Outre|Ange|Biel|Sankt|Rhein|Vitoria|Bosna|Pyeong|Crans|Le\s+Grand|Grand|Titisee|Kranjska|Bad|Femi)\s*[-–—]\s*"
        r"(Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Gillois|Hilal|Nassr|Ittihad|Ahli|Ahly|Sadd|Duhail|Rayyan|Gharrafa|"
        r"Bet|Villeurbanne|Westphalia|Sul|W[üu]rttemberg|Game|B[üu]hne|Aviv|Trond|Napoca|Bresse|Sa[ôo]ne|Provence|Maurienne|"
        r"Atlantique|Yoan|Bienne|Gallen|P[öo]lten|Neckar|Gasteiz|Sarajevo|Chang|Montana|Bornand|Neustadt|Moritz|Gora|Gastein|CZ)\b",
        lambda m: re.sub(r"\s*[-–—]\s*", " ", m.group(0)),
        s or "",
        flags=re.I,
    )
    res = re.sub(r"\b(Bourg|Chalon|Aix)\s*[-–—]\s*(en|sur)\s*[-–—]\s*(Bresse|Sa[ôo]ne|Provence)\b", r"\1 \2 \3", res, flags=re.I)
    return res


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
    n = re.sub(r"\s*\(\s*[lL]\s*\)\s*$", "", nome or "").strip()
    n = re.sub(r"\s+", " ", traduci_testo_it(_strip_match_scores(n))).strip()
    if not n:
        return n
    n = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|volley|voleibol|voleybol|basket|basketball|handball|pallamano|pallavolo)\s+", "", n, flags=re.I).strip()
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
    low_clean = re.sub(r"\s+", " ", re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk|bc|aj)\b", "", low)).strip()
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str, is_cricket=False):
    s = re.sub(r"\s*\(\s*[lL]\s*\)\s*", " ", ev_str or "").strip()
    s = traduci_testo_it(_strip_match_scores(s))
    if not s:
        return s
    s = _protect_hyphen_names(s)
    s = re.sub(r"^(?:Atletica\s+Leggera|Nuoto|Sci\s+di\s+Fondo|Ciclismo|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|PALLAVOLO|PALLAMANO|CRICKET)\s*:?\s*", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:Europei(?:\s+(?:femminili|maschili|Uomini|Donne))?|Mondiali(?:\s+(?:femminili|maschili|per\s+Club))?|Qualificazioni\s+Mondiali|ICC\s+(?:Cricket|T20\s+World\s+Cup)|Champions\s+League(?:\s+(?:Maschile|Femminile))?|Europa\s+League|Conference\s+League|Liga\s+Endesa|Serie\s+A)\s*[,:-]\s*(?=.+\s+[-–—]\s+.+)", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2})\s+", "", s).strip()
    s = re.sub(r",\s*flutlicht.*$", "", s, flags=re.I).strip()
    s = re.sub(r"\s*\(\s*Gruppo\s+[A-Z0-9]+\s*\)\s*$", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante|sessione|biathlon|slittino|bob|skeleton|combinata|salto|freestyle|snowboard|pattinaggio|short\s*track|speed\s+skating|fioretto|spada|sciabola|ciclocross|cross|open\s+bls|beach\s+pro\s+tour)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2), is_cricket=is_cricket)} - {traduci_squadra_it(m.group(3), is_cricket=is_cricket)}"
    return s


def norm_team_py(raw):
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|pallavolo|pallamano)\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ø", "o"), ("đ", "d"), ("æ", "ae"), ("œ", "oe"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e"), ("ź", "z"), ("ż", "z"), ("ą", "a"), ("ę", "e"), ("ć", "c"), ("ś", "s"), ("ő", "o"), ("ű", "u"), ("ě", "e"), ("ů", "u")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:turul\s*\d+|etapa\s*\d+|kolo|kozepdonto|merkozes|handbal|baschet|volei|voleybol|fotbal|calcio|basquet|baloncesto|ao\s+vivo|direto|flutlicht.*|reyer|bertram|umana|cucine|lube|itas|sir\s+susa|rana|valsa\s+group|gas\s+sales|bluenergy|allianz|numia|vero\s+volley|prosecco\s+doc|imoco|savino\s+del\s+bene|honda\s+olivero|igor\s+gorgonzola|eurotek|uyba|ilerna|morabanc|fiatc|hiopos|leyma|casademont|7bet|ugd|tarkin|beko|aktor|kosner|ibi|rapyd|olidata|segafredo|ea7|emporio|armani|meridianbet|mozzart|bet|ldlc|piraeus|istanbul|belgrade|beograd|vitoria|gasteiz|basketball|fuzul|sitav|femi\s*cz|rangers)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|bc|ok|aj|1|rb)\b", " ", s)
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
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
            cand = tuple(sorted((k1, k2)))
            if cand in by_pair:
                return cand, f"{traduci_squadra_it(l_str)} - {traduci_squadra_it(r_str)}"
    return None, None


def ha_anno_passato(testo):
    for m in re.finditer(r"\b(19[5-9]\d|20[0-2]\d)\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1:
            return True
        if yr == NOW.year - 1:
            next_yr2 = str(NOW.year)[-2:]
            next_yr4 = str(NOW.year)
            if not re.match(rf"^\s*[-/]\s*(?:{next_yr2}|{next_yr4})\b", (testo or "")[m.end():m.end() + 6]):
                return True
    return False


def estrai_match_da_testo(testo):
    s_raw = _strip_match_scores(re.sub(r"\s+", " ", _norm_apos(testo)).strip())
    if not s_raw:
        return None
    s_raw = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\b(?:com\s+imagens(?:\s+e\s+narra[çc][ãa]o[^|]*)?|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", s_raw).strip()
    s_raw = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2}|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|HANDBALL|PALLAVOLO|PALLAMANO|CRICKET)\s+", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s*\((?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|l|skupina\s+[a-z0-9]+|gruppo\s+[a-z0-9]+)\)\s*$", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\s+[-–—]\s+(?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|en\s+direct|în\s+direct|canl[ıi]|živě|naživo|élő|na\s+[żz]ywo)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r",\s*flutlicht.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,25}$", "", s_raw).strip()
    s_raw = re.sub(r"\b[ÉE]tats[-\s]+Unis\b", "Stati Uniti", s_raw, flags=re.I)
    s_raw = _protect_hyphen_names(s_raw)
    if not s_raw:
        return None

    uc = r"A-ZÀ-ÖØ-ÞĀČĎĚĞİŁŃŐŘŠŞȘŤŢŮŰŽËĆŹŻŚÓА-ЯЁІЇЄҐЈЉЊЋЏΑ-ΩΆΈΉΊΌΎΏ"
    lc = r"a-zà-öø-ÿāčďěğıłńőřšşșťţůűžëćźżśóßăâîșțđа-яёіїєґјљњћџα-ωςάέήίόύώ"
    al = uc + lc + r"0-9.'’/"
    team_pat = rf"(?:1\.\s*)?[{uc}][{al}]{{1,22}}(?:\s+(?:di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{al}]{{0,20}})){{0,4}}"
    sep_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bgegen\b|\bcontro\b|\bat\b)\s+"
    sep_v_pat = r"\s+[vV]\.?\s+"
    sep_slash_pat = r"\s+/\s+"
    stage_prefix_re = r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi(?:\s+di\s+finale)?|sedicesimi|osmifin[áa]le|[čc]tvrtfin[áa]le|semifin[áa]le|fin[áa]le|achtelfinale|viertelfinale|halbfinale|endspiel|round\s+of\s+\d+|last\s+\d+|quarter-?finals?|semi-?finals?|1/\d+\s*(?:de\s+)?fin[aá]l\w*|\d+[aª°.]?\s*(?:giornata|kolo|spieltag|jornada|etapa|turul|rodada|kolejka)|week\s*\d+|thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|diretta|live|directo|ao\s+vivo|(?:1st|2nd|3rd|4th|5th)\s+(?:odi|test|t20i?)|test\s+(?:series|match)|h\d{2}|football|calcio|volley|basket|europei(?:\s+(?:femminili|maschili))?|mondiali(?:\s+(?:femminili|maschili))?|qualificazioni\s+mondiali)(?:\s*[-–—:,]\s*|\s+)"
    bad_side = (
        r"^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag|kolo|kolejka)?$|"
        r"\b(?:\d+[aª°]\s*g\.?|etapa|tur|turul|kolo|kolejka|giornata|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|champions|europa|conference|"
        r"stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|flutlicht|qualifiche|prove|sprint|gara|premier|laliga|bundesliga|ligue\s*1|eredivisie|"
        r"pallavolo|pallanuoto|tennis|calcio|basket|basketball|rugby|liga|baden|w[üu]rttemberg|b[üu]hne|pre|game|wrap|diretta|live|ao\s+vivo|em\s+direto|direto|"
        r"rai|supertennis|202\d|coverage|arena|stadion|stadium|pavilion|road|park|lane|gate|trafford|moor|molineux|anfield|bridge|emirates|wembley|field|ground|court|hall|center|centre|challenge|academy|mnd|"
        r"meias?|meia-?final|meias-?finais|semifinal\w*|quarter-?final\w*|final[ei]?|quarti|ottavi|etats|unis|campeonato|nacional|ta[çc]a|mecz|losowanie|studio|"
        r"highlights|hlts|higlights|relive|replay|sess[aáã]o|ronda|skupina|gruppo|evropi|uefa\s+ligi|in\s+[a-zäöüßà-ÿ]+(?:,\s*[a-zäöüßà-ÿ]+)?|prima|seconda|terza|quarta|giorno|"
        r"today|tomorrow|itapema|ciclocross|cross|belgrado|glasgow|open\s+bls|limoges|"
        r"freccette|darts|snooker|remis|reihe|west|hinnehmen|gelingt|zuhause|wiedergutmachung|kader|tag|session|sessione|"
        r"biathlon|biatlon|fondo|sci|ski|snowboard|bob|bobsleigh|skeleton|slittino|luge|rodeln|combinata|nordica|nordic|salto|skispringen|jumping|"
        r"pattinaggio|skating|freestyle|moguls|aerials|slopestyle|halfpipe|big\s*air|parallelo|gundersen|staffetta|relay|inseguimento|pursuit|mass\s*start|individuale|"
        r"short\s*track|speed\s+skating|figure\s+skating|scherma|fencing|fioretto|spada|sciabola|carabina|pistola|skeet|trap|nuoto|atletica|ginnastica|ciclismo|"
        r"pyeongchang|annecy|hochfilzen|oberhof|ruhpolding|davos|dobbiaco|toblach|bormio|cortina|val\s+gardena|alta\s+badia|st\.?\s*moritz|wengen|adelboden|"
        r"kitzb[üu]hel|schladming|s[öo]lden|garmisch|oberstdorf|innsbruck|bischofshofen|engelberg|willingen|klingenthal|zakopane|planica|ruka|lillehammer|oslo|"
        r"holmenkollen|lahti|falun|heerenveen|shanghai|secret\s+garden|zhangjiakou|chongli|val\s+thorens|arosa|san\s+candido|innichen|reiteralm|val\s+d['’]?is[èe]re|"
        r"kronplatz|beaver\s+creek|killington|tremblant|copper|aspen|lake\s+placid|wisla|sigulda|winterberg|altenberg|fiemme|slalom|discesa|super-?g|gigante)\b|"
        r"\bin$|\b(?:outre|saint|ange)$"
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
    if re.search(r"\b(?:ottavi(?:\s+di\s+finale)?|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le|nyolcadd[öo]nt[őo]|oim[ea]s|oitavas|16-avos|huiti[èe]me|osmina\s+finala)\b", low):
        return "Ottavi di finale"
    if re.search(r"\b(?:quarti(?:\s+di\s+finale)?|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|ctvrtfinale|cvrtfinale|negyedd[öo]nt[őo]|quartas|sferturi|quarts|[çc]eyrek\s+final|četvrtfinale|четвертьфинал)\b", low):
        return "Quarti di finale"
    if re.search(r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|el[őo]d[öo]nt[őo]|meias?-?fina(?:is|l)|demi-?finale|yar[ıi]\s+final|polufinale|полуфинал)\b", low):
        return "Semifinale"
    if re.search(r"\b(?:finale\s*3[°º]|3rd\s*place|3\.?\s*platz)\b", low):
        return "Finale 3° posto"
    if re.search(r"\bmain\s+round\b", low):
        m_grp = re.search(r"\b(?:skupina|gruppo|group)\s+([a-z0-9]+)\b", low)
        return f"Main Round • Gruppo {m_grp.group(1).upper()}" if m_grp else "Main Round"
    if re.search(r"\b(?:play-?off\w*|bar[áa][žz])\b", low):
        return "Playoff"
    if re.search(r"\bplay-?in\b", low):
        return "Play-In"
    m_grp = re.search(r"\b(?:skupina|gruppo|group)\s+([a-z0-9])\b", low)
    if m_grp:
        return f"Fase a gironi • Gruppo {m_grp.group(1).upper()}"
    if re.search(r"\b(?:fase\s+a\s+gironi|gironi|group\s+stage|gruppenphase|fase\s+de\s+grupos|skupina|csoportk[öo]r|league\s+phase|fase\s+campionato)\b", low):
        return "Fase a gironi"
    m_fa = (
        (re.search(r"\b(?:1st|first)\s+round\b", low) and "1° Turno")
        or (re.search(r"\b(?:2nd|second)\s+round\b", low) and "2° Turno")
        or (re.search(r"\b(?:3rd|third)\s+round\b", low) and "3° Turno")
        or (re.search(r"\b(?:4th|fourth)\s+round\b", low) and "4° Turno")
        or (re.search(r"\b(?:5th|fifth)\s+round\b", low) and "5° Turno")
    )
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
            if re.search(r"\bbob\s*a\s*2|\btwo-?man|\bzweierbob\b|\b2er[\s-]*bob\b", low):
                return "Bob a 2"
            return "Bob"
        if sport == "Snowboard":
            if re.search(r"\bbig\s*air\b", low):
                return "Big Air"
            if re.search(r"\bslopestyle\b", low):
                return "Slopestyle"
            if re.search(r"\bhalf[-\s]*pipe\b", low):
                return "Halfpipe"
            if re.search(r"\b(?:snowboard\s*cross|boardercross|sbx)\b", low):
                return "Snowboard Cross"
            if re.search(r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", low):
                return "Gigante Parallelo"
            return "Slalom Parallelo" if re.search(r"\bslalom\b", low) else "Snowboard"
        if sport == "Sci Freestyle":
            if re.search(r"\bski[\s-]*cross|\bskicross\b", low):
                return "Ski Cross"
            if re.search(r"\bdual\s+moguls\b", low):
                return "Dual Moguls"
            if re.search(r"\bmoguls\b", low):
                return "Moguls"
            if re.search(r"\baerials\b", low):
                return "Aerials"
            if re.search(r"\bbig\s*air\b", low):
                return "Big Air"
            if re.search(r"\bslopestyle\b", low):
                return "Slopestyle"
            if re.search(r"\bhalf[-\s]*pipe\b", low):
                return "Halfpipe"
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
            if is_xc:
                return "Sci di Fondo"
            return "Biathlon" if is_biat else ""
        if re.search(r"\b(?:riesenslalom|slalom\s+g[ée]ant|giant\s+slalom|slalom\s+gigante|gigante)\b", low):
            return "Slalom Gigante"
        if re.search(r"\bsuper[-\s]*g\b", low):
            return "Super-G"
        if re.search(r"\b(?:discesa|abfahrt|descente|downhill)\b", low):
            return "Discesa Libera"
        if re.search(r"\bslalom\b", low):
            return "Slalom"
        return "Combinata" if re.search(r"\bkombinat|combin\b", low) else "Sci Alpino"

    spec = detect_spec(low_title) or detect_spec(low_all) or sport
    is_dance_or_pairs = bool(re.search(r"\b(?:danza|dance|coppie|pairs)\b", spec, re.I))
    has_w = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women|kobiet|ženy|zeny)\b|\(\s*f\s*\)", low_all))
    has_m = bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men|m[ęe][żz]czyzn|muži|muzi)\b|\(\s*[mh]\s*\)", low_all))
    if is_dance_or_pairs:
        gen = ""
    else:
        gen = "Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ""))
    tier_jr = "Juniores" if re.search(r"\b(?:junior|juniores)\b", low_all) else ""
    manche = "(1ª Manche)" if re.search(r"\b(?:1\.?\s*(?:lauf|manche|durchgang)|1[aª]\s*manche|1[èe]re\s*manche)\b", low_all) else ("(2ª Manche)" if re.search(r"\b(?:2\.?\s*(?:lauf|manche|durchgang)|2[aª]\s*manche|2[èe]me\s*manche)\b", low_all) else ("(Qualificazioni)" if re.search(r"\bqualif", low_all) else ""))
    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t, re.I)), "")
    if not luogo:
        mv = re.search(r"\b(?:a|in|aus|da|dalle\s+nevi\s+di|sulle\s+nevi\s+di|from|à|au|en|w)\s+([A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,22}(?:\s+[A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,18})?)", t)
        if mv and not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo|skating|slalom|tecnica|libera|classica|velocit[àa]|ghiaccio|figura)\b", mv.group(1), re.I):
            luogo = re.sub(r"\b(\w+)\s+\1\b", r"\1", mv.group(1).strip(" .,:-/()"), flags=re.I)
    if not manche and sport == "Sci Alpino" and spec in ("Slalom", "Slalom Gigante") and dt is not None and not re.search(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|sun\s+valley|mont)\b", (luogo or "").lower()):
        mins_d = dt.hour * 60 + dt.minute
        if 480 <= mins_d < 705:
            manche = "(1ª Manche)"
        elif 720 <= mins_d <= 930:
            manche = "(2ª Manche)"

    if sport == "Pattinaggio" and "grand prix" in low_all:
        base_comp = "Grand Prix (Finali)" if "final" in low_all else "Grand Prix"
    elif sport == "Pattinaggio" and "short track" in spec.lower() and "world tour" in low_all:
        base_comp = "World Tour"
    else:
        base_comp = "Coppa del Mondo"

    comp = f"{base_comp} • {luogo}" if luogo else base_comp
    ev = " ".join(p for p in (spec, tier_jr, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low, classe = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower(), sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low):
        classe = "Formula E"
    elif sport == "MotoGP":
        for src in (head_low, all_low):
            if re.search(r"\bmoto\s*3\b", src):
                classe = "Moto3"; break
            if re.search(r"\bmoto\s*2\b", src):
                classe = "Moto2"; break
            if re.search(r"\bsuperbike\b|\bwsbk\b", src):
                classe = "Superbike"; break
            if re.search(r"\bmoto\s*gp\b", src):
                classe = "MotoGP"; break
    sess = ""
    for src in (head_low, all_low):
        if re.search(r"\b(?:test\w*|shakedown|prove\s+test)\b", src):
            sess = "Test"; break
        if re.search(r"\b(?:qualif\w*|qp|q[123]|grid)\b", src):
            sess = "Qualifiche"; break
        if re.search(r"\bsprint\w*", src):
            sess = "Gara Sprint"; break
        if re.search(r"\b(?:gara|gare|race|course|carrera|e-?prix|grand\s+prix|gro[ßs]er\s+preis)\b|[a-zäöüß]*rennen\b", src):
            sess = "Gara"; break
        if re.search(r"\b(?:prove\s*libere|libere|free\s*practice|practice|training|essai|fp[1234]|ft[123]|warm\s*up)\b", src):
            sess = "Prove Libere"; break
    if not sess and sport == "MotoGP" and dt is not None and "test" not in all_low:
        if dt.weekday() == 6 and 9 <= dt.hour <= 16:
            sess = "Gara"
        elif dt.weekday() == 5 and 10 <= dt.hour <= 14:
            sess = "Qualifiche"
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
        is_generic_cat = bool(re.match(
            r"^(?:sport\w*(?:\s+[a-z\s-]+)?|sports\w*(?:\s+[a-z\s-]+)?|esporte\w*(?:\s+[a-z\s-]+)?|:?[šs]port|altro|altri|evento|tv|spor|fotbal|nogomet|fudbal|labdarúgás|"
            r"[ée]l[őo]\s*k[öo]zvet[íi]t[ée]s|k[öo]zvet[íi]t[ée]s|p[řr]enos|transmisja|"
            r"calcio|basket(?:\s*&\s*nba)?|basketbol|pallavolo|voleybol|volejbal|odbojka|siatk[óo]wka|pallamano|hentbol|pallanuoto|atletica|tennis|tenis|rugby|nuoto|ciclismo|golf|scherma|"
            r"pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?|eiskunstlauf|eisschnelllauf|"
            r"entertainment.*|kinderen.*|factual|futbolli.*|match\s+sconosciuto)$",
            c_clean or "",
            re.I,
        ))
        comp = c_clean if (c_clean and not is_generic_cat) else sport

    if sport == "Tiro a Segno":
        low_s = all_info.lower()
        comp = "Coppa del Mondo • Finale" if re.search(r"\bfinal[ei]\b", f"{t} {st}".lower()) else "Coppa del Mondo"
        weapon = "pistola automatica" if "automatica" in low_s else ("pistola sportiva" if "sportiva" in low_s else ("pistola ad aria compressa" if "aria compressa" in low_s else ("pistola" if "pistola" in low_s else ("carabina" if "carabina" in low_s else ("trap" if "trap" in low_s else ("skeet" if "skeet" in low_s else ""))))))
        dist = "25 metri" if "25" in low_s else ("50 metri" if "50" in low_s else ("10 metri" if "10" in low_s else ""))
        gen = "femminile" if re.search(r"\b(?:donne|femminile|women)\b", low_s) else ("maschile" if re.search(r"\b(?:uomini|maschile|men)\b", low_s) else "")
        if weapon:
            prefix = "Tiro a segno, Finali Coppa del Mondo:" if "Finale" in comp else "Tiro a segno, Coppa del Mondo:"
            ev_shoot = " ".join(p for p in ("finale" if "Finale" in comp else "", gen, weapon, dist) if p)
            return comp, f"{prefix} {ev_shoot}"

    if sport == "Tennis" and re.search(r"\bopen\s+bls(?:\s+de\s+limoges)?\b|\bwta\s*125\s+limoges\b", all_info, re.I):
        comp = "WTA 125 Limoges • Open BLS (Francia)"
        m_pair = estrai_match_da_testo(t) or estrai_match_da_testo(st)
        if not m_pair:
            gen_t = "Singolare/Doppio" if re.search(r"singolar|doppio|final", all_info, re.I) else "Tabellone Principale"
            return comp, f"Open BLS Limoges ({gen_t} • Francia)"

    if sport == "Atletica" and re.search(r"\beuropei(?:\s+di)?\s+(?:corsa\s+campestre|cross)\b|\beuropean\s+cross\s+country\b", all_info, re.I):
        city = "Belgrado (Serbia)" if not re.search(r"\bantalya\b|\blagoa\b|\bbrussels\b", all_info, re.I) else next((x for x in ("Antalya", "Lagoa", "Bruxelles") if x.lower() in all_info.lower()), "Belgrado (Serbia)")
        comp = f"Europei di Cross 2026 • {city}"
        if re.search(r"\bunder\s*20\b|\bu-?20\b", all_info, re.I) and dt is not None and 9 <= dt.hour <= 11:
            return comp, f"U20 / U23 / Staffetta Mista / Senior - {city}"
        if not re.search(r"\bsenior|u23|staffetta\b", all_info, re.I):
            return comp, f"Europei di Corsa Campestre - {city}"

    if sport == "Ciclismo" and re.search(r"\b(?:ciclo[\s-]*cross|cyclo[\s-]*cross)\b", all_info, re.I):
        cx_venues = ("Glasgow", "Namur", "Hulst", "Antwerp", "Zonhoven", "Dendermonde", "Benidorm", "Hoogerheide", "Maasmechelen", "Gavere", "Flamanville", "Koksijde", "Tabor", "Dublin", "Besançon", "Sardegna", "Val di Sole")
        cx_city = next((v for v in cx_venues if re.search(rf"\b{re.escape(v)}\b", all_info, re.I)), "Glasgow (Scozia)" if dt and dt.strftime("%m-%d") == "12-13" else "")
        comp = f"Coppa del Mondo di Ciclocross{f' • {cx_city}' if cx_city else ''}"
        gen_cx = "Donne Élite" if re.search(r"\b(?:donne|femminil|women)\b", all_info, re.I) else ("Uomini Élite" if re.search(r"\b(?:uomini|maschil|men)\b", all_info, re.I) else "")
        if not estrai_match_da_testo(t):
            return comp, f"Ciclocross{' ' + gen_cx if gen_cx else ''}{f' - {cx_city}' if cx_city else ''}"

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
        if re.search(r"\b(?:le\s+mans|galatasaray|paok|murcia|bilbao|unicaja|tenerife|aek|promitheas|peristeri|reggio\s+emilia|tortona|derthona|trieste|sassari|brindisi|bursaspor|karşıyaka|karsiyaka|n[yý]mburk|slavia\s+praha|ostende|bonn|ludwigsburg|chemnitz|manresa|szombathely|igokea|w[üu]rzburg|vechta|nanterre|saint-quentin)\b", low_b) and comp in ("Serie A", "Basket & NBA", "Champions League"):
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
        club_wc_w = r"\b(?:vak[ıi]fbank|eczac[ıi]ba[şs][ıi]|ezcacibasi|zhetysu|žetysu|nec\s+red\s+rockets|sesi\s+(?:volei\s+)?bauru|bauru|dentil\s+praia|praia\s+clube|osasco|orlando\s+valkyries|alianza\s+lima|club\s+alianza|al[\s-]*ahly|eal\s+ahly)\b"
        club_wc_m = r"\b(?:sada\s+cruzeiro|praia\s+clube\s*\(m\)|foulad\s+sirjan|shahdab\s+yazd|al\s+rayyan|foolad)\b"
        if (re.search(club_wc_w, low_v) or re.search(club_wc_m, low_v) or re.search(r"\b(?:club\s+world|mundial\s+de\s+clubes|mondiale\s+per\s+club|ms\s+klub[ůu]|d[üu]nya\s+kul[üu]pler)\b", low_v)) and not re.search(r"\b(?:sultanlar|efeler|serie\s+a1|superlega|cev\s+champions)\b", low_v):
            if re.search(club_wc_w, low_v) or re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|kad[ıi]nlar|conegliano|scandicci)\b", low_v):
                comp = "Mondiale per Club Femminile"
            elif re.search(r"\b(?:maschil[ei]|uomini|masculino|men|erkekler|perugia|civitanova|trento|cruzeiro)\b", low_v):
                comp = "Mondiale per Club Maschile"
            else:
                comp = "Mondiale per Club"
        elif re.search(r"\b(?:cev\s+cup|coppa\s+cev|puchar\s+cev|pokal\s+cev)\b", low_v) or (re.search(r"\bpiacenza\b", low_v) and re.search(r"\b(?:[šs]tip|stip|ugd)\b", low_v)):
            comp = "CEV Cup Maschile" if re.search(r"\b(?:maschil[ei]|uomini|men|piacenza|[šs]tip|stip)\b", low_v) else ("CEV Cup Femminile" if re.search(r"\b(?:femminil[ei]|donne|women)\b", low_v) else "CEV Cup")
        elif comp in ("Serie A", "Pallavolo"):
            if re.search(r"\bfemminil[ei]|donne|fineco\b", low_v):
                comp = "Serie A1 Femminile"
            elif re.search(r"\bmaschil[ei]|uomini\b", low_v):
                comp = "SuperLega"
        elif comp == "Champions League":
            if re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|frauen|damen|kobiet|ženy|conegliano|milano|scandicci|novara|vak[ıi]fbank|eczac[ıi]ba[şs][ıi]|ezcacibasi|developres|chemik|schweriner|mulhouse)\b", low_v) and not re.search(r"\ballianz\s+milano\b", low_v):
                comp = "Champions League Femminile"
            elif re.search(r"\b(?:maschil[ei]|uomini|masculino|men|herren|m[äa]nner|civitanova|lube|trento|trentino|perugia|verona|tours|montpellier|ziraat|panathinaikos|zawiercie|guaguas|lüneburg|luneburg|karlovarsko|jastrz[ęe]bski|resovia|knack|berlin)\b", low_v):
                comp = "Champions League Maschile"

    if sport == "Pallanuoto" and comp in ("Serie A", "Pallanuoto"):
        if re.search(r"\bfemminil[ei]|donne\b", all_info, re.I):
            comp = "Serie A1 Femminile"
        elif re.search(r"\bmaschil[ei]|uomini\b", all_info, re.I):
            comp = "Serie A1 Maschile"

    if sport == "Pallamano" and comp in ("Champions League", "Europa League", "Europei", "Mondiali"):
        low_all = f"{all_info} {cats}".lower()
        if re.search(r"\b(?:femminil[ei]|donne|feminino|women|frauen|damen|dames|femmes|feminin|femenin|n[őo]i|[žz]eny|zeny|delo|gy[őo]ri|esbjerg|metz|csm\s+bucure|odense|brest|ehf\s+euro|γυναικ[ώω]ν)\b|женщин", low_all):
            comp = f"{comp} Femminile"
        elif re.search(r"\b(?:maschil[ei]|uomini|men|herren|m[äa]nner|hommes|masculin|f[ée]rfi|mu[žz]i|muzi|kiel|magdeburg|veszpr[ée]m|aalborg|f[üu]chse|f[üu]sche|wis[łl]a|szeged|bar[çc]a|ανδρ[ώω]ν)\b|мужчин", low_all):
            comp = f"{comp} Maschile"

    if sport == "Pallamano" and "europei femminili" in comp.lower() and "cluj" not in comp.lower() and "katowice" not in comp.lower():
        if re.search(r"\b(?:cluj|romania|danimarca|germania|olanda|francia|spagna|svezia|norvegia|ungheria|polonia|montenegro)\b", all_info, re.I):
            if re.search(r"\bkatowice\b|\bpolonia\b", all_info, re.I):
                comp = f"{comp} • Katowice (Polonia)" if "•" in comp else f"{comp} • Main Round (Katowice)"
            elif re.search(r"\bcluj\b|\bromania\b", all_info, re.I):
                comp = f"{comp} • Cluj-Napoca (Romania)" if "•" in comp else f"{comp} • Main Round (Cluj-Napoca)"

    fase = estrai_fase_it(head_info, sport=sport)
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
    tl = _norm_apos(title_text).lower()
    cl = _norm_apos(cats_text).lower()
    tl_with_cats, t = f"{tl} {cl}".strip(), _norm_apos(full_text_for_checks or title_text).lower()
    t_norm = re.sub(r"\s*[-–—]\s*", " ", t)

    if re.match(r"^(?:liga\s+\w+|eurocup)\s*[-–—]\s*mecz$", tl.strip()):
        return None
    if re.search(r"\baustralian\s+open\b", t) and NOW.month not in (1, 2):
        return None
    if re.search(r"\broland\s+garros\b", t) and NOW.month not in (5, 6):
        return None
    if re.search(r"\bwimbledon\b", t) and NOW.month not in (6, 7):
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
        if re.search(ROMANIA_CALCIO_REGEX, t) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid|bistri[țt]a|timi[șs]oara)\b", t)):
            return None
        if re.search(HUNGARY_CALCIO_REGEX, t) or re.search(CROATIA_CALCIO_REGEX, t):
            return None
        if re.search(POLAND_CALCIO_REGEX, t) or re.search(DANISH_CALCIO_REGEX, t) or re.search(CYPRUS_CALCIO_REGEX, t) or re.search(SLOVAKIA_CALCIO_REGEX, t):
            return None
        if re.search(RUSSIA_CALCIO_REGEX, t) or re.search(AUSTRIA_CALCIO_REGEX, t) or re.search(SERBIA_CALCIO_REGEX, t) or re.search(ALBANIA_CALCIO_REGEX, t) or re.search(MONTENEGRO_CALCIO_REGEX, t):
            return None
        if re.search(UK_MINOR_CALCIO_REGEX, t) or re.search(SPAIN_MINOR_CALCIO_REGEX, t) or re.search(BOSNIA_CALCIO_REGEX, t):
            return None
        if re.search(COLOMBIA_CALCIO_REGEX, t) and not re.search(r"\b(?:libertadores|sudamericana|mondiali|world\s+cup|copa\s+am[ée]rica)\b", t):
            return None
    if re.search(AUSTRIA_BASKET_REGEX, t):
        return None
    if re.search(US_SOCCER_REGEX, t) or re.match(r"^\s*canada\s*$", tl):
        return None
    if not re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|asian\s+cup|olimp)\b", t):
        if re.search(AFRICA_ARAB_CALCIO_REGEX, t) or re.search(BR_STATALE_CALCIO_REGEX, t) or re.search(UZBEK_CALCIO_REGEX, t) or re.search(INDIAN_CALCIO_REGEX, t) or re.search(VENEZUELA_CALCIO_REGEX, t) or re.search(MEXICO_CALCIO_REGEX, t) or re.search(PERU_CALCIO_REGEX, t):
            return None

    is_match_or_race = bool(re.search(
        r"(\s+-\s+|\s+–\s+|\bvs?\.?\b|×|\s+x\s+|\s+@\s+|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto3|formula\s*1|f1|formula\s*e|superbike|ufc|qualif\w*|gara|race|rennen|sprint\w*|test|"
        r"slalom|riesenslalom|abfahrt|descente|discesa|super-?g|gigante|bob|bobsleigh|skeleton|slittino|luge|rodeln|rennrodeln|manche|semifinale|finale|quarti|ottavi|[čc]tvrtfin[áa]le|osmifin[áa]le|"
        r"ski[\s-]*cross|skicross|biathlon|biatlon|langlauf|ski\s+de\s+fond|sci\s+di\s+fondo|skispringen|ski\s+jumping|saut\s+[àa]\s+ski|nordische\s+kombination|combinata\s+nordica|combin[ée]\s+nordique|"
        r"snowboard|halfpipe|slopestyle|moguls|big\s*air|eiskunstlauf|eisschnelllauf|short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|weltcup|world\s+cup|coppa\s+del\s+mondo|"
        r"ciclo[\s-]*cross|cyclo[\s-]*cross|europei\s+di\s+cross|open\s+bls|"
        r"beach\s*volley|beach\s+pro\s+tour|itapema|big\s*bash|\bbbl\b|"
        r"fioretto|spada|sciabola|scherma|fencing)\b)",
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
            if re.search(BASKET_FEMMINILE_REGEX, t) or re.search(r"\b(?:college\s+basket\w*|ncaab|ncaaw|ncaa\s+basket\w*|big\s*10|big\s*ten|big\s*12|big\s*east|sec/acc)\b", t):
                return None
            if re.search(AUSTRIA_BASKET_REGEX, t):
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
