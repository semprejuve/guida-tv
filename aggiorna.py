import concurrent.futures
import gzip
import html as html_lib
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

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
            if r.status_code < 500:
                return r
        except Exception:
            pass
    return requests.get(url, headers=hdrs, timeout=timeout)


PAESI_TV = {
    "Italia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
        "canali": {
            "Rai 1": {"alias": ["rai 1", "rai1", "rai 1 hd"], "link": "https://www.raiplay.it/dirette/rai1"},
            "Rai 2": {"alias": ["rai 2", "rai2", "rai 2 hd"], "link": "https://www.raiplay.it/dirette/rai2"},
            "Rai 3": {"alias": ["rai 3", "rai3", "rai 3 hd"], "link": "https://www.raiplay.it/dirette/rai3"},
            "Rai Sport": {"alias": ["rai sport", "raisport", "rai sport hd"], "link": "https://www.raiplay.it/dirette/raisport", "sport_only": True},
            "Canale 5": {"alias": ["canale 5", "canale5", "canale 5 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5"},
            "Italia 1": {"alias": ["italia 1", "italia1", "italia 1 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1"},
            "20 Mediaset": {"alias": ["20 mediaset", "20mediaset", "20", "venti", "20 hd"], "link": "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB"},
            "TV8": {"alias": ["tv8", "tv 8", "tv8 hd"], "link": "https://tv8.it/streaming"},
            "Cielo": {"alias": ["cielo", "cielo hd"], "link": "https://www.cielotv.it/streaming.html"},
            "Nove": {"alias": ["nove", "nove hd"], "link": "https://www.nove.tv/"},
            "DMAX": {"alias": ["dmax", "dmax hd"], "link": "https://dmax.it/"},
            "SuperTennis": {"alias": ["supertennis", "super tennis", "supertennis hd"], "link": "https://www.supertennis.tv/", "sport_only": True},
            "Sportitalia": {"alias": ["sportitalia", "sport italia", "sportitalia hd"], "link": "https://www.sportitalia.it/", "sport_only": True},
            "SoloCalcio": {"alias": ["solocalcio", "solo calcio", "sportitalia solocalcio"], "link": "https://www.sportitalia.it/", "sport_only": True},
        },
    },
    "Germania": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz",
        "canali": {
            "Das Erste": {"alias": ["das erste", "das erste hd", "ard"], "link": "https://www.ardmediathek.de/live"},
            "ZDF": {"alias": ["zdf", "zdf hd"], "link": "https://www.zdf.de/live-tv"},
            "RTL": {"alias": ["rtl", "rtl hd", "rtl television"], "link": "https://www.rtl.de/"},
            "Nitro": {"alias": ["nitro", "nitro hd", "rtl nitro"], "link": "https://www.rtl.de/"},
            "ProSieben": {"alias": ["prosieben", "prosieben hd", "pro7"], "link": "https://www.prosieben.de/"},
            "ProSieben MAXX": {"alias": ["prosieben maxx", "prosieben maxx hd", "pro7 maxx"], "link": "https://www.ran.de/"},
            "Sat.1": {"alias": ["sat.1", "sat 1", "sat1", "sat.1 hd"], "link": "https://www.ran.de/"},
            "Sport1": {"alias": ["sport1", "sport 1", "sport1 hd"], "link": "https://www.sport1.de/tv-programm", "sport_only": True},
            "DF1": {"alias": ["df1", "df1 hd"], "link": "https://df1.de/"},
            "Eurosport 1 DE": {"alias": ["eurosport 1", "eurosport 1 hd", "eurosport1"], "link": "https://www.eurosport.de/", "sport_only": True},
        },
    },
    "Svizzera": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
        "canali": {
            "RSI La 1": {"ids": ["rsi.la.1.ch"], "alias": ["rsi la 1", "rsi la1", "rsi la 1 hd"], "link": "https://www.rsi.ch/play/tv"},
            "RSI La 2": {"ids": ["rsi.la.2.ch"], "alias": ["rsi la 2", "rsi la2", "rsi la 2 hd"], "link": "https://www.rsi.ch/play/tv"},
        },
    },
    "Austria": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_AT1.xml.gz",
        "canali": {
            "ServusTV": {"ids": ["servus.tv.at", "servustv.at"], "alias": ["servustv", "servus tv", "servustv österreich", "servustv hd"], "link": "https://www.servustv.com/sport/"},
        },
    },
    "Belgio": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_BE2.xml.gz",
        "canali": {
            "Tipik": {"ids": ["tipik.be"], "alias": ["tipik", "tipik hd", "rtbf tipik", "la deux"], "link": "https://auvio.rtbf.be/chaine/tipik"},
            "VRT Canvas": {"ids": ["canvas.be", "vrt.canvas.be"], "alias": ["canvas", "vrt canvas", "canvas hd", "vrt 2"], "link": "https://www.vrt.be/vrtmax/kanalen/vrt-canvas/"},
        },
    },
    "Romania": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RO1.xml.gz",
        "canali": {
            "Digi Sport 1": {"ids": ["digi.sport.1.hd.ro", "digi.sport.1.ro"], "alias": ["digi sport 1", "digi sport 1 hd"], "link": "https://www.digisport.ro/live/digisport-1", "sport_only": True},
            "Digi Sport 2": {"ids": ["digi.sport.2.hd.ro", "digi.sport.2.ro"], "alias": ["digi sport 2", "digi sport 2 hd"], "link": "https://www.digisport.ro/live/digisport-2", "sport_only": True},
            "Digi Sport 3": {"ids": ["digi.sport.3.hd.ro", "digi.sport.3.ro"], "alias": ["digi sport 3", "digi sport 3 hd"], "link": "https://www.digisport.ro/live/digisport-3", "sport_only": True},
            "Digi Sport 4": {"ids": ["digi.sport.4.hd.ro", "digi.sport.4.ro"], "alias": ["digi sport 4", "digi sport 4 hd"], "link": "https://www.digisport.ro/live/digisport-4", "sport_only": True},
            "Prima Sport 1": {"ids": ["prima.sport.1.hd.ro", "prima.sport.1.ro"], "alias": ["prima sport 1", "prima sport 1 hd"], "link": "https://www.primaplay.ro/", "sport_only": True},
            "Prima Sport 2": {"ids": ["prima.sport.2.hd.ro", "prima.sport.2.ro"], "alias": ["prima sport 2", "prima sport 2 hd"], "link": "https://www.primaplay.ro/", "sport_only": True},
            "Prima Sport 3": {"ids": ["prima.sport.3.hd.ro", "prima.sport.3.ro"], "alias": ["prima sport 3", "prima sport 3 hd"], "link": "https://www.primaplay.ro/", "sport_only": True},
            "Prima Sport 4": {"ids": ["prima.sport.4.hd.ro", "prima.sport.4.ro"], "alias": ["prima sport 4", "prima sport 4 hd"], "link": "https://www.primaplay.ro/", "sport_only": True},
            "Prima Sport 5": {"ids": ["prima.sport.5.hd.ro", "prima.sport.5.ro"], "alias": ["prima sport 5", "prima sport 5 hd"], "link": "https://www.primaplay.ro/", "sport_only": True},
            "TV5MONDE Europe": {"ids": ["tv5.monde.europe.ro", "tv5monde.europe.ro"], "alias": ["tv5monde europe", "tv5 monde europe", "tv5monde"], "link": "https://www.tv5monde.com/", "paese_override": "Europa"},
        },
    },
    "Portogallo": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PT1.xml.gz",
        "canali": {
            "DAZN 1 PT": {"ids": ["dazn.1.pt", "dazn.1.hd.pt"], "alias": ["dazn 1", "dazn 1 hd", "dazn 1 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True},
            "DAZN 2 PT": {"ids": ["dazn.2.pt", "dazn.2.hd.pt"], "alias": ["dazn 2", "dazn 2 hd", "dazn 2 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True},
            "DAZN 3 PT": {"ids": ["dazn.3.pt", "dazn.3.hd.pt"], "alias": ["dazn 3", "dazn 3 hd", "dazn 3 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True},
            "DAZN 4 PT": {"ids": ["dazn.4.pt", "dazn.4.hd.pt"], "alias": ["dazn 4", "dazn 4 hd", "dazn 4 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True},
            "DAZN 5 PT": {"ids": ["dazn.5.pt", "dazn.5.hd.pt"], "alias": ["dazn 5", "dazn 5 hd", "dazn 5 pt"], "link": "https://www.dazn.com/pt-PT/home", "sport_only": True},
        },
    },
    "Grecia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_GR1.xml.gz",
        "canali": {
            "ANT1": {"ids": ["ant1.gr", "ant1.hd.gr"], "alias": ["ant1", "ant1 hd", "αντ1"], "link": "https://www.antenna.gr/live"},
            "RIK 2": {"ids": ["rik.2.gr"], "alias": ["rik 2", "rik2", "ρικ 2", "ρικ2"], "link": "https://tv.rik.cy/live-tv/rik-2/", "paese_override": "Cipro"},
        },
    },
    "Cipro": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CY1.xml.gz",
        "canali": {
            "RIK 2": {"ids": ["rik.2.cy", "rik2.cy", "cybc2.cy", "pik2.cy"], "alias": ["rik 2", "rik2", "ρικ 2", "ρικ2", "cybc 2", "pik 2"], "link": "https://tv.rik.cy/live-tv/rik-2/"},
        },
    },
    "Turchia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz",
        "canali": {
            "TRT Spor": {"ids": ["trt.spor.hd.tr", "trt.spor.tr"], "alias": ["trt spor", "trt spor hd"], "link": "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "sport_only": True},
            "TRT Spor Yıldız": {"ids": ["trt.3.-..spor.tr", "trt.spor.yildiz.tr", "trt.3.spor.tr"], "alias": ["trt spor yıldız", "trt spor yildiz", "trt spor 2", "trt 3 spor", "trt 3 - spor", "trt3 spor"], "link": "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "sport_only": True},
        },
    },
    "Rep. Ceca": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_CZ1.xml.gz",
        "canali": {
            "Sport 1 CZ": {"ids": ["sport1.cz", "sport.1.cz", "sport1.hd.cz"], "alias": ["sport 1", "sport1", "sport 1 hd", "sport1 hd", "sport 1 cz"], "link": "https://www.sport1tv.cz/", "sport_only": True},
            "Sport 2 CZ": {"ids": ["sport2.cz", "sport.2.cz", "sport2.hd.cz"], "alias": ["sport 2", "sport2", "sport 2 hd", "sport2 hd", "sport 2 cz"], "link": "https://www.sport1tv.cz/", "sport_only": True},
        },
    },
    "Ungheria": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_HU1.xml.gz",
        "canali": {
            "Sport 1 HU": {"ids": ["sport1.hu", "sport.1.hu", "sport1.hd.hu"], "alias": ["sport 1", "sport1", "sport 1 hd", "sport1 hd", "sport1 hu"], "link": "https://www.sport1tv.hu/", "sport_only": True},
            "Sport 2 HU": {"ids": ["sport2.hu", "sport.2.hu", "sport2.hd.hu"], "alias": ["sport 2", "sport2", "sport 2 hd", "sport2 hd", "sport2 hu"], "link": "https://www.sport1tv.hu/", "sport_only": True},
        },
    },
    "Serbia": {
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RS1.xml.gz",
        "canali": {
            "RTS 2": {"ids": ["rts.2..rs", "rts.2.rs", "rts.2.hd.rs"], "alias": ["rts 2", "rts2", "ртс 2", "ртс2", "rts 2 hd"], "link": "https://rtsplaneta.rs/"},
        },
    },
    "USA (TV & Golazo)": {
        "paese_label": "USA",
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_US2.xml.gz",
        "canali": {
            "CBS Sports Golazo": {"ids": ["cbs.sports.golazo.network.us2"], "alias": ["cbs sports golazo network", "cbs sports golazo", "golazo network"], "link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "sport_only": True},
            "Telemundo": {"ids": ["telemundo.east.us2", "telemundo.us2", "telemundo.(east).us2", "wnju.us2", "kveu.us2"], "alias": ["telemundo", "telemundo east", "telemundo hd", "telemundo network"], "link": "https://www.telemundodeportes.com/"},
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
    ("NBB (YouTube)", "https://www.youtube.com/@NBB", [r"youtube\s*\(nbb\)", r"nbb\s*\(youtube\)"]),
    ("SBT Sports (YouTube)", "https://www.youtube.com/@SBTSports", [r"\bsbt\s*sports\b", r"youtube.*\bsbt\b"]),
    ("CNN Esportes (YouTube)", "https://www.youtube.com/@cnnesportes", [r"\bcnn\s*esportes?\b"]),
    ("Itatiaia Esporte (YouTube)", "https://www.youtube.com/@itatiaiaesporte", [r"\bitatiaia\s*esportes?\b", r"youtube.*\bitatiaia\b"]),
    ("Desimpedidos (YouTube)", "https://www.youtube.com/@desimpedidos", [r"\bdesimpedidos\b"]),
    ("TNT Sports (YouTube)", "https://www.youtube.com/@TNTSportsBR", [r"tnt\s*sports.*youtube", r"youtube.*tnt\s*sports"]),
    ("ESPN Brasil (YouTube)", "https://www.youtube.com/@espnbrasil", [r"espn.*youtube", r"youtube.*espn"]),
    ("Canal GOL Brasil (YouTube)", "https://www.youtube.com/@canalgolbrasil", [r"canal\s*gol\s*br", r"golbrasil\s*youtube"]),
    ("Jovem Pan Esportes (YouTube)", "https://www.youtube.com/@jovempanesportes", [r"\bjovem\s*pan\b.*youtube", r"youtube.*\bjovem\s*pan\b", r"\bjovem\s*pan\s*esportes\b"]),
    ("Vôlei Brasil / CBV (YouTube)", "https://www.youtube.com/@voleibrasil", [r"v[ôo]lei\s*brasil", r"canal\s*v[ôo]lei"]),
    ("CONCACAF (YouTube)", "https://www.youtube.com/@concacaf", [r"concacaf.*youtube", r"youtube.*concacaf"]),
    ("A-Leagues (YouTube)", "https://www.youtube.com/@aleagues", [r"a-leagues.*youtube", r"youtube.*a-leagues"]),
]

CANALI_BR_ESCLUSI_REGEX = r"\b(?:metr[óo]poles|fpef)\b"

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
    "azərbaycan kinosu", "bədii film", "cizgi serial", "телехикая", "көркем фильм",
    "жаңалықтар", "әнұран", "новости", "新聞", "天氣報告",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|analyse\w*|"
    r"admiral\s+quiz|quiz|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|ειδ[ήη]σεις|x[əe]b[əe]r\w*)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:film|movie|serie|s[ée]rie|serial|jeunesse|animation|dessin\s*anim[ée]?|carton[ei]|bambini|ragazzi|kinder|"
    r"comedy|commedia|show|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|"
    r"documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|"
    r"telenovel\w*|belgesel|dizi|tain[ií]a|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\b(?:diretta|live|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|priamy\s+prenos|élő|uživo|en\s+vivo|directo|ζωνταν[άα]|"
    r"прямой\s+эфир|тікелей\s+эфир)\b|直播"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|"
    r"\b(?:replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|"
    r"wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|"
    r"repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"reluare|înregistrat|rezumat\w*|compacto|herhaling|samenvatting|tekrar[ıi]?|[öo]zet\w*|"
    r"επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|"
    r"repr[íi]za|z[áa]znam|sest[řr]ih|zostrih|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|"
    r"repriza|snimak|реприза|снимак|повтор|запись|обзор|итоги|шолуы|t[əe]krar|icmal|"
    r"partita\s+storica|partite\s+storiche|match\s+storico|archivio|amarcord|vintage|rewind|throwback|memory\s*-\s*rai)\b|"
    r"重播|精華|回放"
)

ESCLUDI_SPORT_REGEX = [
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
    r"\b(?:h[óo]quei\s+em\s+patins|roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+europeia\s+feminin[ao]\b|\bwomen'?s?\s+europa\s+cup\b",
    r"\bnations\s+championship\b",
    r"\b(?:boxe|boxing|boxeo|boxen|pugilato|bare\s*knuckle|bkfc|matchroom|queensberry|boks|öklözés|πυγμαχία)\b|бокс\w*|拳擊",
    r"\b(?:arti\s*marziali|artes\s*marciales|martial\s*arts|mma|ufc|muay\s*thai|kickboxing|bellator|pfl|one\s*championship|oktagon|rajadamnern|rws|kok\s*fight|efc|cage\s*warriors|karate|judo|taekwondo|wrestling|grappling|küreş|güreş|güləş|πάλη)\b|күрес\w*|кураш\w*|борьб\w*|дзюдо|таеквондо|карате",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:"
    r"primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|"
    r"under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|copa\s+s[ãa]o\s+paulo|ta[çc]a\s+bh|aspirantes|"
    r"youth\s*league|juniores|berretti|serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|"
    r"serie\s*a3|2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|3\.?\s*liga|dritte\s*liga|"
    r"segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|la\s*liga\s*2|primera\s*federaci[óo]n|"
    r"ligue\s*2|ligue\s*b|efl\s*championship|league\s*one|league\s*two|"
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

MEXICO_CALCIO_REGEX = (
    r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|"
    r"campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|"
    r"rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|"
    r"tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
)

ROMANIA_CALCIO_REGEX = (
    r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|"
    r"fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|"
    r"farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|"
    r"universitatea\s+cluj|fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|"
    r"metaloglobus|csikszereda|fc\s+arge[șs]|voluntari|corvinul|chindia)\b"
)

US_SOCCER_REGEX = r"\b(?:mls|major\s+league\s+soccer|usl\s+championship|usl\s+league|usl\s+super\s+league|us\s+open\s+cup|mls\s+next\s+pro|nwsl|canadian\s+premier\s+league|\bcpl\b|canadian\s+championship|leagues\s+cup|concacaf\s+w)\b"
UZBEK_CALCIO_REGEX = r"\b(?:uzbek\w*|uzbekistan|o['’]?zbekiston|campeonato\s+uzbeque|liga\s+uzbeque|pakhtakor|nasaf|navbahor|neftchi\s+fergana|bunyodkor|okmk|agmk|sogdiana|qizilqum|lokomotiv\s+tashkent|узбекистан\w*|пахтакор)\b"
INDIAN_CALCIO_REGEX = r"\b(?:indian\s+super\s+league|i-?league|campeonato\s+indiano|liga\s+indiana|indian\s+football|super\s+cup\s+india|durand\s+cup|santosh\s+trophy|mohun\s+bagan|east\s+bengal|mumbai\s+city|kerala\s+blasters|bengaluru|jamshedpur|chennaiyin|odisha\s+fc|punjab\s+fc|hyderabad\s+fc|индийск\w*\s+суперлиг\w*)\b"
VENEZUELA_CALCIO_REGEX = r"\b(?:liga\s+futve|futve|campeonato\s+venezuelan[oa]|liga\s+venezuelan[oa]|copa\s+venezuela|primera\s+divisi[óo]n\s+de\s+venezuela|venezuelan\s+(?:primera|league|football)|venezuela\s+(?:primera|apertura|clausura)|caracas\s+fc|deportivo\s+t[áa]chira|carabobo\s+fc|monagas\s+sc|zamora\s+fc|metropolitanos\s+fc|puerto\s+cabello)\b"

ITALIAN_WATERPOLO_REGEX = r"\b(?:italia|italy|italien|italie|serie\s*a1|pro\s+recco|brescia|savona|ortigia|trieste|posillipo|sis\s+roma|orizzonte|plebiscito|padova|rapallo|bogliasco|florentia|quinto|telimar|salerno|de\s+akker|olimpic\s+roma|coppa\s+italia)\b"
HANDBALL_EURO_REGEX = r"\b(?:ehf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|mondiali|world\s+championship|euro\s*202\d|final\s*4|qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|европ\w*|чемпиондар|лига\s+чемпионов|лига\s+европы)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|"
    r"\b(?:matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|"
    r"goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|"
    r"sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|"
    r"tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|"
    r"moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|"
    r"zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|"
    r"sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|"
    r"preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|"
    r"emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|"
    r"бағдарлама|программа|журнал|ток-шоу|шолуы|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|матч\s+қарсаңында|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = (
    r"[a-zäöüß]*sportstudio|"
    r"\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|"
    r"speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
)

CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga f|uwcl|wsl|nwsl|d1 arkema|frauenfu[ßs]ball|äйелдер|женщин|қыз)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|europa\s+league|conference\s+league|nations\s+league|mondiali|world\s+cup|europei|euro\s*202\d|amichevol[ei]|testspiel|friendly)\b"
SAUDI_CLUBS_REGEX = r"\bal[\s-]?(?:hilal|nassr|ittihad|ahli|ettifaq|ittifaq|taawoun|shabab|fateh|fayha|qadsiah|khaleej|riyadh|okhdood|kholood|orubah|raed|wehda|damac)\b"

REGOLE_SPORT = [
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"redzone", r"американский футбол", r"アメフト"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto2\b", r"\bmoto3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Snowboard", [r"\bsnowboard\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"сноуборд"]),
    ("Sci Alpino", [r"\bsci alpino\b", r"\bski alpin\b", r"\bski weltcup\b", r"\bski-weltcup\b", r"\bschi alpin\b", r"\balpesi s[íi]\b", r"\balpsk[ée] ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée] ly[žz]ovanie\b", r"\balpsko skijanje\b", r"\bslalom\b", r"\bdiscesa libera\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\babfahrt\b", r"\bcoppa del mondo di sci\b", r"горн\w*\s+лыж\w*", r"тау\s+шаңғы\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|sci di fondo|langlauf|ski de fond|cross-country|salto con gli sci|skispringen|combinata nordica)\b|биатлон|лыжные\s+гонки|шаңғы\s+жарысы|тұғырдан\s+секіру"]),
    ("Pattinaggio", [r"\b(?:short track|speed skating|figure skating|pattinaggio)\b|шорт-трек|коньк\w*|мәнерлеп\s+сырғанау|конькимен\s+жүгіру"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"водное\s+поло", r"ватерполо", r"πόλο", r"水球"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleyball\b", r"\bv[ôo]lei\b", r"\bvoleibol\b", r"\bvolei\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bsuperlega\b", r"\bsuperliga\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ", r"排球", r"バレー"]),
    ("Basket & NBA", [r"\bnba\b", r"\bwnba\b", r"\bbasket\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bbasketbal\b", r"\bncaa\b", r"\bncaab\b", r"\beurolega\b", r"\beuroleague\b", r"\beurocup\b", r"\beuroliga\b", r"\bnbb\b", r"\bfiba\b", r"\blega basket\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bliga betclic\b", r"\bmarch madness\b", r"\bbbl\b", r"баскетбол", r"кошарка", r"нба", r"евролига", r"μπάσκετ", r"籃球", r"バスケ", r"bリーグ"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"тенис", r"теннис", r"τένις", r"網球", r"テニス"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|hokej|jégkorong|nhl|khl)\b|хоккей|қхл|кхл|нхл"]),
    ("Pallamano", [r"\b(?:pallamano|handball|handbal|kézilabda|házená|andebol|balonmano|hentbol)\b|гандбол|рукомет|χάντμπολ"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni)\b|ράγκμπι|регби"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|úszás|natação|tuffi|diving)\b|плавание|жүзу"]),
    ("Atletica", [r"\b(?:atletica|athletics|atlétika|atletism|leichtathletik|diamond league|marathon|maratona)\b|легкая\s+атлетика|жеңіл\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|ciclocross|giro d'italia|tour de france|vuelta)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga tour|ryder cup)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette)\b|снукер|дартс"]),
    ("Altri Sport", [r"\b(?:badminton|hyrox|triathlon|ginnastica|gymnastics|scherma|fencing|pallapugno|lacrosse|canoa|canottaggio|rowing|vela|sailing)\b|бадминтон|гимнастика|фехтование"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b",
        r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bsupercoppa\b",
        r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b", r"\bmondiali\b",
        r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b",
        r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b", r"\bsaudi\s+pro\s+league\b",
        r"\b(?:feyenoord|ajax|psv|az\s+alkmaar|twente|benfica|porto|sporting|braga|celtic|rangers|galatasaray|fenerbahce|besiktas|olympiacos|paok|panathinaikos|anderlecht|club\s+brugge|salzburg|partizan|stella\s+rossa|slavia\s+praga|sparta\s+praga)\b",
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
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"),
    (r"\batp\s+finals\b", "ATP Finals"), (r"\bwta\s+finals\b", "WTA Finals"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\bsaudi\s+pro\s+league\b|\broshn\s+saudi\b|\bcalcio\s+arabo\b|\bcampionato\s+saudita\b", "Saudi Pro League"),
    (r"\b(?:uefa\s+)?champions\s+league\b|лига\s+чемпионов|чемпиондар\s+лигасы|\bлч\b|歐聯", "Champions League"),
    (r"\b(?:uefa\s+)?europa\s+league\b|лига\s+европы|еуропа\s+лигасы|\bле\b|歐霸", "Europa League"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b|лига\s+конференций|конференция\s+лигасы|\bлк\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b|лига\s+наций|ұлттар\s+лигасы", "Nations League"),
    (r"\bserie\s*a1\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1\s+maschile\b", "Serie A1 Maschile"),
    (r"\bsuper\s*lega\b", "SuperLega Maschile"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bserie\s*a\b|серия\s+а|италия\s+чемпионат\w*|campionatul\s+italiei|意甲", "Serie A"),
    (r"\bcoppa\s+italia\b|кубок\s+италии|италия\s+кубог\w*", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|бундеслига\w*|германия\s+чемпионат\w*|德甲", "Bundesliga"), (r"\bdfb[-\s]*pokal\b", "DFB-Pokal"),
    (r"\bla\s*liga\b|ла\s+лига\w*|испания\s+чемпионат\w*|西甲", "LaLiga"), (r"\bpremier\s+league\b|\bапл\b|англия\s+премьер\w*|чемпионат\s+англии|英超", "Premier League"),
    (r"\bfa\s+cup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"),
    (r"\bcopa\s+del\s+rey\b|кубок\s+испании", "Copa del Rey"),
    (r"\bligue\s*1\b|лига\s+1|франция\s+чемпионат\w*|法甲", "Ligue 1"), (r"\bcoupe\s+de\s+france\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b", "Liga Portugal"), (r"\bta[çc]a\s+de\s+portugal\b", "Coppa di Portogallo"),
    (r"\beredivisie\b", "Eredivisie"), (r"\bknvb\s+(?:beker|cup)\b", "Coppa d'Olanda"),
    (r"\bjupiler\b", "Jupiler Pro League"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b", "Süper Lig"), (r"\bt[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\bliga\s+profesional\b|\bcampionato\s+argentino\b", "Campionato Argentino"),
    (r"\bbrasileir[ãa]o\b", "Brasileirão"), (r"\bcopa\s+do\s+brasil\b", "Coppa del Brasile"),
    (r"\blibertadores\b|кубок\s+либертадорес", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bformula\s*1\b|\bf1\b|формула[\s-]?1", "Formula 1"), (r"\bmotogp\b|мотогп", "MotoGP"), (r"\bmoto3\b", "Moto3"),
    (r"\bnfl\b|нфл", "NFL"), (r"\bnba\b|нба", "NBA"), (r"\bnhl\b|нхл", "NHL"), (r"\bkhl\b|қхл|кхл", "KHL"),
    (r"\beurolega\b|\beuroleague\b|евролига", "Eurolega"), (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:world\s+cup|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei])\b", "Mondiali"),
    (r"\b(?:european\s+championships?|campionati\s+europei|europei)\b", "Europei"),
    (r"\bазия\s+чемпионаты\b|чемпионат\s+азии", "Campionati Asiatici"),
    (r"\bcoppa\s+del\s+mondo\b|\bweltcup\b|\bcoupe\s+du\s+monde\b|әлем\s+кубог\w*|кубок\s+мира", "Coppa del Mondo"),
]

SQUADRE_IT = {
    "germany": "Germania", "deutschland": "Germania", "allemagne": "Germania", "alemanha": "Germania", "alemania": "Germania",
    "spain": "Spagna", "spanien": "Spagna", "espagne": "Spagna", "espanha": "Spagna", "espana": "Spagna", "españa": "Spagna",
    "france": "Francia", "frankreich": "Francia", "franca": "Francia", "frança": "Francia",
    "england": "Inghilterra", "angleterre": "Inghilterra", "inglaterra": "Inghilterra",
    "italy": "Italia", "italien": "Italia", "italie": "Italia", "itália": "Italia",
    "netherlands": "Olanda", "niederlande": "Olanda", "pays-bas": "Olanda", "holanda": "Olanda", "holland": "Olanda",
    "belgium": "Belgio", "belgien": "Belgio", "belgique": "Belgio", "belgica": "Belgio", "bélgica": "Belgio",
    "switzerland": "Svizzera", "schweiz": "Svizzera", "suisse": "Svizzera", "suica": "Svizzera", "suíça": "Svizzera",
    "portugal": "Portogallo", "austria": "Austria", "österreich": "Austria", "autriche": "Austria",
    "turkey": "Turchia", "türkiye": "Turchia", "turkiye": "Turchia", "türkei": "Turchia", "turquia": "Turchia",
    "poland": "Polonia", "polen": "Polonia", "pologne": "Polonia", "polônia": "Polonia",
    "sweden": "Svezia", "schweden": "Svezia", "sverige": "Svezia", "suécia": "Svezia",
    "norway": "Norvegia", "norwegen": "Norvegia", "norge": "Norvegia", "noruega": "Norvegia",
    "denmark": "Danimarca", "dänemark": "Danimarca", "danmark": "Danimarca", "dinamarca": "Danimarca",
    "scotland": "Scozia", "schottland": "Scozia", "écosse": "Scozia", "escócia": "Scozia",
    "wales": "Galles", "ireland": "Irlanda", "irland": "Irlanda",
    "czech republic": "Rep. Ceca", "czechia": "Rep. Ceca", "tschechien": "Rep. Ceca", "república tcheca": "Rep. Ceca",
    "hungary": "Ungheria", "ungarn": "Ungheria", "magyarország": "Ungheria", "hungria": "Ungheria",
    "croatia": "Croazia", "kroatien": "Croazia", "croácia": "Croazia", "hrvatska": "Croazia",
    "serbia": "Serbia", "serbien": "Serbia", "srbija": "Serbia", "sérvia": "Serbia",
    "greece": "Grecia", "griechenland": "Grecia", "grécia": "Grecia",
    "brazil": "Brasile", "brasil": "Brasile", "brasilien": "Brasile", "brésil": "Brasile",
    "united states": "Stati Uniti", "usa": "Stati Uniti", "estados unidos": "Stati Uniti",
    "mexico": "Messico", "méxico": "Messico", "mexiko": "Messico",
    "japan": "Giappone", "japão": "Giappone", "japon": "Giappone",
    "south korea": "Corea del Sud", "korea republic": "Corea del Sud", "coreia do sul": "Corea del Sud",
    "china": "Cina", "chine": "Cina", "great britain": "Gran Bretagna",
    "morocco": "Marocco", "marrocos": "Marocco", "maroc": "Marocco",
    "egypt": "Egitto", "cameroon": "Camerun", "ivory coast": "Costa d'Avorio", "south africa": "Sudafrica",
    "fc bayern munich": "Bayern Monaco", "bayern munich": "Bayern Monaco", "bayern münchen": "Bayern Monaco", "fc bayern münchen": "Bayern Monaco",
    "bayer 04 leverkusen": "Bayer Leverkusen", "bayer leverkusen": "Bayer Leverkusen",
    "rb leipzig": "Lipsia", "vfb stuttgart": "Stoccarda", "eintracht frankfurt": "Eintracht Francoforte",
    "1. fc köln": "Colonia", "1. fc koln": "Colonia", "fc cologne": "Colonia", "sc freiburg": "Friburgo",
    "1. fsv mainz 05": "Magonza", "fsv mainz 05": "Magonza", "mainz 05": "Magonza", "mainz": "Magonza",
    "sv werder bremen": "Werder Brema", "werder bremen": "Werder Brema",
    "1. fc union berlin": "Union Berlino", "union berlin": "Union Berlino",
    "borussia mönchengladbach": "Borussia M'gladbach", "borussia monchengladbach": "Borussia M'gladbach",
    "fc augsburg": "Augusta", "hamburger sv": "Amburgo", "fc st. pauli": "St. Pauli",
    "fc barcelona": "Barcellona", "barcelona": "Barcellona",
    "atlético madrid": "Atlético Madrid", "atletico madrid": "Atlético Madrid", "atlético de madrid": "Atlético Madrid", "atletico de madrid": "Atlético Madrid",
    "sevilla fc": "Siviglia", "sevilla": "Siviglia", "athletic club": "Athletic Bilbao", "real betis": "Betis Siviglia", "rc celta": "Celta Vigo",
    "paris saint-germain": "PSG", "paris sg": "PSG",
    "olympique de marseille": "Marsiglia", "olympique marseille": "Marsiglia", "marseille": "Marsiglia",
    "olympique lyonnais": "Lione", "lyon": "Lione", "rc strasbourg alsace": "Strasburgo", "strasbourg": "Strasburgo",
    "ogc nice": "Nizza", "nice": "Nizza", "losc lille": "Lilla", "lille": "Lilla", "toulouse fc": "Tolosa", "toulouse": "Tolosa",
    "fc internazionale milano": "Inter", "inter milan": "Inter", "internazionale": "Inter",
    "ac milan": "Milan", "as roma": "Roma", "ssc napoli": "Napoli", "ss lazio": "Lazio", "acf fiorentina": "Fiorentina",
    "hellas verona": "Verona", "parma calcio 1913": "Parma", "us lecce": "Lecce", "bologna fc": "Bologna",
    "genoa cfc": "Genoa", "torino fc": "Torino", "como 1907": "Como", "us cremonese": "Cremonese",
    "udinese calcio": "Udinese", "cagliari calcio": "Cagliari", "atalanta bc": "Atalanta",
    "sporting cp": "Sporting Lisbona", "sl benfica": "Benfica", "fc porto": "Porto",
    "afc ajax": "Ajax", "ajax amsterdam": "Ajax", "psv eindhoven": "PSV", "feyenoord rotterdam": "Feyenoord",
    "crvena zvezda": "Stella Rossa", "red star belgrade": "Stella Rossa", "sk slavia praha": "Slavia Praga", "slavia praha": "Slavia Praga",
    "ac sparta praha": "Sparta Praga", "sparta praha": "Sparta Praga", "gnk dinamo zagreb": "Dinamo Zagabria",
    "tottenham hotspur": "Tottenham", "wolverhampton wanderers": "Wolverhampton", "manchester united": "Manchester Utd",
    "newcastle united": "Newcastle", "west ham united": "West Ham", "brighton & hove albion": "Brighton", "afc bournemouth": "Bournemouth",
}

CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "қ": "k", "ө": "o", "ү": "u", "ұ": "u", "ә": "a", "ғ": "g", "һ": "h", "і": "i", "ј": "j", "љ": "lj", "њ": "nj",
    "ћ": "c", "џ": "dz", "ђ": "dj",
}

CYR_PHRASES_IT = [
    (r"\bфутбол\b\.?", ""), (r"\bхоккей\b\.?", ""), (r"\bшайбалы\s+хоккей\b\.?", ""),
    (r"\bбаскетбол\b\.?", ""), (r"\bволейбол\b\.?", ""), (r"\bтеннис\b\.?", ""), (r"\bгандбол\b\.?", ""),
    (r"\bконькимен\s+жүгіру\b|\bконькобежный\s+спорт\b", "Pattinaggio di velocità"),
    (r"\bмәнерлеп\s+сырғанау\b|\bфигурное\s+катание\b", "Pattinaggio di figura"),
    (r"\bшорт-трек\b", "Short Track"), (r"\bшаңғы\s+жарысы\b|\bлыжные\s+гонки\b", "Sci di fondo"),
    (r"\bтау\s+шаңғы\w*\b|\bгорные\s+лыжи\b", "Sci alpino"), (r"\bтұғырдан\s+секіру\b", "Salto con gli sci"),
    (r"\bбиатлон\b", "Biathlon"), (r"\bвелоспорт\b", "Ciclismo"), (r"\bжүзу\b|\bплавание\b", "Nuoto"),
    (r"\bиталия\s+кубог\w*\b|\bкубок\s+италии\b", "Coppa Italia"), (r"\bиталия\s+чемпионат\w*\b|\bсерия\s+а\b", "Serie A"),
    (r"\bанглия\s+премьер-лигас\w*\b|\bчемпионат\s+англии\b|\bапл\b", "Premier League"),
    (r"\bуефа\s+чемпиондар\s+лигас\w*\b|\bлига\s+чемпионов\b", "Champions League"),
    (r"\bуефа\s+еуропа\s+лигас\w*\b|\bлига\s+европы\b", "Europa League"),
    (r"\bуефа\s+конференция\s+лигас\w*\b|\bлига\s+конференций\b", "Conference League"),
    (r"\bуефа\s+ұлттар\s+лигас\w*\b|\bлига\s+наций\b", "Nations League"),
    (r"\bәлем\s+кубогының\s+кезеңі\b|\bәлем\s+кубог\w*\b|\bэтап\s+кубка\s+мира\b|\bкубок\s+мира\b", "Coppa del Mondo"),
    (r"\bазия\s+чемпионаты\b|\bчемпионат\s+азии\b", "Campionati Asiatici"),
    (r"\bқхл\b|\bкхл\b", "KHL"), (r"\bнхл\b", "NHL"), (r"\bнба\b", "NBA"),
    (r"\b1/8\s+финал\w*\b", "Ottavi"), (r"\b1/4\s+финал\w*\b", "Quarti"), (r"\b1/2\s+финал\w*\b", "Semifinale"),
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
    (r"\bпсж\b", "PSG"), (r"\bавтомобилист\b", "Avtomobilist"), (r"\bбарыс\b", "Barys Astana"), (r"\bқайрат\b|\bкайрат\b", "Kairat"),
    (r"\bқазақстан\b|\bказахстан\b", "Kazakistan"), (r"\bүндістан\b|\bиндия\b", "India"), (r"\bиталия\b", "Italia"),
    (r"\bқытай\b|\bкитай\b", "Cina"), (r"\bоңтүстік\s+корея\b|\bюжная\s+корея\b", "Corea del Sud"),
    (r"\bжапония\b|\bяпония\b", "Giappone"), (r"\bшвеция\b", "Svezia"), (r"\bпольша\b", "Polonia"), (r"\bгермания\b", "Germania"),
    (r"\bиспания\b", "Spagna"), (r"\bфранция\b", "Francia"), (r"\bанглия\b", "Inghilterra"),
]

TEAM_PY_ALIASES = {
    "inter": "inter", "internazionale": "inter", "intermilan": "inter", "internazionalemilano": "inter", "acmilan": "milan", "milan": "milan",
    "genoa": "genoa", "genua": "genoa", "juventus": "juventus", "napoli": "napoli", "roma": "roma", "asroma": "roma",
    "atalanta": "atalanta", "lazio": "lazio", "fiorentina": "fiorentina", "bologna": "bologna", "torino": "torino",
    "udinese": "udinese", "parma": "parma", "parmacalcio": "parma", "parmacalcio1913": "parma", "lecce": "lecce",
    "verona": "verona", "hellasverona": "verona", "cagliari": "cagliari", "como": "como", "cremonese": "cremonese",
    "frosinone": "frosinone", "venezia": "venezia", "empoli": "empoli", "monza": "monza", "sassuolo": "sassuolo", "pisa": "pisa",
    "barcellona": "barcelona", "barcelona": "barcelona", "realmadrid": "realmadrid",
    "atleticomadrid": "atleticomadrid", "atleticodemadrid": "atleticomadrid", "siviglia": "sevilla", "sevilla": "sevilla",
    "bayernmonaco": "bayern", "bayernmunich": "bayern", "bayernmunchen": "bayern", "bayern": "bayern",
    "borussiadortmund": "dortmund", "dortmund": "dortmund", "bayerleverkusen": "leverkusen", "bayer04leverkusen": "leverkusen", "leverkusen": "leverkusen",
    "rblipsia": "leipzig", "rbleipzig": "leipzig", "lipsia": "leipzig", "leipzig": "leipzig", "stuttgart": "stuttgart", "stoccarda": "stuttgart",
    "eintrachtfrankfurt": "eintrachtfrankfurt", "eintrachtfrancoforte": "eintrachtfrankfurt", "friburgo": "freiburg", "freiburg": "freiburg",
    "magonza": "mainz", "mainz": "mainz", "mainz05": "mainz", "colonia": "koln", "koln": "koln", "werderbrema": "werderbremen", "werderbremen": "werderbremen",
    "manchestercity": "mancity", "mancity": "mancity", "manchesterunited": "manunited", "manunited": "manunited", "manutd": "manunited",
    "liverpool": "liverpool", "arsenal": "arsenal", "chelsea": "chelsea", "tottenham": "tottenham", "tottenhamhotspur": "tottenham",
    "psg": "psg", "parissaintgermain": "psg", "lione": "lyon", "olympiquelyonnais": "lyon", "lyon": "lyon",
    "marsiglia": "marseille", "olympiquedemarseille": "marseille", "marseille": "marseille", "nizza": "nice", "nice": "nice", "lilla": "lille", "lille": "lille",
    "ajax": "ajax", "ajaxamsterdam": "ajax", "feyenoord": "feyenoord", "feyenoordrotterdam": "feyenoord", "psv": "psv", "psveindhoven": "psv",
    "sporting": "sporting", "sportingcp": "sporting", "sportinglisbona": "sporting",
    "stellarossa": "stellarossa", "crvenazvezda": "stellarossa", "redstarbelgrade": "stellarossa",
    "slaviapraga": "slaviapraga", "slaviapraha": "slaviapraga", "spartapraga": "spartapraga", "spartapraha": "spartapraga",
    "clevelandbrowns": "browns", "browns": "browns", "lasvegasraiders": "raiders", "raiders": "raiders",
    "tampabaybuccaneers": "buccaneers", "buccaneers": "buccaneers", "carolinapanthers": "panthers", "panthers": "panthers",
    "cuneo": "cuneo", "grandavolleycuneo": "cuneo", "scandicci": "scandicci", "savinodelbenescandicci": "scandicci",
    "conegliano": "conegliano", "imococonegliano": "conegliano", "milano": "milano", "verovolleymilano": "milano",
    "novara": "novara", "igorgorgonzolanovara": "novara",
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


def traduci_cirillico_it(text):
    s = (text or "").strip()
    if not s or not re.search(r"[а-яА-ЯёЁқҚөӨүҮұҰәӘғҒһҺіІ]", s):
        return s
    for pat, repl in CYR_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    s = translit_cyrillic(s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—")


def traduci_squadra_it(nome):
    n = re.sub(r"\s+", " ", (nome or "")).strip()
    if not n:
        return n
    low = n.lower()
    if low in SQUADRE_IT:
        return SQUADRE_IT[low]
    low_clean = re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk)\b", "", low).strip()
    if low_clean in SQUADRE_IT:
        return SQUADRE_IT[low_clean]
    return n


def traduci_evento_it(ev_str):
    s = traduci_cirillico_it(ev_str or "")
    if not s:
        return s
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante)\b", s, re.I):
        pref = m.group(1) or ""
        t1 = traduci_squadra_it(m.group(2))
        t2 = traduci_squadra_it(m.group(3))
        return f"{pref}{t1} - {t2}"
    return s


def norm_team_py(raw):
    s = translit_cyrillic(re.sub(r"\([^)]*\)", " ", (raw or "").lower()))
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|1|rb)\b", " ", s)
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
    for m in re.finditer(r"\b(201[5-9]|202[0-5])\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1:
            return True
        if yr == NOW.year - 1 and not re.match(r"^\s*[-/]\s*(?:26|2026)\b", (testo or "")[m.end():m.end() + 6]):
            return True
    return False


def estrai_match_da_testo(testo):
    s_raw = re.sub(r"\s+", " ", (testo or "")).strip()
    if not s_raw:
        return None
    uc = r"A-ZÀ-ŸÄÖÜİŞĞÇȘȚŽА-ЯЁҚӨҮҰӘҒҺІЈЉЊЋЏΑ-Ω"
    lc = r"a-zà-ÿäöüışğçăâîșțžőűčďěňřšťůđćа-яёқөүұәғһіјљњћџα-ως"
    al = uc + lc + r"0-9.'’/"
    team_pat = rf"[{uc}][{al}]{{1,22}}(?:\s+(?:di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{al}]{{0,20}})){{0,4}}"
    sep_pat = rf"(?:\s+(?:vs\.?|–|—|-|x|×|@|\bat\b|\bgegen\b|\bcontro\b)\s+|(?<=[{lc}0-9])-(?=[{uc}])|(?<=[{uc}])-(?=[{uc}]))"
    bad_side = (
        r"^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag)?$|"
        r"\b(?:\d+[aª°]\s*g\.?|etapa|tur|giornata|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|"
        r"champions|europa|conference|stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|"
        r"qualifiche|prove|sprint|gara|test|pallavolo|pallanuoto|tennis|calcio|basket|diretta|live|rai|supertennis|202\d)\b"
    )
    for frase in re.split(r"[.!?\n]+", s_raw):
        for chunk in reversed([c.strip() for c in frase.split(":") if c.strip()]):
            chunk_clean = re.sub(
                r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi|sedicesimi|\d+[aª°]?\s*giornata|week\s*\d+|spieltag\s*\d+|thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|diretta|live)\s*[-–—]?\s*",
                "", chunk, flags=re.I,
            ).strip()
            partes = re.split(sep_pat, chunk_clean, flags=re.I)
            if len(partes) >= 3:
                cand_a = re.sub(r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi|\d+[aª°]?\s*giornata)\s+", "", partes[-2].strip(), flags=re.I).strip()
                cand_b = partes[-1].strip()
                if not re.search(bad_side, cand_a, re.I) and not re.search(bad_side, cand_b, re.I) and 2 <= len(cand_a) <= 45 and 2 <= len(cand_b) <= 45:
                    return f"{cand_a} - {cand_b}"
            for m in re.finditer(rf"({team_pat}){sep_pat}({team_pat})", chunk_clean):
                a = re.sub(r"^(?:quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei]|ottavi|\d+[aª°]?\s*giornata)\s+", "", m.group(1).strip(" -–—:.,"), flags=re.I).strip()
                b = m.group(2).strip(" -–—:.,")
                if not re.search(bad_side, a, re.I) and not re.search(bad_side, b, re.I) and 2 <= len(a) <= 45 and 2 <= len(b) <= 45 and a.lower() != b.lower():
                    return f"{a} - {b}"
    return None


def estrai_winter_dettagli(sport, full_text):
    t, low = full_text or "", (full_text or "").lower()
    if sport == "Snowboard":
        if re.search(r"\bbig\s*air\b", low): spec = "Big Air"
        elif re.search(r"\bslopestyle\b", low): spec = "Slopestyle"
        elif re.search(r"\bhalf[-\s]*pipe\b", low): spec = "Halfpipe"
        elif re.search(r"\b(?:snowboard\s*cross|boardercross|sbx)\b", low): spec = "Snowboard Cross"
        elif re.search(r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", low): spec = "Gigante Parallelo"
        elif re.search(r"\bslalom\b", low): spec = "Slalom Parallelo"
        else: spec = "Snowboard"
    else:
        if re.search(r"\b(?:riesenslalom|slalom\s+g[ée]ant|slalom\s+gigante|gigante)\b", low): spec = "Slalom Gigante"
        elif re.search(r"\bsuper[-\s]*g\b", low): spec = "Super-G"
        elif re.search(r"\b(?:discesa|abfahrt|descente|downhill)\b", low): spec = "Discesa Libera"
        elif re.search(r"\bslalom\b", low): spec = "Slalom"
        elif re.search(r"\bkombinat|combin\b", low): spec = "Combinata"
        else: spec = "Sci Alpino"

    has_w = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women)\b", low))
    has_m = bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men)\b", low))
    gen = "Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ""))
    manche = "(1ª Manche)" if re.search(r"\b(?:1\.?\s*(?:lauf|manche|durchgang)|1[aª]\s*manche|1[èe]re\s*manche)\b", low) else ("(2ª Manche)" if re.search(r"\b(?:2\.?\s*(?:lauf|manche|durchgang)|2[aª]\s*manche|2[èe]me\s*manche)\b", low) else ("(Qualificazioni)" if re.search(r"\bqualif", low) else ""))

    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t, re.I)), "")
    if not luogo:
        mv = re.search(r"\b(?:in|aus|da|dalle\s+nevi\s+di|from|à)\s+([A-ZÄÖÜÀ-Ÿ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,22})", t)
        if mv:
            cand = mv.group(1).strip(" .,:-/()")
            if not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo)\b", cand, re.I):
                luogo = cand

    comp = f"Coppa del Mondo • {luogo}" if luogo else "Coppa del Mondo"
    ev = " ".join(p for p in (spec, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower()
    classe = sport
    if sport == "MotoGP":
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
        if re.search(r"\b(?:gara|gare|race|course|carrera)\b|[a-zäöüß]*rennen\b", src): sess = "Gara"; break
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
        if len(f) < 5 or len(f) > 85:
            continue
        if re.search(r"\b(?:telecronaca|commento|a\s+cura\s+di|replica|regia|rai\s*sport)\b", f, re.I):
            continue
        if f.lower() == sport.lower():
            continue
        return traduci_cirillico_it(f)
    return ""


def arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=None):
    t, st, d = (title or "").strip(), (sub_title or "").strip(), (desc or "").strip()
    all_info = f"{t} {st} {d}".strip()
    if sport in ("Sci Alpino", "Snowboard"):
        return estrai_winter_dettagli(sport, all_info)
    if sport in ("MotoGP", "Formula 1"):
        return estrai_motori_dettagli(sport, t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, all_info, re.I)), "")
    if not comp:
        if sport == "Calcio" and re.search(SAUDI_CLUBS_REGEX, all_info, re.I):
            comp = "Saudi Pro League"
        else:
            c_clean = traduci_cirillico_it((cats or "").strip())
            comp = c_clean if (c_clean and not re.match(r"^(?:sport|sports|altro|altri|evento|tv|spor|fotbal|labdarúgás|atletica|tennis|tenis)$", c_clean, re.I)) else sport

    if sport in ("Pallavolo", "Pallanuoto") and comp in ("Serie A", "Pallavolo", "Pallanuoto"):
        if re.search(r"\bfemminil[ei]|donne|fineco\b", all_info, re.I): comp = "Serie A1 Femminile"
        elif re.search(r"\bmaschil[ei]|uomini\b", all_info, re.I): comp = "Serie A1 Maschile"

    if sport == "Altri Sport":
        for pat_alt, lbl_alt in ((r"\bbadminton\b|бадминтон", "Badminton"), (r"\bhyrox\b", "Hyrox"), (r"\btriathlon\b", "Triathlon"), (r"\bginnastica\b|gymnastics|гимнастика", "Ginnastica"), (r"\bscherma\b|fencing|фехтование", "Scherma"), (r"\bvela\b|sailing", "Vela"), (r"\bcanottaggio\b|canoa|rowing", "Canottaggio / Canoa")):
            if re.search(pat_alt, all_info, re.I) and lbl_alt.lower() not in comp.lower():
                comp = f"{lbl_alt} • {comp}" if comp != "Altri Sport" else lbl_alt
                break

    match_str = estrai_match_da_testo(t) or estrai_match_da_testo(st) or estrai_match_da_testo(d)
    if match_str:
        match_str = traduci_evento_it(match_str)
        ev = f"NFL: {match_str}" if comp == "NFL" and "nfl" not in match_str.lower() else match_str
    elif st and len(st) >= 4 and st.lower() not in t.lower() and not re.match(r"^(?:sport|202\d|live|diretta)$", st, re.I):
        ev = traduci_evento_it(f"{t}: {st}" if len(t) < 28 else st)
    else:
        ev = traduci_evento_it(t)

    if re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|calcio|fotbal|fudbal|basket|pallavolo|pallamano|nuoto|ciclismo|hockey|rugby|golf|sport|pattinaggio(?:\s+di\s+figura)?)$", ev.strip(), re.I):
        extra_d = _estrai_dettaglio_desc(d, sport)
        if extra_d:
            ev = extra_d
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    tl, cl = (title_text or "").lower(), (cats_text or "").lower()
    tl_with_cats = f"{tl} {cl}".strip()
    t = (full_text_for_checks or title_text or "").lower()

    if any(p in t for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl):
        return None
    if re.search(REPLAY_REGEX, tl) or (re.search(REPLAY_REGEX, t) and not re.search(LIVE_WORDS_REGEX, tl)):
        return None
    if ha_anno_passato(tl) or any(re.search(pat, t) for pat in ESCLUDI_SPORT_REGEX) or re.search(SECONDA_DIVISIONE_REGEX, t) or re.search(CANALI_BR_ESCLUSI_REGEX, t):
        return None

    is_match_or_race = bool(re.search(r"(\s+-\s+|\s+–\s+|\bvs\.?\b|×|\s+x\s+|\s+@\s+|\s+at\s+|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto3|formula\s*1|f1|superbike|qualif\w*|gara|race|rennen|sprint\w*|test|slalom|discesa|super-?g|gigante|semifinale|finale|quarti|ottavi)\b)", tl))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t) or re.search(MAGAZINE_NO_MATCH_REGEX, tl) or re.search(MAGAZINE_NO_MATCH_REGEX, t))):
        return None

    def valida_sport(sport_name):
        if sport_name == "Calcio":
            if re.search(CALCIO_FEMMINILE_REGEX, t) or re.search(BR_STATALE_CALCIO_REGEX, t):
                return None
            if (re.search(ROMANIA_CALCIO_REGEX, t) and not re.search(EURO_CUPS_REGEX, t)) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid)\b", t) and not re.search(EURO_CUPS_REGEX, t)):
                return None
            if ("golazo" in (canale or "").lower() or paese == "USA") and (re.search(US_SOCCER_REGEX, t) or re.match(r"^\s*canada\s*$", tl)):
                return None
            is_intl = bool(re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|asian\s+cup|afc\s+champions)\b", t))
            if not is_intl and (re.search(UZBEK_CALCIO_REGEX, t) or re.search(INDIAN_CALCIO_REGEX, t) or re.search(VENEZUELA_CALCIO_REGEX, t) or re.search(MEXICO_CALCIO_REGEX, t)):
                return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t):
                if paese not in ("Italia", "DAZN Free Italia", "") or re.search(r"\b(?:brasil|brasileir|argentin|ecuador|colombia|chile|rugby|basket|volley|pallavolo)\b", t):
                    return None
            if paese == "Svizzera" and not re.search(EURO_CUPS_REGEX, t) and (re.search(SWISS_LEAGUE_REGEX, t) or re.search(SWISS_CLUBS_REGEX, t)):
                return None
        elif sport_name == "Hockey su ghiaccio":
            if paese in ("Portogallo", "Portogallo YouTube") and not re.search(r"\b(?:gelo|ice|nhl|khl|ghiaccio)\b", t):
                return None
        elif sport_name == "Pallanuoto":
            if not re.search(ITALIAN_WATERPOLO_REGEX, t):
                return None
        elif sport_name == "Pallamano":
            if not re.search(HANDBALL_EURO_REGEX, t):
                return None
        elif sport_name == "Pallavolo":
            if re.search(BR_VOLLEY_MASC_REGEX, t):
                return None
            if paese == "Brasile YouTube" and not re.search(r"\b(?:vnl|mondiali|world\s+cup|olimp|sul-americano)\b", t):
                return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t):
                return None
        elif re.search(r"\bserie\s*b(?:kt)?\b", t):
            return None
        return sport_name

    for sport, patterns in REGOLE_SPORT:
        if any(re.search(pat, tl) for pat in patterns):
            return valida_sport(sport)
    if cl:
        for sport, patterns in REGOLE_SPORT:
            if any(re.search(pat, tl_with_cats) for pat in patterns):
                return valida_sport(sport)
    if canale_solo_sport and re.search(r"(\bx\b|vs\.?|×|対|\s-\s|\s–\s|\s—\s|\s·\s|\s@\s)", tl):
        if re.search(r"\bserie\s*b(?:kt)?\b", t):
            return None
        return valida_sport("Calcio") if re.search(r"\b(?:fc|fk|sc|cf|united|city|real|inter|milan|juventus|roma|napoli|bayern)\b", tl) else "Altri Sport"
    return None


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (ESPN -10/+7 gg + OpenLigaDB + SportEventz + UK/US live)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Copa del Rey"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "DFB-Pokal"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/por.1", "Calcio", "Liga Portugal"),
        ("soccer/ned.1", "Calcio", "Eredivisie"), ("soccer/bel.1", "Calcio", "Jupiler Pro League"), ("soccer/tur.1", "Calcio", "Süper Lig"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.europa", "Calcio", "Europa League"),
        ("soccer/uefa.europa.conf", "Calcio", "Conference League"), ("soccer/uefa.nations", "Calcio", "Nations League"),
        ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/arg.1", "Calcio", "Campionato Argentino"),
        ("soccer/conmebol.libertadores", "Calcio", "Coppa Libertadores"), ("soccer/conmebol.sudamericana", "Calcio", "Coppa Sudamericana"),
        ("soccer/fifa.world", "Calcio", "Mondiali"),
        ("basketball/nba", "Basket & NBA", "NBA"), ("basketball/mens-college-basketball", "Basket & NBA", "NCAA"),
        ("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"),
        ("tennis/atp", "Tennis", "ATP"), ("tennis/wta", "Tennis", "WTA"),
    ]
    start_ref = MIN_DT - timedelta(days=10)
    months = sorted({(start_ref + timedelta(days=d)).strftime("%Y%m") for d in range(18)})
    fixtures = []
    sess = requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            if sport == "Tennis" and ev.get("groupings"):
                tourn_name = (ev.get("name") or comp_lbl).strip()
                for grp in ev.get("groupings", []):
                    for comp in grp.get("competitions", []):
                        dt_raw = comp.get("date") or ev.get("date") or ""
                        competitors = comp.get("competitors") or []
                        if not dt_raw or len(competitors) < 2: continue
                        t1 = ((competitors[0].get("athlete") or {}).get("displayName") or "").strip()
                        t2 = ((competitors[1].get("athlete") or {}).get("displayName") or "").strip()
                        if not t1 or not t2: continue
                        try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception: continue
                        if start_ref <= dt_rome <= MAX_DT:
                            out.append({"dt": dt_rome, "sport": "Tennis", "comp": tourn_name, "t1": t1, "t2": t2, "keys_list": [tuple(sorted((norm_team_py(t1), norm_team_py(t2))))]})
                continue

            dt_raw = ev.get("date") or ""
            comps = ev.get("competitions") or []
            if not dt_raw or not comps or len(comps[0].get("competitors") or []) < 2: continue
            competitors = comps[0]["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1 = (ht.get("displayName") or ht.get("shortDisplayName") or "").strip()
            t2 = (at.get("displayName") or at.get("shortDisplayName") or "").strip()
            if not t1 or not t2: continue
            try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception: continue
            if start_ref <= dt_rome <= MAX_DT:
                k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                s1, s2 = (ht.get("shortDisplayName") or ht.get("name") or t1), (at.get("shortDisplayName") or at.get("name") or t2)
                k_short = tuple(sorted((norm_team_py(s1), norm_team_py(s2))))
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list({k_full, k_short})})
        return out

    def fetch_espn(path, sport, comp_lbl, ym):
        out = []
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={ym}&limit=250", timeout=12)
            if r.ok: out.extend(parse_espn_events(r.json(), sport, comp_lbl))
            if not out and ym == NOW.strftime("%Y%m"):
                r2 = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=200", timeout=12)
                if r2.ok: out.extend(parse_espn_events(r2.json(), sport, comp_lbl))
        except Exception:
            pass
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(fetch_espn, p, s, c, ym) for p, s, c in leagues for ym in months]):
            fixtures.extend(fut.result())

    for ol_slug, ol_comp in (("bl1", "Bundesliga"), ("dfb", "DFB-Pokal")):
        try:
            r = sess.get(f"https://api.openligadb.de/getmatchdata/{ol_slug}", timeout=12)
            if r.ok:
                for mt in r.json():
                    utc_s, t1, t2 = mt.get("matchDateTimeUTC") or "", ((mt.get("team1") or {}).get("teamName") or "").strip(), ((mt.get("team2") or {}).get("teamName") or "").strip()
                    if not utc_s or not t1 or not t2: continue
                    dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if start_ref <= dt_rome <= MAX_DT:
                        fixtures.append({"dt": dt_rome, "sport": "Calcio", "comp": ol_comp, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((norm_team_py(t1), norm_team_py(t2))))]})
        except Exception:
            pass

    for lfotv_url in ("https://www.live-footballontv.com/live-football-on-tv.html", "https://www.live-footballontv.com/freeview-football-on-tv.html"):
        try:
            r = http_get(lfotv_url, timeout=15)
            if r.status_code != 200: continue
            cur_date = NOW.astimezone(LONDON_TZ).date()
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                if not ln: continue
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    m_uk = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}[md.group(2)]
                    try: cur_date = datetime(int(md.group(3)), m_uk, int(md.group(1))).date()
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I)
                if mt:
                    t1, t2 = mt.group(3).strip(), mt.group(4).strip()
                    dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                    if start_ref <= dt_r <= MAX_DT:
                        fixtures.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((norm_team_py(t1), norm_team_py(t2))))]})
        except Exception:
            pass

    for se_url in ("https://www.sporteventz.com/en/", "https://www.sporteventz.com/en/all-sports"):
        try:
            r = http_get(se_url, timeout=15)
            if r.status_code != 200: continue
            cur_date = NOW.date()
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                md = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", ln)
                if md and len(ln) < 35:
                    try: cur_date = datetime(int(md.group(3)), int(md.group(2)), int(md.group(1))).date()
                    except Exception: pass
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if mt:
                    pair = extract_team_pair_py(mt.group(3))
                    if pair:
                        dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                        parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(mt.group(3)) or "", maxsplit=1)
                        if len(parts) == 2 and start_ref <= dt_r <= MAX_DT:
                            fixtures.append({"dt": dt_r, "sport": "", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair]})
        except Exception:
            pass

    for day_off in (0, 1, 2):
        target_uk = (NOW.astimezone(LONDON_TZ) + timedelta(days=day_off)).date()
        try:
            r = http_get(f"https://www.wheresthematch.com/live-sport-on-tv/?showdatestart={target_uk.strftime('%Y%m%d')}", timeout=15)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i == 0: continue
                cand = lines[i - 1]
                pair = extract_team_pair_py(cand)
                if pair:
                    dt_r = datetime(target_uk.year, target_uk.month, target_uk.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                    parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(cand) or "", maxsplit=1)
                    if len(parts) == 2 and start_ref <= dt_r <= MAX_DT:
                        fixtures.append({"dt": dt_r, "sport": "", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair]})
        except Exception:
            pass

    print(f"✅ Calendari reali caricati: {len(fixtures)} partite")
    return fixtures


