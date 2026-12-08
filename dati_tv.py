import re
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
BR_TZ = ZoneInfo("America/Sao_Paulo")
AR_TZ = ZoneInfo("America/Argentina/Buenos_Aires")
MX_TZ = ZoneInfo("America/Mexico_City")
BAKU_TZ = ZoneInfo("Asia/Baku")
BUCHAREST_TZ = ZoneInfo("Europe/Bucharest")
LISBON_TZ = ZoneInfo("Europe/Lisbon")
TIRANE_TZ = ZoneInfo("Europe/Tirane")
ATHENS_TZ = ZoneInfo("Europe/Athens")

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


def http_get(url, headers=None, timeout=20, impersonate=True):
    hdrs = headers or HEADERS
    if impersonate and cffi_requests is not None:
        try:
            r = cffi_requests.get(url, headers=hdrs, timeout=timeout, impersonate="chrome")
            if r.status_code == 200:
                return r
        except Exception:
            pass
    return requests.get(url, headers=hdrs, timeout=timeout)


def _ch(link, alias=None, ids=None, sport_only=False, tipo="free", override=None):
    d = {"link": link, "tipo": tipo}
    if alias: d["alias"] = alias
    if ids: d["ids"] = ids
    if sport_only: d["sport_only"] = True
    if override: d["paese_override"] = override
    return d


PAESI_TV = {
    "Italia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
        "canali": {
            "Rai 1": _ch("https://www.raiplay.it/dirette/rai1", ["rai 1", "rai1", "rai 1 hd"]),
            "Rai 2": _ch("https://www.raiplay.it/dirette/rai2", ["rai 2", "rai2", "rai 2 hd"]),
            "Rai 3": _ch("https://www.raiplay.it/dirette/rai3", ["rai 3", "rai3", "rai 3 hd"]),
            "Rai Sport": _ch("https://www.raiplay.it/dirette/raisport", ["rai sport", "raisport", "rai sport hd"], sport_only=True),
            "Canale 5": _ch("https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", ["canale 5", "canale5", "canale 5 hd"]),
            "Italia 1": _ch("https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", ["italia 1", "italia1", "italia 1 hd"]),
            "20 Mediaset": _ch("https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", ["20 mediaset", "20mediaset", "20", "venti", "20 hd"]),
            "TV8": _ch("https://tv8.it/streaming", ["tv8", "tv 8", "tv8 hd"]),
            "Cielo": _ch("https://www.cielotv.it/streaming.html", ["cielo", "cielo hd"]),
            "Nove": _ch("https://www.nove.tv/", ["nove", "nove hd"]),
            "DMAX": _ch("https://dmax.it/", ["dmax", "dmax hd"]),
            "San Marino RTV": _ch("https://www.sanmarinortv.sm/programmi/web-tv", ["san marino rtv", "smrtv", "san marino rtv sport"], override="San Marino"),
            "SuperTennis": _ch("https://www.supertennis.tv/", ["supertennis", "super tennis", "supertennis hd"], sport_only=True),
            "Sportitalia": _ch("https://www.sportitalia.it/", ["sportitalia", "sport italia", "sportitalia hd"], sport_only=True),
            "SoloCalcio": _ch("https://www.sportitalia.it/", ["solocalcio", "solo calcio", "sportitalia solocalcio"], sport_only=True),
            "Como TV": _ch("https://tv.comofootball.com/", ["como tv", "comotv"], sport_only=True),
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
            **{f"Sky Sport {i}": _ch("https://sport.sky.it/", [f"sky sport {i}", f"sky sport {i} hd"], [f"sky.sport..{i}.it", f"sky.sport.{i}.it"], True, "pay") for i in range(251, 257)},
            "Eurosport 1 IT": _ch("https://www.discoveryplus.com/it/sport", ["eurosport 1", "eurosport 1 hd", "eurosport 1 italia"], ["eurosport.italia.it", "eurosport.1.it"], True, "pay"),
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
            "Eurosport 1 DE": _ch("https://www.eurosport.de/", ["eurosport 1", "eurosport 1 hd", "eurosport1"], sport_only=True),
            "Eurosport 2 DE": _ch("https://www.eurosport.de/", ["eurosport 2", "eurosport 2 hd", "eurosport2"], sport_only=True, tipo="pay"),
            "DAZN 1 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 1", "dazn 1 hd", "dazn 1 bar", "dazn 1 bar hd", "dazn1", "dazn"], ["dazn.1.de", "dazn.1.hd.de", "dazn.de"], True, "pay"),
            "DAZN 2 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 2", "dazn 2 hd", "dazn 2 bar", "dazn 2 bar hd", "dazn2"], ["dazn.2.de", "dazn.2.hd.de"], True, "pay"),
            "Sportdigital": _ch("https://www.sportdigital.de/", ["sportdigital", "sportdigital fussball", "sportdigital1+", "sportdigital1+ hd"], sport_only=True, tipo="pay"),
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
            "M6": _ch("https://www.m6.fr/", ["m6", "m6 hd"], ["m6.fr"]),
            "W9": _ch("https://www.m6.fr/w9", ["w9", "w9 hd"], ["w9.fr"]),
            "L'Équipe": _ch("https://www.lequipe.fr/tv/", ["l'équipe", "l'equipe", "la chaîne l'équipe", "la chaine l'equipe", "lequipe"], ["lequipe.fr", "l'equipe.fr", "la.chaine.l'équipe.fr"], True),
            "Canal+": _ch("https://www.canalplus.com/", ["canal+", "canal+ hd", "canal plus"], ["canal+.fr", "canal.plus.fr"], False, "pay"),
            "Canal+ Sport": _ch("https://www.canalplus.com/sport/", ["canal+ sport", "canal+ sport hd"], ["canal+.sport.fr", "canal+sport.fr", "canal.sport.fr"], True, "pay"),
            "Canal+ Foot": _ch("https://www.canalplus.com/sport/", ["canal+ foot", "canal+ foot hd"], ["canal+.foot.fr", "canal+foot.fr", "canal.foot.fr"], True, "pay"),
            "Canal+ Sport 360": _ch("https://www.canalplus.com/sport/", ["canal+ sport 360", "canal+ sport360"], ["canal+.sport.360.fr", "canal+sport360.fr"], True, "pay"),
            **{f"Canal+ Live {i}": _ch("https://www.canalplus.com/sport/", [f"canal+ live {i}", f"canal+live {i}"], [f"canal+live.{i}.fr"], True, "pay") for i in range(1, 11)},
            **{f"beIN SPORTS {i} FR": _ch("https://www.beinsports.com/fr-fr", [f"bein sports {i}", f"bein sports {i} hd", f"bein sport {i}"], [f"bein.sports.{i}.fr"], True, "pay") for i in range(1, 4)},
            **{f"beIN SPORTS MAX {i}": _ch("https://www.beinsports.com/fr-fr", [f"bein sports max {i}", f"bein max {i}", f"bein sports max {i} hd"], [f"bein.sports.max.{i}.fr"], True, "pay") for i in range(4, 11)},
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
            "Ayozat TV": _ch("https://www.ayozat.com/", ["ayozat tv", "ayozat"], sport_only=True),
            "Sky Sports Main Event": _ch("https://www.skysports.com/", ["sky sports main event", "sky sports main event hd", "sky sports me", "skysp main ev", "sky sp main ev"], ["sky.sports.main.event.uk", "sky.sports.main.event.hd.uk", "skyspmainevhd.uk", "skyspmainev.uk"], True, "pay"),
            "Sky Sports Premier League": _ch("https://www.skysports.com/", ["sky sports premier league", "sky sports premier league hd", "sky sports pl", "skysp pl", "sky sp pl"], ["sky.sports.premier.league.uk", "skysp.pl.hd.uk", "skysp.pl.uk"], True, "pay"),
            "Sky Sports Football": _ch("https://www.skysports.com/", ["sky sports football", "sky sports football hd", "skysp fball", "skysp football", "sky sp football"], ["sky.sports.football.uk", "sky.sports.football.hd.uk", "skysp.fball.hd.uk", "skysp.fball.uk"], True, "pay"),
            "Sky Sports F1": _ch("https://www.skysports.com/", ["sky sports f1", "sky sports f1 hd", "skysp f1", "sky sp f1", "skysports f1"], ["sky.sports.f1.uk", "sky.sports.f1.hd.uk", "skysp.f1.hd.uk", "skysp.f1.uk"], True, "pay"),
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
            "Teledeporte": _ch("https://www.rtve.es/play/videos/directo/teledeporte/", ["teledeporte", "teledeporte hd", "tdp", "tdp play"], ["teledeporte.es"], True),
            "RTVE Play": _ch("https://www.rtve.es/play/videos/directos/", ["rtve play"], ["rtve.play.es"], True),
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
        "canali": {
            "Yahoo Sports Network": _ch("https://www.yahoosports.tv/", ["yahoo! sports network", "yahoo sports network", "yahoo sports"], ["yahoo!.sports.network.us2", "yahoo.sports.network.us2", "yahoo!.sports.network.plex"], True),
            "CBS Sports Golazo": _ch("https://www.cbssports.com/watch/cbs-sports-golazo-network/", ["cbs sports golazo network", "cbs sports golazo", "golazo network"], ["cbs.sports.golazo.network.us2", "cbs.sports.golazo.network.plex"], True),
            "beIN SPORTS XTRA": _ch("https://www.beinsports.com/en-us/bein-sports-xtra", ["bein sports xtra", "bein sports xtra hd", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], ["bein.sports.xtra.us2", "bein.sports.xtra.plex"], True),
            "FIFA+": _ch("https://www.plus.fifa.com/", ["fifa+", "fifa plus"], ["fifa+.us2", "fifa+.plex"], True),
            "Telemundo Deportes Ahora": _ch("https://www.youtube.com/@deportes", ["telemundo deportes ahora"], ["telemundo.deportes.ahora.us2"], True),
            "Fubo Sports Network": _ch("https://www.fubosportsnetwork.com/", ["fubo sports network", "fubo sports"], ["fubo.sports.network.us2", "fubo.sports.network.plex"], True),
            "Tennis Channel 2": _ch("https://www.tennischannel.com/", ["tennis channel 2", "the tennis channel 2", "t2"], ["tennis.channel.2.us2", "t2.us2"], True),
            "Roku Sports Channel": _ch("https://therokuchannel.roku.com/", ["roku sports channel", "the roku sports channel"], ["roku.sports.channel.us2"], True),
            "Univision": _ch("https://www.univision.com/", ["univision", "univision east", "univision hd"], ["univision.east.us2", "univision.us2"]),
            "The CW": _ch("https://www.cwtv.com/", ["the cw", "cw", "cw network"], ["cw.us2", "the.cw.us2"]),
            "TUDN": _ch("https://www.tudn.com/", ["tudn", "tudn hd", "tudn usa", "univision deportes"], ["tudn.us2", "tudn.hd.us2", "tudn.east.us2"], True, "pay"),
            "ESPN": _ch("https://www.espn.com/watch/", ["espn", "espn hd", "espn east"], ["espn.us2", "espn.hd.us2", "espn.east.us2"], True, "pay"),
            "ESPN2": _ch("https://www.espn.com/watch/", ["espn2", "espn 2", "espn2 hd", "espn 2 hd", "espn2 east"], ["espn2.us2", "espn.2.us2", "espn2.hd.us2", "espn2.east.us2"], True, "pay"),
            "ESPNews": _ch("https://www.espn.com/watch/", ["espnews", "espn news"], ["espnews.us2"], True, "pay"),
            "FS1": _ch("https://www.foxsports.com/", ["fs1", "fox sports 1", "fs1 hd"], ["fs1.us2", "fox.sports.1.us2"], True, "pay"),
            "FS2": _ch("https://www.foxsports.com/", ["fs2", "fox sports 2", "fs2 hd"], ["fs2.us2", "fox.sports.2.us2"], True, "pay"),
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
            "Band": _ch("https://www.band.uol.com.br/ao-vivo", ["band", "band tv", "bandeirantes", "tv bandeirantes", "band sp"]),
            "TV Cultura": _ch("https://cultura.uol.com.br/aovivo/", ["tv cultura", "cultura"]),
            "RedeTV!": _ch("https://www.redetv.uol.com.br/aovivo", ["redetv!", "rede tv!", "redetv"]),
            "TV Brasil": _ch("https://play.ebc.com.br/", ["tv brasil", "tv brasil hd"]),
        },
    },
    "Messico": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MX1.xml.gz",
        "canali": {
            "Azteca 7": _ch("https://www.tvazteca.com/azteca7/envivo", ["azteca 7", "azteca siete", "azteca 7 hd"], ["azteca.7.mx", "xhim-tdt.mx"]),
            "Azteca Deportes": _ch("https://www.tvazteca.com/aztecadeportes", ["azteca deportes"], sport_only=True),
            "Canal 5 MX": _ch("https://www.canal5.mx/", ["canal 5", "canal 5 mx", "xhgc"], ["canal.5.mx"]),
            "Las Estrellas": _ch("https://www.lasestrellas.tv/", ["las estrellas", "canal de las estrellas"], ["las.estrellas.mx"]),
            "Canal 9 MX": _ch("https://www.canal9.mx/", ["canal 9", "nu9ve", "nueve"], ["canal.9.mx", "nu9ve.mx"]),
        },
    },
    "Argentina": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AR1.xml.gz",
        "canali": {
            "Telefe": _ch("https://mitelefe.com/vivo/", ["telefe", "telefe hd"], ["telefe.ar", "telefe.hd.ar"]),
            "TV Pública AR": _ch("https://www.tvpublica.com.ar/vivo/", ["tv pública", "tv publica", "tv pública argentina", "canal 7"], ["tv.publica.ar", "tvpublica.ar"]),
            "El Trece": _ch("https://www.eltrecetv.com.ar/vivo/", ["el trece", "eltrece", "canal 13"], ["el.trece.ar", "eltrece.ar"]),
            "América TV AR": _ch("https://www.americatv.com.ar/vivo", ["américa", "america tv", "américa tv"], ["america.ar", "america.tv.ar"]),
        },
    },
    "Uruguay": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UY1.xml.gz", "canali": {
        "Canal 4 UY": _ch("https://www.canal4.com.uy/en-vivo", ["canal 4", "canal 4 montecarlo"]),
        "Canal 10 UY": _ch("https://www.canal10.com.uy/", ["canal 10", "canal 10 hd"]),
        "Teledoce": _ch("https://www.teledoce.com/en-vivo/", ["teledoce", "canal 12", "la tele"]),
        "TV Ciudad": _ch("https://www.tvciudad.uy/envivo/", ["tv ciudad"]),
    }},
    "Cile": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CL1.xml.gz", "canali": {
        "Chilevisión": _ch("https://www.chilevision.cl/senal-online", ["chilevisión", "chilevision", "chv"]),
        "TVN Chile": _ch("https://www.tvn.cl/en-vivo", ["tvn", "tvn chile"]),
        "Canal 13 CL": _ch("https://www.13.cl/en-vivo", ["canal 13", "13", "canal 13 hd"]),
    }},
    "Colombia": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CO1.xml.gz", "canali": {
        "Caracol TV": _ch("https://www.caracoltv.com/senal-vivo", ["caracol", "caracol tv"]),
        "Canal RCN": _ch("https://www.canalrcn.com/senal-en-vivo", ["rcn", "canal rcn"]),
        "Señal Colombia": _ch("https://www.senalcolombia.tv/senal-en-vivo", ["señal colombia", "senal colombia"]),
    }},
    "Perù": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PE1.xml.gz", "canali": {
        "América TV PE": _ch("https://tvgo.americatv.com.pe/", ["américa tv", "america tv", "américa"]),
        "Latina PE": _ch("https://www.latina.pe/tvenvivo", ["latina", "latina televisión"]),
    }},
    "Ecuador": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EC1.xml.gz", "canali": {
        "Ecuavisa": _ch("https://www.ecuavisa.com/envivo", ["ecuavisa"]),
        "Teleamazonas": _ch("https://www.teleamazonas.com/envivo/", ["teleamazonas"]),
        "TC Televisión": _ch("https://www.tctelevision.com/en-vivo/", ["tc televisión", "tc television"]),
    }},
    "Costa Rica": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CR1.xml.gz", "canali": {
        "Teletica 7": _ch("https://www.teletica.com/en-vivo", ["teletica", "canal 7"]),
        "Repretel 6": _ch("https://www.repretel.com/en-vivo/", ["repretel 6", "canal 6"]),
    }},
    "Rep. Dominicana": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DO1.xml.gz", "canali": {
        "Color Visión": _ch("https://colorvision.com.do/en-vivo/", ["color visión", "color vision"]),
        "Telesistema 11": _ch("https://telesistema11.com.do/", ["telesistema", "telesistema 11"]),
    }},
    "Svizzera": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
        "canali": {
            "RSI La 1": _ch("https://www.rsi.ch/play/tv", ["rsi la 1", "rsi la1", "rsi la 1 hd"], ["rsi.la.1.ch"]),
            "RSI La 2": _ch("https://www.rsi.ch/play/tv", ["rsi la 2", "rsi la2", "rsi la 2 hd"], ["rsi.la.2.ch"]),
            "SRF 1": _ch("https://www.srf.ch/play/tv", ["srf 1", "srf1", "srf 1 hd"], ["srf.1.ch"]),
            "SRF zwei": _ch("https://www.srf.ch/play/tv", ["srf zwei", "srf 2", "srf zwei hd"], ["srf.zwei.ch", "srf.2.ch"]),
            "SRF info": _ch("https://www.srf.ch/play/tv", ["srf info", "srf info hd"], ["srf.info.ch"]),
            "RTS 1": _ch("https://www.rts.ch/play/tv", ["rts 1", "rts un", "rts un hd"], ["rts.un.ch", "rts.1.ch"]),
            "RTS 2": _ch("https://www.rts.ch/play/tv", ["rts 2", "rts deux", "rts deux hd"], ["rts.deux.ch", "rts.2.ch"]),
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
            "La Une": _ch("https://auvio.rtbf.be/", ["la une", "la une hd", "rtbf la une"], ["la.une.hd.be", "la.une.be", "laune.be"]),
            "Tipik": _ch("https://auvio.rtbf.be/", ["tipik", "tipik hd", "rtbf tipik", "la deux"], ["tipik.be", "tipik.hd.be"]),
        },
    },
    "Olanda": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NL1.xml.gz", "canali": {
        "NPO 1": _ch("https://npo.nl/start/live/npo-1", ["npo 1", "npo 1 hd"]),
        "NPO 2": _ch("https://npo.nl/start/live/npo-2", ["npo 2", "npo 2 hd"]),
        "NPO 3": _ch("https://npo.nl/start/live/npo-3", ["npo 3", "npo 3 hd"]),
    }},
    "Svezia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SE1.xml.gz", "canali": {
        "SVT 1": _ch("https://www.svtplay.se/kanaler/svt1", ["svt1", "svt 1", "svt1 hd"]),
        "SVT 2": _ch("https://www.svtplay.se/kanaler/svt2", ["svt2", "svt 2", "svt2 hd"]),
        "SVT24": _ch("https://www.svtplay.se/kanaler/svt24", ["svt24", "svt 24"]),
        "TV4 SE": _ch("https://www.tv4play.se/", ["tv4", "tv4 hd", "tv4 se"]),
        "TV6 SE": _ch("https://www.tv6.se/", ["tv6", "tv6 se", "tv6 hd", "tv 6"]),
        "TV3 SE": _ch("https://www.tv3.se/", ["tv3", "tv3 se", "tv3 hd"]),
        "Kanal 5 SE": _ch("https://www.discoveryplus.se/", ["kanal 5", "kanal 5 se", "kanal 5 hd"]),
        "Kanal 9 SE": _ch("https://www.discoveryplus.se/", ["kanal 9", "kanal 9 se", "kanal 9 hd"]),
        "TV12 SE": _ch("https://www.tv4play.se/", ["tv12", "tv12 se", "tv 12"]),
    }},
    "Norvegia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NO1.xml.gz", "canali": {
        "NRK 1": _ch("https://tv.nrk.no/direkte/nrk1", ["nrk1", "nrk 1", "nrk1 hd"]),
        "NRK 2": _ch("https://tv.nrk.no/direkte/nrk2", ["nrk2", "nrk 2", "nrk2 hd"]),
        "NRK 3": _ch("https://tv.nrk.no/direkte/nrk3", ["nrk3", "nrk 3"]),
        "TV 2 Direkte": _ch("https://play.tv2.no/", ["tv 2 direkte", "tv 2", "tv2", "tv 2 hd", "tv2 direkte", "tv 2 norge"]),
        "TVNorge": _ch("https://www.discoveryplus.no/", ["tvnorge", "tvnorge hd", "tv norge"]),
        "TV3 NO": _ch("https://www.tv3.no/", ["tv3", "tv3 norge", "tv3 hd"]),
    }},
    "Danimarca": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DK1.xml.gz", "canali": {
        "DR 1": _ch("https://www.dr.dk/drtv/kanal/dr1", ["dr1", "dr 1", "dr1 hd"]),
        "DR 2": _ch("https://www.dr.dk/drtv/kanal/dr2", ["dr2", "dr 2", "dr2 hd"]),
        "DRTV": _ch("https://www.dr.dk/drtv/", ["drtv", "dr tv"]),
    }},
    "Finlandia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FI1.xml.gz", "canali": {
        "Yle TV1": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv1", ["yle tv1", "tv1", "yle tv1 hd"]),
        "Yle TV2": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv2", ["yle tv2", "tv2", "yle tv2 hd"]),
        "Yle Teema & Fem": _ch("https://areena.yle.fi/tv/ohjelmat/yle-teema-fem", ["yle teema & fem", "yle teema/fem", "yle teema", "yle fem", "teema & fem"]),
        "MTV3 FI": _ch("https://www.mtv.fi/", ["mtv3", "mtv 3"]),
        "MTV Sub": _ch("https://www.mtv.fi/", ["mtv sub", "sub", "mtv sub hd"]),
        "Nelonen": _ch("https://www.ruutu.fi/", ["nelonen"]),
        "TV5 FI": _ch("https://www.discoveryplus.fi/", ["tv5", "tv5 fi", "tv5 hd"]),
        "Kutonen": _ch("https://www.discoveryplus.fi/", ["kutonen", "kutonen hd"]),
    }},
    "Irlanda": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IE1.xml.gz", "canali": {
        "RTÉ One": _ch("https://www.rte.ie/player/onnow/66546216067", ["rté one", "rte one", "rte 1", "rté1"]),
        "RTÉ2": _ch("https://www.rte.ie/player/onnow/66546216068", ["rté2", "rte2", "rte 2", "rté 2"]),
        "TG4": _ch("https://www.tg4.ie/en/player/watch-live/", ["tg4", "tg4 hd"]),
        "Virgin Media One": _ch("https://play.virginmediatelevision.ie/live", ["virgin media one", "tv3"]),
        "Virgin Media Two": _ch("https://play.virginmediatelevision.ie/live", ["virgin media two", "3e"]),
    }},
    "Australia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AU1.xml.gz", "canali": {
        "SBS": _ch("https://www.sbs.com.au/ondemand/live", ["sbs", "sbs hd", "sbs one"]),
        "Channel 7": _ch("https://7plus.com.au/live-tv", ["channel 7", "7", "7hd", "seven"]),
        "7mate": _ch("https://7plus.com.au/live-tv", ["7mate", "7mate hd", "7mate sydney", "7mate melbourne", "7mate brisbane", "7mate adelaide", "7mate perth", "7mate hobart"]),
        "7two": _ch("https://7plus.com.au/live-tv", ["7two", "7two hd"]),
        "Channel 9": _ch("https://www.9now.com.au/live-tv", ["channel 9", "9", "9hd", "nine"]),
        "9Gem": _ch("https://www.9now.com.au/live-tv", ["9gem", "9gem hd", "gem"]),
        "Network 10": _ch("https://10play.com.au/live", ["10", "network 10", "ten", "10 hd"]),
    }},
    "Nuova Zelanda": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NZ1.xml.gz", "canali": {
        "TVNZ 1": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 1", "tv1"]),
        "TVNZ 2": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 2", "tv2"]),
        "TVNZ Duke": _ch("https://www.tvnz.co.nz/livetv", ["duke", "tvnz duke"]),
    }},
    "Canada": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CA2.xml.gz", "canali": {
        "CBC": _ch("https://gem.cbc.ca/live", ["cbc", "cbc tv", "cbc toronto", "cbct"]),
        "ICI Télé": _ch("https://ici.tou.tv/", ["ici télé", "ici radio-canada télé", "radio-canada"]),
    }},
    "Giappone": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_JP1.xml.gz", "canali": {
        "NHK G": _ch("https://tver.jp/live", ["nhk g", "nhk総合"]),
        "Nippon TV": _ch("https://tver.jp/live", ["ntv", "nippon tv", "日テレ"]),
        "TV Asahi": _ch("https://tver.jp/live", ["tv asahi", "テレビ朝日"]),
        "TBS JP": _ch("https://tver.jp/live", ["tbs", "tbsテレビ"]),
        "Fuji TV": _ch("https://tver.jp/live", ["fuji tv", "フジテレビ"]),
    }},
    "Romania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RO1.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_RO2.xml.gz",
        "canali": {
            "TVR 1": _ch("https://www.tvrplus.ro/", ["tvr 1", "tvr1", "tvr 1 hd"], ["tvr.1.hd.ro", "tvr.1.ro"]),
            "TVR 2": _ch("https://www.tvrplus.ro/", ["tvr 2", "tvr2", "tvr 2 hd"], ["tvr.2.hd.ro", "tvr.2.ro"]),
            "TVR Sport": _ch("https://www.tvrplus.ro/", ["tvr sport", "tvr sport hd"], ["tvr.sport.hd.ro", "tvr.sport.ro"], True),
            "Pro TV": _ch("https://voyo.ro/", ["pro tv", "protv", "pro tv hd"], ["pro.tv.hd.ro", "pro.tv.ro"]),
            **{f"Digi Sport {i}": _ch(f"https://www.digisport.ro/live/digisport-{i}", [f"digi sport {i}", f"digi sport {i} hd", f"digisport {i}", f"digisport{i}"], [f"digi.sport.{i}.hd.ro", f"digi.sport.{i}.ro", f"digisport.{i}.ro"], True, "pay") for i in range(1, 5)},
            **{f"Prima Sport {i}": _ch("https://www.primaplay.ro/", [f"prima sport {i}", f"prima sport {i} hd"], [f"prima.sport.{i}.hd.ro", f"prima.sport.{i}.ro"], True, "pay") for i in range(1, 6)},
            "TV5MONDE Europe": _ch("https://www.tv5monde.com/", ["tv5monde europe", "tv5 monde europe", "tv5monde"], ["tv5.monde.europe.ro", "tv5monde.europe.ro"], override="Europa"),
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
            "A Bola TV": _ch("https://www.abola.pt/", ["a bola tv", "a bola tv hd"], ["a.bola.tv.pt", "a.bola.tv.hd.pt"], True),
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
            "ERT 2": _ch("https://www.ertflix.gr/", ["ert 2", "ert2", "ερτ 2", "ερτ2", "ερτ 2 σπορ", "ert 2 spor", "επτ 2", "ετ2"], ["ert.2.gr", "ert2.gr", "ert.2.hd.gr"]),
            "ERT 3": _ch("https://www.ertflix.gr/", ["ert 3", "ert3", "ερτ 3", "ερτ3"], ["ert.3.gr", "ert3.gr", "ert.3.hd.gr"]),
            "ERT Sports 1": _ch("https://www.ertflix.gr/", ["ert sports", "ert sports 1", "ερτ sports", "ερτ sports 1", "ερτ σπορ"], ["ert.sports.1.live.gr", "ert.sports.1.gr", "ert.sports.gr"], True),
            "Action 24": _ch("https://www.action24.gr/", ["action 24", "action24"], ["action.24.gr", "action24.gr"]),
            "OPEN": _ch("https://www.tvopen.gr/live", ["open", "open beyond", "open tv"], ["open.gr", "open.beyond.gr"]),
            "MEGA": _ch("https://www.megatv.com/live/", ["mega", "mega channel", "mega tv"], ["mega.gr"]),
            "ALPHA": _ch("https://www.alphatv.gr/live/", ["alpha", "alpha tv"], ["alpha.gr"]),
            "STAR": _ch("https://www.star.gr/tv/live-stream", ["star", "star channel"], ["star.gr"]),
            "SKAI": _ch("https://www.skaitv.gr/live", ["skai", "σκαι"], ["skai.gr"]),
            "ANT1": _ch("https://www.antenna.gr/live", ["ant1", "ant1 hd", "αντ1"], ["ant1.gr", "ant1.hd.gr"]),
            "RIK 2": _ch("https://tv.rik.cy/live-tv/rik-2/", ["rik 2", "rik2", "ρικ 2", "ρικ2"], ["rik.2.gr"], override="Cipro"),
        },
    },
    "Cipro": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CY1.xml.gz", "canali": {
        "RIK 1": _ch("https://tv.rik.cy/live-tv/rik-1/", ["rik 1", "rik1", "ρικ 1", "ρικ1"]),
        "RIK 2": _ch("https://tv.rik.cy/live-tv/rik-2/", ["rik 2", "rik2", "ρικ 2", "ρικ2"]),
        "Omega CY": _ch("https://www.omegatv.com.cy/", ["omega", "omega tv"]),
        "Sigma CY": _ch("https://www.sigmalive.com/live", ["sigma", "σιγμα"]),
        "ANT1 CY": _ch("https://www.ant1live.com/", ["ant1", "ant1 cyprus"]),
        "Alpha CY": _ch("https://www.alphacyprus.com.cy/live", ["alpha", "alpha cyprus"]),
    }},
    "Bulgaria": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BG1.xml.gz", "canali": {
        "BNT 1": _ch("https://tv.bnt.bg/bnt1", ["bnt 1", "бнт 1", "bnt1"]),
        "BNT 2": _ch("https://tv.bnt.bg/bnt2", ["bnt 2", "бнт 2", "bnt2"]),
        "BNT 3": _ch("https://tv.bnt.bg/bnt3", ["bnt 3", "бнт 3", "bnt3"], sport_only=True),
        "bTV BG": _ch("https://btvplus.bg/live/", ["btv", "бтв"]),
        "NOVA BG": _ch("https://nova.bg/live", ["nova", "nova tv"]),
    }},
    "Malta": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MT1.xml.gz", "canali": {
        "TVM": _ch("https://tvmi.mt/live/1", ["tvm", "tvm hd"]),
        "TVMsport+": _ch("https://tvmi.mt/live/2", ["tvmsport+", "tvm sport+", "tvmsport"], sport_only=True),
    }},
    "Turchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "canali": {
            "TRT Spor": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", ["trt spor", "trt spor hd"], ["trt.spor.hd.tr", "trt.spor.tr", "trtspor.tr"], True),
            "TRT Spor Yıldız": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr", "trtsporyildiz.tr"], True),
            "S Sport": _ch("https://www.ssportplus.com/", ["s sport", "s sport hd", "s sport 1", "s sport1"], ["s.sport.tr", "s.sport.hd.tr", "s.sport.1.tr"], True, "pay"),
            "S Sport 2": _ch("https://www.ssportplus.com/", ["s sport 2", "s sport 2 hd", "s sport2"], ["s.sport.2.tr", "s.sport.2.hd.tr"], True, "pay"),
        },
    },
    "Rep. Ceca": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
        "canali": {
            "ČT sport": _ch("https://sport.ceskatelevize.cz/", ["čt sport", "ct sport", "čt sport hd", "ct sport hd", "čt sport plus", "ct sport plus", "ct4 sport"], ["ct.sport.cz", "ctsport.cz", "ct.sport.hd.cz"], True),
            "ČT2": _ch("https://www.ceskatelevize.cz/ivysilani/", ["čt2", "ct2", "čt 2", "ct 2", "čt2 hd"], ["ct2.cz", "ct.2.cz"]),
            **{f"Sport {i} CZ": _ch("https://www.sport1tv.cz/", [f"sport {i}", f"sport{i}", f"sport {i} hd", f"sport{i} hd", f"sport {i} cz"], [f"sport{i}.cz", f"sport.{i}.cz", f"sport{i}.hd.cz"], True, "pay") for i in (1, 2)},
        },
    },
    "Slovacchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SK1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/slovakia.xml.gz",
        "canali": {
            "STVR :Šport": _ch("https://www.stvr.sk/televizia/sport", [":šport", "šport", "stvr :šport", "stvr šport", "rtvs šport", "rtvs sport", ":sport"], [":šport.hd.sk", ":šport.sk", "rtvs.sport.sk"], True),
            "Jednotka": _ch("https://www.stvr.sk/televizia/live-1", ["jednotka", "jednotka hd", "stvr jednotka"], ["jednotka.hd.sk", "jednotka.sk"]),
            "Dvojka": _ch("https://www.stvr.sk/televizia/live-2", ["dvojka", "dvojka hd", "stvr dvojka"], ["dvojka.hd.sk", "dvojka.sk"]),
            "Markíza": _ch("https://voyo.markiza.sk/", ["markíza", "tv markíza", "markiza", "markíza hd"], ["markíza.hd.sk", "markiza.sk"]),
            "Dajto": _ch("https://voyo.markiza.sk/", ["dajto", "tv dajto", "dajto hd"], ["dajto.hd.sk", "dajto.sk"]),
        },
    },
    "Lussemburgo": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LU1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/luxembourg.xml.gz",
        "canali": {
            "RTL Télé Lëtzebuerg": _ch("https://www.rtl.lu/tele", ["rtl télé lëtzebuerg", "rtl tele letzebuerg", "rtl letzebuerg", "rtl télé", "rtl tele"]),
            "RTL Zwee": _ch("https://www.rtl.lu/tele", ["rtl zwee", "rtl 2 letzebuerg", "rtl zwee hd"]),
        },
    },
    "Lituania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LT1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/lithuania.xml.gz",
        "canali": {
            "LRT Televizija": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", ["lrt televizija", "lrt", "lrt tv", "lrt hd"]),
            "LRT Plius": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", ["lrt plius", "lrt kultūra", "lrt kultura"]),
        },
    },
    "Lettonia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LV1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/latvia.xml.gz",
        "canali": {
            "LTV1": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv1", ["ltv1", "ltv 1", "ltv1 hd"]),
            "LTV7": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv7", ["ltv7", "ltv 7", "ltv7 hd"]),
        },
    },
    "Ucraina": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UA1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/ukraine.xml.gz",
        "canali": {
            "Suspilne Sport": _ch("https://suspilne.media/sport/", ["suspilne sport", "суспільне спорт", "pershyi sport"], sport_only=True),
            "Pershyi": _ch("https://suspilne.media/", ["pershyi", "перший", "suspilne pershyi", "ua: перший"]),
            "MEGOGO Sport": _ch("https://megogo.net/", ["megogo sport", "мегого спорт"], sport_only=True),
        },
    },
    "Slovenia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/slovenia.xml.gz", "canali": {
        "TV Slovenija 1": _ch("https://www.rtvslo.si/tv/vzivo/tvs1", ["tv slovenija 1", "slo 1", "tv slo 1", "slovenija 1"]),
        "TV Slovenija 2": _ch("https://www.rtvslo.si/tv/vzivo/tvs2", ["tv slovenija 2", "slo 2", "tv slo 2", "slovenija 2"]),
        "Kanal A": _ch("https://www.24ur.com/", ["kanal a", "kanal a slovenija", "kanal a hd"]),
    }},
    "Estonia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/estonia.xml.gz", "canali": {
        "ETV": _ch("https://etv.err.ee/", ["etv", "etv hd"]),
        "ETV2": _ch("https://etv2.err.ee/", ["etv2", "etv 2", "etv2 hd"]),
    }},
    "Islanda": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/iceland.xml.gz", "canali": {
        "RÚV": _ch("https://www.ruv.is/sjonvarp", ["rúv", "ruv", "ruv 1"]),
        "RÚV 2": _ch("https://www.ruv.is/sjonvarp", ["rúv 2", "ruv 2"]),
    }},
    "Georgia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/georgia.xml.gz", "canali": {
        "1TV Sport": _ch("https://1tv.ge/", ["1tv sport", "pirveli arkhi sport", "1 არხი სპორტი"], sport_only=True),
        "1TV Georgia": _ch("https://1tv.ge/", ["1tv", "1tv georgia", "პირველი არხი"]),
    }},
    "Macedonia del Nord": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/macedonia.xml.gz", "canali": {
        "MRT 1": _ch("https://play.mrt.com.mk/", ["mrt 1", "mtv 1", "мрт 1"]),
        "MRT 3": _ch("https://play.mrt.com.mk/", ["mrt 3", "mtv 3", "мрт 3"], sport_only=True),
    }},
    "Montenegro": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/montenegro.xml.gz", "canali": {
        "RTCG 1": _ch("https://rtcg.me/", ["rtcg 1", "tvcg 1", "rtcg1"]),
        "RTCG 2": _ch("https://rtcg.me/", ["rtcg 2", "tvcg 2", "rtcg2"]),
    }},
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
        "canali": {
            "RTS 1": _ch("https://rtsplaneta.rs/", ["rts 1", "rts1", "rts 1 hd"], ["rts.1.hd.rs", "rts.1.rs", "rts1.rs"]),
            "RTS 2": _ch("https://rtsplaneta.rs/", ["rts 2", "rts2", "rts 2 hd"], ["rts.2.hd.rs", "rts.2.rs", "rts2.rs"]),
            **{f"Arena Premium {i} RS": _ch("https://www.tvarenasport.com/", [f"arena premium {i}", f"arena premium {i} hd", f"arena sport premium {i}"], [f"arena.premium.{i}.hd.(rs).rs", f"arena.premium.{i}.rs"], True, "pay") for i in range(1, 6)},
            **{f"Arena Sport {i} RS": _ch("https://www.tvarenasport.com/", [f"arena sport {i}", f"arena sport {i} hd"], [f"arena.sport.{i}.hd.(rs).rs", f"arena.sport.{i}.rs"], True, "pay") for i in range(1, 7)},
            "Arena Fight RS": _ch("https://www.tvarenasport.com/", ["arena fight", "arena fight hd"], ["arena.fight.hd.(rs).rs", "arena.fight.rs"], True, "pay"),
        },
    },
    "Croazia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz",
        "canali": {
            "HRT 1": _ch("https://hrti.hrt.hr/", ["hrt 1", "hrt1", "htv 1", "hrt 1 hd"], ["hrt.1.hd.hr", "hrt.1.hr", "hrt1.hr"]),
            "HRT 2": _ch("https://hrti.hrt.hr/", ["hrt 2", "hrt2", "htv 2", "hrt 2 hd"], ["hrt.2.hd.hr", "hrt.2.hr", "hrt2.hr"]),
            "SPTV": _ch("https://www.sptv.hr/", ["sptv", "sportska televizija"], ["sptv.hr", "sportska.televizija.hr"], True),
            **{f"Arena Sport {i} HR": _ch("https://www.tvarenasport.hr/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} hr"], [f"arena.sport.{i}.hd.hr", f"arena.sport.{i}.hr"], True, "pay") for i in range(1, 7)},
            "Arena Fight HR": _ch("https://www.tvarenasport.hr/", ["arena fight", "arena fight hd", "arena fight hr"], ["arena.fight.hd.hr", "arena.fight.hr"], True, "pay"),
        },
    },
    "Bosnia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BA1.xml.gz",
        "canali": {
            "BHT 1": _ch("https://www.bhrt.ba/", ["bht 1", "bht1", "bht 1 hd"], ["bht.1.hd.ba", "bht.1.ba", "bht1.ba"]),
            "FTV": _ch("https://www.federalna.ba/", ["ftv", "federalna tv", "federalna televizija"], ["ftv.ba"]),
            "RTRS": _ch("https://www.rtrs.tv/", ["rtrs", "rtrs tv"], ["rtrs.ba", "rtrs.tv.ba"]),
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
            **{f"Art Sport {i}": _ch("https://artmotion.net/", [f"art sport {i}", f"artsport {i}", f"sport {i} ks"], [f"art.sport.{i}.al", f"artsport.{i}.al", f"art.sport.{i}.ks"], True, "pay") for i in range(1, 7)},
            "RTSH Sport": _ch("https://tvsh.rtsh.al/", ["rtsh sport", "rtsh sport hd"], ["rtsh.sport.al", "rtsh.sport.hd.al"], True),
        },
    },
    "Sudafrica": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ZA1.xml.gz", "canali": {
        "SABC Sport": _ch("https://www.sabcplus.com/", ["sabc sport", "sabc sport hd"], sport_only=True),
        "SABC 1": _ch("https://www.sabcplus.com/", ["sabc 1", "sabc1"]),
        "SABC 2": _ch("https://www.sabcplus.com/", ["sabc 2", "sabc2"]),
        "SABC 3": _ch("https://www.sabcplus.com/", ["sabc 3", "sabc3"]),
        "e.tv": _ch("https://www.etv.co.za/", ["e.tv", "etv"]),
    }},
    "Emirati Arabi": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AE1.xml.gz", "canali": {
        "AD Sports 1": _ch("https://adsports.ae/", ["ad sports 1", "abu dhabi sports 1", "ad sports 1 hd"], sport_only=True),
        "AD Sports 2": _ch("https://adsports.ae/", ["ad sports 2", "abu dhabi sports 2", "ad sports 2 hd"], sport_only=True),
        "Dubai Sports 1": _ch("https://www.awaan.ae/", ["dubai sports 1", "dubai sports", "dubai sports hd"], sport_only=True),
        "Dubai Sports 2": _ch("https://www.awaan.ae/", ["dubai sports 2", "dubai sports 2 hd"], sport_only=True),
        "Dubai Sports 3": _ch("https://www.awaan.ae/", ["dubai sports 3", "dubai sports 3 hd"], sport_only=True),
        "Sharjah Sports": _ch("https://maraya.sba.net.ae/", ["sharjah sports", "sharjah sports hd"], sport_only=True),
    }},
    "Egitto": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EG1.xml.gz", "canali": {
        "ON Time Sports 1": _ch("https://www.youtube.com/@OnTimeSports", ["on time sports", "on time sports 1", "ontime sports 1"], sport_only=True),
        "ON Time Sports 2": _ch("https://www.youtube.com/@OnTimeSports", ["on time sports 2", "ontime sports 2"], sport_only=True),
    }},
    "India": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IN1.xml.gz", "canali": {
        "DD Sports": _ch("https://prasarbharati.gov.in/", ["dd sports", "dd sports hd"], sport_only=True),
    }},
}

