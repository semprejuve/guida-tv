import re
from urllib.parse import quote_plus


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
        "epg_fallback_url": "https://www.open-epg.com/files/italy.xml.gz",
        "canali": {
            "Rai 1": _ch("https://www.raiplay.it/dirette/rai1", ["rai 1", "rai1", "rai 1 hd"], ["rai1.it", "rai.1.hd..101.it", "rai.1.it"]),
            "Rai 2": _ch("https://www.raiplay.it/dirette/rai2", ["rai 2", "rai2", "rai 2 hd"], ["rai2.it", "rai.2.hd..102.it", "rai.2.it"]),
            "Rai 3": _ch("https://www.raiplay.it/dirette/rai3", ["rai 3", "rai3", "rai 3 hd"], ["rai3.it", "rai.3.hd..103.it", "rai.3.it"]),
            "Rai Sport": _ch("https://www.raiplay.it/dirette/raisport", ["rai sport", "raisport", "rai sport hd", "rai sport + hd"], ["raisport.it", "rai.sport...227.it", "rai.sport.it", "rai.sport.hd.it"], True),
            "RaiPlay": _ch("https://www.raiplay.it/dirette", ["raiplay", "rai play"], ["raiplay.it"]),
            "RaiPlay Sport 1": _ch("https://www.raiplay.it/dirette/raiplaysport1", ["raiplay sport 1", "rai play sport 1", "raiplay sport1"], ["raiplaysport1.it", "raiplay.sport.1.it"], True),
            "RaiPlay Sport 2": _ch("https://www.raiplay.it/dirette/raiplaysport2", ["raiplay sport 2", "rai play sport 2", "raiplay sport2"], ["raiplaysport2.it", "raiplay.sport.2.it"], True),
            "RaiPlay Sport 3": _ch("https://www.raiplay.it/dirette/raiplaysport3", ["raiplay sport 3", "rai play sport 3", "raiplay sport3"], ["raiplaysport3.it", "raiplay.sport.3.it"], True),
            "Canale 5": _ch("https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", ["canale 5", "canale5", "canale 5 hd"], ["canale.5.it", "canale5.it", "canale.5.hd.it"]),
            "Italia 1": _ch("https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", ["italia 1", "italia1", "italia 1 hd"], ["italia.1.it", "italia1.it", "italia.1.hd.it"]),
            "Mediaset Infinity": _ch("https://mediasetinfinity.mediaset.it/diretta", ["mediaset infinity", "mediaset infinity+", "mediaset play"], ["mediaset.infinity.it"]),
            "La7": _ch("https://www.la7.it/dirette-tv", ["la7", "la 7", "la7 hd"], ["la7.it", "la.7.it", "la7.hd.it"]),
            "TV8": _ch("https://tv8.it/streaming", ["tv8", "tv 8", "tv8 hd"], ["tv8.it", "tv8.hd.it", "tv.8.it"]),
            "Cielo": _ch("https://www.cielotv.it/streaming.html", ["cielo", "cielo hd"], ["cielo.it", "cielo.hd.it"]),
            "Nove": _ch("https://www.nove.tv/", ["nove", "nove hd"], ["nove.it", "nove.hd.it"]),
            "DMAX": _ch("https://dmax.it/", ["dmax", "dmax hd"], ["dmax.it", "dmax.hd.it"]),
            "San Marino RTV": _ch("https://www.sanmarinortv.sm/programmi/web-tv", ["san marino rtv", "smrtv", "san marino rtv sport"], override="San Marino"),
            "SuperTennis": _ch("https://www.supertennis.tv/", ["supertennis", "super tennis", "supertennis hd"], ["supertennis.it", "supertennis.hd.it", "super.tennis.it"], True),
            "SuperTennis+": _ch("https://plus.supertennis.tv/", ["supertennis+", "supertennis plus", "supertennix"], sport_only=True),
            "Sportitalia": _ch("https://www.sportitalia.it/", ["sportitalia", "sport italia", "sportitalia hd"], ["sportitalia.it", "sportitalia.hd.it"], True),
            "SoloCalcio": _ch("https://www.sportitalia.it/", ["solocalcio", "solo calcio", "sportitalia solocalcio"], ["solocalcio.it", "solo.calcio.it"], True),
            "FISG TV": _ch("https://www.fisg.tv/", ["fisg tv", "fisg"], sport_only=True),
            "PallamanoTV": _ch("https://www.federhandball.it/pallamanotv/", ["pallamanotv", "pallamano tv"], sport_only=True),
            "Vivo Azzurro TV": _ch("https://www.vivoazzurrotv.it/", ["vivo azzurro tv", "vivo azzurro"], sport_only=True),
            "Flima TV": _ch("https://flima.tv/", ["flima tv", "flima"], sport_only=True),
            "Sportface": _ch("https://www.sportface.it/", ["sportface", "sportface tv", "it: sportface"], sport_only=True),
            "DAZN App Gratis (IT)": _ch("https://www.dazn.com/it-IT/home", ["dazn app gratis", "dazn free it", "dazn gratis"], sport_only=True, tipo="free", override="DAZN Free Italia"),
            "Como TV": _ch("https://tv.comofootball.com/", ["como tv", "comotv"], sport_only=True, tipo="pay"),
            "LBA TV": _ch("https://www.lbatv.com/", ["lba tv", "lbatv", "lega basket tv"], sport_only=True, tipo="pay"),
            "The Rugby Channel": _ch("https://www.therugbychannel.it/", ["the rugby channel"], sport_only=True, tipo="pay"),
            "FEI TV": _ch("https://www.clipmyhorse.tv/", ["fei tv", "fei.tv", "clipmyhorse"], sport_only=True, tipo="pay"),
            "Discovery+": _ch("https://www.discoveryplus.com/it/sport", ["discovery+", "discovery plus"], sport_only=True, tipo="pay"),
            "HBO Max IT": _ch("https://www.max.com/", ["hbo max", "hbo max it", "max it"], sport_only=True, tipo="pay"),
            "NOW": _ch("https://www.nowtv.it/", ["now", "now tv", "nowtv"], sport_only=True, tipo="pay"),
            "Prime Video IT": _ch("https://www.primevideo.com/", ["prime video", "prime video it", "amazon prime", "amazon prime video"], sport_only=True, tipo="pay"),
            "Disney+ IT": _ch("https://www.disneyplus.com/", ["disney+", "disney plus", "disney+ it"], sport_only=True, tipo="pay"),
            "Apple TV": _ch("https://tv.apple.com/", ["apple tv", "apple tv+"], sport_only=True, tipo="pay"),
            "Netflix": _ch("https://www.netflix.com/", ["netflix"], sport_only=False, tipo="pay"),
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
            **{f"Eurosport {i} IT": _ch("https://www.discoveryplus.com/it/sport", [f"eurosport {i}", f"eurosport {i} hd", f"eurosport {i} italia"], [f"eurosport.{i}.it", f"eurosport.{i}.italia.it"], True, "pay") for i in range(3, 7)},
            **{f"DAZN {i} IT": _ch("https://www.dazn.com/it-IT/home", [f"dazn {i}", f"dazn {i} hd", "zona dazn" if i == 1 else f"zona dazn {i}"], [f"dazn.{i}.it.it", f"dazn.{i}.it", f"dazn{i}.it"], True, "pay") for i in range(1, 4)},
        },
    },
    "Germania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/germany.xml.gz",
        "canali": {
            "Das Erste": _ch("https://www.ardmediathek.de/live", ["das erste", "das erste hd", "ard"]),
            "ZDF": _ch("https://www.zdf.de/live-tv", ["zdf", "zdf hd"]),
            "ARD Mediathek": _ch("https://www.ardmediathek.de/sport", ["ard mediathek", "sportschau.de", "ard livestream"], sport_only=True),
            "ZDF Mediathek": _ch("https://www.zdf.de/sport", ["zdf mediathek", "zdf sportstudio live", "zdf livestream"], sport_only=True),
            "RTL": _ch("https://www.rtl.de/", ["rtl", "rtl hd", "rtl television"]),
            "RTL+": _ch("https://plus.rtl.de/", ["rtl+", "rtl plus", "rtl+ sport"], sport_only=True, tipo="pay"),
            "Nitro": _ch("https://www.rtl.de/", ["nitro", "nitro hd", "rtl nitro"]),
            "ProSieben": _ch("https://www.prosieben.de/", ["prosieben", "prosieben hd", "pro7"]),
            "ProSieben MAXX": _ch("https://www.ran.de/", ["prosieben maxx", "prosieben maxx hd", "pro7 maxx"]),
            "Sat.1": _ch("https://www.ran.de/", ["sat.1", "sat 1", "sat1", "sat.1 hd"]),
            "ran.de": _ch("https://www.ran.de/", ["ran", "ran.de", "ran sport", "ran livestream"], sport_only=True),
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
            **{f"Sky Sport {i} DE": _ch("https://www.skysport.de/", [f"sky sport {i}", f"sky sport {i} hd"], sport_only=True, tipo="pay") for i in range(1, 6)},
        },
    },
    "Francia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FR1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/france.xml.gz",
        "canali": {
            "TF1": _ch("https://www.tf1.fr/tf1/direct", ["tf1", "tf1 hd"], ["tf1.fr"]),
            "TF1+": _ch("https://www.tf1.fr/sport", ["tf1+", "tf1 plus", "mytf1"], sport_only=True),
            "France 2": _ch("https://www.france.tv/france-2/direct.html", ["france 2", "france 2 hd"], ["france.2.fr", "france.2..fr"]),
            "France 3": _ch("https://www.france.tv/france-3/direct.html", ["france 3", "france 3 hd"], ["france.3.fr", "france.3..fr"]),
            "France 4": _ch("https://www.france.tv/france-4/direct.html", ["france 4", "france 4 hd"], ["france.4.fr", "france.4..fr"]),
            "France.tv Sport": _ch("https://www.france.tv/sport/", ["france.tv sport", "francetv sport"], sport_only=True),
            "M6": _ch("https://www.m6.fr/", ["m6", "m6 hd"], ["m6.fr"]),
            "M6+": _ch("https://www.m6.fr/", ["m6+", "m6 plus", "6play"], sport_only=True),
            "W9": _ch("https://www.m6.fr/w9", ["w9", "w9 hd"], ["w9.fr"]),
            "L'Équipe": _ch("https://www.lequipe.fr/tv/", ["l'équipe", "l'equipe", "la chaîne l'équipe", "la chaine l'equipe", "lequipe"], ["lequipe.fr", "l'equipe.fr", "la.chaine.l'équipe.fr"], True),
            "L'Équipe Live": _ch("https://www.lequipe.fr/tv/", ["l'équipe live", "lequipe live", "l'equipe live"], sport_only=True),
            "Canal+": _ch("https://www.canalplus.com/", ["canal+", "canal+ hd", "canal plus"], ["canal+.fr", "canal.plus.fr"], False, "pay"),
            "Canal+ Sport": _ch("https://www.canalplus.com/sport/", ["canal+ sport", "canal+ sport hd"], ["canal+.sport.fr", "canal+sport.fr", "canal.sport.fr"], True, "pay"),
            "Canal+ Foot": _ch("https://www.canalplus.com/sport/", ["canal+ foot", "canal+ foot hd"], ["canal+.foot.fr", "canal+foot.fr", "canal.foot.fr"], True, "pay"),
            "Canal+ Sport 360": _ch("https://www.canalplus.com/sport/", ["canal+ sport 360", "canal+ sport360"], ["canal+.sport.360.fr", "canal+sport360.fr"], True, "pay"),
            **{f"Canal+ Live {i}": _ch("https://www.canalplus.com/sport/", [f"canal+ live {i}", f"canal+live {i}"], [f"canal+live.{i}.fr", f"canal+.live.{i}.fr"], True, "pay") for i in range(1, 11)},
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
        "epg_fallback_url": "https://www.open-epg.com/files/unitedkingdom.xml.gz",
        "canali": {
            "BBC One": _ch("https://www.bbc.co.uk/iplayer/live/bbcone", ["bbc one", "bbc one hd", "bbc 1"]),
            "BBC Two": _ch("https://www.bbc.co.uk/iplayer/live/bbctwo", ["bbc two", "bbc two hd", "bbc 2"]),
            "BBC Three": _ch("https://www.bbc.co.uk/iplayer/live/bbcthree", ["bbc three", "bbc three hd", "bbc 3"]),
            "BBC Four": _ch("https://www.bbc.co.uk/iplayer/live/bbcfour", ["bbc four", "bbc four hd", "bbc 4"]),
            "BBC Scotland": _ch("https://www.bbc.co.uk/iplayer/live/bbcscotland", ["bbc scotland", "bbc scotland hd"]),
            "BBC Alba": _ch("https://www.bbc.co.uk/iplayer/live/bbcalba", ["bbc alba", "bbc alba hd"]),
            "BBC iPlayer": _ch("https://www.bbc.co.uk/iplayer", ["bbc iplayer", "iplayer"], ["bbc.iplayer.uk"], True),
            "BBC Red Button": _ch("https://www.bbc.co.uk/sport", ["bbc red button", "bbc rb1", "bbc rb 1", "red button"], ["bbc.red.button.uk", "bbc.rb1.uk"], True),
            "ITV1": _ch("https://www.itv.com/", ["itv1", "itv 1", "itv1 hd", "itv"]),
            "ITV4": _ch("https://www.itv.com/", ["itv4", "itv 4", "itv4 hd"]),
            "ITVX": _ch("https://www.itv.com/", ["itvx", "itv x"], ["itvx.uk"], True),
            "Channel 4": _ch("https://www.channel4.com/", ["channel 4", "channel 4 hd"]),
            "E4": _ch("https://www.channel4.com/now/e4", ["e4", "e4 hd", "channel 4 e4"], ["e4.uk", "e4.hd.uk"]),
            "4seven": _ch("https://www.channel4.com/now/4seven", ["4seven", "4 seven", "4seven hd"], ["4seven.uk", "4seven.hd.uk"]),
            "Channel 5": _ch("https://www.channel5.com/", ["channel 5", "channel 5 hd"]),
            "S4C": _ch("https://www.s4c.cymru/clic/", ["s4c", "s4c hd"]),
            "Sky Sports Main Event": _ch("https://www.skysports.com/", ["sky sports main event", "sky sports main event hd", "sky sports me", "skysp main ev", "sky sp main ev"], ["sky.sports.main.event.uk", "sky.sports.main.event.hd.uk", "skyspmainevhd.uk", "skyspmainev.uk"], True, "pay"),
            "Sky Sports Premier League": _ch("https://www.skysports.com/", ["sky sports premier league", "sky sports premier league hd", "sky sports pl", "skysp pl", "sky sp pl"], ["sky.sports.premier.league.uk", "skysp.pl.hd.uk", "skysp.pl.uk"], True, "pay"),
            "Sky Sports Football": _ch("https://www.skysports.com/", ["sky sports football", "sky sports football hd", "skysp fball", "skysp football", "sky sp football"], ["sky.sports.football.uk", "sky.sports.football.hd.uk", "skysp.fball.hd.uk", "skysp.fball.uk"], True, "pay"),
            "Sky Sports NFL": _ch("https://www.skysports.com/", ["sky sports nfl", "sky sports nfl hd", "skysp nfl", "sky sp nfl"], ["sky.sports.nfl.uk", "sky.sports.nfl.hd.uk", "skyspnfl.uk", "skyspnflhd.uk"], True, "pay"),
            "Sky Sports F1": _ch("https://www.skysports.com/", ["sky sports f1", "sky sports f1 hd", "skysp f1", "sky sp f1", "skysports f1"], ["sky.sports.f1.uk", "sky.sports.f1.hd.uk", "skysp.f1.hd.uk", "skysp.f1.uk"], True, "pay"),
            "Sky Sports Darts": _ch("https://www.skysports.com/", ["sky sports darts", "skysp darts", "sky sports arena darts"], ["sky.sports.darts.uk", "skysp.darts.uk"], True, "pay"),
            "Sky Sports Cricket": _ch("https://www.skysports.com/", ["sky sports cricket", "sky sports cricket hd", "skysp cricket", "skysp cricket hd", "sky spcricket", "sky spcricket hd", "skyspcricket", "sky sp cricket", "skysports cricket"], ["sky.sports.cricket.uk", "sky.sports.cricket.hd.uk", "skysp.cricket.hd.uk", "skysp.cricket.uk"], True, "pay"),
            "Sky Sports Tennis": _ch("https://www.skysports.com/", ["sky sports tennis", "sky sports tennis hd", "skysp tennis", "sky sptennis"], ["sky.sports.tennis.uk", "skysp.tennis.hd.uk", "skysp.tennis.uk"], True, "pay"),
            "Sky Sports Golf": _ch("https://www.skysports.com/", ["sky sports golf", "sky sports golf hd", "skysp golf"], ["sky.sports.golf.uk", "skysp.golf.hd.uk"], True, "pay"),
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
        "epg_fallback_url": "https://www.open-epg.com/files/spain.xml.gz",
        "canali": {
            "La 1": _ch("https://www.rtve.es/play/videos/directo/la-1/", ["la 1", "la 1 hd", "la 1 tve", "tve 1", "tve la 1"], ["la.1.es"]),
            "La 2": _ch("https://www.rtve.es/play/videos/directo/la-2/", ["la 2", "la 2 hd", "la 2 cat", "tve 2"], ["la.2.es"]),
            "Teledeporte": _ch("https://www.rtve.es/play/videos/directo/teledeporte/", ["teledeporte", "teledeporte hd", "tdp"], ["teledeporte.es"], True),
            "RTVE Play": _ch("https://www.rtve.es/play/videos/directos/", ["rtve play", "rtve en directo", "tdp play"], ["rtve.play.es"], True),
            "Cuatro": _ch("https://www.cuatro.com/", ["cuatro", "cuatro hd"], ["cuatro.es"]),
            "Telecinco": _ch("https://www.telecinco.es/", ["telecinco", "telecinco hd"], ["telecinco.es"]),
            "Mitele": _ch("https://www.mitele.es/directo/", ["mitele", "mitele.es"], ["mitele.es"]),
            "Antena 3": _ch("https://www.atresplayer.com/", ["antena 3", "antena 3 hd"], ["antena.3.es"]),
            "laSexta": _ch("https://www.atresplayer.com/", ["lasexta", "la sexta"], ["lasexta.es"]),
            "Be Mad": _ch("https://www.mitele.es/directo/bemad/", ["be mad", "bemad"], ["be.mad.es"]),
            "Energy": _ch("https://www.mitele.es/directo/energy/", ["energy"], ["energy.es"]),
            "TEN": _ch("https://tentv.es/", ["ten"], ["ten.es"]),
            "GOL PLAY": _ch("https://www.golplay.com/", ["gol play", "gol", "gol television"], ["gol.play.es"], True),
            "TV3": _ch("https://www.ccma.cat/3cat/directes/tv3/", ["tv3", "tv3 cat", "3cat tv3"], ["tv3.es", "tv3cat.es"]),
            "Esport3": _ch("https://www.ccma.cat/3cat/directes/esport3/", ["esport3", "esport 3"], ["esport.3.es"], True),
            "3Cat": _ch("https://www.ccma.cat/3cat/directes/", ["3cat", "3cat esport3", "ccma 3cat"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/unitedstates.xml.gz",
        "canali": {
            # FAST / Free USA
            "Yahoo Sports Network": _ch("https://www.yahoosports.tv/", ["yahoo! sports network", "yahoo sports network", "yahoo sports"], ["yahoo!.sports.network.us2", "yahoo.sports.network.us2", "yahoo!.sports.network.plex"], True),
            "FanDuel TV Extra": _ch("https://www.fanduel.com/watch", ["fanduel tv extra", "fanduel tv", "fanduel extra"], ["fanduel.tv.extra.us2", "fanduel.tv.extra.plex", "fanduel-tv-extra"], True),
            "CBS Sports Golazo": _ch("https://www.cbssports.com/watch/cbs-sports-golazo-network/", ["cbs sports golazo network", "cbs sports golazo", "golazo network"], ["cbs.sports.golazo.network.us2", "cbs.sports.golazo.network.plex"], True),
            "beIN SPORTS XTRA": _ch("https://www.beinsports.com/en-us/bein-sports-xtra", ["bein sports xtra", "bein sports xtra hd", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], ["bein.sports.xtra.us2", "bein.sports.xtra.plex"], True),
            "FIFA+": _ch("https://www.plus.fifa.com/", ["fifa+", "fifa plus"], ["fifa+.us2", "fifa+.plex"], True),
            "Telemundo Deportes Ahora": _ch("https://www.telemundo.com/deportes", ["telemundo deportes ahora"], ["telemundo.deportes.ahora.us2"], True),
            "Fubo Sports Network": _ch("https://www.fubosportsnetwork.com/", ["fubo sports network", "fubo sports"], ["fubo.sports.network.us2", "fubo.sports.network.plex"], True),
            "Tennis Channel 2": _ch("https://www.tennischannel.com/", ["tennis channel 2", "the tennis channel 2", "t2"], ["tennis.channel.2.us2", "t2.us2"], True),
            "Roku Sports Channel": _ch("https://therokuchannel.roku.com/", ["roku sports channel", "the roku sports channel"], ["roku.sports.channel.us2"], True),
            "Tubi USA": _ch("https://tubitv.com/live", ["tubi", "tubi usa", "tubi tv", "fox on tubi"], ["tubi.us2", "tubi.plex"], True),
            "Pluto TV Sports": _ch("https://pluto.tv/", ["pluto tv sports", "pluto sports", "pluto tv deportes"], ["pluto.tv.sports.us2", "pluto.sports.plex"], True),
            "Stadium": _ch("https://watchstadium.com/", ["stadium", "watch stadium", "stadium sports"], ["stadium.us2", "stadium.plex"], True),
            "TrillerTV": _ch("https://www.trillertv.com/", ["trillertv", "triller tv", "triller tv free", "fite"], ["trillertv.us2", "triller.tv.us2"], True),
            "ViX": _ch("https://vix.com/", ["vix", "vix gratis", "vix free", "vix deportes"], ["vix.us2", "vix.mx"], True),
            # OTA Nazionali USA (FREE - niente locali/regionali)
            "The CW": _ch("https://www.cwtv.com/", ["the cw", "cw", "cw network"], ["cw.us2", "the.cw.us2"]),
            "FOX": _ch("https://www.foxsports.com/", ["fox", "fox hd", "fox network", "fox east"], ["fox.us2", "fox.east.us2", "fox.us"]),
            "CBS": _ch("https://www.cbssports.com/", ["cbs", "cbs hd", "cbs network", "cbs east"], ["cbs.us2", "cbs.east.us2", "cbs.us"]),
            "NBC": _ch("https://www.nbcsports.com/", ["nbc", "nbc hd", "nbc network", "nbc east"], ["nbc.us2", "nbc.east.us2", "nbc.us"]),
            "ABC": _ch("https://abc.com/", ["abc", "abc hd", "abc network", "abc east"], ["abc.us2", "abc.east.us2", "abc.us"]),
            # Cable & Streaming Nazionali USA (PAY - zero RSN regionali)
            "USA Network": _ch("https://www.usanetwork.com/", ["usa network", "usa network hd", "usa network east", "usa"], ["usa.network.us2", "usa.east.us2", "usa.us2", "usa.us"], True, "pay"),
            "CBS Sports Network": _ch("https://www.cbssports.com/cbssn/", ["cbs sports network", "cbs sports network hd", "cbssn", "cbs sports net"], ["cbs.sports.network.us2", "cbssn.us2", "cbs.sports.net.us2"], True, "pay"),
            "TNT": _ch("https://www.tntdrama.com/", ["tnt", "tnt hd", "tnt east"], ["tnt.us2", "tnt.east.us2", "tnt.us"], True, "pay"),
            "truTV": _ch("https://www.trutv.com/", ["trutv", "tru tv", "trutv east"], ["trutv.us2", "trutv.east.us2"], True, "pay"),
            "Peacock": _ch("https://www.peacocktv.com/sports", ["peacock", "peacock tv", "peacock premium"], ["peacock.us2"], True, "pay"),
            "Telemundo": _ch("https://www.telemundo.com/deportes", ["telemundo", "telemundo hd", "telemundo east"], ["telemundo.us2", "telemundo.east.us2"], False, "pay"),
            "Universo": _ch("https://www.nbcuniverso.com/", ["universo", "nbc universo", "universo hd"], ["universo.us2", "nbc.universo.us2"], False, "pay"),
            "Univision": _ch("https://www.univision.com/", ["univision", "univision hd", "univision east"], ["univision.us2", "univision.east.us2"], False, "pay"),
            "UniMás": _ch("https://www.unimas.com/", ["unimás", "unimas", "unimas east"], ["unimas.us2", "unimas.east.us2"], False, "pay"),
            "Apple TV": _ch("https://tv.apple.com/", ["apple tv", "apple tv+", "mls season pass"], sport_only=True, tipo="pay"),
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
            "ViX": _ch("https://vix.com/", ["vix", "vix gratis", "vix free"], sport_only=True),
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
            "Caracol Play": _ch("https://play.caracoltv.com/", ["caracol play", "gol caracol play"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/switzerland.xml.gz",
        "canali": {
            "RSI La 2": _ch("https://www.rsi.ch/play/tv", ["rsi la 2", "rsi la2", "rsi la 2 hd"], ["rsi.la.2.ch", "rsi.la2.ch"]),
            "RSI Play": _ch("https://www.rsi.ch/play/tv", ["rsi play", "rsi sport", "play rsi", "rsi web"], sport_only=True),
        },
    },
    "Austria": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AT1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/austria.xml.gz",
        "canali": {
            "ServusTV": _ch("https://www.servustv.com/sport/", ["servustv", "servus tv", "servustv österreich", "servustv hd"], ["servus.tv.at", "servustv.at"]),
            "ORF 1": _ch("https://on.orf.at/live", ["orf 1", "orf1", "orf 1 hd", "orf eins", "orf eins hd"], ["orf.1.at", "orf1.at", "orf.1.hd.at"]),
            "ORF SPORT +": _ch("https://on.orf.at/live", ["orf sport +", "orf sport+", "orf sport plus", "orf sport + hd"], ["orf.sport.at", "orf.sport+.at", "orfsport.at", "orf.sport.plus.at"], True),
            "ORF ON": _ch("https://on.orf.at/live", ["orf on", "orf.on", "orf tvthek"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/netherlands.xml.gz",
        "canali": {
            "NPO 1": _ch("https://npo.nl/start/live/npo-1", ["npo 1", "npo 1 hd"]),
            "NPO 2": _ch("https://npo.nl/start/live/npo-2", ["npo 2", "npo 2 hd"]),
            "NPO 3": _ch("https://npo.nl/start/live/npo-3", ["npo 3", "npo 3 hd"]),
            "NOS.nl": _ch("https://nos.nl/sport", ["nos", "nos.nl", "nos sport", "nos live"], ["nos.nl", "nos.sport.nl"], True),
            "Ziggo Sport Free": _ch("https://www.ziggosport.nl/", ["ziggo sport free", "ziggo sport gratis"], sport_only=True),
        },
    },
    "Svezia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_SE1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/sweden.xml.gz",
        "canali": {
            "SVT 1": _ch("https://www.svtplay.se/kanaler/svt1", ["svt1", "svt 1", "svt1 hd"]),
            "SVT 2": _ch("https://www.svtplay.se/kanaler/svt2", ["svt2", "svt 2", "svt2 hd"]),
            "SVT24": _ch("https://www.svtplay.se/kanaler/svt24", ["svt24", "svt 24"]),
            "SVT Play": _ch("https://www.svtplay.se/kategori/sport", ["svt play", "svtplay"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/norway.xml.gz",
        "canali": {
            "NRK 1": _ch("https://tv.nrk.no/direkte/nrk1", ["nrk1", "nrk 1", "nrk1 hd"]),
            "NRK 2": _ch("https://tv.nrk.no/direkte/nrk2", ["nrk2", "nrk 2", "nrk2 hd"]),
            "NRK 3": _ch("https://tv.nrk.no/direkte/nrk3", ["nrk3", "nrk 3"]),
            "NRK TV": _ch("https://tv.nrk.no/kategori/sport", ["nrk tv", "nrk sport", "nrk nett-tv"], sport_only=True),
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
            "TV 2 DK": _ch("https://play.tv2.dk/", ["tv 2", "tv2", "tv 2 dk", "tv2 dk", "tv 2 hd", "tv2 hd"], ["tv2.dk", "tv.2.dk", "tv2.hd.dk"], False, "pay"),
            "TV 2 Sport DK": _ch("https://play.tv2.dk/", ["tv 2 sport", "tv2 sport", "tv 2 sport dk", "tv2 sport hd"], ["tv2.sport.dk", "tv.2.sport.dk"], True, "pay"),
            "TV 2 Sport X DK": _ch("https://play.tv2.dk/", ["tv 2 sport x", "tv2 sport x", "tv 2 sport x hd", "tv2 sport x hd"], ["tv2.sport.x.dk", "tv.2.sport.x.dk"], True, "pay"),
        },
    },
    "Finlandia": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FI1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/finland.xml.gz",
        "canali": {
            "Yle TV1": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv1", ["yle tv1", "tv1", "yle tv1 hd"]),
            "Yle TV2": _ch("https://areena.yle.fi/tv/ohjelmat/yle-tv2", ["yle tv2", "tv2", "yle tv2 hd"]),
            "Yle Teema & Fem": _ch("https://areena.yle.fi/tv/ohjelmat/yle-teema-fem", ["yle teema & fem", "yle teema/fem", "yle teema", "yle fem", "teema & fem"]),
            "Yle Areena": _ch("https://areena.yle.fi/tv/urheilu", ["yle areena", "areena"], sport_only=True),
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
            "SBS On Demand": _ch("https://www.sbs.com.au/ondemand/live", ["sbs on demand", "sbs ondemand", "sbs sport"], sport_only=True),
            "SBS Viceland": _ch("https://www.sbs.com.au/ondemand/live", ["sbs viceland", "sbs viceland hd", "viceland"]),
            "NITV": _ch("https://www.sbs.com.au/ondemand/live", ["nitv", "nitv hd"]),
            "ABC TV": _ch("https://iview.abc.net.au/", ["abc tv", "abc", "abc hd"]),
            "Channel 7": _ch("https://7plus.com.au/live-tv", ["channel 7", "7", "7hd", "seven"]),
            "7plus": _ch("https://7plus.com.au/live-tv", ["7plus", "7plus sport", "seven plus"], sport_only=True),
            "7mate": _ch("https://7plus.com.au/live-tv", ["7mate", "7mate hd", "7mate sydney", "7mate melbourne", "7mate brisbane", "7mate adelaide", "7mate perth", "7mate hobart"]),
            "7two": _ch("https://7plus.com.au/live-tv", ["7two", "7two hd"]),
            "Channel 9": _ch("https://www.9now.com.au/live-tv", ["channel 9", "9", "9hd", "nine"]),
            "9Now": _ch("https://www.9now.com.au/live-tv", ["9now", "9now sport", "nine now"], sport_only=True),
            "9Gem": _ch("https://www.9now.com.au/live-tv", ["9gem", "9gem hd", "gem"]),
            "Network 10": _ch("https://10play.com.au/live", ["10", "network 10", "ten", "10 hd"]),
            "10 Play": _ch("https://10play.com.au/live", ["10 play", "10play", "ten play"], sport_only=True),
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
            "TVNZ+": _ch("https://www.tvnz.co.nz/livetv", ["tvnz+", "tvnz plus", "tvnz sport"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/canada.xml.gz",
        "canali": {
            "CBC": _ch("https://gem.cbc.ca/live", ["cbc", "cbc tv", "cbc toronto", "cbct"]),
            "CBC Gem": _ch("https://gem.cbc.ca/live", ["cbc gem", "cbc sports", "cbc sports (stream)"], sport_only=True),
            "ICI Télé": _ch("https://ici.tou.tv/", ["ici télé", "ici radio-canada télé", "radio-canada"]),
        },
    },
    "Giappone": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_JP2.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_JP1.xml.gz",
        "canali": {
            "ABEMA": _ch("https://abema.tv/", ["abema", "abema tv", "abema sports"], sport_only=True),
            "TVer": _ch("https://tver.jp/live", ["tver", "tver jp", "tver live"], sport_only=True),
            "NHK G": _ch("https://tver.jp/live", ["nhk g", "nhk総合"]),
            "NHK BS": _ch("https://www.nhk.jp/", ["nhk bs", "nhk bs1"]),
            "Nippon TV": _ch("https://tver.jp/live", ["ntv", "nippon tv", "日テレ"]),
            "TV Asahi": _ch("https://tver.jp/live", ["tv asahi", "テレビ朝日"]),
            "TBS JP": _ch("https://tver.jp/live", ["tbs", "tbsテレビ"]),
            "Fuji TV": _ch("https://tver.jp/live", ["fuji tv", "フジテレビ"]),
            "TV Tokyo": _ch("https://tver.jp/live", ["tv tokyo", "テレビ東京"]),
        },
    },
    "Cina": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/china.xml.gz",
        "canali": {
            "CCTV-5": _ch("https://tv.cctv.com/live/cctv5/", ["cctv-5", "cctv5", "cctv 5", "cctv-5 hd"], ["cctv5.cn", "cctv.5.cn"], True),
            "CCTV-5+": _ch("https://tv.cctv.com/live/cctv5plus/", ["cctv-5+", "cctv5+", "cctv 5+", "cctv-5 plus"], ["cctv5+.cn", "cctv.5.plus.cn"], True),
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
    "Azerbaigian": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/azerbaijan.xml.gz",
        "canali": {
            "CBC Sport AZ": _ch("https://cbcsport.az/live/", ["cbc sport", "cbc sport hd", "cbc sport az"], ["cbc.sport.az"], True),
            "İctimai TV": _ch("https://itv.az/canli-yayim", ["ictimai tv", "i̇ctimai tv", "itv az", "ictimai"], ["ictimai.az", "itv.az"]),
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
            "Pro Arena": _ch("https://voyo.ro/", ["pro arena", "proarena", "pro x"], ["pro.arena.ro", "pro.arena.hd.ro"], True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/portugal.xml.gz",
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
        "epg_fallback_url": "https://www.open-epg.com/files/poland.xml.gz",
        "canali": {
            "TVP 1": _ch("https://sport.tvp.pl/", ["tvp 1", "tvp 1 hd", "tvp1"], ["tvp.1.pl", "tvp.1.hd.pl"]),
            "TVP 2": _ch("https://sport.tvp.pl/", ["tvp 2", "tvp 2 hd", "tvp2"], ["tvp.2.pl", "tvp.2.hd.pl"]),
            "TVP 3": _ch("https://sport.tvp.pl/", ["tvp 3", "tvp3", "tvp 3 hd"], ["tvp.3.pl", "tvp3.pl", "tvp.3.hd.pl"]),
            "TVP Sport": _ch("https://sport.tvp.pl/", ["tvp sport", "tvp sport hd"], ["tvp.sport.pl", "tvp.sport.hd.pl"], True),
            "TVP Sport Online": _ch("https://sport.tvp.pl/transmisje", ["tvp sport online", "tvp vod", "sport.tvp.pl", "tvp sport app"], sport_only=True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/greece.xml.gz",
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
            "RING BG": _ch("https://btvplus.bg/", ["ring", "ring.bg", "ring bg", "ring hd", "btv ring", "ринг"], ["ring.bg", "ring.hd.bg"], True, "pay"),
            **{f"MAX Sport {i}": _ch("https://www.a1.bg/max-sport", [f"max sport {i}", f"max sport {i} hd"], [f"max.sport.{i}.bg", f"max.sport.{i}.hd.bg"], True, "pay") for i in range(1, 5)},
        },
    },
    "Malta": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_MT1.xml.gz",
        "canali": {
            "TVM": _ch("https://tvmi.mt/live/1", ["tvm", "tvm hd"]),
            "TVM+": _ch("https://tvmi.mt/live/3", ["tvm+", "tvm plus", "tvm 2", "tvm2", "tvm news+"]),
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
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "epg_fallback_url": "https://epgshare01.online/epgshare01/epg_ripper_TR3.xml.gz",
        "canali": {
            "TRT 1": _ch("https://www.trtizle.com/canli/tv/trt-1", ["trt 1", "trt1", "trt 1 hd"], ["trt.1.tr", "trt1.tr", "trt.1.hd.tr"]),
            "TRT Spor": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", ["trt spor", "trt spor hd"], ["trt.spor.hd.tr", "trt.spor.tr", "trtspor.tr"], True),
            "TRT Spor Yıldız": _ch("https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr", "trtsporyildiz.tr"], True),
            "tabii": _ch("https://www.tabii.com/", ["tabii", "trt tabii", "tabii tv"], ["tabii.tr", "tabii.1.tr"], True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/czechia.xml.gz",
        "canali": {
            "ČT sport": _ch("https://sport.ceskatelevize.cz/", ["čt sport", "ct sport", "čt sport hd", "ct sport hd", "ct4 sport"], ["ct.sport.cz", "ctsport.cz", "ct.sport.hd.cz"], True),
            "ČT sport Plus": _ch("https://sport.ceskatelevize.cz/", ["čt sport plus", "ct sport plus", "ct sport+"], ["ct.sport.plus.cz"], True),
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
            "STVR :Šport": _ch("https://www.stvr.sk/televizia/sport", ["stvr :šport", "rtvs šport", ":šport", "sport stvr", "rtvs sport"], ["sport.sk", "rtvs.sport.sk", "stvr.sport.sk"], True),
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
        "epg_fallback_url": "https://www.open-epg.com/files/hungary.xml.gz",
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
                for i in range(1, 6)
            },
            "Arena Tenis RS": _ch("https://www.tvarenasport.com/", ["arena tenis", "arena tennis", "tv arena tenis", "arena sport tenis"], ["arena.tenis.rs", "arena.tennis.rs"], True, "pay"),
            "Arena Adrenalin RS": _ch("https://www.tvarenasport.com/", ["arena adrenalin", "arena sport adrenalin", "arena adrenalin rs"], ["arena.adrenalin.rs", "arena.sport.adrenalin.rs"], True, "pay"),
            "Arena Sport 1x2 RS": _ch("https://www.tvarenasport.com/", ["arena sport 1x2", "arena 1x2"], ["arena.sport.1x2.rs", "arena.1x2.rs"], True, "pay"),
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
            **{f"Arena Sport {i} HR": _ch("https://www.tvarenasport.hr/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} hr"], [f"arena.sport.{i}.hd.hr", f"arena.sport.{i}.hr"], True, "pay") for i in range(1, 6)},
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
            **{f"Arena Sport {i} BA": _ch("https://www.tvarenasport.ba/", [f"arena sport {i}", f"arena sport {i} hd", f"arena sport {i} ba", f"arena sport {i} bh", f"arena sport {i} bih"], [f"arena.sport.{i}.hd.(bih).ba", f"arena.sport.{i}.(bih).ba", f"arena.sport.{i}.ba", f"arena.sport.{i}.bih.ba"], True, "pay") for i in range(1, 6)},
        },
    },
    "Albania": {
        "allow_auto": False,
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AL1.xml.gz",
        "epg_fallback_url": "https://www.open-epg.com/files/albania.xml.gz",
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
            "SportyTV": _ch("https://tvguide.etv.co.za/guide/SportyTV%20SA", ["sportytv", "sporty tv", "sportytv sa", "sporty tv sa", "sportytv hd"], sport_only=True),
        },
    },
    "Marocco": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/morocco.xml.gz",
        "canali": {
            "Arryadia": _ch("https://arryadia.snrt.ma/", ["arryadia", "arryadia hd", "arriyadia", "snrt arryadia"], sport_only=True),
        },
    },
    "Algeria": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/algeria.xml.gz",
        "canali": {
            "TV6 DZ": _ch("https://www.entv.dz/", ["tv6", "tv6 dz", "entv 6", "algeria tv6"], sport_only=True),
            "ENTV": _ch("https://www.entv.dz/", ["entv", "programme national", "algerie 1"]),
        },
    },
    "Tunisia": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/tunisia.xml.gz",
        "canali": {
            "Watania 1": _ch("https://www.watania1.tn/", ["watania 1", "al watania 1", "wataniya 1"]),
            "Watania 2": _ch("https://www.watania2.tn/", ["watania 2", "al watania 2", "wataniya 2"]),
        },
    },
    "Costa d'Avorio": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/ivorycoast.xml.gz",
        "canali": {
            "RTI 1 CI": _ch("https://www.rti.ci/", ["rti 1", "rti1", "rti 1 ci"]),
            "RTI 2 CI": _ch("https://www.rti.ci/", ["rti 2", "rti2", "rti 2 ci"]),
        },
    },
    "Togo": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/togo.xml.gz",
        "canali": {
            "TVT TG": _ch("https://www.tvt.tg/", ["tvt", "tvt togo", "television togolaise"]),
        },
    },
    "Ghana": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/ghana.xml.gz",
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
    "Qatar": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/qatar.xml.gz",
        "canali": {
            "Alkass One": _ch("https://shoof.alkass.net/", ["alkass one", "alkass 1", "al kass 1", "alkass sports 1"], sport_only=True),
            "Alkass Two": _ch("https://shoof.alkass.net/", ["alkass two", "alkass 2", "al kass 2", "alkass sports 2"], sport_only=True),
        },
    },
    "Kuwait": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/kuwait.xml.gz",
        "canali": {
            "Kuwait Sport TV": _ch("https://media.gov.kw/", ["kuwait sport", "ktv sport", "kuwait sports", "ktv sports"], sport_only=True),
        },
    },
    "Bahrein": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/bahrain.xml.gz",
        "canali": {
            "Bahrain Sports 1": _ch("https://www.bahrain.bh/", ["bahrain sports 1", "bahrain sport 1", "bahrain sports"], sport_only=True),
            "Bahrain Sports 2": _ch("https://www.bahrain.bh/", ["bahrain sports 2", "bahrain sport 2"], sport_only=True),
        },
    },
    "Oman": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/oman.xml.gz",
        "canali": {
            "Oman Sports": _ch("https://ayn.om/", ["oman sports", "oman sport", "oman sports hd"], sport_only=True),
        },
    },
    "Giordania": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/jordan.xml.gz",
        "canali": {
            "Jordan Sports": _ch("https://jrtv.gov.jo/", ["jordan sports", "jordan sport"], sport_only=True),
        },
    },
    "Iran": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/iran.xml.gz",
        "canali": {
            "IRIB Varzesh": _ch("https://varzeshtv.ir/", ["irib varzesh", "varzesh tv", "varzesh"], sport_only=True),
        },
    },
    "Egitto": {
        "allow_auto": False,
        "epg_url": "https://www.open-epg.com/files/egypt.xml.gz",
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
            "Waves OTT": _ch("https://wavespb.com/", ["waves", "waves ott", "prasar bharati waves"], sport_only=True),
            "YouTube IN": _ch("https://www.youtube.com/", ["youtube in", "youtube india"], sport_only=True),
            "ZEE5": _ch("https://www.zee5.com/sports", ["zee5", "zee 5", "zee5 sports", "zee5 free"], sport_only=True, tipo="free"),
        },
    },
}