def _parse_italian_article_date(text, fallback_dt):
    mesi = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
    m = re.search(r"\b(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b", (text or "").lower())
    if not m: return fallback_dt
    g, mese = int(m.group(1)), mesi[m.group(2)]
    anno = int(m.group(3)) if m.group(3) else fallback_dt.year
    if not m.group(3):
        if fallback_dt.month == 12 and mese == 1: anno += 1
        elif fallback_dt.month == 1 and mese == 12: anno -= 1
    try: return datetime(anno, mese, g, tzinfo=ROME_TZ)
    except Exception: return fallback_dt


def _extract_it_channels_and_delays(canali_txt, default_ora, sport_hint=""):
    low = (canali_txt or "").lower()
    delays, dirette = [], []
    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low) or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora))
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora))

    channel_specs = [
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", r"rai\s*play\s*sport\s*1"),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", r"rai\s*play\s*sport\s*2"),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", r"rai\s*play\s*sport\s*3"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd)?"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*1(?:\s*hd)?\b"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*2(?:\s*hd)?\b"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*3(?:\s*hd)?\b"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b"),
    ]
    for ch_name, ch_link, ch_pat in channel_specs:
        for m in re.finditer(ch_pat, low):
            prefix = low[max(0, m.start() - 55):m.start()]
            suffix = low[m.end():min(len(low), m.end() + 35)]
            if re.search(r"\bdifferita\b|\breplica\b", prefix) or re.search(r"\bdifferita\b|\breplica\b", suffix):
                delays.append((sport_hint, default_ora))
                continue
            ora_ch = default_ora
            m_dalle = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            dirette.append((ch_name, ch_link, ora_ch))
            break

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp:
        pref_rp = low[max(0, m_rp.start() - 55):m_rp.start()]
        suff_rp = low[m_rp.end():min(len(low), m_rp.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_rp) and not re.search(r"\bdifferita\b|\breplica\b", suff_rp):
            ora_rp = default_ora
            m_rp_t = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_rp) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suff_rp)
            if m_rp_t and 0 <= int(m_rp_t.group(1)) <= 23 and 0 <= int(m_rp_t.group(2)) <= 59:
                ora_rp = f"{int(m_rp_t.group(1)):02d}:{m_rp_t.group(2)}"
            dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp))
    return dirette, delays