CANALI_BR_INFO = [
    (nome, f"https://www.youtube.com/@{handle}", pats)
    for nome, handle, pats in [
        ("CazéTV (YouTube)", "CazeTV", [r"\bcaz[ée]\s*tv\b", r"\bcaz[ée]\b"]),
        ("GE TV (YouTube)", "getv", [r"\bge\s*tv\b"]),
        ("Canal GOAT (YouTube)", "canalgoatbr", [r"\bcanal\s*goat\b"]),
        ("Xsports (YouTube)", "xsports.brasil", [r"\bx\s*sports\b"]),
        ("SportyNet (YouTube)", "SportyNetBrasil", [r"\bsportynet\b"]),
        ("N Sports (YouTube)", "NSports", [r"\bn\s*sports\b"]),
        ("Romário TV (YouTube)", "RomarioTVoficial", [r"\brom[áa]rio\s*tv\b", r"\btv\s*rom[áa]rio\b"]),
        ("Time Brasil (YouTube)", "TimeBrasil", [r"\btime\s*brasil\b"]),
        ("NBA Brasil (YouTube)", "nbabrasil", [r"\bnba\s*brasil\b"]),
        ("NBB (YouTube)", "NBB", [r"youtube\s*\(nbb\)", r"nbb\s*\(youtube\)", r"youtube\s+do\s+nbb", r"canal\s+do\s+nbb"]),
        ("SBT Sports (YouTube)", "SBTSports", [r"\bsbt\s*sports\b", r"youtube.*\bsbt\b"]),
        ("CNN Esportes (YouTube)", "cnnesportes", [r"\bcnn\s*esportes?\b"]),
        ("Itatiaia Esporte (YouTube)", "itatiaiaesporte", [r"\bitatiaia\s*esportes?\b", r"youtube.*\bitatiaia\b"]),
        ("Desimpedidos (YouTube)", "desimpedidos", [r"\bdesimpedidos\b"]),
        ("TNT Sports (YouTube)", "TNTSportsBR", [r"tnt\s*sports.*youtube", r"youtube.*tnt\s*sports", r"\btnt\s*sports\s*brasil\b"]),
        ("ESPN Brasil (YouTube)", "espnbrasil", [r"espn.*youtube", r"youtube.*espn"]),
        ("Canal GOL Brasil (YouTube)", "canalgolbrasil", [r"canal\s*gol\s*br", r"golbrasil\s*youtube"]),
        ("Jovem Pan Esportes (YouTube)", "jovempanesportes", [r"\bjovem\s*pan\b.*youtube", r"youtube.*\bjovem\s*pan\b", r"\bjovem\s*pan\s*esportes\b"]),
        ("UOL Esporte (YouTube)", "UOLEsporte", [r"\buol\s*esporte\b", r"\buol\b.*youtube", r"youtube.*\buol\b"]),
        ("Esporte na Band (YouTube)", "esportenaband", [r"\besporte\s+na\s+band\b"]),
        ("Vôlei Brasil / CBV (YouTube)", "voleibrasil", [r"v[ôo]lei\s*brasil", r"canal\s*v[ôo]lei"]),
        ("CONCACAF (YouTube)", "concacaf", [r"concacaf.*youtube", r"youtube.*concacaf"]),
    ]
]

CANALI_BR_ESCLUSI_REGEX = r"\b(?:metr[óo]poles|fpef|disney\s*\+|sportv|bandsports|band\s+sports|premiere|onefootball|ppv)\b"

REMOVED_CHANNELS = {
    "Disney+ BR", "SporTV", "SporTV 2", "SporTV 3", "Prime Video BR",
    "ESPN BR", "ESPN 2 BR", "ESPN 3 BR", "ESPN 4 BR", "ESPN Brasil", "BandSports",
    "Premiere", "Premiere 2", "Premiere 3",
    "ESPN+", "ESPN MX", "ESPN 2 MX", "ESPN 3 MX", "ESPN Deportes", "ESPNU", "Peacock", "DAZN UK",
    "TSN", "Sportsnet", "Sportsnet One", "Sportsnet 360", "RDS", "RDS2", "RDS Info",
    "Unbeaten", "On Patrol: Live", "Sports Illustrated TV", "SI TV",
    "FOX", "Fox Deportes", "Fox Cricket", "Fox Soccer Plus", "FOX Sports", "CHSN", "MSG", "MSG 2", "MSG Sportsnet", "Willow", "Willow Sports", "Altitude",
    "Monumental Sports Network", "Gulf Coast Sports and Entertainment Network", "SPACE",
    "NBA League Pass", "CNBC", "NBC", "NBC Sports NOW", "NBC Universo", "Universo", "CBS", "CBS Sports HQ", "CBS Sports Network", "Paramount+ US", "Paramount+ BR", "Telemundo",
    "ABC", "TNT", "UniMás", "truTV", "USA Network", "Fast Sports", "ViX Premium",
    "Tennis+", "PFL MMA", "Team USA TV", "Azteca Deportes Network", "Canela.TV Deportes", "Estrella TV Deportes", "FUEL TV",
    "RYZ Sports Network", "HBCUGO SPORTS", "ACC Digital Network", "Big 12 Studios", "Speed Sport 1", "Racing America", "FloRacing 24/7",
    "Scripps Sports Network", "ONE Championship TV", "NFL Channel", "F1 Channel", "PGA TOUR", "UEFA Champions League", "MLB", "NBA", "NHL",
    "Sportklub PL", "SportsGrid", "Qello Concerts", "M+ Golf", "Canal 11",
    "Eurosport 1 PT", "Eurosport 2 PT", "Eurosport 1 FR", "Eurosport 2 FR", "Eurosport 1 ES", "Eurosport 2 ES", "Eurosport 1 PL", "Eurosport 2 PL",
    "Sport TV+", "Sky Sports+", "JOJ Sport", "JOJ Sport 1", "JOJ Sport 2", "JOJ Šport",
    "RTP Desporto 1", "RTP Desporto 2", "RTP Desporto 3", "RTP Desporto 4", "RTP Desporto 5",
    "BBC R5SX", "Inter TV", "BTV", "BTV1", "Sporting TV", "Porto Canal", "MUTV", "One Soccer", "TV4 Tennis", "NHL Centre Ice",
}
REMOVED_CHANNELS_LOW = {c.lower() for c in REMOVED_CHANNELS}

HARD_BLOCKED_RE = re.compile(
    r"^(?:abc(?:\s+(?:east|west|hd|network|news|\d+))?|tnt(?:\s+(?:east|west|hd|drama))?|unim[áa]s|trutv|usa\s*network|espnu|espn\s*u|"
    r"cbs\s*sports?\s*(?:network|net|hq)|nfl\s*channel|f1\s*channel|pga\s*tour|uefa\s*champions\s*league|mlb(?:\s*channel)?|"
    r"nba(?:\s*fast)?(?:\s*channel)?|nhl(?:\s*channel)?|fox\s*sports?(?:\s*now)?|si\s*tv|tennis\+|pfl(?:\s+mma)?|team\s+usa\s+tv|"
    r"azteca\s+deportes\s+network|canela(?:\.tv)?\s*deportes?|estrella(?:\s*tv)?\s*deportes?|fuel\s*tv|ryz\b.*|hbcugo\b.*|"
    r"acc\s*(?:digital|network)\b.*|big\s*12\b.*|speed\s*sport\b.*|racing\s*america\b.*|floracing\b.*|scripps\s*sports?\b.*|"
    r"one\s+championship\s+tv|vix\s+premium|fast\s+sports?)$|"
    r"\b(?:bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|btv\d*|sporting\s*tv|porto\s*canal|one\s*soccer|"
    r"fox\s*(?:cricket|soccer|deportes)|monumental\s*sports|gulf\s*coast|space\b|game\s*\d+|nhl\s*cent(?:re|er)\s*ice|"
    r"rds\d*|msg\w*|chsn|willow\w*|altitude|nba\s*league\s*pass|espn\s*(?:mx|deportes|\+)|espn\s*brasil(?!\s*\(youtube\))|"
    r"espn\s*u\b|espnu|nbc\w*|cnbc|universo|peacock|joj\s*[sš]port|cosmote|novasports?|nova\s*sport|sportklub|sportsgrid|qello|"
    r"telemundo(?!\s+deportes\s+ahora)|unbeaten|on\s*patrol|sports\s+illustrated|paramount|diema\s*sport|max\s*sport|ring\.bg|"
    r"cytavision|cablenet|primetel|tsn\d*|sportsnet|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|m\+\s*golf|movistar\s+golf)\b",
    re.I,
)

AUTO_EXCLUDE_CHANNEL_RE = (
    r"\b(?:sportklub|sportsgrid|qello|draftkings|m\+\s*golf|movistar\s+golf|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|"
    r"rtp\s*desporto(?!\s*\(youtube\))|sportv|bandsports|band\s*sports|premiere|espn(?:\s*\+|\s*mx|\s*brasil(?!\s*\(youtube\))|\s*deportes|\s*u)?\d*|"
    r"fox\s*(?:deportes|cricket|soccer|league|footy|sports?)|msg\w*|chsn|chicago\s*sports\s*network|gulf\s*coast|monumental|"
    r"willow\w*|altitude|nba\s*league\s*pass|nba\s*lp|nhl\s*cent(?:re|er)\s*ice|mlb\s*extra|game\s*\d+|"
    r"nbc\w*|cnbc|universo|telemundo(?!\s+deportes\s+ahora)|joj\s*[sš]port|cosmote|novasports?|nova\s*sport|"
    r"peacock|tsn\d*|sportsnet|rds\d*|unbeaten|on\s*patrol|sports\s+illustrated|paramount|one\s*soccer|"
    r"bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfc\s*tv|arsenal\s*tv|real\s+madrid\s+tv|chelsea|bar[çc]a\s*tv|man\s*city|inter\s*24|"
    r"diema\s*sport|max\s*sport|ring\.bg|cytavision|cablenet|primetel|tv4\s*(?:tennis|hockey|fotboll|motor)|c\s*more|v\s*sport|viaplay|"
    r"poker|wpt|tna|wwe|impact|billiard|cornhole|fishing|hunting|fubo(?!\s*sports?\s*network)|nascar|pbr|rodeo|golfpass|pickleball|"
    r"news|weather|fox\s+soul|the\s+ultimate\s+fighter|\btuf\b|space\b|ctv\s+two|wcvb|komo|cftk|cjdc|cfpl|mctv|"
    r"concert|music|mtv|vh1|comedy|cartoon|nickelodeon|disney\s+(?:channel|junior|xd)|teleshop|qvc|"
    r"cnn|bbc\s+news|sky\s+news|euronews|france\s*24|al\s*jazeera|bloomberg|cgtn|cctv|adult|xxx)\b"
)

PAY_NETWORK_RE = (
    r"\b(?:sky\s*sp\w*|dazn\d*|espn\w*|eurosport\w*|bein(?!\s*sports?\s*xtra)|tnt\s*sports?|premier\s*sports?|"
    r"arena\s*(?:sport|premium|fight)|supersport\w*|tring\s*sport|art\s*sport|digi\s*sport|prima\s*sport|"
    r"canal\+|movistar|m\+\s*\w+|sport\s*tv|eleven\s*sports?|polsat\s*sport|fox\s*(?:sports?\d*|cricket|soccer|deportes|league|footy)|"
    r"fs[12]|nfl\s*network|nba\s*tv|nhl\s*network|mlb\s*network|tennis\s*channel(?!\s*2)|golf\s*channel|"
    r"nesn|yes\s*network|masn|marquee|bally|fanduel\s*sports|monumental\s*sports|spectrum|optus|stan\s*sport|kayo|foxtel|"
    r"o2\s*tv|oneplay|magenta|s\s*sport|ziggo|viaplay|v\s*sport|tyc\s*sports|directv|dsports|win\s*sports|afizzionados|tudn|"
    r"btv\d*|sporting\s*tv|porto\s*canal|sportdigital|motowizja|fightklub|cosmote|novasports?|nova\s*sport|joj|"
    r"mutv|inter\s*tv|one\s*soccer|rds\d*|tsn\d*|sportsnet|diema\s*sport|max\s*sport|cytavision|cablenet|primetel|ssc\s*sport|osn|space|vix\s+premium)\b"
)

CROSS_BORDER_DOMESTIC_RE = {
    "Germania": r"^(?:rtl(?!\s*(?:t[ée]l[ée]|zwee))|nitro|sat\.?1|prosieben|das\s*erste|zdf|sport1|df1)\b",
    "Inghilterra": r"^(?:bbc\s*(?:one|two|three|four|scotland|alba)|itv\s*[1-4]?|channel\s*[45]|s4c)\b",
    "Francia": r"^(?:tf1|france\s*[2-5]|m6|w9|l'[ée]quipe)\b",
    "Italia": r"^(?:rai\s*(?:1|2|3|sport|play)|canale\s*5|italia\s*1|20\s*mediaset|tv8|cielo|nove|dmax|supertennis|sportitalia)\b",
    "Spagna": r"^(?:la\s*[12]|teledeporte|rtve|cuatro|telecinco|antena\s*3|lasexta|gol\s*play)\b",
    "Portogallo": r"^(?:rtp\s*[1-3]|sic|tvi|cmtv)\b",
}


