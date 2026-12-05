
import re
from datetime import datetime, timedelta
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
ALMATY_TZ = ZoneInfo("Asia/Almaty")
BAKU_TZ = ZoneInfo("Asia/Baku")
MACAU_TZ = ZoneInfo("Asia/Macau")
BUCHAREST_TZ = ZoneInfo("Europe/Bucharest")
LISBON_TZ = ZoneInfo("Europe/Lisbon")
TIRANE_TZ = ZoneInfo("Europe/Tirane")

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


PAESI_TV = {
    "Italia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
        "canali": {
            "Rai 1": {"alias": ["rai 1", "rai1", "rai 1 hd"], "link": "https://www.raiplay.it/dirette/rai1", "tipo": "free"},
            "Rai 2": {"alias": ["rai 2", "rai2", "rai 2 hd"], "link": "https://www.raiplay.it/dirette/rai2", "tipo": "free"},
            "Rai 3": {"alias": ["rai 3", "rai3", "rai 3 hd"], "link": "https://www.raiplay.it/dirette/rai3", "tipo": "free"},
            "Rai Sport": {"alias": ["rai sport", "raisport", "rai sport hd"], "link": "https://www.raiplay.it/dirette/raisport", "sport_only": True, "tipo": "free"},
            "Canale 5": {"alias": ["canale 5", "canale5", "canale 5 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", "tipo": "free"},
            "Italia 1": {"alias": ["italia 1", "italia1", "italia 1 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", "tipo": "free"},
            "20 Mediaset": {"alias": ["20 mediaset", "20mediaset", "20", "venti", "20 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", "tipo": "free"},
            "TV8": {"alias": ["tv8", "tv 8", "tv8 hd"], "link": "https://tv8.it/streaming", "tipo": "free"},
            "Cielo": {"alias": ["cielo", "cielo hd"], "link": "https://www.cielotv.it/streaming.html", "tipo": "free"},
            "Nove": {"alias": ["nove", "nove hd"], "link": "https://www.nove.tv/", "tipo": "free"},
            "DMAX": {"alias": ["dmax", "dmax hd"], "link": "https://dmax.it/", "tipo": "free"},
            "SuperTennis": {"alias": ["supertennis", "super tennis", "supertennis hd"], "link": "https://www.supertennis.tv/", "sport_only": True, "tipo": "free"},
            "Sportitalia": {"alias": ["sportitalia", "sport italia", "sportitalia hd"], "link": "https://www.sportitalia.it/", "sport_only": True, "tipo": "free"},
            "SoloCalcio": {"alias": ["solocalcio", "solo calcio", "sportitalia solocalcio"], "link": "https://www.sportitalia.it/", "sport_only": True, "tipo": "free"},
            "Sky Sport Uno": {"ids": ["sky.sport.uno.it"], "alias": ["sky sport uno", "sky sport uno hd", "sky sport 1"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Calcio": {"ids": ["sky.sport.calcio.it"], "alias": ["sky sport calcio", "sky sport calcio hd", "sky sport serie a"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport F1": {"ids": ["sky.sport.f1.it"], "alias": ["sky sport f1", "sky sport f1 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport MotoGP": {"ids": ["sky.sport.motogp.it"], "alias": ["sky sport motogp", "sky sport motogp hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Tennis": {"ids": ["sky.sport.tennis.it"], "alias": ["sky sport tennis", "sky sport tennis hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Arena": {"ids": ["sky.sport.arena.it"], "alias": ["sky sport arena", "sky sport arena hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Basket": {"ids": ["sky.sport.basket.it"], "alias": ["sky sport basket", "sky sport basket hd", "sky sport nba"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Max": {"ids": ["sky.sport.max.it"], "alias": ["sky sport max", "sky sport max hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Mix": {"ids": ["sky.sport.mix.it"], "alias": ["sky sport mix", "sky sport mix hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Golf": {"ids": ["sky.sport.golf.it"], "alias": ["sky sport golf", "sky sport golf hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 251": {"ids": ["sky.sport..251.it", "sky.sport.251.it"], "alias": ["sky sport 251", "sky sport 251 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 252": {"ids": ["sky.sport..252.it", "sky.sport.252.it"], "alias": ["sky sport 252", "sky sport 252 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 253": {"ids": ["sky.sport..253.it", "sky.sport.253.it"], "alias": ["sky sport 253", "sky sport 253 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 254": {"ids": ["sky.sport..254.it", "sky.sport.254.it"], "alias": ["sky sport 254", "sky sport 254 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 255": {"ids": ["sky.sport..255.it", "sky.sport.255.it"], "alias": ["sky sport 255", "sky sport 255 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 256": {"ids": ["sky.sport..256.it", "sky.sport.256.it"], "alias": ["sky sport 256", "sky sport 256 hd"], "link": "https://sport.sky.it/", "sport_only": True, "tipo": "pay"},
            "Eurosport 1 IT": {"ids": ["eurosport.italia.it", "eurosport.1.it"], "alias": ["eurosport 1", "eurosport 1 hd", "eurosport 1 italia"], "link": "https://www.discoveryplus.com/it/sport", "sport_only": True, "tipo": "pay"},
            "Eurosport 2 IT": {"ids": ["eurosport.2.italia.it", "eurosport.2.it"], "alias": ["eurosport 2", "eurosport 2 hd", "eurosport 2 italia"], "link": "https://www.discoveryplus.com/it/sport", "sport_only": True, "tipo": "pay"},
            "DAZN 1 IT": {"ids": ["dazn.1.it.it", "dazn.1.it"], "alias": ["dazn 1", "dazn 1 hd", "zona dazn"], "link": "https://www.dazn.com/it-IT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 2 IT": {"ids": ["dazn.2.it.it", "dazn.2.it"], "alias": ["dazn 2", "dazn 2 hd", "zona dazn 2"], "link": "https://www.dazn.com/it-IT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 3 IT": {"ids": ["dazn.3.it.it", "dazn.3.it", "dazn3.it"], "alias": ["dazn 3", "dazn 3 hd", "zona dazn 3"], "link": "https://www.dazn.com/it-IT/home", "sport_only": True, "tipo": "pay"},
        },
    },
    "Germania": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz",
        "canali": {
            "Das Erste": {"alias": ["das erste", "das erste hd", "ard"], "link": "https://www.ardmediathek.de/live", "tipo": "free"},
            "ZDF": {"alias": ["zdf", "zdf hd"], "link": "https://www.zdf.de/live-tv", "tipo": "free"},
            "RTL": {"alias": ["rtl", "rtl hd", "rtl television"], "link": "https://www.rtl.de/", "tipo": "free"},
            "Nitro": {"alias": ["nitro", "nitro hd", "rtl nitro"], "link": "https://www.rtl.de/", "tipo": "free"},
            "ProSieben": {"alias": ["prosieben", "prosieben hd", "pro7"], "link": "https://www.prosieben.de/", "tipo": "free"},
            "ProSieben MAXX": {"alias": ["prosieben maxx", "prosieben maxx hd", "pro7 maxx"], "link": "https://www.ran.de/", "tipo": "free"},
            "Sat.1": {"alias": ["sat.1", "sat 1", "sat1", "sat.1 hd"], "link": "https://www.ran.de/", "tipo": "free"},
            "Sport1": {"alias": ["sport1", "sport 1", "sport1 hd"], "link": "https://www.sport1.de/tv-programm", "sport_only": True, "tipo": "free"},
            "DF1": {"alias": ["df1", "df1 hd"], "link": "https://df1.de/", "tipo": "free"},
            "Eurosport 1 DE": {"alias": ["eurosport 1", "eurosport 1 hd", "eurosport1"], "link": "https://www.eurosport.de/", "sport_only": True, "tipo": "free"},
            "Eurosport 2 DE": {"alias": ["eurosport 2", "eurosport 2 hd", "eurosport2"], "link": "https://www.eurosport.de/", "sport_only": True, "tipo": "pay"},
            "DAZN 1 DE": {"ids": ["dazn.1.de"], "alias": ["dazn 1", "dazn 1 hd", "dazn 1 bar", "dazn1"], "link": "https://www.dazn.com/de-DE/home", "sport_only": True, "tipo": "pay"},
            "DAZN 2 DE": {"ids": ["dazn.2.de"], "alias": ["dazn 2", "dazn 2 hd", "dazn 2 bar", "dazn2"], "link": "https://www.dazn.com/de-DE/home", "sport_only": True, "tipo": "pay"},
            "Sportdigital": {"alias": ["sportdigital", "sportdigital fussball", "sportdigital1+", "sportdigital1+ hd"], "link": "https://www.sportdigital.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Bundesliga": {"alias": ["sky sport bundesliga", "sky sport bundesliga hd", "sky sport bundesliga uhd", "sky sport bundesliga 1", "sky sport bundesliga 1 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Bundesliga 2": {"alias": ["sky sport bundesliga 2", "sky sport bundesliga 2 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Bundesliga 3": {"alias": ["sky sport bundesliga 3", "sky sport bundesliga 3 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Bundesliga 4": {"alias": ["sky sport bundesliga 4", "sky sport bundesliga 4 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Bundesliga 5": {"alias": ["sky sport bundesliga 5", "sky sport bundesliga 5 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Top Event": {"alias": ["sky sport top event", "sky sport top event hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Premier League": {"alias": ["sky sport premier league", "sky sport premier league hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport F1 DE": {"alias": ["sky sport f1", "sky sport f1 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Tennis DE": {"alias": ["sky sport tennis", "sky sport tennis hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport Mix DE": {"alias": ["sky sport mix", "sky sport mix hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 1 DE": {"alias": ["sky sport 1", "sky sport 1 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 2 DE": {"alias": ["sky sport 2", "sky sport 2 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
            "Sky Sport 3 DE": {"alias": ["sky sport 3", "sky sport 3 hd"], "link": "https://www.skysport.de/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Francia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FR1.xml.gz",
        "canali": {
            "TF1": {"ids": ["tf1.fr"], "alias": ["tf1", "tf1 hd"], "link": "https://www.tf1.fr/tf1/direct", "tipo": "free"},
            "France 2": {"ids": ["france.2.fr", "france.2..fr"], "alias": ["france 2", "france 2 hd"], "link": "https://www.france.tv/france-2/direct.html", "tipo": "free"},
            "France 3": {"ids": ["france.3.fr", "france.3..fr"], "alias": ["france 3", "france 3 hd"], "link": "https://www.france.tv/france-3/direct.html", "tipo": "free"},
            "France 4": {"ids": ["france.4.fr", "france.4..fr"], "alias": ["france 4", "france 4 hd"], "link": "https://www.france.tv/france-4/direct.html", "tipo": "free"},
            "M6": {"ids": ["m6.fr"], "alias": ["m6", "m6 hd"], "link": "https://www.m6.fr/", "tipo": "free"},
            "W9": {"ids": ["w9.fr"], "alias": ["w9", "w9 hd"], "link": "https://www.m6.fr/w9", "tipo": "free"},
            "L'Équipe": {"ids": ["lequipe.fr", "l'equipe.fr", "la.chaine.l'équipe.fr"], "alias": ["l'équipe", "l'equipe", "la chaîne l'équipe", "la chaine l'equipe", "lequipe"], "link": "https://www.lequipe.fr/tv/", "sport_only": True, "tipo": "free"},
            "Canal+": {"ids": ["canal+.fr", "canal.plus.fr"], "alias": ["canal+", "canal+ hd", "canal plus"], "link": "https://www.canalplus.com/", "tipo": "pay"},
            "Canal+ Sport": {"ids": ["canal+.sport.fr", "canal+sport.fr", "canal.sport.fr"], "alias": ["canal+ sport", "canal+ sport hd"], "link": "https://www.canalplus.com/sport/", "sport_only": True, "tipo": "pay"},
            "Canal+ Foot": {"ids": ["canal+.foot.fr", "canal+foot.fr", "canal.foot.fr"], "alias": ["canal+ foot", "canal+ foot hd"], "link": "https://www.canalplus.com/sport/", "sport_only": True, "tipo": "pay"},
            "Canal+ Sport 360": {"ids": ["canal+.sport.360.fr", "canal+sport360.fr"], "alias": ["canal+ sport 360", "canal+ sport360"], "link": "https://www.canalplus.com/sport/", "sport_only": True, "tipo": "pay"},
            **{
                f"Canal+ Live {i}": {"ids": [f"canal+live.{i}.fr"], "alias": [f"canal+ live {i}", f"canal+live {i}"], "link": "https://www.canalplus.com/sport/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 11)
            },
            "beIN SPORTS 1 FR": {"ids": ["bein.sports.1.fr"], "alias": ["bein sports 1", "bein sports 1 hd", "bein sport 1"], "link": "https://www.beinsports.com/fr-fr", "sport_only": True, "tipo": "pay"},
            "beIN SPORTS 2 FR": {"ids": ["bein.sports.2.fr"], "alias": ["bein sports 2", "bein sports 2 hd", "bein sport 2"], "link": "https://www.beinsports.com/fr-fr", "sport_only": True, "tipo": "pay"},
            "beIN SPORTS 3 FR": {"ids": ["bein.sports.3.fr"], "alias": ["bein sports 3", "bein sports 3 hd", "bein sport 3"], "link": "https://www.beinsports.com/fr-fr", "sport_only": True, "tipo": "pay"},
            **{
                f"beIN SPORTS MAX {i}": {"ids": [f"bein.sports.max.{i}.fr"], "alias": [f"bein sports max {i}", f"bein max {i}", f"bein sports max {i} hd"], "link": "https://www.beinsports.com/fr-fr", "sport_only": True, "tipo": "pay"}
                for i in range(4, 11)
            },
            "RMC Sport 1": {"ids": ["rmc.sport.1.fr"], "alias": ["rmc sport 1", "rmc sport 1 hd"], "link": "https://rmcsport.bfmtv.com/", "sport_only": True, "tipo": "pay"},
            "RMC Sport 2": {"ids": ["rmc.sport.live.2.fr", "rmc.sport.2.fr"], "alias": ["rmc sport 2", "rmc sport 2 hd", "rmc sport live 2"], "link": "https://rmcsport.bfmtv.com/", "sport_only": True, "tipo": "pay"},
            "Eurosport 1 FR": {"ids": ["eurosport.1.fr", "eurosport.1..fr"], "alias": ["eurosport 1", "eurosport 1 france", "eurosport 1 hd"], "link": "https://www.eurosport.fr/", "sport_only": True, "tipo": "pay"},
            "Eurosport 2 FR": {"ids": ["eurosport.2.fr", "eurosport.2..fr"], "alias": ["eurosport 2", "eurosport 2 france", "eurosport 2 hd"], "link": "https://www.eurosport.fr/", "sport_only": True, "tipo": "pay"},
            "DAZN 1 FR": {"ids": ["dazn.1.fr"], "alias": ["dazn 1", "dazn 1 hd", "dazn 1 fr"], "link": "https://www.dazn.com/fr-FR/home", "sport_only": True, "tipo": "pay"},
            "Ligue 1+": {"ids": ["ligue.1+.fr", "ligue1+.fr", "ligue.1.plus.fr"], "alias": ["ligue 1+", "ligue 1 plus", "ligue1+"], "link": "https://www.ligue1plus.fr/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Inghilterra": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz",
        "canali": {
            "BBC One": {"alias": ["bbc one", "bbc one hd", "bbc 1"], "link": "https://www.bbc.co.uk/iplayer/live/bbcone", "tipo": "free"},
            "BBC Two": {"alias": ["bbc two", "bbc two hd", "bbc 2"], "link": "https://www.bbc.co.uk/iplayer/live/bbctwo", "tipo": "free"},
            "BBC Three": {"alias": ["bbc three", "bbc three hd", "bbc 3"], "link": "https://www.bbc.co.uk/iplayer/live/bbcthree", "tipo": "free"},
            "BBC Four": {"alias": ["bbc four", "bbc four hd", "bbc 4"], "link": "https://www.bbc.co.uk/iplayer/live/bbcfour", "tipo": "free"},
            "BBC Scotland": {"alias": ["bbc scotland", "bbc scotland hd"], "link": "https://www.bbc.co.uk/iplayer/live/bbcscotland", "tipo": "free"},
            "BBC Alba": {"alias": ["bbc alba", "bbc alba hd"], "link": "https://www.bbc.co.uk/iplayer/live/bbcalba", "tipo": "free"},
            "ITV1": {"alias": ["itv1", "itv 1", "itv1 hd", "itv"], "link": "https://www.itv.com/", "tipo": "free"},
            "ITV4": {"alias": ["itv4", "itv 4", "itv4 hd"], "link": "https://www.itv.com/", "tipo": "free"},
            "Channel 4": {"alias": ["channel 4", "channel 4 hd"], "link": "https://www.channel4.com/", "tipo": "free"},
            "Channel 5": {"alias": ["channel 5", "channel 5 hd"], "link": "https://www.channel5.com/", "tipo": "free"},
            "S4C": {"alias": ["s4c", "s4c hd"], "link": "https://www.s4c.cymru/clic/", "tipo": "free"},
            "Sky Sports Main Event": {"alias": ["sky sports main event", "sky sports main event hd", "sky sports me"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Premier League": {"alias": ["sky sports premier league", "sky sports premier league hd", "sky sports pl"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Football": {"alias": ["sky sports football", "sky sports football hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports F1": {"alias": ["sky sports f1", "sky sports f1 hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Tennis": {"alias": ["sky sports tennis", "sky sports tennis hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Action": {"alias": ["sky sports action", "sky sports action hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Arena": {"alias": ["sky sports arena", "sky sports arena hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports Mix": {"alias": ["sky sports mix", "sky sports mix hd"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "Sky Sports+": {"alias": ["sky sports+", "sky sports plus"], "link": "https://www.skysports.com/", "sport_only": True, "tipo": "pay"},
            "TNT Sports 1": {"alias": ["tnt sports 1", "tnt sports 1 hd"], "link": "https://www.tntsports.co.uk/", "sport_only": True, "tipo": "pay"},
            "TNT Sports 2": {"alias": ["tnt sports 2", "tnt sports 2 hd"], "link": "https://www.tntsports.co.uk/", "sport_only": True, "tipo": "pay"},
            "TNT Sports 3": {"alias": ["tnt sports 3", "tnt sports 3 hd"], "link": "https://www.tntsports.co.uk/", "sport_only": True, "tipo": "pay"},
            "TNT Sports 4": {"alias": ["tnt sports 4", "tnt sports 4 hd"], "link": "https://www.tntsports.co.uk/", "sport_only": True, "tipo": "pay"},
            "Premier Sports 1": {"alias": ["premier sports 1", "premier sports 1 hd"], "link": "https://www.premiersports.com/", "sport_only": True, "tipo": "pay"},
            "Premier Sports 2": {"alias": ["premier sports 2", "premier sports 2 hd"], "link": "https://www.premiersports.com/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Spagna": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz",
        "canali": {
            "DAZN 1 ES": {"ids": ["dazn.1.es", "dazn.1.bar.es"], "alias": ["dazn 1", "dazn 1 hd", "dazn 1 es"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN 2 ES": {"ids": ["dazn.2.es", "dazn.2.bar.es"], "alias": ["dazn 2", "dazn 2 hd", "dazn 2 es"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN 3 ES": {"ids": ["dazn.3.es"], "alias": ["dazn 3", "dazn 3 hd", "dazn 3 es"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN 4 ES": {"ids": ["dazn.4.es"], "alias": ["dazn 4", "dazn 4 hd", "dazn 4 es"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN F1 ES": {"ids": ["dazn.f1.es"], "alias": ["dazn f1", "dazn f1 hd"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN LaLiga": {"ids": ["dazn.laliga.es"], "alias": ["dazn laliga", "dazn laliga hd"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
            "DAZN LaLiga 2": {"ids": ["dazn.laliga.2.es"], "alias": ["dazn laliga 2", "dazn laliga 2 hd"], "link": "https://www.dazn.com/es-ES/home", "sport_only": True, "tipo": "pay"},
        },
    },
    "USA": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_US2.xml.gz",
        "canali": {
            "CBS Sports Golazo": {"ids": ["cbs.sports.golazo.network.us2"], "alias": ["cbs sports golazo network", "cbs sports golazo", "golazo network"], "link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "sport_only": True, "tipo": "free"},
            "beIN SPORTS XTRA": {"ids": ["bein.sports.xtra.us2", "bein.sports.xtra.plex"], "alias": ["bein sports xtra", "bein sports xtra hd", "bein sports xtra en espanol"], "link": "https://www.beinsports.com/en-us/bein-sports-xtra", "sport_only": True, "tipo": "free"},
            "Telemundo": {"ids": ["telemundo.east.us2", "telemundo.us2", "telemundo.(east).us2", "wnju.us2", "kveu.us2"], "alias": ["telemundo", "telemundo east", "telemundo hd", "telemundo network"], "link": "https://www.telemundodeportes.com/", "tipo": "free"},
            "Univision": {"ids": ["univision.east.us2", "univision.us2"], "alias": ["univision", "univision east", "univision hd"], "link": "https://www.univision.com/", "tipo": "free"},
            "UniMás": {"ids": ["unimas.east.us2", "unimas.us2"], "alias": ["unimas", "unimás", "unimas east"], "link": "https://www.univision.com/", "tipo": "free"},
            "TUDN": {"ids": ["tudn.us2", "tudn.hd.us2", "tudn.east.us2"], "alias": ["tudn", "tudn hd", "tudn usa", "univision deportes"], "link": "https://www.tudn.com/", "sport_only": True, "tipo": "pay"},
            "FOX": {"alias": ["fox", "fox east", "fox network", "fox hd"], "link": "https://www.foxsports.com/", "tipo": "free"},
            "CBS": {"alias": ["cbs", "cbs east", "cbs network", "cbs hd"], "link": "https://www.cbssports.com/", "tipo": "free"},
            "NBC": {"alias": ["nbc", "nbc east", "nbc network", "nbc hd"], "link": "https://www.nbcsports.com/", "tipo": "free"},
            "ABC": {"alias": ["abc", "abc east", "abc network", "abc hd"], "link": "https://abc.com/", "tipo": "free"},
            "The CW": {"ids": ["cw.us2", "the.cw.us2"], "alias": ["the cw", "cw", "cw network"], "link": "https://www.cwtv.com/", "tipo": "free"},
            "ESPN": {"alias": ["espn", "espn hd", "espn east"], "link": "https://www.espn.com/watch/", "sport_only": True, "tipo": "pay"},
            "ESPN2": {"alias": ["espn2", "espn 2", "espn2 hd"], "link": "https://www.espn.com/watch/", "sport_only": True, "tipo": "pay"},
            "ESPNU": {"alias": ["espnu", "espn u"], "link": "https://www.espn.com/watch/", "sport_only": True, "tipo": "pay"},
            "ESPNews": {"alias": ["espnews", "espn news"], "link": "https://www.espn.com/watch/", "sport_only": True, "tipo": "pay"},
            "ESPN Deportes": {"alias": ["espn deportes", "espn deportes hd"], "link": "https://www.espn.com/watch/", "sport_only": True, "tipo": "pay"},
            "FS1": {"alias": ["fs1", "fox sports 1", "fs1 hd"], "link": "https://www.foxsports.com/", "sport_only": True, "tipo": "pay"},
            "FS2": {"alias": ["fs2", "fox sports 2", "fs2 hd"], "link": "https://www.foxsports.com/", "sport_only": True, "tipo": "pay"},
            "CBS Sports Network": {"alias": ["cbs sports network", "cbssn", "cbs sports net"], "link": "https://www.cbssports.com/", "sport_only": True, "tipo": "pay"},
            "USA Network": {"alias": ["usa network", "usa", "usa hd"], "link": "https://www.usanetwork.com/", "tipo": "pay"},
            "CNBC": {"alias": ["cnbc", "cnbc hd"], "link": "https://www.nbcsports.com/", "tipo": "pay"},
            "TNT": {"alias": ["tnt", "tnt east", "tnt hd"], "link": "https://www.tntdrama.com/", "tipo": "pay"},
            "TBS": {"alias": ["tbs", "tbs east", "tbs hd"], "link": "https://www.tbs.com/", "tipo": "pay"},
            "truTV": {"alias": ["trutv", "tru tv", "trutv hd"], "link": "https://www.trutv.com/", "tipo": "pay"},
            "NBA TV": {"alias": ["nba tv", "nbatv", "nba tv hd"], "link": "https://www.nba.com/watch/nbatv", "sport_only": True, "tipo": "pay"},
            "NFL Network": {"alias": ["nfl network", "nfl net", "nfl network hd"], "link": "https://www.nfl.com/network/", "sport_only": True, "tipo": "pay"},
            "MLB Network": {"alias": ["mlb network", "mlb net"], "link": "https://www.mlb.com/network", "sport_only": True, "tipo": "pay"},
            "NHL Network": {"alias": ["nhl network", "nhl net"], "link": "https://www.nhl.com/info/nhl-network", "sport_only": True, "tipo": "pay"},
            "NBC Universo": {"alias": ["universo", "nbc universo", "universo east"], "link": "https://www.nbcuniverso.com/", "tipo": "pay"},
        },
    },
    "Brasile (Extra)": {
        "paese_label": "Brasile",
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BR2.xml.gz",
        "canali": {
            "TV Globo": {"alias": ["globo", "tv globo", "rede globo", "globo sp", "globo rj", "globo hd"], "link": "https://globoplay.globo.com/", "tipo": "free"},
            "SBT": {"alias": ["sbt", "sbt hd", "sbt sp", "sbt rj"], "link": "https://www.sbt.com.br/ao-vivo", "tipo": "free"},
            "Record": {"alias": ["record", "record tv", "tv record", "record sp", "record rj"], "link": "https://www.playplus.com/", "tipo": "free"},
            "Band": {"alias": ["band", "band tv", "bandeirantes", "tv bandeirantes", "band sp"], "link": "https://www.band.uol.com.br/ao-vivo", "tipo": "free"},
            "Premiere": {"alias": ["premiere", "premiere clubes", "premiere 1"], "link": "https://premiere.globo.com/", "sport_only": True, "tipo": "pay"},
            "Premiere 2": {"alias": ["premiere 2"], "link": "https://premiere.globo.com/", "sport_only": True, "tipo": "pay"},
            "Premiere 3": {"alias": ["premiere 3"], "link": "https://premiere.globo.com/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Svizzera": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
        "canali": {
            "RSI La 1": {"ids": ["rsi.la.1.ch"], "alias": ["rsi la 1", "rsi la1", "rsi la 1 hd"], "link": "https://www.rsi.ch/play/tv", "tipo": "free"},
            "RSI La 2": {"ids": ["rsi.la.2.ch"], "alias": ["rsi la 2", "rsi la2", "rsi la 2 hd"], "link": "https://www.rsi.ch/play/tv", "tipo": "free"},
        },
    },
    "Austria": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AT1.xml.gz",
        "canali": {
            "ServusTV": {"ids": ["servus.tv.at", "servustv.at"], "alias": ["servustv", "servus tv", "servustv österreich", "servustv hd"], "link": "https://www.servustv.com/sport/", "tipo": "free"},
            "ORF 1": {"ids": ["orf.1.at", "orf1.at", "orf.1.hd.at"], "alias": ["orf 1", "orf1", "orf 1 hd", "orf eins", "orf eins hd"], "link": "https://on.orf.at/live", "tipo": "free"},
            "ORF SPORT +": {"ids": ["orf.sport.at", "orf.sport+.at", "orfsport.at", "orf.sport.plus.at"], "alias": ["orf sport +", "orf sport+", "orf sport plus", "orf sport + hd"], "link": "https://on.orf.at/live", "sport_only": True, "tipo": "free"},
        },
    },
    "Belgio": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BE2.xml.gz",
        "canali": {
            "Tipik": {"ids": ["tipik.be"], "alias": ["tipik", "tipik hd", "rtbf tipik", "la deux"], "link": "https://auvio.rtbf.be/chaine/tipik", "tipo": "free"},
            "VRT Canvas": {"ids": ["canvas.be", "vrt.canvas.be"], "alias": ["canvas", "vrt canvas", "canvas hd", "vrt 2"], "link": "https://www.vrt.be/vrtmax/kanalen/vrt-canvas/", "tipo": "free"},
        },
    },
    "Romania": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RO1.xml.gz",
        "canali": {
            "Digi Sport 1": {"ids": ["digi.sport.1.hd.ro", "digi.sport.1.ro"], "alias": ["digi sport 1", "digi sport 1 hd"], "link": "https://www.digisport.ro/live/digisport-1", "sport_only": True, "tipo": "pay"},
            "Digi Sport 2": {"ids": ["digi.sport.2.hd.ro", "digi.sport.2.ro"], "alias": ["digi sport 2", "digi sport 2 hd"], "link": "https://www.digisport.ro/live/digisport-2", "sport_only": True, "tipo": "pay"},
            "Digi Sport 3": {"ids": ["digi.sport.3.hd.ro", "digi.sport.3.ro"], "alias": ["digi sport 3", "digi sport 3 hd"], "link": "https://www.digisport.ro/live/digisport-3", "sport_only": True, "tipo": "pay"},
            "Digi Sport 4": {"ids": ["digi.sport.4.hd.ro", "digi.sport.4.ro"], "alias": ["digi sport 4", "digi sport 4 hd"], "link": "https://www.digisport.ro/live/digisport-4", "sport_only": True, "tipo": "pay"},
            "Prima Sport 1": {"ids": ["prima.sport.1.hd.ro", "prima.sport.1.ro"], "alias": ["prima sport 1", "prima sport 1 hd"], "link": "https://www.primaplay.ro/", "sport_only": True, "tipo": "pay"},
            "Prima Sport 2": {"ids": ["prima.sport.2.hd.ro", "prima.sport.2.ro"], "alias": ["prima sport 2", "prima sport 2 hd"], "link": "https://www.primaplay.ro/", "sport_only": True, "tipo": "pay"},
            "Prima Sport 3": {"ids": ["prima.sport.3.hd.ro", "prima.sport.3.ro"], "alias": ["prima sport 3", "prima sport 3 hd"], "link": "https://www.primaplay.ro/", "sport_only": True, "tipo": "pay"},
            "Prima Sport 4": {"ids": ["prima.sport.4.hd.ro", "prima.sport.4.ro"], "alias": ["prima sport 4", "prima sport 4 hd"], "link": "https://www.primaplay.ro/", "sport_only": True, "tipo": "pay"},
            "Prima Sport 5": {"ids": ["prima.sport.5.hd.ro", "prima.sport.5.ro"], "alias": ["prima sport 5", "prima sport 5 hd"], "link": "https://www.primaplay.ro/", "sport_only": True, "tipo": "pay"},
            "TV5MONDE Europe": {"ids": ["tv5.monde.europe.ro", "tv5monde.europe.ro"], "alias": ["tv5monde europe", "tv5 monde europe", "tv5monde"], "link": "https://www.tv5monde.com/", "paese_override": "Europa", "tipo": "free"},
        },
    },
    "Portogallo": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PT1.xml.gz",
        "canali": {
            "DAZN 1 PT": {"ids": ["dazn.1.pt", "dazn.1.hd.pt"], "alias": ["dazn 1", "dazn 1 hd", "dazn 1 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 2 PT": {"ids": ["dazn.2.pt", "dazn.2.hd.pt"], "alias": ["dazn 2", "dazn 2 hd", "dazn 2 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 3 PT": {"ids": ["dazn.3.pt", "dazn.3.hd.pt"], "alias": ["dazn 3", "dazn 3 hd", "dazn 3 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 4 PT": {"ids": ["dazn.4.pt", "dazn.4.hd.pt"], "alias": ["dazn 4", "dazn 4 hd", "dazn 4 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True, "tipo": "pay"},
            "DAZN 5 PT": {"ids": ["dazn.5.pt", "dazn.5.hd.pt"], "alias": ["dazn 5", "dazn 5 hd", "dazn 5 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True, "tipo": "pay"},
        },
    },
    "Grecia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_GR1.xml.gz",
        "canali": {
            "ANT1": {"ids": ["ant1.gr", "ant1.hd.gr"], "alias": ["ant1", "ant1 hd", "αντ1"], "link": "https://www.antenna.gr/live", "tipo": "free"},
            "RIK 2": {"ids": ["rik.2.gr"], "alias": ["rik 2", "rik2", "ρικ 2", "ρικ2"], "link": "https://tv.rik.cy/live-tv/rik-2/", "paese_override": "Cipro", "tipo": "free"},
        },
    },
    "Turchia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "canali": {
            "TRT Spor": {"ids": ["trt.spor.hd.tr", "trt.spor.tr", "trtspor.tr"], "alias": ["trt spor", "trt spor hd"], "link": "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "sport_only": True, "tipo": "free"},
            "TRT Spor Yıldız": {"ids": ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr", "trtsporyildiz.tr"], "alias": ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], "link": "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "sport_only": True, "tipo": "free"},
        },
    },
    "Rep. Ceca": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
        "canali": {
            "Sport 1 CZ": {"ids": ["sport1.cz", "sport.1.cz", "sport1.hd.cz"], "alias": ["sport 1", "sport1", "sport 1 hd", "sport1 hd", "sport 1 cz"], "link": "https://www.sport1tv.cz/", "sport_only": True, "tipo": "pay"},
            "Sport 2 CZ": {"ids": ["sport2.cz", "sport.2.cz", "sport2.hd.cz"], "alias": ["sport 2", "sport2", "sport 2 hd", "sport2 hd", "sport 2 cz"], "link": "https://www.sport1tv.cz/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Ungheria": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HU1.xml.gz",
        "canali": {
            "Sport 1 HU": {"ids": ["sport1.hu", "sport.1.hu", "sport1.hd.hu"], "alias": ["sport 1", "sport1", "sport 1 hd", "sport1 hd", "sport1 hu"], "link": "https://www.sport1tv.hu/", "sport_only": True, "tipo": "pay"},
            "Sport 2 HU": {"ids": ["sport2.hu", "sport.2.hu", "sport2.hd.hu"], "alias": ["sport 2", "sport2", "sport 2 hd", "sport2 hd", "sport2 hu"], "link": "https://www.sport1tv.hu/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Serbia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz",
        "canali": {
            **{
                f"Arena Premium {i} RS": {"ids": [f"arena.premium.{i}.hd.(rs).rs", f"arena.premium.{i}.rs"], "alias": [f"arena premium {i}", f"arena premium {i} hd"], "link": "https://www.tvarenasport.com/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 6)
            },
            **{
                f"Arena Sport {i} RS": {"ids": [f"arena.sport.{i}.hd.(rs).rs", f"arena.sport.{i}.rs"], "alias": [f"arena sport {i}", f"arena sport {i} hd"], "link": "https://www.tvarenasport.com/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 11)
            },
            "Arena Fight RS": {"ids": ["arena.fight.hd.(rs).rs", "arena.fight.rs"], "alias": ["arena fight", "arena fight hd"], "link": "https://www.tvarenasport.com/", "sport_only": True, "tipo": "pay"},
            "Arena Tenis RS": {"ids": ["arena.tenis.rs"], "alias": ["arena tenis"], "link": "https://www.tvarenasport.com/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Croazia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz",
        "canali": {
            **{
                f"Arena Sport {i} HR": {"ids": [f"arena.sport.{i}.hd.hr", f"arena.sport.{i}.hr"], "alias": [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} hr"], "link": "https://www.tvarenasport.hr/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 11)
            },
            "Arena Fight HR": {"ids": ["arena.fight.hd.hr", "arena.fight.hr"], "alias": ["arena fight", "arena fight hd", "arena fight hr"], "link": "https://www.tvarenasport.hr/", "sport_only": True, "tipo": "pay"},
        },
    },
    "Bosnia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BA1.xml.gz",
        "canali": {
            **{
                f"Arena Premium {i} BA": {"ids": [f"arena.premium.{i}.hd.(bih).ba", f"arena.premium.{i}.(bih).ba", f"arena.premium.{i}.ba"], "alias": [f"arena premium {i}", f"arena premium {i} hd", f"arena premium {i} ba", f"arena premium {i} bh"], "link": "https://www.tvarenasport.ba/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 4)
            },
            **{
                f"Arena Sport {i} BA": {"ids": [f"arena.sport.{i}.hd.(bih).ba", f"arena.sport.{i}.(bih).ba", f"arena.sport.{i}.ba"], "alias": [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} ba", f"arena sport {i} bh", f"arena sport {i} bih"], "link": "https://www.tvarenasport.ba/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 11)
            },
        },
    },
    "Albania": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AL1.xml.gz",
        "canali": {
            **{
                f"SuperSport {i}": {"ids": [f"supersport.{i}.al", f"supersport.{i}.hd.al"], "alias": [f"supersport {i}", f"supersport {i} hd", f"super sport {i}"], "link": "https://www.digitalb.al/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 8)
            },
            **{
                f"Tring Sport {i}": {"ids": [f"tring.sport.{i}.hd.al", f"tring.sport.{i}.al"], "alias": [f"tring sport {i}", f"tring sport {i} hd"], "link": "https://tring.al/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 8)
            },
            **{
                f"Art Sport {i}": {"ids": [f"art.sport.{i}.al", f"artsport.{i}.al", f"art.sport.{i}.ks"], "alias": [f"art sport {i}", f"artsport {i}", f"sport {i} ks"], "link": "https://artmotion.net/", "sport_only": True, "tipo": "pay"}
                for i in range(1, 7)
            },
            "RTSH Sport": {"ids": ["rtsh.sport.al", "rtsh.sport.hd.al"], "alias": ["rtsh sport", "rtsh sport hd"], "link": "https://tvsh.rtsh.al/", "sport_only": True, "tipo": "free"},
        },
    },
}

CANALI_BR_INFO = [
    ("CazéTV (YouTube)", "https://www.youtube.com/@CazeTV", [r"\bcaz[ée]tv\b"]),
    ("GE TV (YouTube)", "https://www.youtube.com/@getv", [r"\bge\s*tv\b"]),
    ("Canal GOAT (YouTube)", "https://www.youtube.com/@canalgoatbr", [r"\bcanal\s*goat\b"]),
    ("Xsports (YouTube)", "https://www.youtube.com/@xsports.brasil", [r"\bx\s*sports\b"]),
    ("SportyNet (YouTube)", "https://www.youtube.com/@SportyNetBrasil", [r"\bsportynet\b"]),
    ("N Sports (YouTube)", "https://www.youtube.com/@NSports", [r"\bn\s*sports\b"]),
    ("Romário TV (YouTube)", "https://www.youtube.com/@RomarioTVoficial", [r"\brom[áa]rio\s*tv\b", r"\btv\s*rom[áa]rio\b"]),
    ("Time Brasil (YouTube)", "https://www.youtube.com/@TimeBrasil", [r"\btime\s*brasil\b"]),
    ("NBA Brasil (YouTube)", "https://www.youtube.com/@nbabrasil", [r"\bnba\s*brasil\b"]),
    ("NBB (YouTube)", "https://www.youtube.com/@NBB", [r"youtube\s*\(nbb\)", r"nbb\s*\(youtube\)", r"youtube\s+do\s+nbb", r"canal\s+do\s+nbb"]),
    ("SBT Sports (YouTube)", "https://www.youtube.com/@SBTSports", [r"\bsbt\s*sports\b", r"youtube.*\bsbt\b"]),
    ("CNN Esportes (YouTube)", "https://www.youtube.com/@cnnesportes", [r"\bcnn\s*esportes?\b"]),
    ("Itatiaia Esporte (YouTube)", "https://www.youtube.com/@itatiaiaesporte", [r"\bitatiaia\s*esportes?\b", r"youtube.*\bitatiaia\b"]),
    ("Desimpedidos (YouTube)", "https://www.youtube.com/@desimpedidos", [r"\bdesimpedidos\b"]),
    ("TNT Sports (YouTube)", "https://www.youtube.com/@TNTSportsBR", [r"tnt\s*sports.*youtube", r"youtube.*tnt\s*sports", r"\btnt\s*sports\s*brasil\b"]),
    ("ESPN Brasil (YouTube)", "https://www.youtube.com/@espnbrasil", [r"espn.*youtube", r"youtube.*espn"]),
    ("Canal GOL Brasil (YouTube)", "https://www.youtube.com/@canalgolbrasil", [r"canal\s*gol\s*br", r"golbrasil\s*youtube"]),
    ("Jovem Pan Esportes (YouTube)", "https://www.youtube.com/@jovempanesportes", [r"\bjovem\s*pan\b.*youtube", r"youtube.*\bjovem\s*pan\b", r"\bjovem\s*pan\s*esportes\b"]),
    ("UOL Esporte (YouTube)", "https://www.youtube.com/@UOLEsporte", [r"\buol\s*esporte\b", r"\buol\b.*youtube", r"youtube.*\buol\b"]),
    ("Esporte na Band (YouTube)", "https://www.youtube.com/@esportenaband", [r"\besporte\s+na\s+band\b"]),
    ("Vôlei Brasil / CBV (YouTube)", "https://www.youtube.com/@voleibrasil", [r"v[ôo]lei\s*brasil", r"canal\s*v[ôo]lei"]),
    ("CONCACAF (YouTube)", "https://www.youtube.com/@concacaf", [r"concacaf.*youtube", r"youtube.*concacaf"]),
]

CANALI_BR_ESCLUSI_REGEX = r"\b(?:metr[óo]poles|fpef|disney\s*\+|sportv|bandsports|band\s+sports)\b"

PAROLE_DA_ESCLUDERE = [
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal",
    "meteo", "previsioni", "teleshopping", "quizshow", "reality", "blab",
    "bienvenue chez les", "admiral quiz", "gimnastica de dimineata",
    "stirile digi sport", "știrile digi sport", "digi gol", "digi show", "digi sport special",
    "fotbal club", "futbol club", "fotbal european", "avancronica", "liga digi sport",
    "superliga show", "fotbal show", "inside serie a", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the big interview",
    "gündem spor", "gundem spor", "gündem futbol", "gundem futbol",
    "aktüel futbol", "aktuel futbol", "ilk baskı", "ilk baski", "dünyadan spor",
    "set sayısı", "hedef süper lig", "avrupa'dan futbol", "maç özel", "maç sonu",
    "rico momento", "nova era", "tragedia heysel", "heysel", "docufilm",
    "welt zu gast", "die tuning profis", "lewis moody", "our future football",
    "playing for our future", "shriners children", "mini-golf", "minigolf",
    "taça das favelas", "taca das favelas", "liga betclic",
    "desporto - rtp antena", "rtp antena 1",
    "najava programa", "sport bez granica", "arena specijal", "zviždaljka", "mi živimo za nogomet",
    "zona zdravog sporta",
    "kilencnyilasok", "konkurrenz durch", "die konkurrenz",
    "further coverage", "coverage from the",
    "sierra canyon", "archbishop stepinac", "spire academy", "hoop hall",
    "comedyserie", "dauerwerbesendung", "storage wars",
    "azərbaycan kinosu", "bədii film", "cizgi serial", "телехикая", "көркем фильм",
    "жаңалықтар", "әнұран", "новости", "新聞", "天氣報告",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|analyse\w*|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:film|movie|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|jeunesse|enfants|animation|dessin\s*anim[ée]?|carton[ei]|bambini|ragazzi|kinder|"
    r"comedy|commedia|show|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|"
    r"σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\b(?:diretta|live|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|ζωνταν[άα]|прямой\s+эфир|тікелей\s+эфир)\b|直播|⋗"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|"
    r"(?:[-–—:|]\s*vt\b|\(\s*vt\s*\)|\bvt\s*[-–—:])|"
    r"\b(?:replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|"
    r"wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|"
    r"repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"reluare|înregistrat|rezumat\w*|compacto|herhaling|samenvatting|tekrar[ıi]?|[öo]zet\w*|"
    r"επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"repr[íi]za|z[áa]znam|sest[řr]ih|zostrih|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|"
    r"repriza|snimak|pregled\s+kola|rishikim|p[ëe]rs[ëe]ritje|perseritje|p[ëe]rmbledhje|"
    r"реприза|снимак|повтор|запись|обзор|итоги|шолуы|t[əe]krar|icmal|"
    r"partita\s+storica|partite\s+storiche|match\s+storico|archivio|amarcord|vintage|rewind|throwback|memory\s*-\s*rai|memorial)\b|"
    r"重播|精華|回放"
)

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b",
    r"\bta[çc]a\s+das\s+favelas\b",
    r"\bliga\s+betclic\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|archbishop\s*stepinac|spire\s*academy|montverde\s*academy|oak\s*hill\s*academy|hoop\s*hall|eybl|ot7)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links|new\s+york\s+golf)\b",
    r"\b(?:a-?league|australia\s+a-?league|sydney\s+fc|melbourne\s+(?:city|victory)|western\s+sydney|adelaide\s+united|brisbane\s+roar|perth\s+glory|central\s+coast\s+mariners|macarthur\s+fc|newcastle\s+jets|wellington\s+phoenix|auckland\s+fc)\b",
    r"\bcurling\b|керлинг|кёрлинг",
    r"\b(?:equitazione|ippica|horse racing|h[íi]pica|equestrian|pferdesport|pferderennen|reitsport|springreiten|dressur|galopp|show jumping|salto ostacoli|lovagl[áa]s|dostihy|hipodrom|at[çc][ıi]l[ıi]q|c[ıi]d[ıi]r|көкпар|кокпар|конный\s+спорт|скачки)\b",
    r"\bp[áa]del\b",
    r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs|șah|sakk|šachy|шахмат\w*|σκάκι)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl|tsurigasaki|s\.one|s\.two)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b|\bsls\s+skate\b|\bskate\b|скейтборд",
    r"\bkings?\s*(?:league|cup)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football|пляжный\s+футбол)\b",
    r"\b(?:tennistavolo|table\s+tennis|t[êe]nis\s+de\s+mesa|ping\s+pong|\bwtt\b)\b|настольный\s+теннис",
    r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala|cbfs|\blnf\b|mini-?fotbal)\b|мини-?футбол",
    r"\b(?:formula\s*2|\bf2\b|fia\s+f2)\b",
    r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+(?:europeia|do\s+mundo)\s+feminin[ao]\b|\bwomen'?s?\s+(?:europa\s+cup|world\s+cup)\b",
    r"\bnations\s+championship\b",
    r"\b(?:boxe|boxing|boxeo|boxen|pugilato|bare\s*knuckle|bkfc|matchroom|queensberry|boks|öklözés|πυγμαχία)\b|бокс\w*|拳擊",
    r"\b(?:karate|judo|taekwondo|wrestling|grappling|muay\s*thai|kickboxing|rws|kok\s*fight|küreş|güreş|güləş|πάλη)\b|күрес\w*|кураш\w*|борьб\w*|дзюдо|таеквондо|карате",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:"
    r"primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|"
    r"under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|copa\s+s[ãa]o\s+paulo|ta[çc]a\s+bh|aspirantes|"
    r"youth\s*league|juniores|berretti|serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|"
    r"serie\s*a3|lega\s+pro|serie\s*c\d?|serie\s*c\s*now|coppa\s+italia\s+serie\s+c|"
    r"2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|2\.?\s*bl|zweite\s+liga|2\.?\s*fu[ßs]ball-?bundesliga|3\.?\s*liga|dritte\s*liga|"
    r"admiral\s*2\.?\s*liga|2\.?\s*liga|erste\s*liga|regionalliga|oberliga|"
    r"segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|la\s*liga\s*2|primera\s*federaci[óo]n|"
    r"ligue\s*2|ligue\s*3|ligue\s*b|efl\s*championship|league\s*one|league\s*two|"
    r"challenge\s*league|challenger\s*pro\s*league|1b\s*pro\s*league|"
    r"eerste\s*divisie|keuken\s*kampioen|liga\s*portugal\s*2|segunda\s*liga|"
    r"liga\s+2|liga\s+a\s+2-a|tff\s*1\.?\s*lig|nb\s*ii|фнл|первая\s+лига|"
    r"superliga\s*b|superliga\s*2|liga\s+u|proa|prob|lnb\s*pro\s*b|2\.\s*basketball|"
    r"leb\s*oro|primera\s*feb|segunda\s*feb|g[\s-]*league|del2|swiss\s*league|j[123]\s*league|\bj[123]\b|sv\.?\s*league|daido\s*life|"
    r"s[ée]rie\s*[cd]|serie\s*[cd]|série\s*b|seconda\s*divisione|second\s*division|2a\s*divisione|2nd\s*division|divisi[óo]n\s*de\s*plata|"
    r"brasileir[ãa]o\s*(?:s[ée]rie\s*)?b|paulist[ãa]o\s*a2|paulista\s*a2|campeonato\s+japon[êe]s|liga\s+japonesa|j-?league|b\.?\s*league"
    r")\b"
)

BR_STATALE_CALCIO_REGEX = (
    r"\b(?:paulist[ãa]o|campeonato\s+paulista|copa\s+paulista|carioca|campeonato\s+carioca|ta[çc]a\s+guanabara|ta[çc]a\s+rio|"
    r"mineiro|campeonato\s+mineiro|m[óo]dulo\s*ii|ga[úu]cho|gauch[ãa]o|campeonato\s+ga[úu]cho|recopa\s+ga[úu]cha|"
    r"paranaense|catarinense|baiano|cearense|pernambucano|goiano|candang[ãa]o|potiguar|paraibano|alagoano|sergipano|"
    r"maranhense|piauiense|capixaba|amazonense|paraense|matogrossense|sul-matogrossense|copa\s+fares\s+lopes|"
    r"copa\s+rio|copa\s+do\s+nordeste|copa\s+verde|estadual|estaduais)\b"
)

BR_VOLLEY_MASC_REGEX = r"\b(?:superliga\s+masculin[ao]|v[ôo]lei\s+masculin[ao]|copa\s+brasil\s+(?:de\s+)?v[ôo]lei\s+masculin|sada\s+cruzeiro|sesi\s+bauru|v[ôo]lei\s+renata|farma\s+conde|minas\s+t[êe]nis\s+clube)\b"
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
PERU_CALCIO_REGEX = r"\b(?:per[uùú]|liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|copa\s+(?:da\s+liga|do\s+peru|bicentenario)|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal|fbc\s+melgar|cienciano|sport\s+huancayo)\b"

ROMANIA_CALCIO_REGEX = (
    r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|"
    r"fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|"
    r"farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|"
    r"universitatea\s+cluj|fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|"
    r"metaloglobus|csikszereda|cs[íi]ks\w*|fc\s+arge[șs]|voluntari|corvinul|chindia)\b"
)

US_SOCCER_REGEX = r"\b(?:mls|major\s+league\s+soccer|usl\s+championship|usl\s+league|usl\s+super\s+league|us\s+open\s+cup|mls\s+next\s+pro|nwsl|canadian\s+premier\s+league|\bcpl\b|canadian\s+championship|leagues\s+cup|concacaf\s+w)\b"

AFRICA_ARAB_CALCIO_REGEX = (
    r"\b(?:saudi\s+pro\s+league|roshn\s+saudi|king'?s?\s+cup\s+(?:saudi|of\s+champions)|calcio\s+arabo|campionato\s+saudita|campeonato\s+saudita|"
    r"uae\s+pro\s+league|adnoc\s+pro\s+league|qatar\s+stars\s+league|\bqsl\b|amir\s+cup|oman\s+professional|"
    r"egyptian\s+premier\s+league|botola\s+pro|caf\s+champions|caf\s+confederation|psl\s+south\s+africa|betway\s+premiership|nedbank\s+cup|"
    r"ligue\s+1\s+(?:algeria|tunisia|morocco)|"
    r"al[\s-]?(?:hilal|nassr|ittihad|ahli|ahly|ettifaq|ittifaq|taawoun|shabab|fateh|fayha|qadsiah|qadisiyah|khaleej|riyadh|okhdood|kholood|orubah|raed|wehda|damac|sadd|duhail|rayyan|gharrafa|ain|jazira|wahda|nasr|wasl)|"
    r"zamalek|pyramids\s+fc|wydad|raja\s+casablanca|esp[ée]rance\s+tunis|[ée]toile\s+du\s+sahel|club\s+africain|mamelodi\s+sundowns|orlando\s+pirates|kaizer\s+chiefs|usm\s+alger|cr\s+belouizdad|mc\s+alger|tp\s+mazembe)\b"
)

UZBEK_CALCIO_REGEX = r"\b(?:uzbek\w*|uzbekistan|o['’]?zbekiston|campeonato\s+uzbeque|liga\s+uzbeque|pakhtakor|nasaf|navbahor|neftchi\s+fergana|bunyodkor|okmk|agmk|sogdiana|qizilqum|lokomotiv\s+tashkent|узбекистан\w*|пахтакор)\b"
INDIAN_CALCIO_REGEX = r"\b(?:indian\s+super\s+league|i-?league|campeonato\s+indiano|liga\s+indiana|indian\s+football|super\s+cup\s+india|durand\s+cup|santosh\s+trophy|mohun\s+bagan|east\s+bengal|mumbai\s+city|kerala\s+blasters|bengaluru|jamshedpur|chennaiyin|odisha\s+fc|punjab\s+fc|hyderabad\s+fc|индийск\w*\s+суперлиг\w*)\b"
VENEZUELA_CALCIO_REGEX = r"\b(?:liga\s+futve|futve|campeonato\s+venezuelan[oa]|liga\s+venezuelan[oa]|copa\s+venezuela|primera\s+divisi[óo]n\s+de\s+venezuela|venezuelan\s+(?:primera|league|football)|venezuela\s+(?:primera|apertura|clausura)|caracas\s+fc|deportivo\s+t[áa]chira|carabobo\s+fc|monagas\s+sc|zamora\s+fc|metropolitanos\s+fc|puerto\s+cabello)\b"

ITALIAN_WATERPOLO_REGEX = r"\b(?:italia|italy|italien|italie|serie\s*a1|pro\s+recco|brescia|savona|ortigia|trieste|posillipo|sis\s+roma|orizzonte|plebiscito|padova|rapallo|bogliasco|florentia|quinto|telimar|salerno|de\s+akker|olimpic\s+roma|coppa\s+italia)\b"
HANDBALL_EURO_REGEX = r"\b(?:ehf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|mondiali|world\s+championship|euro\s*202\d|final\s*4|qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|liga\s+mistr[ůu]|liga\s+prvaka|e[uv]ropska\s+liga|svjetsko\s+prvenstvo|e[uv]ropsko\s+prvenstvo|европ\w*|чемпиондар|лига\s+чемпионов|лига\s+европы)\b"
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl|hockey.*champions\s+league|liga\s+mistr[ůu].*hokej|liga\s+prvaka.*hokej)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|"
    r"\b(?:fim\s+gala|gala\s+fim|awards?|ceremon\w*|premiazione|playing\s+for\s+our\s+future|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|"
    r"goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|"
    r"sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|"
    r"tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|"
    r"moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|"
    r"zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|"
    r"sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|"
    r"preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|welt\s+zu\s+gast|"
    r"emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"pregled\s+kola|emisija|najava\s+programa|sport\s+bez\s+granica|arena\s+specijal|zvi[žz]daljka|"
    r"g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|match\s+of\s+the\s+day|sportscene|"
    r"бағдарлама|программа|журнал|ток-шоу|шолуы|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|матч\s+қарсаңында|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto|canal\s+football\s+club|jour\s+de\s+foot|telefoot|t[ée]l[ée]foot|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = (
    r"[a-zäöüß]*sportstudio|"
    r"\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|"
    r"speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
)

CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga f|uwcl|wsl|nwsl|d1 arkema|frauenfu[ßs]ball|әйелдер|женщин|қыз)\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*|çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|әйелдер|женщин|қыз)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|ta[çc]a\s+de\s+portugal\s+(?:de\s+)?basquetebol|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"

SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|europa\s+league|conference\s+league|nations\s+league|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|mondiali|world\s+cup|europei|euro\s*202\d|amichevol[ei]|testspiel|friendly)\b"

REGOLE_SPORT = [
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20\b", r"\bodi\b", r"\bipl\b", r"\bbig\s+bash\b", r"\btest\s+match\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\s+10\s*m\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("College Basket (NCAA)", [r"\bcollege\s+basketball\b", r"\bmen'?s\s+college\s+basketball\b", r"\bncaab\b", r"\bncaa\b(?!\s*football)", r"\bmarch\s+madness\b", r"\bsec/acc\b", r"\bbig\s*10\b", r"\bbig\s*12\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"redzone", r"американский футбол", r"アメフト"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"\bformula\s*e\b", r"\be-?prix\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto2\b", r"\bmoto3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Snowboard", [r"\bsnowboard\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"сноуборд"]),
    ("Sci Alpino", [r"\bsci alpino\b", r"\bski alpin\b", r"\bski weltcup\b", r"\bski-weltcup\b", r"\bschi alpin\b", r"\balpesi s[íi]\b", r"\balpsk[ée] ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée] ly[žz]ovanie\b", r"\balpsko skijanje\b", r"\bslalom\b", r"\bdiscesa libera\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\babfahrt\b", r"\bcoppa del mondo di sci\b", r"горн\w*\s+лыж\w*", r"тау\s+шаңғы\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|sci di fondo|langlauf|ski de fond|cross-country|salto con gli sci|skispringen|combinata nordica)\b|биатлон|лыжные\s+гонки|шаңғы\s+жарысы|тұғырдан\s+секіру"]),
    ("Pattinaggio", [r"\b(?:short track|speed skating|figure skating|pattinaggio)\b|шорт-трек|коньк\w*|мәнерлеп\s+сырғанау|конькимен\s+жүгіру"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"водное\s+поло", r"ватерполо", r"πόλο", r"水球"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleyball\b", r"\bv[ôo]lei\b", r"\bvoleibol\b", r"\bvolei\b", r"\bvolejboll\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bsuperlega\b", r"\bsuperliga\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ", r"排球", r"バレー"]),
    ("Basket & NBA", [r"\bnba\b", r"\bwnba\b", r"\bbasket\b", r"\bbasketboll\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bbasketbal\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\beurocup\b", r"\beuroliga\b", r"\bnbb\b", r"\bfiba\b", r"\blega basket\b", r"\blba\b", r"\bserie a unipol\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bbbl\b", r"\baba liga\b", r"баскетбол", r"кошарка", r"нба", r"евролига", r"μπάσκετ", r"籃球", r"バスケ", r"bリーグ"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"\bunited cup\b", r"тенис", r"теннис", r"τένις", r"網球", r"テニス"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|hokej|jégkorong|nhl|chl)\b|хоккей|нхл"]),
    ("Pallamano", [r"\b(?:pallamano|handball|handbal|hendboll|rukomet|kézilabda|házená|h[áa]zen[áa]|andebol|balonmano|hentbol)\b|гандбол|рукомет|χάντμπολ"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby)\b|ράγκμπι|регби"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|úszás|natação|tuffi|diving)\b|плавание|жүзу"]),
    ("Atletica", [r"\b(?:atletica|athletics|atlétika|atletism|leichtathletik|diamond league|marathon|maratona)\b|легкая\s+атлетика|жеңіл\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|ciclocross|giro d'italia|tour de france|vuelta)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga tour|ryder cup)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette)\b|снукер|дартс"]),
    ("Badminton", [r"\bbadminton\b|бадминтон"]),
    ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten)\b|фехтование"]),
    ("Triathlon", [r"\btriathlon\b"]),
    ("Vela", [r"\b(?:vela|sailing)\b"]),
    ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b",
        r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b",
        r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b",
        r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\b",
        r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b",
        r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b",
        r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\bvalencia\s+(?:cf|vs?\.?|[-–—x×])", r"(?:vs?\.?|[-–—x×])\s+valencia\b", r"\bfc\s+valencia\b",
        r"\b(?:celta|villarr?eal|sevilla|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|benfica|porto|sporting|braga|celtic|rangers|galatasaray|fenerbahce|besiktas|olympiacos|paok|panathinaikos|anderlecht|club\s+brugge|salzburg|partizan|stella\s+rossa|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
        r"足球", r"英超", r"西甲", r"意甲", r"德甲", r"法甲", r"歐聯", r"歐霸",
        r"サッカー", r"セリエa", r"ラリーガ", r"ブンデスリーガ", r"リーグアン", r"ベルギーリーグ",
    ]),
]

WINTER_VENUES = [
    ("Snow Ruyi", "Snow Ruyi (Cina)"), ("Zhangjiakou", "Snow Ruyi (Cina)"), ("Chongli", "Snow Ruyi (Cina)"),
    ("Bergisel", "Innsbruck"), ("Airdrenaline", "Innsbruck"), ("Tirol", "Innsbruck"), ("Tirolo", "Innsbruck"), ("Innsbruck", "Innsbruck"),
    ("Killington", "Killington"), ("Vermont", "Killington"), ("Copper Mountain", "Copper Mountain"), ("Copper", "Copper Mountain"), ("Colorado", "Copper Mountain"),
    ("Beaver Creek", "Beaver Creek"), ("Tremblant", "Tremblant"), ("Gurgl", "Gurgl"), ("Sölden", "Sölden"), ("Levi", "Levi"),
    ("Val d'Isère", "Val d'Isère"), ("Courchevel", "Courchevel"), ("Val Gardena", "Val Gardena"), ("Alta Badia", "Alta Badia"),
    ("Madonna di Campiglio", "Madonna di Campiglio"), ("Bormio", "Bormio"), ("St. Moritz", "St. Moritz"), ("Adelboden", "Adelboden"),
    ("Wengen", "Wengen"), ("Kitzbühel", "Kitzbühel"), ("Schladming", "Schladming"), ("Garmisch", "Garmisch"),
    ("Cortina d'Ampezzo", "Cortina d'Ampezzo"), ("Cortina", "Cortina"), ("Kronplatz", "Kronplatz"), ("Zauchensee", "Zauchensee"),
    ("Tarvisio", "Tarvisio"), ("Kranjska Gora", "Kranjska Gora"), ("Flachau", "Flachau"), ("Lienz", "Lienz"), ("Semmering", "Semmering"),
    ("Åre", "Åre"), ("Kvitfjell", "Kvitfjell"), ("Soldeu", "Soldeu"), ("Crans-Montana", "Crans-Montana"), ("Saalbach", "Saalbach"),
    ("Sun Valley", "Sun Valley"), ("Chur", "Chur"), ("Secret Garden", "Secret Garden (Cina)"), ("Mylin", "Mylin (Cina)"),
    ("Carezza", "Carezza"), ("Davos", "Davos"), ("Bad Gastein", "Bad Gastein"), ("Scuol", "Scuol"), ("Rogla", "Rogla"),
    ("Bansko", "Bansko"), ("Sierra Nevada", "Sierra Nevada"), ("Laax", "Laax"), ("Calgary", "Calgary"), ("Aspen", "Aspen"),
    ("Veysonnaz", "Veysonnaz"), ("Mont-Sainte-Anne", "Mont-Sainte-Anne"), ("Cervinia", "Cervinia"), ("Zermatt", "Zermatt"),
    ("Klosters", "Klosters"), ("Lillehammer", "Lillehammer"), ("Ruka", "Ruka"), ("Kuusamo", "Kuusamo"), ("Kontiolahti", "Kontiolahti"),
    ("Pechino", "Pechino"), ("Beijing", "Pechino"), ("Peking", "Pechino"),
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
    (r"\bt20\s+world\s+cup\b", "ICC T20 World Cup"), (r"\bicc\b", "ICC Cricket"),
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"),
    (r"\bunited\s+cup\b", "United Cup"),
    (r"\batp\s+finals\b", "ATP Finals"), (r"\bwta\s+finals\b", "WTA Finals"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\b(?:champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl)\b", "Champions Hockey League"),
    (r"\b(?:ehf\s+)?champions\s+league\b|liga\s+campionilor|liga\s+mistr[ůu]|liga\s+prvaka|liga\s+[šs]ampiona|лига\s+чемпионов|чемпиондар\s+лигасы|\bлч\b|歐聯", "Champions League"),
    (r"\b(?:uefa\s+|ehf\s+)?europa\s+league\b|\beuropean\s+league\b|e[uv]ropska\s+liga|лига\s+европы|еуропа\s+лигасы|\bле\b|歐霸", "Europa League"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b|konferencijska\s+liga|liga\s+konferencija|лига\s+конференций|конференция\s+лигасы|\bлк\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b|liga\s+nacija|лига\s+наций|ұлттар\s+лигасы", "Nations League"),
    (r"\b(?:urc|united\s+rugby\s+championship)\b", "United Rugby Championship"),
    (r"\b(?:investec\s+champions|champions\s+cup)\b", "Champions Cup"),
    (r"\b(?:epcr\s+challenge|challenge\s+cup)\b", "Challenge Cup"),
    (r"\btop\s*14\b", "Top 14"),
    (r"\b(?:gallagher\s+)?premiership\s+rugby\b", "Premiership Rugby"),
    (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1?\s+maschile\b", "Serie A1 Maschile"),
    (r"\bsuper\s*lega\b", "SuperLega Maschile"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bserie\s*a\b|\bcampeonato\s+italiano\b|\b(?:talijanska|italijanska)\s+liga\b|серия\s+а|италия\s+чемпионат\w*|campionatul\s+italiei|意甲", "Serie A"),
    (r"\bcoppa\s+italia\b|\bcopa\s+da\s+it[áa]lia\b|кубок\s+италии|италия\s+кубог\w*", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|\bcampeonato\s+alem[ãa]o\b|\b(?:nema[čc]ka|njema[čc]ka)\s+liga\b|бундеслига\w*|германия\s+чемпионат\w*|德甲", "Bundesliga"), (r"\bdfb[-\s]*pokal\b|\bcopa\s+da\s+alemanha\b", "Coppa di Germania"),
    (r"\bla\s*liga\b|\bcampeonato\s+espanhol\b|\b[šs]pan(?:sk|jolsk)a\s+liga\b|ла\s+лига\w*|испания\s+чемпионат\w*|西甲", "LaLiga"), (r"\bpremier\s+league\b|\bcampeonato\s+ingl[êe]s\b|\bengleska\s+liga\b|\bpremijer\s+liga\b|\bапл\b|англия\s+премьер\w*|чемпионат\s+англии|英超", "Premier League"),
    (r"\bfa\s+cup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"),
    (r"\bcopa\s+del\s+rey\b|\bcopa\s+do\s+rei\b|кубок\s+испании", "Coppa del Re"),
    (r"\bligue\s*1\b|\bcampeonato\s+franc[êe]s\b|\bfrancuska\s+liga\b|лига\s+1|франция\s+чемпионат\w*|法甲", "Ligue 1"), (r"\bcoupe\s+de\s+france\b|\bcopa\s+da\s+fran[çc]a\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b|\bcampeonato\s+portugu[êe]s\b", "Liga Portugal"), (r"\bta[çc]a\s+de\s+portugal\b", "Coppa di Portogallo"),
    (r"\beredivisie\b|\bcampeonato\s+holand[êe]s\b", "Eredivisie"), (r"\bknvb\s+(?:beker|cup)\b", "Coppa d'Olanda"),
    (r"\bjupiler\b|\bcampeonato\s+belga\b", "Campionato Belga"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b|\bcampeonato\s+turco\b", "Campionato Turco"), (r"\bt[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\bliga\s+profesional\b|\bcampionato\s+argentino\b|\bcampeonato\s+argentino\b", "Campionato Argentino"),
    (r"\bcopa\s+argentina\b", "Coppa d'Argentina"),
    (r"\bbrasileir[ãa]o\b", "Brasileirão"), (r"\bcopa\s+do\s+brasil\b", "Coppa del Brasile"),
    (r"\blibertadores\b|кубок\s+либертадорес", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bformula\s*e\b|\be-?prix\b", "Formula E"),
    (r"\bformula\s*1\b|\bf1\b|формула[\s-]?1", "Formula 1"), (r"\bmotogp\b|мотогп", "MotoGP"), (r"\bmoto3\b", "Moto3"),
    (r"\bnfl\b|нфл", "NFL"), (r"\bnba\b|нба", "NBA"), (r"\bnhl\b|нхл", "NHL"), (r"\bnbb\b", "NBB Brasile"),
    (r"\b(?:ncaa|ncaab|college\s+basketball|march\s+madness)\b", "NCAA Basket"),
    (r"\beurolega\b|\beuroleague\b|\bevroliga\b|евролига", "Eurolega"), (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:world\s+cup|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei]|mundial|svjetsko\s+prvenstvo|svetsko\s+prvenstvo)\b", "Mondiali"),
    (r"\b(?:european\s+championships?|campionati\s+europei|europei|e[uv]ropsko\s+prvenstvo)\b", "Europei"),
    (r"\bазия\s+чемпионаты\b|чемпионат\s+азии", "Campionati Asiatici"),
    (r"\bcoppa\s+del\s+mondo\b|\bweltcup\b|\bcoupe\s+du\s+monde\b|әлем\s+кубог\w*|кубок\s+мира", "Coppa del Mondo"),
]

SQUADRE_IT = {
    "germany": "Germania", "deutschland": "Germania", "allemagne": "Germania", "alemanha": "Germania", "alemania": "Germania", "německo": "Germania", "nemecko": "Germania",
    "spain": "Spagna", "spanien": "Spagna", "espagne": "Spagna", "espanha": "Spagna", "espana": "Spagna", "españa": "Spagna", "španělsko": "Spagna",
    "france": "Francia", "frankreich": "Francia", "franca": "Francia", "frança": "Francia", "francie": "Francia",
    "england": "Inghilterra", "angleterre": "Inghilterra", "inglaterra": "Inghilterra",
    "italy": "Italia", "italien": "Italia", "italie": "Italia", "itália": "Italia", "itálie": "Italia",
    "netherlands": "Olanda", "niederlande": "Olanda", "pays-bas": "Olanda", "holanda": "Olanda", "holland": "Olanda", "nizozemsko": "Olanda",
    "belgium": "Belgio", "belgien": "Belgio", "belgique": "Belgio", "belgica": "Belgio", "bélgica": "Belgio",
    "switzerland": "Svizzera", "schweiz": "Svizzera", "suisse": "Svizzera", "suica": "Svizzera", "suíça": "Svizzera", "švýcarsko": "Svizzera",
    "portugal": "Portogallo", "austria": "Austria", "österreich": "Austria", "autriche": "Austria", "rakousko": "Austria",
    "turkey": "Turchia", "türkiye": "Turchia", "turkiye": "Turchia", "türkei": "Turchia", "turquia": "Turchia", "turecko": "Turchia",
    "poland": "Polonia", "polen": "Polonia", "pologne": "Polonia", "polônia": "Polonia", "polsko": "Polonia",
    "sweden": "Svezia", "schweden": "Svezia", "sverige": "Svezia", "suécia": "Svezia", "švédsko": "Svezia",
    "norway": "Norvegia", "norwegen": "Norvegia", "norge": "Norvegia", "noruega": "Norvegia", "norsko": "Norvegia",
    "denmark": "Danimarca", "dänemark": "Danimarca", "danmark": "Danimarca", "dinamarca": "Danimarca", "dánsko": "Danimarca",
    "finland": "Finlandia", "finnland": "Finlandia", "suomi": "Finlandia", "finsko": "Finlandia",
    "scotland": "Scozia", "schottland": "Scozia", "écosse": "Scozia", "escócia": "Scozia", "wales": "Galles", "ireland": "Irlanda", "irland": "Irlanda",
    "czech republic": "Rep. Ceca", "czechia": "Rep. Ceca", "tschechien": "Rep. Ceca", "república tcheca": "Rep. Ceca", "česko": "Rep. Ceca",
    "hungary": "Ungheria", "ungarn": "Ungheria", "magyarország": "Ungheria", "hungria": "Ungheria", "maďarsko": "Ungheria",
    "croatia": "Croazia", "kroatien": "Croazia", "croácia": "Croazia", "hrvatska": "Croazia", "chorvatsko": "Croazia",
    "serbia": "Serbia", "serbien": "Serbia", "srbija": "Serbia", "sérvia": "Serbia", "srbsko": "Serbia",
    "greece": "Grecia", "griechenland": "Grecia", "grécia": "Grecia", "slovakia": "Slovacchia", "slovensko": "Slovacchia",
    "brazil": "Brasile", "brasil": "Brasile", "brasilien": "Brasile", "brésil": "Brasile", "united states": "Stati Uniti", "usa": "Stati Uniti",
    "mexico": "Messico", "méxico": "Messico", "japan": "Giappone", "japão": "Giappone", "south korea": "Corea del Sud", "china": "Cina", "great britain": "Gran Bretagna",
    "fc bayern munich": "Bayern Monaco", "bayern munich": "Bayern Monaco", "bayern münchen": "Bayern Monaco", "fc bayern münchen": "Bayern Monaco", "bayern de munique": "Bayern Monaco", "munique": "Bayern Monaco", "fcb": "Bayern Monaco",
    "bayer 04 leverkusen": "Bayer Leverkusen", "bayer leverkusen": "Bayer Leverkusen", "b04": "Bayer Leverkusen",
    "rb leipzig": "Lipsia", "rbl": "Lipsia", "vfb stuttgart": "Stoccarda", "bvb": "Borussia Dortmund",
    "eintracht frankfurt": "Eintracht Francoforte", "sge": "Eintracht Francoforte",
    "1. fc köln": "Colonia", "1. fc koln": "Colonia", "fc cologne": "Colonia", "koe": "Colonia",
    "sc freiburg": "Friburgo", "scf": "Friburgo",
    "1. fsv mainz 05": "Magonza", "fsv mainz 05": "Magonza", "mainz 05": "Magonza", "mainz": "Magonza", "m05": "Magonza",
    "sv werder bremen": "Werder Brema", "werder bremen": "Werder Brema", "svw": "Werder Brema",
    "1. fc union berlin": "Union Berlino", "union berlin": "Union Berlino", "fcu": "Union Berlino",
    "borussia mönchengladbach": "Borussia M'gladbach", "borussia monchengladbach": "Borussia M'gladbach", "bmg": "Borussia M'gladbach",
    "fc augsburg": "Augusta", "fca": "Augusta", "hamburger sv": "Amburgo", "hsv": "Amburgo", "fc st. pauli": "St. Pauli",
    "sc paderborn": "Paderborn", "sc paderborn 07": "Paderborn", "paderborn 07": "Paderborn", "scp": "Paderborn",
    "fc barcelona": "Barcellona", "barcelona": "Barcellona", "barca": "Barcellona", "barça": "Barcellona",
    "atlético madrid": "Atlético Madrid", "atletico madrid": "Atlético Madrid", "atlético de madrid": "Atlético Madrid", "atletico de madrid": "Atlético Madrid", "at. madrid": "Atlético Madrid",
    "sevilla fc": "Siviglia", "sevilla": "Siviglia", "athletic club": "Athletic Bilbao", "ath. bilbao": "Athletic Bilbao", "real betis": "Betis Siviglia", "rc celta": "Celta Vigo", "selta": "Celta Vigo", "celta de vigo": "Celta Vigo",
    "villareal": "Villarreal", "villarreal cf": "Villarreal", "paris saint-germain": "PSG", "paris sg": "PSG",
    "olympique de marseille": "Marsiglia", "olympique marseille": "Marsiglia", "marseille": "Marsiglia", "olympique lyonnais": "Lione", "lyon": "Lione",
    "rc strasbourg alsace": "Strasburgo", "strasbourg": "Strasburgo", "ogc nice": "Nizza", "nice": "Nizza", "losc lille": "Lilla", "lille": "Lilla", "toulouse fc": "Tolosa", "toulouse": "Tolosa",
    "fc internazionale milano": "Inter", "inter milan": "Inter", "internazionale": "Inter", "ac milan": "Milan", "as roma": "Roma",
    "ssc napoli": "Napoli", "ss lazio": "Lazio", "acf fiorentina": "Fiorentina", "hellas verona": "Verona", "parma calcio 1913": "Parma",
    "us lecce": "Lecce", "bologna fc": "Bologna", "genoa cfc": "Genoa", "torino fc": "Torino", "como 1907": "Como", "us cremonese": "Cremonese",
    "udinese calcio": "Udinese", "cagliari calcio": "Cagliari", "atalanta bc": "Atalanta", "sporting cp": "Sporting Lisbona", "sl benfica": "Benfica", "fc porto": "Porto",
    "afc ajax": "Ajax", "ajax amsterdam": "Ajax", "psv eindhoven": "PSV", "feyenoord rotterdam": "Feyenoord",
    "crvena zvezda": "Stella Rossa", "red star belgrade": "Stella Rossa", "sk slavia praha": "Slavia Praga", "slavia praha": "Slavia Praga",
    "ac sparta praha": "Sparta Praga", "sparta praha": "Sparta Praga", "hc sparta praha": "Sparta Praga", "gnk dinamo zagreb": "Dinamo Zagabria",
    "tottenham hotspur": "Tottenham", "wolverhampton wanderers": "Wolverhampton", "manchester united": "Manchester Utd", "man. united": "Manchester Utd", "man. utd": "Manchester Utd", "man. city": "Manchester City", "man city": "Manchester City",
    "newcastle united": "Newcastle", "west ham united": "West Ham", "brighton & hove albion": "Brighton", "afc bournemouth": "Bournemouth",
    "st. louis blues": "St. Louis Blues", "st": "St. Louis Blues",
    "zsc lions": "ZSC Lions Zurigo", "lausanne hc": "Losanna", "hc lugano": "Lugano", "ev zug": "Zugo", "sc bern": "Berna", "geneve-servette": "Ginevra Servette",
    "fribourg-gotteron": "Friburgo", "eisbaren berlin": "Eisbären Berlino", "red bull munich": "Red Bull Monaco", "red bull salzburg": "Red Bull Salisburgo",
    "ec kac": "Klagenfurt", "hc dynamo pardubice": "Pardubice", "kometa brno": "Kometa Brno", "ocelari trinec": "Třinec", "frolunda": "Frölunda", "lulea": "Luleå", "farjestad": "Färjestad",
    "fusche berlino": "Füchse Berlino", "fuchse berlino": "Füchse Berlino", "atl. paso": "Atletico Paso", "atl paso": "Atletico Paso",
    "zebre parma": "Zebre", "benetton rugby": "Benetton Treviso", "benetton": "Benetton Treviso", "derthona": "Tortona",
}

CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "қ": "k", "ө": "o", "ү": "u", "ұ": "u", "ә": "a", "ғ": "g", "һ": "h", "і": "i", "ј": "j", "љ": "lj", "њ": "nj",
    "ћ": "c", "џ": "dz", "ђ": "dj",
}

CYR_PHRASES_IT = [
    (r"\bфутбол\b\.?", ""), (r"\bхоккей\b\.?", ""), (r"\bшайбалы\s+хоккей\b\.?", ""), (r"\bбаскетбол\b\.?", ""),
    (r"\bволейбол\b\.?", ""), (r"\bтеннис\b\.?", ""), (r"\bгандбол\b\.?", ""),
    (r"\bконькимен\s+жүгіру\b|\bконькобежный\s+спорт\b", "Pattinaggio di velocità"),
    (r"\bмәнерлеп\s+сырғанау\b|\bфигурное\s+катание\b", "Pattinaggio di figura"), (r"\bшорт-трек\b", "Short Track"),
    (r"\bшаңғы\s+жарысы\b|\bлыжные\s+гонки\b", "Sci di fondo"), (r"\bтау\s+шаңғы\w*\b|\bгорные\s+лыжи\b", "Sci alpino"),
    (r"\bтұғырдан\s+секіру\b", "Salto con gli sci"), (r"\bбиатлон\b", "Biathlon"), (r"\bвелоспорт\b", "Ciclismo"), (r"\bжүзу\b|\bплавание\b", "Nuoto"),
    (r"\bиталия\s+кубог\w*\b|\bкубок\s+италии\b", "Coppa Italia"), (r"\bиталия\s+чемпионат\w*\b|\bсерия\s+а\b", "Serie A"),
    (r"\bанглия\s+премьер-лигас\w*\b|\bчемпионат\s+англии\b|\bапл\b", "Premier League"),
    (r"\bуефа\s+чемпиондар\s+лигас\w*\b|\bлига\s+чемпионов\b", "Champions League"), (r"\bуефа\s+еуропа\s+лигас\w*\b|\bлига\s+европы\b", "Europa League"),
    (r"\bуефа\s+конференция\s+лигас\w*\b|\bлига\s+конференций\b", "Conference League"), (r"\bуефа\s+ұлттар\s+лигас\w*\b|\bлига\s+наций\b", "Nations League"),
    (r"\bәлем\s+кубогының\s+кезеңі\b|\bәлем\s+кубог\w*\b|\bэтап\s+кубка\s+мира\b|\bкубок\s+мира\b", "Coppa del Mondo"),
    (r"\bазия\s+чемпионаты\b|\bчемпионат\s+азии\b", "Campionati Asiatici"), (r"\bнхл\b", "NHL"), (r"\bнба\b", "NBA"),
    (r"\b1/8\s+финал\w*\b", "Ottavi di finale"), (r"\b1/4\s+финал\w*\b", "Quarti di finale"), (r"\b1/2\s+финал\w*\b", "Semifinale"),
    (r"\bфинал\b", "Finale"), (r"\bәйелдер\b|\bженщины\b", "Donne"), (r"\bерлер\b|\bмужчины\b", "Uomini"),
    (r"\bтікелей\s+эфир\b|\bпрямой\s+эфир\b", ""),
    (r"\bинтер\b", "Inter"), (r"\bдженоа\b", "Genoa"), (r"\bювентус\b", "Juventus"), (r"\bмилан\b", "Milan"),
    (r"\bнаполи\b", "Napoli"), (r"\bрома\b", "Roma"), (r"\bлацио\b", "Lazio"), (r"\bаталанта\b", "Atalanta"),
    (r"\bфиорентина\b", "Fiorentina"), (r"\bболонья\b", "Bologna"), (r"\bторино\b", "Torino"), (r"\bпарма\b", "Parma"),
    (r"\bлечче\b", "Lecce"), (r"\bкомо\b", "Como"), (r"\bкремонезе\b", "Cremonese"), (r"\bфрозиноне\b", "Frosinone"),
    (r"\bбавария\b", "Bayern Monaco"), (r"\bборуссия\b", "Borussia"), (r"\bбайер\b", "Bayer Leverkusen"), (r"\bлейпциг\b", "Lipsia"),
    (r"\bбарселона\b", "Barcellona"), (r"\bреал\s+мадрид\b", "Real Madrid"), (r"\bатлетико\b", "Atlético Madrid"),
    (r"\bливерпуль\b", "Liverpool"), (r"\bбрентфорд\b", "Brentford"), (r"\bарсенал\b", "Arsenal"), (r"\bчелси\b", "Chelsea"),
    (r"\bманчестер\s+сити\b", "Manchester City"), (r"\bманчестер\s+юнайтед\b", "Manchester Utd"), (r"\bтоттенхэм\b", "Tottenham"),
    (r"\bпсж\b", "PSG"), (r"\bқайрат\b|\bкайрат\b", "Kairat"),
    (r"\bқазақстан\b|\bказахстан\b", "Kazakistan"), (r"\bүндістан\b|\bиндия\b", "India"), (r"\bиталия\b", "Italia"),
    (r"\bқытай\b|\bкитай\b", "Cina"), (r"\bоңтүстік\s+корея\b|\bюжная\s+корея\b", "Corea del Sud"),
    (r"\bжапония\b|\bяпония\b", "Giappone"), (r"\bшвеция\b", "Svezia"), (r"\bпольша\b", "Polonia"), (r"\bгермания\b", "Germania"),
    (r"\bиспания\b", "Spagna"), (r"\bфранция\b", "Francia"), (r"\bанглия\b", "Inghilterra"),
]

EURO_PHRASES_IT = [
    (r"\bledn[íi]\s+hokej\b|\bhokej\b", "Hockey su ghiaccio"),
    (r"\bh[áa]zen[áa]\b|\brukomet\b|\bhendboll\b", "Pallamano"), (r"\bfotbal\b|\bfudbal\b|\bnogomet\b|\bfutboll\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bbasketboll\b", "Basket"), (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b", "Pallavolo"),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b", ""),
    (r"\b[čc]tvrtfin[áa]le\b|\bctvrtfinale\b|\bcvrtfinale\b|\bviertelfinale\b|\bnegyedd[öo]nt[őo]\b|\bquart\s+de\s+finale\b|\bsferturi\b|\b[çc]eyrek\s+final\b|\bquarter-?final\w*\b|\bčetvrtfinale\b", "Quarti di finale"),
    (r"\bosmifin[áa]le\b|\bachtelfinale\b|\bnyolcadd[öo]nt[őo]\b|\bhuiti[èe]me\s+de\s+finale\b|\boptimi\b|\boitavas\b|\bosmina\s+finala\b", "Ottavi di finale"),
    (r"\bsemifin[áa]le\b|\bhalbfinale\b|\bel[őo]d[öo]nt[őo]\b|\bdemi-?finale\b|\bmeias-?finais\b|\byar[ıi]\s+final\b|\bpolufinale\b", "Semifinale"),
    (r"\bz[áa]kladn[íi]\s+[čc][áa]st\b|\balapszakasz\b", "Regular Season"),
    (r"\bliga\s+mistr[ůu]\b|\bliga\s+campionilor\b|\b[şs]ampiyonlar\s+ligi\b|\bliga\s+prvaka\b|\bliga\s+[šs]ampiona\b", "Champions League"),
    (r"\bevropsk[áa]\s+liga\b|\be[uv]ropska\s+liga\b", "Europa League"),
    (r"\bmnichov\b|\bm[üu]nchen\b", "Monaco"), (r"\bv[íi]de[ňn]\b|\bwien\b", "Vienna"),
    (r"\bcurych\b|\bz[üu]rich\b", "Zurigo"), (r"\b[žz]eneva\b|\bgen[èe]ve\b", "Ginevra"),
    (r"\bberl[íi]n\b", "Berlino"), (r"\bkol[íi]n\b|\bk[öo]ln\b", "Colonia"), (r"\bpraha\b|\bprague\b", "Praga"),
    (r"\b[řr][íi]m\b", "Roma"), (r"\bmil[áa]n\b", "Milan"), (r"\btur[íi]n\b", "Torino"), (r"\bneapol\b", "Napoli"), (r"\bjanov\b", "Genoa"),
]

TEAM_PY_ALIASES = {
    "inter": "inter", "internazionale": "inter", "intermilan": "inter", "internazionalemilano": "inter", "acmilan": "milan", "milan": "milan",
    "genoa": "genoa", "genua": "genoa", "juventus": "juventus", "napoli": "napoli", "roma": "roma", "asroma": "roma",
    "atalanta": "atalanta", "lazio": "lazio", "fiorentina": "fiorentina", "bologna": "bologna", "torino": "torino",
    "udinese": "udinese", "parma": "parma", "parmacalcio": "parma", "parmacalcio1913": "parma", "lecce": "lecce",
    "verona": "verona", "hellasverona": "verona", "cagliari": "cagliari", "como": "como", "cremonese": "cremonese",
    "frosinone": "frosinone", "venezia": "venezia", "empoli": "empoli", "monza": "monza", "sassuolo": "sassuolo", "pisa": "pisa",
    "barcellona": "barcelona", "barcelona": "barcelona", "barca": "barcelona", "fcbarca": "barcelona", "realmadrid": "realmadrid",
    "atleticomadrid": "atleticomadrid", "atleticodemadrid": "atleticomadrid", "atmadrid": "atleticomadrid",
    "siviglia": "sevilla", "sevilla": "sevilla", "villareal": "villarreal", "villarreal": "villarreal",
    "celta": "celtavigo", "celtavigo": "celtavigo", "celtadevigo": "celtavigo", "rccelta": "celtavigo", "selta": "celtavigo",
    "realjaen": "jaen", "jaen": "jaen", "atleticopaso": "atleticopaso", "atlpaso": "atleticopaso",
    "bayernmonaco": "bayern", "bayernmunich": "bayern", "bayernmunchen": "bayern", "bayerndemunique": "bayern", "munique": "bayern", "bayern": "bayern", "fcb": "bayern",
    "borussiadortmund": "dortmund", "dortmund": "dortmund", "bvb": "dortmund",
    "bayerleverkusen": "leverkusen", "bayer04leverkusen": "leverkusen", "leverkusen": "leverkusen", "b04": "leverkusen",
    "rblipsia": "leipzig", "rbleipzig": "leipzig", "lipsia": "leipzig", "leipzig": "leipzig", "rbl": "leipzig",
    "stuttgart": "stuttgart", "stoccarda": "stuttgart", "vfb": "stuttgart",
    "eintrachtfrankfurt": "eintrachtfrankfurt", "eintrachtfrancoforte": "eintrachtfrankfurt", "sge": "eintrachtfrankfurt",
    "friburgo": "freiburg", "freiburg": "freiburg", "scf": "freiburg",
    "magonza": "mainz", "mainz": "mainz", "mainz05": "mainz", "m05": "mainz",
    "colonia": "koln", "koln": "koln", "koe": "koln",
    "werderbrema": "werderbremen", "werderbremen": "werderbremen", "svw": "werderbremen",
    "unionberlino": "unionberlin", "unionberlin": "unionberlin", "fcu": "unionberlin",
    "amburgo": "hamburger", "hamburg": "hamburger", "hamburgersv": "hamburger", "hsv": "hamburger",
    "augsburg": "augsburg", "augusta": "augsburg", "fca": "augsburg",
    "paderborn": "paderborn", "scpaderborn": "paderborn", "scpaderborn07": "paderborn", "paderborn07": "paderborn", "scp": "paderborn",
    "bmg": "gladbach", "borussiamonchengladbach": "gladbach", "borussiamgladbach": "gladbach",
    "manchestercity": "mancity", "mancity": "mancity", "manunited": "manunited", "manchesterunited": "manunited", "manutd": "manunited",
    "liverpool": "liverpool", "arsenal": "arsenal", "chelsea": "chelsea", "tottenham": "tottenham", "tottenhamhotspur": "tottenham",
    "psg": "psg", "parissaintgermain": "psg", "lione": "lyon", "olympiquelyonnais": "lyon", "lyon": "lyon",
    "marsiglia": "marseille", "olympiquedemarseille": "marseille", "marseille": "marseille", "nizza": "nice", "nice": "nice", "lilla": "lille", "lille": "lille",
    "ajax": "ajax", "ajaxamsterdam": "ajax", "feyenoord": "feyenoord", "feyenoordrotterdam": "feyenoord", "psv": "psv", "psveindhoven": "psv",
    "sporting": "sporting", "sportingcp": "sporting", "sportinglisbona": "sporting",
    "stellarossa": "stellarossa", "crvenazvezda": "stellarossa", "redstarbelgrade": "stellarossa",
    "slaviapraga": "slaviapraga", "slaviapraha": "slaviapraga", "spartapraga": "spartapraga", "spartapraha": "spartapraga",
    "fuchseberlin": "fuchseberlin", "fuchseberlino": "fuchseberlin", "fuscheberlino": "fuchseberlin",
    "stlouisblues": "stlouisblues", "stlouis": "stlouisblues",
    "clevelandbrowns": "browns", "browns": "browns", "lasvegasraiders": "raiders", "raiders": "raiders",
    "tampabaybuccaneers": "buccaneers", "buccaneers": "buccaneers", "carolinapanthers": "panthers", "panthers": "panthers",
    "losangelesrams": "rams", "rams": "rams", "kansascitychiefs": "chiefs", "chiefs": "chiefs",
    "cuneo": "cuneo", "grandavolleycuneo": "cuneo", "scandicci": "scandicci", "savinodelbenescandicci": "scandicci",
    "conegliano": "conegliano", "imococonegliano": "conegliano", "milano": "milano", "verovolleymilano": "milano",
    "novara": "novara", "igorgorgonzolanovara": "novara",
    "zebre": "zebre", "zebreparma": "zebre", "benetton": "benetton", "benettontreviso": "benetton", "benettonrugby": "benetton",
    "munster": "munster", "munsterrugby": "munster", "leinster": "leinster", "glasgow": "glasgow", "glasgowwarriors": "glasgow",
    "derthona": "derthona", "tortona": "derthona", "bertramderthona": "derthona", "reyervenezia": "venezia", "umanareyervenezia": "venezia",
}


def translit_cyrillic(text):
    out = []
    for ch in (text or ""):
        low = ch.lower()
        if low in CYR_MAP:
            tr = CYR_MAP[low]
            out.append(tr.capitalize() if ch.isupper() and tr else tr)
        else:
            out.append(ch)
    return "".join(out)


def traduci_testo_it(text):
    s = (text or "").strip()
    if not s: return s
    if re.search(r"[а-яА-ЯёЁқҚөӨүҮұҰәӘғҒһҺіІ]", s):
        for pat, repl in CYR_PHRASES_IT:
            s = re.sub(pat, repl, s, flags=re.I)
        s = translit_cyrillic(s)
    for pat, repl in EURO_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r":(?=\S)", ": ", s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—:")


def traduci_squadra_it(nome):
    n = re.sub(r"\s+", " ", traduci_testo_it(nome or "")).strip()
    if not n: return n
    n = re.sub(r"^(?:#|no\.?\s*|n\.?\s*)\d+\s+", "", n, flags=re.I).strip()
    n = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]+$", "", n).strip()
    n = re.sub(r",\s*flutlicht.*$", "", n, flags=re.I).strip()
    low = n.lower()
    if low in SQUADRE_IT: return SQUADRE_IT[low]
    low_clean = re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk)\b", "", low).strip()
    low_clean = re.sub(r"\s+", " ", low_clean)
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str):
    s = traduci_testo_it(ev_str or "")
    if not s: return s
    s = re.sub(r"^(?:Atletica\s+Leggera|Nuoto|Sci\s+di\s+Fondo|Ciclismo)\s*:\s*", "", s, flags=re.I).strip()
    s = re.sub(r",\s*flutlicht.*$", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2))} - {traduci_squadra_it(m.group(3))}"
    return s


def norm_team_py(raw):
    s = translit_cyrillic(re.sub(r"\([^)]*\)", " ", (raw or "").lower()))
    s = re.sub(r"^(?:#|no\.?\s*|n\.?\s*)\d+\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:turul\s*\d+|handbal|baschet|volei|fotbal|ao\s+vivo|direto|flutlicht.*|reyer|bertram|umana)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|1|rb)\b", " ", s)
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
            if cand in by_pair:
                return cand, f"{traduci_squadra_it(l_str)} - {traduci_squadra_it(r_str)}"
    return None, None


def ha_anno_passato(testo):
    for m in re.finditer(r"\b(201[5-9]|202[0-5])\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1: return True
        if yr == NOW.year - 1 and not re.match(r"^\s*[-/]\s*(?:26|2026)\b", (testo or "")[m.end():m.end() + 6]): return True
    return False


def estrai_match_da_testo(testo):
    s_raw = re.sub(r"\s+", " ", (testo or "")).strip()
    if not s_raw: return None
    s_raw = re.sub(r"\s*\((?:ao\s+vivo|em\s+direto|direto|diretta|live|vt)\)\s*$", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\s+[-–—]\s+(?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|en\s+direct|în\s+direct|canl[ıi]|živě|naživo|élő)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r",\s*flutlicht.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,25}$", "", s_raw).strip()
    if not s_raw: return None

    uc = r"A-ZÀ-ÖØ-ÞĀČĎĚĞİŁŃŐŘŠŞȘŤŢŮŰŽËА-ЯЁҚӨҮҰӘҒҺІЈЉЊЋЏΑ-Ω"
    lc = r"a-zà-öø-ÿāčďěğıłńőřšşșťţůűžëßăâîșțćđа-яёқөүұәғһіјљњћџα-ως"
    al = uc + lc + r"0-9.'’/"
    team_pat = rf"(?:1\.\s*)?[{uc}][{al}]{{1,22}}(?:\s+(?:di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{al}]{{0,20}})){{0,4}}"
    sep_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bat\b|\bgegen\b|\bcontro\b)\s+"
    sep_slash_pat = r"\s+/\s+"

    stage_prefix_re = (
        r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi(?:\s+di\s+finale)?|sedicesimi|"
        r"osmifin[áa]le|[čc]tvrtfin[áa]le|semifin[áa]le|fin[áa]le|achtelfinale|viertelfinale|halbfinale|endspiel|"
        r"round\s+of\s+\d+|last\s+\d+|quarter-?finals?|semi-?finals?|1/\d+\s*(?:de\s+)?fin[aá]l\w*|"
        r"\d+[aª°.]?\s*(?:giornata|kolo|spieltag|jornada|etapa|turul|rodada)|week\s*\d+|"
        r"thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|diretta|live)(?:\s*[-–—:]\s*|\s+)"
    )
    bad_side = (
        r"^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag|kolo)?$|"
        r"\b(?:\d+[aª°]\s*g\.?|etapa|tur|turul|kolo|giornata|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|"
        r"champions|europa|conference|stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|flutlicht|"
        r"qualifiche|prove|sprint|gara|test|premier|laliga|bundesliga|ligue\s*1|eredivisie|pallavolo|pallanuoto|tennis|calcio|basket|rugby|"
        r"diretta|live|ao\s+vivo|em\s+direto|direto|rai|supertennis|202\d|coverage|"
        r"arena|stadion|stadium|pavilion|challenge|academy|mnd|in\s+[a-zäöüßà-ÿ]+(?:,\s*[a-zäöüßà-ÿ]+)?)\b"
    )
    trail_noise_re = r"(?:,\s*\d{1,2}|\s+(?:turul\s*\d+|handbal|baschet|volei|fotbal|hokej|futsal))\s*$"

    def clean_side(side, is_right=False):
        s = re.sub(stage_prefix_re, "", side.strip(" -–—:.,"), flags=re.I).strip()
        if is_right:
            s = re.sub(trail_noise_re, "", s, flags=re.I).strip(" -–—:.,")
        return s

    for frase in re.split(r"[\n!?]+|\.\s+(?=(?:Diretta|Live|In\s+diretta|Ore\s+\d|Top\s+14|Coppa))", s_raw):
        for chunk in reversed([c.strip() for c in frase.split(":") if c.strip()]):
            chunk_clean = re.sub(stage_prefix_re, "", chunk, flags=re.I).strip()
            chunk_clean = re.sub(rf"\b([{uc}][{lc}]{{2,20}})-([{uc}][{lc}]{{2,20}})\b", r"\1 - \2", chunk_clean)
            chunk_clean = re.sub(r"\b([A-Z0-9]{2,4})-([A-Z0-9]{2,4})\b", r"\1 - \2", chunk_clean)
            for active_sep in (sep_pat, sep_slash_pat):
                if active_sep == sep_slash_pat and re.search(sep_pat, chunk_clean, flags=re.I):
                    continue
                partes = re.split(active_sep, chunk_clean, flags=re.I)
                if len(partes) >= 2:
                    cand_a = clean_side(partes[-2], is_right=False)
                    cand_b = clean_side(partes[-1], is_right=True)
                    if (
                        2 <= len(cand_a) <= 45 and 2 <= len(cand_b) <= 45
                        and len(cand_a.split()) <= 5 and len(cand_b.split()) <= 5
                        and cand_a.lower() != cand_b.lower()
                        and not re.search(bad_side, cand_a, re.I)
                        and not re.search(bad_side, cand_b, re.I)
                    ):
                        return f"{cand_a} - {cand_b}"
                for m in re.finditer(rf"({team_pat}){active_sep}({team_pat})", chunk_clean):
                    a = clean_side(m.group(1), is_right=False)
                    b = clean_side(m.group(2), is_right=True)
                    if (
                        2 <= len(a) <= 45 and 2 <= len(b) <= 45
                        and len(a.split()) <= 5 and len(b.split()) <= 5
                        and a.lower() != b.lower()
                        and not re.search(bad_side, a, re.I)
                        and not re.search(bad_side, b, re.I)
                    ):
                        return f"{a} - {b}"
    return None


def estrai_fase_it(testo, sport=""):
    low = (testo or "").lower()
    if re.search(r"\b(?:ottavi(?:\s+di\s+finale)?|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le|nyolcadd[öo]nt[őo]|oim[ea]s|oitavas|16-avos|huiti[èe]me|osmina\s+finala)\b", low):
        return "Ottavi di finale"
    if re.search(r"\b(?:quarti(?:\s+di\s+finale)?|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|ctvrtfinale|cvrtfinale|negyedd[öo]nt[őo]|quartas|sferturi|quarts|[çc]eyrek\s+final|četvrtfinale|четвертьфинал)\b", low):
        return "Quarti di finale"
    if re.search(r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|el[őo]d[öo]nt[őo]|meias-?finais|demi-?finale|yar[ıi]\s+final|polufinale|полуфинал)\b", low):
        return "Semifinale"
    if re.search(r"\b(?:finale\s*3[°º]|3rd\s*place|3\.?\s*platz|3-?орын)\b", low):
        return "Finale 3° posto"
    if re.search(r"\b(?:play-?off\w*|bar[áa][žz])\b", low):
        return "Playoff"
    if re.search(r"\bplay-?in\b", low):
        return "Play-In"
    if re.search(r"\b(?:fase\s+a\s+gironi|gironi|group\s+stage|gruppenphase|fase\s+de\s+grupos|skupina|csoportk[öo]r|league\s+phase|fase\s+campionato)\b", low):
        return "Fase a gironi"
    m_g = re.search(r"\b(\d{1,2})\s*[.ª°a]?\s*(?:giornata|spieltag|jornada|journ[ée]e|kolo|fordul[óo]|rodada|etapa|matchday|round)\b", low) or re.search(r"\b(?:giornata|matchday|round|jornada|etapa|kolo|week)\s+(\d{1,2})\b", low)
    if m_g and 1 <= int(m_g.group(1)) <= 46:
        return f"Week {int(m_g.group(1))}" if sport in ("Football Americano", "College Football") else f"{int(m_g.group(1))}ª Giornata"
    if re.search(r"\b(?:regular\s+season|z[áa]kladn[íi]\s+[čc][áa]st|alapszakasz|fase\s+regular)\b", low):
        return "Regular Season"
    if re.search(r"\b(?:final[ea]?|fin[áa]le|d[öo]nt[őo]|endspiel)\b", low) and "finals" not in low:
        return "Finale"
    return ""


def estrai_winter_dettagli(sport, full_text, title_text=""):
    t = full_text or ""
    low_title = (title_text or full_text or "").lower()
    low_all = t.lower()

    def detect_spec(low):
        if sport == "Snowboard":
            if re.search(r"\bbig\s*air\b", low): return "Big Air"
            if re.search(r"\bslopestyle\b", low): return "Slopestyle"
            if re.search(r"\bhalf[-\s]*pipe\b", low): return "Halfpipe"
            if re.search(r"\b(?:snowboard\s*cross|boardercross|sbx)\b", low): return "Snowboard Cross"
            if re.search(r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", low): return "Gigante Parallelo"
            if re.search(r"\bslalom\b", low): return "Slalom Parallelo"
            return ""
        if re.search(r"\b(?:riesenslalom|slalom\s+g[ée]ant|slalom\s+gigante|gigante)\b", low): return "Slalom Gigante"
        if re.search(r"\bsuper[-\s]*g\b", low): return "Super-G"
        if re.search(r"\b(?:discesa|abfahrt|descente|downhill)\b", low): return "Discesa Libera"
        if re.search(r"\bslalom\b", low): return "Slalom"
        if re.search(r"\bkombinat|combin\b", low): return "Combinata"
        return ""

    spec = detect_spec(low_title) or detect_spec(low_all) or sport
    has_w = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women)\b", low_all))
    has_m = bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men)\b", low_all))
    gen = "Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ""))
    manche = "(1ª Manche)" if re.search(r"\b(?:1\.?\s*(?:lauf|manche|durchgang)|1[aª]\s*manche|1[èe]re\s*manche)\b", low_all) else ("(2ª Manche)" if re.search(r"\b(?:2\.?\s*(?:lauf|manche|durchgang)|2[aª]\s*manche|2[èe]me\s*manche)\b", low_all) else ("(Qualificazioni)" if re.search(r"\bqualif", low_all) else ""))
    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t, re.I)), "")
    if not luogo:
        mv = re.search(r"\b(?:in|aus|da|dalle\s+nevi\s+di|from|à)\s+([A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,22})", t)
        if mv and not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo)\b", mv.group(1), re.I):
            luogo = mv.group(1).strip(" .,:-/()")
    comp = f"Coppa del Mondo • {luogo}" if luogo else "Coppa del Mondo"
    ev = " ".join(p for p in (spec, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower()
    classe = sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low):
        classe = "Formula E"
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
        if re.search(r"\b(?:gara|gare|race|course|carrera|e-?prix)\b|[a-zäöüß]*rennen\b", src): sess = "Gara"; break
        if re.search(r"\b(?:prove\s*libere|libere|free\s*practice|practice|training|essai|fp[1234]|ft[123]|warm\s*up)\b", src): sess = "Prove Libere"; break
    if not sess and sport == "MotoGP" and dt is not None and "test" not in all_low:
        if dt.weekday() == 6 and 9 <= dt.hour <= 16: sess = "Gara"
        elif dt.weekday() == 5 and 10 <= dt.hour <= 14: sess = "Qualifiche"
    gp = next((label for pat, label in MOTORS_VENUES if re.search(pat, all_low)), "")
    if sess == "Test" and gp:
        luogo = gp.replace("GP ", "")
        return f"{classe} • Test {luogo}", f"{classe} - Test ({luogo})"
    comp = f"{classe} • {gp}" if gp else classe
    ev = " - ".join(p for p in (classe, sess) if p)
    return comp, (f"{ev} ({gp})" if gp else ev)


def _estrai_dettaglio_desc(desc, sport):
    for frase in re.split(r"[.\n!]+", desc or ""):
        f = re.sub(r"\s+", " ", frase).strip(" -–—:•")
        if 5 <= len(f) <= 85 and not re.search(r"\b(?:telecronaca|commento|a\s+cura\s+di|replica|regia|rai\s*sport|coverage\s+from|further\s+coverage|action\s+from)\b", f, re.I) and f.lower() != sport.lower():
            return traduci_testo_it(f)
    return ""


def arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=None):
    t, st, d = (title or "").strip(), (sub_title or "").strip(), (desc or "").strip()
    all_info = f"{t} {st} {d}".strip()
    if sport in ("Sci Alpino", "Snowboard"): return estrai_winter_dettagli(sport, all_info, title_text=f"{t} {st}".strip())
    if sport in ("MotoGP", "Formula 1"): return estrai_motori_dettagli(sport, t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, f"{all_info} {cats}", re.I)), "")
    if not comp:
        c_clean = traduci_testo_it((cats or "").strip())
        comp = c_clean if (c_clean and not re.match(r"^(?:sport|sports|altro|altri|evento|tv|spor|fotbal|nogomet|fudbal|labdarúgás|atletica|tennis|tenis|rugby|match\s+sconosciuto)$", c_clean, re.I)) else sport

    if sport == "Basket & NBA" and comp in ("Basket & NBA", "Sports Basketball") and re.search(r"\b(?:serie\s*a|lba|lega\s+basket|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|brescia|trento|sassari|varese|trieste|reggio\s+emilia|treviso|pistoia|scafati|cremona|napoli)\b", all_info, re.I):
        if paese in ("Italia", "DAZN Free Italia") or re.search(r"\b(?:serie\s*a|lba|lega\s+basket)\b", all_info, re.I):
            comp = "Serie A"

    if sport == "Rugby" and comp in ("Rugby", "Sports Rugby"):
        if re.search(r"\b(?:benetton|treviso|zebre|glasgow|leinster|munster|ulster|connacht|cardiff|ospreys|scarlets|dragons|edinburgh|stormers|bulls|sharks)\b", all_info, re.I):
            comp = "United Rugby Championship"
        elif re.search(r"\b(?:stade\s+fran[çc]ais|toulouse|tolosa|racing\s*92|la\s+rochelle|clermont|bordeaux|toulon|lyon|castres|montpellier|perpignan|bayonne|pau|section\s+paloise)\b", all_info, re.I):
            comp = "Top 14"

    if sport in ("Pallavolo", "Pallanuoto") and comp in ("Serie A", "Pallavolo", "Pallanuoto"):
        if re.search(r"\bfemminil[ei]|donne|fineco\b", all_info, re.I): comp = "Serie A1 Femminile"
        elif re.search(r"\bmaschil[ei]|uomini\b", all_info, re.I): comp = "Serie A1 Maschile"

    if sport == "Pallamano" and comp in ("Champions League", "Europa League", "Europei", "Mondiali"):
        low_all = f"{all_info} {cats}".lower()
        if re.search(r"\b(?:femminil[ei]|donne|women|frauen|damen|dames|femmes|feminin|femenin|n[őo]i|[žz]eny|zeny|delo|gy[őo]ri|esbjerg|metz|csm\s+bucure|odense|brest)\b|женщин|әйелдер", low_all):
            comp = f"{comp} Femminile"
        elif re.search(r"\b(?:maschil[ei]|uomini|men|herren|m[äa]nner|hommes|masculin|f[ée]rfi|mu[žz]i|muzi|kiel|magdeburg|veszpr[ée]m|aalborg|f[üu]chse|wis[łl]a|szeged|bar[çc]a)\b|мужчин|ерлер", low_all):
            comp = f"{comp} Maschile"

    fase = estrai_fase_it(f"{all_info} {cats}", sport=sport)
    if fase and fase.lower() not in comp.lower():
        comp = f"{comp} • {fase}"

    match_str = estrai_match_da_testo(t) or estrai_match_da_testo(st) or estrai_match_da_testo(d)
    if match_str:
        match_str = traduci_evento_it(match_str)
        ev = f"NFL: {match_str}" if comp.startswith("NFL") and "nfl" not in match_str.lower() else match_str
    elif st and len(st) >= 4 and st.lower() not in t.lower() and not re.match(r"^(?:sport|202\d|live|diretta|ao\s+vivo|em\s+direto)$", st, re.I):
        ev = traduci_evento_it(f"{t}: {st}" if len(t) < 28 else st)
    else:
        ev = traduci_evento_it(t)

    if re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|calcio|fotbal|fudbal|nogomet|basket|pallavolo|pallamano|nuoto|ciclismo|hockey|rugby|golf|sport|pattinaggio(?:\s+di\s+figura)?)$", ev.strip(), re.I):
        extra_d = _estrai_dettaglio_desc(d, sport)
        if extra_d: ev = extra_d
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    tl, cl = (title_text or "").lower(), (cats_text or "").lower()
    tl_with_cats = f"{tl} {cl}".strip()
    t = (full_text_for_checks or title_text or "").lower()
    t_norm = re.sub(r"\s*[-–—]\s*", " ", t)

    if any(p in t or p in t_norm for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl):
        return None
    if re.search(REPLAY_REGEX, tl) or (re.search(REPLAY_REGEX, t) and not re.search(LIVE_WORDS_REGEX, tl)):
        return None
    if ha_anno_passato(tl) or any(re.search(pat, t) for pat in ESCLUDI_SPORT_REGEX) or re.search(SECONDA_DIVISIONE_REGEX, t) or re.search(CANALI_BR_ESCLUSI_REGEX, t):
        return None
    if re.search(CALCIO_FEMMINILE_REGEX, t) and not re.search(r"\b(?:pallavolo|volley|pallamano|handball|h[áa]zen[áa]|sci|snowboard|biathlon|nuoto|atletica)\b", t):
        return None
    if (re.search(ROMANIA_CALCIO_REGEX, t) and not re.search(EURO_CUPS_REGEX, t)) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid)\b", t) and not re.search(EURO_CUPS_REGEX, t)):
        return None
    if re.search(US_SOCCER_REGEX, t) or re.match(r"^\s*canada\s*$", tl):
        return None
    if not re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|asian\s+cup|olimp)\b", t):
        if re.search(AFRICA_ARAB_CALCIO_REGEX, t) or re.search(BR_STATALE_CALCIO_REGEX, t) or re.search(UZBEK_CALCIO_REGEX, t) or re.search(INDIAN_CALCIO_REGEX, t) or re.search(VENEZUELA_CALCIO_REGEX, t) or re.search(MEXICO_CALCIO_REGEX, t) or re.search(PERU_CALCIO_REGEX, t):
            return None

    is_match_or_race = bool(re.search(r"(\s+-\s+|\s+–\s+|\bvs\.?\b|×|\s+x\s+|\s+@\s+|\s+at\s+|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto3|formula\s*1|f1|formula\s*e|superbike|ufc|qualif\w*|gara|race|rennen|sprint\w*|test|slalom|discesa|super-?g|gigante|semifinale|finale|quarti|ottavi|[čc]tvrtfin[áa]le|osmifin[áa]le)\b)", tl))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t) or re.search(MAGAZINE_NO_MATCH_REGEX, tl) or re.search(MAGAZINE_NO_MATCH_REGEX, t))):
        return None

    def valida_sport(sport_name):
        if sport_name == "Calcio":
            if re.search(r"\b(?:gp|gran\s+premio|grand\s+prix|motogp|moto\s*[23]|formula\s*1|f1|formula\s*e|rennen|trofeo\s+pirelli|superbike|marathon|maratona)\b", t):
                return None
            if re.search(r"\b(?:çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|eurocup\s+women|euroleague\s+women)\b", t):
                return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t):
                if paese not in ("Italia", "DAZN Free Italia", "") or re.search(r"\b(?:brasil|brasileir|argentin|ecuador|colombia|chile|rugby|basket|volley|pallavolo)\b", t):
                    return None
            if paese == "Svizzera" and not re.search(EURO_CUPS_REGEX, t) and (re.search(SWISS_LEAGUE_REGEX, t) or re.search(SWISS_CLUBS_REGEX, t)):
                return None
        elif sport_name == "Basket & NBA":
            if re.search(BASKET_FEMMINILE_REGEX, t):
                return None
            if paese == "Portogallo" or re.search(PT_BASKET_REGEX, t):
                if not re.search(r"\b(?:nba|eurolega|euroleague|eurocup|acb|endesa|fiba|champions\s+league|mondiali|europei)\b", t):
                    return None
        elif sport_name == "College Basket (NCAA)":
            if re.search(BASKET_FEMMINILE_REGEX, t):
                return None
        elif sport_name == "Golf":
            if re.search(r"\b(?:vw|volkswagen|tuning|schraubersoap|gti|tdi|automobil\w*|mini-?golf|minigolf)\b", t):
                return None
        elif sport_name == "Hockey su ghiaccio":
            if not re.search(HOCKEY_ALLOWED_REGEX, t): return None
        elif sport_name == "Pallanuoto":
            if not re.search(ITALIAN_WATERPOLO_REGEX, t): return None
        elif sport_name == "Pallamano":
            if not re.search(HANDBALL_EURO_REGEX, t): return None
        elif sport_name == "Pallavolo":
            if re.search(BR_VOLLEY_MASC_REGEX, t): return None
            if paese == "Brasile YouTube" and not re.search(r"\b(?:vnl|mondiali|world\s+cup|olimp|sul-americano)\b", t): return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t): return None
        elif re.search(r"\bserie\s*b(?:kt)?\b", t):
            return None
        return sport_name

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
    if canale_solo_sport and re.search(r"(\bx\b|vs\.?|×|対|\s-\s|\s–\s|\s—\s|\s·\s|\s@\s|\s/\s|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}-[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,})", tl):
        if re.search(r"\bserie\s*b(?:kt)?\b", t): return None
        if re.search(BASKET_FEMMINILE_REGEX, t): return None
        return "Match Sconosciuto"
    return None