def scarica_guide_italiane():
    eventi, tv8_differite, tv8_dirette, rai_differite, it_dates = [], [], [], set(), set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + Datasport + Sportface)...")

    def parse_article_lines(art_dt, lines, is_daily_schedule):
        date_str = art_dt.strftime("%Y-%m-%d")
        if is_daily_schedule:
            it_dates.add(date_str)
        cur_sport = ""
        for line in lines:
            if not is_daily_schedule and "tv8" not in line.lower():
                continue
            # Formato OA Sport / Sportface: "12:00 Nuoto, Mondiali... – Diretta tv su..."
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?\s*[,:]?\s+(.+)$", line, re.I)
            if m_time:
                ora_ev = f"{int(m_time.group(1)):02d}:{m_time.group(2)}"
                rest = m_time.group(3).strip()
                parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1)
                if len(parts) != 2: parts = re.split(r"\s+-\s+", rest, maxsplit=1)
                if len(parts) != 2: continue
                ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            # Formato Datasport: "NUOTO. Campionati... Ore 18:00 – Finali. Diretta TV: ... Diretta streaming: ..."
            elif "diretta" in line.lower() and re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()):
                m_ds = re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—-]?\s*(.+?)\.\s*(diretta\s+.+)$", line, re.I)
                if not m_ds: continue
                ora_ev = f"{int(m_ds.group(2)):02d}:{m_ds.group(3)}"
                ev_desc = f"{m_ds.group(1).strip(' .')} {m_ds.group(4).strip()}".strip()
                canali_txt = m_ds.group(5).strip()
            else:
                if re.match(r"^[A-ZÀ-Ÿ\s&]{3,25}\.$", line):
                    cur_sport = line.rstrip(".")
                if "tv8" in line.lower() and re.search(r"\bdifferit", line.lower()):
                    m_tv8 = re.search(r"(\d{1,2})[.:](\d{2})", line)
                    tv8_differite.append((date_str, classifica_sport(line, line, False, paese="Italia") or "", f"{int(m_tv8.group(1)):02d}:{m_tv8.group(2)}" if m_tv8 else "", line.lower()))
                continue

            ev_full = f"{cur_sport} {ev_desc}".strip() if cur_sport and cur_sport.lower() not in ev_desc.lower() else ev_desc
            sport = classifica_sport(ev_full, ev_full, False, paese="Italia")
            if not sport:
                if "tv8" in canali_txt.lower() and re.search(r"\bdifferita\b|\breplica\b", canali_txt.lower()):
                    _, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, "")
                    for sp_d, ora_d in delays: tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
                continue

            dirette, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower(): tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
                if "rai" in canali_txt.lower(): rai_differite.add((date_str, sp_d))
            if not is_daily_schedule: continue
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia")
            for ch_name, ch_link, ora_ch in dirette:
                if ch_name == "TV8": tv8_dirette.append((date_str, sport, ora_ch))
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "_live": True})

    # 1) OA Sport (pagina tag + RSS + WP API per data)
    oa_urls = set()
    try:
        r_tag = http_get("https://www.oasport.it/tag/sport-in-tv-oggi/", timeout=20)
        if r_tag.status_code == 200:
            for a in BeautifulSoup(r_tag.text, "html.parser").find_all("a", href=True):
                h = a["href"]
                if "oasport.it/" in h and ("sport-in-tv" in h.lower() or "tv8" in h.lower()):
                    oa_urls.add(h)
    except Exception:
        pass

    for u in list(oa_urls)[:6]:
        try:
            rp = http_get(u, timeout=20)
            if rp.status_code != 200: continue
            sp = BeautifulSoup(rp.text, "html.parser")
            tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
            art_dt = _parse_italian_article_date(tit, NOW)
            if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                art_body = sp.find("article") or sp
                lines = [re.sub(r"\s+", " ", x).strip() for x in art_body.get_text("\n").splitlines() if x.strip()]
                parse_article_lines(art_dt, lines, "sport in tv" in tit.lower())
        except Exception:
            pass

    if not oa_urls:
        for query in ("Sport+in+tv+oggi", "TV8+differita"):
            try:
                r = http_get(f"https://www.oasport.it/wp-json/wp/v2/posts?search={query}&orderby=date&order=desc&per_page=6", timeout=20)
                if r.status_code == 200 and r.text.strip().startswith("["):
                    for p in r.json():
                        tit = html_lib.unescape(BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True))
                        art_dt = _parse_italian_article_date(tit, NOW)
                        if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n").splitlines() if x.strip()]
                            parse_article_lines(art_dt, lines, "sport in tv" in tit.lower())
            except Exception:
                pass

    # 2) Datasport & Sportface (integrazione extra RaiPlay / TV gratis)
    for tag_url, kw in (("https://www.datasport.it/sport-in-tv/", "sport-in-tv"), ("https://www.sportface.it/category/sport-in-tv/", "sport-in-tv")):
        try:
            r_t = http_get(tag_url, timeout=20)
            if r_t.status_code != 200: continue
            seen_ds = set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"])
                if kw in h.lower() and h != tag_url and h not in seen_ds and not h.endswith("/feed/"):
                    seen_ds.add(h)
                    rp = http_get(h, timeout=18)
                    if rp.status_code == 200:
                        sp = BeautifulSoup(rp.text, "html.parser")
                        tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
                        art_dt = _parse_italian_article_date(tit, NOW)
                        if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                            lines = [re.sub(r"\s+", " ", x).strip() for x in (sp.find("article") or sp).get_text("\n").splitlines() if x.strip()]
                            parse_article_lines(art_dt, lines, True)
                    if len(seen_ds) >= 3: break
        except Exception:
            pass

    print(f"✅ Guide Italiane: {len(eventi)} eventi diretti IT, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, rai_differite, it_dates


def scarica_raiplay_sport():
    risultati = []
    print("🇮🇹 Controllo API ufficiali RaiPlay (dirette.json + RaiPlay Sport 1/2/3)...")
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=15)
        if r_dir.status_code == 200 and r_dir.text.strip().startswith("{"):
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport", ch_name, re.I): continue
                cur = item.get("currentItem") or {}
                tit = (cur.get("name") or "").strip()
                desc = (cur.get("description") or "").strip()
                if tit and not re.search(r"palinsesto|nessuna trasmissione", tit, re.I):
                    sport = classifica_sport(tit, f"{tit} {desc}", True, paese="Italia")
                    if sport:
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia")
                        slug = re.sub(r"\s+", "", ch_name.lower())
                        risultati.append({"data": NOW.strftime("%Y-%m-%d"), "ora": NOW.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{slug}", "_live": True})
    except Exception:
        pass

    for idx in (1, 2, 3):
        ch_name = f"RaiPlay Sport {idx}"
        ch_link = f"https://www.raiplay.it/dirette/raiplaysport{idx}"
        for d_off in range(7):
            dt_d = NOW + timedelta(days=d_off)
            d_api, d_iso = dt_d.strftime("%d-%m-%Y"), dt_d.strftime("%Y-%m-%d")
            found_day = False
            for slug in (f"RaiPlaySport{idx}", f"raiplaysport{idx}", f"rai-play-sport-{idx}"):
                if found_day: break
                try:
                    r = http_get(f"https://www.raiplay.it/palinsesto/app/old/{slug}/{d_api}.json", timeout=12)
                    if r.status_code == 200 and r.text.strip().startswith("{"):
                        evs = r.json().get("events", [])
                        if evs: found_day = True
                        for ev in evs:
                            tit = (ev.get("name") or ev.get("title") or "").strip()
                            sub = ((ev.get("program") or {}).get("name") or "").strip() if isinstance(ev.get("program"), dict) else ""
                            desc = (ev.get("description") or "").strip()
                            mt = re.search(r"(\d{2}):(\d{2})", (ev.get("hour") or ev.get("timePublished") or ""))
                            if not tit or not mt: continue
                            sport = classifica_sport(f"{tit} {sub}".strip(), f"{tit} {sub} {desc}".strip(), True, paese="Italia")
                            if sport:
                                comp, ev_clean = arricchisci_epg(tit, sub, desc, "", sport, "Italia")
                                risultati.append({"data": d_iso, "ora": f"{mt.group(1)}:{mt.group(2)}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "_live": True})
                except Exception:
                    pass
    print(f"✅ RaiPlay Sport ufficiale: {len(risultati)} eventi")
    return risultati


def _is_tv8_differita(date_str, sport, title_low, has_live, dt, tv8_differite, tv8_dirette):
    if re.search(r"\bdifferit|\breplica\b|\bsintesi\b|\bhighlights\b", title_low): return True
    mins = dt.hour * 60 + dt.minute
    for d_str, sp_l, o_l in tv8_dirette:
        if d_str == date_str and (not sp_l or sp_l == sport) and abs(mins - (int(o_l[:2]) * 60 + int(o_l[3:]))) <= 60:
            return False
    for d_str, sp_d, o_d, info_d in tv8_differite:
        if d_str != date_str: continue
        if o_d and abs(mins - (int(o_d[:2]) * 60 + int(o_d[3:]))) <= 75: return True
        if sport in ("Formula 1", "MotoGP") and (sp_d == sport or sport.lower().replace(" ", "") in info_d.replace(" ", "")): return True
        if sport == "Calcio" and ("calcio" in info_d or "europa league" in info_d or "conference" in info_d): return True
    if sport in ("Formula 1", "MotoGP") and not has_live: return True
    if sport == "Calcio" and not has_live and (dt.hour >= 22 or dt.hour < 18): return True
    return False


def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati, golazo_found = [], 0
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    it_events, it_dates = it_events or [], it_dates or set()
    rai_sport_it_slots = {(e["data"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events if e.get("canale") == "Rai Sport"}

    def process_feed(paese_key, cfg):
        nonlocal golazo_found
        paese_base = cfg.get("paese_label", paese_key)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            val = (nome_can, info["link"], info.get("paese_override", paese_base), info.get("sport_only", False))
            for cid_raw in info.get("ids", []): ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []): alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val

        print(f"📡 Scarico guida TV per {paese_key}...")
        try:
            resp = requests.get(cfg["epg_url"], timeout=90, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
        except Exception as e:
            print(f"⚠️ Errore EPG {paese_key}: {e}")
            return

        matched_ids, count = {}, 0
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                for _, elem in ET.iterparse(gz, events=("end",)):
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        if cid.strip().lower() in ids_map:
                            matched_ids[cid] = ids_map[cid.strip().lower()]
                        else:
                            for dn in elem.findall("display-name"):
                                k = re.sub(r"\s+", " ", (dn.text or "").strip().lower())
                                if k in alias_map: matched_ids[cid] = alias_map[k]; break
                        elem.clear()
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid in matched_ids:
                            s = (elem.attrib.get("start") or "").strip()
                            if s and " " not in s: s = s[:14] + " +0000"
                            try: dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
                            except Exception: dt = None
                            if dt and MIN_DT <= dt <= MAX_DT:
                                title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
                                cats = " ".join((c.text or "") for c in elem.findall("category"))
                                if elem.find("previously-shown") is not None or re.search(NON_SPORT_CATS_REGEX, cats.lower()):
                                    elem.clear(); continue

                                nc, lk, paese_eff, sport_only = matched_ids[cid]
                                title_sub, full_text = f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip()
                                has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:300]}".lower()))

                                if paese_eff == "Portogallo" and nc.startswith("DAZN ") and not has_live:
                                    elem.clear(); continue
                                if nc == "Das Erste" and "sportschau" in title.lower() and not re.search(r"\blive\b", title.lower()):
                                    elem.clear(); continue
                                if nc == "Eurosport 1 DE" and not has_live:
                                    elem.clear(); continue
                                if nc == "SuperTennis" and (not has_live or dt.hour < 9 or (re.search(r"\bep\.?\s*\d+\b", title.lower()) and not has_live)):
                                    elem.clear(); continue
                                if nc == "Rai Sport" and dt.hour < 13 and not has_live:
                                    elem.clear(); continue

                                mins_day = dt.hour * 60 + dt.minute
                                if mins_day < 510 and not has_live and not re.search(r"\b(?:nfl|nba|ncaa|nhl|mlb|usa|canada|australia|giappone|tokyo|japan|china|cina|copper\s+mountain|killington|beaver\s+creek|aspen|qatar|brasile|argentin|mls)\b", full_text.lower()):
                                    elem.clear(); continue

                                sport = classifica_sport(title_sub, full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                if sport and title:
                                    d_str = dt.strftime("%Y-%m-%d")
                                    if nc == "TV8" and _is_tv8_differita(d_str, sport, f"{title} {sub_title} {desc}".lower(), has_live, dt, tv8_differite, tv8_dirette):
                                        elem.clear(); continue
                                    # Su Rai Sport, se abbiamo già coperto quel giorno dalle guide italiane (OA Sport/Datasport/Sportface), scarta le repliche non confermate
                                    if nc == "Rai Sport" and d_str in it_dates and sport in ("Nuoto", "Atletica", "Pattinaggio", "Sci Alpino", "Snowboard", "Biathlon & Fondo", "Ciclismo"):
                                        if not any(d == d_str and abs(mins_day - m_oa) <= 35 for d, m_oa in rai_sport_it_slots):
                                            elem.clear(); continue
                                    if nc == "Das Erste" and sport in ("Sci Alpino", "Snowboard") and not has_live:
                                        elem.clear(); continue
                                    low_all = full_text.lower()
                                    if sport == "MotoGP" and nc in ("RSI La 1", "RSI La 2", "DF1") and re.search(r"\bmoto\s*3\b", f"{title} {sub_title}".lower()) and dt.hour >= 14:
                                        elem.clear(); continue
                                    if sport == "Calcio" and 0 <= dt.hour < 12 and not has_live and not re.search(r"\b(?:argentin|boca|river|racing|independiente|san lorenzo|brasile|brasil|flamengo|palmeiras|botafogo|corinthians|sao paulo|libertadores|sudamericana|australia|a-league)\b", low_all):
                                        elem.clear(); continue
                                    if nc in ("Sportitalia", "SoloCalcio") and sport == "Calcio" and re.search(r"\b(?:premier\s+league|champions\s+league|europa\s+league|conference\s+league|bundesliga|laliga|la\s+liga|ligue\s*1|eredivisie|serie\s+a|serie\s+b|coppa\s+italia|fa\s+cup|dfb)\b", low_all):
                                        elem.clear(); continue

                                    comp, ev_fin = arricchisci_epg(title, sub_title, desc, cats, sport, paese_eff, dt=dt)
                                    if nc == "CBS Sports Golazo": golazo_found += 1
                                    risultati.append({"data": d_str, "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_fin, "paese": paese_eff, "canale": nc, "link": lk, "_live": has_live})
                                    count += 1
                        elem.clear()
        except Exception as e:
            print(f"⚠️ Errore XML {paese_key}: {e}")
        print(f"✅ {paese_key}: trovati {count} eventi")

    for p_key, cfg in PAESI_TV.items():
        process_feed(p_key, cfg)
    if golazo_found == 0:
        process_feed("USA (Golazo Plex)", {
            "paese_label": "USA",
            "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
            "canali": {"CBS Sports Golazo": {"ids": ["cbs.sports.golazo.network.plex", "cbs-sports-golazo-network"], "alias": ["cbs sports golazo network", "cbs sports golazo"], "link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "sport_only": True}},
        })
    return risultati


def scarica_livesportsontv_usa():
    risultati = []
    print("🇺🇸 Controllo LiveSportsOnTV (Telemundo / Telemundo Deportes Ahora / Golazo / Fandango)...")
    channels = [
        ("https://www.livesportsontv.com/channel/telemundo-deportes-ahora", "Telemundo Deportes Ahora", "https://www.youtube.com/@deportes"),
        ("https://www.livesportsontv.com/channel/telemundo", "Telemundo", "https://www.telemundodeportes.com/"),
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        ("https://www.livesportsontv.com/channel/fandango", "Fandango (USA)", "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140"),
    ]
    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    now_et = NOW.astimezone(ET_TZ)
    for url, ch_name, ch_link in channels:
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low == "today": cur_date = now_et.date(); continue
                if low == "tomorrow": cur_date = (now_et + timedelta(days=1)).date(); continue
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low)
                if md and len(ln) < 25:
                    m_num = mesi_en[md.group(2)]
                    yr = now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0)
                    try: cur_date = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
                if not mt: continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12: hh += 12
                    elif mt.group(3) == "am" and hh == 12: hh = 0
                ev_title, comp_hint = "", ""
                for off in range(1, 5):
                    if i + off >= len(lines): break
                    cand = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}", cand) or cand.lower() in ("today", "tomorrow", "live"): break
                    if not ev_title and (re.search(r"(\bvs\.?\b|\s-\s|\bx\b)", cand.lower()) or len(cand) >= 5):
                        ev_title = cand
                    elif ev_title and not comp_hint and len(cand) < 45 and ch_name.split()[0].lower() not in cand.lower():
                        comp_hint = cand; break
                if not ev_title: continue
                sport = classifica_sport(f"{ev_title} {comp_hint}".strip(), f"{ev_title} {comp_hint}".strip(), True, paese="USA", canale=ch_name)
                if not sport: continue
                try: dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, "USA", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "USA", "canale": ch_name, "link": ch_link, "_live": True})
        except Exception:
            pass
    print(f"✅ LiveSportsOnTV USA: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {"ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12}
    print("🇷🇴 Controllo Digi Sport RO (Exclusiv online)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=25)
            if r.status_code != 200: continue
            cur_date, in_online = NOW.astimezone(BUCHAREST_TZ).date(), ("exclusiv-online" in url)
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                line = re.sub(r"\s+", " ", raw).strip()
                if not line: continue
                low = line.lower()
                if "exclusiv online" in low or "exclusiv pe digisport.ro" in low or "live video" in low: in_online = True; continue
                if re.match(r"^(?:digi\s*sport\s*[1-4]|programele\s+digi)", low): in_online = ("exclusiv-online" in url)
                md = re.search(r"\b(\d{1,2})\s+(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie|ian|feb|mar|apr|iun|iul|aug|sep|oct|noi|dec)\b", low)
                if md and len(line) < 45:
                    m_num = mesi_ro[md.group(2)]
                    try: cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    except Exception: pass
                if not in_online: continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", line)
                if not mt: continue
                titolo = re.sub(r"\b\d{1,2}:\d{2}\b", "", line).replace("|", " ").strip(" -–—•")
                if len(titolo) < 5: continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale="Digi Sport Online")
                if not sport: continue
                try: dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Romania", "canale": "Digi Sport Online", "link": "https://www.digisport.ro/live", "_live": True})
        except Exception:
            pass
    print(f"✅ Digi Sport Online: {len(risultati)} eventi")
    return risultati


def scarica_rsi_play():
    risultati, items = [], []
    print("🇨🇭 Controllo RSI Play Svizzera...")
    try:
        r = http_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=25)
        if r.status_code == 200: items.extend(r.json().get("mediaList", []))
    except Exception:
        pass
    if not items:
        try:
            r = http_get("https://www.rsi.ch/play/tv/sport", timeout=25)
            if r.status_code == 200:
                sc = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
                if sc and sc.string:
                    def walk(obj):
                        if isinstance(obj, dict):
                            if "title" in obj and ("validFrom" in obj or "date" in obj or "startDate" in obj): items.append(obj)
                            for v in obj.values(): walk(v)
                        elif isinstance(obj, list):
                            for v in obj: walk(v)
                    walk(json.loads(sc.string))
        except Exception:
            pass
    for it in items:
        title, lead = (it.get("title") or "").strip(), (it.get("lead") or it.get("description") or "").strip()
        cat = (it.get("category") or {}).get("title", "") if isinstance(it.get("category"), dict) else ((it.get("show") or {}).get("title", "") if isinstance(it.get("show"), dict) else "")
        raw_dt = it.get("validFrom") or it.get("startDate") or it.get("date") or ""
        if not title or not raw_dt: continue
        try: dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception: continue
        if not (MIN_DT <= dt <= MAX_DT): continue
        sport = classifica_sport(f"{title} {cat}".strip(), f"{title} {cat} {lead}".strip(), True, paese="Svizzera", canale="RSI Play")
        if sport:
            comp, ev_clean = arricchisci_epg(title, cat, lead, cat, sport, "Svizzera", dt=dt)
            risultati.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Svizzera", "canale": "RSI Play", "link": "https://www.rsi.ch/play/tv/sport", "_live": True})
    print(f"✅ RSI Play: {len(risultati)} eventi")
    return risultati


def scarica_khabar_kz():
    risultati = []
    print("🇰🇿 Controllo TV Khabar...")
    khabar_ok = False
    try:
        r = requests.get(f"https://galam.server-api.lfstrm.tv/channels/559d1f1278d72701950089d8/programs?period={int(MIN_DT.timestamp())}:{int(MAX_DT.timestamp())}", headers=HEADERS, timeout=20)
        if r.ok:
            for pr in r.json().get("programs", []):
                tit, desc, st_ts = (pr.get("title") or "").strip(), (pr.get("description") or "").strip(), pr.get("startTime")
                if not tit or not st_ts: continue
                khabar_ok = True
                dt_it = datetime.fromtimestamp(int(st_ts), tz=timezone.utc).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    sport = classifica_sport(tit, f"{tit} {desc}", False, paese="Kazakistan", canale="TV Khabar")
                    if sport:
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Kazakistan", dt=dt_it)
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "_live": bool(re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower()))})
    except Exception:
        pass
    if not khabar_ok:
        try:
            r = requests.get("https://khabar.kz/ru/teleprogramma", headers=HEADERS, timeout=20)
            if r.ok:
                today_kz, prev_hh, rollover = NOW.astimezone(ALMATY_TZ).date(), None, 0
                for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                    mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", re.sub(r"\s+", " ", raw).strip())
                    if not mt: continue
                    hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                    if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                    prev_hh = hh
                    sport = classifica_sport(tit, tit, False, paese="Kazakistan", canale="TV Khabar")
                    if sport:
                        d_real = today_kz + timedelta(days=rollover)
                        dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=ALMATY_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Kazakistan", dt=dt_it)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "_live": False})
        except Exception:
            pass
    print(f"✅ TV Khabar: {len(risultati)} eventi")
    return risultati