def is_channel_blocked(ch_name, paese=""):
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", ch_name or "").strip()
    p_low = (paese or "").strip().lower()
    if not clean or p_low == "armenia":
        return True
    low = clean.lower()
    if low in REMOVED_CHANNELS_LOW:
        return True
    if "eurosport" in low and paese not in ("Italia", "Germania"):
        return True
    if low == "tv6" and paese != "Svezia":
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
        r"fubo\s*sports?\s*network|tennis\s*channel\s*2|roku\s*sports?|rugbypass|telemundo\s*deportes\s*ahora|"
        r"svt|nrk|dr\d|drtv|yle|rt[ée]|tg4|npo|sbs|7mate|7two|9gem|tvnz|cbc|chilevisi[óo]n|caracol|rcn|azteca|telefe|tv\s*p[úu]blica|"
        r"ert|ερτ|m4\s*sport|[čc]t\s*sport|:?[šs]port|rtsh|trt\s*spor|teledeporte|rtve|supertennis|sportitalia|pluto|bnt|sabc|"
        r"ad\s*sports|dubai\s*sports|on\s*time\s*sports|dd\s*sports|tvm|la\s*une|tipik|tvr|pro\s*tv|hrt|rts|bht|lrt|ltv|etv|slovenija|kanal\s*a|r[úu]v|suspilne|megogo)\b",
        low,
    )) or ("sports" in (cats_text or "").lower())
    is_pay = bool(re.search(PAY_NETWORK_RE, low))
    if "eurosport" in low and paese not in ("Italia", "Germania"): is_pay = True
    tipo = "pay" if is_pay else "free"
    link_map = (
        (r"\byahoo\b", "https://www.yahoosports.tv/"),
        (r"\bfanduel\s*tv\b", "https://www.fanduel.com/watch"),
        (r"\bgolazo\b", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        (r"\bbein\s+sports\s+xtra\b", "https://www.beinsports.com/en-us/bein-sports-xtra"),
        (r"\bfifa\+", "https://www.plus.fifa.com/"),
        (r"\beurovision\b", "https://eurovisionsport.com/"),
        (r"\bfubo\s*sports?\s*network\b", "https://www.fubosportsnetwork.com/"),
        (r"\btennis\s*channel\s*2\b", "https://www.tennischannel.com/"),
        (r"\broku\s*sports\b", "https://therokuchannel.roku.com/"),
        (r"\brugbypass\b", "https://rugbypass.tv/"),
        (r"\btelemundo\s*deportes\s*ahora\b", "https://www.youtube.com/@deportes"),
        (r"\bpluto\b", "https://pluto.tv/"),
        (r"\bplex\b", "https://watch.plex.tv/live-tv"),
        (r"\broku\b", "https://therokuchannel.roku.com/"),
        (r"\brakuten\b", "https://www.rakuten.tv/"),
        (r"\bsamsung\b", "https://www.samsung.com/us/televisions-home-theater/tvs/tvplus/"),
        (r"\bert(?:\s*[123]|\s*sports?|\s*flix)?\b|\bερτ", "https://www.ertflix.gr/"),
        (r"\bm4\b", "https://mediaklikk.hu/m4-sport/"),
        (r"\b[čc]t\s*sport\b|\b[čc]t2\b", "https://sport.ceskatelevize.cz/"),
        (r":?[šs]port\b|jednotka|dvojka", "https://www.stvr.sk/televizia/sport"),
        (r"\bsvt", "https://www.svtplay.se/"), (r"\btv6\b", "https://www.tv6.se/"),
        (r"\bnrk", "https://tv.nrk.no/"), (r"\btv\s*2\s*direkte\b", "https://play.tv2.no/"),
        (r"\bdr\s*[12]\b|\bdrtv\b", "https://www.dr.dk/drtv"),
        (r"\byle\b", "https://areena.yle.fi/"), (r"\brt[ée]", "https://www.rte.ie/player/"),
        (r"\btg4\b", "https://www.tg4.ie/en/player/watch-live/"), (r"\bnpo\b", "https://npo.nl/start/"),
        (r"\bla\s*une\b|\btipik\b", "https://auvio.rtbf.be/"), (r"\btvr\b", "https://www.tvrplus.ro/"),
        (r"\bhrt\b", "https://hrti.hrt.hr/"), (r"\brts\s*[12]\b", "https://rtsplaneta.rs/"),
        (r"\bbht\b", "https://www.bhrt.ba/"), (r"\blrt\b", "https://www.lrt.lt/mediateka"),
        (r"\bltv\b", "https://ltv.lsm.lv/"), (r"\bslovenija\b", "https://www.rtvslo.si/tv/"),
        (r"\betv", "https://etv.err.ee/"), (r"\br[úu]v\b", "https://www.ruv.is/sjonvarp"),
        (r"\b(?:channel\s*7|7mate|7two|7plus)\b", "https://7plus.com.au/live-tv"),
        (r"\b(?:channel\s*9|9gem|9now)\b", "https://www.9now.com.au/live-tv"),
        (r"\bsbs\b", "https://www.sbs.com.au/ondemand/live"), (r"\btvnz\b", "https://www.tvnz.co.nz/livetv"),
        (r"\bcbc\b", "https://gem.cbc.ca/live"), (r"\bazteca\b", "https://www.tvazteca.com/aztecadeportes"),
        (r"\btelefe\b", "https://mitelefe.com/vivo/"), (r"\btv\s*p[úu]blica\b", "https://www.tvpublica.com.ar/vivo/"),
        (r"\bchilevisi[óo]n\b", "https://www.chilevision.cl/senal-online"), (r"\bcaracol\b", "https://www.caracoltv.com/senal-vivo"),
        (r"\brcn\b", "https://www.canalrcn.com/senal-en-vivo"), (r"\b(?:teledeporte|rtve)\b", "https://www.rtve.es/play/videos/directos/"),
        (r"\bbnt\b", "https://tv.bnt.bg/"), (r"\bsabc\b", "https://www.sabcplus.com/"),
        (r"\b(?:ad\s*sports|abu\s*dhabi\s*sports)\b", "https://adsports.ae/"), (r"\bdubai\s*sports\b", "https://www.awaan.ae/"),
        (r"\btvm\b", "https://tvmi.mt/"),
    )
    link = next((u for pat, u in link_map if re.search(pat, low)), f"https://www.google.com/search?q={quote_plus(nome_canale + ' live streaming')}")
    return is_sport_ch, tipo, link


BANNED_EVENT_RE = re.compile(
    r"\b(?:hyrox|liga\s+betclic|ta[çc]a\s+das\s+favelas|taca\s+das\s+favelas|super\s+league\s+basketball|maratona|marathon|"
    r"nedbank\s+golf\s+challenge|hero\s+world\s+challenge|golf\s+challenge|cricket\s+reload|tnt\s+sports\s+reload|"
    r"the\s+ultimate\s+fighter|wbbl\s*hlts|radiocronaca|pre\s*-\s*game|football\s*-\s*b[üu]hne|agenda\s+setters|unfiltered:|multichampions)\b",
    re.I,
)

PAROLE_DA_ESCLUDERE = [
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal", "meteo", "previsioni", "teleshopping", "quizshow", "reality", "blab",
    "bienvenue chez les", "admiral quiz", "gimnastica de dimineata", "stirile digi sport", "știrile digi sport", "digi gol", "digi show", "digi sport special",
    "fotbal club", "futbol club", "fotbal european", "avancronica", "liga digi sport", "superliga show", "fotbal show", "inside serie a", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the big interview", "the ultimate fighter", "the agenda setters", "agenda setters", "unfiltered:",
    "gündem spor", "gundem spor", "gündem futbol", "gundem futbol", "aktüel futbol", "aktuel futbol", "ilk baskı", "ilk baski", "dünyadan spor",
    "set sayısı", "hedef süper lig", "avrupa'dan futbol", "maç özel", "maç sonu", "rico momento", "nova era", "tragedia heysel", "heysel", "docufilm",
    "welt zu gast", "die tuning profis", "lewis moody", "our future football", "playing for our future", "shriners children", "mini-golf", "minigolf",
    "nedbank golf challenge", "hero world challenge", "golf challenge", "tnt sports reload", "tnt sports cricket reload", "cricket reload",
    "taça das favelas", "taca das favelas", "liga betclic", "super league basketball", "doc. sport", "doc sport", "sport doc",
    "alle spiele, alle punkte", "desporto - rtp antena", "rtp antena 1", "najava programa", "sport bez granica", "arena specijal", "zviždaljka",
    "mi živimo za nogomet", "zona zdravog sporta", "kilencnyilasok", "konkurrenz durch", "die konkurrenz", "further coverage", "coverage from the",
    "sierra canyon", "archbishop stepinac", "spire academy", "hoop hall", "comedyserie", "dauerwerbesendung", "storage wars",
    "azərbaycan kinosu", "bədii film", "cizgi serial", "новости", "o meu clube", "transmissão do programa", "titulares - informação", "wbbl hlts",
    "radiocronaca", "pre-game", "pre - game", "football - bühne", "the big break", "tea break", "multichampions", "multiliga",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|analyse\w*|losowanie|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|"
    r"ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava|punkte|reload|hlts|antevis[ãa]o|informa[çc][ãa]o|magazyn|radiocronaca|wrap)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:film|movie|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|doc\.?\s*sport|sport\s+doc|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|jeunesse|enfants|animation|dessin\s*anim[ée]?|carton[ei]|bambini|ragazzi|kinder|"
    r"comedy|commedia|show|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|magazyn\w*|"
    r"music\s*&\s*radio|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\b(?:diretta|live|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|na\s+żywo|ζωνταν[άα]|прямой\s+эфир|otseülekanne|tiesiogiai|tiešraidē|bein\s+útsending)\b"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|(?:[-–—:|]\s*vt\b|\(\s*vt\s*\)|\bvt\s*[-–—:])|"
    r"\b(?:replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"action\s+from|reload|reluare|înregistrat|rezumat\w*|compacto|resumo|herhaling|samenvatting|tekrar[ıi]?|[öo]zet\w*|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"repr[íi]za|z[áa]znam|sest[řr]ih|zostrih|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|repriza|snimak|pregled\s+kola|rishikim|p[ëe]rs[ëe]ritje|perseritje|p[ëe]rmbledhje|powt[óo]rka|skr[óo]t|"
    r"реприза|снимак|повтор|запись|обзор|итоги|t[əe]krar|icmal|partita\s+storica|partite\s+storiche|match\s+storico|archivio|amarcord|vintage|rewind|throwback|memory\s*-\s*rai|memorial|kordus)\b"
)

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b", r"\bta[çc]a\s+das\s+favelas\b", r"\bliga\s+betclic\b", r"\bsuper\s+league\s+basketball\b",
    r"\bufc\s*(?:[1-9]\d?|1\d\d|2\d\d|3[01]\d)\b", r"\b(?:maratona|marathon|half\s*marathon|mezza\s+maratona)\b",
    r"\b(?:college\s+basket\w*|men'?s\s+college\s+basket\w*|women'?s\s+college\s+basket\w*|ncaa\s+basket\w*|ncaab|ncaaw|march\s+madness|sec/acc|big\s*10|big\s*ten|big\s*12|big\s*east)\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|archbishop\s*stepinac|spire\s*academy|montverde\s*academy|oak\s*hill\s*academy|hoop\s*hall|eybl|ot7)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links|new\s+york\s+golf)\b",
    r"\b(?:a-?league|australia\s+a-?league|sydney\s+fc|melbourne\s+(?:city|victory)|western\s+sydney|adelaide\s+united|brisbane\s+roar|perth\s+glory|central\s+coast\s+mariners|macarthur\s+fc|newcastle\s+jets|wellington\s+phoenix|auckland\s+fc)\b",
    r"\b(?:j-?league|j[123]\s+league|we\s+league|campeonato\s+japon[êe]s|liga\s+japonesa|b\.?\s*league|sanfrecce|vissel\s+kobe|urawa\s+reds|kashima\s+antlers|yokohama\s+f|kawasaki\s+frontale|machida\s+zelvia|gamba\s+osaka|cerezo\s+osaka|nagoya\s+grampus|fc\s+tokyo)\b",
    r"\b(?:afl|aussie\s+rules|australian\s+rules|nrl|rugby\s+league|netball|gaa|gaelic\s+football|hurling|camogie|bandy|floorball|innebandy|salibandy)\b",
    r"\bcurling\b|керлинг|кёрлинг",
    r"\b(?:equitazione|ippica|horse racing|h[íi]pica|equestrian|pferdesport|pferderennen|reitsport|springreiten|dressur|galopp|show jumping|salto ostacoli|lovagl[áa]s|dostihy|hipodrom|at[çc][ıi]l[ıi]q|c[ıi]d[ıi]r|конный\s+спорт|скачки)\b",
    r"\bp[áa]del\b", r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs|șah|sakk|šachy|шахмат\w*|σκάκι)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl|tsurigasaki|s\.one|s\.two)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b|\bsls\s+skate\b|\bskate\b|скейтборд",
    r"\bkings?\s*(?:league|cup)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football|пляжный\s+футбол)\b",
    r"\b(?:tennistavolo|table\s+tennis|t[êe]nis\s+de\s+mesa|ping\s+pong|\bwtt\b)\b|настольный\s+теннис",
    r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala|cbfs|\blnf\b|mini-?fotbal)\b|мини-?футбол",
    r"\b(?:formula\s*2|\bf2\b|fia\s+f2)\b", r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+(?:europeia|do\s+mundo)\s+feminin[ao]\b|\bwomen'?s?\s+(?:europa\s+cup|world\s+cup)\b", r"\bnations\s+championship\b",
    r"\b(?:boxe|boxing|boxeo|boxen|pugilato|bare\s*knuckle|bkfc|matchroom|queensberry|boks|öklözés|πυγμαχία)\b|бокс\w*",
    r"\b(?:karate|judo|taekwondo|wrestling|grappling|muay\s*thai|kickboxing|rws|kok\s*fight|küreş|güreş|güləş|πάλη)\b|борьб\w*|дзюдо|таеквондо|карате",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|copa\s+s[ãa]o\s+paulo|ta[çc]a\s+bh|aspirantes|youth\s*league|juniores|berretti|"
    r"serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|serie\s*a3|lega\s+pro|serie\s*c\d?|serie\s*c\s*now|coppa\s+italia\s+serie\s+c|"
    r"2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|2\.?\s*bl|zweite\s+liga|2\.?\s*fu[ßs]ball-?bundesliga|3\.?\s*liga|dritte\s*liga|"
    r"admiral\s*2\.?\s*liga|2\.?\s*liga|erste\s*liga|regionalliga|oberliga|segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|la\s*liga\s*2|primera\s*federaci[óo]n|"
    r"ligue\s*2|ligue\s*3|ligue\s*b|efl\s*championship|league\s*one|league\s*two|challenge\s*league|challenger\s*pro\s*league|1b\s*pro\s*league|"
    r"eerste\s*divisie|keuken\s*kampioen|liga\s*portugal\s*2|segunda\s*liga|liga\s+2|liga\s+a\s+2-a|tff\s*[123]\.?\s*lig|trendyol\s*1\.?\s*lig|nesine\s*[23]\.?\s*lig|turska\s*2\.?\s*liga|nb\s*ii|фнл|первая\s+лига|"
    r"betclic\s*1\s*liga|1\.?\s*liga\s+polska|fortuna\s*1\s*liga|superliga\s*b|superliga\s*2|liga\s+u|proa|prob|lnb\s*pro\s*b|2\.\s*basketball|"
    r"leb\s*oro|primera\s*feb|segunda\s*feb|g[\s-]*league|del2|swiss\s*league|sv\.?\s*league|daido\s*life|s[ée]rie\s*[cd]|serie\s*[cd]|série\s*b|"
    r"seconda\s*divisione|second\s*division|2a\s*divisione|2nd\s*division|divisi[óo]n\s*de\s*plata|brasileir[ãa]o\s*(?:s[ée]rie\s*)?b|paulist[ãa]o\s*a2|paulista\s*a2)\b"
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
POLAND_BASKET_REGEX = (
    r"\b(?:orlen\s+basket\s+liga|\bplk\b|energa\s+basket|pge\s+start\s+lublin|[śs]l[ąa]sk\s+wroc[łl]aw|slask\s+wroclaw|"
    r"amw\s+arka\s+gdynia|arka\s+gdynia|dziki\s+warszawa|trefl\s+sopot|zastal\s+zielona\s+g[óo]ra|king\s+szczecin|"
    r"stal\s+ostr[óo]w|anwil\s+w[łl]oc[łl]awek|d[ąa]browa\s+g[óo]rnicza|czarni\s+s[łl]upsk|gtk\s+gliwice|sp[óo]jnia\s+stargard|"
    r"legia\s+kosz|toru[ńn]\s+basket|twarde\s+pierniki|mamba)\b"
)
POLAND_VOLLEY_REGEX = (
    r"\b(?:plusliga|tauron\s+liga|ks\s+villa\s+verde|ostr[óo]dzianka|energa\s+manekin|olimpia\s+grudzi[ąa]dz|mks\s+kalisz|"
    r"industria\s+kielce|asseco\s+resovia|zaksa|jastrz[ęe]bski|projekt\s+warszawa|warta\s+zawiercie|skra\s+be[łl]chat[óo]w|"
    r"chemik\s+police|developres|trefl\s+gda[ńn]sk|indykpol|cuprum|[śs]lepsk|bogdanka\s+luk|norwid\s+cz[ęe]stochowa)\b"
)
DANISH_CALCIO_REGEX = (
    r"\b(?:3f\s+superliga|superligaen|nordicbet\s+liga|dbu\s+pokalen|pokalen|viborg|s[øo]nderjyske|randers|silkeborg|"
    r"vejle|lyngby|aab\s+aalborg|aalborg\s+bk|ob\s+odense|esbjerg|horsens|fc\s+fredericia|hobro|kolding)\b"
)
CYPRUS_CALCIO_REGEX = (
    r"\b(?:cyta\s+championship|cyprus\s+first|cypriot\s+cup|anorthosis|aek\s+larnaca|apollon\s+limassol|ael\s+limassol|"
    r"aris\s+limassol|nea\s+salamina|enosis\s+neon|ethnikos\s+achnas|karmiotissa|doxa\s+katokopias|omonia\s+aradippou|akritas)\b"
)
RUSSIA_CALCIO_REGEX = r"\b(?:russian\s+premier|ruska\s+liga|\brpl\b|\bрпл\b|чемпионат\s+россии|кубок\s+россии|zenit|spartak\s+mosc\w*|cska\s+mosc\w*|dinamo\s+mosc\w*|lokomotiv\s+mosc\w*|krasnodar|rubin\s+kazan|baltika|rostov|akhmat|krylia\s+sovetov|orenburg|fakel|sochi|pari\s+nn|торпедо)\b"
AUSTRIA_CALCIO_REGEX = r"\b(?:admiral\s+bundesliga|[öo]sterreichische\s+bundesliga|austrijska\s+liga|[öo]fb[\s-]*cup|rapid\s+wien|austria\s+wien|sturm\s+graz|wolfsberger|hartberg|altach|wsg\s+tirol|bw\s+linz|grazer\s+ak|\bgak\b|\blask\b|salzburg|ried)\b"
SERBIA_CALCIO_REGEX = r"\b(?:mozzart\s+bet\s+super|superliga\s+srbije|prva\s+liga\s+srbije|kup\s+srbije|srpska\s+liga|vojvodina|[čc]ukari[čc]ki|radni[čc]ki|spartak\s+subotica|napredak|mladost\s+lu[čc]ani|tsc\s+ba[čc]ka|novi\s+pazar|zeleznicar|imt\s+belgrade|tekstilac|partizan|stella\s+rossa|crvena\s+zvezda)\b"
ALBANIA_CALCIO_REGEX = r"\b(?:kategoria\s+superiore|abissnet\s+superiore|kategoria\s+e\s+par[ëe]|kupa\s+e\s+shqip[ëe]ris[ëe]|albanska\s+liga|\btirana\b|partizani|dinamo\s+city|vllaznia|egnatia|teuta|la[çc]i|sk[ëe]nderbeu|elbasani|bylis|flamurtari|af\s+elbasani)\b"

SERBIA_BASKET_REGEX = r"\b(?:\bkls\b|ko[šs]arka[šs]ka\s+liga\s+srbije|kup\s+radivoja\s+kora[ćc]a|mega\s+(?:mis|superbet)|fmp\s+beograd|borac\s+[čc]a[čc]ak|spartak\s+subotica|vojvodina|partizan|stella\s+rossa|crvena\s+zvezda)\b"
GREEK_BASKET_REGEX = r"\b(?:stoiximan\s+gbl|greek\s+basket|basket\s+league\s+greece|gr[čc]ka\s+liga|a1\s+ethniki|esake|promitheas|peristeri|kolossos|lavrio|karditsa|maroussi|panionios)\b"
TURKISH_BASKET_REGEX = (
    r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|turska\s+liga|t[üu]rk\s+telekom|tofa[şs]|kar[şs][ıi]yaka|"
    r"dar[üu][şs][şs]afaka|bah[çc]e[şs]ehir|petkim|merkezefendi|bursaspor|manisa|b[üu]y[üu]k[çc]ekmece|yalovaspor|mersin\s+msk|"
    r"band[ıi]rma|banvit|be[şs]ikta[şs]|besiktas|anadolu\s+efes|\befes\b|fenerbah[çc]e|galatasaray|onvo|alia[ğg]a|trabzonspor)\b"
)
BASKET_EURO_CUPS_REGEX = r"\b(?:eurolega|euroleague|evroliga|eurocup|basketball\s+champions\s+league|\bbcl\b|fiba|europei|mondiali|eurobasket|world\s+cup|liga\s+endesa|acb|nba)\b"

BR_STATALE_CALCIO_REGEX = (
    r"\b(?:paulist[ãa]o|campeonato\s+paulista|copa\s+paulista|carioca|campeonato\s+carioca|ta[çc]a\s+guanabara|ta[çc]a\s+rio|"
    r"mineiro|campeonato\s+mineiro|m[óo]dulo\s*ii|ga[úu]cho|gauch[ãa]o|campeonato\s+ga[úu]cho|recopa\s+ga[úu]cha|paranaense|catarinense|baiano|cearense|pernambucano|goiano|"
    r"candang[ãa]o|potiguar|paraibano|alagoano|sergipano|maranhense|piauiense|capixaba|amazonense|paraense|matogrossense|sul-matogrossense|copa\s+fares\s+lopes|copa\s+rio|copa\s+do\s+nordeste|copa\s+verde|estadual|estaduais)\b"
)
BR_VOLLEY_MASC_REGEX = r"\b(?:superliga\s+masculin[ao]|v[ôo]lei\s+masculin[ao]|copa\s+brasil\s+(?:de\s+)?v[ôo]lei\s+masculin|sada\s+cruzeiro|sesi\s+bauru|v[ôo]lei\s+renata|farma\s+conde|minas\s+t[êe]nis\s+clube)\b"
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
PERU_CALCIO_REGEX = r"\b(?:per[uùú]|liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|copa\s+(?:da\s+liga|do\s+peru|bicentenario)|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal|fbc\s+melgar|cienciano|sport\s+huancayo)\b"
ROMANIA_CALCIO_REGEX = (
    r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|"
    r"rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|universitatea\s+cluj|"
    r"fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|metaloglobus|csikszereda|cs[íi]ks\w*|fc\s+arge[șs]|voluntari|corvinul|chindia)\b"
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
HANDBALL_EURO_REGEX = r"\b(?:ehf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|europeu|euro\s*202\d|handball-?em|final\s*4|qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|liga\s+mistr[ůu]|liga\s+prvaka|e[uv]ropska\s+liga|e[uv]ropsko\s+prvenstvo|европ\w*|лига\s+чемпионов|лига\s+европы|danimarca|danemark|dinamarca|spagna|spania|espana|francia|france|franca|norvegia|norway|svezia|sweden|suecia|olanda|germania|germany|ungheria|hungary|hungria|polonia|polónia|slovenia|eslovénia|montenegro|islanda|islândia|turchia|turquia|turquía|ucraina|ucrânia|grecia|grécia|croazia|romania|serbia|austria|svizzera|δανία|ελλάδα|ισπανία|χάντμπολ)\b"
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl|hockey.*champions\s+league|liga\s+mistr[ůu].*hokej|liga\s+prvaka.*hokej)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|magazyn\w*|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|\b(?:fim\s+gala|gala\s+fim|awards?|ceremon\w*|premiazione|playing\s+for\s+our\s+future|doc\.?\s*sport|sport\s+doc|punkte|reload|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|antevis[ãa]o|transmiss[ãa]o\s+do\s+programa|informa[çc][ãa]o|titulares|resumo\s+da\s+temporada|"
    r"pre-?game|post-?game|pre\s*-\s*game|post\s*-\s*game|b[üu]hne|day\s+\d+\s+wrap|the\s+big\s+break|tea\s+break|radiocronaca|agenda\s+setters|unfiltered:|multichampions|multiliga|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|hlts|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|welt\s+zu\s+gast|emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"pregled\s+kola|emisija|najava\s+programa|sport\s+bez\s+granica|arena\s+specijal|zvi[žz]daljka|g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|match\s+of\s+the\s+day|sportscene|программа|журнал|ток-шоу|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto|canal\s+football\s+club|jour\s+de\s+foot|telefoot|t[ée]l[ée]foot|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption|losowanie|studio)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = r"[a-zäöüß]*sportstudio|\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga f|uwcl|wsl|nwsl|d1 arkema|frauenfu[ßs]ball|женщин|γυναικ[ώω]ν)\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*|çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|женщин|γυναικ[ώω]ν)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|ta[çc]a\s+de\s+portugal\s+(?:de\s+)?basquetebol|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|europa\s+league|conference\s+league|nations\s+league|cev|vnl|club\s+world|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|mondiali|world\s+cup|europei|euro\s*202\d|amichevol[ei]|testspiel|friendly)\b"