FAST_GLOBAL_CHANNELS = {
    "Yahoo Sports Network": {"link": "https://www.yahoosports.tv/", "tipo": "free", "sport_only": True, "alias": ["yahoo! sports network", "yahoo sports network", "yahoo sports"], "ids": ["yahoo!.sports.network.plex", "yahoo.sports.network.plex", "yahoo.sports.network"]},
    "FanDuel TV Extra": {"link": "https://www.fanduel.com/watch", "tipo": "free", "sport_only": True, "alias": ["fanduel tv extra", "fanduel tv", "fanduel extra"], "ids": ["fanduel.tv.extra.plex", "fanduel-tv-extra"]},
    "CBS Sports Golazo": {"link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "tipo": "free", "sport_only": True, "alias": ["cbs sports golazo network", "cbs sports golazo"], "ids": ["cbs.sports.golazo.network.plex", "cbs-sports-golazo-network"]},
    "beIN SPORTS XTRA": {"link": "https://www.beinsports.com/en-us/bein-sports-xtra", "tipo": "free", "sport_only": True, "alias": ["bein sports xtra", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], "ids": ["bein.sports.xtra.plex", "bein-sports-xtra"]},
    "FIFA+": {"link": "https://www.plus.fifa.com/", "tipo": "free", "sport_only": True, "alias": ["fifa+", "fifa plus", "fifa+ en español"], "ids": ["fifa+.plex", "fifa.plus"]},
    "UEFA.tv": {"link": "https://www.uefa.tv/", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["uefa.tv", "uefa tv"], "ids": ["uefa.tv", "uefatv"]},
    "EHF TV": {"link": "https://ehftv.com/", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["ehf tv", "ehftv", "ehf.tv"], "ids": ["ehf.tv", "ehftv"]},
    "Telemundo Deportes Ahora": {"link": "https://www.telemundo.com/deportes", "tipo": "free", "sport_only": True, "alias": ["telemundo deportes ahora"], "ids": ["telemundo.deportes.ahora.plex"]},
    "Fubo Sports Network": {"link": "https://www.fubosportsnetwork.com/", "tipo": "free", "sport_only": True, "alias": ["fubo sports network", "fubo sports"], "ids": ["fubo.sports.network.plex", "fubo-sports-network"]},
    "Tennis Channel 2": {"link": "https://www.tennischannel.com/", "tipo": "free", "sport_only": True, "alias": ["tennis channel 2", "the tennis channel 2", "t2"], "ids": ["tennis.channel.2.plex", "t2.plex"]},
    "Roku Sports Channel": {"link": "https://therokuchannel.roku.com/", "tipo": "free", "sport_only": True, "alias": ["roku sports channel", "the roku sports channel"], "ids": ["roku.sports.channel"]},
    "Tubi USA": {"link": "https://tubitv.com/live", "tipo": "free", "sport_only": True, "alias": ["tubi", "tubi usa", "fox on tubi"], "ids": ["tubi.plex", "tubi.us2"]},
    "Pluto TV Sports": {"link": "https://pluto.tv/", "tipo": "free", "sport_only": True, "alias": ["pluto tv sports", "pluto sports", "pluto tv deportes", "deportes pluto", "telefe deportes"], "ids": ["pluto.tv.sports", "pluto.sports.plex"]},
    "Stadium": {"link": "https://watchstadium.com/", "tipo": "free", "sport_only": True, "alias": ["stadium", "watch stadium", "stadium sports"], "ids": ["stadium.plex", "stadium.us2"]},
    "TrillerTV": {"link": "https://www.trillertv.com/", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["trillertv", "triller tv", "triller tv free", "fite"], "ids": ["trillertv.plex", "triller.tv"]},
    "Red Bull TV": {"link": "https://www.redbull.com/int-en/channels", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["red bull tv", "redbull tv"], "ids": ["red.bull.tv.plex", "redbull.tv"]},
    "World Athletics+": {"link": "https://worldathletics.org/watch", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["world athletics+", "world athletics plus", "world athletics"]},
    "Olympics.com": {"link": "https://www.olympics.com/it/", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["olympics.com", "olympic channel"]},
    "Eurovision Sport": {"link": "https://eurovisionsport.com/", "tipo": "free", "sport_only": True, "paese_override": "Europa", "alias": ["eurovision sport", "it: eurovision sport", "biathlonworld"]},
    "Ski & Snowboard World Cup": {"link": "https://www.youtube.com/@skiandsnowboardworldcup", "tipo": "free", "sport_only": True, "paese_override": "USA", "alias": ["ski & snowboard world cup", "ski and snowboard world cup", "fis tv"]},
    "Sportface": {"link": "https://www.sportface.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["sportface", "sportface tv", "it: sportface"]},
    "Sportitalia": {"link": "https://www.sportitalia.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["sportitalia", "sportitalia hd"]},
    "SoloCalcio": {"link": "https://www.sportitalia.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["solocalcio", "solo calcio", "sportitalia solocalcio"]},
}

GLOBAL_FREE_YOUTUBE_CHANNELS = [
    ("World Table Tennis (YouTube)", "YouTube", "wttglobal", "https://www.youtube.com/@wttglobal", True, "Tennistavolo"),
    ("World Aquatics (YouTube)", "YouTube", "WorldAquatics", "https://www.youtube.com/@WorldAquatics", True, "Nuoto"),
    ("Wanda Diamond League (YouTube)", "YouTube", "diamondleague", "https://www.youtube.com/@diamondleague", True, "Atletica"),
    ("IJF Judo (YouTube)", "YouTube", "judo", "https://www.youtube.com/@judo", True, "Judo & Lotta"),
    ("Olympics (YouTube)", "YouTube", "Olympics", "https://www.youtube.com/@Olympics", True, ""),
    ("Eurovision Sport (YouTube)", "YouTube", "EurovisionSport", "https://www.youtube.com/@EurovisionSport", True, ""),
    ("Channel 4 Sport (YouTube)", "Inghilterra YouTube", "Channel4Sport", "https://www.youtube.com/@Channel4Sport", True, ""),
    ("DAZN Women's Football (YouTube)", "YouTube", "DAZNWomensFootball", "https://www.youtube.com/@DAZNWomensFootball", True, "Calcio"),
    ("BWF TV (YouTube)", "YouTube", "BWF", "https://www.youtube.com/@BWF", True, "Badminton"),
    ("Ski & Snowboard World Cup (YouTube)", "YouTube", "skiandsnowboardworldcup", "https://www.youtube.com/@skiandsnowboardworldcup", True, "Sci Alpino"),
    ("Bundesliga Myanmar (YouTube)", "Myanmar YouTube", "bundesliga", "https://www.youtube.com/@bundesliga", True, "Calcio"),
]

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
    "Band", "Esporte na Band (YouTube)", "N Sports", "N Sports (YouTube)", "Premiere", "Premiere 2", "Premiere 3",
    "ESPN+", "ESPN MX", "ESPN 2 MX", "ESPN 3 MX", "ESPNU", "DAZN UK",
    "TSN", "Sportsnet", "Sportsnet One", "Sportsnet 360", "RDS", "RDS2", "RDS Info",
    "Unbeaten", "On Patrol: Live", "Sports Illustrated TV", "SI TV",
    "Fox Cricket", "Fox Soccer Plus", "FOX Sports", "CHSN", "MSG", "MSG 2", "MSG Sportsnet", "Willow", "Willow Sports", "Altitude",
    "Monumental Sports Network", "Gulf Coast Sports and Entertainment Network", "SPACE",
    "NBA League Pass", "CNBC", "NBC Sports NOW", "NBC Universo",
    "CBS Sports HQ", "Paramount+ US", "Paramount+ BR",
    "Fast Sports", "ViX Premium", "TUDN",
    "Claro Sports", "Claro Sports 1", "Claro Sports 2", "Claro Sports (YouTube)", "A Bola TV",
    "Vôlei Brasil / CBV (YouTube)", "NBB (YouTube)", "LFCTV", "Gallop TV",
    "Ayozat TV", "Viaplay TV", "Viaplay TV NL",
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
    "Outside", "Outside TV", "Outside+", "Canal 5 MX", "RIK 1", "RIK 2", "Omega CY", "Sigma CY", "ANT1 CY", "Alpha CY", "MASL+",
    "TyC Sports Play", "Unite8 Sports 1", "Unite8 Sports 2", "JioHotstar", "Sony LIV", "FanCode", "tabii Spor",
    "Arena Fight", "Arena Fight RS", "Arena Fight HR", "Arena Fight BA",
    "Arena Sport 6 RS", "Arena Sport 7 RS", "Arena Sport 8 RS", "Arena Sport 9 RS", "Arena Sport 10 RS",
    "Arena Sport 6 HR", "Arena Sport 6 BA",
    "LMC", "LMC 1", "LMC 2", "LMC 3", "LMC 4", "Movies Action", "Action Movies",
}
REMOVED_CHANNELS_LOW = {c.lower() for c in REMOVED_CHANNELS}

HARD_BLOCKED_RE = re.compile(
    r"^(?:espnu|espn\s*u|"
    r"cbs\s*sports?\s*hq|nfl\s*channel|f1\s*channel|pga\s*tour|uefa\s*champions\s*league|mlb(?:\s*channel)?|"
    r"nba(?:\s*fast)?(?:\s*channel)?|nhl(?:\s*channel)?|fox\s*sports?(?:\s*now)?|si\s*tv|tennis\+|pfl(?:\s+mma)?|team\s+usa\s+tv|"
    r"azteca\s+deportes\s+network|canela(?:\.tv)?\s*deportes?|estrella(?:\s*tv)?\s*deportes?|fuel\s*tv|ryz\b.*|hbcugo\b.*|"
    r"acc\s*(?:digital|network)\b.*|big\s*12\b.*|speed\s*sport\b.*|racing\s*america\b.*|floracing\b.*|scripps\s*sports?\b.*|"
    r"one\s+championship\s+tv|vix\s+premium|fast\s*sports?|outside(?:\s*(?:tv|\+))?|canal\s*5\s*mx|masl\+?|"
    r"rsi\s*la\s*1(?:\s*hd)?|srf\s*(?:1|2|zwei|info)(?:\s*hd)?|rts\s*(?:un|deux)(?:\s*hd)?|band(?:\s*tv|\s*sp)?|rptv|tv5\s*ph|ptv\s*4)$|"
    r"\b(?:viaplay\s*tv|a\s*bola\s*tv|tudn|ayozat\w*|claro\s*sports?|v[ôo]lei\s*brasil|"
    r"arena\s*fight(?:\s+(?:rs|hr|ba))?|arena\s*sport\s*(?:[6-9]|10)\b|\blmc(?:\s*\d+)?\b|movies?\s*action|action\s*movies?|"
    r"bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfctv|gallop\s*tv|btv\d*|sporting\s*tv|porto\s*canal|one\s*soccer|fox\s*(?:cricket|soccer)|"
    r"monumental\s*sports|gulf\s*coast|space\b|game\s*\d+|nhl\s*cent(?:re|er)\s*ice|rds\d*|msg\w*|chsn|willow\w*|altitude|nba\s*league\s*pass|"
    r"nesn|yes\s*network|masn|marquee|bally\s*sports|fanduel\s*sports\s*network|spectrum\s*sports|"
    r"espn\s*(?:mx|\+)|espn\s*brasil(?!\s*\(youtube\))|espn\s*u\b|espnu|cnbc|nbc\s*sports\s*now|joj\s*[sš]port|cosmote|magenta\s*sports?\s*[6-9]|"
    r"novasports?|nova\s*sport|sportsgrid|qello|unbeaten|on\s*patrol|sports\s+illustrated|paramount|"
    r"diema\s*sport|cytavision|cablenet|primetel|rik\s*[12]|tsn\d*|sportsnet|canal\s*11|sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|"
    r"m\+\s*golf|movistar\s+golf|match!\s*(?:football|premier|arena|game|strana)|матч!\s*(?:футбол|премьер|арена|игра|страна)|spotv\w*|one\s*sports\+?|"
    r"esporte\s+na\s+band|n\s*sports|vtv\s*(?:[12356]|c[aầ]n\s*th[oơ])|"
    r"tyc\s*sports?\s*play|unite8\w*|jio\s*hotstar|hotstar|sony\s*liv|fancode|tabii\s*spor)\b",
    re.I,
)

AUTO_EXCLUDE_CHANNEL_RE = (
    r"\b(?:a\s*bola\s*tv|tudn|ayozat\w*|claro\s*sports?|sportklub|sportsgrid|qello|draftkings|"
    r"arena\s*fight(?:\s+(?:rs|hr|ba))?|arena\s*sport\s*(?:[6-9]|10)\b|\blmc(?:\s*\d+)?\b|movies?\b|cinema|film\b|action\s*tv|drama|thriller|horror|sci-?fi|romance|western|documentary|crime|lifestyle|cooking|food|travel|reality|game\s*show|shopping|religi\w*|"
    r"m\+\s*golf|movistar\s+golf|canal\s*11|rsi\s*la\s*1|srf\s*(?:1|2|zwei|info)|rts\s*(?:un|deux)|masl\+?|"
    r"outside(?:\s*(?:tv|\+))?|canal\s*5\s*mx|band(?:\s*tv|\s*sp)?|esporte\s+na\s+band|n\s*sports|"
    r"sport\s*tv\s*\+|sky\s*sports?\s*(?:\+|plus)|rtp\s*desporto(?!\s*\(youtube\))|sportv|bandsports|band\s*sports|premiere|"
    r"espn(?:\s*\+|\s*mx|\s*brasil(?!\s*\(youtube\))|\s*u)?\d*|fox\s*(?:cricket|soccer|league|footy|sports?)|msg\w*|chsn|chicago\s*sports\s*network|"
    r"nesn|yes\s*network|masn|marquee|bally\s*sports|fanduel\s*sports\s*network|spectrum\s*sports|"
    r"gulf\s*coast|monumental|willow\w*|altitude|nba\s*league\s*pass|nba\s*lp|nhl\s*cent(?:re|er)\s*ice|mlb\s*extra|game\s*\d+|cnbc|nbc\s*sports\s*now|"
    r"joj\s*[sš]port|cosmote|magenta\s*sports?\s*[6-9]|novasports?|nova\s*sport|tsn\d*|sportsnet|rds\d*|"
    r"unbeaten|on\s*patrol|sports\s+illustrated|paramount|one\s*soccer|bbc\s*(?:r\d+\w*|radio)|radiocronaca|inter\s*tv|mutv|lfctv|lfc\s*tv|gallop\s*tv|"
    r"arsenal\s*tv|real\s+madrid\s+tv|chelsea|bar[çc]a\s*tv|man\s*city|inter\s*24|diema\s*sport|max\s*sport|cytavision|cablenet|primetel|rik\s*[12]|"
    r"tv4\s*(?:tennis|hockey|fotboll|motor)|c\s*more|v\s*sport|viaplay|match!\s*(?:football|premier|arena|game|strana)|матч!\s*(?:футбол|премьер|арена|игра|страна)|"
    r"spotv\w*|one\s*sports\+?|"
    r"tyc\s*sports?\s*play|unite8\w*|jio\s*hotstar|hotstar|sony\s*liv|fancode|tabii\s*spor|"
    r"rptv|tv5\s*ph|ptv\s*4|vtv\s*(?:[12356]|c[aầ]n\s*th[oơ])|poker|wpt|tna|wwe|impact|billiard|cornhole|fishing|hunting|fubo(?!\s*sports?\s*network)|"
    r"pbr|rodeo|golfpass|pickleball|news|weather|fox\s+soul|the\s+ultimate\s+fighter|\btuf\b|space\b|ctv\s+two|wcvb|komo|cftk|cjdc|cfpl|mctv|"
    r"concert|music|mtv|vh1|comedy|cartoon|nickelodeon|disney\s+(?:channel|junior|xd)|teleshop|qvc|cnn|bbc\s+news|sky\s+news|euronews|france\s*24|al\s*jazeera|bloomberg|cgtn|cctv(?!-?5)|adult|xxx)\b"
)

PAY_NETWORK_RE = (
    r"(?:\b(?:sky\s*sp\w*(?!\s*open)|dazn\d*|espn\w*|eurosport\w*|bein(?!\s*sports?\s*xtra)|tnt\s*sports?|premier\s*sports?|"
    r"arena\s*(?:sport|premium|tenis|adrenalin)|supersport\w*|tring\s*sport|art\s*sport|art\s*motion|artmotion|magentasport|magenta\s*sport|"
    r"como\s*tv|comotv|lba\s*tv|lbatv|fei\s*\.?\s*tv|clipmyhorse|netflix|apple\s*tv|hbo\s*max|prime\s*video|unite8\w*|jio\s*hotstar|sony\s*liv|fancode|tabii\s*spor|"
    r"movistar|sport\s*tv|eleven\s*sports?|polsat\s*sport|ring\s*bg|ring\.bg|tv\s*2\s*(?:dk|sport)|"
    r"usa\s*network|cbs\s*sports?\s*(?:network|net)|peacock|\btnt\b|\btrutv\b|univision|universo|unim[áa]s|telemundo(?!\s+deportes\s+ahora)|"
    r"fox\s*(?:sports?\d*|cricket|soccer|deportes|league|footy)|fs[12]|nfl\s*network|nba\s*tv|nhl\s*network|mlb\s*network|tennis\s*channel(?!\s*2)|golf\s*channel|"
    r"nesn|yes\s*network|masn|marquee|bally|fanduel\s*sports|monumental\s*sports|spectrum|optus|stan\s*sport|kayo|foxtel|o2\s*tv|oneplay|magenta|dyn\b|s\s*sport|"
    r"ziggo(?!\s*sport\s*free)|viaplay|v\s*sport|tyc\s*sports|directv|dsports|win\s*sports|afizzionados|tudn|futv|td\+|td\s*m[áa]s|deportes\s*tvc|"
    r"btv\d*|sporting\s*tv|porto\s*canal|sportdigital\w*|motowizja|fightklub|cosmote|novasports?|nova\s*sport|joj\s*[sš]port|mutv|inter\s*tv|one\s*soccer|"
    r"rds\d*|tsn\d*|sportsnet|diema\s*sport|max\s*sport|cytavision|cablenet|primetel|ssc\s*sport|osn|space|vix\s+premium|"
    r"match!\s*(?:football|premier|arena|game|strana)|spotv\w*|one\s*sports\+|mio\s*stadium|astro\s*(?:super)?sport|the\s*rugby\s*channel)\b|"
    r"\b(?:rtl\+|discovery\s*\+|disney\s*\+|canal\+|m\+\s*\w+)(?!\w)|^now(?:\s*tv)?$|\bnow\s*tv\b)"
)

CROSS_BORDER_DOMESTIC_RE = {
    "Germania": r"^(?:rtl(?!\s*(?:t[ée]l[ée]|zwee|club|tvi))|nitro|sat\.?1|prosieben|das\s*erste|zdf|sport1|df1|ran\.de|ard\s*mediathek|zdf\s*mediathek|magentasport\s*de|dyn)\b",
    "Inghilterra": r"^(?:bbc\s*(?:one|two|three|four|scotland|alba|iplayer|red\s*button)|itv(?:x|\s*[1-4])?|channel\s*4(?!\s*sport\b)|e4|4seven|channel\s*5(?!\s*(?:sg|mx))|s4c)\b",
    "Francia": r"^(?:tf1\+?$|tf1(?:\s|\+|$)|france\s*[2-5]|france\.tv|m6\+?$|m6(?:\s|\+|$)|w9|l'[ée]quipe)\b",
    "Italia": r"^(?:rai\s*(?:1|2|3|sport|play)|raiplay|canale\s*5|italia\s*1|20\s*mediaset|mediaset\s*infinity|la7|tv8(?!,5|\.5|\s*tr)|cielo|nove|dmax|supertennis|sportitalia|sportface|fisg\s*tv|como\s*tv|lba\s*tv|pallamanotv|vivo\s*azzurro|flima|fei\s*tv)\b",
    "Spagna": r"^(?:la\s*[12]|teledeporte|rtve|cuatro|telecinco|antena\s*3|lasexta|gol\s*play|mitele|3cat)\b",
    "Portogallo": r"^(?:rtp\s*[1-3]|sic|tvi|cmtv)\b",
    "Olanda": r"^(?:npo\s*[1-3]|nos\.nl)\b",
}


def is_channel_blocked(ch_name, paese=""):
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", ch_name or "").strip()
    clean = re.sub(r"^(?:IT|DE|FR|ES|UK|DK|FI|NL|NO|PL|SE|CH):\s*", "", clean, flags=re.I).strip()
    if clean == "Nessuna TV / Streaming":
        return False
    p_low = (paese or "").strip().lower()
    if not clean or p_low in ("armenia", "cipro", "filippine", "vietnam") or "filippine" in p_low or "vietnam" in p_low:
        return True
    low = clean.lower()
    if low in REMOVED_CHANNELS_LOW or re.search(r"\bmagenta\s*sports?\s*[6-9]\b", low) or "outside" in low:
        return True
    if p_low == "svizzera" and re.match(r"^(?:rsi\s*la\s*1|srf\b|rts\b)", low):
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
    if "(youtube)" not in low and any(home != paese and not paese.startswith(home) and re.search(pat, low) for home, pat in CROSS_BORDER_DOMESTIC_RE.items()):
        return True
    return False


def infer_auto_channel_meta(nome_canale, paese, cats_text=""):
    low = (nome_canale or "").lower()
    is_sport_ch = bool(re.search(
        r"\b(?:sport\w*|esport\w*|deport\w*|spor|futbol|f[úu]tbol|calcio|gol|yahoo\s*sports|fanduel\s*tv|fifa\+|uefa\.tv|ehf\s*tv|fei\s*tv|eurovision|"
        r"fubo\s*sports?\s*network|tennis\s*channel\s*2|roku\s*sports?|rugbypass|telemundo\s*deportes\s*ahora|destination\s*calcio|fencing\s*tv|olympics|persiana\s*sports?|"
        r"lba\s*tv|como\s*tv|pallamanotv|vivo\s*azzurro|flima|fisg|dfb\s*play|dyn|fis\s*tv|ibsf|livemode|artmotion|art\s*motion|red\s*bull\s*tv|bwf\s*tv|"
        r"world\s*table\s*tennis|world\s*aquatics|diamond\s*league|world\s*athletics|ijf\s*judo|trillertv|triller\s*tv|stadium|vix|tabii|tver|"
        r"svt|nrk|dr\d|drtv|yle|rt[ée]|tg4|npo|nos\.nl|ziggo|sbs|nitv|7plus|7mate|7two|9now|9gem|10\s*play|10\s*drama|tvnz|three|sky\s*open|whakaata|"
        r"cbc|chilevisi[óo]n|caracol|rcn|azteca|telefe|tv\s*p[úu]blica|raiplay|mediaset\s*infinity|bbc\s*(?:iplayer|red\s*button)|itvx|e4|4seven|ran\.de|"
        r"ert|ερτ|magenta\s*sport|m4\s*sport|[čc]t\s*sport|stvr\s*:?[šs]port|rtsh|trt\s*1|trt\s*spor|ht\s*spor|a\s*spor|tv8,5|teledeporte|rtve|supertennis|sportitalia|pluto|bnt|sabc|sportytv|afrosport|we\s*sport|"
        r"ad\s*sports|dubai\s*sports|alkass|kuwait\s*sport|bahrain\s*sports|oman\s*sports|jordan\s*sports|varzesh|arryadia|watania|rti\s*[12]|tvt\s*tg|cctv-?5|"
        r"on\s*time\s*sports|on\s*sport|dd\s*sports|waves|zee5|tvm|la\s*une|tipik|vtm\s*2?|club\s*rtl|tvr|pro\s*tv|pro\s*arena|hrt|rts|bht|lrt|ltv|etv|slovenija|kanal\s*a|r[úu]v|suspilne|megogo|kan\s*11|moldova|"
        r"qazsport|tvri|sukan\s*rtm|pptv|gtv\s*sports|tubi|match\s*tv|abema|fin\s*tv|sportface|the\s*rugby\s*channel|fil\s*luge|tcs\s*go|a\s*m[áa]s\s*guate|la7|3cat|mitele|orf\s*on|usa\s*network|cbssn|ring\s*bg|tv\s*2\s*sport)\b",
        low,
    )) or ("sports" in (cats_text or "").lower())
    is_pay = bool(re.search(PAY_NETWORK_RE, low)) and "(youtube)" not in low and "dazn free" not in (paese or "").lower()
    if "eurosport" in low and paese not in ("Italia", "Germania"):
        is_pay = True
    tipo = "pay" if is_pay else "free"
    link_map = (
        (r"\bzee5\b", "https://www.zee5.com/sports"),
        (r"\bwaves\b", "https://wavespb.com/"),
        (r"\bdd\s*sports\b", "https://prasarbharati.gov.in/"),
        (r"\bcctv-?5\+\b", "https://tv.cctv.com/live/cctv5plus/"),
        (r"\bcctv-?5\b", "https://tv.cctv.com/live/cctv5/"),
        (r"\btabii\b", "https://www.tabii.com/"),
        (r"\bnetflix\b", "https://www.netflix.com/"),
        (r"\bapple\s*tv\b", "https://tv.apple.com/"),
        (r"\bdiscovery\s*\+", "https://www.discoveryplus.com/it/sport"),
        (r"\bhbo\s*max\b", "https://www.max.com/"),
        (r"^now(?:\s*tv)?$|\bnow\s*tv\b", "https://www.nowtv.it/"),
        (r"\bprime\s*video\b", "https://www.primevideo.com/"),
        (r"\bdisney\s*\+", "https://www.disneyplus.com/"),
        (r"\busa\s*network\b", "https://www.usanetwork.com/"),
        (r"\bcbs\s*sports?\s*(?:network|net)\b|\bcbssn\b", "https://www.cbssports.com/cbssn/"),
        (r"\bpeacock\b", "https://www.peacocktv.com/sports"),
        (r"\btnt\b", "https://www.tntdrama.com/"),
        (r"\btrutv\b", "https://www.trutv.com/"),
        (r"\bunivision\b", "https://www.univision.com/"),
        (r"\buniverso\b", "https://www.nbcuniverso.com/"),
        (r"\bunim[áa]s\b", "https://www.unimas.com/"),
        (r"\bfox\b(?!\s*deportes)", "https://www.foxsports.com/"),
        (r"\bcbs\b(?!\s*sports)", "https://www.cbssports.com/"),
        (r"\bnbc\b(?!\s*sports\s*now)", "https://www.nbcsports.com/"),
        (r"\babc\b", "https://abc.com/"),
        (r"\bsky\s*sports\b", "https://www.skysports.com/"),
        (r"\bred\s*bull\s*tv\b", "https://www.redbull.com/int-en/channels"),
        (r"\btriller\s*tv\b|\btrillertv\b", "https://www.trillertv.com/"),
        (r"\buefa\.tv\b|\buefa\s*tv\b", "https://www.uefa.tv/"),
        (r"\behf\s*\.?\s*tv\b|\behftv\b", "https://ehftv.com/"),
        (r"\bfei\s*\.?\s*tv\b|\bclipmyhorse\b", "https://www.clipmyhorse.tv/"),
        (r"\bworld\s*table\s*tennis\b|\bwttglobal\b", "https://www.youtube.com/@wttglobal"),
        (r"\bworld\s*aquatics\b", "https://www.youtube.com/@WorldAquatics"),
        (r"\bdiamond\s*league\b", "https://www.youtube.com/@diamondleague"),
        (r"\bworld\s*athletics", "https://worldathletics.org/watch"),
        (r"\bijf\s*judo\b", "https://www.youtube.com/@judo"),
        (r"\bchannel\s*4\s*sport\b", "https://www.youtube.com/@Channel4Sport"),
        (r"\bdazn\s*women", "https://www.youtube.com/@DAZNWomensFootball"),
        (r"\bbwf\b", "https://www.youtube.com/@BWF"),
        (r"\bbundesliga\b.*youtube", "https://www.youtube.com/@bundesliga"),
        (r"\bnos\.nl\b|\bnos\s*sport\b", "https://nos.nl/sport"),
        (r"\bziggo\b", "https://www.ziggosport.nl/"),
        (r"\balkass\b", "https://shoof.alkass.net/"),
        (r"\bkuwait\s*sport", "https://media.gov.kw/"),
        (r"\bbahrain\s*sport", "https://www.bahrain.bh/"),
        (r"\boman\s*sport", "https://ayn.om/"),
        (r"\bjordan\s*sport", "https://jrtv.gov.jo/"),
        (r"\bvarzesh\b", "https://varzeshtv.ir/"),
        (r"\barryadia\b", "https://arryadia.snrt.ma/"),
        (r"\bwatania\b", "https://www.watania1.tn/"),
        (r"\brti\s*[12]\b", "https://www.rti.ci/"),
        (r"\btvt\s*tg\b", "https://www.tvt.tg/"),
        (r"\btv6\s*dz\b|\bentv\b", "https://www.entv.dz/"),
        (r"\bfisg\b", "https://www.fisg.tv/"),
        (r"\bla7\b", "https://www.la7.it/dirette-tv"),
        (r"\bsupertennis\+", "https://plus.supertennis.tv/"),
        (r"\bmediaset\s*infinity\b", "https://mediasetinfinity.mediaset.it/diretta"),
        (r"\braiplay\b", "https://www.raiplay.it/dirette"),
        (r"\blba\s*tv\b", "https://www.lbatv.com/"),
        (r"\bcomo\s*tv\b", "https://tv.comofootball.com/"),
        (r"\bpallamano\s*tv\b", "https://www.federhandball.it/pallamanotv/"),
        (r"\bvivo\s*azzurro\b", "https://www.vivoazzurrotv.it/"),
        (r"\bflima\b", "https://flima.tv/"),
        (r"\bdyn\b", "https://www.dyn.sport/"),
        (r"\bdfb\s*play\b", "https://www.dfbplay.tv/"),
        (r"\bran\.de\b", "https://www.ran.de/"),
        (r"\bard\s*mediathek\b", "https://www.ardmediathek.de/sport"),
        (r"\bzdf\s*mediathek\b", "https://www.zdf.de/sport"),
        (r"\brtl\+", "https://plus.rtl.de/"),
        (r"\bsportdigital", "https://www.sportdigital.de/"),
        (r"\bfis\s*tv\b|\bski\s*&\s*snowboard", "https://www.youtube.com/@skiandsnowboardworldcup"),
        (r"\bibsf\b", "https://www.youtube.com/@IBSFsliding"),
        (r"\byahoo\b", "https://www.yahoosports.tv/"),
        (r"\bfanduel\s*tv\b", "https://www.fanduel.com/watch"),
        (r"\bgolazo\b", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        (r"\bbein\s+sports\s+xtra\b", "https://www.beinsports.com/en-us/bein-sports-xtra"),
        (r"\bfifa\+", "https://www.plus.fifa.com/"),
        (r"\bstadium\b", "https://watchstadium.com/"),
        (r"\bvix\b", "https://vix.com/"),
        (r"\bfox\s*deportes\b", "https://www.foxdeportes.com/"),
        (r"\bespn\s*deportes\b", "https://www.espn.com/watch/"),
        (r"\bmagentasport\b", "https://www.magentasport.de/"),
        (r"\bmagenta\s*sport\b", "https://www.magentatv.gr/"),
        (r"\barena\s*(?:sport|premium|tenis|adrenalin)\b", "https://www.tvarenasport.com/"),
        (r"\bart\s*sport|\bart\s*motion|\bartmotion", "https://artmotion.net/"),
        (r"\babema(?:\s*tv)?\b", "https://abema.tv/"),
        (r"\btver\b", "https://tver.jp/live"),
        (r"\bcbc\s*(?:sports|gem)\b", "https://gem.cbc.ca/live"),
        (r"\bcbc\s*sport\s*az\b", "https://cbcsport.az/live/"),
        (r"\bictimai\b|\bi̇ctimai\b", "https://itv.az/canli-yayim"),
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
        (r"\bafrosport\b", "https://afrosport.tv/"),
        (r"\bsportytv\b", "https://tvguide.etv.co.za/guide/SportyTV%20SA"),
        (r"\bsabc\b", "https://www.sabcsport.com/"),
        (r"\bon\s*(?:time\s*)?sports?\b", "https://www.youtube.com/@OnTimeSports"),
        (r"\btcs\s*go\b|\bcanal\s*[246]\s*sv\b", "https://www.tcsgo.com/"),
        (r"\bazteca\s*guate|\ba\s*m[áa]s\s*guate\b", "https://tvaztecaguate.com/"),
        (r"\bgtv\s*sports", "https://www.gbcghanaonline.com/"),
        (r"\bqazsport\b", "https://qazsporttv.kz/ru/live"),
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
        (r"\btelemundo\b", "https://www.telemundo.com/deportes"),
        (r"\bpluto\b", "https://pluto.tv/"),
        (r"\bplex\b", "https://watch.plex.tv/live-tv"),
        (r"\broku\b", "https://therokuchannel.roku.com/"),
        (r"\brakuten\b", "https://www.rakuten.tv/"),
        (r"\bert(?:\s*[123]|\s*sports?|\s*flix)?\b|\bερτ", "https://www.ertflix.gr/"),
        (r"\baction\s*24\b", "https://www.action24.gr/live-tv/"),
        (r"\bm4\b", "https://mediaklikk.hu/m4-sport/"),
        (r"\b[čc]t\s*sport\b|\b[čc]t2\b", "https://sport.ceskatelevize.cz/"),
        (r"\bstvr\s*:?[šs]port\b", "https://www.stvr.sk/televizia/sport"),
        (r"\btvp\s*sport\s*online\b", "https://sport.tvp.pl/transmisje"),
        (r"\bsvt", "https://www.svtplay.se/"),
        (r"\btv6\b", "https://www.tv6.se/"),
        (r"\bnrk", "https://tv.nrk.no/"),
        (r"\btv\s*2\s*direkte\b", "https://play.tv2.no/"),
        (r"\btv\s*2\s*(?:dk|sport)\b", "https://play.tv2.dk/"),
        (r"\bdr\s*[12]\b|\bdrtv\b", "https://www.dr.dk/drtv"),
        (r"\byle", "https://areena.yle.fi/"),
        (r"\brt[ée]", "https://www.rte.ie/player/"),
        (r"\btg4\b", "https://www.tg4.ie/en/player/watch-live/"),
        (r"\bbbc\s*(?:iplayer|red\s*button)\b", "https://www.bbc.co.uk/sport"),
        (r"\bitvx\b", "https://www.itv.com/"),
        (r"\b(?:e4|4seven)\b", "https://www.channel4.com/"),
        (r"\btf1\+", "https://www.tf1.fr/sport"),
        (r"\bm6\+", "https://www.m6.fr/"),
        (r"\bmitele\b", "https://www.mitele.es/directo/"),
        (r"\b3cat\b", "https://www.3cat.cat/3cat/directes/"),
        (r"\borf\s*on\b", "https://on.orf.at/live"),
        (r"\bnpo\b", "https://npo.nl/start/"),
        (r"\bla\s*une\b|\btipik\b", "https://auvio.rtbf.be/"),
        (r"\btvr\b", "https://www.tvrplus.ro/"),
        (r"\bpro\s*arena\b", "https://voyo.ro/"),
        (r"\bhrt\b", "https://hrti.hrt.hr/"),
        (r"\brts\s*[123]\b", "https://rtsplaneta.rs/"),
        (r"\bbht\b", "https://www.bhrt.ba/"),
        (r"\blrt\b", "https://www.lrt.lt/mediateka"),
        (r"\bltv\b", "https://ltv.lsm.lv/"),
        (r"\bslovenija\b", "https://www.rtvslo.si/tv/"),
        (r"\betv", "https://etv.err.ee/"),
        (r"\br[úu]v\b", "https://www.ruv.is/sjonvarp"),
        (r"\b(?:channel\s*7|7plus|7mate|7two)\b", "https://7plus.com.au/live-tv"),
        (r"\b(?:channel\s*9|9now|9gem)\b", "https://www.9now.com.au/live-tv"),
        (r"\b(?:10\s*play|10play|10\s*drama)\b", "https://10play.com.au/live"),
        (r"\b(?:sbs|nitv)\b", "https://www.sbs.com.au/ondemand/live"),
        (r"\btvnz\b", "https://www.tvnz.co.nz/livetv"),
        (r"\bcbc\b", "https://gem.cbc.ca/live"),
        (r"\bazteca\b", "https://www.tvazteca.com/aztecadeportes"),
        (r"\btelefe\b", "https://mitelefe.com/vivo/"),
        (r"\btv\s*p[úu]blica\b", "https://www.tvpublica.com.ar/vivo/"),
        (r"\bchilevisi[óo]n\b", "https://www.chilevision.cl/senal-online"),
        (r"\bcaracol\s*play\b", "https://play.caracoltv.com/"),
        (r"\bcaracol\b", "https://www.caracoltv.com/senal-vivo"),
        (r"\brcn\b", "https://www.canalrcn.com/senal-en-vivo"),
        (r"\b(?:teledeporte|rtve)\b", "https://www.rtve.es/play/videos/directos/"),
        (r"\bbnt\b", "https://tv.bnt.bg/"),
        (r"\bring\s*bg\b|\bring\.bg\b", "https://btvplus.bg/"),
        (r"\b(?:ad\s*sports|abu\s*dhabi\s*sports)\b", "https://adsports.ae/"),
        (r"\bdubai\s*sports\b", "https://www.awaan.ae/"),
        (r"\btvm\+\b|\btvm\s*plus\b", "https://tvmi.mt/live/3"),
        (r"\btvmsport\b", "https://tvmi.mt/live/2"),
        (r"\btvm\b", "https://tvmi.mt/live/1"),
    )
    link = next((u for pat, u in link_map if re.search(pat, low)), f"https://www.google.com/search?q={quote_plus(nome_canale + ' live streaming')}")
    return is_sport_ch, tipo, link