def _scarica_epg_pw_channel(channel_id, nome_canale, paese, link, sport_only=False):
    ris = []
    try:
        r = requests.get(f"https://epg.pw/api/epg.xml?channel_id={channel_id}&timezone=None", headers={"User-Agent": "Mozilla/5.0"}, timeout=35)
        if not r.ok or "<programme" not in r.text: return ris
        for elem in ET.fromstring(r.content).findall(".//programme"):
            s = (elem.attrib.get("start") or "").strip()
            if s and " " not in s: s = s[:14] + " +0000"
            try: dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
            except Exception: dt = None
            if not dt or not (MIN_DT <= dt <= MAX_DT): continue
            title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
            cats = " ".join((c.text or "") for c in elem.findall("category"))
            if re.search(NON_SPORT_CATS_REGEX, cats.lower()): continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:250]}".lower()))
            sport = classifica_sport(f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip(), sport_only, paese=paese, cats_text=cats, canale=nome_canale)
            if sport and title:
                comp, ev_clean = arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=dt)
                ris.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": nome_canale, "link": link, "_live": has_live})
    except Exception:
        pass
    return ris


def scarica_azerbaijan_e_armenia():
    risultati = []
    print("🇦🇿🇦🇲 Controllo CBC Sport, İctimai TV e Fast Sports Armenia...")
    risultati.extend(_scarica_epg_pw_channel(571303, "İctimai TV", "Azerbaigian", "https://itv.az/live", False) or _scarica_epg_pw_channel(6422, "İctimai TV", "Azerbaigian", "https://itv.az/live", False))
    risultati.extend(_scarica_epg_pw_channel(436515, "Fast Sports", "Armenia", "https://fasttv.am/", True))

    mesi_az = {"yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6, "iyul": 7, "avqust": 8, "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12}
    try:
        r = http_get("https://cbcsport.az/teleproqram/", timeout=25)
        if r.status_code == 200:
            cur_date, prev_hh, rollover = NOW.astimezone(BAKU_TZ).date(), None, 0
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                if not ln: continue
                md = re.search(r"\b(\d{1,2})\s+(yanvar|fevral|mart|aprel|may|iyun|iyul|avqust|sentyabr|oktyabr|noyabr|dekabr)\b", ln.lower())
                if md and len(ln) < 40:
                    m_num = mesi_az[md.group(2)]
                    try: cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date(); prev_hh, rollover = None, 0
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if not mt: continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                prev_hh = hh
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                sport = classifica_sport(tit, tit, True, paese="Azerbaigian", canale="CBC Sport")
                if sport:
                    d_real = cur_date + timedelta(days=rollover)
                    dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=BAKU_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Azerbaigian", dt=dt_it)
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Azerbaigian", "canale": "CBC Sport", "link": "https://cbcsport.az/canli/", "_live": has_live})
    except Exception:
        pass
    print(f"✅ Azerbaigian & Armenia: {len(risultati)} eventi")
    return risultati