REGOLE_SPORT = [
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b", r"\bipl\b", r"\btest\s+match\b", r"\btest\s+cricket\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b", r"\bfossa\s+olimpica\b", r"\bskeet\b", r"\btrap\b"]),
    ("Bob & Skeleton", [r"\bbob\b", r"\bbobsleigh\b", r"\bskeleton\b", r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\bmonobob\b", r"\bbob\s+a\s+[24]\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"red\s*zone", r"американский футбол"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"\bformula\s*e\b", r"\be-?prix\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto2\b", r"\bmoto3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Snowboard", [r"\bsnowboard\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"сноуборд"]),
    ("Sci Alpino", [r"\bsci alpino\b", r"\bski alpin\b", r"\bski weltcup\b", r"\bski-weltcup\b", r"\bschi alpin\b", r"\balpesi s[íi]\b", r"\balpsk[ée] ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée] ly[žz]ovanie\b", r"\balpsko skijanje\b", r"\bslalom\b", r"\bdiscesa libera\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\babfahrt\b", r"\bcoppa del mondo di sci\b", r"горн\w*\s+лыж\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|sci di fondo|langlauf|ski de fond|cross-country|salto con gli sci|skispringen|combinata nordica)\b|биатлон|лыжные\s+гонки"]),
    ("Pattinaggio", [r"\b(?:short track|speed skating|figure skating|pattinaggio|skating\s+isu)\b|шорт-трек|коньк\w*"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"водное\s+поло", r"ватерполо", r"πόλο|υδατοσφαίριση"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleyball\b", r"\bv[ôo]lei\b", r"\bv[óo]leibol\b", r"\bvolei\b", r"\bvolejboll\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bcev\b", r"\bsuperlega\b", r"\bsuperliga\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ|πετοσφαίριση"]),
    ("Basket & NBA", [r"\bnba\b", r"\bwnba\b", r"\bbasket\b", r"\bbasketboll\b", r"\bb[áa]squet\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bbasketbal\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\beurocup\b", r"\beuroliga\b", r"\bnbb\b", r"\bfiba\b", r"\blega basket\b", r"\blba\b", r"\bserie a unipol\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bacb\b", r"\baba liga\b", r"баскетбол", r"кошарка", r"нба", r"евролига", r"μπάσκετ|καλαθοσφαίριση"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"\bunited cup\b", r"тенис", r"теннис", r"τένις|αντισφαίριση"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|eishockey|hokej|jégkorong|nhl|chl)\b|хоккей|нхл"]),
    ("Pallamano", [r"\b(?:pallamano|handball|handbal|hendboll|rukomet|kézilabda|házená|andebol|balonmano|hentbol|ehf\s*euro|k[é]zilabd[aá])\b|гандбол|рукомет|χάντμπολ|χειροσφαίριση"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby|viadana|valorugby|rovigo|petrarca|colorno|mogliano|fiamme\s+oro)\b|ράγκμπι|регби"]),
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|úszás|natação|tuffi|diving|κολύμβηση)\b|плавание"]),
    ("Atletica", [r"\b(?:atletica|athletics|atlétika|atletism|leichtathletik|diamond league|στίβος)\b|легкая\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|ciclocross|giro d'italia|tour de france|vuelta|ποδηλασία)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga tour|ryder cup)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette)\b|снукер|дартс"]),
    ("Badminton", [r"\bbadminton\b|бадминтон"]), ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten)\b|фехтование"]), ("Triathlon", [r"\btriathlon\b"]), ("Vela", [r"\b(?:vela|sailing)\b"]), ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b", r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b", r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b", r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\bvalencia\s+(?:cf|vs?\.?|[-–—x×])", r"(?:vs?\.?|[-–—x×])\s+valencia\b", r"\bfc\s+valencia\b",
        r"\b(?:celta|villarr?eal|sevilla|sevilha|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|benfica|porto|celtic|rangers|galatasaray|fenerbahce|besiktas|olympiacos|paok|panathinaikos|anderlecht|club\s+brugge|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
    ]),
]

WINTER_VENUES = [
    ("Snow Ruyi", "Snow Ruyi (Cina)"), ("Zhangjiakou", "Snow Ruyi (Cina)"), ("Chongli", "Snow Ruyi (Cina)"),
    ("Bergisel
6m4.4s
Model 11:59

Thought
Hai perfettamente ragione, scusami: è stato un mio errore provare a mandare tutto insieme finendo per troncare a metà. Torniamo al nostro metodo pulito: **un file (o una parte) alla volta**, completo e verificato fino all'ultima riga, e mi dai tu il via per il successivo.

Partiamo da **`dati_tv.py` — Parte 1 di 2** (da `import re` fino alla fine di `REGOLE_SPORT`):

```python
import re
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
BR_TZ = ZoneInfo("America/Sao_Paulo")
AR_TZ = ZoneInfo("America/Argentina/Buenos_Aires")
MX_TZ = ZoneInfo("America/Mexico_City")
BAKU_TZ = ZoneInfo("Asia/Baku")
BUCHAREST_TZ = ZoneInfo("Europe/Bucharest")
LISBON_TZ = ZoneInfo("Europe/Lisbon")
TIRANE_TZ = ZoneInfo("Europe/Tirane")
ATHENS_TZ = ZoneInfo("Europe/Athens")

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


def http_get(url, headers=None, timeout=20, impersonate=True):
    hdrs = headers or HEADERS
    if impersonate and cffi_requests is not None:
        try:
            r = cffi_requests.get(url, headers=hdrs, timeout=timeout, impersonate="chrome")
            if r.status_code == 200:
                return r
        except Exception:
            pass
    return requests.get(url, headers=hdrs, timeout=timeout)


def _ch(link, alias=None, ids=None, sport_only=False, tipo="free", override=None):
    d = {"link": link, "tipo": tipo}
    if alias: d["alias"] = alias
    if ids: d["ids"] = ids
    if sport_only: d["sport_only"] = True
    if override: d["paese_override"] = override
    return d


PAESI_TV = {
    "Italia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
        "canali": {
            "Rai 1": _ch("https://www.raiplay.it/dirette/rai1", ["rai 1", "rai1", "rai 1 hd"]),
            "Rai 2": _ch("https://www.raiplay.it/dirette/rai2", ["rai 2", "rai2", "rai 2 hd"]),
            "Rai 3": _ch("https://www.raiplay.it/dirette/rai3", ["rai 3", "rai3", "rai 3 hd"]),
            "Rai Sport": _ch("https://www.raiplay.it/dirette/raisport", ["rai sport", "raisport", "rai sport hd"], sport_only=True),
            "Canale 5": _ch("https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", ["canale 5", "canale5", "canale 5 hd"]),
            "Italia 1": _ch("https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", ["italia 1", "italia1", "italia 1 hd"]),
            "20 Mediaset": _ch("https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", ["20 mediaset", "20mediaset", "20", "venti", "20 hd"]),
            "TV8": _ch("https://tv8.it/streaming", ["tv8", "tv 8", "tv8 hd"]),
            "Cielo": _ch("https://www.cielotv.it/streaming.html", ["cielo", "cielo hd"]),
            "Nove": _ch("https://www.nove.tv/", ["nove", "nove hd"]),
            "DMAX": _ch("https://dmax.it/", ["dmax", "dmax hd"]),
            "San Marino RTV": _ch("https://www.sanmarinortv.sm/programmi/web-tv", ["san marino rtv", "smrtv", "san marino rtv sport"], override="San Marino"),
            "SuperTennis": _ch("https://www.supertennis.tv/", ["supertennis", "super tennis", "supertennis hd"], sport_only=True),
            "Sportitalia": _ch("https://www.sportitalia.it/", ["sportitalia", "sport italia", "sportitalia hd"], sport_only=True),
            "SoloCalcio": _ch("https://www.sportitalia.it/", ["solocalcio", "solo calcio", "sportitalia solocalcio"], sport_only=True),
            "Como TV": _ch("https://tv.comofootball.com/", ["como tv", "comotv"], sport_only=True),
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
            **{f"Sky Sport {i}": _ch("https://sport.sky.it/", [f"sky sport {i}", f"sky sport {i} hd"], [f"sky.sport..{i}.it", f"sky.sport.{i}.it"], True, "pay") for i in range(251, 257)},
            "Eurosport 1 IT": _ch("https://www.discoveryplus.com/it/sport", ["eurosport 1", "eurosport 1 hd", "eurosport 1 italia"], ["eurosport.italia.it", "eurosport.1.it"], True, "pay"),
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
            "Eurosport 1 DE": _ch("https://www.eurosport.de/", ["eurosport 1", "eurosport 1 hd", "eurosport1"], sport_only=True),
            "Eurosport 2 DE": _ch("https://www.eurosport.de/", ["eurosport 2", "eurosport 2 hd", "eurosport2"], sport_only=True, tipo="pay"),
            "DAZN 1 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 1", "dazn 1 hd", "dazn 1 bar", "dazn 1 bar hd", "dazn1", "dazn"], ["dazn.1.de", "dazn.1.hd.de", "dazn.de"], True, "pay"),
            "DAZN 2 DE": _ch("https://www.dazn.com/de-DE/home", ["dazn 2", "dazn 2 hd", "dazn 2 bar", "dazn 2 bar hd", "dazn2"], ["dazn.2.de", "dazn.2.hd.de"], True, "pay"),
            "Sportdigital": _ch("https://www.sportdigital.de/", ["sportdigital", "sportdigital fussball", "sportdigital1+", "sportdigital1+ hd"], sport_only=True, tipo="pay"),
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
            "M6": _ch("https://www.m6.fr/", ["m6", "m6 hd"], ["m6.fr"]),
            "W9": _ch("https://www.m6.fr/w9", ["w9", "w9 hd"], ["w9.fr"]),
            "L'Équipe": _ch("https://www.lequipe.fr/tv/", ["l'équipe", "l'equipe", "la chaîne l'équipe", "la chaine l'equipe", "lequipe"], ["lequipe.fr", "l'equipe.fr", "la.chaine.l'équipe.fr"], True),
            "Canal+": _ch("https://www.canalplus.com/", ["canal+", "canal+ hd", "canal plus"], ["canal+.fr", "canal.plus.fr"], False, "pay"),
            "Canal+ Sport": _ch("https://www.canalplus.com/sport/", ["canal+ sport", "canal+ sport hd"], ["canal+.sport.fr", "canal+sport.fr", "canal.sport.fr"], True, "pay"),
            "Canal+ Foot": _ch("https://www.canalplus.com/sport/", ["canal+ foot", "canal+ foot hd"], ["canal+.foot.fr", "canal+foot.fr", "canal.foot.fr"], True, "pay"),
            "Canal+ Sport 360": _ch("https://www.canalplus.com/sport/", ["canal+ sport 360", "canal+ sport360"], ["canal+.sport.360.fr", "canal+sport360.fr"], True, "pay"),
            **{f"Canal+ Live {i}": _ch("https://www.canalplus.com/sport/", [f"canal+ live {i}", f"canal+live {i}"], [f"canal+live.{i}.fr"], True, "pay") for i in range(1, 11)},
            **{f"beIN SPORTS {i} FR": _ch("https://www.beinsports.com/fr-fr", [f"bein sports {i}", f"bein sports {i} hd", f"bein sport {i}"], [f"bein.sports.{i}.fr"], True, "pay") for i in range(1, 4)},
            **{f"beIN SPORTS MAX {i}": _ch("https://www.beinsports.com/fr-fr", [f"bein sports max {i}", f"bein max {i}", f"bein sports max {i} hd"], [f"bein.sports.max.{i}.fr"], True, "pay") for i in range(4, 11)},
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
            "Ayozat TV": _ch("https://www.ayozat.com/", ["ayozat tv", "ayozat"], sport_only=True),
            "Sky Sports Main Event": _ch("https://www.skysports.com/", ["sky sports main event", "sky sports main event hd", "sky sports me", "skysp main ev", "sky sp main ev"], ["sky.sports.main.event.uk", "sky.sports.main.event.hd.uk", "skyspmainevhd.uk", "skyspmainev.uk"], True, "pay"),
            "Sky Sports Premier League": _ch("https://www.skysports.com/", ["sky sports premier league", "sky sports premier league hd", "sky sports pl", "skysp pl", "sky sp pl"], ["sky.sports.premier.league.uk", "skysp.pl.hd.uk", "skysp.pl.uk"], True, "pay"),
            "Sky Sports Football": _ch("https://www.skysports.com/", ["sky sports football", "sky sports football hd", "skysp fball", "skysp football", "sky sp football"], ["sky.sports.football.uk", "sky.sports.football.hd.uk", "skysp.fball.hd.uk", "skysp.fball.uk"], True, "pay"),
            "Sky Sports F1": _ch("https://www.skysports.com/", ["sky sports f1", "sky sports f1 hd", "skysp f1", "sky sp f1", "skysports f1"], ["sky.sports.f1.uk", "sky.sports.f1.hd.uk", "skysp.f1.hd.uk", "skysp.f1.uk"], True, "pay"),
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
            "Teledeporte": _ch("https://www.rtve.es/play/videos/directo/teledeporte/", ["teledeporte", "teledeporte hd", "tdp", "tdp play"], ["teledeporte.es"], True),
            "RTVE Play": _ch("https://www.rtve.es/play/videos/directos/", ["rtve play"], ["rtve.play.es"], True),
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
        "canali": {
            "Yahoo Sports Network": _ch("https://www.yahoosports.tv/", ["yahoo! sports network", "yahoo sports network", "yahoo sports"], ["yahoo!.sports.network.us2", "yahoo.sports.network.us2", "yahoo!.sports.network.plex"], True),
            "CBS Sports Golazo": _ch("https://www.cbssports.com/watch/cbs-sports-golazo-network/", ["cbs sports golazo network", "cbs sports golazo", "golazo network"], ["cbs.sports.golazo.network.us2", "cbs.sports.golazo.network.plex"], True),
            "beIN SPORTS XTRA": _ch("https://www.beinsports.com/en-us/bein-sports-xtra", ["bein sports xtra", "bein sports xtra hd", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], ["bein.sports.xtra.us2", "bein.sports.xtra.plex"], True),
            "FIFA+": _ch("https://www.plus.fifa.com/", ["fifa+", "fifa plus"], ["fifa+.us2", "fifa+.plex"], True),
            "Telemundo Deportes Ahora": _ch("https://www.youtube.com/@deportes", ["telemundo deportes ahora"], ["telemundo.deportes.ahora.us2"], True),
            "Fubo Sports Network": _ch("https://www.fubosportsnetwork.com/", ["fubo sports network", "fubo sports"], ["fubo.sports.network.us2", "fubo.sports.network.plex"], True),
            "Tennis Channel 2": _ch("https://www.tennischannel.com/", ["tennis channel 2", "the tennis channel 2", "t2"], ["tennis.channel.2.us2", "t2.us2"], True),
            "Roku Sports Channel": _ch("https://therokuchannel.roku.com/", ["roku sports channel", "the roku sports channel"], ["roku.sports.channel.us2"], True),
            "Univision": _ch("https://www.univision.com/", ["univision", "univision east", "univision hd"], ["univision.east.us2", "univision.us2"]),
            "The CW": _ch("https://www.cwtv.com/", ["the cw", "cw", "cw network"], ["cw.us2", "the.cw.us2"]),
            "TUDN": _ch("https://www.tudn.com/", ["tudn", "tudn hd", "tudn usa", "univision deportes"], ["tudn.us2", "tudn.hd.us2", "tudn.east.us2"], True, "pay"),
            "ESPN": _ch("https://www.espn.com/watch/", ["espn", "espn hd", "espn east"], ["espn.us2", "espn.hd.us2", "espn.east.us2"], True, "pay"),
            "ESPN2": _ch("https://www.espn.com/watch/", ["espn2", "espn 2", "espn2 hd", "espn 2 hd", "espn2 east"], ["espn2.us2", "espn.2.us2", "espn2.hd.us2", "espn2.east.us2"], True, "pay"),
            "ESPNews": _ch("https://www.espn.com/watch/", ["espnews", "espn news"], ["espnews.us2"], True, "pay"),
            "FS1": _ch("https://www.foxsports.com/", ["fs1", "fox sports 1", "fs1 hd"], ["fs1.us2", "fox.sports.1.us2"], True, "pay"),
            "FS2": _ch("https://www.foxsports.com/", ["fs2", "fox sports 2", "fs2 hd"], ["fs2.us2", "fox.sports.2.us2"], True, "pay"),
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
            "Band": _ch("https://www.band.uol.com.br/ao-vivo", ["band", "band tv", "bandeirantes", "tv bandeirantes", "band sp"]),
            "TV Cultura": _ch("https://cultura.uol.com.br/aovivo/", ["tv cultura", "cultura"]),
            "RedeTV!": _ch("https://www.redetv.uol.com.br/aovivo", ["redetv!", "rede tv!", "redetv"]),
            "TV Brasil": _ch("https://play.ebc.com.br/", ["tv brasil", "tv brasil hd"]),
        },
    },
    "Messico": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MX1.xml.gz",
        "canali": {
            "Azteca 7": _ch("https://www.tvazteca.com/azteca7/envivo", ["azteca 7", "azteca siete", "azteca 7 hd"], ["azteca.7.mx", "xhim-tdt.mx"]),
            "Azteca Deportes": _ch("https://www.tvazteca.com/aztecadeportes", ["azteca deportes"], sport_only=True),
            "Canal 5 MX": _ch("https://www.canal5.mx/", ["canal 5", "canal 5 mx", "xhgc"], ["canal.5.mx"]),
            "Las Estrellas": _ch("https://www.lasestrellas.tv/", ["las estrellas", "canal de las estrellas"], ["las.estrellas.mx"]),
            "Canal 9 MX": _ch("https://www.canal9.mx/", ["canal 9", "nu9ve", "nueve"], ["canal.9.mx", "nu9ve.mx"]),
        },
    },
    "Argentina": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AR1.xml.gz",
        "canali": {
            "Telefe": _ch("https://mitelefe.com/vivo/", ["telefe", "telefe hd"], ["telefe.ar", "telefe.hd.ar"]),
            "TV Pública AR": _ch("https://www.tvpublica.com.ar/vivo/", ["tv pública", "tv publica", "tv pública argentina", "canal 7"], ["tv.publica.ar", "tvpublica.ar"]),
            "El Trece": _ch("https://www.eltrecetv.com.ar/vivo/", ["el trece", "eltrece", "canal 13"], ["el.trece.ar", "eltrece.ar"]),
            "América TV AR": _ch("https://www.americatv.com.ar/vivo", ["américa", "america tv", "américa tv"], ["america.ar", "america.tv.ar"]),
        },
    },
    "Uruguay": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UY1.xml.gz", "canali": {
        "Canal 4 UY": _ch("https://www.canal4.com.uy/en-vivo", ["canal 4", "canal 4 montecarlo"]),
        "Canal 10 UY": _ch("https://www.canal10.com.uy/", ["canal 10", "canal 10 hd"]),
        "Teledoce": _ch("https://www.teledoce.com/en-vivo/", ["teledoce", "canal 12", "la tele"]),
        "TV Ciudad": _ch("https://www.tvciudad.uy/envivo/", ["tv ciudad"]),
    }},
    "Cile": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CL1.xml.gz", "canali": {
        "Chilevisión": _ch("https://www.chilevision.cl/senal-online", ["chilevisión", "chilevision", "chv"]),
        "TVN Chile": _ch("https://www.tvn.cl/en-vivo", ["tvn", "tvn chile"]),
        "Canal 13 CL": _ch("https://www.13.cl/en-vivo", ["canal 13", "13", "canal 13 hd"]),
    }},
    "Colombia": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CO1.xml.gz", "canali": {
        "Caracol TV": _ch("https://www.caracoltv.com/senal-vivo", ["caracol", "caracol tv"]),
        "Canal RCN": _ch("https://www.canalrcn.com/senal-en-vivo", ["rcn", "canal rcn"]),
        "Señal Colombia": _ch("https://www.senalcolombia.tv/senal-en-vivo", ["señal colombia", "senal colombia"]),
    }},
    "Perù": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PE1.xml.gz", "canali": {
        "América TV PE": _ch("https://tvgo.americatv.com.pe/", ["américa tv", "america tv", "américa"]),
        "Latina PE": _ch("https://www.latina.pe/tvenvivo", ["latina", "latina televisión"]),
    }},
    "Ecuador": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EC1.xml.gz", "canali": {
        "Ecuavisa": _ch("https://www.ecuavisa.com/envivo", ["ecuavisa"]),
        "Teleamazonas": _ch("https://www.teleamazonas.com/envivo/", ["teleamazonas"]),
        "TC Televisión": _ch("https://www.tctelevision.com/en-vivo/", ["tc televisión", "tc television"]),
    }},
    "Costa Rica": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CR1.xml.gz", "canali": {
        "Teletica 7": _ch("https://www.teletica.com/en-vivo", ["teletica", "canal 7"]),
        "Repretel 6": _ch("https://www.repretel.com/en-vivo/", ["repretel 6", "canal 6"]),
    }},
    "Rep. Dominicana": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DO1.xml.gz", "canali": {
        "Color Visión": _ch("https://colorvision.com.do/en-vivo/", ["color visión", "color vision"]),
        "Telesistema 11": _ch("https://telesistema11.com.do/", ["telesistema", "telesistema 11"]),
    }},
    "Svizzera": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
        "canali": {
            "RSI La 1": _ch("https://www.rsi.ch/play/tv", ["rsi la 1", "rsi la1", "rsi la 1 hd"], ["rsi.la.1.ch"]),
            "RSI La 2": _ch("https://www.rsi.ch/play/tv", ["rsi la 2", "rsi la2", "rsi la 2 hd"], ["rsi.la.2.ch"]),
            "SRF 1": _ch("https://www.srf.ch/play/tv", ["srf 1", "srf1", "srf 1 hd"], ["srf.1.ch"]),
            "SRF zwei": _ch("https://www.srf.ch/play/tv", ["srf zwei", "srf 2", "srf zwei hd"], ["srf.zwei.ch", "srf.2.ch"]),
            "SRF info": _ch("https://www.srf.ch/play/tv", ["srf info", "srf info hd"], ["srf.info.ch"]),
            "RTS 1": _ch("https://www.rts.ch/play/tv", ["rts 1", "rts un", "rts un hd"], ["rts.un.ch", "rts.1.ch"]),
            "RTS 2": _ch("https://www.rts.ch/play/tv", ["rts 2", "rts deux", "rts deux hd"], ["rts.deux.ch", "rts.2.ch"]),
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
            "La Une": _ch("https://auvio.rtbf.be/", ["la une", "la une hd", "rtbf la une"], ["la.une.hd.be", "la.une.be", "laune.be"]),
            "Tipik": _ch("https://auvio.rtbf.be/", ["tipik", "tipik hd", "rtbf tipik", "la deux"], ["tipik.be", "tipik.hd.be"]),
        },
    },
    "Olanda": {"epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NL1.xml.gz", "canali": {
        "NPO 1": _ch("https://npo.nl/start/live/npo-1", ["npo 1", "npo 1 hd"]),
        "NPO 2": _ch("https://npo.nl/start/live/npo-2", ["npo 2", "npo 2 hd"]),
        "NPO 3": _ch("https://npo.nl/start/live/npo-3", ["npo 3", "npo 3 hd"]),
    }},
    "Svezia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SE1.xml.gz", "canali": {
        "SVT 1": _ch("https://www.svtplay.se/kanaler/svt1", ["svt1", "svt 1", "svt1 hd"]),
        "SVT 2": _ch("https://www.svtplay.se/kanaler/svt2", ["svt2", "svt 2", "svt2 hd"]),
        "SVT24": _ch("https://www.svtplay.se/kanaler/svt24", ["svt24", "svt 24"]),
        "TV4 SE": _ch("https://www.tv4play.se/", ["tv4", "tv4 hd", "tv4 se"]),
        "TV6 SE": _ch("https://www.tv6.se/", ["tv6", "tv6 se", "tv6 hd", "tv 6"]),
        "TV3 SE": _ch("https://www.tv3.se/", ["tv3", "tv3 se", "tv3 hd"]),
        "Kanal 5 SE": _ch("https://www.discoveryplus.se/", ["kanal 5", "kanal 5 se", "kanal 5 hd"]),
        "Kanal 9 SE": _ch("https://www.discoveryplus.se/", ["kanal 9", "kanal 9 se", "kanal 9 hd"]),
        "TV12 SE": _ch("https://www.tv4play.se/", ["tv12", "tv12 se", "tv 12"]),
    }},
    "Norvegia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NO1.xml.gz", "canali": {
        "NRK 1": _ch("https://tv.nrk.no/direkte/nrk1", ["nrk1", "nrk 1", "nrk1 hd"]),
        "NRK 2": _ch("https://tv.nrk.no/direkte/nrk2", ["nrk2", "nrk 2", "nrk2 hd"]),
        "NRK 3": _ch("https://tv.nrk.no/direkte/nrk3", ["nrk3", "nrk 3"]),
        "TV 2 Direkte": _ch("https://play.tv2.no/", ["tv 2 direkte", "tv 2", "tv2", "tv 2 hd", "tv2 direkte", "tv 2 norge"]),
        "TVNorge": _ch("https://www.discoveryplus.no/", ["tvnorge", "tvnorge hd", "tv norge"]),
        "TV3 NO": _ch("https://www.tv3.no/", ["tv3", "tv3 norge", "tv3 hd"]),
    }},
    "Danimarca": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DK1.xml.gz", "canali": {
        "DR 1": _ch("https://www.dr.dk/drtv/kanal/dr1", ["dr1", "dr 1", "dr1 hd"]),
        "DR 2": _ch("https://www.dr.dk/drtv/kanal/dr2", ["dr2", "dr 2", "dr2 hd"]),
        "DRTV": _ch("https://www.dr.dk/drtv/", ["drtv", "dr tv"]),
    }},
    "Finlandia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FI1.xml.gz", "canali": {
        "Yle TV1": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv1", ["yle tv1", "tv1", "yle tv1 hd"]),
        "Yle TV2": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv2", ["yle tv2", "tv2", "yle tv2 hd"]),
        "Yle Teema & Fem": _ch("https://areena.yle.fi/tv/ohjelmat/yle-teema-fem", ["yle teema & fem", "yle teema/fem", "yle teema", "yle fem", "teema & fem"]),
        "MTV3 FI": _ch("https://www.mtv.fi/", ["mtv3", "mtv 3"]),
        "MTV Sub": _ch("https://www.mtv.fi/", ["mtv sub", "sub", "mtv sub hd"]),
        "Nelonen": _ch("https://www.ruutu.fi/", ["nelonen"]),
        "TV5 FI": _ch("https://www.discoveryplus.fi/", ["tv5", "tv5 fi", "tv5 hd"]),
        "Kutonen": _ch("https://www.discoveryplus.fi/", ["kutonen", "kutonen hd"]),
    }},
    "Irlanda": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IE1.xml.gz", "canali": {
        "RTÉ One": _ch("https://www.rte.ie/player/onnow/66546216067", ["rté one", "rte one", "rte 1", "rté1"]),
        "RTÉ2": _ch("https://www.rte.ie/player/onnow/66546216068", ["rté2", "rte2", "rte 2", "rté 2"]),
        "TG4": _ch("https://www.tg4.ie/en/player/watch-live/", ["tg4", "tg4 hd"]),
        "Virgin Media One": _ch("https://play.virginmediatelevision.ie/live", ["virgin media one", "tv3"]),
        "Virgin Media Two": _ch("https://play.virginmediatelevision.ie/live", ["virgin media two", "3e"]),
    }},
    "Australia": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AU1.xml.gz", "canali": {
        "SBS": _ch("https://www.sbs.com.au/ondemand/live", ["sbs", "sbs hd", "sbs one"]),
        "Channel 7": _ch("https://7plus.com.au/live-tv", ["channel 7", "7", "7hd", "seven"]),
        "7mate": _ch("https://7plus.com.au/live-tv", ["7mate", "7mate hd", "7mate sydney", "7mate melbourne", "7mate brisbane", "7mate adelaide", "7mate perth", "7mate hobart"]),
        "7two": _ch("https://7plus.com.au/live-tv", ["7two", "7two hd"]),
        "Channel 9": _ch("https://www.9now.com.au/live-tv", ["channel 9", "9", "9hd", "nine"]),
        "9Gem": _ch("https://www.9now.com.au/live-tv", ["9gem", "9gem hd", "gem"]),
        "Network 10": _ch("https://10play.com.au/live", ["10", "network 10", "ten", "10 hd"]),
    }},
    "Nuova Zelanda": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_NZ1.xml.gz", "canali": {
        "TVNZ 1": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 1", "tv1"]),
        "TVNZ 2": _ch("https://www.tvnz.co.nz/livetv", ["tvnz 2", "tv2"]),
        "TVNZ Duke": _ch("https://www.tvnz.co.nz/livetv", ["duke", "tvnz duke"]),
    }},
    "Canada": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CA2.xml.gz", "canali": {
        "CBC": _ch("https://gem.cbc.ca/live", ["cbc", "cbc tv", "cbc toronto", "cbct"]),
        "ICI Télé": _ch("https://ici.tou.tv/", ["ici télé", "ici radio-canada télé", "radio-canada"]),
    }},
    "Giappone": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_JP1.xml.gz", "canali": {
        "NHK G": _ch("https://tver.jp/live", ["nhk g", "nhk総合"]),
        "Nippon TV": _ch("https://tver.jp/live", ["ntv", "nippon tv", "日テレ"]),
        "TV Asahi": _ch("https://tver.jp/live", ["tv asahi", "テレビ朝日"]),
        "TBS JP": _ch("https://tver.jp/live", ["tbs", "tbsテレビ"]),
        "Fuji TV": _ch("https://tver.jp/live", ["fuji tv", "フジテレビ"]),
    }},
    "Romania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RO1.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_RO2.xml.gz",
        "canali": {
            "TVR 1": _ch("https://www.tvrplus.ro/", ["tvr 1", "tvr1", "tvr 1 hd"], ["tvr.1.hd.ro", "tvr.1.ro"]),
            "TVR 2": _ch("https://www.tvrplus.ro/", ["tvr 2", "tvr2", "tvr 2 hd"], ["tvr.2.hd.ro", "tvr.2.ro"]),
            "TVR Sport": _ch("https://www.tvrplus.ro/", ["tvr sport", "tvr sport hd"], ["tvr.sport.hd.ro", "tvr.sport.ro"], True),
            "Pro TV": _ch("https://voyo.ro/", ["pro tv", "protv", "pro tv hd"], ["pro.tv.hd.ro", "pro.tv.ro"]),
            **{f"Digi Sport {i}": _ch(f"https://www.digisport.ro/live/digisport-{i}", [f"digi sport {i}", f"digi sport {i} hd", f"digisport {i}", f"digisport{i}"], [f"digi.sport.{i}.hd.ro", f"digi.sport.{i}.ro", f"digisport.{i}.ro"], True, "pay") for i in range(1, 5)},
            **{f"Prima Sport {i}": _ch("https://www.primaplay.ro/", [f"prima sport {i}", f"prima sport {i} hd"], [f"prima.sport.{i}.hd.ro", f"prima.sport.{i}.ro"], True, "pay") for i in range(1, 6)},
            "TV5MONDE Europe": _ch("https://www.tv5monde.com/", ["tv5monde europe", "tv5 monde europe", "tv5monde"], ["tv5.monde.europe.ro", "tv5monde.europe.ro"], override="Europa"),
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
            "A Bola TV": _ch("https://www.abola.pt/", ["a bola tv", "a bola tv hd"], ["a.bola.tv.pt", "a.bola.tv.hd.pt"], True),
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
            "ERT 2": _ch("https://www.ertflix.gr/", ["ert 2", "ert2", "ερτ 2", "ερτ2", "ερτ 2 σπορ", "ert 2 spor", "επτ 2", "ετ2"], ["ert.2.gr", "ert2.gr", "ert.2.hd.gr"]),
            "ERT 3": _ch("https://www.ertflix.gr/", ["ert 3", "ert3", "ερτ 3", "ερτ3"], ["ert.3.gr", "ert3.gr", "ert.3.hd.gr"]),
            "ERT Sports 1": _ch("https://www.ertflix.gr/", ["ert sports", "ert sports 1", "ερτ sports", "ερτ sports 1", "ερτ σπορ"], ["ert.sports.1.live.gr", "ert.sports.1.gr", "ert.sports.gr"], True),
            "Action 24": _ch("https://www.action24.gr/", ["action 24", "action24"], ["action.24.gr", "action24.gr"]),
            "OPEN": _ch("https://www.tvopen.gr/live", ["open", "open beyond", "open tv"], ["open.gr", "open.beyond.gr"]),
            "MEGA": _ch("https://www.megatv.com/live/", ["mega", "mega channel", "mega tv"], ["mega.gr"]),
            "ALPHA": _ch("https://www.alphatv.gr/live/", ["alpha", "alpha tv"], ["alpha.gr"]),
            "STAR": _ch("https://www.star.gr/tv/live-stream", ["star", "star channel"], ["star.gr"]),
            "SKAI": _ch("https://www.skaitv.gr/live", ["skai", "σκαι"], ["skai.gr"]),
            "ANT1": _ch("https://www.antenna.gr/live", ["ant1", "ant1 hd", "αντ1"], ["ant1.gr", "ant1.hd.gr"]),
            "RIK 2": _ch("https://tv.rik.cy/live-tv/rik-2/", ["rik 2", "rik2", "ρικ 2", "ρικ2"], ["rik.2.gr"], override="Cipro"),
        },
    },
    "Cipro": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CY1.xml.gz", "canali": {
        "RIK 1": _ch("https://tv.rik.cy/live-tv/rik-1/", ["rik 1", "rik1", "ρικ 1", "ρικ1"]),
        "RIK 2": _ch("https://tv.rik.cy/live-tv/rik-2/", ["rik 2", "rik2", "ρικ 2", "ρικ2"]),
        "Omega CY": _ch("https://www.omegatv.com.cy/", ["omega", "omega tv"]),
        "Sigma CY": _ch("https://www.sigmalive.com/live", ["sigma", "σιγμα"]),
        "ANT1 CY": _ch("https://www.ant1live.com/", ["ant1", "ant1 cyprus"]),
        "Alpha CY": _ch("https://www.alphacyprus.com.cy/live", ["alpha", "alpha cyprus"]),
    }},
    "Bulgaria": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BG1.xml.gz", "canali": {
        "BNT 1": _ch("https://tv.bnt.bg/bnt1", ["bnt 1", "бнт 1", "bnt1"]),
        "BNT 2": _ch("https://tv.bnt.bg/bnt2", ["bnt 2", "бнт 2", "bnt2"]),
        "BNT 3": _ch("https://tv.bnt.bg/bnt3", ["bnt 3", "бнт 3", "bnt3"], sport_only=True),
        "bTV BG": _ch("https://btvplus.bg/live/", ["btv", "бтв"]),
        "NOVA BG": _ch("https://nova.bg/live", ["nova", "nova tv"]),
    }},
    "Malta": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MT1.xml.gz", "canali": {
        "TVM": _ch("https://tvmi.mt/live/1", ["tvm", "tvm hd"]),
        "TVMsport+": _ch("https://tvmi.mt/live/2", ["tvmsport+", "tvm sport+", "tvmsport"], sport_only=True),
    }},
    "Turchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "canali": {
            "TRT Spor": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", ["trt spor", "trt spor hd"], ["trt.spor.hd.tr", "trt.spor.tr", "trtspor.tr"], True),
            "TRT Spor Yıldız": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr", "trtsporyildiz.tr"], True),
            "S Sport": _ch("https://www.ssportplus.com/", ["s sport", "s sport hd", "s sport 1", "s sport1"], ["s.sport.tr", "s.sport.hd.tr", "s.sport.1.tr"], True, "pay"),
            "S Sport 2": _ch("https://www.ssportplus.com/", ["s sport 2", "s sport 2 hd", "s sport2"], ["s.sport.2.tr", "s.sport.2.hd.tr"], True, "pay"),
        },
    },
    "Rep. Ceca": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
        "canali": {
            "ČT sport": _ch("https://sport.ceskatelevize.cz/", ["čt sport", "ct sport", "čt sport hd", "ct sport hd", "čt sport plus", "ct sport plus", "ct4 sport"], ["ct.sport.cz", "ctsport.cz", "ct.sport.hd.cz"], True),
            "ČT2": _ch("https://www.ceskatelevize.cz/ivysilani/", ["čt2", "ct2", "čt 2", "ct 2", "čt2 hd"], ["ct2.cz", "ct.2.cz"]),
            **{f"Sport {i} CZ": _ch("https://www.sport1tv.cz/", [f"sport {i}", f"sport{i}", f"sport {i} hd", f"sport{i} hd", f"sport {i} cz"], [f"sport{i}.cz", f"sport.{i}.cz", f"sport{i}.hd.cz"], True, "pay") for i in (1, 2)},
        },
    },
    "Slovacchia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SK1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/slovakia.xml.gz",
        "canali": {
            "STVR :Šport": _ch("https://www.stvr.sk/televizia/sport", [":šport", "šport", "stvr :šport", "stvr šport", "rtvs šport", "rtvs sport", ":sport"], [":šport.hd.sk", ":šport.sk", "rtvs.sport.sk"], True),
            "Jednotka": _ch("https://www.stvr.sk/televizia/live-1", ["jednotka", "jednotka hd", "stvr jednotka"], ["jednotka.hd.sk", "jednotka.sk"]),
            "Dvojka": _ch("https://www.stvr.sk/televizia/live-2", ["dvojka", "dvojka hd", "stvr dvojka"], ["dvojka.hd.sk", "dvojka.sk"]),
            "Markíza": _ch("https://voyo.markiza.sk/", ["markíza", "tv markíza", "markiza", "markíza hd"], ["markíza.hd.sk", "markiza.sk"]),
            "Dajto": _ch("https://voyo.markiza.sk/", ["dajto", "tv dajto", "dajto hd"], ["dajto.hd.sk", "dajto.sk"]),
        },
    },
    "Lussemburgo": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LU1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/luxembourg.xml.gz",
        "canali": {
            "RTL Télé Lëtzebuerg": _ch("https://www.rtl.lu/tele", ["rtl télé lëtzebuerg", "rtl tele letzebuerg", "rtl letzebuerg", "rtl télé", "rtl tele"]),
            "RTL Zwee": _ch("https://www.rtl.lu/tele", ["rtl zwee", "rtl 2 letzebuerg", "rtl zwee hd"]),
        },
    },
    "Lituania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LT1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/lithuania.xml.gz",
        "canali": {
            "LRT Televizija": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", ["lrt televizija", "lrt", "lrt tv", "lrt hd"]),
            "LRT Plius": _ch("https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", ["lrt plius", "lrt kultūra", "lrt kultura"]),
        },
    },
    "Lettonia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_LV1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/latvia.xml.gz",
        "canali": {
            "LTV1": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv1", ["ltv1", "ltv 1", "ltv1 hd"]),
            "LTV7": _ch("https://ltv.lsm.lv/lv/tiesraide/ltv7", ["ltv7", "ltv 7", "ltv7 hd"]),
        },
    },
    "Ucraina": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UA1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/ukraine.xml.gz",
        "canali": {
            "Suspilne Sport": _ch("https://suspilne.media/sport/", ["suspilne sport", "суспільне спорт", "pershyi sport"], sport_only=True),
            "Pershyi": _ch("https://suspilne.media/", ["pershyi", "перший", "suspilne pershyi", "ua: перший"]),
            "MEGOGO Sport": _ch("https://megogo.net/", ["megogo sport", "мегого спорт"], sport_only=True),
        },
    },
    "Slovenia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/slovenia.xml.gz", "canali": {
        "TV Slovenija 1": _ch("https://www.rtvslo.si/tv/vzivo/tvs1", ["tv slovenija 1", "slo 1", "tv slo 1", "slovenija 1"]),
        "TV Slovenija 2": _ch("https://www.rtvslo.si/tv/vzivo/tvs2", ["tv slovenija 2", "slo 2", "tv slo 2", "slovenija 2"]),
        "Kanal A": _ch("https://www.24ur.com/", ["kanal a", "kanal a slovenija", "kanal a hd"]),
    }},
    "Estonia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/estonia.xml.gz", "canali": {
        "ETV": _ch("https://etv.err.ee/", ["etv", "etv hd"]),
        "ETV2": _ch("https://etv2.err.ee/", ["etv2", "etv 2", "etv2 hd"]),
    }},
    "Islanda": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/iceland.xml.gz", "canali": {
        "RÚV": _ch("https://www.ruv.is/sjonvarp", ["rúv", "ruv", "ruv 1"]),
        "RÚV 2": _ch("https://www.ruv.is/sjonvarp", ["rúv 2", "ruv 2"]),
    }},
    "Georgia": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/georgia.xml.gz", "canali": {
        "1TV Sport": _ch("https://1tv.ge/", ["1tv sport", "pirveli arkhi sport", "1 არხი სპორტი"], sport_only=True),
        "1TV Georgia": _ch("https://1tv.ge/", ["1tv", "1tv georgia", "პირველი არხი"]),
    }},
    "Macedonia del Nord": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/macedonia.xml.gz", "canali": {
        "MRT 1": _ch("https://play.mrt.com.mk/", ["mrt 1", "mtv 1", "мрт 1"]),
        "MRT 3": _ch("https://play.mrt.com.mk/", ["mrt 3", "mtv 3", "мрт 3"], sport_only=True),
    }},
    "Montenegro": {"allow_auto": False, "epg_url": "https://www.open-epg.com/files/montenegro.xml.gz", "canali": {
        "RTCG 1": _ch("https://rtcg.me/", ["rtcg 1", "tvcg 1", "rtcg1"]),
        "RTCG 2": _ch("https://rtcg.me/", ["rtcg 2", "tvcg 2", "rtcg2"]),
    }},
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
        "canali": {
            "RTS 1": _ch("https://rtsplaneta.rs/", ["rts 1", "rts1", "rts 1 hd"], ["rts.1.hd.rs", "rts.1.rs", "rts1.rs"]),
            "RTS 2": _ch("https://rtsplaneta.rs/", ["rts 2", "rts2", "rts 2 hd"], ["rts.2.hd.rs", "rts.2.rs", "rts2.rs"]),
            **{f"Arena Premium {i} RS": _ch("https://www.tvarenasport.com/", [f"arena premium {i}", f"arena premium {i} hd", f"arena sport premium {i}"], [f"arena.premium.{i}.hd.(rs).rs", f"arena.premium.{i}.rs"], True, "pay") for i in range(1, 6)},
            **{f"Arena Sport {i} RS": _ch("https://www.tvarenasport.com/", [f"arena sport {i}", f"arena sport {i} hd"], [f"arena.sport.{i}.hd.(rs).rs", f"arena.sport.{i}.rs"], True, "pay") for i in range(1, 7)},
            "Arena Fight RS": _ch("https://www.tvarenasport.com/", ["arena fight", "arena fight hd"], ["arena.fight.hd.(rs).rs", "arena.fight.rs"], True, "pay"),
        },
    },
    "Croazia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz",
        "canali": {
            "HRT 1": _ch("https://hrti.hrt.hr/", ["hrt 1", "hrt1", "htv 1", "hrt 1 hd"], ["hrt.1.hd.hr", "hrt.1.hr", "hrt1.hr"]),
            "HRT 2": _ch("https://hrti.hrt.hr/", ["hrt 2", "hrt2", "htv 2", "hrt 2 hd"], ["hrt.2.hd.hr", "hrt.2.hr", "hrt2.hr"]),
            "SPTV": _ch("https://www.sptv.hr/", ["sptv", "sportska televizija"], ["sptv.hr", "sportska.televizija.hr"], True),
            **{f"Arena Sport {i} HR": _ch("https://www.tvarenasport.hr/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} hr"], [f"arena.sport.{i}.hd.hr", f"arena.sport.{i}.hr"], True, "pay") for i in range(1, 7)},
            "Arena Fight HR": _ch("https://www.tvarenasport.hr/", ["arena fight", "arena fight hd", "arena fight hr"], ["arena.fight.hd.hr", "arena.fight.hr"], True, "pay"),
        },
    },
    "Bosnia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BA1.xml.gz",
        "canali": {
            "BHT 1": _ch("https://www.bhrt.ba/", ["bht 1", "bht1", "bht 1 hd"], ["bht.1.hd.ba", "bht.1.ba", "bht1.ba"]),
            "FTV": _ch("https://www.federalna.ba/", ["ftv", "federalna tv", "federalna televizija"], ["ftv.ba"]),
            "RTRS": _ch("https://www.rtrs.tv/", ["rtrs", "rtrs tv"], ["rtrs.ba", "rtrs.tv.ba"]),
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
            **{f"Art Sport {i}": _ch("https://artmotion.net/", [f"art sport {i}", f"artsport {i}", f"sport {i} ks"], [f"art.sport.{i}.al", f"artsport.{i}.al", f"art.sport.{i}.ks"], True, "pay") for i in range(1, 7)},
            "RTSH Sport": _ch("https://tvsh.rtsh.al/", ["rtsh sport", "rtsh sport hd"], ["rtsh.sport.al", "rtsh.sport.hd.al"], True),
        },
    },
    "Sudafrica": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ZA1.xml.gz", "canali": {
        "SABC Sport": _ch("https://www.sabcplus.com/", ["sabc sport", "sabc sport hd"], sport_only=True),
        "SABC 1": _ch("https://www.sabcplus.com/", ["sabc 1", "sabc1"]),
        "SABC 2": _ch("https://www.sabcplus.com/", ["sabc 2", "sabc2"]),
        "SABC 3": _ch("https://www.sabcplus.com/", ["sabc 3", "sabc3"]),
        "e.tv": _ch("https://www.etv.co.za/", ["e.tv", "etv"]),
    }},
    "Emirati Arabi": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AE1.xml.gz", "canali": {
        "AD Sports 1": _ch("https://adsports.ae/", ["ad sports 1", "abu dhabi sports 1", "ad sports 1 hd"], sport_only=True),
        "AD Sports 2": _ch("https://adsports.ae/", ["ad sports 2", "abu dhabi sports 2", "ad sports 2 hd"], sport_only=True),
        "Dubai Sports 1": _ch("https://www.awaan.ae/", ["dubai sports 1", "dubai sports", "dubai sports hd"], sport_only=True),
        "Dubai Sports 2": _ch("https://www.awaan.ae/", ["dubai sports 2", "dubai sports 2 hd"], sport_only=True),
        "Dubai Sports 3": _ch("https://www.awaan.ae/", ["dubai sports 3", "dubai sports 3 hd"], sport_only=True),
        "Sharjah Sports": _ch("https://maraya.sba.net.ae/", ["sharjah sports", "sharjah sports hd"], sport_only=True),
    }},
    "Egitto": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_EG1.xml.gz", "canali": {
        "ON Time Sports 1": _ch("https://www.youtube.com/@OnTimeSports", ["on time sports", "on time sports 1", "ontime sports 1"], sport_only=True),
        "ON Time Sports 2": _ch("https://www.youtube.com/@OnTimeSports", ["on time sports 2", "ontime sports 2"], sport_only=True),
    }},
    "India": {"allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IN1.xml.gz", "canali": {
        "DD Sports": _ch("https://prasarbharati.gov.in/", ["dd sports", "dd sports hd"], sport_only=True),
    }},
}

CANALI_BR_INFO = [
    (nome, f"https://www.youtube.com/@{handle}", pats)
    for nome, handle, pats in [
        ("CazéTV (YouTube)", "CazeTV", [r"\bcaz[ée]\s*tv\b", r"\bcaz[ée]\b"]),
        ("GE TV (YouTube)", "getv", [r"\bge\s*tv\b"]),
        ("Canal GOAT (YouTube)", "canalgoatbr", [r"\bcanal\s*goat\b"]),
        ("Xsports (YouTube)", "xsports.brasil", [r"\bx\s*sports\b"]),
        ("SportyNet (YouTube)", "SportyNetBrasil", [r"\bsportynet\b"]),
        ("N Sports (YouTube)", "NSports", [r"\bn\s*sports\b"]),
        ("Romário TV (YouTube)", "RomarioTVoficial", [r"\brom[áa]rio\s*tv\b", r"\btv\s*rom[áa]rio\b"]),
        ("Time Brasil (YouTube)", "TimeBrasil", [r"\btime\s*brasil\b"]),
        ("NBA Brasil (YouTube)", "nbabrasil", [r"\bnba\s*brasil\b"]),
        ("NBB (YouTube)", "NBB", [r"youtube\s*\(nbb\)", r"nbb\s*\(youtube\)", r"youtube\s+do\s+nbb", r"canal\s+do\s+nbb"]),
        ("SBT Sports (YouTube)", "SBTSports", [r"\bsbt\s*sports\b", r"youtube.*\bsbt\b"]),
        ("CNN Esportes (YouTube)", "cnnesportes", [r"\bcnn\s*esportes?\b"]),
        ("Itatiaia Esporte (YouTube)", "itatiaiaesporte", [r"\bitatiaia\s*esportes?\b", r"youtube.*\bitatiaia\b"]),
        ("Desimpedidos (YouTube)", "desimpedidos", [r"\bdesimpedidos\b"]),
        ("TNT Sports (YouTube)", "TNTSportsBR", [r"tnt\s*sports.*youtube", r"youtube.*tnt\s*sports", r"\btnt\s*sports\s*brasil\b"]),
        ("ESPN Brasil (YouTube)", "espnbrasil", [r"espn.*youtube", r"youtube.*espn"]),
        ("Canal GOL Brasil (YouTube)", "canalgolbrasil", [r"canal\s*gol\s*br", r"golbrasil\s*youtube"]),
        ("Jovem Pan Esportes (YouTube)", "jovempanesportes", [r"\bjovem\s*pan\b.*youtube", r"youtube.*\bjovem\s*pan\b", r"\bjovem\s*pan\s*esportes\b"]),
        ("UOL Esporte (YouTube)", "UOLEsporte", [r"\buol\s*esporte\b", r"\buol\b.*youtube", r"youtube.*\buol\b"]),
        ("Esporte na Band (YouTube)", "esportenaband", [r"\besporte\s+na\s+band\b"]),
        ("Vôlei Brasil / CBV (YouTube)", "voleibrasil", [r"v[ôo]lei\s*brasil", r"canal\s*v[ôo]lei"]),
        ("CONCACAF (YouTube)", "concacaf", [r"concacaf.*youtube", r"youtube.*concacaf"]),
    ]
]

CANALI_BR_ESCLUSI_REGEX = r"\b(?:metr[óo]poles|fpef|disney\s*\+|sportv|bandsports|band\s+sports|premiere|onefootball|ppv)\b"

REMOVED_CHANNELS = {
    "Disney+ BR", "SporTV", "SporTV 2", "SporTV 3", "Prime Video BR",
    "ESPN BR", "ESPN 2 BR", "ESPN 3 BR", "ESPN 4 BR", "ESPN Brasil", "BandSports",
    "Premiere", "Premiere 2", "Premiere 3",
    "ESPN+", "ESPN MX", "ESPN 2 MX", "ESPN 3 MX", "ESPN Deportes", "ESPNU", "Peacock", "DAZN UK",
    "TSN", "Sportsnet", "Sportsnet One", "Sportsnet 360", "RDS", "RDS2", "RDS Info",
    "Unbeaten", "On Patrol: Live", "Sports Illustrated TV", "SI TV",
    "FOX", "Fox Deportes", "Fox Cricket", "Fox Soccer Plus", "FOX Sports", "CHSN", "MSG", "MSG 2", "MSG Sportsnet", "Willow", "Willow Sports", "Altitude",
    "Monumental Sports Network", "Gulf Coast Sports and Entertainment Network", "SPACE",
    "NBA League Pass", "CNBC", "NBC", "NBC Sports NOW", "NBC Universo", "Universo", "CBS", "CBS Sports HQ", "CBS Sports Network", "Paramount+ US", "Paramount+ BR", "Telemundo",
    "ABC", "TNT", "UniMás", "truTV", "USA Network", "Fast Sports", "ViX Premium",
    "Tennis+", "PFL MMA", "Team USA TV", "Azteca Deportes Network", "Canela.TV Deportes", "Estrella TV Deportes", "FUEL TV",
    "RYZ Sports Network", "HBCUGO SPORTS", "ACC Digital Network", "Big 12 Studios", "Speed Sport 1", "Racing America", "FloRacing 24/7",
    "Scripps Sports Network", "ONE Championship TV", "NFL Channel", "F1 Channel", "PGA TOUR", "UEFA Champions League", "MLB", "NBA", "NHL",
    "Sportklub PL", "SportsGrid", "Qello Concerts", "M+ Golf", "Canal 11",
    "Eurosport 1 PT", "Eurosport 2 PT", "Eurosport 1 FR", "Eurosport 2 FR", "Eurosport 1 ES", "Eurosport 2 ES", "Eurosport 1 PL", "Eurosport 2 PL",
    "Sport TV+", "Sky Sports+", "JOJ Sport", "JOJ Sport 1", "JOJ Sport 2", "JOJ Šport",
    "RTP Desporto 1", "RTP Desporto 2", "RTP Desporto 3", "RTP Desporto 4", "RTP Desporto 5",
    "BBC R5SX", "Inter TV", "BTV", "BTV1", "Sporting TV", "Porto Canal", "MUTV", "One Soccer", "TV4 Tennis", "NHL Centre Ice",
}
REMOVED_CHANNELS_LOW = {c.lower() for c in REMOVED_CHANNELS}

HARD_BLOCKED_RE = re.compile(
    r"^(?:abc(?:\s+(?:east|west|hd|network|news|\d+))?|tnt(?:\s+(?:east|west|hd|drama))?|unim[áa]s|trutv|usa\s*network|espnu|espn\s*u|"
    r"cbs\s*sports?\s*(?:network|net|hq)|nfl\s*channel|f1\s*channel|pga\s*tour|uefa\s*champions\s*league|mlb(?:\s*channel)?|"
    r"nba(?:\s*fast)?(?:\s*channel)?|nhl(?:\s*channel)?|fox\s*sports?(?:\s*now)?|si\s*tv|tennis\+|pfl(?:\s+mma)?|team\s+usa\s+tv|"
    r"azteca\s+deportes\s+network|canela(?:\.tv)?\s*deportes?|estrella(?:\s*tv)?\s*deportes?|fuel\s*tv|ryz\b.*|hbcugo\b.*|"
    r"acc\s*(?:digital|network)\b.*|big\s*12\b.*|speed\s*sport\b.*|racing\s*america\b.*|floracing\b.*|scripps\s*sports?\b.*|"
    r"one\s+championship\s+tv|vix\s+premium|fast\s*sports?)$|"
    r"\b(?:bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|btv\d*|sporting\s*tv|porto\s*canal|one\s*soccer|"
    r"fox\s*(?:cricket|soccer|deportes)|monumental\s*sports|gulf\s*coast|space\b|game\s*\d+|nhl\s*cent(?:re|er)\s*ice|"
    r"rds\d*|msg\w*|chsn|willow\w*|altitude|nba\s*league\s*pass|espn\s*(?:mx|deportes|\+)|espn\s*brasil(?!\s*\(youtube\))|"
    r"espn\s*u\b|espnu|nbc\w*|cnbc|universo|peacock|joj\s*[sš]port|cosmote|novasports?|nova\s*sport|sportklub|sportsgrid|qello|"
    r"telemundo(?!\s+deportes\s+ahora)|unbeaten|on\s*patrol|sports\s+illustrated|paramount|diema\s*sport|max\s*sport|ring\.bg|"
    r"cytavision|cablenet|primetel|tsn\d*|sportsnet|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|m\+\s*golf|movistar\s+golf)\b",
    re.I,
)

AUTO_EXCLUDE_CHANNEL_RE = (
    r"\b(?:sportklub|sportsgrid|qello|draftkings|m\+\s*golf|movistar\s+golf|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|"
    r"rtp\s*desporto(?!\s*\(youtube\))|sportv|bandsports|band\s*sports|premiere|espn(?:\s*\+|\s*mx|\s*brasil(?!\s*\(youtube\))|\s*deportes|\s*u)?\d*|"
    r"fox\s*(?:deportes|cricket|soccer|league|footy|sports?)|msg\w*|chsn|chicago\s*sports\s*network|gulf\s*coast|monumental|"
    r"willow\w*|altitude|nba\s*league\s*pass|nba\s*lp|nhl\s*cent(?:re|er)\s*ice|mlb\s*extra|game\s*\d+|"
    r"nbc\w*|cnbc|universo|telemundo(?!\s+deportes\s+ahora)|joj\s*[sš]port|cosmote|novasports?|nova\s*sport|"
    r"peacock|tsn\d*|sportsnet|rds\d*|unbeaten|on\s*patrol|sports\s+illustrated|paramount|one\s*soccer|"
    r"bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfc\s*tv|arsenal\s*tv|real\s+madrid\s+tv|chelsea|bar[çc]a\s*tv|man\s*city|inter\s*24|"
    r"diema\s*sport|max\s*sport|ring\.bg|cytavision|cablenet|primetel|tv4\s*(?:tennis|hockey|fotboll|motor)|c\s*more|v\s*sport|viaplay|"
    r"poker|wpt|tna|wwe|impact|billiard|cornhole|fishing|hunting|fubo(?!\s*sports?\s*network)|nascar|pbr|rodeo|golfpass|pickleball|"
    r"news|weather|fox\s+soul|the\s+ultimate\s+fighter|\btuf\b|space\b|ctv\s+two|wcvb|komo|cftk|cjdc|cfpl|mctv|"
    r"concert|music|mtv|vh1|comedy|cartoon|nickelodeon|disney\s+(?:channel|junior|xd)|teleshop|qvc|"
    r"cnn|bbc\s+news|sky\s+news|euronews|france\s*24|al\s*jazeera|bloomberg|cgtn|cctv|adult|xxx)\b"
)

PAY_NETWORK_RE = (
    r"\b(?:sky\s*sp\w*|dazn\d*|espn\w*|eurosport\w*|bein(?!\s*sports?\s*xtra)|tnt\s*sports?|premier\s*sports?|"
    r"arena\s*(?:sport|premium|fight)|supersport\w*|tring\s*sport|art\s*sport|digi\s*sport|prima\s*sport|"
    r"canal\+|movistar|m\+\s*\w+|sport\s*tv|eleven\s*sports?|polsat\s*sport|fox\s*(?:sports?\d*|cricket|soccer|deportes|league|footy)|"
    r"fs[12]|nfl\s*network|nba\s*tv|nhl\s*network|mlb\s*network|tennis\s*channel(?!\s*2)|golf\s*channel|"
    r"nesn|yes\s*network|masn|marquee|bally|fanduel\s*sports|monumental\s*sports|spectrum|optus|stan\s*sport|kayo|foxtel|"
    r"o2\s*tv|oneplay|magenta|s\s*sport|ziggo|viaplay|v\s*sport|tyc\s*sports|directv|dsports|win\s*sports|afizzionados|tudn|"
    r"btv\d*|sporting\s*tv|porto\s*canal|sportdigital|motowizja|fightklub|cosmote|novasports?|nova\s*sport|joj|"
    r"mutv|inter\s*tv|one\s*soccer|rds\d*|tsn\d*|sportsnet|diema\s*sport|max\s*sport|cytavision|cablenet|primetel|ssc\s*sport|osn|space|vix\s+premium)\b"
)

CROSS_BORDER_DOMESTIC_RE = {
    "Germania": r"^(?:rtl(?!\s*(?:t[ée]l[ée]|zwee))|nitro|sat\.?1|prosieben|das\s*erste|zdf|sport1|df1)\b",
    "Inghilterra": r"^(?:bbc\s*(?:one|two|three|four|scotland|alba)|itv\s*[1-4]?|channel\s*[45]|s4c)\b",
    "Francia": r"^(?:tf1|france\s*[2-5]|m6|w9|l'[ée]quipe)\b",
    "Italia": r"^(?:rai\s*(?:1|2|3|sport|play)|canale\s*5|italia\s*1|20\s*mediaset|tv8|cielo|nove|dmax|supertennis|sportitalia)\b",
    "Spagna": r"^(?:la\s*[12]|teledeporte|rtve|cuatro|telecinco|antena\s*3|lasexta|gol\s*play)\b",
    "Portogallo": r"^(?:rtp\s*[1-3]|sic|tvi|cmtv)\b",
}


def is_channel_blocked(ch_name, paese=""):
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", ch_name or "").strip()
    p_low = (paese or "").strip().lower()
    if not clean or p_low == "armenia":
        return True
    low = clean.lower()
    if low in REMOVED_CHANNELS_LOW:
        return True
    if "eurosport" in low and paese not in ("Italia", "Germania"):
        return True
    if low == "tv6" and paese != "Svezia":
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
        r"fubo\s*sports?\s*network|tennis\s*channel\s*2|roku\s*sports?|rugbypass|telemundo\s*deportes\s*ahora|"
        r"svt|nrk|dr\d|drtv|yle|rt[ée]|tg4|npo|sbs|7mate|7two|9gem|tvnz|cbc|chilevisi[óo]n|caracol|rcn|azteca|telefe|tv\s*p[úu]blica|"
        r"ert|ερτ|m4\s*sport|[čc]t\s*sport|:?[šs]port|rtsh|trt\s*spor|teledeporte|rtve|supertennis|sportitalia|pluto|bnt|sabc|"
        r"ad\s*sports|dubai\s*sports|on\s*time\s*sports|dd\s*sports|tvm|la\s*une|tipik|tvr|pro\s*tv|hrt|rts|bht|lrt|ltv|etv|slovenija|kanal\s*a|r[úu]v|suspilne|megogo)\b",
        low,
    )) or ("sports" in (cats_text or "").lower())
    is_pay = bool(re.search(PAY_NETWORK_RE, low))
    if "eurosport" in low and paese not in ("Italia", "Germania"): is_pay = True
    tipo = "pay" if is_pay else "free"
    link_map = (
        (r"\byahoo\b", "https://www.yahoosports.tv/"),
        (r"\bfanduel\s*tv\b", "https://www.fanduel.com/watch"),
        (r"\bgolazo\b", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        (r"\bbein\s+sports\s+xtra\b", "https://www.beinsports.com/en-us/bein-sports-xtra"),
        (r"\bfifa\+", "https://www.plus.fifa.com/"),
        (r"\beurovision\b", "https://eurovisionsport.com/"),
        (r"\bfubo\s*sports?\s*network\b", "https://www.fubosportsnetwork.com/"),
        (r"\btennis\s*channel\s*2\b", "https://www.tennischannel.com/"),
        (r"\broku\s*sports\b", "https://therokuchannel.roku.com/"),
        (r"\brugbypass\b", "https://rugbypass.tv/"),
        (r"\btelemundo\s*deportes\s*ahora\b", "https://www.youtube.com/@deportes"),
        (r"\bpluto\b", "https://pluto.tv/"),
        (r"\bplex\b", "https://watch.plex.tv/live-tv"),
        (r"\broku\b", "https://therokuchannel.roku.com/"),
        (r"\brakuten\b", "https://www.rakuten.tv/"),
        (r"\bsamsung\b", "https://www.samsung.com/us/televisions-home-theater/tvs/tvplus/"),
        (r"\bert(?:\s*[123]|\s*sports?|\s*flix)?\b|\bερτ", "https://www.ertflix.gr/"),
        (r"\bm4\b", "https://mediaklikk.hu/m4-sport/"),
        (r"\b[čc]t\s*sport\b|\b[čc]t2\b", "https://sport.ceskatelevize.cz/"),
        (r":?[šs]port\b|jednotka|dvojka", "https://www.stvr.sk/televizia/sport"),
        (r"\bsvt", "https://www.svtplay.se/"), (r"\btv6\b", "https://www.tv6.se/"),
        (r"\bnrk", "https://tv.nrk.no/"), (r"\btv\s*2\s*direkte\b", "https://play.tv2.no/"),
        (r"\bdr\s*[12]\b|\bdrtv\b", "https://www.dr.dk/drtv"),
        (r"\byle\b", "https://areena.yle.fi/"), (r"\brt[ée]", "https://www.rte.ie/player/"),
        (r"\btg4\b", "https://www.tg4.ie/en/player/watch-live/"), (r"\bnpo\b", "https://npo.nl/start/"),
        (r"\bla\s*une\b|\btipik\b", "https://auvio.rtbf.be/"), (r"\btvr\b", "https://www.tvrplus.ro/"),
        (r"\bhrt\b", "https://hrti.hrt.hr/"), (r"\brts\s*[12]\b", "https://rtsplaneta.rs/"),
        (r"\bbht\b", "https://www.bhrt.ba/"), (r"\blrt\b", "https://www.lrt.lt/mediateka"),
        (r"\bltv\b", "https://ltv.lsm.lv/"), (r"\bslovenija\b", "https://www.rtvslo.si/tv/"),
        (r"\betv", "https://etv.err.ee/"), (r"\br[úu]v\b", "https://www.ruv.is/sjonvarp"),
        (r"\b(?:channel\s*7|7mate|7two|7plus)\b", "https://7plus.com.au/live-tv"),
        (r"\b(?:channel\s*9|9gem|9now)\b", "https://www.9now.com.au/live-tv"),
        (r"\bsbs\b", "https://www.sbs.com.au/ondemand/live"), (r"\btvnz\b", "https://www.tvnz.co.nz/livetv"),
        (r"\bcbc\b", "https://gem.cbc.ca/live"), (r"\bazteca\b", "https://www.tvazteca.com/aztecadeportes"),
        (r"\btelefe\b", "https://mitelefe.com/vivo/"), (r"\btv\s*p[úu]blica\b", "https://www.tvpublica.com.ar/vivo/"),
        (r"\bchilevisi[óo]n\b", "https://www.chilevision.cl/senal-online"), (r"\bcaracol\b", "https://www.caracoltv.com/senal-vivo"),
        (r"\brcn\b", "https://www.canalrcn.com/senal-en-vivo"), (r"\b(?:teledeporte|rtve)\b", "https://www.rtve.es/play/videos/directos/"),
        (r"\bbnt\b", "https://tv.bnt.bg/"), (r"\bsabc\b", "https://www.sabcplus.com/"),
        (r"\b(?:ad\s*sports|abu\s*dhabi\s*sports)\b", "https://adsports.ae/"), (r"\bdubai\s*sports\b", "https://www.awaan.ae/"),
        (r"\btvm\b", "https://tvmi.mt/"),
    )
    link = next((u for pat, u in link_map if re.search(pat, low)), f"https://www.google.com/search?q={quote_plus(nome_canale + ' live streaming')}")
    return is_sport_ch, tipo, link


BANNED_EVENT_RE = re.compile(
    r"\b(?:hyrox|liga\s+betclic|ta[çc]a\s+das\s+favelas|taca\s+das\s+favelas|super\s+league\s+basketball|maratona|marathon|"
    r"nedbank\s+golf\s+challenge|hero\s+world\s+challenge|golf\s+challenge|cricket\s+reload|tnt\s+sports\s+reload|"
    r"the\s+ultimate\s+fighter|wbbl\s*hlts|radiocronaca|pre\s*-\s*game|football\s*-\s*b[üu]hne|agenda\s+setters|unfiltered:|multichampions)\b",
    re.I,
)

PAROLE_DA_ESCLUDERE = [
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal", "meteo", "previsioni", "teleshopping", "quizshow", "reality", "blab",
    "bienvenue chez les", "admiral quiz", "gimnastica de dimineata", "stirile digi sport", "știrile digi sport", "digi gol", "digi show", "digi sport special",
    "fotbal club", "futbol club", "fotbal european", "avancronica", "liga digi sport", "superliga show", "fotbal show", "inside serie a", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the big interview", "the ultimate fighter", "the agenda setters", "agenda setters", "unfiltered:",
    "gündem spor", "gundem spor", "gündem futbol", "gundem futbol", "aktüel futbol", "aktuel futbol", "ilk baskı", "ilk baski", "dünyadan spor",
    "set sayısı", "hedef süper lig", "avrupa'dan futbol", "maç özel", "maç sonu", "rico momento", "nova era", "tragedia heysel", "heysel", "docufilm",
    "welt zu gast", "die tuning profis", "lewis moody", "our future football", "playing for our future", "shriners children", "mini-golf", "minigolf",
    "nedbank golf challenge", "hero world challenge", "golf challenge", "tnt sports reload", "tnt sports cricket reload", "cricket reload",
    "taça das favelas", "taca das favelas", "liga betclic", "super league basketball", "doc. sport", "doc sport", "sport doc",
    "alle spiele, alle punkte", "desporto - rtp antena", "rtp antena 1", "najava programa", "sport bez granica", "arena specijal", "zviždaljka",
    "mi živimo za nogomet", "zona zdravog sporta", "kilencnyilasok", "konkurrenz durch", "die konkurrenz", "further coverage", "coverage from the",
    "sierra canyon", "archbishop stepinac", "spire academy", "hoop hall", "comedyserie", "dauerwerbesendung", "storage wars",
    "azərbaycan kinosu", "bədii film", "cizgi serial", "новости", "o meu clube", "transmissão do programa", "titulares - informação", "wbbl hlts",
    "radiocronaca", "pre-game", "pre - game", "football - bühne", "the big break", "tea break", "multichampions", "multiliga",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|analyse\w*|losowanie|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|"
    r"ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava|punkte|reload|hlts|antevis[ãa]o|informa[çc][ãa]o|magazyn|radiocronaca|wrap)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:film|movie|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|doc\.?\s*sport|sport\s+doc|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|jeunesse|enfants|animation|dessin\s*anim[ée]?|carton[ei]|bambini|ragazzi|kinder|"
    r"comedy|commedia|show|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|magazyn\w*|"
    r"music\s*&\s*radio|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\b(?:diretta|live|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|na\s+żywo|ζωνταν[άα]|прямой\s+эфир|otseülekanne|tiesiogiai|tiešraidē|bein\s+útsending)\b"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|(?:[-–—:|]\s*vt\b|\(\s*vt\s*\)|\bvt\s*[-–—:])|"
    r"\b(?:replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"action\s+from|reload|reluare|înregistrat|rezumat\w*|compacto|resumo|herhaling|samenvatting|tekrar[ıi]?|[öo]zet\w*|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"repr[íi]za|z[áa]znam|sest[řr]ih|zostrih|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|repriza|snimak|pregled\s+kola|rishikim|p[ëe]rs[ëe]ritje|perseritje|p[ëe]rmbledhje|powt[óo]rka|skr[óo]t|"
    r"реприза|снимак|повтор|запись|обзор|итоги|t[əe]krar|icmal|partita\s+storica|partite\s+storiche|match\s+storico|archivio|amarcord|vintage|rewind|throwback|memory\s*-\s*rai|memorial|kordus)\b"
)

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b", r"\bta[çc]a\s+das\s+favelas\b", r"\bliga\s+betclic\b", r"\bsuper\s+league\s+basketball\b",
    r"\bufc\s*(?:[1-9]\d?|1\d\d|2\d\d|3[01]\d)\b", r"\b(?:maratona|marathon|half\s*marathon|mezza\s+maratona)\b",
    r"\b(?:college\s+basket\w*|men'?s\s+college\s+basket\w*|women'?s\s+college\s+basket\w*|ncaa\s+basket\w*|ncaab|ncaaw|march\s+madness|sec/acc|big\s*10|big\s*ten|big\s*12|big\s*east)\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|archbishop\s*stepinac|spire\s*academy|montverde\s*academy|oak\s*hill\s*academy|hoop\s*hall|eybl|ot7)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links|new\s+york\s+golf)\b",
    r"\b(?:a-?league|australia\s+a-?league|sydney\s+fc|melbourne\s+(?:city|victory)|western\s+sydney|adelaide\s+united|brisbane\s+roar|perth\s+glory|central\s+coast\s+mariners|macarthur\s+fc|newcastle\s+jets|wellington\s+phoenix|auckland\s+fc)\b",
    r"\b(?:j-?league|j[123]\s+league|we\s+league|campeonato\s+japon[êe]s|liga\s+japonesa|b\.?\s*league|sanfrecce|vissel\s+kobe|urawa\s+reds|kashima\s+antlers|yokohama\s+f|kawasaki\s+frontale|machida\s+zelvia|gamba\s+osaka|cerezo\s+osaka|nagoya\s+grampus|fc\s+tokyo)\b",
    r"\b(?:afl|aussie\s+rules|australian\s+rules|nrl|rugby\s+league|netball|gaa|gaelic\s+football|hurling|camogie|bandy|floorball|innebandy|salibandy)\b",
    r"\bcurling\b|керлинг|кёрлинг",
    r"\b(?:equitazione|ippica|horse racing|h[íi]pica|equestrian|pferdesport|pferderennen|reitsport|springreiten|dressur|galopp|show jumping|salto ostacoli|lovagl[áa]s|dostihy|hipodrom|at[çc][ıi]l[ıi]q|c[ıi]d[ıi]r|конный\s+спорт|скачки)\b",
    r"\bp[áa]del\b", r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs|șah|sakk|šachy|шахмат\w*|σκάκι)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl|tsurigasaki|s\.one|s\.two)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b|\bsls\s+skate\b|\bskate\b|скейтборд",
    r"\bkings?\s*(?:league|cup)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football|пляжный\s+футбол)\b",
    r"\b(?:tennistavolo|table\s+tennis|t[êe]nis\s+de\s+mesa|ping\s+pong|\bwtt\b)\b|настольный\s+теннис",
    r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala|cbfs|\blnf\b|mini-?fotbal)\b|мини-?футбол",
    r"\b(?:formula\s*2|\bf2\b|fia\s+f2)\b", r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+(?:europeia|do\s+mundo)\s+feminin[ao]\b|\bwomen'?s?\s+(?:europa\s+cup|world\s+cup)\b", r"\bnations\s+championship\b",
    r"\b(?:boxe|boxing|boxeo|boxen|pugilato|bare\s*knuckle|bkfc|matchroom|queensberry|boks|öklözés|πυγμαχία)\b|бокс\w*",
    r"\b(?:karate|judo|taekwondo|wrestling|grappling|muay\s*thai|kickboxing|rws|kok\s*fight|küreş|güreş|güləş|πάλη)\b|борьб\w*|дзюдо|таеквондо|карате",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|copa\s+s[ãa]o\s+paulo|ta[çc]a\s+bh|aspirantes|youth\s*league|juniores|berretti|"
    r"serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|serie\s*a3|lega\s+pro|serie\s*c\d?|serie\s*c\s*now|coppa\s+italia\s+serie\s+c|"
    r"2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|2\.?\s*bl|zweite\s+liga|2\.?\s*fu[ßs]ball-?bundesliga|3\.?\s*liga|dritte\s*liga|"
    r"admiral\s*2\.?\s*liga|2\.?\s*liga|erste\s*liga|regionalliga|oberliga|segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|la\s*liga\s*2|primera\s*federaci[óo]n|"
    r"ligue\s*2|ligue\s*3|ligue\s*b|efl\s*championship|league\s*one|league\s*two|challenge\s*league|challenger\s*pro\s*league|1b\s*pro\s*league|"
    r"eerste\s*divisie|keuken\s*kampioen|liga\s*portugal\s*2|segunda\s*liga|liga\s+2|liga\s+a\s+2-a|tff\s*[123]\.?\s*lig|trendyol\s*1\.?\s*lig|nesine\s*[23]\.?\s*lig|turska\s*2\.?\s*liga|nb\s*ii|фнл|первая\s+лига|"
    r"betclic\s*1\s*liga|1\.?\s*liga\s+polska|fortuna\s*1\s*liga|superliga\s*b|superliga\s*2|liga\s+u|proa|prob|lnb\s*pro\s*b|2\.\s*basketball|"
    r"leb\s*oro|primera\s*feb|segunda\s*feb|g[\s-]*league|del2|swiss\s*league|sv\.?\s*league|daido\s*life|s[ée]rie\s*[cd]|serie\s*[cd]|série\s*b|"
    r"seconda\s*divisione|second\s*division|2a\s*divisione|2nd\s*division|divisi[óo]n\s*de\s*plata|brasileir[ãa]o\s*(?:s[ée]rie\s*)?b|paulist[ãa]o\s*a2|paulista\s*a2)\b"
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
POLAND_BASKET_REGEX = (
    r"\b(?:orlen\s+basket\s+liga|\bplk\b|energa\s+basket|pge\s+start\s+lublin|[śs]l[ąa]sk\s+wroc[łl]aw|slask\s+wroclaw|"
    r"amw\s+arka\s+gdynia|arka\s+gdynia|dziki\s+warszawa|trefl\s+sopot|zastal\s+zielona\s+g[óo]ra|king\s+szczecin|"
    r"stal\s+ostr[óo]w|anwil\s+w[łl]oc[łl]awek|d[ąa]browa\s+g[óo]rnicza|czarni\s+s[łl]upsk|gtk\s+gliwice|sp[óo]jnia\s+stargard|"
    r"legia\s+kosz|toru[ńn]\s+basket|twarde\s+pierniki|mamba)\b"
)
POLAND_VOLLEY_REGEX = (
    r"\b(?:plusliga|tauron\s+liga|ks\s+villa\s+verde|ostr[óo]dzianka|energa\s+manekin|olimpia\s+grudzi[ąa]dz|mks\s+kalisz|"
    r"industria\s+kielce|asseco\s+resovia|zaksa|jastrz[ęe]bski|projekt\s+warszawa|warta\s+zawiercie|skra\s+be[łl]chat[óo]w|"
    r"chemik\s+police|developres|trefl\s+gda[ńn]sk|indykpol|cuprum|[śs]lepsk|bogdanka\s+luk|norwid\s+cz[ęe]stochowa)\b"
)
DANISH_CALCIO_REGEX = (
    r"\b(?:3f\s+superliga|superligaen|nordicbet\s+liga|dbu\s+pokalen|pokalen|viborg|s[øo]nderjyske|randers|silkeborg|"
    r"vejle|lyngby|aab\s+aalborg|aalborg\s+bk|ob\s+odense|esbjerg|horsens|fc\s+fredericia|hobro|kolding)\b"
)
CYPRUS_CALCIO_REGEX = (
    r"\b(?:cyta\s+championship|cyprus\s+first|cypriot\s+cup|anorthosis|aek\s+larnaca|apollon\s+limassol|ael\s+limassol|"
    r"aris\s+limassol|nea\s+salamina|enosis\s+neon|ethnikos\s+achnas|karmiotissa|doxa\s+katokopias|omonia\s+aradippou|akritas)\b"
)
RUSSIA_CALCIO_REGEX = r"\b(?:russian\s+premier|ruska\s+liga|\brpl\b|\bрпл\b|чемпионат\s+россии|кубок\s+россии|zenit|spartak\s+mosc\w*|cska\s+mosc\w*|dinamo\s+mosc\w*|lokomotiv\s+mosc\w*|krasnodar|rubin\s+kazan|baltika|rostov|akhmat|krylia\s+sovetov|orenburg|fakel|sochi|pari\s+nn|торпедо)\b"
AUSTRIA_CALCIO_REGEX = r"\b(?:admiral\s+bundesliga|[öo]sterreichische\s+bundesliga|austrijska\s+liga|[öo]fb[\s-]*cup|rapid\s+wien|austria\s+wien|sturm\s+graz|wolfsberger|hartberg|altach|wsg\s+tirol|bw\s+linz|grazer\s+ak|\bgak\b|\blask\b|salzburg|ried)\b"
SERBIA_CALCIO_REGEX = r"\b(?:mozzart\s+bet\s+super|superliga\s+srbije|prva\s+liga\s+srbije|kup\s+srbije|srpska\s+liga|vojvodina|[čc]ukari[čc]ki|radni[čc]ki|spartak\s+subotica|napredak|mladost\s+lu[čc]ani|tsc\s+ba[čc]ka|novi\s+pazar|zeleznicar|imt\s+belgrade|tekstilac|partizan|stella\s+rossa|crvena\s+zvezda)\b"
ALBANIA_CALCIO_REGEX = r"\b(?:kategoria\s+superiore|abissnet\s+superiore|kategoria\s+e\s+par[ëe]|kupa\s+e\s+shqip[ëe]ris[ëe]|albanska\s+liga|\btirana\b|partizani|dinamo\s+city|vllaznia|egnatia|teuta|la[çc]i|sk[ëe]nderbeu|elbasani|bylis|flamurtari|af\s+elbasani)\b"

SERBIA_BASKET_REGEX = r"\b(?:\bkls\b|ko[šs]arka[šs]ka\s+liga\s+srbije|kup\s+radivoja\s+kora[ćc]a|mega\s+(?:mis|superbet)|fmp\s+beograd|borac\s+[čc]a[čc]ak|spartak\s+subotica|vojvodina|partizan|stella\s+rossa|crvena\s+zvezda)\b"
GREEK_BASKET_REGEX = r"\b(?:stoiximan\s+gbl|greek\s+basket|basket\s+league\s+greece|gr[čc]ka\s+liga|a1\s+ethniki|esake|promitheas|peristeri|kolossos|lavrio|karditsa|maroussi|panionios)\b"
TURKISH_BASKET_REGEX = (
    r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|turska\s+liga|t[üu]rk\s+telekom|tofa[şs]|kar[şs][ıi]yaka|"
    r"dar[üu][şs][şs]afaka|bah[çc]e[şs]ehir|petkim|merkezefendi|bursaspor|manisa|b[üu]y[üu]k[çc]ekmece|yalovaspor|mersin\s+msk|"
    r"band[ıi]rma|banvit|be[şs]ikta[şs]|besiktas|anadolu\s+efes|\befes\b|fenerbah[çc]e|galatasaray|onvo|alia[ğg]a|trabzonspor)\b"
)
BASKET_EURO_CUPS_REGEX = r"\b(?:eurolega|euroleague|evroliga|eurocup|basketball\s+champions\s+league|\bbcl\b|fiba|europei|mondiali|eurobasket|world\s+cup|liga\s+endesa|acb|nba)\b"

BR_STATALE_CALCIO_REGEX = (
    r"\b(?:paulist[ãa]o|campeonato\s+paulista|copa\s+paulista|carioca|campeonato\s+carioca|ta[çc]a\s+guanabara|ta[çc]a\s+rio|"
    r"mineiro|campeonato\s+mineiro|m[óo]dulo\s*ii|ga[úu]cho|gauch[ãa]o|campeonato\s+ga[úu]cho|recopa\s+ga[úu]cha|paranaense|catarinense|baiano|cearense|pernambucano|goiano|"
    r"candang[ãa]o|potiguar|paraibano|alagoano|sergipano|maranhense|piauiense|capixaba|amazonense|paraense|matogrossense|sul-matogrossense|copa\s+fares\s+lopes|copa\s+rio|copa\s+do\s+nordeste|copa\s+verde|estadual|estaduais)\b"
)
BR_VOLLEY_MASC_REGEX = r"\b(?:superliga\s+masculin[ao]|v[ôo]lei\s+masculin[ao]|copa\s+brasil\s+(?:de\s+)?v[ôo]lei\s+masculin|sada\s+cruzeiro|sesi\s+bauru|v[ôo]lei\s+renata|farma\s+conde|minas\s+t[êe]nis\s+clube)\b"
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
PERU_CALCIO_REGEX = r"\b(?:per[uùú]|liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|copa\s+(?:da\s+liga|do\s+peru|bicentenario)|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal|fbc\s+melgar|cienciano|sport\s+huancayo)\b"
ROMANIA_CALCIO_REGEX = (
    r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|"
    r"rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|universitatea\s+cluj|"
    r"fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|metaloglobus|csikszereda|cs[íi]ks\w*|fc\s+arge[șs]|voluntari|corvinul|chindia)\b"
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
HANDBALL_EURO_REGEX = r"\b(?:ehf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|europeu|euro\s*202\d|handball-?em|final\s*4|qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|liga\s+mistr[ůu]|liga\s+prvaka|e[uv]ropska\s+liga|e[uv]ropsko\s+prvenstvo|европ\w*|лига\s+чемпионов|лига\s+европы|danimarca|danemark|dinamarca|spagna|spania|espana|francia|france|franca|norvegia|norway|svezia|sweden|suecia|olanda|germania|germany|ungheria|hungary|hungria|polonia|polónia|slovenia|eslovénia|montenegro|islanda|islândia|turchia|turquia|turquía|ucraina|ucrânia|grecia|grécia|croazia|romania|serbia|austria|svizzera|δανία|ελλάδα|ισπανία|χάντμπολ)\b"
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl|hockey.*champions\s+league|liga\s+mistr[ůu].*hokej|liga\s+prvaka.*hokej)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|magazyn\w*|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|\b(?:fim\s+gala|gala\s+fim|awards?|ceremon\w*|premiazione|playing\s+for\s+our\s+future|doc\.?\s*sport|sport\s+doc|punkte|reload|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|antevis[ãa]o|transmiss[ãa]o\s+do\s+programa|informa[çc][ãa]o|titulares|resumo\s+da\s+temporada|"
    r"pre-?game|post-?game|pre\s*-\s*game|post\s*-\s*game|b[üu]hne|day\s+\d+\s+wrap|the\s+big\s+break|tea\s+break|radiocronaca|agenda\s+setters|unfiltered:|multichampions|multiliga|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|hlts|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|welt\s+zu\s+gast|emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"pregled\s+kola|emisija|najava\s+programa|sport\s+bez\s+granica|arena\s+specijal|zvi[žz]daljka|g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|match\s+of\s+the\s+day|sportscene|программа|журнал|ток-шоу|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto|canal\s+football\s+club|jour\s+de\s+foot|telefoot|t[ée]l[ée]foot|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption|losowanie|studio)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = r"[a-zäöüß]*sportstudio|\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga f|uwcl|wsl|nwsl|d1 arkema|frauenfu[ßs]ball|женщин|γυναικ[ώω]ν)\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*|çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|женщин|γυναικ[ώω]ν)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|ta[çc]a\s+de\s+portugal\s+(?:de\s+)?basquetebol|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|europa\s+league|conference\s+league|nations\s+league|cev|vnl|club\s+world|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|mondiali|world\s+cup|europei|euro\s*202\d|amichevol[ei]|testspiel|friendly)\b"

REGOLE_SPORT = [
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b", r"\bipl\b", r"\btest\s+match\b", r"\btest\s+cricket\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b", r"\bfossa\s+olimpica\b", r"\bskeet\b", r"\btrap\b"]),
    ("Bob & Skeleton", [r"\bbob\b", r"\bbobsleigh\b", r"\bskeleton\b", r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\bmonobob\b", r"\bbob\s+a\s+[24]\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"red\s*zone", r"американский футбол"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"\bformula\s*e\b", r"\be-?prix\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto2\b", r"\bmoto3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Snowboard", [r"\bsnowboard\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"сноуборд"]),
    ("Sci Alpino", [r"\bsci alpino\b", r"\bski alpin\b", r"\bski weltcup\b", r"\bski-weltcup\b", r"\bschi alpin\b", r"\balpesi s[íi]\b", r"\balpsk[ée] ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée] ly[žz]ovanie\b", r"\balpsko skijanje\b", r"\bslalom\b", r"\bdiscesa libera\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\babfahrt\b", r"\bcoppa del mondo di sci\b", r"горн\w*\s+лыж\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|sci di fondo|langlauf|ski de fond|cross-country|salto con gli sci|skispringen|combinata nordica)\b|биатлон|лыжные\s+гонки"]),
    ("Pattinaggio", [r"\b(?:short track|speed skating|figure skating|pattinaggio|skating\s+isu)\b|шорт-трек|коньк\w*"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"водное\s+поло", r"ватерполо", r"πόλο|υδατοσφαίριση"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleyball\b", r"\bv[ôo]lei\b", r"\bv[óo]leibol\b", r"\bvolei\b", r"\bvolejboll\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bcev\b", r"\bsuperlega\b", r"\bsuperliga\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ|πετοσφαίριση"]),
    ("Basket & NBA", [r"\bnba\b", r"\bwnba\b", r"\bbasket\b", r"\bbasketboll\b", r"\bb[áa]squet\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bbasketbal\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\beurocup\b", r"\beuroliga\b", r"\bnbb\b", r"\bfiba\b", r"\blega basket\b", r"\blba\b", r"\bserie a unipol\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bacb\b", r"\baba liga\b", r"баскетбол", r"кошарка", r"нба", r"евролига", r"μπάσκετ|καλαθοσφαίριση"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"\bunited cup\b", r"тенис", r"теннис", r"τένις|αντισφαίριση"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|eishockey|hokej|jégkorong|nhl|chl)\b|хоккей|нхл"]),
    ("Pallamano", [r"\b(?:pallamano|handball|handbal|hendboll|rukomet|kézilabda|házená|andebol|balonmano|hentbol|ehf\s*euro|k[é]zilabd[aá])\b|гандбол|рукомет|χάντμπολ|χειροσφαίριση"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby|viadana|valorugby|rovigo|petrarca|colorno|mogliano|fiamme\s+oro)\b|ράγκμπι|регби"]),
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|úszás|natação|tuffi|diving|κολύμβηση)\b|плавание"]),
    ("Atletica", [r"\b(?:atletica|athletics|atlétika|atletism|leichtathletik|diamond league|στίβος)\b|легкая\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|ciclocross|giro d'italia|tour de france|vuelta|ποδηλασία)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga tour|ryder cup)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette)\b|снукер|дартс"]),
    ("Badminton", [r"\bbadminton\b|бадминтон"]), ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten)\b|фехтование"]), ("Triathlon", [r"\btriathlon\b"]), ("Vela", [r"\b(?:vela|sailing)\b"]), ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b", r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b", r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b", r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\bvalencia\s+(?:cf|vs?\.?|[-–—x×])", r"(?:vs?\.?|[-–—x×])\s+valencia\b", r"\bfc\s+valencia\b",
        r"\b(?:celta|villarr?eal|sevilla|sevilha|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|benfica|porto|sporting|braga|celtic|rangers|galatasaray|fenerbahce|besiktas|olympiacos|paok|panathinaikos|anderlecht|club\s+brugge|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
    ]),
]

WINTER_VENUES = [
    ("Snow Ruyi", "Snow Ruyi (Cina)"), ("Zhangjiakou", "Snow Ruyi (Cina)"), ("Chongli", "Snow Ruyi (Cina)"),
    ("Bergisel", "Innsbruck"), ("Airdrenaline", "Innsbruck"), ("Tirol", "Innsbruck"), ("Tirolo", "Innsbruck"), ("Igls", "Innsbruck"),
    ("Secret Garden", "Secret Garden (Cina)"), ("Mylin", "Mylin (Cina)"), ("Beijing", "Pechino"), ("Peking", "Pechino"), ("Pekinie", "Pechino"),
    ("Östersund", "Östersund"), ("Ostersund", "Östersund"), ("Le Grand-Bornand", "Annecy"), ("Nové Město", "Nové Město"), ("Nove Mesto", "Nové Město"),
    ("Anterselva", "Anterselva"), ("Antholz", "Anterselva"), ("Wisła", "Wisla"), ("Val d'Isère", "Val d'Isère"), ("Val d'Isere", "Val d'Isère"),
    *[(v, v) for v in (
        "Innsbruck", "Killington", "Vermont", "Copper Mountain", "Copper", "Colorado", "Beaver Creek", "Tremblant", "Gurgl", "Sölden", "Levi",
        "Courchevel", "Val Gardena", "Alta Badia", "Madonna di Campiglio", "Bormio", "St. Moritz", "Adelboden", "Wengen",
        "Kitzbühel", "Schladming", "Garmisch", "Cortina d'Ampezzo", "Cortina", "Kronplatz", "Zauchensee", "Tarvisio", "Kranjska Gora",
        "Flachau", "Lienz", "Semmering", "Åre", "Kvitfjell", "Soldeu", "Crans-Montana", "Saalbach", "Sun Valley", "Chur", "Carezza", "Davos",
        "Bad Gastein", "Scuol", "Rogla", "Bansko", "Sierra Nevada", "Laax", "Calgary", "Aspen", "Veysonnaz", "Mont-Sainte-Anne", "Cervinia",
        "Zermatt", "Klosters", "Lillehammer", "Ruka", "Kuusamo", "Kontiolahti", "Pechino", "Sigulda", "Winterberg", "Altenberg", "La Plagne",
        "Hochfilzen", "Annecy", "Pokljuka", "Oslo", "Holmenkollen", "Heerenveen", "Shanghai", "Wisla", "Engelberg", "Willingen", "Klingenthal",
        "Zakopane", "Vikersund", "Planica", "Oberhof", "Ruhpolding", "Lenzerheide",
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
    (r"\bufc\b", "UFC"), (r"\bt20\s+world\s+cup\b", "ICC T20 World Cup"), (r"\bicc\b", "ICC Cricket"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+odi\b|\bone\s+day\s+international\b", "One Day International"),
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"), (r"\bunited\s+cup\b", "United Cup"),
    (r"\bnext\s+gen\s+atp\s+finals\b", "Next Gen ATP Finals"), (r"\batp\s+finals\b", "ATP Finals"), (r"\bwta\s+finals\b", "WTA Finals"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\b(?:mondiali|world\s+cup|copa\s+(?:del\s+)?mundo|coppa\s+del\s+mondo|cto\.?\s*mundo)[^.\n]{0,30}(?:under\s*17|u-?17|sub[-\s]?17)|\bfifa\s+u-?17\b", "Mondiali Under 17"),
    (r"\b(?:mondiali|world\s+cup|coppa\s+del\s+mondo)[^.\n]{0,30}(?:under\s*20|u-?20|sub[-\s]?20)|\bfifa\s+u-?20\b", "Mondiali Under 20"),
    (r"\b(?:champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl)\b", "Champions Hockey League"),
    (r"\b(?:ehf\s+|cev\s+)?champions\s+league\b|\bchampions\s+v[ôo]lei\b|liga\s+campionilor|liga\s+mistr[ůu]|liga\s+prvaka|liga\s+[šs]ampiona|liga\s+mistrz[óo]w|лига\s+чемпионов|\bлч\b", "Champions League"),
    (r"\b(?:uefa\s+|ehf\s+)?europa\s+league\b|\beuropean\s+league\b|e[uv]ropska\s+liga|liga\s+europy|лига\s+европы|\bле\b", "Europa League"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b|konferencijska\s+liga|liga\s+konferencija|liga\s+konferencji|лига\s+конференций|\bлк\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b|liga\s+nacija|liga\s+narod[óo]w|лига\s+наций", "Nations League"),
    (r"\b(?:urc|united\s+rugby\s+championship)\b", "United Rugby Championship"), (r"\b(?:investec\s+champions|champions\s+cup)\b", "Champions Cup"),
    (r"\b(?:epcr\s+challenge|challenge\s+cup)\b", "Challenge Cup"), (r"\btop\s*14\b", "Top 14"), (r"\b(?:gallagher\s+)?premiership\s+rugby\b", "Premiership Rugby"),
    (r"\bliga\s+endesa\b|\bliga\s+acb\b|\bacb\b", "Liga Endesa"),
    (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1?\s+maschile\b", "SuperLega"), (r"\bsuper\s*lega\b", "SuperLega"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bserie\s*a\b|\bcampeonato\s+italiano\b|\b(?:talijanska|italijanska)\s+liga\b|\bliga\s+w[łl]oska\b|серия\s+а|campionatul\s+italiei", "Serie A"),
    (r"\bcoppa\s+italia\b|\bcopa\s+da\s+it[áa]lia\b|кубок\s+италии", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|\bcampeonato\s+alem[ãa]o\b|\b(?:nema[čc]ka|njema[čc]ka)\s+liga\b|бундеслига\w*", "Bundesliga"), (r"\bdfb[-\s]*pokal\b|\bcopa\s+da\s+alemanha\b", "Coppa di Germania"),
    (r"\bla\s*liga\b|\bcampeonato\s+espanhol\b|\b[šs]pan(?:sk|jolsk)a\s+liga\b|\bliga\s+hiszpa[ńn]ska\b|ла\s+лига\w*", "LaLiga"),
    (r"\bpremier\s+league\b|\bcampeonato\s+ingl[êe]s\b|\bengleska\s+liga\b|\bpremijer\s+liga\b|\bliga\s+angielska\b|\bапл\b|чемпионат\s+англии", "Premier League"),
    (r"\bfa\s+cup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"), (r"\bcopa\s+del\s+rey\b|\bcopa\s+do\s+rei\b|кубок\s+испании", "Coppa del Re"),
    (r"\bligue\s*1\b|\bcampeonato\s+franc[êe]s\b|\bfrancuska\s+liga\b|\bliga\s+francuska\b|лига\s+1", "Ligue 1"), (r"\bcoupe\s+de\s+france\b|\bcopa\s+da\s+fran[çc]a\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b|\bcampeonato\s+portugu[êe]s\b", "Liga Portugal"), (r"\bta[çc]a\s+de\s+portugal\b", "Coppa di Portogallo"),
    (r"\beredivisie\b|\bcampeonato\s+holand[êe]s\b", "Eredivisie"), (r"\bknvb\s+(?:beker|cup)\b", "Coppa d'Olanda"),
    (r"\bjupiler\b|\bcampeonato\s+belga\b", "Campionato Belga"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b|\bcampeonato\s+turco\b", "Campionato Turco"), (r"\bt[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\bliga\s+profesional\b|\bcampionato\s+argentino\b|\bcampeonato\s+argentino\b", "Campionato Argentino"), (r"\bcopa\s+argentina\b", "Coppa d'Argentina"),
    (r"\bbrasileir[ãa]o\b", "Brasileirão"), (r"\bcopa\s+do\s+brasil\b", "Coppa del Brasile"),
    (r"\blibertadores\b|кубок\s+либертадорес", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bfifa\s+intercontinental\s+cup\b", "FIFA Intercontinental Cup"), (r"\bmundial\s+(?:de\s+)?clubes\b", "Mondiale per Club"),
    (r"\bformula\s*e\b|\be-?prix\b", "Formula E"), (r"\bformula\s*1\b|\bf1\b|формула[\s-]?1", "Formula 1"), (r"\bmotogp\b|мотогп", "MotoGP"), (r"\bmoto3\b", "Moto3"),
    (r"\bnfl\b|нфл", "NFL"), (r"\bnba\b|нба", "NBA"), (r"\bnhl\b|нхл", "NHL"), (r"\bnbb\b", "NBB Brasile"),
    (r"\beurolega\b|\beuroleague\b|\bevroliga\b|евролига", "Eurolega"), (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:world\s+cup|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei]|mundial|svjetsko\s+prvenstvo|svetsko\s+prvenstvo)\b", "Mondiali"),
    (r"\b(?:ehf\s+euro|handball-?em|ep\s+(?:u\s+)?rukomet\w*|european\s+championships?|campionati\s+europei|europei|e[uv]ropsko\s+prvenstvo|campeonato\s+(?:de\s+)?europa|mistrzostwa\s+europy)\b", "Europei"),
    (r"\bчемпионат\s+азии\b", "Campionati Asiatici"), (r"\bcoppa\s+del\s+mondo\b|\bweltcup\b|\bcoupe\s+du\s+monde\b|кубок\s+мира|puchar\s+[śs]wiata|pucharu\s+[śs]wiata", "Coppa del Mondo"),
]


def _exp_map(groups):
    return {k: v for v, ks in groups.items() for k in ks}


SQUADRE_IT = _exp_map({
    "Germania": ["germany", "deutschland", "allemagne", "alemanha", "alemania", "německo", "nemecko", "niemcy", "γερμανία"],
    "Spagna": ["spain", "spanien", "espagne", "espanha", "espana", "españa", "španělsko", "hiszpania", "ισπανία"],
    "Francia": ["france", "frankreich", "franca", "frança", "francie", "francja", "γαλλία"],
    "Inghilterra": ["england", "angleterre", "inglaterra", "anglia", "eng"],
    "Italia": ["italy", "italien", "italie", "itália", "itálie", "włochy", "ιταλία"],
    "Olanda": ["netherlands", "niederlande", "pays-bas", "holanda", "holland", "nizozemsko", "holandia", "ολλανδία"],
    "Belgio": ["belgium", "belgien", "belgique", "belgica", "bélgica"],
    "Svizzera": ["switzerland", "schweiz", "suisse", "suica", "suíça", "švýcarsko", "ελβετία"],
    "Portogallo": ["portugal", "portugalia", "πορτογαλία"], "Austria": ["austria", "áustria", "österreich", "autriche", "rakousko", "αυστρία"],
    "Turchia": ["turkey", "türkiye", "turkiye", "türkei", "turquia", "turquía", "turecko", "turcja", "τουρκία"],
    "Polonia": ["poland", "polen", "pologne", "polônia", "polónia", "polonia", "polsko", "polska", "πολωνία"],
    "Svezia": ["sweden", "schweden", "sverige", "suécia", "suecia", "švédsko", "szwecja", "σουηδία"],
    "Norvegia": ["norway", "norwegen", "norge", "noruega", "norsko", "νορβηγία"],
    "Danimarca": ["denmark", "dänemark", "danmark", "dinamarca", "dánsko", "dania", "δανία"],
    "Finlandia": ["finland", "finnland", "suomi", "finsko"],
    "Scozia": ["scotland", "schottland", "écosse", "escócia", "szkocja", "sco"], "Galles": ["wales"], "Irlanda": ["ireland", "irland", "irlandia", "ire"],
    "Rep. Ceca": ["czech republic", "czechia", "tschechien", "república tcheca", "česko", "chéquia"],
    "Ungheria": ["hungary", "ungarn", "magyarország", "hungria", "hungría", "maďarsko", "węgry", "ουγγαρία"],
    "Croazia": ["croatia", "kroatien", "croácia", "hrvatska", "chorvatsko", "chorwacja", "κροατία"],
    "Serbia": ["serbia", "serbien", "srbija", "sérvia", "srbsko", "σερβία"],
    "Grecia": ["greece", "griechenland", "grécia", "grecia", "ελλάδα"], "Slovacchia": ["slovakia", "slovensko", "eslováquia", "eslovaquia"],
    "Romania": ["romenia", "roménia", "românia", "rumunia", "ρουμανία"],
    "Slovenia": ["eslovénia", "eslovenia", "slowenien", "słowenia", "σλοβενία"],
    "Montenegro": ["μαυροβούνιο"], "Islanda": ["islândia", "islandia", "island", "islande", "ισλανδία"],
    "Ucraina": ["ucrânia", "ucrania", "ukraine", "ukraina", "ουκρανία"],
    "Macedonia del Nord": ["north macedonia", "macedónia do norte"],
    "Isole Faroe": ["faroe islands", "ilhas faroé", "ilhas faroe", "faroe"],
    "Brasile": ["brazil", "brasil", "brasilien", "brésil"], "Stati Uniti": ["united states", "usa", "etats-unis", "etats unis", "états-unis"],
    "Messico": ["mexico", "méxico"], "Giamaica": ["jamaica"], "Giappone": ["japan", "japão"], "Corea del Sud": ["south korea"], "Cina": ["china"], "Gran Bretagna": ["great britain"],
    "Sudafrica": ["sa", "rsa", "south africa"], "Bangladesh": ["ban"], "India": ["ind"], "Australia": ["aus"],
    "Nuova Zelanda": ["nz", "nzl", "new zealand"], "Pakistan": ["pak"], "Sri Lanka": ["sl"], "West Indies": ["wi"], "Afghanistan": ["afg"], "Zimbabwe": ["zim"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "fc bayern münchen", "bayern de munique", "b. munique", "munique", "fcb"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "bayer leverkusen", "b04"],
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
    "Celta Vigo": ["rc celta", "selta", "celta de vigo"], "Villarreal": ["villareal", "villarreal cf"], "Getafe": ["hetafe"], "Valencia": ["valensiya"],
    "Andorra": ["morabanc andorra", "bc andorra"], "Girona": ["basquet girona", "fiatc girona"], "Coruña": ["leyma coruña", "leyma coruna"],
    "Lleida": ["força lleida", "forca lleida", "icg força lleida"],
    "PSG": ["paris saint-germain", "paris sg", "paris saint - germain", "paris-sg"],
    "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille", "marselha", "olympique marsylia"],
    "Lione": ["olympique lyonnais", "lyon"], "Strasburgo": ["rc strasbourg alsace", "strasbourg"],
    "Nizza": ["ogc nice", "nice"], "Lilla": ["losc lille", "lille", "losc"], "Tolosa": ["toulouse fc", "toulouse"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale", "inter milano"], "Milan": ["ac milan"], "Roma": ["as roma"],
    "Napoli": ["ssc napoli", "naples"], "Lazio": ["ss lazio"], "Fiorentina": ["acf fiorentina"], "Verona": ["hellas verona", "rana verona"],
    "Parma": ["parma calcio 1913"], "Lecce": ["us lecce"], "Bologna": ["bologna fc"], "Genoa": ["genoa cfc", "genoa 1893", "janov"],
    "Torino": ["torino fc", "ac torino", "fc torino"], "Juventus": ["juventus torino", "fc juventus"],
    "Venezia": ["venetsiya", "venezia fc"], "Como": ["como 1907", "côme"], "Cremonese": ["us cremonese"], "Udinese": ["udinese calcio"], "Cagliari": ["cagliari calcio"], "Atalanta": ["atalanta bc"],
    "Sporting Lisbona": ["sporting cp", "sporting club portugal", "sporting lisboa"], "Benfica": ["sl benfica"], "Porto": ["fc porto"], "Estoril": ["estoril praia"],
    "Ajax": ["afc ajax", "ajax amsterdam"], "PSV": ["psv eindhoven"], "Feyenoord": ["feyenoord rotterdam"], "Copenaghen": ["f.c. københavn", "fc kobenhavn", "københavn"],
    "Stella Rossa": ["crvena zvezda", "red star belgrade", "crvena zvezda meridianbet"], "Slavia Praga": ["sk slavia praha", "slavia praha"],
    "Sparta Praga": ["ac sparta praha", "sparta praha", "hc sparta praha"], "Dinamo Zagabria": ["gnk dinamo zagreb", "dinamo zagreb"],
    "Shakhtar Donetsk": ["szachtar donieck", "sahtior donetk", "sahtar"], "Slovan Bratislava": ["slovan bratysława", "slovan"],
    "Galatasaray": ["galatasaray madeş", "galatasaray hdi sigorta"], "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor"],
    "Tottenham": ["tottenham hotspur"], "Wolverhampton": ["wolverhampton wanderers"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd"], "Manchester City": ["man. city", "man city"],
    "Newcastle": ["newcastle united"], "West Ham": ["west ham united"], "Brighton": ["brighton & hove albion"], "Bournemouth": ["afc bournemouth"],
    "St. Louis Blues": ["st. louis blues"], "ZSC Lions Zurigo": ["zsc lions"], "Losanna": ["lausanne hc"], "Lugano": ["hc lugano"],
    "Zugo": ["ev zug"], "Berna": ["sc bern"], "Ginevra Servette": ["geneve-servette"],
    "Eisbären Berlino": ["eisbaren berlin"], "Red Bull Monaco": ["red bull munich"], "Red Bull Salisburgo": ["red bull salzburg"],
    "Klagenfurt": ["ec kac"], "Pardubice": ["hc dynamo pardubice"], "Kometa Brno": ["kometa brno"], "Třinec": ["ocelari trinec"],
    "Frölunda": ["frolunda"], "Luleå": ["lulea"], "Färjestad": ["farjestad"], "Füchse Berlino": ["fusche berlino", "fuchse berlino"],
    "Atletico Paso": ["atl. paso", "atl paso"], "Zebre": ["zebre parma"], "Benetton Treviso": ["benetton rugby", "benetton"],
    "Tortona": ["derthona", "bertram derthona"], "Civitanova": ["cucine lube civitanova", "lube civitanova", "lube j.p. myne civitanova", "lube j.p. mynè civitanova"],
    "Trento": ["itas trentino", "trentino", "trentino itas", "dolomiti energia trentino"],
    "Milano": ["numia vero volley milano", "vero volley milano", "allianz milano", "olimpia milano", "ea7 emporio armani milano"],
    "Conegliano": ["prosecco doc imoco conegliano", "imoco conegliano"], "Scandicci": ["savino del bene scandicci"],
    "Novara": ["igor gorgonzola novara"], "Busto Arsizio": ["eurotek uyba busto arsizio", "uyba busto arsizio"],
    "Perugia": ["sir susa vim perugia", "sir susa scai perugia"], "Modena": ["valsa group modena"], "Piacenza": ["gas sales bluenergy piacenza", "gas sales piacenza"],
})

CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "і": "i", "ј": "j", "љ": "lj", "њ": "nj", "ћ": "c", "џ": "dz", "ђ": "dj",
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
    (r"\bευρωπαϊκό\s+(?:πρωτάθλημα|κύπελλο)\b", "Europei"), (r"\bπαγκόσμιο\s+(?:πρωτάθλημα|κύπελλο)\b", "Mondiali"),
    (r"\bελλάδα\b", "Grecia"), (r"\bδανία\b", "Danimarca"), (r"\bισπανία\b", "Spagna"), (r"\bγαλλία\b", "Francia"),
    (r"\bγερμανία\b", "Germania"), (r"\bιταλία\b", "Italia"), (r"\bτουρκία\b", "Turchia"), (r"\bουγγαρία\b", "Ungheria"),
    (r"\bπολωνία\b", "Polonia"), (r"\bουκρανία\b", "Ucraina"), (r"\bσλοβενία\b", "Slovenia"), (r"\bμαυροβούνιο\b", "Montenegro"),
    (r"\bισλανδία\b", "Islanda"), (r"\bσουηδία\b", "Svezia"), (r"\bνορβηγία\b", "Norvegia"), (r"\bκροατία\b", "Croazia"),
    (r"\bσερβία\b", "Serbia"), (r"\bρουμανία\b", "Romania"), (r"\bολλανδία\b", "Olanda"), (r"\bπορτογαλία\b", "Portogallo"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"), (r"\bαεκ\b", "AEK"), (r"\bπαοκ\b", "PAOK"),
]

CYR_PHRASES_IT = [
    (r"\b(?:футбол|хоккей|баскетбол|волейбол|теннис|гандбол|прямой\s+эфир)\b\.?", ""),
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

EURO_PHRASES_IT = [
    (r"\bledn[íi]\s+hokej\b|\bhokej\b|\bhokej\s+na\s+lodzie\b", "Hockey su ghiaccio"),
    (r"\bh[áa]zen[áa]\b|\brukomet\b|\bhendboll\b|\bpi[łl]ka\s+r[ęe]czna\b", "Pallamano"),
    (r"\bfotbal\b|\bfudbal\b|\bnogomet\b|\bfutboll\b|\bpi[łl]ka\s+no[żz]na\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bbasketboll\b|\bkoszyk[óo]wka\b", "Basket"),
    (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b|\bsiatk[óo]wka\b", "Pallavolo"),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b|\bna\s+[żz]ywo\b", ""),
    (r"\bzawody\s+pucharu\s+[śs]wiata\s+w\s+hochfilzen\b", "Coppa del Mondo Hochfilzen"),
    (r"\bzawody\s+pucharu\s+[śs]wiata\b", "Coppa del Mondo"),
    (r"\bzawody\s+world\s+tour\s+w\s+pekinie\b", "World Tour Pechino"),
    (r"\bsztafeta\s+kobiet\b", "Staffetta Donne"), (r"\bsztafeta\s+m[ęe][żz]czyzn\b", "Staffetta Uomini"),
    (r"\bbieg\s+na\s+dochodzenie\s+kobiet\b", "Inseguimento Donne"), (r"\bbieg\s+na\s+dochodzenie\s+m[ęe][żz]czyzn\b", "Inseguimento Uomini"),
    (r"\bbieg\s+sprinterski\s+kobiet\b", "Sprint Donne"), (r"\bbieg\s+sprinterski\s+m[ęe][żz]czyzn\b", "Sprint Uomini"),
    (r"\bbieg\s+masowy\s+kobiet\b", "Mass Start Donne"), (r"\bbieg\s+masowy\s+m[ęe][żz]czyzn\b", "Mass Start Uomini"),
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
    (r"\bliga\s+mistr[ůu]\b|\bliga\s+campionilor\b|\b[şs]ampiyonlar\s+ligi\b|\bliga\s+prvaka\b|\bliga\s+[šs]ampiona\b|\bliga\s+mistrz[óo]w\b", "Champions League"),
    (r"\bevropsk[áa]\s+liga\b|\be[uv]ropska\s+liga\b|\bliga\s+europy\b", "Europa League"),
    (r"\bmnichov\b|\bm[üu]nchen\b|\bmonachium\b", "Monaco"), (r"\bv[íi]de[ňn]\b|\bwien\b|\bwiede[ńn]\b", "Vienna"),
    (r"\bcurych\b|\bz[üu]rich\b|\bzurych\b", "Zurigo"), (r"\b[žz]eneva\b|\bgen[èe]ve\b|\bgenewa\b", "Ginevra"),
    (r"\bberl[íi]n\b", "Berlino"), (r"\bkol[íi]n\b|\bk[öo]ln\b|\bkolonia\b", "Colonia"), (r"\bpraha\b|\bprague\b|\bpraga\b", "Praga"),
    (r"\b[řr][íi]m\b|\brzym\b", "Roma"), (r"\bmil[áa]n\b|\bmediolan\b", "Milan"), (r"\btur[íi]n\b|\bturyn\b", "Torino"), (r"\bneapol\b", "Napoli"), (r"\bjanov\b|\bgenua\b", "Genoa"),
]

CRICKET_TEAMS_IT = {
    "sa": "Sudafrica", "rsa": "Sudafrica", "ban": "Bangladesh", "eng": "Inghilterra",
    "aus": "Australia", "ind": "India", "nz": "Nuova Zelanda", "nzl": "Nuova Zelanda", "pak": "Pakistan",
    "sl": "Sri Lanka", "wi": "West Indies", "afg": "Afghanistan", "zim": "Zimbabwe",
    "ire": "Irlanda", "sco": "Scozia", "ned": "Olanda", "nam": "Namibia", "nep": "Nepal", "usa": "Stati Uniti",
}

TEAM_PY_ALIASES = _exp_map({
    "inter": ["inter", "internazionale", "intermilan", "internazionalemilano", "intermilano"], "milan": ["acmilan", "milan"],
    "genoa": ["genoa", "genua", "genoa1893", "janov"], "juventus": ["juventus", "juventustorino"], "napoli": ["napoli", "naples"], "roma": ["roma", "asroma"],
    "atalanta": ["atalanta"], "lazio": ["lazio"], "fiorentina": ["fiorentina"], "bologna": ["bologna"], "torino": ["torino", "turin", "actorino"],
    "udinese": ["udinese", "udinesecalcio"], "parma": ["parma", "parmacalcio", "parmacalcio1913"], "lecce": ["lecce"],
    "verona": ["verona", "hellasverona", "ranaverona"], "cagliari": ["cagliari"], "como": ["como", "come"], "cremonese": ["cremonese"],
    "frosinone": ["frosinone"], "venezia": ["venezia", "venetsiya", "reyervenezia", "umanareyervenezia"], "empoli": ["empoli"], "monza": ["monza"], "sassuolo": ["sassuolo"], "pisa": ["pisa"],
    "barcelona": ["barcellona", "barcelona", "barca", "fcbarca", "barselona"], "realmadrid": ["realmadrid", "realmadryt", "realmadrytcf"],
    "atleticomadrid": ["atleticomadrid", "atleticodemadrid", "atmadrid"], "sevilla": ["siviglia", "sevilla", "sevilha"], "villarreal": ["villareal", "villarreal"],
    "realbetis": ["realbetis", "betissiviglia", "betisseville", "betis"], "athleticbilbao": ["athleticbilbao", "athleticclub", "athbilbao"],
    "getafe": ["getafe", "hetafe"], "valencia": ["valencia", "valensiya"], "estoril": ["estoril", "estorilpraia"],
    "celtavigo": ["celta", "celtavigo", "celtadevigo", "rccelta", "selta"], "jaen": ["realjaen", "jaen"], "atleticopaso": ["atleticopaso", "atlpaso"],
    "andorra": ["andorra", "morabancandorra", "bcandorra"], "girona": ["girona", "basquetgirona", "fiatcgirona"], "coruna": ["coruna", "leymacoruna"],
    "lleida": ["lleida", "forcalleida", "icgforcalleida"],
    "bayern": ["bayernmonaco", "bayernmunich", "bayernmunchen", "bayerndemunique", "bmunique", "munique", "bayern", "fcb"],
    "dortmund": ["borussiadortmund", "dortmund", "bvb"], "leverkusen": ["bayerleverkusen", "bayer04leverkusen", "leverkusen", "b04"],
    "leipzig": ["rblipsia", "rbleipzig", "rblipsk", "lipsia", "leipzig", "rbl"], "stuttgart": ["stuttgart", "stoccarda", "estugarda", "vfb"],
    "eintrachtfrankfurt": ["eintrachtfrankfurt", "eintrachtfrancoforte", "sge"], "freiburg": ["friburgo", "freiburg", "scf"],
    "mainz": ["magonza", "mainz", "mainz05", "m05"], "koln": ["colonia", "koln", "koe"], "werderbremen": ["werderbrema", "werderbremen", "svw"],
    "unionberlin": ["unionberlino", "unionberlin", "fcu"], "hamburger": ["amburgo", "hamburg", "hamburgsv", "hamburgersv", "hsv"],
    "augsburg": ["augsburg", "augusta", "fca"], "paderborn": ["paderborn", "scpaderborn", "scpaderborn07", "paderborn07", "scp"],
    "gladbach": ["bmg", "borussiamonchengladbach", "borussiamgladbach"],
    "mancity": ["manchestercity", "mancity"], "manunited": ["manunited", "manchesterunited", "manutd"],
    "liverpool": ["liverpool"], "arsenal": ["arsenal"], "chelsea": ["chelsea"], "tottenham": ["tottenham", "tottenhamhotspur"],
    "psg": ["psg", "parissaintgermain", "parissg"], "lyon": ["lione", "olympiquelyonnais", "lyon"], "marseille": ["marsiglia", "marselha", "olympiquedemarseille", "olympiquemarsylia", "marseille"],
    "nice": ["nizza", "nice"], "lille": ["lilla", "lille", "losc", "losclille"], "ajax": ["ajax", "ajaxamsterdam"], "feyenoord": ["feyenoord", "feyenoordrotterdam"], "psv": ["psv", "psveindhoven"],
    "copenaghen": ["kobenhavn", "fckobenhavn", "copenaghen", "copenhagen"],
    "sporting": ["sporting", "sportingcp", "sportinglisbona", "sportingclubportugal"], "stellarossa": ["stellarossa", "crvenazvezda", "redstarbelgrade", "crvenazvezdameridianbet"],
    "slaviapraga": ["slaviapraga", "slaviapraha"], "spartapraga": ["spartapraga", "spartapraha"],
    "shakhtardonetsk": ["shakhtardonetsk", "szachtardonieck", "sahtiordonetk", "sahtar"], "slovanbratislava": ["slovanbratislava", "slovanbratyslawa", "slovan"],
    "fuchseberlin": ["fuchseberlin", "fuchseberlino", "fuscheberlino"],
    "stlouisblues": ["stlouisblues", "stlouis"], "nyrangers": ["nyrangers", "newyorkrangers", "rangers"], "nyislanders": ["nyislanders", "newyorkislanders"],
    "colorado": ["coloradoavalanche", "colorado"], "browns": ["clevelandbrowns", "browns"], "raiders": ["lasvegasraiders", "raiders"],
    "buccaneers": ["tampabaybuccaneers", "buccaneers"], "panthers": ["carolinapanthers", "panthers"], "rams": ["losangelesrams", "rams"], "chiefs": ["kansascitychiefs", "chiefs"],
    "cuneo": ["cuneo", "grandavolleycuneo"], "scandicci": ["scandicci", "savinodelbenescandicci"], "conegliano": ["conegliano", "imococonegliano"],
    "milano": ["milano", "verovolleymilano", "allianzmilano"], "novara": ["novara", "igorgorgonzolanovara"],
    "civitanova": ["civitanova", "lubecivitanova", "cucinelubecivitanova", "lubejpmynecivitanova", "lube"], "trento": ["trentino", "trento", "itastrentino", "trentinoitas"],
    "perugia": ["perugia", "sirsusascaiperugia", "sirsusavimperugia"], "modena": ["modena", "valsagroupmodena"], "piacenza": ["piacenza", "gassalespiacenza"],
    "bustoarsizio": ["bustoarsizio", "uybabustoarsizio"], "chieri": ["chieri", "realemutuafenerachieri"], "vallefoglia": ["vallefoglia", "megaboxvallefoglia"],
    "zebre": ["zebre", "zebreparma"], "benetton": ["benetton", "benettontreviso", "benettonrugby"], "munster": ["munster", "munsterrugby"],
    "leinster": ["leinster"], "glasgow": ["glasgow", "glasgowwarriors"], "derthona": ["derthona", "tortona", "bertramderthona"],
    "preston": ["prestonnorthend", "preston"], "burnley": ["burnley"],
    "sweden": ["sweden", "svezia", "suecia", "szwecja", "suede", "schweden", "souidia"],
    "germany": ["germany", "germania", "alemania", "alemanha", "deutschland", "allemagne", "niemcy"],
    "spain": ["spain", "spagna", "espana", "espanha", "spanien", "espagne", "hiszpania", "ispania"],
    "france": ["france", "francia", "franca", "frankreich", "francja", "gallia"],
    "england": ["england", "inghilterra", "inglaterra", "angleterre", "anglia", "eng"],
    "italy": ["italy", "italia", "italien", "italie", "wlochy"],
    "turkey": ["turkey", "turchia", "turkiye", "turquia", "turkei", "turcja", "tourkia"],
    "ukraine": ["ukraine", "ucraina", "ucrania", "ukraina"],
    "slovenia": ["slovenia", "eslovenia", "slowenien", "slowenia"],
    "slovakia": ["slovakia", "slovacchia", "eslovakia", "slovensko"],
    "faroe": ["faroe", "faroeislands", "ilhasfaroe", "isolefaroe"],
    "iceland": ["iceland", "islanda", "islandia", "island", "islande"],
    "hungary": ["hungary", "ungheria", "hungria", "ungarn", "wegry", "magyarorszag", "oungaria"],
    "denmark": ["denmark", "danimarca", "dinamarca", "danemark", "dania"],
    "greece": ["greece", "grecia", "griechenland", "grecja", "ellada"],
    "poland": ["poland", "polonia", "polen", "pologne", "polska"],
    "austria": ["austria", "osterreich", "autriche", "rakousko"],
    "scotland": ["scotland", "scozia", "szkocja", "schottland", "escocia", "sco"],
    "ireland": ["ireland", "irlanda", "irland", "irlandia", "ire"],
    "jamaica": ["jamaica", "giamaica"],
    "australia": ["australia", "australian", "aus"],
    "newzealand": ["newzealand", "nuovazelanda", "nz", "nzl"],
    "southafrica": ["southafrica", "sudafrica", "sa", "rsa"],
    "bangladesh": ["bangladesh", "ban"],
})


def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


def translit_cyrillic(text):
    return "".join((CYR_MAP[c.lower()].capitalize() if c.isupper() and CYR_MAP[c.lower()] else CYR_MAP[c.lower()]) if c.lower() in CYR_MAP else c for c in (text or ""))


def translit_greek(text):
    s = text or ""
    for g, lat in (("ου", "ou"), ("αυ", "av"), ("ευ", "ev"), ("μπ", "b"), ("ντ", "d"), ("γκ", "g"), ("τσ", "ts"), ("τζ", "tz")):
        s = re.sub(g, lat, s, flags=re.I)
    return "".join((GRE_MAP[c.lower()].capitalize() if c.isupper() and GRE_MAP[c.lower()] else GRE_MAP[c.lower()]) if c.lower() in GRE_MAP else c for c in s)


def _strip_match_scores(s):
    s = re.sub(r"\(\s*\d{1,2}\s*[-:]\s*\d{1,2}\s*\)", "", s or "")
    s = re.sub(r"\s+\d{1,2}\s*[-:]\s*\d{1,2}\s*$", "", s)
    s = re.sub(r"\s+(?!04\b|05\b|07\b|92\b|96\b|98\b)\d{1,2}\s*[-:]\s*(?!04\b|05\b|07\b|92\b|96\b|98\b)\d{1,2}(?=\s|$)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def traduci_testo_it(text):
    s = _norm_apos(text).strip()
    if not s: return s
    if re.search(r"[а-яА-ЯёЁіІ]", s):
        for pat, repl in CYR_PHRASES_IT: s = re.sub(pat, repl, s, flags=re.I)
        s = translit_cyrillic(s)
    if re.search(r"[α-ωΑ-ΩάέήίόύώΆΈΉΊΌΎΏ]", s):
        for pat, repl in GRE_PHRASES_IT: s = re.sub(pat, repl, s, flags=re.I)
        s = translit_greek(s)
    for pat, repl in EURO_PHRASES_IT: s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r":(?=\S)", ": ", s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—:")


def traduci_squadra_it(nome, is_cricket=False):
    n = re.sub(r"\s+", " ", traduci_testo_it(_strip_match_scores(nome or ""))).strip()
    if not n: return n
    n = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|volley|voleibol|basket|basketball|handball|pallamano)\s+", "", n, flags=re.I).strip()
    n = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]+$", "", n).strip()
    n = re.sub(r",\s*flutlicht.*$", "", n, flags=re.I).strip()
    low = n.lower()
    if is_cricket and low in CRICKET_TEAMS_IT: return CRICKET_TEAMS_IT[low]
    m_u = re.match(r"^(.+?)\s+(u-?(?:17|19|20|21|23))$", low)
    if m_u:
        base_it = SQUADRE_IT.get(m_u.group(1).strip(), m_u.group(1).strip().title())
        return f"{base_it} {m_u.group(2).upper().replace('-', '')}"
    if low in SQUADRE_IT: return SQUADRE_IT[low]
    low_clean = re.sub(r"\s+", " ", re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk|bc)\b", "", low)).strip()
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str, is_cricket=False):
    s = traduci_testo_it(_strip_match_scores(ev_str or ""))
    if not s: return s
    s = re.sub(r"^(?:Atletica\s+Leggera|Nuoto|Sci\s+di\s+Fondo|Ciclismo|FOOTBALL|CALCIO|VOLLEY|BASKET)\s*:?\s*", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2})\s+", "", s).strip()
    s = re.sub(r",\s*flutlicht.*$", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante|sessione)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2), is_cricket=is_cricket)} - {traduci_squadra_it(m.group(3), is_cricket=is_cricket)}"
    return s


def norm_team_py(raw):
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio)\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ø", "o"), ("đ", "d"), ("æ", "ae"), ("œ", "oe"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e"), ("ź", "z"), ("ż", "z"), ("ą", "a"), ("ę", "e"), ("ć", "c"), ("ś", "s")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:turul\s*\d+|etapa\s*\d+|kolo|handbal|baschet|volei|fotbal|calcio|basquet|baloncesto|ao\s+vivo|direto|flutlicht.*|reyer|bertram|umana|cucine|lube|itas|sir\s+susa|rana|valsa\s+group|gas\s+sales|bluenergy|allianz|numia|vero\s+volley|prosecco\s+doc|imoco|savino\s+del\s+bene|honda\s+olivero|igor\s+gorgonzola|eurotek|uyba|ilerna|morabanc|fiatc|hiopos|leyma|casademont)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|bc|1|rb)\b", " ", s)
    s = re.sub(r"\b(?:04|05|07|96|98|18\d{2}|19\d{2})\b", " ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return TEAM_PY_ALIASES.get(s, s)


def extract_team_pair_py(text):
    m = estrai_match_da_testo(text)
    if not m: return None
    parts = re.split(r"\s+[-–—]\s+", m, maxsplit=1)
    if len(parts) != 2: return None
    k1, k2 = norm_team_py(parts[0]), norm_team_py(parts[1])
    return tuple(sorted((k1, k2))) if len(k1) >= 2 and len(k2) >= 2 else None


def match_pair_senza_trattino(titolo, by_pair):
    words = re.sub(r"[^\w\sÀ-ÿ]", " ", titolo or "").split()
    if not (2 <= len(words) <= 6): return None, None
    for i in range(1, len(words)):
        l_str, r_str = " ".join(words[:i]), " ".join(words[i:])
        k1, k2 = norm_team_py(l_str), norm_team_py(r_str)
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
            cand = tuple(sorted((k1, k2)))
            if cand in by_pair: return cand, f"{traduci_squadra_it(l_str)} - {traduci_squadra_it(r_str)}"
    return None, None


def ha_anno_passato(testo):
    for m in re.finditer(r"\b(19[5-9]\d|20[01]\d|202[0-5])\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1: return True
        if yr == NOW.year - 1 and not re.match(r"^\s*[-/]\s*(?:26|2026)\b", (testo or "")[m.end():m.end() + 6]): return True
    return False


def estrai_match_da_testo(testo):
    s_raw = _strip_match_scores(re.sub(r"\s+", " ", _norm_apos(testo)).strip())
    if not s_raw: return None
    s_raw = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2}|FOOTBALL|CALCIO|VOLLEY|BASKET|HANDBALL)\s+", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s*\((?:ao\s+vivo|em\s+direto|direto|diretta|live|vt)\)\s*$", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\s+[-–—]\s+(?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|en\s+direct|în\s+direct|canl[ıi]|živě|naživo|élő|na\s+[żz]ywo)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r",\s*flutlicht.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,25}$", "", s_raw).strip()
    s_raw = re.sub(r"\b[ÉE]tats[-\s]+Unis\b", "Stati Uniti", s_raw, flags=re.I)
    s_raw = re.sub(r"\b(?:Baden-W[üu]rttemberg|Pre-Game|Post-Game|Football-B[üu]hne)\b", lambda m: m.group(0).replace("-", " "), s_raw, flags=re.I)
    s_raw = re.sub(r"\b(?:Saint|St\.?|Ste|Clermont|Bordeaux|Union\s+St\.?|Al|Bruk)[-\s]+(Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Hilal|Nassr|Ittihad|Ahli|Ahly|Bet)\b", lambda m: m.group(0).replace("-", " "), s_raw, flags=re.I)
    if not s_raw: return None

    uc = r"A-ZÀ-ÖØ-ÞĀČĎĚĞİŁŃŐŘŠŞȘŤŢŮŰŽËĆŹŻŚÓА-ЯЁІЈЉЊЋЏΑ-ΩΆΈΉΊΌΎΏ"
    lc = r"a-zà-öø-ÿāčďěğıłńőřšşșťţůűžëćźżśóßăâîșțđа-яёіјљњћџα-ωςάέήίόύώ"
    al = uc + lc + r"0-9.'’/"
    team_pat = rf"(?:1\.\s*)?[{uc}][{al}]{{1,22}}(?:\s+(?:di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{al}]{{0,20}})){{0,4}}"
    sep_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bgegen\b|\bcontro\b|\bat\b)\s+"
    sep_v_pat = r"\s+[vV]\.?\s+"
    sep_slash_pat = r"\s+/\s+"
    stage_prefix_re = r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi(?:\s+di\s+finale)?|sedicesimi|osmifin[áa]le|[čc]tvrtfin[áa]le|semifin[áa]le|fin[áa]le|achtelfinale|viertelfinale|halbfinale|endspiel|round\s+of\s+\d+|last\s+\d+|quarter-?finals?|semi-?finals?|1/\d+\s*(?:de\s+)?fin[aá]l\w*|\d+[aª°.]?\s*(?:giornata|kolo|spieltag|jornada|etapa|turul|rodada|kolejka)|week\s*\d+|thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|diretta|live|directo|(?:1st|2nd|3rd|4th|5th)\s+(?:odi|test|t20i?)|h\d{2}|football|calcio|volley|basket)(?:\s*[-–—:]\s*|\s+)"
    bad_side = r"^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag|kolo|kolejka)?$|\b(?:\d+[aª°]\s*g\.?|etapa|tur|turul|kolo|kolejka|giornata|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|champions|europa|conference|stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|flutlicht|qualifiche|prove|sprint|gara|test|premier|laliga|bundesliga|ligue\s*1|eredivisie|pallavolo|pallanuoto|tennis|calcio|basket|basketball|rugby|liga|baden|w[üu]rttemberg|b[üu]hne|pre|game|wrap|diretta|live|ao\s+vivo|em\s+direto|direto|rai|supertennis|202\d|coverage|arena|stadion|stadium|pavilion|road|park|lane|gate|trafford|moor|molineux|anfield|bridge|emirates|wembley|field|ground|court|hall|center|centre|challenge|academy|mnd|meias?|meia-?final|meias-?finais|semifinal\w*|quarter-?final\w*|final[ei]?|quarti|ottavi|etats|unis|campeonato|nacional|ta[çc]a|mecz|losowanie|studio|highlights|hlts|relive|replay|sess[aáã]o|ronda|in\s+[a-zäöüßà-ÿ]+(?:,\s*[a-zäöüßà-ÿ]+)?)\b|\bin$"
    trail_noise_re = r"(?:,\s*\d{1,2}|\s+(?:etapa|turul|kolo|giornata|spieltag|jornada|kolejka)\s*\d{0,2}|\s+\d{1,2}[.ª°]?\s*(?:etapa|kolo|giornata|spieltag|jornada|kolejka)|\s+(?:handbal|baschet|volei|fotbal|hokej|futsal))+\s*$"

    def clean_side(side, is_right=False):
        s = re.sub(stage_prefix_re, "", side.strip(" -–—:.,"), flags=re.I).strip()
        return re.sub(trail_noise_re, "", s, flags=re.I).strip(" -–—:.,") if is_right else s

    for frase in re.split(r"[\n!?|]+|\.\s+(?=(?:Diretta|Live|In\s+diretta|Ore\s+\d|Top\s+14|Coppa))", s_raw):
        for chunk in reversed([c.strip() for c in frase.split(":") if c.strip()]):
            cc = re.sub(stage_prefix_re, "", chunk, flags=re.I).strip()
            if not re.search(sep_pat, cc, flags=re.I):
                cc = re.sub(rf"\b([{uc}][{lc}]{{2,20}})-([{uc}][{lc}]{{2,20}})\b", r"\1 - \2", cc)
                cc = re.sub(r"\b([A-Z0-9]{2,4})-([A-Z0-9]{2,4})\b", r"\1 - \2", cc)
            for active_sep in (sep_pat, sep_v_pat, sep_slash_pat):
                if active_sep != sep_pat and re.search(sep_pat, cc, flags=re.I): continue
                partes = re.split(active_sep, cc, flags=re.I)
                if len(partes) >= 2:
                    a, b = clean_side(partes[-2], False), clean_side(partes[-1], True)
                    if 2 <= len(a) <= 45 and 2 <= len(b) <= 45 and len(a.split()) <= 5 and len(b.split()) <= 5 and a.lower() != b.lower() and not re.search(bad_side, a, re.I) and not re.search(bad_side, b, re.I): return f"{a} - {b}"
                for m in re.finditer(rf"({team_pat}){active_sep}({team_pat})", cc):
                    a, b = clean_side(m.group(1), False), clean_side(m.group(2), True)
                    if 2 <= len(a) <= 45 and 2 <= len(b) <= 45 and len(a.split()) <= 5 and len(b.split()) <= 5 and a.lower() != b.lower() and not re.search(bad_side, a, re.I) and not re.search(bad_side, b, re.I): return f"{a} - {b}"
    return None


def estrai_fase_it(testo, sport=""):
    low = (testo or "").lower()
    if re.search(r"\b(?:ottavi(?:\s+di\s+finale)?|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le|nyolcadd[öo]nt[őo]|oim[ea]s|oitavas|16-avos|huiti[èe]me|osmina\s+finala)\b", low): return "Ottavi di finale"
    if re.search(r"\b(?:quarti(?:\s+di\s+finale)?|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|ctvrtfinale|cvrtfinale|negyedd[öo]nt[őo]|quartas|sferturi|quarts|[çc]eyrek\s+final|četvrtfinale|четвертьфинал)\b", low): return "Quarti di finale"
    if re.search(r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|el[őo]d[öo]nt[őo]|meias?-?fina(?:is|l)|demi-?finale|yar[ıi]\s+final|polufinale|полуфинал)\b", low): return "Semifinale"
    if re.search(r"\b(?:finale\s*3[°º]|3rd\s*place|3\.?\s*platz)\b", low): return "Finale 3° posto"
    if re.search(r"\b(?:play-?off\w*|bar[áa][žz])\b", low): return "Playoff"
    if re.search(r"\bplay-?in\b", low): return "Play-In"
    if re.search(r"\b(?:fase\s+a\s+gironi|gironi|group\s+stage|gruppenphase|fase\s+de\s+grupos|skupina|csoportk[öo]r|league\s+phase|fase\s+campionato)\b", low): return "Fase a gironi"
    m_fa = re.search(r"\b(?:1st|first)\s+round\b", low) and "1° Turno" or (re.search(r"\b(?:2nd|second)\s+round\b", low) and "2° Turno") or (re.search(r"\b(?:3rd|third)\s+round\b", low) and "3° Turno") or (re.search(r"\b(?:4th|fourth)\s+round\b", low) and "4° Turno") or (re.search(r"\b(?:5th|fifth)\s+round\b", low) and "5° Turno")
    if m_fa: return m_fa
    m_g = re.search(r"\b(\d{1,2})\s*[.ª°a]?\s*(?:giornata|spieltag|jornada|journ[ée]e|kolo|fordul[óo]|rodada|etapa|matchday|round|kolejka)\b", low) or re.search(r"\b(?:giornata|matchday|round|jornada|etapa|kolo|week|ronda)\s+(\d{1,2})\b", low)
    if m_g and 1 <= int(m_g.group(1)) <= 46: return f"Week {int(m_g.group(1))}" if sport in ("Football Americano", "College Football") else f"{int(m_g.group(1))}ª Giornata"
    if re.search(r"\b(?:regular\s+season|z[áa]kladn[íi]\s+[čc][áa]st|alapszakasz|fase\s+regular)\b", low): return "Regular Season"
    low_clean = re.sub(r"\b(?:atp|wta|next\s+gen|world|grand\s+prix)\s+finals?\b", "", low)
    if re.search(r"(?:^|[\s•:\-(])(?:final[ea]?|fin[áa]le|d[öo]nt[őo]|endspiel|mecz\s+fina[łl]owy)\b", low_clean): return "Finale"
    return ""


def estrai_winter_dettagli(sport, full_text, title_text=""):
    t = _norm_apos(full_text)
    low_title, low_all = _norm_apos(title_text or full_text).lower(), t.lower()

    def detect_spec(low):
        if sport == "Bob & Skeleton":
            if re.search(r"\bskeleton\b", low): return "Skeleton"
            if re.search(r"\bslittino|\bluge\b|\brodeln\b", low): return "Slittino"
            if re.search(r"\bmonobob\b", low): return "Monobob"
            if re.search(r"\bbob\s*a\s*4|\bfour-?man|\bviererbob\b", low): return "Bob a 4"
            if re.search(r"\bbob\s*a\s*2|\btwo-?man|\bzweierbob\b", low): return "Bob a 2"
            return "Bob"
        if sport == "Snowboard":
            if re.search(r"\bbig\s*air\b", low): return "Big Air"
            if re.search(r"\bslopestyle\b", low): return "Slopestyle"
            if re.search(r"\bhalf[-\s]*pipe\b", low): return "Halfpipe"
            if re.search(r"\b(?:snowboard\s*cross|boardercross|sbx)\b", low): return "Snowboard Cross"
            if re.search(r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", low): return "Gigante Parallelo"
            return "Slalom Parallelo" if re.search(r"\bslalom\b", low) else ""
        if re.search(r"\b(?:riesenslalom|slalom\s+g[ée]ant|slalom\s+gigante|gigante)\b", low): return "Slalom Gigante"
        if re.search(r"\bsuper[-\s]*g\b", low): return "Super-G"
        if re.search(r"\b(?:discesa|abfahrt|descente|downhill)\b", low): return "Discesa Libera"
        if re.search(r"\bslalom\b", low): return "Slalom"
        return "Combinata" if re.search(r"\bkombinat|combin\b", low) else ""

    spec = detect_spec(low_title) or detect_spec(low_all) or sport
    has_w, has_m = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women|kobiet)\b", low_all)), bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men|m[ęe][żz]czyzn)\b", low_all))
    gen = "Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ""))
    manche = "(1ª Manche)" if re.search(r"\b(?:1\.?\s*(?:lauf|manche|durchgang)|1[aª]\s*manche|1[èe]re\s*manche)\b", low_all) else ("(2ª Manche)" if re.search(r"\b(?:2\.?\s*(?:lauf|manche|durchgang)|2[aª]\s*manche|2[èe]me\s*manche)\b", low_all) else ("(Qualificazioni)" if re.search(r"\bqualif", low_all) else ""))
    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t, re.I)), "")
    if not luogo:
        mv = re.search(r"\b(?:in|aus|da|dalle\s+nevi\s+di|from|à)\s+([A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,26})", t)
        if mv and not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo)\b", mv.group(1), re.I): luogo = mv.group(1).strip(" .,:-/()")
    comp = f"Coppa del Mondo • {luogo}" if luogo else "Coppa del Mondo"
    ev = " ".join(p for p in (spec, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low, classe = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower(), sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low): classe = "Formula E"
    elif sport == "MotoGP":
        for src in (head_low, all_low):
            if re.search(r"\bmoto\s*3\b", src): classe = "Moto3"; break
            if re.search(r"\bmoto\s*2\b", src): classe = "Moto2"; break
            if re.search(r"\bsuperbike\b|\bwsbk\b", src): classe = "Superbike"; break
            if re.search(r"\bmoto\s*gp\b", src): classe = "MotoGP"; break
    sess = ""
    for src in (head_low, all_low):
        if re.search(r"\b(?:test\w*|shakedown|prove\s+test)\b", src): sess = "Test"; break
        if re.search(r"\b(?:qualif\w*|qp|q[123]|grid)\b", src): sess = "Qualifiche"; break
        if re.search(r"\bsprint\w*", src): sess = "Gara Sprint"; break
        if re.search(r"\b(?:gara|gare|race|course|carrera|e-?prix|grand\s+prix|gro[ßs]er\s+preis)\b|[a-zäöüß]*rennen\b", src): sess = "Gara"; break
        if re.search(r"\b(?:prove\s*libere|libere|free\s*practice|practice|training|essai|fp[1234]|ft[123]|warm\s*up)\b", src): sess = "Prove Libere"; break
    if not sess and sport == "MotoGP" and dt is not None and "test" not in all_low:
        if dt.weekday() == 6 and 9 <= dt.hour <= 16: sess = "Gara"
        elif dt.weekday() == 5 and 10 <= dt.hour <= 14: sess = "Qualifiche"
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
    if sport in ("Sci Alpino", "Snowboard", "Bob & Skeleton"): return estrai_winter_dettagli(sport, all_info, title_text=f"{t} {st}".strip())
    if sport in ("MotoGP", "Formula 1"): return estrai_motori_dettagli(sport, t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, f"{head_info} {d[:180]}", re.I)), "")
    if not comp:
        c_clean = traduci_testo_it((cats or "").strip())
        comp = c_clean if (c_clean and not re.match(r"^(?:sport|sports|altro|altri|evento|tv|spor|fotbal|nogomet|fudbal|labdarúgás|atletica|tennis|tenis|rugby|match\s+sconosciuto)$", c_clean, re.I)) else sport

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

    if sport == "Cricket":
        m_odi = re.search(r"\b(1st|2nd|3rd|4th|5th)\s+(odi|test|t20i?)\b", head_info, re.I)
        if m_odi:
            ord_it = {"1st": "1°", "2nd": "2°", "3rd": "3°", "4th": "4°", "5th": "5°"}[m_odi.group(1).lower()]
            kind = "One Day International" if m_odi.group(2).lower() == "odi" else m_odi.group(2).upper()
            comp = f"{kind} • {ord_it} Match"

    if sport == "Basket & NBA" and comp in ("Basket & NBA", "Sports Basketball") and re.search(r"\b(?:serie\s*a|lba|lega\s+basket|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|brescia|trento|sassari|varese|trieste|reggio\s+emilia|treviso|pistoia|scafati|cremona|napoli)\b", all_info, re.I):
        if paese in ("Italia", "DAZN Free Italia") or re.search(r"\b(?:serie\s*a|lba|lega\s+basket)\b", all_info, re.I): comp = "Serie A"

    if sport == "Rugby" and comp in ("Rugby", "Sports Rugby"):
        if re.search(r"\b(?:benetton|treviso|zebre|glasgow|leinster|munster|ulster|connacht|cardiff|ospreys|scarlets|dragons|edinburgh|stormers|bulls|sharks)\b", all_info, re.I): comp = "United Rugby Championship"
        elif re.search(r"\b(?:stade\s+fran[çc]ais|toulouse|tolosa|racing\s*92|la\s+rochelle|clermont|bordeaux|toulon|lyon|castres|montpellier|perpignan|bayonne|pau|section\s+paloise)\b", all_info, re.I): comp = "Top 14"

    if sport in ("Pallavolo", "Pallanuoto") and comp in ("Serie A", "Pallavolo", "Pallanuoto"):
        if re.search(r"\bfemminil[ei]|donne|fineco\b", all_info, re.I): comp = "Serie A1 Femminile"
        elif re.search(r"\bmaschil[ei]|uomini\b", all_info, re.I): comp = "SuperLega" if sport == "Pallavolo" else "Serie A1 Maschile"

    if sport == "Pallamano" and comp in ("Champions League", "Europa League", "Europei", "Mondiali"):
        low_all = f"{all_info} {cats}".lower()
        if re.search(r"\b(?:femminil[ei]|donne|feminino|women|frauen|damen|dames|femmes|feminin|femenin|n[őo]i|[žz]eny|zeny|delo|gy[őo]ri|esbjerg|metz|csm\s+bucure|odense|brest|ehf\s+euro|γυναικ[ώω]ν)\b|женщин", low_all): comp = f"{comp} Femminile"
        elif re.search(r"\b(?:maschil[ei]|uomini|men|herren|m[äa]nner|hommes|masculin|f[ée]rfi|mu[žz]i|muzi|kiel|magdeburg|veszpr[ée]m|aalborg|f[üu]chse|wis[łl]a|szeged|bar[çc]a|ανδρ[ώω]ν)\b|мужчин", low_all): comp = f"{comp} Maschile"

    fase = estrai_fase_it(head_info, sport=sport)
    if fase and fase.lower() not in comp.lower(): comp = f"{comp} • {fase}"

    is_crk = sport == "Cricket"
    match_desc = estrai_match_da_testo(d) if len(re.findall(r"\s+(?:vs\.?|[-–—x×])\s+", d)) <= 2 else None
    match_str = estrai_match_da_testo(t) or estrai_match_da_testo(st) or match_desc
    if match_str:
        match_str = traduci_evento_it(match_str, is_cricket=is_crk)
        ev = f"NFL: {match_str}" if comp.startswith("NFL") and "nfl" not in match_str.lower() else match_str
    elif st and len(st) >= 4 and st.lower() not in t.lower() and not re.match(r"^(?:sport|202\d|live|diretta|ao\s+vivo|em\s+direto)$", st, re.I):
        ev = traduci_evento_it(f"{t}: {st}" if len(t) < 28 else st, is_cricket=is_crk)
    else:
        ev = traduci_evento_it(t, is_cricket=is_crk)

    if re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|calcio|fotbal|fudbal|nogomet|basket|pallavolo|pallamano|nuoto|ciclismo|hockey|rugby|golf|sport|pattinaggio(?:\s+di\s+figura)?)$", ev.strip(), re.I):
        extra_d = _estrai_dettaglio_desc(d, sport)
        if extra_d: ev = extra_d
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    tl = _norm_apos(title_text).lower()
    cl = _norm_apos(cats_text).lower()
    tl_with_cats, t = f"{tl} {cl}".strip(), _norm_apos(full_text_for_checks or title_text).lower()
    t_norm = re.sub(r"\s*[-–—]\s*", " ", t)

    if re.match(r"^(?:liga\s+\w+|eurocup)\s*[-–—]\s*mecz$", tl.strip()): return None
    if re.search(r"\baustralian\s+open\b", t) and NOW.month not in (1, 2): return None
    if re.search(r"\broland\s+garros\b", t) and NOW.month not in (5, 6): return None
    if re.search(r"\bwimbledon\b", t) and NOW.month not in (6, 7): return None
    if any(p in t or p in t_norm for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl): return None
    if re.search(REPLAY_REGEX, tl) or (re.search(REPLAY_REGEX, t) and not re.search(LIVE_WORDS_REGEX, tl)): return None
    if ha_anno_passato(tl) or any(re.search(pat, t) for pat in ESCLUDI_SPORT_REGEX) or re.search(CANALI_BR_ESCLUSI_REGEX, t): return None
    is_u17_u20_wc = bool(re.search(r"\b(?:fifa\s+u-?(?:17|20)|(?:mondiali|coppa\s+del\s+mondo|world\s+cup|copa\s+(?:del\s+)?mundo|copa\s+mundial|campionato\s+del\s+mondo|cto\.?\s*mundo|europei|euro\s*202\d)[^.\n]{0,35}(?:under\s*(?:17|19|20|21)|u-?(?:17|19|20|21)|sub[-\s]?(?:17|19|20|21))|(?:under\s*(?:17|20)|u-?(?:17|20)|sub[-\s]?(?:17|20))[^.\n]{0,35}(?:mondiali|world\s+cup|coppa\s+del\s+mondo|copa\s+mundial))\b", t))
    if not is_u17_u20_wc and re.search(SECONDA_DIVISIONE_REGEX, t): return None
    if re.search(CALCIO_FEMMINILE_REGEX, t) and not re.search(r"\b(?:pallavolo|volley|v[ôo]lei|v[óo]leibol|pallamano|handball|andebol|h[áa]zen[áa]|sci|snowboard|bob|skeleton|slittino|short\s*track|speed\s*skating|biathlon|nuoto|atletica)\b", t): return None
    if re.search(TR_MINOR_CALCIO_REGEX, t) and not re.search(EURO_CUPS_REGEX, t): return None
    if not re.search(EURO_CUPS_REGEX, t):
        if re.search(ROMANIA_CALCIO_REGEX, t) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid)\b", t)): return None
        if re.search(POLAND_CALCIO_REGEX, t) or re.search(DANISH_CALCIO_REGEX, t) or re.search(CYPRUS_CALCIO_REGEX, t): return None
        if re.search(RUSSIA_CALCIO_REGEX, t) or re.search(AUSTRIA_CALCIO_REGEX, t) or re.search(SERBIA_CALCIO_REGEX, t) or re.search(ALBANIA_CALCIO_REGEX, t): return None
    if re.search(US_SOCCER_REGEX, t) or re.match(r"^\s*canada\s*$", tl): return None
    if not re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|asian\s+cup|olimp)\b", t):
        if re.search(AFRICA_ARAB_CALCIO_REGEX, t) or re.search(BR_STATALE_CALCIO_REGEX, t) or re.search(UZBEK_CALCIO_REGEX, t) or re.search(INDIAN_CALCIO_REGEX, t) or re.search(VENEZUELA_CALCIO_REGEX, t) or re.search(MEXICO_CALCIO_REGEX, t) or re.search(PERU_CALCIO_REGEX, t): return None

    is_match_or_race = bool(re.search(r"(\s+-\s+|\s+–\s+|\bvs?\.?\b|×|\s+x\s+|\s+@\s+|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto3|formula\s*1|f1|formula\s*e|superbike|ufc|qualif\w*|gara|race|rennen|sprint\w*|test|slalom|discesa|super-?g|gigante|bob|bobsleigh|skeleton|slittino|luge|manche|semifinale|finale|quarti|ottavi|[čc]tvrtfin[áa]le|osmifin[áa]le)\b)", tl))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t) or re.search(MAGAZINE_NO_MATCH_REGEX, tl) or re.search(MAGAZINE_NO_MATCH_REGEX, t))): return None

    if canale in ("Sky Sport F1", "Sky Sports F1", "Sky Sport F1 DE", "DAZN F1 ES") and re.search(r"\b(?:grand\s+prix|gro[ßs]er\s+preis|gp|qualif\w*|sprint|race|rennen|practice|free\s+practice|training)\b", tl): return "Formula 1"
    if canale in ("Sky Sports Cricket", "Sky SpCricket") and is_match_or_race: return "Cricket"

    def valida_sport(sport_name):
        if sport_name == "Calcio":
            if re.search(r"\b(?:gp|gran\s+premio|grand\s+prix|motogp|moto\s*[23]|formula\s*1|f1|formula\s*e|rennen|trofeo\s+pirelli|superbike|liga\s+endesa|liga\s+acb|\bacb\b|v[ôo]lei|v[óo]leibol|pallavolo|volley|andebol|handball|basquet|h[óo]quei|futsal)\b", t): return None
            if re.search(r"\b(?:çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|eurocup\s+women|euroleague\s+women)\b", t): return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t) and (paese not in ("Italia", "DAZN Free Italia", "") or re.search(r"\b(?:brasil|brasileir|argentin|ecuador|colombia|chile|rugby|basket|volley|pallavolo)\b", t)): return None
            if paese == "Svizzera" and not re.search(EURO_CUPS_REGEX, t) and (re.search(SWISS_LEAGUE_REGEX, t) or re.search(SWISS_CLUBS_REGEX, t)): return None
        elif sport_name == "Basket & NBA":
            if re.search(BASKET_FEMMINILE_REGEX, t) or re.search(r"\b(?:college\s+basket\w*|ncaab|ncaaw|ncaa\s+basket\w*|big\s*10|big\s*ten|big\s*12|big\s*east|sec/acc)\b", t): return None
            if not re.search(BASKET_EURO_CUPS_REGEX, t) and (re.search(SERBIA_BASKET_REGEX, t) or re.search(GREEK_BASKET_REGEX, t) or re.search(TURKISH_BASKET_REGEX, t) or re.search(POLAND_BASKET_REGEX, t) or paese in ("Polonia", "Turchia")): return None
            if (paese == "Portogallo" or re.search(PT_BASKET_REGEX, t)) and not re.search(r"\b(?:nba|eurolega|euroleague|eurocup|acb|endesa|fiba|champions\s+league|mondiali|europei)\b", t): return None
        elif sport_name == "Golf" and re.search(r"\b(?:vw|volkswagen|tuning|schraubersoap|gti|tdi|automobil\w*|mini-?golf|minigolf|challenge)\b", t): return None
        elif sport_name == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, t): return None
        elif sport_name == "Pallanuoto" and not re.search(ITALIAN_WATERPOLO_REGEX, t): return None
        elif sport_name == "Pallamano" and not re.search(HANDBALL_EURO_REGEX, t): return None
        elif sport_name == "Pallavolo":
            if re.search(BR_VOLLEY_MASC_REGEX, t) or re.search(r"\bserie\s*b(?:kt)?\b", t): return None
            if paese == "Brasile YouTube" and not re.search(r"\b(?:champions|cev|vnl|mondial\w*|mundial\w*|world\s+cup|olimp|sul-americano|superliga\s+feminin\w*|v[ôo]lei\s+feminin\w*|copa\s+brasil\s+feminin\w*)\b", t): return None
            if (paese == "Portogallo" or paese == "Polonia" or re.search(POLAND_VOLLEY_REGEX, t)) and not re.search(r"\b(?:champions\s+league|cev|vnl|world\s+cup|mondiali|world\s+championship|europei|club\s+world)\b", t): return None
        elif re.search(r"\bserie\s*b(?:kt)?\b", t): return None
        return sport_name

    if cl:
        for sport, patterns in REGOLE_SPORT:
            if sport != "Calcio" and any(re.search(pat, cl) for pat in patterns):
                res = valida_sport(sport)
                if res is not None: return res

    for sport, patterns in REGOLE_SPORT:
        if any(re.search(pat, tl) for pat in patterns):
            res = valida_sport(sport)
            if res is not None: return res
    if cl:
        for sport, patterns in REGOLE_SPORT:
            if any(re.search(pat, tl_with_cats) for pat in patterns):
                res = valida_sport(sport)
                if res is not None: return res
    if canale_solo_sport and re.search(r"(\bx\b|vs\.?|×|\s-\s|\s–\s|\s—\s|\s·\s|\s@\s|\s/\s|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}-[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,})", tl):
        if re.search(r"\bserie\s*b(?:kt)?\b", t) or re.search(BASKET_FEMMINILE_REGEX, t): return None
        return "Match Sconosciuto"
    return None