def scarica_tdm_macau():
    risultati = []
    print("🇲🇴 Controllo TDM Macau & TDM Sport...")
    now_macau = NOW.astimezone(MACAU_TZ)
    canali_tdm = [(1, "https://www.tdm.com.mo/zh-hant/live", False), (2, "https://www.tdm.com.mo/pt/live", False), (3, "https://www.tdm.com.mo/zh-hant/live", True), (4, "https://www.tdm.com.mo/zh-hant/live", True), (5, "https://www.tdm.com.mo/zh-hant/live", True)]
    for day_off in (0, 1):
        target_d = (now_macau + timedelta(days=day_off)).date()
        for cid, link, def_sport_only in canali_tdm:
            try:
                r = requests.get(f"https://www.tdm.com.mo/api/v1.0/program-list/{target_d.strftime('%Y-%m-%d')}?channelId={cid}&type=0", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=15)
                if not r.ok: continue
                payload = r.json()
                items = payload if isinstance(payload, list) else []
                if isinstance(payload, dict):
                    for key in ("data", "list", "programList", "programs", "result"):
                        if isinstance(payload.get(key), list): items = payload[key]; break
                        if isinstance(payload.get(key), dict):
                            for subk in ("list", "programs", "programList"):
                                if isinstance(payload[key].get(subk), list): items = payload[key][subk]; break
                prev_hh, rollover = None, 0
                for it in items:
                    if not isinstance(it, dict): continue
                    tit = (it.get("title") or it.get("programName") or it.get("name") or it.get("program") or "").strip()
                    t_raw = (it.get("startTime") or it.get("start_time") or it.get("time") or it.get("playTime") or "").strip()
                    mt = re.search(r"(\d{1,2}):(\d{2})", t_raw)
                    if not tit or not mt: continue
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                    prev_hh = hh
                    ch_raw = (it.get("channelName") or it.get("channel") or "").lower()
                    cname = "TDM Sport" if ("sport" in ch_raw or "desporto" in ch_raw or "體育" in ch_raw or def_sport_only) else "TDM Macau"
                    sport = classifica_sport(tit, tit, cname == "TDM Sport", paese="Macao", canale=cname)
                    if sport:
                        d_real = target_d + timedelta(days=rollover)
                        dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=MACAU_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Macao", dt=dt_it)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Macao", "canale": cname, "link": link, "_live": bool(re.search(LIVE_WORDS_REGEX, tit.lower()))})
            except Exception:
                pass
    print(f"✅ TDM Macau: {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    risultati = []
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Desporto Play...")
    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=20)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                md = re.search(r"(\d{1,2})\s+(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,8}(\d{1,2})[h:](\d{2})", ln.lower())
                if not md: continue
                m_num = mesi_pt[md.group(2)]
                yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                tit = re.sub(r"^.*?(\d{1,2})[h:](\d{2})\s*", "", ln).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                comp_hint = lines[i + 2] if (i + 2 < len(lines) and len(lines[i + 2]) < 50) else ""
                sport = classifica_sport(f"{tit} {comp_hint}".strip(), f"{tit} {comp_hint}".strip(), True, paese="Portogallo", canale=f"RTP Desporto {idx}")
                if not sport: continue
                try: dt_it = datetime(yr, m_num, int(md.group(1)), int(md.group(3)), int(md.group(4)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, comp_hint, "", "", sport, "Portogallo", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Portogallo", "canale": f"RTP Desporto {idx}", "link": url, "_live": True})
        except Exception:
            pass
    print(f"✅ RTP Desporto Play: {len(risultati)} eventi")
    return risultati


def scarica_fandango_usa(real_fixtures):
    risultati = []
    print("🇺🇸 Controllo Fandango USA (Bundesliga)...")
    try:
        r_bl = http_get("https://www.bundesliga.com/en/bundesliga/matchday", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=25)
        if r_bl.status_code != 200: return risultati
        page_text = BeautifulSoup(r_bl.text, "html.parser").get_text(" ")
        chunks = [page_text[max(0, m.start() - 220):min(len(page_text), m.end() + 220)].lower() for m in re.finditer(r"fandango", page_text, re.I)]
        if not chunks: return risultati

        def short_key(name):
            s = re.sub(r"\b(?:fc|sv|sc|vfb|vfl|tsg|fsv|rb|borussia|bayer|eintracht|1\.?)\b", "", (name or "").lower())
            s = s.replace("münchen", "munich").replace("köln", "cologne").replace("mönchengladbach", "gladbach").replace("st. pauli", "pauli").replace("monaco", "munich").replace("colonia", "cologne").replace("friburgo", "freiburg").replace("magonza", "mainz").replace("stoccarda", "stuttgart").replace("lipsia", "leipzig").replace("francoforte", "frankfurt")
            tokens = re.findall(r"[a-z]{3,}", s)
            return tokens[0] if tokens else ""

        for fx in real_fixtures:
            if fx["comp"] != "Bundesliga" or not (MIN_DT <= fx["dt"] <= MAX_DT): continue
            if any(short_key(fx["t1"]) in ch and short_key(fx["t2"]) in ch for ch in chunks):
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": "Bundesliga", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "USA", "canale": "Fandango (USA)", "link": "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "_live": True})
    except Exception:
        pass
    print(f"✅ Fandango USA: {len(risultati)} eventi")
    return risultati


def _parse_yt_start_time(txt):
    low = (txt or "").lower()
    m_full = re.search(r"([a-z]{3}\s+\d{1,2},\s+202\d,?\s+\d{1,2}:\d{2}\s*(?:am|pm))", low)
    if m_full:
        for fmt in ("%b %d %Y %I:%M %p", "%B %d %Y %I:%M %p"):
            try: return datetime.strptime(m_full.group(1).replace(",", ""), fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception: pass
    m_num = re.search(r"(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}\s*(?:am|pm))", low)
    if m_num:
        for fmt in ("%m/%d/%y %I:%M %p", "%m/%d/%Y %I:%M %p"):
            try: return datetime.strptime(f"{m_num.group(1)} {m_num.group(2)}", fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception: pass
    m_rel = re.search(r"in\s+(\d+)\s+(minute|minutes|hour|hours|day|days)", low)
    if m_rel:
        val, unit = int(m_rel.group(1)), m_rel.group(2)
        return (datetime.now(timezone.utc) + (timedelta(minutes=val) if "min" in unit else (timedelta(hours=val) if "hour" in unit else timedelta(days=val)))).astimezone(ROME_TZ)
    return None


def scarica_youtube_streams():
    risultati = []
    yt_channels = [
        ("LVF - Serie A (YouTube)", "Italia YouTube", "legavolleyfemminile", "https://www.youtube.com/@legavolleyfemminile", True, "Pallavolo"),
        ("LiveModeTV (YouTube)", "Portogallo YouTube", "LiveModeTV_PT", "https://www.youtube.com/@LiveModeTV_PT", True, ""),
        ("RTP Desporto (YouTube)", "Portogallo YouTube", "RTPDesporto", "https://www.youtube.com/@RTPDesporto", True, ""),
        ("CayoTV (YouTube)", "Spagna YouTube", "CayoTV", "https://www.youtube.com/@CayoTV", True, ""),
        ("Bundesliga (YouTube)", "Germania YouTube", "bundesliga", "https://www.youtube.com/@bundesliga", True, "Calcio"),
        ("Telemundo Deportes Ahora", "USA", "deportes", "https://www.youtube.com/@deportes", True, ""),
        ("Itatiaia Esporte (YouTube)", "Brasile YouTube", "itatiaiaesporte", "https://www.youtube.com/@itatiaiaesporte", True, ""),
    ]
    print("▶️ Controllo dirette/programmate sui canali YouTube...")
    for ch_name, paese, handle, ch_url, sport_only, default_sport in yt_channels:
        try:
            r = requests.get(f"https://www.youtube.com/@{handle}/streams", headers=YT_HEADERS, timeout=25)
            if not r.ok: continue
            yt_data = None
            for sc in BeautifulSoup(r.text, "html.parser").find_all("script"):
                st = sc.string or sc.get_text() or ""
                idx = st.find("var ytInitialData =")
                if idx != -1:
                    brace = st.find("{", idx)
                    if brace != -1: yt_data, _ = json.JSONDecoder().raw_decode(st, brace); break
            if not yt_data: continue

            renderers = []
            def find_videos(obj):
                if isinstance(obj, dict):
                    if "videoRenderer" in obj: renderers.append(obj["videoRenderer"])
                    else:
                        for v in obj.values(): find_videos(v)
                elif isinstance(obj, list):
                    for v in obj: find_videos(v)
            find_videos(yt_data)

            for vr in renderers[:25]:
                vid = vr.get("videoId") or ""
                title = "".join(x.get("text", "") for x in ((vr.get("title") or {}).get("runs") or [])).strip()
                if not title: continue
                is_live = any("live" in (((b.get("metadataBadgeRenderer") or {}).get("label") or "").lower()) for b in vr.get("badges", []))
                is_up = bool(vr.get("upcomingEventData"))
                for ov in vr.get("thumbnailOverlays", []):
                    st_style = ((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper()
                    if st_style == "LIVE": is_live = True
                    elif st_style == "UPCOMING": is_up = True
                if not (is_live or is_up): continue

                dt_it = None
                start_ts = (vr.get("upcomingEventData") or {}).get("startTime")
                if start_ts:
                    try: dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ)
                    except Exception: dt_it = None
                if not dt_it:
                    dt_it = _parse_yt_start_time((((vr.get("title") or {}).get("accessibility") or {}).get("accessibilityData") or {}).get("label", "")) or (NOW if is_live else None)
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT): continue
                if handle == "itatiaiaesporte" and (not re.search(r"(\bx\b|vs\.?|\s-\s)", title.lower()) or not re.search(r"com\s+imagens", title.lower())): continue
                if handle == "legavolleyfemminile" and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+)", title.lower())): continue
                if handle == "deportes" and "24/7" in title.lower(): continue

                sport_txt = f"{default_sport} {title}".strip()
                sport = classifica_sport(sport_txt, sport_txt, sport_only, paese=paese, canale=ch_name)
                if sport:
                    comp, ev_clean = arricchisci_epg(title, "", "", "", sport, paese, dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "_live": True})
        except Exception:
            pass
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


def risolvi_canali_br(testo):
    t = (testo or "").lower()
    t_clean = re.sub(r"[^,/|]*\b(?:metr[óo]poles|fpef)\b[^,/|]*", "", t) if re.search(CANALI_BR_ESCLUSI_REGEX, t) else t
    trovati, visti = [], set()
    for nome, link, pats in CANALI_BR_INFO:
        if any(re.search(p, t_clean) for p in pats) and nome not in visti:
            visti.add(nome); trovati.append((nome, link))
    if not trovati:
        for m in re.finditer(r"youtube\s*\(([^)]+)\)", testo or "", re.I):
            ex = m.group(1).strip()
            if ex and not re.search(CANALI_BR_ESCLUSI_REGEX, ex.lower()) and f"{ex} (YouTube)" not in visti:
                visti.add(f"{ex} (YouTube)"); trovati.append((f"{ex} (YouTube)", f"https://www.youtube.com/results?search_query={quote_plus(ex)}"))
    return trovati


def scarica_futebol_tv_br():
    risultati, base = [], "https://futebol.tv.br"
    print("🇧🇷 Controllo futebol.tv.br/canais...")
    try: resp = http_get(f"{base}/canais", timeout=30)
    except Exception: return risultati
    if resp.status_code != 200: return risultati
    pagine = {}
    for a in BeautifulSoup(resp.text, "html.parser").find_all("a", href=True):
        mc = risolvi_canali_br(re.sub(r"\d+\s*pr[óo]ximos?\s*jogos.*", "", a.get_text(" ", strip=True), flags=re.I).strip())
        if mc:
            u = urljoin(base, a["href"])
            if u not in pagine: pagine[u] = mc[0]
    for url_p, (nc, lyt) in pagine.items():
        try: r = http_get(url_p, timeout=25)
        except Exception: continue
        if r.status_code != 200: continue
        testo = BeautifulSoup(r.text, "html.parser").get_text("\n").split("Próximos jogos", 1)[-1].split("Histórico recente", 1)[0]
        cd = ct = None
        for rl in testo.splitlines():
            line = re.sub(r"\s+", " ", rl).strip()
            if not line: continue
            md = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", line)
            if md: cd = md.group(1); continue
            mt = re.search(r"\b(\d{2}:\d{2})\b", line)
            if mt and len(line) < 25: ct = mt.group(1); continue
            if cd and ct and " x " in line and "Ver jogo" not in line and "Logo " not in line:
                parti = [p.strip() for p in line.split("·") if p.strip()]
                ev, comp = parti[0], re.sub(r"Logo\s+.*", "", parti[1] if len(parti) > 1 else "Calcio").strip() or "Calcio"
                if classifica_sport(f"futebol {comp} {ev}", f"futebol {comp} {ev}", True, paese="Brasile YouTube", canale=nc) == "Calcio":
                    try:
                        dt_it = datetime.strptime(f"{cd} {ct}", "%d/%m/%Y %H:%M").replace(tzinfo=BR_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": traduci_cirillico_it(comp), "evento": traduci_evento_it(ev), "paese": "Brasile YouTube", "canale": nc, "link": lyt, "_live": True})
                    except Exception: pass
                ct = None
    print(f"✅ futebol.tv.br: {len(risultati)} eventi")
    return risultati


def risolvi_data_post_br(pub_dt, title_text):
    m = re.search(r"\((\d{1,2})(?:/\d{1,2})?\)", title_text or "") or re.search(r"\b(\d{1,2})\s+de\s+[a-zç]+", (title_text or "").lower())
    if m:
        g = int(m.group(1))
        for d in (0, 1, -1):
            c = pub_dt + timedelta(days=d)
            if c.day == g: return c
    return pub_dt


def normalizza_sez_br(sez):
    s = (sez or "").lower()
    if "alem" in s: return "Bundesliga"
    if "espanh" in s or "laliga" in s: return "LaLiga"
    if "italian" in s: return "Serie A"
    if "franc" in s: return "Ligue 1"
    if "ingl" in s: return "Premier League"
    if "portug" in s: return "Liga Portugal"
    if "holand" in s: return "Eredivisie"
    return sez


def estrai_br_html(html_txt, base_dt):
    ris, sez = [], ""
    for rl in BeautifulSoup(html_txt, "html.parser").get_text("\n").splitlines():
        line = re.sub(r"\s+", " ", rl).strip()
        if not line: continue
        if len(line) < 55 and not re.match(r"^\d{1,2}h", line):
            if any(k in line.lower() for k in ["futebol", "campeonato", "eliminat", "copa ", "taça", "liga ", "vôlei", "volei", "basquete", "nba", "nbb", "tênis", "automobilismo", "fórmula 1", "motogp", "nfl", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1"]):
                sez = normalizza_sez_br(line)
            continue
        m = re.match(r"^(\d{1,2})h(\d{2})?\s*[–—\-]\s*(.+?)\s+[–—\-]\s+(.+)$", line)
        if not m: continue
        cf = risolvi_canali_br(m.group(4))
        if not cf: continue
        corpo = m.group(3).strip()
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if ":" in corpo else (sez or "Sport Brasile", corpo))
        mp = re.search(r"\(([^)]+)\)\s*$", ev)
        if mp and "youtube" not in mp.group(1).lower():
            if not comp or comp in ("Sport Brasile", "Bundesliga", "LaLiga", "Serie A", "Ligue 1", "Premier League"): comp = mp.group(1).strip()
            ev = re.sub(r"\s*\([^)]+\)\s*$", "", ev).strip()
        sport = classifica_sport(f"{sez} {comp} {ev}", f"{sez} {comp} {ev}", True, paese="Brasile YouTube", canale=cf[0][0])
        if not sport: continue
        try: dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(m.group(1)), int(m.group(2) or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        except Exception: continue
        if MIN_DT <= dt_it <= MAX_DT:
            nome = " / ".join(c[0].replace(" (YouTube)", "") for c in cf) + " (YouTube)"
            ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": traduci_evento_it(ev), "paese": "Brasile YouTube", "canale": nome, "link": cf[0][1], "_live": True})
    return ris


def scarica_auvaromaia_br():
    ris = []
    try:
        r = http_get("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", timeout=25)
        if r.status_code == 200:
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]), tit)))
    except Exception:
        try:
            r = http_get("https://auvaromaia.com/feed/", timeout=25)
            root = ET.fromstring(r.text)
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in root.findall("./channel/item"):
                tit = it.findtext("title") or ""
                if "agenda esportiva" in tit.lower():
                    try: pdt = parsedate_to_datetime(it.findtext("pubDate") or "").replace(tzinfo=None)
                    except Exception: pdt = NOW
                    ris.extend(estrai_br_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", risolvi_data_post_br(pdt, tit)))
        except Exception:
            pass
    print(f"✅ AuvaroMaia: {len(ris)} eventi")
    return ris


def scarica_gfesporte_br():
    ris = []
    try:
        r = http_get("https://www.gfesporte.com.br/", timeout=25)
        links, visti = [], set()
        for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
            href, txt = urljoin("https://www.gfesporte.com.br/", a["href"]), a.get_text(" ", strip=True)
            if ("programacao-esportiva" in href.lower() or "agenda esportiva" in txt.lower() or "programação esportiva" in txt.lower()) and href not in visti:
                visti.add(href); links.append((href, txt))
        for u, txt in links[:5]:
            rp = http_get(u, timeout=25)
            h1 = BeautifulSoup(rp.text, "html.parser").find("h1")
            ris.extend(estrai_br_html(rp.text, risolvi_data_post_br(NOW.astimezone(BR_TZ), h1.get_text(" ", strip=True) if h1 else txt)))
    except Exception:
        pass
    print(f"✅ GFEsporte: {len(ris)} eventi")
    return ris


def carica_manuali():
    if not os.path.exists("eventi_manuali.json"):
        return []
    try:
        with open("eventi_manuali.json", "r", encoding="utf-8") as f:
            eventi = [ev for ev in json.load(f) if ev.get("data", "") >= NOW.strftime("%Y-%m-%d") and not (ev.get("sport") == "Programmi & Magazine" and ev.get("paese") != "DAZN Free Italia")]
            print(f"✍️ Eventi manuali caricati: {len(eventi)}")
            return eventi
    except Exception as e:
        print(f"⚠️ Errore lettura eventi_manuali.json: {e}")
        return []


def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali):
    manual_ids = {id(m) for m in manuali}
    by_pair, by_comp = {}, {}
    for fx in real_fixtures:
        for pk in fx["keys_list"]:
            by_pair.setdefault(pk, []).append(fx)
        if fx["comp"]:
            by_comp.setdefault((fx["sport"], fx["comp"]), []).append(fx)

    def ev_dt(ev):
        return datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)

    MATCH_SPORTS = {"Calcio", "Basket & NBA", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball"}
    TENNIS_TOURN_RE = r"\b(?:australian\s+open|roland\s+garros|wimbledon|us\s+open|atp\s+finals|wta\s+finals|coppa\s+davis|davis\s+cup|billie\s+jean\s+king|united\s+cup|next\s+gen|masters\s*1000|atp\s*(?:1000|500|250)|wta\s*(?:1000|500|250)|internazionali|challenger\s+[a-z])\b"
    OUTSIDE_EU_FOOTBALL_RE = r"\b(?:brasileir|libertadores|sudamericana|argentin|boca|river|racing|flamengo|palmeiras|botafogo|corinthians|sao paulo|australia|a-league|asia|giappone|corea|saudi|concacaf)\b"

    fase1 = []
    for ev in tutti:
        if id(ev) in manual_ids:
            fase1.append(ev); continue
        dt = ev_dt(ev)
        sport, comp, titolo = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
        paese, canale = ev.get("paese", ""), ev.get("canale", "")

        if comp in ("Europa League", "Conference League") and dt.weekday() not in (2, 3):
            continue

        pair = extract_team_pair_py(titolo)
        if not pair:
            pair, rescued_ev = match_pair_senza_trattino(titolo, by_pair)
            if pair and rescued_ev:
                ev["evento"] = rescued_ev

        # Se era finito in "Altri Sport" ma matcha una partita reale nei calendari (es. Feyenoord - Ajax) -> correggi sport e competizione
        if sport == "Altri Sport" and pair and pair in by_pair:
            fx0 = by_pair[pair][0]
            if fx0["sport"]:
                sport = ev["sport"] = fx0["sport"]
            if fx0["comp"]:
                comp = ev["competizione"] = fx0["comp"]

        if not pair and (sport, comp) in by_comp:
            cand_fx = [fx for fx in by_comp[(sport, comp)] if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            if not cand_fx:
                continue
            if len(cand_fx) == 1:
                ev["evento"] = f"{cand_fx[0]['t1']} - {cand_fx[0]['t2']}"
                pair = cand_fx[0]["keys_list"][0]

        # Validazione orario reale (ESPN / OpenLigaDB / SportEventz / Live-FootballOnTV / WheresTheMatch)
        if pair and pair in by_pair:
            fx_list = [fx for fx in by_pair[pair] if not fx["sport"] or fx["sport"] == sport]
            if fx_list and not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in fx_list):
                continue
            if fx_list and fx_list[0]["comp"]:
                ev["competizione"] = fx_list[0]["comp"]
        elif (sport, comp) in by_comp and len(by_comp[(sport, comp)]) >= 3:
            if not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 for fx in by_comp[(sport, comp)]):
                continue

        # Regola 23:00 - 11:30: i campionati di calcio europei NON giocano a quell'ora (salvo conferma esatta in REAL_FIXTURES)
        if sport == "Calcio" and (dt.hour >= 23 or dt.hour < 11 or (dt.hour == 11 and dt.minute < 30)):
            has_real_now = pair and pair in by_pair and any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in by_pair[pair])
            if not has_real_now and not re.search(OUTSIDE_EU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {paese}".lower()):
                continue

        # Regola anti-programmi / anti-titoli vuoti:
        # 1) Sport a match: se non ci sono due squadre/sfidanti (tranne RedZone o nazionali/manifestazioni esplicitamente nominate), e' un programma
        if sport in MATCH_SPORTS and not pair:
            if not re.search(r"\b(?:redzone|coppa\s+davis|billie\s+jean\s+king|sei\s+nazioni)\b", f"{comp} {ev.get('evento', '')}".lower()):
                continue
        # 2) Tennis: richiede due sfidanti oppure un torneo nominato (no "Tenis ATP" generico!)
        if sport == "Tennis" and not pair and not re.search(TENNIS_TOURN_RE, f"{comp} {ev.get('evento', '')}".lower()):
            continue
        # 3) Sport individuali/invernali (Nuoto, Pattinaggio, Atletica, Ciclismo, Sci, Biathlon, Altri Sport): serve sia evento/competizione sia luogo o gara specifica (no "Mondiali di Nuoto 25m" o "Pattinaggio di figura" senza dove/cosa)
        if sport in ("Nuoto", "Pattinaggio", "Atletica", "Ciclismo", "Biathlon & Fondo", "Golf", "Snooker & Darts", "Altri Sport"):
            ev_full_low = f"{comp} {ev.get('evento', '')}".lower()
            has_place_or_detail = bool(re.search(r"(?:\b(?:a|di|in|da)\s+[a-z]{3,}|[•-]|\b(?:marathon|maratona|meeting|grand\s+prix|gran\s+premio|tappa|pechino|beijing|cina|italia|torino|milano|roma|firenze|osaka|tokyo|helsinki|anversa|berlino|parigi|londra|zurigo|ginevra|oberhof|ruhpolding|antholz|anterselva|lenzerheide|holmenkollen|trondheim|planica|innsbruck|bischofshofen|garmisch|oberstdorf|cortina|val\s+di\s+fiemme|dobbiaco|davos|ruka|lillehammer)\b)", ev_full_low))
            if not has_place_or_detail or re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|nuoto|ciclismo|pattinaggio(?:\s+di\s+figura)?|golf|sport)$", (ev.get("evento") or "").strip(), re.I):
                continue

        ev["evento"] = traduci_evento_it(ev.get("evento", ""))
        fase1.append(ev)

    match_times = {}
    for ev in fase1:
        pair = extract_team_pair_py(ev.get("evento", ""))
        if not pair: continue
        k = (ev.get("sport", ""), pair)
        match_times.setdefault(k, []).append((ev_dt(ev), bool(ev.get("_live")) or (id(ev) in manual_ids)))

    anchors = {k: (min([dt for dt, lv in times if lv]) if any(lv for _, lv in times) else min(dt for dt, _ in times)) for k, times in match_times.items()}

    puliti = []
    for ev in fase1:
        if id(ev) not in manual_ids:
            pair = extract_team_pair_py(ev.get("evento", ""))
            if pair and (ev.get("sport", ""), pair) in anchors:
                anc = anchors[(ev.get("sport", ""), pair)]
                if (ev_dt(ev) - anc).total_seconds() / 60 > 60:
                    continue
        ev.pop("_live", None)
        puliti.append(ev)

    print(f"🛡️ Anti-repliche: tenuti {len(puliti)} eventi su {len(tutti)}")
    return puliti


def deduplica(eventi, manuali=None):
    manual_slots = {(m.get("data", ""), m.get("sport", ""), m.get("canale", "")) for m in (manuali or [])}
    visti, puliti = set(), []
    for ev in eventi:
        if ev not in (manuali or []) and (ev.get("data", ""), ev.get("sport", ""), ev.get("canale", "")) in manual_slots:
            continue
        tb = re.sub(r"\b(fc|sc|ec|cr|ca|sv|vfb)\b", "", ev.get("evento", "").split(":", 1)[-1].lower())
        k = (ev.get("data", ""), ev.get("ora", ""), ev.get("paese", ""), re.sub(r"[^\w]", "", (ev.get("canale") or "").lower(), flags=re.UNICODE), re.sub(r"[^\w]", "", tb, flags=re.UNICODE)[:28])
        if k not in visti:
            visti.add(k)
            puliti.append(ev)
    puliti.sort(key=lambda x: (x.get("data", ""), x.get("ora", ""), x.get("paese", ""), x.get("canale", "")))
    return puliti


def main():
    manuali = carica_manuali()
    real_fixtures = scarica_calendari_reali()
    it_events, tv8_differite, tv8_dirette, _, it_dates = scarica_guide_italiane()
    epg_eventi = scarica_epg_paesi(tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, it_events=it_events, it_dates=it_dates)

    it_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events}
    epg_filtrati = []
    for ev in epg_eventi:
        if ev.get("paese") == "Italia":
            m_ev = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
            if any(d == ev["data"] and c == ev["canale"] and abs(m_ev - m_it) <= 30 for d, c, m_it in it_slots):
                continue
        epg_filtrati.append(ev)

    tutti = (
        epg_filtrati + it_events + scarica_raiplay_sport() + scarica_livesportsontv_usa()
        + scarica_digisport_ro_online() + scarica_rsi_play()
        + scarica_khabar_kz() + scarica_azerbaijan_e_armenia() + scarica_tdm_macau()
        + scarica_rtp_play() + scarica_fandango_usa(real_fixtures) + scarica_youtube_streams()
        + scarica_futebol_tv_br() + scarica_auvaromaia_br() + scarica_gfesporte_br() + manuali
    )
    tutti_live = filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali)
    finali = deduplica(tutti_live, manuali)
    if finali:
        with open("eventi.json", "w", encoding="utf-8") as f:
            json.dump(finali, f, ensure_ascii=False, indent=2)
        with open("meta.json", "w", encoding="utf-8") as f:
            json.dump({"ultimo_aggiornamento": NOW.strftime("%d/%m/%Y alle %H:%M"), "totale_eventi": len(finali)}, f, ensure_ascii=False, indent=2)
        print(f"🎉 Salvati {len(finali)} eventi totali in eventi.json!")


if __name__ == "__main__":
    main()
