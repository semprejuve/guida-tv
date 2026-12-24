import json
import os
import re
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import requests

from canali_tv import *  # noqa: F401,F403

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


def http_get(url, headers=None, timeout=20, impersonate=True, verify=True, retry_on_403=True):
    cffi_sess = _get_cffi_session() if (impersonate and verify) else None
    if cffi_sess is not None:
        try:
            cffi_hdrs = {k: v for k, v in (headers or {}).items() if k.lower() != "user-agent"}
            if "accept-language" not in {k.lower() for k in cffi_hdrs}:
                cffi_hdrs["Accept-Language"] = HEADERS["Accept-Language"]
            r = cffi_sess.get(url, headers=cffi_hdrs, timeout=timeout)
            if r.status_code == 429 or not retry_on_403 or r.status_code not in (403, 500, 502, 503, 504):
                return r
        except Exception as e:
            if "timed out" in str(e).lower() or "timeout" in str(e).lower():
                raise
    req_sess = _get_req_session()
    return req_sess.get(url, headers=headers or HEADERS, timeout=min(timeout, 12), verify=verify)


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


MASL_EXCL_REGEX = r"\b(?:masl\+?|major\s+arena\s+soccer|arena\s+soccer|empire\s+strykers|san\s+diego\s+sockers|milwaukee\s+wave|baltimore\s+blast|chihuahua\s+savage|kansas\s+city\s+comets|st\.?\s*louis\s+ambush|tacoma\s+stars|dallas\s+sidekicks|texas\s+outlaws|utica\s+city|harrisburg\s+heat)\b"

# Esclusione esplicita ABA League (1 e 2) e Superliga austriaca
ABA_EXCL_REGEX = (
    r"\b(?:aba\s*(?:liga|league)(?:\s*[12])?|adriatic\s+league|"
    r"[žz]ivinice|primorje(?:\s*1945)?|zlatibor|cedevita\s+junior|virtus\s+zagreb|"
    r"sutjeska|[šs]iroki|helios\s+dom[žz]ale|dubai\s*[-–—]\s*bosna|bosna\s*[-–—]\s*dubai)\b"
)

BANNED_EVENT_RE = re.compile(
    r"\b(?:hyrox|liga\s+betclic|ta[çc]a\s+das\s+favelas|taca\s+das\s+favelas|super\s+league\s+basketball|maratona|marathon|"
    r"big\s+bang\s+theory|teorema\s+del\s+football|darts\s+features?|darts\s+helden|world\s+record|look\s+ahead\s+to\s+the\s+upcoming|wraparound|hl\s+sail\s+gp|"
    r"winning\s+moments|greatest\s+spells|ben\s+stokes\s+special|jimmy\s+anderson|nba\s+tip\s*[-–—]?\s*off|sky\s+calcio\s+club|la\s+visione\s+di\s+orsato|"
    r"pi[ùu]\s+di\s+una\s+promessa|luigi\s+suigo|nhl[\s-]*sirkus|swimming\s+lessons|tralala|"
    r"superliga\s+graz|graz\s*[-–—]\s*panthers|panthers\s*[-–—]\s*graz|f[üu]rstenfeld|raiffeisen\s+graz|eagles\s+graz|"
    r"aba\s*(?:liga|league)(?:\s*[12])?|adriatic\s+league|[žz]ivinice|primorje(?:\s*1945)?|zlatibor|cedevita\s+junior|virtus\s+zagreb|dubai\s*[-–—]\s*bosna|bosna\s*[-–—]\s*dubai|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|riunione\s+internazionale|ekaterinburg|"
    r"masl\+?|major\s+arena\s+soccer|arena\s+soccer|empire\s+strykers|san\s+diego\s+sockers|milwaukee\s+wave|baltimore\s+blast|chihuahua\s+savage|kansas\s+city\s+comets|st\.?\s*louis\s+ambush|tacoma\s+stars|dallas\s+sidekicks|texas\s+outlaws|utica\s+city|harrisburg\s+heat|"
    r"chevalier\s+au\s+prince|prince[-\s]+chevalier|migali|l'épée\s+ou\s+la\s+plume|"
    r"bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers|manchester\s+basketball|"
    r"daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar|balingen|erlangen|ostrowia|"
    r"cricket\s+reload|tnt\s+sports\s+reload|the\s+ultimate\s+fighter|wbbl\s*hlts|radiocronaca|pre\s*-\s*game|football\s*-\s*b[üu]hne|"
    r"im\s+west|hinnehmen|gelingt\s+zuhause|wiedergutmachung|remis\s*[-–—]|vorbericht\w*|nachbericht\w*|kader|alle\s+infos|so\s+l[äa]uft|"
    r"agenda\s+setters|unfiltered:|multichampions|rob\s*&\s*romesh|zin\s+in\s+zappelin|kinderen\s+avontuur|entertainment\s+factual|"
    r"evropi\s*-\s*uefa\s+ligi|estudio\s+estadio|tablero\s+deportivo|gala\s+de\s+la\s+uni[óo]n\s+ciclista|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|"
    r"members[\s-]*only|claro\s*sports|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily|football\s+goes\s+retro|"
    r"30\s+years\s+of|date\s+with\s+destiny|higlights|outre\s*-\s*atlantique|ange\s*-\s*yoan|futebol\s+de\s+base|calcio\s+de\s+base|"
    r"sport\s+review|pro\s+football|pro\s+hockey|zoh\s+mil[áa]no|highlighty|zo\s+z[áa]znamu|"
    r"a-?league(?:\s+(?:men|women))?|australian\s+a-?league|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix|macarthur|central\s+coast|western\s+sydney|newcastle\s+jets|"
    r"delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra|wwe|aew|tna\s+wrestling|impact\s+wrestling|smackdown|wrestlemania|monday\s+night\s+raw|"
    r"nbb|novo\s+basquete\s+brasil|bras[ií]lia\s*[-–—]\s*sesi\s*bauru|sesi\s*bauru\s*[-–—]\s*bras[ií]lia|abo\s+qir\s+semad|abu\s+qir\s+semad|"
    r"crouchy\s+(?:and|vs\.?)\s+cole|crouch\s+v\.?\s+cole|ebony\s+rainford[- ]*brent|my\s+icon|"
    r"carsten\s+fu[ßs]{1,2}|taktik\s*[-–—]\s*fans|pub\s*[-–—]\s*feeling|jovens\s+talentos|"
    r"speciale\s+(?:il\s+202\d\s+)?atletica|una\s+stagione\s+da|oltre\s+l['’]oro|la\s+forza\s+dell['’]acqua)\b",
    re.I,
)

PAROLE_DA_ESCLUDERE = [
    "big bang theory", "teorema del football", "darts features", "darts helden",
    "winning moments", "greatest spells", "ben stokes special", "jimmy anderson",
    "nba tip-off", "nba tip - off", "sky calcio club", "la visione di orsato",
    "più di una promessa", "piu di una promessa", "luigi suigo", "nhl-sirkus",
    "swimming lessons", "tralala", "superliga graz", "graz - panthers", "panthers - graz",
    "aba league", "aba liga", "zivinice", "živinice", "dubai - bosna",
    "world record", "look ahead to the upcoming", "wraparound", "hl sail gp",
    "riunione internazionale", "empire strykers", "major arena soccer", "chevalier au prince", "prince-chevalier", "prince chevalier", "migali",
    "crouchy and cole", "crouchy vs cole", "ebony rainford", "carsten fuß", "carsten fuss", "taktik - fans", "taktik-fans", "pub - feeling",
    "speciale il 2026 atletica", "speciale atletica", "jovens talentos", "una stagione da", "oltre l'oro", "la forza dell'acqua",
    "novo basquete brasil", "brasilia - sesi bauru", "brasília - sesi bauru", "abo qir semad", "abu qir semad",
    "program sportiv", "aspettando la serie a", "fussball talk", "fußball talk", "fussball-talk", "sport talk", "canal rugby club", "jour de rugby", "les meilleurs moments",
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal", "meteo", "previsioni", "teleshopping", "quizshow", "reality", "blab",
    "bienvenue chez les", "admiral quiz", "gimnastica de dimineata", "stirile digi sport", "știrile digi sport", "digi gol", "digi show", "digi sport special",
    "fotbal club", "futbol club", "fotbal european", "avancronica", "liga digi sport", "superliga show", "fotbal show", "inside serie a", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the big interview", "the ultimate fighter", "the agenda setters", "agenda setters", "unfiltered:",
    "gündem spor", "gundem spor", "gündem futbol", "gundem futbol", "aktüel futbol", "aktuel futbol", "ilk baskı", "ilk baski", "dünyadan spor",
    "set sayısı", "hedef süper lig", "avrupa'dan futbol", "maç özel", "maç sonu", "rico momento", "nova era", "tragedia heysel", "heysel", "docufilm",
    "welt zu gast", "die tuning profis", "lewis moody", "our future football", "playing for our future", "shriners children", "mini-golf", "minigolf",
    "tnt sports reload", "tnt sports cricket reload", "cricket reload", "taça das favelas", "taca das favelas", "liga betclic", "super league basketball",
    "doc. sport", "doc sport", "sport doc", "alle spiele, alle punkte", "desporto - rtp antena", "rtp antena 1", "najava programa", "sport bez granica",
    "arena specijal", "zviždaljka", "mi živimo za nogomet", "zona zdravog sporta", "kilencnyilasok", "konkurrenz durch", "die konkurrenz",
    "further coverage", "coverage from the", "sierra canyon", "archbishop stepinac", "spire academy", "hoop hall", "comedyserie", "dauerwerbesendung", "storage wars",
    "azərbaycan kinosu", "bədii film", "cizgi serial", "новости", "o meu clube", "transmissão do programa", "titulares - informação", "wbbl hlts",
    "radiocronaca", "pre-game", "pre - game", "football - bühne", "the big break", "tea break", "multichampions", "multiliga",
    "rob & romesh", "zin in zappelin", "ondersteboven", "kinderen avontuur", "entertainment factual", "evropi - uefa ligi",
    "estudio estadio", "tablero deportivo", "liga f moeve", "deportivo abanca", "sportyshow", "sporty football daily", "beat the clock", "sportynews",
    "football goes retro", "members only", "members-only", "claro sports", "30 years of", "date with destiny", "higlights", "outre-atlantique", "outre - atlantique",
    "ange-yoan", "ange - yoan", "futebol de base", "calcio de base", "sport review", "gelingt zuhause", "wiedergutmachung", "hinnehmen",
    "zo záznamu", "zo zaznamu", "highlighty", "pred zápasom", "po zápase", "góly - body", "najlepšie momenty", "v skratke", "štúdio", "zoh miláno",
    "wrestlemania", "smackdown", "monday night raw", "impact wrestling",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|nachbericht\w*|analyse\w*|losowanie|experte|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|"
    r"ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava|punkte|reload|hlts|higlights|highlighty|antevis[ãa]o|informa[çc][ãa]o|magazyn|magaz[íi]n|radiocronaca|wrap|premios|programa|s[úu]hrn|ohlasy)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:films?|movies?|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|dokument|"
    r"feuilleton|t[ée]l[ée]film|dessin\s*anim[ée]?|com[ée]die|aventure|drame|jeunesse|enfants|animation|carton[ei]|bambini|ragazzi|kinder\w*|jeugd\w*|avontuur|factual|entertainment|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|doc\.?\s*sport|sport\s+doc|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|"
    r"comedy|commedia|show(?!\s+jumping)|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|music|musicais|premios|programa|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|magazyn\w*|magaz[íi]n|"
    r"music\s*&\s*radio|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\(\s*l\s*\)|\(\s*[\u0396\u03b6]\s*\)|"
    r"\b(?:diretta|live|rechtstreeks|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|v\s+živo|prenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|na\s+żywo|ζωνταν[άα]|пряко|на\s+живо|во\s+живо|"
    r"пряма\s+трансляція|прямий\s+ефір|наживо|прямой\s+эфир|"
    r"otseülekanne|otse|tiesiogiai|tiesiogin[ėe]\s+transliacija|tiešraid[ēe]|bein\s+útsending|\u05e9\u05d9\u05d3\u05d5\u05e8\s+\u05d7\u05d9|\u05d1\u05e9\u05d9\u05d3\u05d5\u05e8\s+\u05d7\u05d9|"
    r"siaran\s+langsung|langsung|tường\s+thuật\s+trực\s+tiếp|trực\s+tiếp|ถ่ายทอดสด|생중계)\b"
)

REPLAY_REGEX = (
    r"\(\s*[rw]\s*\)|\[\s*[rw]\s*\]|\(\s*[\u0395\u03b5]\s*\)|(?:[-–—:|]\s*vt\b|\(\s*vt\s*\)|\bvt\s*[-–—:])|"
    r"\b(?:zv\.?|hl\.?\s+|features?|helden|world\s+record|look\s+ahead|wraparound|big\s+bang\s+theory|"
    r"replic[ah]e?|in\s+replica|differita|in\s+differita|registrat[ao]|riproposizione|wiederholung(?::\s*w)?|wdh\.?|wh\.?|rerun:\s*w|"
    r"rediffusion|rediff\.?|en\s+reprise|diff[ée]r[ée]|repetici[óo]n|repeti[çc][ãa]o|diferido|replay|re-?run|re-?live|re-?air|re-?broadcast|relive|tape\s+delay|zeitversetzt|aufzeichnung|"
    r"action\s+from|reload|reluare|înregistrat|înregistrare|rezumat\w*|compacto|resumo|resumen|herhaling\w*|samenvatting|tekrar\w*|[öo]zet\w*|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|στιγμι[όο]τυπα|αρχε[ίι]ο|"
    r"repr[íi]za|z[áa]znam\w*|zo\s+z[áa]znamu|sest[řr]ih\w*|zostrih\w*|highlighty|posnetek|ism[ée]tl[ée]s|felv[ée]telr[őo]l|[öo]sszefoglal[óo]|repriza|snimak|pregled\s+kola|rishikim|p[ëe]rs[ëe]ritje|perseritje|p[ëe]rmbledhje|"
    r"powt[óo]rka|skr[óo]t\w*|retransmisja|encore(?:\s+presentation)?|condensed(?:\s+game)?|as\s+aired|recap|on\s+demand|rivivi|إعادة|ملخص|"
    r"classic\s+(?:match|fight|bout|moments|fights)|fight\s+night\s+classic|top\s+rank\s+classic|pbc\s+classic|matchroom\s+classic|greatest\s+fights|greatest\s+spells|winning\s+moments|best\s+fights|best\s+of|flashback|leggende|vault|"
    r"реприза|снимак|повтор\w*|запис\w*|обзор|итоги|t[əe]krar|icmal|partita\s+storica|partite\s+storiche|match\s+storico|classic\s+match|archivio|amarcord|vintage|rewind|throwback|retro|memory\s*-\s*rai|memorial|kordus|siaran\s+ulang\w*)\b"
)

BOXE_EXCL_RE = re.compile(
    r"\b(?:undercard|prelims?|preliminary|co-?main|early\s+card|weigh-?in|ceremonial\s+weigh|cerimonia\s+del\s+peso|"
    r"press\s+conference|conferenza\s+stampa|face\s*off|media\s+day|countdown\s+to|road\s+to|fight\s+camp|"
    r"inside\s+the\s+ring|behind\s+the\s+scenes|greatest\s+fights|best\s+of|classic|highlights|sintesi|"
    r"arena\s+fight|wwe|aew|tna|smackdown|wrestlemania|monday\s+night\s+raw)\b",
    re.I,
)

VOLLEY_INTL_ALLOW_RE = re.compile(
    r"\b(?:champions\s+league|liga\s+dos\s+campe[õo]es|cev|vnl|nations\s+league|mondial\w*|mundial\w*|"
    r"club\s+world|world\s+cup|olimp\w*|europei|europeu|sele[çc][ãa]o|sul-?american[oa]|sudamerican[oa]|"
    r"pre-?ol[íi]mpic\w*|beach\s*volley|beach\s+pro\s+tour|itapema)\b",
    re.I,
)

# Disambigua Basket EU (BCL / FIBA Europe Cup) — ABA League 1/2 esclusa tramite ABA_EXCL_REGEX!
BASKET_EU_CLUBS_FIX_RE = (
    r"(?:\b(?:fiba\s+europe\s+cup|basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|"
    r"gence\s*bc|gəncə|kolossos|rilski\s+sportist|coretec\s+oostende|filou\s+oostende|"
    r"bc\s+oostende|szolnoki|olajb[áa]ny[áa]sz|zastal\s+zielona|zielona\s+g[óo]ra|w[üu]rzburg\s+baskets|"
    r"mzt\s+skopje|dziki\s+warszawa|patrioti\s+levice|sabah\s+bc|rytas\s+vilnius|alba\s+berlin\w*|veolia\s+towers|"
    r"landau\s+lions|landau\b|bc\s+vienna|nitra\s+blue\s+wings|lokomotiv\s+plovdiv|cibona|tsibona|bamberg|baberg|"
    r"peristeri|antwerp\s+giants|adverp\s+tzaiads|cholet\s+basket|nanterre\s+92)\b|"
    r"galatasaray.{0,25}(?:cibona|tsibona)|(?:cibona|tsibona).{0,25}galatasaray|"
    r"landau.{0,25}benfica|benfica.{0,25}landau|"
    r"neft[cç]h?i.{0,25}lokomotiv|lokomotiv.{0,25}neft[cç]h?i)"
)
PALLAMANO_IT_SUPERCOPPA_RE = r"\b(?:cassano\s+magnago|albatro\s+siracusa|jomi\s+salerno|handball\s+erice|erice\s*[-–—]\s*jomi)\b"
HOCKEY_U20_ALLOW_RE = r"\b(?:world\s+juniors?|iihf\s+(?:world\s+junior|u-?20)|(?:ms|mistrovstv[íi]\s+sv[ěe]ta|mondiali|world\s+championship)[^.\n]{0,25}(?:u-?20|do\s*20|junior\w*|under\s*20)|u-?20[^.\n]{0,20}(?:hokej|hockey|ms\b|world))\b"

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b", r"\bta[çc]a\s+das\s+favelas\b", r"\bliga\s+betclic\b", r"\bsuper\s+league\s+basketball\b",
    MASL_EXCL_REGEX, ABA_EXCL_REGEX,
    r"\b(?:a-?league(?:\s+(?:men|women))?|australian\s+a-?league|campeonato\s+australian[oa]|campionato\s+australian[oa]|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix|macarthur|central\s+coast|western\s+sydney|newcastle\s+jets)\b",
    r"\b(?:lusitanos|delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra|rugby\s+portugal|campionato\s+portoghese\s+(?:di\s+)?rugby|cdul|direito|belenenses\s+rugby|cascais\s+rugby|t[ée]cnico\s+rugby|agronomia\s+rugby)\b",
    r"\b(?:bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers|manchester\s+basketball)\b",
    r"\b(?:daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar|balingen|erlangen|ostrowia|budakal[áa]sz|balatonf[üu]red|tatab[áa]nya)\b",
    r"\bufc\s*(?:[1-9]\d?|1\d\d|2\d\d|3[01]\d)\b", r"\b(?:maratona|marathon|half\s*marathon|mezza\s+maratona)\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|archbishop\s*stepinac|spire\s*academy|montverde\s*academy|oak\s*hill\s+academy|hoop\s*hall|eybl|ot7|3x3)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links|new\s+york\s+golf)\b",
    r"\b(?:j-?league|j[123]\s+league|we\s+league|campeonato\s+japon[êe]s|liga\s+japonesa|b\.?\s*league|sanfrecce|vissel\s+kobe|urawa\s+reds|kashima\s+antlers|yokohama\s+f|kawasaki\s+frontale|machida\s+zelvia|gamba\s+osaka|cerezo\s+osaka|nagoya\s+grampus|fc\s+tokyo)\b",
    r"\b(?:afl|aussie\s+rules|australian\s+rules|fremantle\s+dockers|brisbane\s+lions|nrl|rugby\s+league|netball|gaa|gaelic\s+football|hurling|camogie|bandy|floorball|florbal|innebandy|salibandy|sepak\s+takraw|pencak\s+silat)\b",
    r"\b(?:ippica|horse\s*racing|h[íi]pica|pferderennen|galopp|gallop|trotto|lovagl[áa]s|dostihy|hipodrom|at[çc][ıi]l[ıi]q|c[ıi]d[ıi]r|скачки)\b",
    r"\bp[áa]del\b", r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs|șah|sakk|šachy|шахмат\w*|σκάκι)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl|tsurigasaki|s\.one|s\.two)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b|\bsls\s+skate\b|скейтборд",
    r"\bkings?\s*(?:league|cup|world)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football|пляжный\s+футбол)\b",
    r"\b(?:hallenfu[ßs]{1,2}ball|kleinfeld|indoor\s+soccer|soccer\s+six|mini-?fotbal)\b",
    r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato|skaterhockey|rollhockey)\b",
    r"\b(?:concacaf\s+caribbean|caribbean\s+cup|caribbean\s+club|concacaf.*caraib\w*|concacaf\s*w\b|concacaf.*(?:women|femminil|femenil|feminin))\b",
    r"\bcopa\s+(?:europeia|do\s+mundo)\s+feminin[ao]\b|\bwomen'?s?\s+europa\s+cup\b", r"\bnations\s+championship\b",
    r"\bsuperliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei|1x?bet|banco\s+do\s+brasil)\b|\bcopa\s+brasil\s+(?:de\s+)?v[ôo]lei\b",
    r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|t[üu]rkiye\s+kupas[ıi]\s+basketbol|sultanlar\s+ligi|efeler\s+ligi)\b",
    r"\b(?:karate|taekwondo|grappling|muay\s*thai|kickboxing|rws|kok\s*fight|wwe|aew|tna\s+wrestling|impact\s+wrestling|smackdown|wrestlemania|monday\s+night\s+raw)\b",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge|sportkegeln|novo\s+basquete\s+brasil|\bnbb\b)\b",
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
    r"leb\s*oro|primera\s*feb|segunda\s*feb|g[\s-]*league|\bdel2\b|swiss\s*league|sv\.?\s*league|daido\s*life|s[ée]rie\s*[cd]|serie\s*[cd]|(?:brasileir[ãa]o|campeonato\s+brasileiro|ecuatoriano|liga\s+pro)\s*s[ée]rie\s*b|série\s*b|"
    r"seconda\s*divisione|second\s*division|2a\s*divisione|2nd\s*division|divisi[óo]n\s*de\s*plata|brasileir[ãa]o\s*(?:s[ée]rie\s*)?b|paulist[ãa]o\s*a2|paulista\s*a2|futebol\s+de\s+base)\b"
)

AZERBAIJAN_CALCIO_REGEX = r"\b(?:misli\s+premyer|premyer\s+liq\w*|az[əe]rbaycan\s+(?:kuboku|premyer)|azerbaijan\s+(?:premier|cup|league)|campionato\s+azero|liga\s+azera|qaraba[ğg]|qarabag|neft[çc]i|sabah\s*(?:fk|fc|baku)?|zir[əe]\b|q[əe]b[əe]l[əe]|gabala|sumqay[ıi]t|turan\s+tovuz|k[əe]p[əe]z|kapaz|araz[\s-]*nax[çc][ıi]van|[şs]amax[ıi]|shamakhi|s[əe]bail|sabail|karvan|imi[şs]li)\b"
TR_MINOR_CALCIO_REGEX = r"\b(?:1\.?\s*lig|trendyol\s*1\.?\s*lig|2\.?\s*lig|nesine|[çc]orum|erzurumspor|pendikspor|band[ıi]rmaspor|sakaryaspor|kocaelispor|boluspor|amedspor|ankarag[üu]c[üu]|gen[çc]lerbirli[ğg]i|manisa\s*f(?:k|utbol)|ke[çc]i[öo]reng[üu]c[üu]|eski[șs]ehirspor|ümit|ümraniyespor|istanbulspor|ı[ğg]dır|iğdır|igdir|sar[ıi]yer|sariyer|mardin\s*1969|van\s*spor|vanspor|bursaspor|bodrum\s*fk|adanaspor|hatayspor|esenler\s+erokspor|serik\s+belediyespor|sivasspor)\b"
POLAND_CALCIO_REGEX = r"\b(?:ekstraklasa|pko\s+bp|puchar\s+polski|polska\s+liga|poljska\s+liga|betclic\s*[12]\s*liga|pogo[ńn]\s+szczecin|g[óo]rnik\s+zabrze|legia\s+wars\w*|lech\s+pozna[ńn]|rak[óo]w|jagiellonia|widzew|cracovia|piast\s+gliwice|zag[łl][ęe]bie|korona\s+kielce|motor\s+lublin|radomiak|gks\s+katowice|gks\s+tychy|arka\s+gdynia|odra\s+opole|zawisza\s+bydgoszcz|wis[łl]a\s+krak[óo]w|ruch\s+chorz[óo]w|[łl]ks\s+[łl][óo]d[źz]|polonia\s+warszawa|mied[źz]\s+legnica|stal\s+rzesz[óo]w|chrobry\s+g[łl]og[óo]w|znicz\s+pruszk[óo]w|bruk-?bet|termalica|kotwica\s+ko[łl]obrzeg|pogo[ńn]\s+siedlce|warta\s+pozna[ńn])\b"
DANISH_CALCIO_REGEX = r"\b(?:3f\s+superliga|superligaen|nordicbet\s+liga|dbu\s+pokalen|pokalen|viborg|s[øo]nderjyske|randers|silkeborg|vejle|lyngby|aab\s+aalborg|aalborg\s+bk|ob\s+odense|esbjerg|horsens|fc\s+fredericia|hobro|kolding)\b"
CYPRUS_CALCIO_REGEX = r"\b(?:cyta\s+championship|cyprus\s+first|cypriot\s+(?:first|cup|league)|campionato\s+cipriota|apoel(?:\s+nicosia)?|omonia(?:\s+nicosia)?|pafos(?:\s+fc)?|anorthosis|aek\s+larnaca|apollon\s+limassol|ael\s+limassol|aris\s+limassol|nea\s+salamina|enosis\s+neon|ethnikos\s+achnas|karmiotissa|doxa\s+katokopias|omonia\s+aradippou|akritas|olympiakos\s+nicosia|krasava)\b"
SLOVAKIA_CALCIO_REGEX = r"\b(?:nik[eé]\s+liga|slovnaft\s+cup|slovak\s+(?:super\s+liga|cup)|campionato\s+slovacco|[žz]ilina|msk\s+[žz]ilina|podbrezov[áa]|zeleziarne\s+podbrezov[áa]|slovan\s+bratislava|spartak\s+trnava|dunajsk[áa]\s+streda|\bdac\s*1904\b|fc\s+ko[šs]ice|as\s+tren[čc][íi]n|ru[žz]omberok|michalovce|skalica|kom[áa]rno|dukla\s+bansk[áa]\s+bystrica|tatran\s+pre[šs]ov|zlat[ée]\s+moravce)\b"
CZECH_CALCIO_REGEX = r"\b(?:chance\s+liga|fortuna\s+liga|mol\s+cup|1\.?\s*(?:[čc]esk[áa]|ceska)\s+liga|1\.?\s*liga\s+(?:ceca|czech)|campionato\s+ceco|campeonato\s+(?:t)?checo|[čc]esk[áa]\s+liga|slavia\s+prag\w*|slavia\s+praha|sparta\s+prag\w*|sparta\s+praha|viktoria\s+plze[ňn]|ban[íi]k\s+ostrava|slovan\s+liberec|mlad[áa]\s+boleslav|sigma\s+olomouc|fk\s+jablonec|jablonec|bohemians\s*(?:1905|praha)?|hradec\s+kr[áa]lov[ée]|fk\s+teplice|teplice|karvin[áa]|fk\s+pardubice|pardubice|slov[áa]cko|dukla\s+praha|fc\s+zl[íi]n|[čc]esk[ée]\s+bud[ěe]jovice)\b"
HUNGARY_CALCIO_REGEX = r"\b(?:otp\s+bank\s+liga|fizz\s+liga|\bnb\s*(?:i|1)\b|magyar\s+kupa|campionato\s+ungherese|campeonato\s+h[úu]ngaro|nemzeti\s+bajnoks[áa]g|ferencv[áa]ros|gy[őo]ri\s+eto|eto\s+fc|zalaegerszeg|honv[ée]d|mtk\s+budapest|\bmtk\b|debrecen|\bdvsc\b|[úu]jpest|paks|di[óo]sgy[őo]r|feh[ée]rv[áa]r|kisv[áa]rda|ny[íi]regyh[áa]za|kecskem[ée]t|pusk[áa]s\s+akad[ée]mia|kazincbarcika)\b"
CROATIA_CALCIO_REGEX = r"\b(?:supersport\s+hnl|\bhnl\b|prva\s+hnl|hrvatski\s+nogometni\s+kup|campionato\s+croato|campeonato\s+croata|hajduk\s+split|hajduk|rijeka|osijek|dinamo\s+zagreb|dinamo\s+zagabria|slaven\s+belupo|istra\s+1961|lokomotiva\s+zagreb|gorica|vara[žz]din|[šs]ibenik|vukovar\s+1991)\b"
RUSSIA_CALCIO_REGEX = r"\b(?:russian\s+premier|ruska\s+liga|\brpl\b|\bрпл\b|чемпионат\s+россии|кубок\s+россии|zenit|spartak\s+mosc\w*|cska\s+mosc\w*|dinamo\s+mosc\w*|lokomotiv\s+mosc\w*|krasnodar|rubin\s+kazan|baltika|rostov|akhmat|krylia\s+sovetov|orenburg|fakel|sochi|pari\s+nn|торпедо)\b"
AUSTRIA_CALCIO_REGEX = r"\b(?:admiral\s+bundesliga|[öo]sterreichische\s+bundesliga|austrijska\s+liga|[öo]fb[\s-]*cup|rapid\s+wien|austria\s+wien|sturm\s+graz|wolfsberger|hartberg|altach|wsg\s+tirol|bw\s+linz|grazer\s+ak|\bgak\b|\blask\b|salzburg|ried)\b"
AUSTRIA_BASKET_REGEX = r"\b(?:win2day\s+basketball|basketball\s+superliga|superliga\s+graz|austrian\s+basketball|dukes\s+klosterneuburg|klosterneuburg|gunners\s+oberwart|oberwart|kapfenberg\s+bulls|swans\s+gmunden|trajskirchen|wels\s+flyers|ubsc\s+graz|raiffeisen\s+graz|eagles\s+graz|f[üu]rstenfeld|graz\s*[-–—]\s*panthers|panthers\s*[-–—]\s*graz|st\.\s*p[öo]lten|eisenstadt)\b"
SERBIA_CALCIO_REGEX = r"\b(?:mozzart\s+bet\s+super|superliga\s+srbije|prva\s+liga\s+srbije|kup\s+srbije|srpska\s+liga|vojvodina|[čc]ukari[čc]ki|radni[čc]ki|spartak\s+subotica|napredak|mladost\s+lu[čc]ani|tsc\s+ba[čc]ka|novi\s+pazar|zeleznicar|imt\s+belgrade|tekstilac|partizan|stella\s+rossa|crvena\s+zvezda)\b"
ALBANIA_CALCIO_REGEX = r"\b(?:kategoria\s+superiore|abissnet\s+superiore|kategoria\s+e\s+par[ëe]|kupa\s+e\s+shqip[ëe]ris[ëe]|albanska\s+liga|superliga\s+e\s+kosov[ëe]s|kosovo\s+superliga|albi\s+mall|\btirana\b|partizani|dinamo\s+city|vllaznia|egnatia|teuta|la[çc]i|sk[ëe]nderbeu|elbasani|bylis|flamurtari|af\s+elbasani|feronikeli|drenica|ballkani|llapi|prishtina|pristina|drita|gjilani|malisheva|dukagjini|ferizaj|suhareka)\b"
MONTENEGRO_CALCIO_REGEX = r"\b(?:prva\s+crnogorska|meridianbet\s+1\.?\s*cfl|1\.?\s*cfl|crnogorska\s+liga|kup\s+crne\s+gore|sutjeska|budu[ćc]nost\s+podgorica|de[čc]i[ćc]|jezero|mornar|petrovac|bokelj|arsenal\s+tivat|jedinstvo\s+bijelo\s+polje|otrant)\b"
COLOMBIA_CALCIO_REGEX = r"\b(?:liga\s+betplay|categor[íi]a\s+primera\s*a|copa\s+colombia|copa\s+betplay|dimayor|atl[ée]tico\s+nacional|millonarios|am[ée]rica\s+de\s+cali|deportivo\s+cali|junior\s+de\s+barranquilla|independiente\s+medell[íi]n|independiente\s+santa\s+fe|santa\s+fe|once\s+caldas|deportes\s+tolima|atl[ée]tico\s+bucaramanga|bucaramanga|fortaleza\s+ceif|[áa]guilas\s+doradas|envigado|la\s+equidad|deportivo\s+pereira|boyac[áa]\s+chic[óo]|patriotas|jaguares\s+de\s+c[óo]rdoba|deportivo\s+pasto)\b"
UK_MINOR_CALCIO_REGEX = r"\b(?:nifl|irish\s+premiership|irish\s+cup|cymru\s+(?:premier|south|north)|jd\s+cymru|welsh\s+(?:cup|premier)|trefelin|briton\s+ferry|llansawel|scottish\s+(?:championship|league\s+(?:one|two)|challenge\s+cup)|bangor|linfield|glentoran|larne|cliftonville|crusaders|coleraine|ballymena|dungannon|portadown|glenavon|carrick\s+rangers|penybont|holyhead|the\s+new\s+saints|\btns\b|connah'?s?\s+quay|bala\s+town|barry\s+town|caernarfon|haverfordwest|newtown|flint\s+town)\b"
SPAIN_MINOR_CALCIO_REGEX = r"\b(?:celta\s+fortuna|villarreal\s+(?:cf\s+)?b\b|bar[çc]a\s+atl[èe]tic|real\s+madrid\s+castilla|atl[ée]tico\s+madrile[ñn]o|\b[áa]guilas\s+fc\b|primera\s+rfef|segunda\s+rfef)\b"
BOSNIA_CALCIO_REGEX = r"\b(?:premijer\s+liga\s+bih|wwin\s+liga|[šs]iroki\s+brijeg|vele[žz]\s+mostar|zrinjski|sloga\s+doboj|[žz]eljezni[čc]ar|radnik\s+bijeljina|borac\s+banja\s+luka|fk\s+sarajevo|[čc]elik\s+zenica|sloboda\s+tuzla|posu[šs]je|igman\s+konjic|go[šs]k\s+gabela)\b"
CENTROAMERICA_CALCIO_REGEX = r"\b(?:liga\s+(?:nacional|bantrab)(?:\s+(?:de\s+)?(?:guatemala|honduras))?|xelaj[úu]|comunicaciones|antigua\s+gfc|guastatoya|cob[áa]n\s+imperial|malacateco|marquense|deportivo\s+mixco|achuapa|xinabajul|cd\s+municipal|csd\s+municipal|cd\s+motagua|cd\s+marath[óo]n|real\s+espa[ñn]a|deportivo\s+saprissa|alajuelense|herediano|cartagin[ée]s|real\s+estel[íi]|diriang[ée]n|tauro\s+fc|plaza\s+amador|alianza\s+fc|metap[áa]n)\b"

SERBIA_BASKET_REGEX = r"\b(?:\bkls\b|ko[šs]arka[šs]ka\s+liga\s+srbije|kup\s+radivoja\s+kora[ćc]a|mega\s+(?:mis|superbet)|fmp\s+beograd|borac\s+[čc]a[čc]ak|spartak\s+subotica|vojvodina|partizan|stella\s+rossa|crvena\s+zvezda)\b"
GREEK_BASKET_REGEX = r"\b(?:stoiximan\s+gbl|greek\s+basket|basket\s+league\s+greece|gr[čc]ka\s+liga|a1\s+ethniki|esake|promitheas|peristeri|kolossos|lavrio|karditsa|maroussi|panionios)\b"
TURKISH_BASKET_REGEX = r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|turska\s+liga|t[üu]rk\s+telekom|tourk\s+telekom|tofa[şs]|kar[şs][ıi]yaka|dar[üu][şs][şs]afaka|bah[çc]e[şs]ehir|bachtsesechir|petkim|merkezefendi|denizli|bursaspor|manisa|b[üu]y[üu]k[çc]ekmece|yalovaspor|mersin\s+msk|band[ıi]rma|banvit|be[şs]ikta[şs]|besiktas|anadolu\s+efes|\befes\b|fenerbah[çc]e|fenerbachtse|galatasaray|onvo|alia[ğg]a|trabzonspor)\b"
BASKET_EURO_CUPS_REGEX = r"\b(?:eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|fiba\s+europe\s+cup|basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|fiba\s+(?:world\s+cup|eurobasket|europei|mondiali)|europei|mondiali|eurobasket|world\s+cup|liga\s+endesa|acb|nba)\b"

BR_STATALE_CALCIO_REGEX = r"\b(?:paulist[ãa]o|campeonato\s+paulista|copa\s+paulista|carioca|campeonato\s+carioca|ta[çc]a\s+guanabara|ta[çc]a\s+rio|mineiro|campeonato\s+mineiro|m[óo]dulo\s*ii|ga[úu]cho|gauch[ãa]o|campeonato\s+ga[úu]cho|recopa\s+ga[úu]cha|paranaense|catarinense|baiano|cearense|pernambucano|goiano|candang[ãa]o|potiguar|paraibano|alagoano|sergipano|maranhense|piauiense|capixaba|amazonense|paraense|matogrossense|sul-matogrossense|copa\s+fares\s+lopes|copa\s+rio|copa\s+do\s+nordeste|copa\s+verde|estadual|estaduais)\b"
BR_VOLLEY_EXCL_REGEX = r"\b(?:superliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei|1x?bet|banco\s+do\s+brasil)|copa\s+brasil\s+(?:de\s+)?v[ôo]lei|mackenzie\s*[-–—x]\s*pinheiros|pinheiros\s*[-–—x]\s*mackenzie)\b"
BR_VOLLEY_DOMESTIC_CLUBS_RE = r"\b(?:sada\s+cruzeiro|minas\s+t[êe]nis\s+clube)\b"
POLAND_VOLLEY_REGEX = r"\b(?:plusliga|tauron\s+liga|puchar\s+polski\s+(?:w\s+pi[łl]ce\s+siatkowej|siatk)|zaksa|jastrz[ęe]bski|asseco\s+resovia|resovia|projekt\s+warszawa|zawiercie|skra\s+be[łl]chat[óo]w|bogdanka\s+luk|trefl\s+gda[ńn]sk|indykpol\s+azs|cuprum|chemik\s+police|developres|budowlani\s+[łl][óo]d[źz]|bks\s+bielsko)\b"
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|campeonato\s+mexicano|futebol\s+mexicano|f[úu]tbol\s+mexicano|copa\s*mx|campe[óo]n\s+de\s+campeones|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|rayados|pumas\s+unam|toluca|pachuca|club\s+le[óo]n|santos\s+laguna|necaxa|quer[ée]taro|mazatl[áa]n|tijuana|xolos|ju[áa]rez|puebla|atlas\s+fc|atl[ée]tico\s+san\s+luis)\b"
PERU_CALCIO_REGEX = r"\b(?:per[uùú]|liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|copa\s+(?:da\s+liga|do\s+peru|bicentenario)|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal|fbc\s+melgar|cienciano|sport\s+huancayo)\b"
ROMANIA_CALCIO_REGEX = r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|liga\s*1\s+rom[âa]nia|cupa\s+rom[âa]niei|supercupa\s+rom[âa]niei|fcsb|steaua|cfr\s+cluj|universitatea\s+craiova|fcu\s+craiova|craiova|rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|fc\s+dinamo|farul\s+constan[țt]a|sepsi\s+osk|o[țt]elul\s+gala[țt]i|petrolul\s+ploie[șs]ti|uta\s+arad|fc\s+boto[șs]ani|u\s+cluj|universitatea\s+cluj|fc\s+hermannstadt|politehnica\s+ia[șs]i|poli\s+ia[șs]i|unirea\s+slobozia|gloria\s+buz[ăa]u|metaloglobus|csikszereda|cs[íi]ks\w*|fc\s+arge[șs]|voluntari|corvinul|chindia|gloria\s+bistri[țt]a|bistri[țt]a|politehnica\s+timi[șs]oara|poli\s+timi[șs]oara|timi[șs]oara|csm\s+re[șs]i[țt]a|csm\s+slatina|metalul\s+buz[ăa]u|bihor\s+oradea|afuma[țt]i|dumbr[ăa]vi[țt]a|selimbar)\b"
US_SOCCER_REGEX = r"\b(?:mls|major\s+league\s+soccer|usl\s+championship|usl\s+league|usl\s+super\s+league|us\s+open\s+cup|mls\s+next\s+pro|nwsl|canadian\s+premier\s+league|\bcpl\b|canadian\s+championship|leagues\s+cup|concacaf\s+w)\b"
AFRICA_ARAB_CALCIO_REGEX = r"\b(?:saudi\s+pro\s+league|roshn\s+saudi|king'?s?\s+cup\s+(?:saudi|of\s+champions)|calcio\s+arabo|campionato\s+saudita|campeonato\s+saudita|uae\s+pro\s+league|adnoc\s+pro\s+league|arabian\s+gulf\s+league|hatta\b|dubai\s+united|\bajman\b|al[\s-]?ittihad\s+kalba|kalba\b|bani\s*yas|qatar\s+stars\s+league|\bqsl\b|amir\s+cup|oman\s+professional|egyptian\s+premier\s+league|botola\s+pro|caf\s+champions|caf\s+confederation|psl\s+south\s+africa|betway\s+premiership|nedbank\s+cup|ligue\s+1\s+(?:algeria|tunisia|morocco)|al[\s-]?(?:hilal|nassr|ittihad|ahli|ahly|ettifaq|ittifaq|taawoun|shabab|fateh|fayha|qadsiah|qadisiyah|khaleej|riyadh|okhdood|kholood|orubah|raed|wehda|damac|sadd|duhail|rayyan|gharrafa|ain|jazira|wahda|nasr|wasl)|zamalek|pyramids\s+fc|wydad|raja\s+casablanca|esp[ée]rance\s+tunis|[ée]toile\s+du\s+sahel|club\s+africain|mamelodi\s+sundowns|orlando\s+pirates|kaizer\s+chiefs|usm\s+alger|cr\s+b[ée]louizdad|olympique\s+akbou|mc\s+alger|tp\s+mazembe)\b"
UZBEK_CALCIO_REGEX = r"\b(?:uzbek\w*|uzbekistan|o['’]?zbekiston|campeonato\s+uzbeque|liga\s+uzbeque|pakhtakor|nasaf|navbahor|neftchi\s+fergana|bunyodkor|okmk|agmk|sogdiana|qizilqum|lokomotiv\s+tashkent|узбекистан\w*|пахтакор)\b"
INDIAN_CALCIO_REGEX = r"\b(?:indian\s+super\s+league|\bisl\b|i-?league|campeonato\s+indiano|campionato\s+indiano|liga\s+indiana|indian\s+football|super\s+cup\s+india|durand\s+cup|santosh\s+trophy|mohun\s+bagan|east\s+bengal|mumbai\s+city|kerala\s+blasters|bengaluru|jamshedpur|chennaiyin|odisha\s+fc|punjab\s+fc|hyderabad\s+fc|fc\s+goa|north\s*east\s+united|индийск\w*\s+суперлиг\w*)\b"
VENEZUELA_CALCIO_REGEX = r"\b(?:liga\s+futve|futve|campeonato\s+venezuelan[oa]|liga\s+venezuelan[oa]|copa\s+venezuela|primera\s+divisi[óo]n\s+de\s+venezuela|venezuelan\s+(?:primera|league|football)|venezuela\s+(?:primera|apertura|clausura)|caracas\s+fc|deportivo\s+t[áa]chira|carabobo\s+fc|monagas\s+sc|zamora\s+fc|metropolitanos\s+fc|puerto\s+cabello)\b"
ITALIAN_WATERPOLO_REGEX = r"\b(?:italia|italy|italien|italie|serie\s*a1|pro\s+recco|brescia|savona|ortigia|trieste|posillipo|sis\s+roma|orizzonte|plebiscito|padova|rapallo|bogliasco|florentia|quinto|telimar|salerno|de\s+akker|olimpic\s+roma|coppa\s+italia)\b"
WATERPOLO_INTL_REGEX = r"\b(?:world\s+cup|division\s*[12]|super\s+final|world\s+aquatics|mondiali|world\s+championship|europei|european\s+championship|champions\s+league|euro\s*cup|olimp\w*|olympic\w*)\b"
EQUI_ALLOWED_REGEX = r"\b(?:fei|world\s+cup|coppa\s+del\s+mondo|dressage|dressur|salto\s+ostacoli|show\s+jumping|springreiten|concorso\s+completo|eventing|nations\s+cup|mondiali|europei|olimp\w*|olympic\w*|piazza\s+di\s+siena|fieracavalli|grand\s+prix\s+freestyle)\b"

HANDBALL_EURO_REGEX = (
    r"\b(?:ehf|ihf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|europeu|euro\s*202\d|handball-?em|h[åa]ndbold-?em|evropsko\s+prvenstvo|europsko\s+prvenstvo|svetsko\s+prvenstvo|svjetsko\s+prvenstvo|final\s*4|"
    r"cassano\s+magnago|albatro\s+siracusa|jomi\s+salerno|handball\s+erice|supercoppa\s+italiana|"
    r"qualificazioni\s+europe|liga\s+campionilor|liga\s+european[ăa]|kup\s+evrope|liga\s+mistr[ůu]|liga\s+prvaka|e[uv]ropska\s+liga|европ\w*|лига\s+чемпионов|лига\s+европы|"
    r"danimarca|danemark|dinamarca|d[äa]nemark|danmark|d[áa]nia|d[áa]nsko|dania|danska|spagna|spania|espana|espa[ñn]a|spanien|spanyolorsz[áa]g|[šs]panjolska|[šs]panija|[šs]pan[ěe]lsko|hiszpania|"
    r"francia|france|franca|fran[çc]a|frankreich|frankrig|franciaorsz[áa]g|francuska|francija|francie|francja|norvegia|norway|norwegen|norge|norv[ée]gia|norve[šs]ka|norsko|norwegia|"
    r"svezia|sweden|suecia|schweden|sverige|sv[ée]dorsz[áa]g|[šs]vedska|[šs]v[ée]dsko|szwecja|olanda|netherlands|niederlande|holanda|hollandia|holandija|nizozemska|nizozemsko|holandia|pa[íi]ses\s+baixos|"
    r"germania|germany|deutschland|alemania|n[ée]metorsz[áa]g|nema[čc]ka|njema[čc]ka|n[ěe]mecko|niemcy|ungheria|hungary|hungria|ungarn|magyarorsz[áa]g|ma[đd]arska|ma[ďd]arsko|w[ęe]gry|"
    r"polonia|pol[óo]nia|polen|polska|polsko|lengyelorsz[áa]g|slovenia|eslov[ée]nia|slowenien|slovenija|s[łl]owenia|szlov[ée]nia|montenegro|crna\s+gora|montenegru|[čc]ern[áa]\s+hora|"
    r"islanda|isl[âa]ndia|island|izland|turchia|turquia|turqu[íi]a|t[üu]rkei|t[öo]r[öo]korsz[áa]g|turska|ucraina|ucr[âa]nia|ukraine|ukrajna|ukrajina|grecia|gr[ée]cia|griechenland|gr[čc]ka|croazia|hrvatska|horv[áa]torsz[áa]g|"
    r"romania|rom[âa]nia|rum[äa]nien|rom[áa]nia|rumunija|rumunjska|rumunsko|serbia|srbija|serbien|szerbia|austria|austrija|[öo]sterreich|svizzera|schweiz|suisse|[šs]vajcarska|[šs]vicarska|cechia|czech|tschechien|[čc]esko|[čc]e[šs]ka|slovacchia|slovakia|slovensko|slova[čc]ka|"
    r"italia|italy|arabia\s+saudita|ar[áa]bia\s+saudita|saudi\s+arabia|mundial|world|"
    r"farska\s+ostrva|farski\s+otoci|egipat|tunis|angola|japan|brazil|ju[žz]na\s+koreja|magdeburg|flensburg|kiel|f[üu]chse|f[üu]sche|veszpr[ée]m|szeged|gy[őo]r\w*|ferencv[áa]ros|\bftc\b|kielce|wis[łl]a|p[łl]ock|"
    r"aalborg|\bgog\b|esbjerg|odense|ikast|kolstad|storhamar|sola|pelister|zagreb|nex[eè]|dinamo\s+bucure|csm\s+bucure|bistri[țt]a|valcea|krim|budu[ćc]nost|metz|brest|nantes|montpellier|psg|bar[çc]a|bidasoa|granollers|sporting\s+cp|porto|δανία|ελλάδα|ισπανία|χάντμπολ)\b"
)
HANDBALL_NAT_OR_CUP_RE = HANDBALL_EURO_REGEX
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|\blnh\b|winter\s+classic|all-?star|stadium\s+series|champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl|hockey.*champions\s+league|liga\s+mistr[ůu].*hokej|liga\s+prvaka.*hokej|spengler\s*cup|coupe\s+spengler|euro\s+hockey\s+tour|karjala\s*cup|swiss\s+ice\s+hockey\s+games|swedish\s+hockey\s+games|beijer\s+hockey|iihf|world\s+juniors?|world\s+championship|mondiali|ms\s+u-?20|ms\s+do\s*20|olimp\w*|olympic\w*|four\s+nations|4\s+nations)\b|нхл|чемпионат\s+мира"
GOLF_MAJORS_REGEX = r"\b(?:the\s+masters|masters\s+tournament|augusta\s+national|pga\s+championship|u\.?s\.?\s+open|the\s+open(?:\s+championship)?|british\s+open|ryder\s+cup|solheim\s+cup|presidents\s+cup|pga\s+tour|dp\s+world\s+tour|european\s+tour|lpga(?:\s+tour)?|liv\s+golf|fedex\s*cup|players\s+championship|arnold\s+palmer|memorial\s+tournament|nedbank\s+golf|hero\s+world\s+challenge|abu\s+dhabi\s+hsbc|dubai\s+desert|bmw\s+pga|irish\s+open|scottish\s+open|italian\s+open|open\s+d['’]italia)\b"
GOLF_ALLOWED_REGEX = GOLF_MAJORS_REGEX

FUTSAL_ALLOWED_REGEX = r"\b(?:uefa\s+futsal|futsal\s+champions|champions\s+league|mondiali|world\s+cup|copa\s+mundial|europei|euro\s*202\d|copa\s+am[ée]rica|qualificazion|final\s*four|serie\s*a\s+futsal|italia|italy|spagna|spain|portogallo|portugal|brasile|brazil|argentina)\b"
OLY_CUR_ALLOWED_REGEX = r"\b(?:mondiali|world\s+(?:curling|championship)|europei|european\s+curling|olimp\w*|olympic\w*|grand\s+slam\s+of\s+curling|pan\s+continental|brier|scotties|coppa\s+del\s+mondo)\b"
OLY_SAIL_ALLOWED_REGEX = r"\b(?:america'?s?\s*cup|louis\s+vuitton\s+cup|sailgp|sail\s*gp|mondiali|world\s+(?:sailing|championship)|europei|olimp\w*|olympic\w*|ocean\s+race|vend[ée]e\s+globe|coppa\s+del\s+mondo|world\s+cup)\b"
OLY_TRI_ALLOWED_REGEX = r"\b(?:wtcs|world\s+triathlon|t100|ironman\s+(?:world|70\.3\s+world)|kona|mondiali|world\s+championship|europei|olimp\w*|olympic\w*|coppa\s+del\s+mondo|world\s+cup)\b"
OLY_BADM_ALLOWED_REGEX = r"\b(?:bwf|world\s+tour|all\s+england|thomas\s+cup|uber\s+cup|sudirman\s+cup|mondiali|world\s+championship|europei|olimp\w*|olympic\w*|super\s*(?:1000|750|500|300)|finals|indonesia\s+open|malaysia\s+open|japan\s+open|china\s+open|denmark\s+open|french\s+open)\b"
OLY_TT_ALLOWED_REGEX = r"\b(?:wtt|ittf|grand\s+smash|star\s+contender|contender|wtt\s+champions|wtt\s+finals|mondiali|world\s+(?:cup|championship)|europei|european\s+(?:championship|games)|olimp\w*|olympic\w*)\b"
OLY_JUDO_ALLOWED_REGEX = r"\b(?:ijf|uww|grand\s+slam|grand\s+prix|world\s+masters|mondiali|world\s+championship|europei|european\s+championship|olimp\w*|olympic\w*|coppa\s+del\s+mondo|world\s+cup)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|magazyn\w*|magaz[íi]n|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|\b(?:fim\s+gala|gala\s+fim|gala\s+de\s+la\s+uni[óo]n|awards?|premios|programa|ceremon\w*|premiazione|playing\s+for\s+our\s+future|doc\.?\s*sport|sport\s+doc|punkte|reload|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|najlep[šs]ie\s+momenty|v\s+skratke|št[úu]dio|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|cortes|resenha|mesa\s+redonda|debate|goleada|turma\s+do\s+bate-?bola|bate-?bola|apito\s+final|tiro\s+de\s+meta|resac[óo]n|cover\s+zero|sem\s+imagens|coletiva|p[óo]s-?jogo|pr[ée]-?jogo|pré-?match|antevis[ãa]o|transmiss[ãa]o\s+do\s+programa|informa[çc][ãa]o|titulares|resumo\s+da\s+temporada|"
    r"pre-?game|post-?game|pre\s*-\s*game|post\s*-\s*game|b[üu]hne|day\s+\d+\s+wrap|the\s+big\s+break|tea\s+break|radiocronaca|agenda\s+setters|unfiltered:|multichampions|multiliga|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|calcio\s*mercato|sportitalia\s*mercato|sport\s*mediaset|sportmediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|bordocampo|la\s+rosa\s+del\s+calcio|reparto\s+corse|oltre\s+la\s+rete|passaggi|sportabilia|"
    r"si\s+live\s*24|si\s+motori|si\s+cafe|inside\s+city|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|tutti\s+in\s+campo|diretta\s+stadio|lo\s+sai\s+che|prima\s+serata|cartellino\s+rosa|otto\s+in\s+punto|speciale\s+cun|tg\s+betsson|admiral\s+quiz|\bquiz\b|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|tie\s+book|tie\s+movie|hawk\s+eye|circolando|race\s+to\s+foro|tennis\s+symposium|tutorial\s+pickleball|colpo\s+da\s+campione|moviola|anteprima|prepartita|pre-?partita|postpartita|post-?partita|pre-?gara|post-?gara|paddock|griglia\s+di\s+partenza|highlights|highlighty|hlts|higlights|sintesi|i\s+gol\s+del|tutti\s+i\s+gol|zona\s+gol|"
    r"fuorigioco|tiki\s*taka|contropiede|45\s*[-–—]\s*die\s+fu[ßs]{1,2}ball-halbzeit|fu[ßs]{1,2}ball-halbzeit|guten\s+abend\s+football|zdfsportstudio\s+(?:uefa\s+)?champions\s+league|aktuelles?\s+sportstudio|doppelpass|fantalk|sky90|bundesliga\s+pur|heimspiel|blickpunkt\s+sport|"
    r"alle\s+spiele,?\s+alle\s+tore|alle\s+tore|scooore|der\s+countdown|the\s+evolution\s+of\s+sport|the\s+power\s+of\s+sport|watts|sportpanorama|sportflash|sportaktuell|adr[ée]naline|sportsera|domenica\s+sprint|a\s+tutto\s+hockey|a\s+tutta\s+champions|"
    r"zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|temps\s+forts|r[ée]trospective|avant-?match|apr[èe]s-?match|d[ée]brief|documentaire|preview|review|watchalong|trending|rueda\s+de\s+prensa|press\s+conference|pesaje|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|paddock\s+abierto|"
    r"the\s+big\s+interview|interview|entrevista|fora\s+de\s+estrada|tragedia|memorial|docufilm|welt\s+zu\s+gast|emisiune|interviu|stirile|știrile|digishow|digi\s*show|superliga\s+show|fotbal\s+show|sport\s+show|liga\s+1\s+show|fotbal\s+club|futbol\s+club|studioul|bizim\s+futbol|legioner|bayraqdar|90\s+d[əe]qiq[əe]|"
    r"pregled\s+kola|emisija|najava\s+programa|sport\s+bez\s+granica|arena\s+specijal|zvi[žz]daljka|g[üu]ndem\s+(?:spor|futbol)|akt[üu]el\s+futbol|spor\s+st[üu]dyosu|spor\s+b[üu]lteni|spor\s+man[șs]et|transfer\s+raporu|stadyum|teknik\s+analiz|taktik\s+analiz|spor\s+sabah[ıi]|spor\s+ak[șs]am[ıi]|ilk\s+bask[ıi]|"
    r"morning\s+footy|box\s*2\s*box|attacking\s+third|call\s+it\s+what\s+you\s+want|kickin['’]?\s*it|goal\s+rush|weekly|roundup|recap|match\s+of\s+the\s+day|sportscene|программа|журнал|ток-шоу|непобедимые|стадионы|футбольные\s+нации|команды\s+мечты|вопреки\s+всему|"
    r"inimigos\s+do\s+fim|modo\s+feed|el\s+pelotazo|puesta\s+a\s+punto|canal\s+football\s+club|jour\s+de\s+foot|telefoot|t[ée]l[ée]foot|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption|losowanie|studio|"
    r"estudio\s+estadio|tablero\s+deportivo|rob\s*&\s*romesh|zin\s+in\s+zappelin|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily|football\s+goes\s+retro|"
    r"30\s+years\s+of|date\s+with\s+destiny|outre\s*-\s*atlantique|sport\s+review|pro\s+football|pro\s+hockey|taktik\s*[-–—]\s*fans|speciale\s+atletica|"
    r"winning\s+moments|greatest\s+spells|tip\s*[-–—]?\s*off|sky\s+calcio\s+club|sirkus)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = r"[a-zäöüß]*sportstudio|\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis|atletica)|focus\s+on|im\s+fokus|countdown|talk|studio|solo\s+calcio|sport\s+review|pro\s+football|pro\s+hockey|show)\b"
CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|london\s+city\s+lionesses|uwcl|wsl|nwsl|d1\s+arkema|frauenfu[ßs]ball|женщин|γυναικ[ώω]ν)\b"
CALCIO_FEMMINILE_TOP_RE = r"\b(?:uwcl|women'?s?\s+champions\s+league|uefa\s+women'?s?\s+champions\s+league|champions\s+league\s+(?:femminil[ei]|women|f[ée]minin[eo]?|frauen)|serie\s*a\s*(?:women|femminil[ei]|ebay)|(?:women'?s?\s+world\s+cup|fifa\s+women'?s?|mondiali\s+femminil[ei]|copa\s+mundial\s+femenin[ao]|women'?s?\s+euro|europei\s+femminil[ei]|uefa\s+women'?s?\s+euro|olimpiad\w*|olympic\w*))\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*|çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|женщин|γυναικ[ώω]ν)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|ta[çc]a\s+de\s+portugal\s+(?:de\s+)?basquetebol|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|san\s+gallo|winterthur|sion|thun|thoune|grasshopper|yverdon|aarau|bellinzona|vaduz|xamax|stade\s+nyonnais)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|ligue\s+des\s+champions|uwcl|europa\s+league|ligue\s+europa|conference\s+league|ligue\s+(?:europa\s+)?conf[eé]rence|nations\s+league|liga\s+dos\s+campe[õo]es|mundial\s+de\s+clubes|club\s+world|cev(?:\s+cup|\s+challenge)?|vnl|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|liga\s+konferencija|\bucl\b|\buel\b|\buecl\b|mondiali|world\s+cup|europei|euro\s*202\d|olimpiad\w*|olympic\w*|amichevol[ei]|testspiel|friendly)\b"

REGOLE_SPORT = [
    ("Equitazione", [r"\bequitazione\b", r"\bequestrian\b", r"\bdressage\b", r"\bdressur\b", r"\bsalto\s+ostacoli\b", r"\bshow\s+jumping\b", r"\bspringreiten\b", r"\bconcorso\s+completo\b", r"\beventing\b", r"\bfei\s+(?:world\s+cup|dressage|jumping|eventing|tv)\b", r"\bfei\s+tv\b"]),
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b", r"\bipl\b", r"\bbig\s*bash\b", r"\bkfc\s*bbl\b", r"\bbbl\b(?!.*(?:berlin|hamburg|towers|ulm|bayern|bonn|chemnitz|ludwigsburg|oldenburg|braunschweig|alba|rostock|weissenfels|bamberg|w[üu]rzburg|vechta|basket))", r"\b(?:renegades|scorchers|sixers|hurricanes|strikers)\b", r"\btest\s+match\b", r"\btest\s+cricket\b", r"\btest\s+series\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b(?=.*\b(?:10|25|50|metr|aria|sportiv|automatic|tiro|issf|world\s+cup|coppa|olimp)\b)", r"\bfossa\s+olimpica\b", r"\b(?:skeet|trap)\b(?=.*\b(?:issf|tiro|shooting|coppa\s+del\s+mondo|world\s+cup|olimp|mondiali|europei)\b)", r"\bsportovn[íi]\s+st[řr]elb[aě]\b", r"\bsportschie[ßs]en\b"]),
    ("Slittino", [r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\brennrodeln\b", r"\bfil\s+luge\b", r"\bsanki\b", r"\bsan[ěe]\b"]),
    ("Bob & Skeleton", [r"\bbob\s+a\s+[24]\b", r"\bbob\b(?=.*\b(?:ibsf|skeleton|coppa\s+del\s+mondo|world\s+cup|weltcup|igls|innsbruck|cortina|winterberg|altenberg|sigulda|st\.?\s*moritz|lake\s+placid|manche|lauf)\b)", r"\bbobsleigh\b", r"\bskeleton\b", r"\bmonobob\b", r"\b(?:2er|4er)[\s-]*bob\b", r"\bzweierbob\b", r"\bviererbob\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bfútbol americano\b", r"\bamerikai futball\b", r"\bamerický fotbal\b", r"\bsuper bowl\b", r"\bran football\b", r"\bflag football\b", r"red\s*zone", r"американский футбол"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bforma-?1\b", r"\bf1\b", r"\bgran premio di f1\b", r"\bgarage f1\b", r"\bformula\s*e\b", r"\be-?prix\b", r"формула[\s-]?1", r"φόρμουλα\s*1"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto\s*2\b", r"\bmoto\s*3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b", r"мотогп"]),
    ("Motorsport", [r"\b(?:formula\s*2|\bf2\b|fia\s+f2|wec\b|world\s+endurance|24\s*(?:ore|h|hours?)\s+(?:di\s+|du\s+|of\s+)?le\s*mans|le\s*mans\s+24|indycar|indy\s*500|\bwrc\b|world\s+rally|rally[\s-]*(?:raid|cross|monte[\s-]*carlo|dakar|sardegna|svezia|sweden|safari|finlandia|finland|portogallo|portugal|acropolis|grecia|giappone|japan|kenya|chile|cile|croatia|croazia|estonia|canarias|canarie|paraguay|scotland|scozia|roma|italia|arabia|saudi)|rallye|dakar)\b"]),
    ("Snowboard", [r"\bsnowboard\w*\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"\bparallel-?riesenslalom\b", r"\bgigante\s+parallelo\b", r"\bslalom\s+parallelo\b", r"сноуборд"]),
    ("Sci Freestyle", [r"\bski[\s-]*cross\b", r"\bskicross\b", r"\bfreestyle[\s-]*ski\w*\b", r"\bfreeski\w*\b", r"\bsci\s+freestyle\b", r"\bski\s+acrobatique\b", r"\bmoguls\b", r"\bdual\s+moguls\b", r"\baerials\b", r"\bslopestyle\b", r"\bhalf[-\s]*pipe\b", r"\bbig\s*air\b", r"\bfreestyle\b(?=.*\b(?:coppa\s+del\s+mondo|world\s+cup|weltcup|mondiali|olimp|fis|val\s+thorens|innichen|san\s+candido|arosa|reiteralm|idre|nakiska|craigleith|ruka|copper|breckenridge|secret\s+garden|zhangjiakou|chongli|laax|aspen|bakuriani)\b)", r"ски[\s-]*кросс|фристайл"]),
    ("Sci Alpino", [r"\bsci\s+alpino\b", r"\bski\s+alpin\w*\b", r"\balpine\s+ski\w*\b", r"\bski[\s-]*weltcup\b", r"\bschi\s+alpin\b", r"\balpesi\s+s[íi]\b", r"\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b", r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b", r"\bzjazdov[ée]\s+ly[žz]ovanie\b", r"\balpsko\s+skijanje\b", r"\bnarciarstwo\s+alpejskie\b", r"\bslalom\b", r"\bdiscesa(?:\s+libera)?\b", r"\bdescente\b", r"\bdownhill\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\bslalom\s+g[ée]ant\b", r"\bgiant\s+slalom\b", r"\bslalom\s+gigante\b", r"\babfahrt\b", r"\b3\s*tre\b", r"\bmadonna\s+di\s+campiglio\b", r"\bcoppa\s+del\s+mondo\s+di\s+sci\b", r"горн\w*\s+лыж\w*"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|biatlon|sci\s+di\s+fondo|langlauf|ski\s+de\s+fond|cross[\s-]*country(?:\s+ski\w*)?|b[ěe]h\s+na\s+ly[žz][íi]ch|biegi\s+narciarskie|salto\s+con\s+gli\s+sci|skispringen|ski\s+jumping|saut\s+[àa]\s+ski|skoki(?:\s+narciarskie)?|skoky\s+na\s+ly[žz][íi]ch|combinata\s+nordica|nordic\s+combined|nordische\s+kombination|combin[ée]\s+nordique|seversk[áa]\s+kombinace|gundersen|ski\s+classics|tour\s+de\s+ski)\b|биатлон|лыжные\s+гонки"]),
    ("Pattinaggio", [r"\b(?:short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|schaatsen|skating\s+isu|isu\s+(?:world\s+cup|grand\s+prix|championship)|eiskunstlauf|eisschnelllauf|kunstschaatsen|patinage(?:\s+artistique|\s+de\s+vitesse)?|krasobruslen[íi]|rychlobruslen[íi]|[łl]y[żz]wiarstwo)\b|шорт-трек|коньк\w*|фигурное\s+катание"]),
    ("Curling", [r"\bcurling\b", r"керлинг|кёрлинг"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bvodn[íi]\s+p[óo]lo\b", r"\bpro\s+recco\b", r"водное\s+поло", r"ватерполо", r"πόλο|υδατοσφαίριση"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleybal\b", r"\bvolleyball\b", r"\bbeach\s*volley\b", r"\bbeachvolley\b", r"\bbeach\s+pro\s+tour\b", r"\bitapema\b", r"\bv[ôo]lei\b", r"\bv[óo]leibol\b", r"\bvolei\b", r"\bvolejboll\b", r"\br[öo]plabda\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bsiatk[óo]wka\b", r"\bcev\b", r"\bsuperlega\b", r"\blvf\b", r"\bvnl\b", r"\bserie a1\b", r"волейбол", r"одбојка", r"βόλεϊ|πετοσφαίριση", r"\u05db\u05d3\u05d5\u05e8\u05e2\u05e3"]),
    ("College Basket (NCAA)", [r"\b(?:college\s+basket\w*|men'?s\s+college\s+basket\w*|women'?s\s+college\s+basket\w*|ncaa\s+basket\w*|ncaab|ncaaw|march\s+madness|final\s+four\s+ncaa)\b"]),
    ("NBA", [r"\bnba\b", r"\bwnba\b", r"\bcrunch\s*time\b", r"нба"]),
    ("Basket", [r"\bbasket\b", r"\bbasketboll\b", r"\bb[áa]squet\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbasketbal\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\bkrep[šs]inis\b", r"\bkoripallo\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\b(?:thy\s+)?avrupa\s+ligi\b", r"\beurocup\b", r"\beuroliga\b", r"\bfiba\b", r"\blega basket\b", r"\blba(?:\s*tv)?\b", r"\bserie a unipol\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bacb\b", r"\bbasketball champions league\b", BASKET_EU_CLUBS_FIX_RE, r"баскетбол", r"кошарка", r"евролига", r"μπάσκετ|καλαθοσφαίριση", r"\u05db\u05d3\u05d5\u05e8\u05e1\u05dc"]),
    ("Tennistavolo", [r"\b(?:tennistavolo|table\s+tennis|t[êe]nis\s+de\s+mesa|tenis\s+de\s+mesa|ping\s+pong|\bwtt\b|ittf)\b", r"настольный\s+теннис"]),
    ("Badminton", [r"\b(?:badminton|bwf|thomas\s+cup|uber\s+cup|sudirman\s+cup|all\s+england)\b"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\btenisz\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bchallenger\b", r"\bunited cup\b", r"\bopen\s+bls\b", r"тенис", r"теннис", r"τένις|αντισφαίριση", r"\u05d8\u05e0\u05d9\u05e1"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|eishockey|hokej|jégkorong|nhl|lnh|chl|spengler\s*cup|euro\s+hockey\s+tour|world\s+juniors?|winter\s+classic|stadium\s+series)\b|хоккей|нхл"]),
    ("Pallamano", [r"\b(?:pallamano(?:tv)?|handball|handbal|handboll|h[åa]ndbold|hendboll|rukomet|k[ée]zilabda|h[áa]zen[áa]|h[áa]dzan[áa]|andebol|balonmano|hentbol|k[äa]sipall[o]?|rankinis|rokasbumba|ehf\s*euro|pi[łl]ka\s+r[ęe]czna)\b", PALLAMANO_IT_SUPERCOPPA_RE, r"гандбол|рукомет|χάντμπολ|χειροσφαίριση|\u05db\u05d3\u05d5\u05e8\u05d9\u05d3"]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby|serie\s*a\s*[eé]lite|the\s+rugby\s+channel|viadana|valorugby|rovigo|petrarca|colorno|mogliano|fiamme\s+oro|lyons\s+piacenza|parabiago|biella\s+rugby|rangers\s+vicenza)\b|ράγκμπι|регби"]),
    ("Boxe", [r"\b(?:boxe|boxing|boxeo|boxen|pugilato|pugilismo|boks|öklözés|πυγμαχία|matchroom|queensberry|top\s*rank|bare\s*knuckle|bkfc|title\s+fight|world\s+title|europeo\s+ebu|pesi\s+(?:massimi|medi|welter|leggeri|piuma|gallo|mosca|super)|heavyweight|welterweight|middleweight|lightweight|featherweight)\b", r"бокс\w*"]),
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Judo & Lotta", [r"\b(?:judo|ijf|lotta\s+(?:greco-?romana|libera|olimpica)|uww|olympic\s+wrestling|freestyle\s+wrestling|greco-?roman\s+wrestling)\b", r"\b(?:wrestling|lotta)\b(?=.*\b(?:uww|world\s+championship|european|mondiali|europei|olimp|grand\s+slam|grand\s+prix|masters|coppa\s+del\s+mondo)\b)", r"дзюдо|борьб\w*"]),
    ("Triathlon", [r"\b(?:triathlon|ironman|t100|world\s+triathlon|wtcs)\b"]),
    ("Vela", [r"\b(?:vela|sailing|sailgp|sail\s*gp|america'?s?\s*cup|louis\s+vuitton\s+cup|regat[ae]|regatta|segeln|voile|vend[ée]e\s+globe|ocean\s+race)\b"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|zwemmen|world\s+aquatics|úszás|natação|tuffi|diving|κολύμβηση)\b|плавание"]),
    ("Atletica", [r"\b(?:atletica|athletics|atletiek|atlétika|atletism|leichtathletik|diamond league|world\s+athletics|corsa\s+campestre|veldlopen|cross\s*country|europei\s+di\s+cross|στίβος)\b|легкая\s+атлетика"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|veldrijden|x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout|superprestige|exact\s+cross|ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|giro d'italia|tour de france|vuelta|ποδηλασία)\b|велоспорт"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b|бейсбол"]),
    ("Golf", [r"\b(?:golf|pga|dp\s+world\s+tour|lpga|liv\s+golf|ryder\s+cup|solheim\s+cup|presidents\s+cup|the\s+masters|masters\s+tournament)\b|гольф"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette|pikado)\b|снукер|дартс"]),
    ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b|гимнастика"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten|esgrima|escrime|szermierka|fioretto|sciabola|federscherma|fencing\s*tv|\bfie\b)\b", r"\b(?:spada|[eé]p[eé]e|foil|sabre)\b(?=.*\b(?:scherma|fencing|escrime|fie|coppa\s+del\s+mondo|world\s+cup|grand\s*prix|mondiali|europei|olimp|shanghai|plovdiv|cairo|orleans|tashkent|tbilisi|berne|bogota|fukuoka|doha)\b)", r"фехтование"]),
    ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Futsal", [r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala)\b", r"мини-?футбол"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bfutboll\w*\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\blabdar[úu]g[áa]s\b", r"\bfoci\b", r"\bfutbal\b", r"\bkopan[áa]\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b", r"\bsepak\s*bola\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bcopa da it[áa]lia\b", r"\bsupercoppa\b", r"\bchampions league\b", r"\bligue des champions\b", r"\buwcl\b", r"\beuropa league\b", r"\bligue europa\b", r"\bconference league\b", r"\bligue conf[eé]rence\b", r"\bnations league\b",
        r"\bscottish\s+premiership\b", r"\bchance\s+liga\b", r"\bfortuna\s+liga\b", r"\bsuper\s+league\s*2\b", r"\bintercontinental\s+cup\b", r"\bchallenger\s+cup\b",
        r"\bliga\s+prvaka\b", r"\bliga\s+[šs]ampiona\b", r"\be[uv]ropska\s+liga\b", r"\bkonferencijska\s+liga\b", r"\bliga\s+konferencija\b", r"\b(?:talijanska|italijanska|[šs]panska|[šs]panjolska|engleska|francuska|nema[čc]ka|njema[čc]ka)\s+liga\b",
        r"\b(?:mondiali\s+(?:di\s+calcio|fifa)|coppa\s+del\s+mondo\s+(?:di\s+)?calcio)\b", r"\beliminat[óo]rias\s+(?:da\s+copa|do\s+mundial|para\s+o\s+mundial|conmebol|uefa|fifa|euro)\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-pokal\b", r"\bdfb pokal\b", r"\bcopa da alemanha\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bcampeonato (?:ingl[êe]s|italiano|espanhol|franc[êe]s|alem[ãa]o|portugu[êe]s|holand[êe]s|turco|belga|argentino|uruguaio)\b", r"\bbrasileir[ãa]o\b", r"\bcopa do brasil\b", r"\bcopa argentina\b", r"\blibertadores\b", r"\bsul-americana\b", r"\bsudamericana\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bta[çc]a de portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bcopa do rei\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b", r"\bfifa\b",
        r"\b(?:celta|villarr?eal|sevilla|sevilha|siviglia|betis|osasuna|getafe|espanyol|mallorca|girona|rayo|alav[ée]s|levante|feyenoord|ajax|psv|az\s+alkmaar|twente|celtic|rangers|anderlecht|club\s+brugge|gent|gantoise|slavia\s+praga|sparta\s+praga)\b",
        r"футбол", r"фудбал", r"ποδόσφαιρο", r"\u05db\u05d3\u05d5\u05e8\u05d2\u05dc", r"\bапл\b", r"серия\s+а", r"ла\s+лига", r"бундеслига", r"лига\s+чемпионов", r"лига\s+европы", r"\bлч\b", r"\bле\b", r"\bлк\b",
    ]),
]

WINTER_VENUES = [
    ("3Tre", "Madonna di Campiglio"), ("3tre", "Madonna di Campiglio"), ("Campiglio", "Madonna di Campiglio"),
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

WRC_VENUES = [
    (r"\bmonte[\s-]*carlo\b|\bgap\b", "Rallye Monte-Carlo (Monaco/Francia)"),
    (r"\bsweden\b|\bsvezia\b|\bume[åa]\b", "Rally Sweden (Svezia)"),
    (r"\bsafari\b|\bkenya\b|\bnairobi\b|\bnaivasha\b", "Safari Rally Kenya (Kenya)"),
    (r"\bcroatia\b|\bcroazia\b|\brijeka\b|\bzagr[ae]b\b", "Croatia Rally (Croazia)"),
    (r"\bcanari\w*\b|\blas\s+palmas\b", "Rally Islas Canarias (Spagna)"),
    (r"\bportugal\b|\bportogallo\b|\bmatosinhos\b|\bporto\b", "Rally de Portugal (Portogallo)"),
    (r"\bjapan\b|\bgiappone\b|\btoyota\b|\baichi\b", "Rally Japan (Giappone)"),
    (r"\bacropolis\b|\bgreece\b|\bgrecia\b|\bloutraki\b|\blamia\b", "Acropolis Rally (Grecia)"),
    (r"\bestonia\b|\btartu\b", "Rally Estonia (Estonia)"),
    (r"\bfinland\w*\b|\bjyv[äa]skyl[äa]\b|\bsecto\b", "Rally Finland (Finlandia)"),
    (r"\bparaguay\b|\bencarnaci[óo]n\b", "Rally del Paraguay (Paraguay)"),
    (r"\bchile\b|\bcile\b|\bbiob[íi]o\b|\bconcepci[óo]n\b", "Rally Chile (Cile)"),
    (r"\bsardegna\b|\bsardinia\b|\balghero\b|\bolbia\b", "Rally Italia Sardegna (Italia)"),
    (r"\broma\b|\bitalia\b|\bitaly\b", "Rally d'Italia (Roma)"),
    (r"\bsaudi\b|\barabia\b|\bjeddah\b", "Rally Saudi Arabia (Arabia Saudita)"),
    (r"\bscotland\b|\bscozia\b|\baberdeen\b", "Rally Scotland (Scozia)"),
    (r"\brally\s+us\b|\bunited\s+states\b|\bknoxville\b|\btennessee\b", "Rally US (Stati Uniti)"),
    (r"\bcentral\s+europe|\bmitteleuropa|\bpassau\b", "Central European Rally (Germania/Austria/Rep. Ceca)"),
]

WRC_CALENDAR_2027 = [
    ((2027, 1, 20), (2027, 1, 25), "Rallye Monte-Carlo (Monaco/Francia)"),
    ((2027, 2, 17), (2027, 2, 22), "Rally Sweden (Svezia)"),
    ((2027, 3, 17), (2027, 3, 22), "Safari Rally Kenya (Kenya)"),
    ((2027, 4, 7), (2027, 4, 12), "Croatia Rally (Croazia)"),
    ((2027, 5, 5), (2027, 5, 10), "Rally Islas Canarias (Spagna)"),
    ((2027, 6, 2), (2027, 6, 7), "Rally Japan (Giappone)"),
    ((2027, 6, 23), (2027, 6, 28), "Acropolis Rally (Grecia)"),
    ((2027, 7, 7), (2027, 7, 12), "Rally d'Italia (Roma)"),
    ((2027, 7, 21), (2027, 7, 26), "Rally Estonia (Estonia)"),
    ((2027, 7, 28), (2027, 8, 2), "Rally Finland (Finlandia)"),
    ((2027, 8, 25), (2027, 8, 30), "Rally US (Stati Uniti)"),
    ((2027, 9, 29), (2027, 10, 4), "Rally Scotland (Scozia)"),
    ((2027, 10, 20), (2027, 10, 25), "Rally del Paraguay (Paraguay)"),
    ((2027, 11, 3), (2027, 11, 8), "Rally Chile (Cile)"),
    ((2027, 11, 24), (2027, 11, 29), "Rally Saudi Arabia (Arabia Saudita)"),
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
    (r"\b(?:24\s*(?:ore|h|hours?)\s+(?:di\s+|du\s+|of\s+)?)?le\s*mans\b", "24 Ore di Le Mans"),
    (r"\bindy\s*500\b|\bindianapolis\b", "Indianapolis"),
    (r"\bdakar\b", "Dakar"),
]

COMP_PATTERNS = [
    (r"\bufc\b", "UFC"),
    (r"\bmatchroom\b", "Matchroom Boxing"), (r"\bqueensberry\b", "Queensberry Boxing"), (r"\btop\s*rank\b", "Top Rank Boxing"),
    (r"\bbare\s*knuckle\b|\bbkfc\b", "BKFC"),
    (r"\bdressage\s+world\s+cup\b", "FEI Dressage World Cup"),
    (r"\b(?:jumping|salto\s+ostacoli)\s+world\s+cup\b", "FEI Jumping World Cup"),
    (r"\bfei\s+world\s+cup\b", "FEI World Cup"),
    (r"\bdivision\s*1\s+world\s+cup\b", "Division 1 World Cup"),
    (r"\b(?:kfc\s+)?(?:big\s*bash(?:\s+league)?|\bbbl\b(?!.*(?:berlin|hamburg|towers|ulm|bamberg|w[üu]rzburg|vechta|bonn|chemnitz)))\b", "Big Bash League"),
    (r"\bt20\s+world\s+cup\b", "ICC T20 World Cup"), (r"\bicc\b", "ICC Cricket"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+odi\b|\bone\s+day\s+international\b", "One Day International"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+test\b|\btest\s+(?:series|match|cricket)\b", "Test Series"),
    (r"\bbeach\s+pro\s+tour(?:\s+elite)?\b|\bitapema\b", "Beach Pro Tour Elite16"),
    (r"\bopen\s+bls(?:\s+de\s+limoges)?\b|\bwta\s*125\s+limoges\b", "WTA 125 Limoges • Open BLS"),
    (r"\beuropei(?:\s+di)?\s+(?:corsa\s+campestre|cross)\b|\beuropean\s+cross\s+country\b", "Europei di Cross 2026"),
    (r"\bdiamond\s+league\b", "Wanda Diamond League"),
    (r"\bx2o\s+badkamers|badkamers\s+trofee|\bazencross\b|\bloenhout\b", "Ciclocross • X2O Trofee"),
    (r"\b(?:coppa\s+del\s+mondo\s+di\s+)?ciclo[\s-]*cross\b|\bcyclo[\s-]*cross(?:\s+world\s+cup)?\b|\bcyklokros\b|\bveldrijden\b", "Coppa del Mondo di Ciclocross"),
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"), (r"\bunited\s+cup\b", "United Cup"),
    (r"\bnext\s+gen\s+atp\s+finals\b", "Next Gen ATP Finals"), (r"\batp\s+finals\b", "ATP Finals"), (r"\bwta\s+finals\b", "WTA Finals"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\b(?:the\s+masters|masters\s+tournament)\b", "The Masters"), (r"\bpga\s+championship\b", "PGA Championship"),
    (r"\b(?:the\s+open(?:\s+championship)?|british\s+open)\b", "The Open Championship"), (r"\bryder\s+cup\b", "Ryder Cup"),
    (r"\bsolheim\s+cup\b", "Solheim Cup"), (r"\bpresidents\s+cup\b", "Presidents Cup"),
    (r"\bpga\s+tour\b", "PGA Tour"), (r"\bdp\s+world\s+tour\b|\beuropean\s+tour\b", "DP World Tour"),
    (r"\blpga(?:\s+tour)?\b", "LPGA Tour"), (r"\bliv\s+golf\b", "LIV Golf"),
    (r"\bgrand\s+slam\s+of\s+curling\b", "Grand Slam of Curling"),
    (r"\bamerica'?s?\s*cup\b|\blouis\s+vuitton\s+cup\b", "America's Cup"), (r"\bsail\s*gp\b|\bsailgp\b", "SailGP"),
    (r"\bwtcs\b|\bworld\s+triathlon\b", "World Triathlon (WTCS)"), (r"\bt100\b", "T100 Triathlon"), (r"\bironman\b", "Ironman"),
    (r"\bbwf\s+world\s+tour\b|\ball\s+england\b", "BWF World Tour"),
    (r"\bwtt\s+grand\s+smash\b|\bgrand\s+smash\b", "WTT Grand Smash"), (r"\bwtt\s+champions\b", "WTT Champions"),
    (r"\bwtt\s+finals\b", "WTT Finals"), (r"\bwtt\s+star\s+contender\b", "WTT Star Contender"), (r"\bwtt\b", "WTT Table Tennis"),
    (r"\bijf\s+grand\s+slam\b", "IJF Grand Slam"), (r"\bijf\s+grand\s+prix\b", "IJF Grand Prix"), (r"\bijf\b", "IJF Judo"), (r"\buww\b", "UWW Lotta"),
    (r"\bisu\s+(?:speed\s+skating|short\s+track|figure\s+skating)?\s*world\s*cup\b|\b(?:speed\s+skating|short\s+track|ski|alpine|biathlon|snowboard|freestyle|luge|bobsleigh|skeleton|fencing|issf|shooting)\s+world\s+cup\b", "Coppa del Mondo"),
    (r"\b(?:mondiali|world\s+cup|copa\s+(?:del\s+)?mundo|coppa\s+del\s+mondo|cto\.?\s*mundo)[^.\n]{0,30}(?:under\s*17|u-?17|sub[-\s]?17)|\bfifa\s+u-?17\b", "Mondiali Under 17"),
    (HOCKEY_U20_ALLOW_RE, "Mondiali Hockey U20"),
    (r"\b(?:mondiali|world\s+cup|coppa\s+del\s+mondo)[^.\n]{0,30}(?:under\s*20|u-?20|sub[-\s]?20)|\bfifa\s+u-?20\b", "Mondiali Under 20"),
    (r"\b(?:champions\s+hockey\s+league|\bchl\b|hokejov[áa]\s+liga\s+mistr[ůu]|j[ée]gkorong\s*bl)\b", "Champions Hockey League"),
    (r"\bspengler\s*cup\b|\bcoupe\s+spengler\b", "Spengler Cup"),
    (r"\beuro\s+hockey\s+tour\b|\bkarjala\s*cup\b|\bswiss\s+ice\s+hockey\s+games\b|\bswedish\s+hockey\s+games\b", "Euro Hockey Tour"),
    (r"\bfivb[^.\n]{0,25}(?:club\s+world|kul[üu]pler)|\bclub\s+world\s+championship|\bmundial\s+(?:de\s+)?clubes|\bmondiale\s+per\s+club|\bms\s+klub[ůou]v?\b|\b(?:kad[ıi]nlar\s+)?d[üu]nya\s+kul[üu]pler\s+[şs]ampiyonas[ıi]\b", "Mondiale per Club"),
    (r"\bfiba\s+europe\s+cup\b", "FIBA Europe Cup"),
    (r"\bbasketball\s+champions\s+league\b|\bfiba\s+champions\s+league\b|\bbcl\b", "Basketball Champions League"),
    (r"\bmarch\s+madness\b|\b(?:ncaa|college)\s+basket\w*|\bncaab\b|\bncaaw\b", "NCAA Basket"),
    (r"\buefa\s+futsal\s+champions\b|\bfutsal\s+champions\b", "UEFA Futsal Champions League"),
    (r"\bcev\s+cup\b|\bcoppa\s+cev\b|\bpuchar\s+cev\b|\bpokal\s+cev\b", "CEV Cup"),
    (r"\bcev\s+challenge\s+cup\b", "CEV Challenge Cup"),
    (r"\beuropa\s+(?:e|and|&)\s+conference\s+league\b", "Europa & Conference League"),
    (r"\b(?:uwcl|women'?s?\s+champions\s+league|uefa\s+women'?s?\s+champions\s+league|champions\s+league\s+(?:femminil[ei]|women|f[ée]minin[eo]?|frauen))\b", "Champions League Femminile"),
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
    (r"\bserie\s*a\s*(?:women|femminil[ei]|ebay)\b", "Serie A Femminile"),
    (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"), (r"\bserie\s*a1?\s+maschile\b", "SuperLega"), (r"\bsuper\s*lega\b", "SuperLega"), (r"\bserie\s*b(?:kt)?\b", "Serie BKT"),
    (r"\bcoppa\s+italia\s+femminile\b", "Coppa Italia Femminile"),
    (r"\bserie\s*a\b|\bcampeonato\s+italiano\b|\b(?:talijanska|italijanska|talianska)\s+liga\b|\bliga\s+w[łl]oska\b|серия\s+а|campionatul\s+italiei", "Serie A"),
    (r"\bcoppa\s+italia\b|\bcopa\s+da\s+it[áa]lia\b|\bkup\s+italije\b|кубок\s+италии", "Coppa Italia"), (r"\bsupercoppa\b", "Supercoppa"),
    (r"\bbundesliga\b|\bcampeonato\s+alem[ãa]o\b|\b(?:nema[čc]ka|njema[čc]ka|nemeck[áa])\s+liga\b|бундеслига\w*", "Bundesliga"), (r"\bdfb[-\s]*pokal\b|\bcopa\s+da\s+alemanha\b|\bkup\s+nema[čc]ke\b", "Coppa di Germania"),
    (r"\bla\s*liga\b|\bcampeonato\s+espanhol\b|\b(?:[šs]pan(?:sk|jolsk)a|[šs]panielska)\s+liga\b|\bliga\s+hiszpa[ńn]ska\b|ла\s+лига\w*", "LaLiga"),
    (r"\b(?:egyptian\s+premier|nile\s+league)\b", "Egyptian Premier League"),
    (r"\bpremier\s+league\b|\bcampeonato\s+ingl[êe]s\b|\b(?:engleska|anglick[áa])\s+liga\b|\bliga\s+angielska\b|\bапл\b|чемпионат\s+англии", "Premier League"),
    (r"\bfa\s+cup\b|\bfa\s+kup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"), (r"\bcopa\s+del\s+rey\b|\bcopa\s+do\s+rei\b|\bkup\s+(?:kralja|[šs]panije)\b|кубок\s+испании", "Coppa del Re"),
    (r"\bligue\s*1\b|\bcampeonato\s+franc[êe]s\b|\b(?:francuska|franc[úu]zska)\s+liga\b|\bliga\s+francuska\b|лига\s+1", "Ligue 1"), (r"\bcoupe\s+de\s+france\b|\bcopa\s+da\s+fran[çc]a\b|\bkup\s+francuske\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b|\bcampeonato\s+portugu[êe]s\b", "Liga Portugal"), (r"\bta[çc]a\s+de\s+portugal\b", "Coppa di Portogallo"),
    (r"\beredivisie\b|\bcampeonato\s+holand[êe]s\b", "Eredivisie"), (r"\bknvb\s+(?:beker|cup)\b", "Coppa d'Olanda"),
    (r"\bjupiler\b|\bcampeonato\s+belga\b", "Campionato Belga"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b|\bcampeonato\s+turco\b", "Campionato Turco"), (r"\b(?:ziraat\s+)?t[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\bliga\s+profesional\b|\bcampionato\s+argentino\b|\bcampeonato\s+argentino\b", "Campionato Argentino"), (r"\bcopa\s+argentina\b", "Coppa d'Argentina"),
    (r"\bbrasileir[ãa]o\b", "Brasileirão"), (r"\bcopa\s+do\s+brasil\b", "Coppa del Brasile"),
    (r"\blibertadores\b|кубок\s+либертадорес", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bqualificazioni\s+mondial\w*|\beliminatorias?\b|\bworld\s+cup\s+qual\w*", "Qualificazioni Mondiali"),
    (r"\b(?:fifa\s+)?(?:intercontinental\s+cup|challenger\s+cup|derby\s+of\s+the\s+americas)\b", "FIFA Intercontinental Cup"),
    (r"\bformula\s*e\b|\be-?prix\b", "Formula E"), (r"\bformula\s*1\b|\bf1\b|формула[\s-]?1", "Formula 1"),
    (r"\bformula\s*2\b|\bf2\b|fia\s+f2", "Formula 2"),
    (r"\bwec\b|\bworld\s+endurance\b|\b24\s*(?:ore|h|hours?)\s+(?:di\s+|du\s+|of\s+)?le\s*mans\b", "WEC • 24 Ore di Le Mans"),
    (r"\bindycar\b|\bindy\s*500\b", "IndyCar"), (r"\bwrc\b|\bworld\s+rally\b", "WRC Rally"), (r"\bdakar\b", "Dakar"),
    (r"\bmotogp\b|мотогп", "MotoGP"), (r"\bmoto\s*2\b", "Moto2"), (r"\bmoto\s*3\b", "Moto3"), (r"\bsuperbike\b|\bwsbk\b", "Superbike"),
    (r"\bnfl\b|нфл", "NFL"), (r"\bnba\b|нба", "NBA"), (r"\b(?:nhl|lnh)\b|нхл", "NHL"),
    (r"\beurolega\b|\beuroleague\b|\bevroliga\b|\b(?:thy\s+)?avrupa\s+ligi\b|евролига", "Eurolega"), (r"\beurocup\b", "Eurocup"),
    (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:ehf\s+euro|handball-?em|h[åa]ndbold-?em|ep\s+(?:u\s+)?rukomet\w*|evropsko\s+prvenstvo|europsko\s+prvenstvo|european\s+(?:women'?s\s+|men'?s\s+)?handball\s+championship|european\s+championships?|campionati\s+europei|europei|campeonato\s+(?:de\s+)?europa|mistrzostwa\s+europy)\b", "Europei"),
    (r"\b(?:ihf\s+world|world\s+championships?|mondiali|campionati\s+(?:del\s+)?mondo|campionat[io]\s+mondial[ei]|mundial|svjetsko\s+prvenstvo|svetsko\s+prvenstvo)\b", "Mondiali"),
    (r"\bчемпионат\s+азии\b", "Campionati Asiatici"),
    (r"\b(?:coppa\s+del\s+mondo|weltcup|coupe\s+du\s+monde|world\s+cup)\b|кубок\s+мира|puchar\s+[śs]wiata|pucharu\s+[śs]wiata|sv[ěe]tov[ýy]\s+poh[áa]r", "Coppa del Mondo"),
]
def _exp_map(groups):
    return {k: v for v, ks in groups.items() for k in ks}


SPONSOR_STRIP_RE = re.compile(
    r"\b(?:umana\s+reyer|reyer|bertram|derthona\s+basket|dolomiti\s+energia|ea7\s+emporio\s+armani|emporio\s+armani|"
    r"virtus\s+(?:olidata|segafredo)|germani|pallacanestro\s+reggiana|unahotels|banco\s+di\s+sardegna|openjobmetis|"
    r"estra|vanoli(?:\s+basket)?|nutribullet|givova|acqua\s+s\.?\s*bernardo|"
    r"cucine\s+lube|lube\s+j\.?p\.?\s*myn[èe]|itas|sir\s+susa(?:\s+vim|\s+scai)?|valsa\s+group|gas\s+sales(?:\s+bluenergy)?|"
    r"numia\s+vero\s+volley|vero\s+volley|allianz|prosecco\s+doc\s+imoco|imoco|savino\s+del\s+bene|igor\s+gorgonzola|"
    r"reale\s+mutua\s+fenera|eurotek\s+uyba|uyba|honda\s+olivero|megabox|choruslife|omag(?:-?mt)?|"
    r"femi[\s-]*cz|sitav|petrarca\s+rugby|proger|teamnetwork|"
    r"kosner|td\s+systems|cazoo|morabanc|hiopos|leyma|casademont|fiatc|unicaja|lenovo|dreamland|"
    r"ldlc|fenerbahce\s+beko|beko|tarkin|anadolu\s+efes\s+istanbul|panathinaikos\s+aktor|aktor|olympiacos\s+sfp|"
    r"crvena\s+zvezda\s+meridianbet|meridianbet|partizan\s+mozzart\s+bet|mozzart\s+bet|hapoel\s+ibi|maccabi\s+(?:rapyd|playtika)|"
    r"besiktas\s+(?:fuzul|gain|fibabanka)|fibabanka|fuzul|7bet|u-?bt|wks|hdi\s+sigorta|dynavit|peron|sk\s+istanbul|"
    r"aluron\s+cmc|bogdanka\s+luk|asseco|jastrz[ęe]bski\s+w[ęe]giel|ratiopharm|telekom\s+baskets|brose|niners)\b",
    re.I,
)

_SQUADRE_RAW = {
    "Germania": ["germany", "deutschland", "allemagne", "alemanha", "alemania", "německo", "nemecko", "niemcy", "germania", "nemačka", "nemacka", "njemačka", "njemacka", "γερμανία", "németország", "tyskland"],
    "Capo Verde": ["zöld-foki-szigetek", "zöld-foki szigetek", "zold-foki", "cape verde", "cabo verde"],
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
    "Galles": ["wales", "vels"], "Irlanda": ["ireland", "irland", "irlandia", "irska", "ire"],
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
    "Egitto": ["egypt", "egipat", "ägypten", "egipto", "égypte"], "Tunisia": ["tunisia", "tunis", "tunisie", "tunesien"], "Algeria": ["algeria", "algéria", "alžir", "alzir", "algérie"],
    "Argentina": ["argentína", "argentina"],
    "Angola": ["angola"], "Brasile": ["brazil", "brasil", "brasilien", "brésil", "vrazilia"], "Stati Uniti": ["united states", "usa", "etats-unis", "etats unis", "états-unis", "sad"],
    "Messico": ["mexico", "méxico", "meksiko"], "Giamaica": ["jamaica"], "Giappone": ["japan", "japão"], "Corea del Sud": ["south korea", "južna koreja", "juzna koreja"],
    "Cina": ["china", "kina"], "Gran Bretagna": ["great britain", "velika britanija"], "Sudafrica": ["sa", "rsa", "south africa", "južna afrika"],
    "Bangladesh": ["ban"], "India": ["ind"], "Australia": ["aus"], "Nuova Zelanda": ["nz", "nzl", "new zealand", "novi zeland"],
    "Pakistan": ["pak"], "Sri Lanka": ["sl"], "West Indies": ["wi"], "Afghanistan": ["afg"], "Zimbabwe": ["zim"], "Emirati Arabi Uniti": ["uae", "united arab emirates", "emirati arabi"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "fc bayern münchen", "bayern de munique", "b. munique", "munique", "bajern", "fcb", "fc bayern basketball"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "bayer leverkusen", "b04"], "Schalke 04": ["s04", "fc schalke 04", "schalke 04", "schalke", "šalke 04"],
    "Lipsia": ["rb leipzig", "rb lipsk", "rbl", "lajpcig"], "Stoccarda": ["vfb stuttgart", "estugarda", "štutgart"], "Borussia Dortmund": ["bvb", "borusija dortmund"],
    "Eintracht Francoforte": ["eintracht frankfurt", "ajntraht", "sge"], "Colonia": ["1. fc köln", "1. fc koln", "fc cologne", "keln", "koe"],
    "Friburgo": ["sc freiburg", "frajburg", "scf", "fribourg-gotteron"], "Magonza": ["1. fsv mainz 05", "fsv mainz 05", "mainz 05", "mainz", "majnc", "m05"],
    "Werder Brema": ["sv werder bremen", "werder bremen", "svw"], "Union Berlino": ["1. fc union berlin", "union berlin", "fcu"],
    "Borussia M'gladbach": ["borussia mönchengladbach", "borussia monchengladbach", "bmg"], "Augusta": ["fc augsburg", "fca"], "Amburgo": ["hamburger sv", "hamburg sv", "hsv"],
    "St. Pauli": ["fc st. pauli"], "Paderborn": ["sc paderborn", "sc paderborn 07", "paderborn 07", "scp"], "ALBA Berlino": ["alba berlin", "berlin albatrosse"],
    "Gummersbach": ["gummerbasch", "gummersbach"], "Ümraniyespor": ["uemraniyespor", "umraniyespor", "ümraniyespor"],
    "Pro Recco": ["pro recco waterpolo", "pro recco"], "AN Brescia": ["an brescia"],
    "Coretec Oostende": ["coretec oostende", "filou oostende", "bc oostende"], "Gəncə BC": ["gence bc", "gəncə bc", "ganja bc"],
    "BC Vienna": ["bc vienna", "vienna basket"],
    "Nitra Blue Wings": ["nitra blue wings", "blue wings nitra"],
    "Landau Lions": ["landau lions"],
    "Lokomotiv Plovdiv": ["lokomotiv plovdiv"],
    "Consolini": ["consolini", "omag consolini", "omag-mt san giovanni", "san giovanni in marignano"],
    "ChorusLife Bergamo": ["choruslife bergamo", "volley bergamo"],
    "Cassano Magnago": ["cassano magnago", "proger cassano magnago"], "Albatro Siracusa": ["albatro siracusa", "teamnetwork albatro"],
    "Barcellona": ["fc barcelona", "barcelona", "barca", "barça", "barselona", "fc barcelona basquet"], "Real Madrid": ["real madryt", "real madryt cf", "real madrid baloncesto"],
    "Real Zaragoza": ["real zaragoza", "zaragoza", "saragozza", "real saragosa"], "Real Sociedad": ["real sociedad", "real sosijedad"],
    "Alavés": ["deportivo alavés", "deportivo alaves", "alavés", "alaves"], "Atlético Madrid": ["atlético madrid", "atletico madrid", "atlético de madrid", "atletico de madrid", "at. madrid", "atletiko madrid"],
    "Siviglia": ["sevilla fc", "sevilla", "sevilha", "sevilja", "sevili"], "Athletic Bilbao": ["athletic club", "ath. bilbao", "athletic bilbao", "atletik bilbao", "bilbao"],
    "Betis Siviglia": ["real betis", "betis séville", "betis seville"], "Celta Vigo": ["rc celta", "selta", "celta de vigo", "thelta"], "Villarreal": ["villareal", "villarreal cf", "viljareal"],
    "Getafe": ["hetafe"], "Maiorca": ["rcd mallorca", "mallorca"], "Valencia": ["valensiya", "valencia basket", "valensija"], "Andorra": ["morabanc andorra", "bc andorra"],
    "Girona": ["basquet girona", "fiatc girona", "đirona"], "Coruña": ["leyma coruña", "leyma coruna"], "Lleida": ["força lleida", "forca lleida", "icg força lleida"],
    "Tenerife": ["lenovo tenerife", "tenerifi"], "Antwerp Giants": ["antwerp giants", "adverp tzaiads"], "Cibona": ["cibona", "tsibona"], "Bamberg": ["bamberg", "baberg"],
    "PSG": ["paris saint-germain", "paris sg", "paris saint - germain", "paris-sg", "psž"], "Paris": ["paris basketball", "pariz"],
    "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille", "marselha", "olympique marsylia", "marsej"], "Lione": ["olympique lyonnais", "lyon", "lion", "lyon rugby", "lou rugby"],
    "Strasburgo": ["rc strasbourg alsace", "strasbourg", "strazbur"], "Nizza": ["ogc nice", "nice", "nica"], "Lilla": ["losc lille", "lille", "losc", "lil"],
    "Tolosa": ["toulouse fc", "toulouse", "tuluz", "stade toulousain"], "Tolone": ["rc toulon", "toulon"], "Auxerre": ["aj auxerre", "auxerre"],
    "Gent": ["la gantoise", "kaa gent", "k.a.a. gent", "gantoise", "gent", "γάνδη"],
    "ASVEL Lyon-Villeurbanne": ["asvel", "ldlc asvel", "asvel lyon-villeurbanne", "asvel lyon villeurbanne", "asvel lyon", "ldlc asvel villeurbanne"],
    "Salon Vilpas": ["salon vilpas", "vilpas", "vilpas vikings", "salon vilpas vikings", "σαλόν βίλπας", "σαλον βιλπας"], "AEK": ["aek", "aek athens", "aek bc", "aek betsson", "aek betsson bc", "αεκ"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale", "inter milano"], "Milan": ["ac milan"], "Roma": ["as roma"],
    "Napoli": ["ssc napoli", "naples", "napoli basket", "gevi napoli"], "Lazio": ["ss lazio", "lacio"], "Fiorentina": ["acf fiorentina"],
    "Verona": ["hellas verona", "rana verona"], "Parma": ["parma calcio 1913"], "Lecce": ["us lecce", "leče"], "Bologna": ["bologna fc", "bolonja"],
    "Genoa": ["genoa cfc", "genoa 1893", "janov", "đenova"], "Torino": ["torino fc", "ac torino", "fc torino"], "Juventus": ["juventus torino", "fc juventus"],
    "Venezia": ["venetsiya", "venezia fc", "venecija", "reyer venezia", "umana reyer venezia"], "Como": ["como 1907", "côme", "komo"], "Cremonese": ["us cremonese", "kremoneze"],
    "Udinese": ["udinese calcio", "udineze"], "Cagliari": ["cagliari calcio", "kaljari"], "Atalanta": ["atalanta bc"],
    "Virtus Bologna": ["virtus olidata bologna", "virtus segafredo bologna", "virtus pallacanestro bologna"],
    "Olimpia Milano": ["ea7 emporio armani milan", "armani milano", "olimpia milano", "ea7 emporio armani milano"],
    "Brescia": ["germani brescia", "pallacanestro brescia"], "Reggio Emilia": ["pallacanestro reggiana", "unahotels reggio emilia", "reggiana"],
    "Sassari": ["dinamo sassari", "banco di sardegna sassari"], "Varese": ["pallacanestro varese", "openjobmetis varese"], "Trieste": ["pallacanestro trieste"],
    "Cremona": ["vanoli cremona", "vanoli basket cremona"], "Pistoia": ["estra pistoia", "pistoia basket"], "Treviso": ["treviso basket", "nutribullet treviso"],
    "Scafati": ["givova scafati", "scafati basket"], "Cantù": ["pallacanestro cantù", "acqua s.bernardo cantù"],
    "Sporting Lisbona": ["sporting cp", "sporting club portugal", "sporting lisboa", "sporting lisbona lisavonas"], "Benfica": ["sl benfica", "benfika"], "Porto": ["fc porto"], "Estoril": ["estoril praia"],
    "Académico de Viseu": ["académico viseu", "academico viseu", "academico de viseu", "akademiko de viseou"], "Vitória Guimarães": ["vitória guimarães", "vitoria guimaraes", "vitória de guimarães", "vitoria de guimaraes", "vitória sc", "vitoria sc"],
    "Union St.-Gilloise": ["union st.-gilloise", "union st. gilloise", "union saint-gilloise", "les saint-gillois", "les saint gillois", "royale union saint-gilloise"],
    "Sint-Truiden": ["saint-trond", "st. truiden", "sint-truidense"], "Ajax": ["afc ajax", "ajax amsterdam", "ajax amterdam", "ajaks"], "PSV": ["psv eindhoven"], "Feyenoord": ["feyenoord rotterdam", "fejenord"],
    "Copenaghen": ["f.c. københavn", "fc kobenhavn", "københavn"], "Stella Rossa": ["crvena zvezda", "red star belgrade", "crvena zvezda meridianbet", "crvena zvezda meridianbet belgrade", "kk crvena zvezda"],
    "Partizan": ["partizan mozzart bet belgrade", "partizan belgrade", "kk partizan"], "Slavia Praga": ["sk slavia praha", "slavia praha"],
    "Sparta Praga": ["ac sparta praha", "sparta praha", "hc sparta praha"], "Dinamo Zagabria": ["gnk dinamo zagreb", "dinamo zagreb"],
    "Dinamo Bucarest": ["dinamo bucaresti", "dinamo bucurești", "dinamo bucuresti", "cs dinamo bucuresti"], "Shakhtar Donetsk": ["szachtar donieck", "sahtior donetk", "sahtar", "chakhtior donetsk", "sachtar donetsk"],
    "Slovan Bratislava": ["slovan bratysława", "slovan"], "Galatasaray": ["galatasaray madeş", "galatasaray hdi sigorta", "galatasaraj"],
    "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor", "panathinaikos aktor athens", "panatinaikos"], "Olympiacos": ["olympiacos piraeus", "olympiacos s.f.p", "olympiacos sfp", "olimpijakos", "olympiacos bc"],
    "Anadolu Efes": ["anadolu efes istanbul", "anadolu efes", "anadoloy efes", "anadolou efes", "efes"], "Türk Telekom": ["turk telekom ankara", "türk telekom ankara", "turk telekom", "tourk telekom", "türk telekom"],
    "Fenerbahçe": ["fenerbahce tarkin istanbul", "fenerbahce beko istanbul", "fenerbahce beko", "fenerbahce", "fenerbahçe", "fenerbahče", "fenerbachtse"],
    "Bahçeşehir": ["bahcesehir", "bahçeşehir", "bachtsesechir"],
    "Hibernian": ["hibernian", "chibernian"], "Rangers": ["rangers", "rangers fc", "reidzers"], "Hearts": ["hearts", "heart of midlothian", "charts"], "Aberdeen": ["aberdeen", "aberdin"],
    "Hapoel Tel Aviv": ["hapoel ibi tel aviv", "l'hapoël tel-aviv", "hapoel tel-aviv", "hapoel tel aviv"],
    "Maccabi Tel Aviv": ["maccabi rapyd tel aviv", "maccabi playtika tel aviv", "maccabi tel-aviv", "maccabi tel aviv", "makabi tel aviv"],
    "Dubai Basketball": ["bc dubai", "dubai bc", "dubai basketball"], "Besiktas": ["besiktas fuzul", "besiktas gain", "besiktas fibabanka", "besiktas", "bešiktaš"],
    "Tottenham": ["tottenham hotspur", "totenhem"], "Wolverhampton": ["wolverhampton wanderers", "vulverhempton"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd", "mančester junajted"], "Manchester City": ["man. city", "man city", "mančester siti"],
    "Newcastle": ["newcastle united", "njukasl"], "West Ham": ["west ham united", "vest hem"], "Brighton": ["brighton & hove albion", "brajton"], "Bournemouth": ["afc bournemouth", "bornmut"],
    "St. Louis Blues": ["st. louis blues"], "ZSC Lions Zurigo": ["zsc lions"], "Losanna": ["lausanne hc"], "Lugano": ["hc lugano"], "Zugo": ["ev zug"], "Berna": ["sc bern"], "Ginevra Servette": ["geneve-servette"],
    "Eisbären Berlino": ["eisbaren berlin"], "Red Bull Monaco": ["red bull munich"], "Red Bull Salisburgo": ["red bull salzburg"],
    "Klagenfurt": ["ec kac"], "Pardubice": ["hc dynamo pardubice"], "Kometa Brno": ["kometa brno"], "Třinec": ["ocelari trinec"],
    "Frölunda": ["frolunda"], "Luleå": ["lulea"], "Färjestad": ["farjestad"], "Füchse Berlino": ["fusche berlino", "fuchse berlino", "füsche berlino"],
    "Atletico Paso": ["atl. paso", "atl paso"], "Zebre": ["zebre parma"], "Benetton Treviso": ["benetton rugby", "benetton"],
    "Petrarca Padova": ["petrarca rugby", "petrarca padova", "petrarca"], "Rugby Rovigo": ["femi cz rugby rovigo", "femi-cz rugby rovigo", "femi cz rovigo", "rugby rovigo", "rovigo"],
    "Rugby Viadana": ["rugby viadana 1970", "rugby viadana", "viadana"], "Valorugby Emilia": ["valorugby emilia", "valorugby"], "Fiamme Oro": ["fiamme oro rugby", "fiamme oro"],
    "Rugby Colorno": ["rugby colorno", "colorno"], "Mogliano Veneto": ["mogliano veneto rugby", "mogliano"], "Lyons Piacenza": ["sitav rugby lyons", "sitav lyons", "lyons piacenza"],
    "Rangers Vicenza": ["rangers rugby vicenza", "rangers vicenza", "vicenza"], "Biella Rugby": ["biella rugby", "biella"], "Rugby Parabiago": ["rugby parabiago", "parabiago"],
    "Bordeaux-Bègles": ["ubb", "union bordeaux-bègles", "bordeaux begles", "bordeaux-bègles"], "Stormers": ["dhl stormers", "stormers"], "Pau": ["section paloise", "pau"],
    "Stade Français": ["stade francais paris", "stade francais", "stade français"], "Tortona": ["derthona", "bertram derthona", "bertram derthona tortona", "derthona tortona"],
    "Civitanova": ["cucine lube civitanova", "lube civitanova", "lube j.p. myne civitanova", "lube j.p. mynè civitanova", "lube"],
    "Trento": ["itas trentino", "trentino", "trentino itas", "dolomiti energia trentino", "aquila basket trento"],
    "Milano": ["numia vero volley milano", "vero volley milano", "allianz milano"], "Conegliano": ["prosecco doc imoco conegliano", "imoco conegliano"], "Scandicci": ["savino del bene scandicci"],
    "Novara": ["igor gorgonzola novara"], "Busto Arsizio": ["eurotek uyba busto arsizio", "uyba busto arsizio"], "Chieri": ["reale mutua fenera chieri", "fenera chieri"],
    "Cuneo": ["honda olivero cuneo", "granda volley cuneo"], "Vallefoglia": ["megabox vallefoglia"],
    "Perugia": ["sir susa vim perugia", "sir susa scai perugia"], "Modena": ["valsa group modena"], "Piacenza": ["gas sales bluenergy piacenza", "gas sales piacenza"],
    "OK Štip": ["stip", "štip", "ok stip", "ok štip", "ok stip ugd", "ok štip ugd"], "Eczacıbaşı": ["ezcacibasi peron istanbul", "eczacibasi peron istanbul", "eczacibasi dynavit", "eczacıbaşı", "eczacibasi"],
    "VakıfBank": ["vakifbank", "vakifbank sk istanbul", "vakıfbank"], "Al Ahly": ["eal ahly", "al-ahly", "al ahly sc"], "Alianza Lima": ["club alianza", "alianza lima"],
    "SESI Bauru": ["sesi volei bauru", "sesi bauru", "bauru"], "Zhetysu": ["žetysu vc taldykorgan", "zhetysu vc taldykorgan", "žetysu", "zhetysu"], "Karlovarsko": ["vk čez karlovarsko", "vk cez karlovarsko"],
    "Lietkabelis": ["7bet-lietkabelis panevezys", "7bet lietkabelis", "lietkabelis panevezys", "lietkabelis"], "Slask Wroclaw": ["wks slask wroclaw", "slask wroclaw", "śląsk wrocław"],
    "Cluj-Napoca": ["u-bt cluj-napoca", "u bt cluj napoca", "cluj-napoca", "cluj"], "Baskonia": ["baskonia", "saski baskonia", "cazoo baskonia", "td systems baskonia", "kosner baskonia vitoria-gasteiz", "baskonia vitoria-gasteiz"],
    "Zalgiris": ["zalgiris", "žalgiris", "zalgiris kaunas", "žalgiris kaunas"], "PAOK": ["paok f&u", "paok mateco", "paok saloniki"], "AE Larisa": ["ael", "ael larissa", "larisa", "ae larisa"],
    "Apollon Kalamarias": ["apollon kalamaria"],
}
SQUADRE_IT = _exp_map(_SQUADRE_RAW)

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
CRICKET_TEAMS_IT = {
    "sa": "Sudafrica", "rsa": "Sudafrica", "ban": "Bangladesh", "eng": "Inghilterra", "aus": "Australia", "ind": "India",
    "nz": "Nuova Zelanda", "nzl": "Nuova Zelanda", "pak": "Pakistan", "sl": "Sri Lanka", "wi": "West Indies", "afg": "Afghanistan",
    "zim": "Zimbabwe", "ire": "Irlanda", "sco": "Scozia", "ned": "Olanda", "nam": "Namibia", "nep": "Nepal", "usa": "Stati Uniti",
    "uae": "Emirati Arabi Uniti", "ita": "Italia", "kuw": "Kuwait", "uga": "Uganda", "can": "Canada",
}

DUTCH_PHRASES_IT = [
    (r"\b(?:sporza|rechtstreeks|live)\s*:\s*", ""),
    (r"\bx2o\s+badkamers\s+trofee\b", "X2O Trofee (Ciclocross)"),
    (r"\bwk\s+darts\b", "Mondiali PDC Darts"),
    (r"\bveldrijden\b", "Ciclocross"),
    (r"\bwielrennen\b", "Ciclismo"),
    (r"\bveldlopen\b", "Corsa campestre"),
    (r"\bvoetbal\b", "Calcio"),
    (r"\bzaalvoetbal\b", "Futsal"),
    (r"\bbasketbal\b", "Basket"),
    (r"\bvolleybal\b", "Pallavolo"),
    (r"\bhandbal\b", "Pallamano"),
    (r"\bzwemmen\b", "Nuoto"),
    (r"\bschaatsen\b", "Pattinaggio"),
    (r"\batletiek\b", "Atletica"),
    (r"\bvrouwen\b|\bdames\b", "Donne"),
    (r"\bmannen\b|\bheren\b", "Uomini"),
    (r"\bkwartfinale\b", "Quarti di finale"),
    (r"\bhalve\s+finale\b", "Semifinale"),
    (r"\bherhaling\w*\b", "Replica"),
    (r"\bsamenvatting\b", "Sintesi"),
]

GRE_PHRASES_IT = [
    (r"\(\s*[\u0396\u03b6\u0395\u03b5]\s*\)", ""),
    (r"\b(?:ζωντανά|ζωντανα|ζωντανή\s+μετάδοση|απευθείας(?:\s+μετάδοση)?|μαγνητοσκόπηση|αγώνας)\b", ""),
    (r"\b(?:επαν[άα]ληψη|αρχε[ίι]ο)\b", "Replica"),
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
    (r"\bβραζιλ[ίι]α\b", "Brasile"),
    (r"\bσαλ[όο]ν\s+β[ίι]λπας\b", "Salon Vilpas"), (r"\bγ[άα]νδη\b", "Gent"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"), (r"\bαεκ\b", "AEK"), (r"\bπαοκ\b", "PAOK"),
    (r"\bαπόλλων\s+καλαμαριάς\b", "Apollon Kalamarias"), (r"\bαελ\b", "AE Larisa"), (r"\bπανιώνιος\b", "Panionios"),
    (r"\bελλάς\s+σύρου\b", "Ellas Syrou"), (r"\bηρακλής\b", "Iraklis"), (r"\bκαλαμάτα\b", "Kalamata"), (r"\bμίλων\b", "Milon"),
    (r"\bφοίνικας\s+σύρου\b", "Foinikas Syrou"), (r"\bκηφισιά\b", "Kifisia"), (r"\bπεριστέρι\b", "Peristeri"), (r"\bπρομηθέας\b", "Promitheas"), (r"\bάρης\b", "Aris"),
    (r"\bαναντολ[ούο]υ?\s+εφ[έε]ς\b", "Anadolu Efes"), (r"\bτουρκ\s+τ[έε]λεκομ\b", "Türk Telekom"), (r"\bφενερμπαχτσ[έε]\b", "Fenerbahçe"), (r"\bγαλατασαρ[άα][ϊι]\b", "Galatasaray"),
    (r"\bμπαχτσεσεχ[ίι]ρ\b", "Bahçeşehir"), (r"\bντεν[ίι]ζλι\b", "Merkezefendi"),
    (r"\bαντβ[έε]ρπ\s+τζ[άα]ιαντς\b", "Antwerp Giants"), (r"\bτσιμπ[όο]να\b", "Cibona"), (r"\bμπ[άα]μπεργκ\b", "Bamberg"),
    (r"\bχιμπ[έε]ρνιαν\b", "Hibernian"), (r"\bρ[έε][ϊι]ντζερς\b", "Rangers"), (r"\bαμπερντ[ίι]ν\b", "Aberdeen"), (r"\bχαρτς\b", "Hearts"),
    (r"\bσαχτ[άα]ρ\s+ντ[όο]νετσκ\b", "Shakhtar Donetsk"), (r"\bθ[έε]λτα\b", "Celta Vigo"),
    (r"\bντεπορτ[ίι]βο\s+λα\s+κορο[ύυ]νια\b", "Deportivo La Coruña"), (r"\bρ[άα]σινγκ\s+σανταντ[έε]ρ\b", "Racing Santander"),
    (r"\bμπιλμπ[άα]ο\b", "Athletic Bilbao"), (r"\bτενερ[ίι]φη\b", "Tenerife"),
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
    (r"\bfutebol\s+de\s+base\b", "Calcio Giovanile"), (r"\bfotbal\b|\bfutbal\b|\bfudbal\b|\bnogomet\b|\bfutboll\w*\b|\bpi[łl]ka\s+no[żz]na\b|\bfutebol\b|\bf[úu]tbol\b|\bfu[ßs]ball\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bkosarka\b|\bbasketboll\b|\bkoszyk[óo]wka\b|\bbasket-?ball\b|\bbasquetebol\b|\bbasquete\b|\bbaloncesto\b|\bbasketbol\b|\bkrep[šs]inis\b", "Basket"),
    (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b|\bvoleybol\b|\bsiatk[óo]wka\b|\bvoleibol\b|\bv[ôo]lei\b", "Pallavolo"), (r"\bvaterpolo\b", "Pallanuoto"),
    (r"\bcyklokros\b", "Ciclocross"), (r"\bbiatlon\b", "Biathlon"), (r"\bsuper[\s-]*obrovsk[ýy]\s+slalom\b", "Super-G"), (r"\bobrovsk[ýy]\s+slalom\b", "Slalom Gigante"), (r"\bzjazd\b", "Discesa Libera"), (r"\bly[žz]ovanie\b", "Sci"),
    (r"\bsportovn[íi]\s+st[řr]elb[aě]\b", "Tiro a Segno"),
    (r"\beiskunstlauf\b|\bkrasobruslen[íi]\b|\bpatinage\s+artistique\b", "Pattinaggio di figura"), (r"\beisschnelllauf\b|\brychlobruslen[íi]\b|\bpatinage\s+de\s+vitesse\b", "Pattinaggio di velocità"),
    (r"\bkurzprogramm\b", "programma corto"), (r"\bpaare\b", "coppie"), (r"\beistanz\b", "danza sul ghiaccio"),
    (r"\brhythmustanz\b", "rhythm dance"), (r"\bk[üu]rtanz\b", "free dance"), (r"\bk[üu]r\b", "programma libero"),
    (r"\bherren\b|\bm[äa]nner\b|\bmu[šs]karci\b|\bmu[žz]i\b", "uomini"), (r"\bdamen\b|\bfrauen\b|\b[žz]ene\b|\b[žz]eny\b", "donne"),
    (r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b|\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b|\bzjazdov[ée]\s+ly[žz]ovanie\b|\bski\s+alpin\b", "Sci Alpino"), (r"\bski\s+acrobatique\b", "Sci Freestyle"),
    (r"\bseversk[áa]\s+kombinace\b|\bcombin[ée]\s+nordique\b|\bnordische\s+kombination\b", "Combinata Nordica"),
    (r"\bskoky\s+na\s+ly[žz][íi]ch\b|\bsaut\s+[àa]\s+ski\b|\bskispringen\b", "Salto con gli Sci"), (r"\bb[ěe]h\s+na\s+ly[žz][íi]ch\b|\bski\s+de\s+fond\b|\blanglauf\b", "Sci di Fondo"),
    (r"\brennrodeln\b|\brodeln\b|\bluge\b", "Slittino"), (r"\bbobsleigh\b", "Bob"),
    (r"\bglavna\s+(?:faza|runda)\b|\bhauptrunde\b|\bzwischenrunde\b|\bmellemrunde\b|\btour\s+principal\b", "Main Round"),
    (r"\bgrupna\s+faza\b|\bvorrunde\b|\bgruppespil\b|\btour\s+pr[ée]liminaire\b|\bfaza\s+preliminar[ăa]\b", "Fase a gironi"),
    (r"\bza\s+3\.?\s*m[je]sto\b|\butakmica\s+za\s+3\.?\s*m[je]sto\b", "Finale 3° posto"), (r"\bbara[žz]\b|\bdoigravanje\b", "Playoff"),
    (r"\b(?:[ée]l[őo]\s+)?k[öo]zvet[íi]t[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\s+m[ée]rk[őo]z[ée]s\b|\bk[öo]z[ée]pd[öo]nt[őo]\b|\bm[ée]rk[őo]z[ée]s\b|\bcsoportm[ée]rk[őo]z[ée]s\b", ""),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b|\bna\s+[żz]ywo\b|\bna[žz]ivo\b|\bu[žz]ivo\b|\bpremijera\b|\bprenos\b", ""),
    (r"\(\s*skupina\s+([a-z0-9]+)\s*\)", r"(Gruppo \1)"), (r"\bskupina\s+([a-z0-9]+)\b", r"Gruppo \1"),
    (r"\bmistrovstv[íi]\s+sv[ěe]ta\b|\bms\s+klub[ůou]v?\b|\bmundial\s+de\s+clubes\b", "Mondiale per Club"),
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
    (r"\bliga\s+w[łl]oska\b|\bitalijanska\s+liga\b|\btalianska\s+liga\b", "Serie A"), (r"\bliga\s+hiszpa[ńn]ska\b|\b(?:[šs]pan(?:sk|jolsk)a|[šs]panielska)\s+liga\b", "LaLiga"),
    (r"\bliga\s+niemiecka\b|\b(?:nema[čc]ka|nemeck[áa])\s+liga\b", "Bundesliga"), (r"\bliga\s+francuska\b|\b(?:francuska|franc[úu]zska)\s+liga\b", "Ligue 1"), (r"\bliga\s+angielska\b|\b(?:engleska|anglick[áa])\s+liga\b", "Premier League"),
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
    (r"\btajiquist[aã]o\b|\btajikistan\b", "Tagikistan"), (r"\bduchanbe\b", "Dushanbe"), (r"\bar[áa]bia\s+saudita\b", "Arabia Saudita"),
    (r"\bz[öo]ld[-\s]?foki[-\s]?szigetek\b", "Capo Verde"), (r"\btyskland\b", "Germania"), (r"\bargent[íi]na\b", "Argentina"), (r"\balg[ée]ria\b", "Algeria"),
]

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
    s = re.sub(r"\bZ[öo]ld\s*[-–—]\s*foki(?:\s*[-–—]\s*szigetek)?\b", "Capo Verde", s or "", flags=re.I)
    res = re.sub(
        r"\b(?:ASVEL\s+Lyon|Lyon|Les\s+Saint|Saint|St\.?|Ste|Clermont|Bordeaux|Union\s+St\.?|Al|Bruk|North\s+Rhine|Rhine|Lunda|Baden|Pre|Post|Football|"
        r"Tel|Cluj|Bourg|Chalon|Aix|Outre|Ange|Biel|Sankt|Rhein|Vitoria|Bosna|Pyeong|Crans|Le\s+Grand|Grand|Titisee|Kranjska|Bad|Femi|Sint|"
        r"Winston|Gardner|Bethune|Monte|Brighton)\s*[-–—]\s*"
        r"(Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Gillois|Hilal|Nassr|Ittihad|Ahli|Ahly|Sadd|Duhail|Rayyan|Gharrafa|"
        r"Bet|Villeurbanne|Westphalia|Sul|W[üu]rttemberg|Game|B[üu]hne|Aviv|Trond|Napoca|Bresse|Sa[ôo]ne|Provence|Maurienne|"
        r"Atlantique|Yoan|Bienne|Gallen|P[öo]lten|Neckar|Gasteiz|Sarajevo|Chang|Montana|Bornand|Neustadt|Moritz|Gora|Gastein|CZ|Truiden|"
        r"Salem|Webb|Cookman|Carlo)\b",
        lambda m: re.sub(r"\s*[-–—]\s*", " ", m.group(0)), s, flags=re.I,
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
    for pat, repl in DUTCH_PHRASES_IT + TUR_PHRASES_IT + EURO_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r":(?=\S)", ": ", s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—:")


def traduci_squadra_it(nome, is_cricket=False):
    n = re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5]|ž|z|m|w)\s*\)\s*$", "", nome or "", flags=re.I).strip()
    n = re.sub(r"\s+", " ", traduci_testo_it(_strip_match_scores(n))).strip()
    if not n:
        return n
    n = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|volley|voleibol|voleybol|basket|basketball|handball|pallamano|pallavolo|pallanuoto|rukomet|ko[šs]arka|kosarka|fudbal|odbojka|vaterpolo|direktan\s+prenos|prenos|u[žz]ivo|maschile|femminile)\s*:?\s*", "", n, flags=re.I).strip()
    n = re.sub(r"\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]+$", "", n).strip()
    n = re.sub(r",\s*flutlicht.*$|\(\s*Gruppo\s+[A-Z0-9]+\s*\)", "", n, flags=re.I).strip()
    low = n.lower()
    if is_cricket and low in CRICKET_TEAMS_IT:
        return CRICKET_TEAMS_IT[low]
    m_u = re.match(r"^(.+?)\s+(u-?(?:17|19|20|21|23))$", low)
    if m_u:
        base_raw = re.sub(r"\s+", " ", SPONSOR_STRIP_RE.sub(" ", m_u.group(1))).strip() or m_u.group(1).strip()
        base_it = SQUADRE_IT.get(m_u.group(1).strip()) or SQUADRE_IT.get(base_raw) or m_u.group(1).strip().title()
        return f"{base_it} {m_u.group(2).upper().replace('-', '')}"
    if low in SQUADRE_IT:
        return SQUADRE_IT[low]
    low_ns = re.sub(r"\s+", " ", SPONSOR_STRIP_RE.sub(" ", low)).strip()
    if low_ns and low_ns in SQUADRE_IT:
        return SQUADRE_IT[low_ns]
    low_clean = re.sub(r"\s+", " ", re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk|bc|b\.c\.|aj|kk|rk|bk)\b", "", low_ns or low)).strip()
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str, is_cricket=False):
    s0 = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", ev_str or "", flags=re.I)
    s0 = re.sub(r"^\s*[•·\-–—]+\s*", "", s0)
    s0 = re.sub(r"^\s*(?:le\s+semifinali|maschile|femminile|live:?|sporza:?|rechtstreeks:?)\s+", "", s0, flags=re.I)
    s0 = re.sub(r",\s*(?:Basket|Ko[šs]arka|Fudbal|Nogomet|Rukomet|Odbojka|Tenis|Vaterpolo|Hokej)\s*$", "", s0, flags=re.I)
    s = traduci_testo_it(_strip_match_scores(re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5])\s*\)\s*", " ", s0).strip()))
    if not s:
        return s
    s = _protect_hyphen_names(s)
    s = re.sub(r"^(?:Atletica\s+Leggera|Nuoto|Sci\s+di\s+Fondo|Ciclismo|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET|RUKOMET|KO[ŠS]ARKA|KOSARKA|FUDBAL|ODBOJKA|VATERPOLO|DIREKTAN\s+PRENOS|U[ŽZ]IVO)\s*:?\s*", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:Europei(?:\s+(?:femminili|maschili|Uomini|Donne))?|Mondiali(?:\s+(?:femminili|maschili|per\s+Club))?|Qualificazioni\s+Mondiali|ICC\s+(?:Cricket|T20\s+World\s+Cup)|Champions\s+League(?:\s+(?:Maschile|Femminile))?|Europa\s+League|Conference\s+League|Liga\s+Endesa|Serie\s+A)\s*[,:-]\s*(?=.+\s+[-–—]\s+.+)", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2})\s+|,\s*flutlicht.*$|\s*\(\s*Gruppo\s+[A-Z0-9]+\s*\)\s*$", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante|sessione|biathlon|slittino|bob|monobob|skeleton|combinata|salto|freestyle|snowboard|pattinaggio|short\s*track|speed\s+skating|figure\s+skating|scherma|fioretto|spada|sciabola|ciclocross|cross[\s-]*country|open\s+bls|beach\s+pro\s+tour|dressage|equitazione|wrc|rally)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2), is_cricket)} - {traduci_squadra_it(m.group(3), is_cricket)}"
    return s


TEAM_PY_ALIASES = {}


def norm_team_py(raw):
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = re.sub(r"^(?:(?:#|no\.?\s*|n\.?\s*)\d+|h\d{2}|football|calcio|pallavolo|pallamano|pallanuoto|rukomet|kosarka|fudbal|odbojka|basket|maschile|femminile)\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ø", "o"), ("đ", "d"), ("æ", "ae"), ("œ", "oe"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e"), ("ź", "z"), ("ż", "z"), ("ą", "a"), ("ę", "e"), ("ć", "c"), ("ś", "s"), ("ő", "o"), ("ű", "u"), ("ě", "e"), ("ů", "u")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:turul\s*\d+|etapa\s*\d+|kolo|kozepdonto|merkozes|handbal|baschet|volei|voleybol|fotbal|calcio|basquet|baloncesto|ao\s+vivo|direto|flutlicht.*|reyer|bertram|umana|cucine|lube|itas|sir\s+susa|rana|valsa\s+group|gas\s+sales|bluenergy|allianz|numia|vero\s+volley|prosecco\s+doc|imoco|savino\s+del\s+bene|honda\s+olivero|igor\s+gorgonzola|eurotek|uyba|ilerna|morabanc|fiatc|hiopos|leyma|casademont|7bet|ugd|tarkin|beko|aktor|kosner|ibi|rapyd|olidata|segafredo|ea7|emporio|armani|meridianbet|mozzart|bet|ldlc|piraeus|istanbul|belgrade|beograd|vitoria|gasteiz|basketball|fuzul|fibabanka|sitav|femi\s*cz|waterpolo|choruslife|proger|teamnetwork|omag(?:\s*mt)?)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|asv|tsv|ssc|ue|rc|rcd|ogc|losc|bsc|bc|ok|aj|kk|rk|1|rb)\b", " ", s)
    s = re.sub(r"\b(?:05|07|96|98|18\d{2}|19\d{2})\b", " ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return TEAM_PY_ALIASES.get(s, s)


TEAM_PY_ALIASES.update(_exp_map({
    "bayern": ["bayernmonaco", "bayern"], "barcelona": ["barcellona", "barca"], "dortmund": ["borussiadortmund", "bvb"],
    "leverkusen": ["bayerleverkusen", "b04"], "leipzig": ["rblipsia", "lipsia", "rbl"], "stuttgart": ["stoccarda", "vfb"],
    "eintrachtfrankfurt": ["eintrachtfrancoforte", "sge"], "freiburg": ["friburgo", "scf"], "mainz": ["magonza", "mainz05", "m05"],
    "koln": ["colonia", "koe"], "werderbremen": ["werderbrema", "svw"], "unionberlin": ["unionberlino", "fcu"],
    "hamburger": ["amburgo", "hsv"], "augsburg": ["augusta", "fca"], "gladbach": ["borussiamgladbach", "bmg"],
    "mancity": ["manchestercity"], "manunited": ["manchesterutd", "manchesterunited", "manutd"],
    "lyon": ["lione", "lyonrugby", "lourugby"], "marseille": ["marsiglia"], "nice": ["nizza"], "lille": ["lilla", "losc"],
    "toulouse": ["tolosa", "stadetoulousain"], "sporting": ["sportinglisbona", "sportingcp", "sportinglisbonalisavonas"],
    "academicodeviseu": ["academicodeviseu", "academicoviseu", "akademikodeviseou"], "gent": ["gent", "gantoise"],
    "prorecco": ["prorecco", "proreccowaterpolo", "recco"], "anbrescia": ["anbrescia", "brescia"],
    "oostende": ["coretecoostende", "filouoostende", "bcoostende", "oostende"],
    "bergamo": ["choruslifebergamo", "volleybergamo", "bergamo"],
    "cassanomagnago": ["cassanomagnago", "progercassanomagnago", "cassano"],
    "albatrosiracusa": ["albatrosiracusa", "teamnetworkalbatro", "siracusa"],
    "asvel": ["asvellyonvilleurbanne"], "dubaibasketball": ["dubaibasketball", "dubai"], "derthona": ["tortona", "derthona"],
    "trento": ["trento", "trentino"], "civitanova": ["civitanova", "lube"], "lyonspiacenza": ["lyonspiacenza", "lyons"],
    "vicenza": ["rangersvicenza", "vicenza"], "bordeauxbegles": ["bordeauxbegles", "bordeaux", "ubb"], "fuchseberlin": ["fuchseberlino"],
    "antwerpgiants": ["antwerpgiants", "adverptzaiads"], "cibona": ["cibona", "tsibona"], "bamberg": ["bamberg", "baberg"],
    "tenerife": ["tenerife", "tenerifi"], "celta": ["celta", "celtavigo", "thelta"], "sevilla": ["sevilla", "siviglia", "sevili"],
    "racingsantander": ["racingsantander", "racingdesantander", "rasingsadader"],
    "deportivolacoruna": ["deportivolacoruna", "deportivolakorounia"],
    "athleticbilbao": ["athleticbilbao", "athleticclub", "bilbao"],
    "bahcesehir": ["bahcesehir", "bachtsesechir"], "fenerbahce": ["fenerbahce", "fenerbachtse"], "merkezefendi": ["merkezefendi", "denizli"],
    "hibernian": ["hibernian", "chibernian"], "rangers": ["rangers", "reidzers"],
    "hearts": ["hearts", "heartofmidlothian", "charts"], "aberdeen": ["aberdeen", "aberdin"],
    "shakhtardonetsk": ["shakhtardonetsk", "sachtardonetsk", "szachtardonieck", "sahtiordonetk"],
    "stlouisblues": ["stlouisblues", "stlouis"], "nyrangers": ["nyrangers", "newyorkrangers"],
    "nyislanders": ["nyislanders", "newyorkislanders"], "colorado": ["coloradoavalanche", "colorado"],
    "browns": ["clevelandbrowns", "browns"], "raiders": ["lasvegasraiders", "raiders"], "buccaneers": ["tampabaybuccaneers", "buccaneers"],
    "panthers": ["carolinapanthers", "panthers"], "rams": ["losangelesrams", "rams"], "chiefs": ["kansascitychiefs", "chiefs"],
    "atlantahawks": ["atlantahawks", "atlanta", "hawks", "atladachoks"],
    "bostonceltics": ["bostonceltics", "boston", "celtics", "bostonseltiks"],
    "brooklynnets": ["brooklynnets", "brooklyn", "nets"],
    "charlottehornets": ["charlottehornets", "charlotte", "hornets", "sarlot", "sarlotchornets"],
    "chicagobulls": ["chicagobulls", "chicago", "bulls", "cikago"],
    "clevelandcavaliers": ["clevelandcavaliers", "cleveland", "cavaliers", "cavs", "klivlend"],
    "dallasmavericks": ["dallasmavericks", "dallas", "mavericks", "mavs", "dalas", "dalasmaveriks"],
    "denvernuggets": ["denvernuggets", "denver", "nuggets", "denvernagets"],
    "detroitpistons": ["detroitpistons", "detroit", "pistons"],
    "goldenstatewarriors": ["goldenstatewarriors", "goldenstate", "warriors", "gsw", "goldensteitouoriors"],
    "houstonrockets": ["houstonrockets", "houston", "rockets", "hjuston"],
    "indianapacers": ["indianapacers", "indiana", "pacers", "indijana"],
    "losangelesclippers": ["losangelesclippers", "laclippers", "clippers", "klipersi"],
    "losangeleslakers": ["losangeleslakers", "lalakers", "lakers", "lejkersi", "losadzelesleikers"],
    "memphisgrizzlies": ["memphisgrizzlies", "memphis", "grizzlies", "memfis"],
    "miamiheat": ["miamiheat", "miami", "heat", "majami", "maiamichit"],
    "milwaukeebucks": ["milwaukeebucks", "milwaukee", "bucks", "milvoki"],
    "minnesotatimberwolves": ["minnesotatimberwolves", "minnesota", "timberwolves", "wolves", "minesota", "minesotatibergoulvs"],
    "neworleanspelicans": ["neworleanspelicans", "neworleans", "pelicans"],
    "newyorkknicks": ["newyorkknicks", "newyork", "knicks", "nyknicks", "njujork", "niougiorkniks"],
    "oklahomacitythunder": ["oklahomacitythunder", "oklahoma", "oklahomacity", "thunder", "okc", "oklachomasitithader"],
    "orlandomagic": ["orlandomagic", "orlando", "magic"],
    "philadelphia76ers": ["philadelphia76ers", "philadelphia", "philadephia", "76ers", "sixers", "filadelfija", "filadelfeia76ers", "filadelfeia"],
    "phoenixsuns": ["phoenixsuns", "phoenix", "suns", "finiks"],
    "portlandtrailblazers": ["portlandtrailblazers", "portland", "trailblazers", "blazers", "portladtreilbleizers"],
    "sacramentokings": ["sacramentokings", "sacramento", "kings", "sakramento"],
    "sanantoniospurs": ["sanantoniospurs", "sanantonio", "spurs", "sanadoniospers"],
    "torontoraptors": ["torontoraptors", "toronto", "raptors"],
    "utahjazz": ["utahjazz", "utah", "jazz", "juta"],
    "washingtonwizards": ["washingtonwizards", "washington", "wizards", "vasington", "ouasingtonouizards", "ouasington"],
    "munster": ["munster", "munsterrugby"], "leinster": ["leinster", "leinsterrugby"], "glasgow": ["glasgow", "glasgowwarriors"],
    "bulls": ["bulls", "vodacombulls"], "lions": ["lions", "emirateslions", "10betlions"], "sharks": ["sharks", "hollywoodbetssharks", "cellcsharks"],
    "larochelle": ["larochelle", "staderochelais"], "clermont": ["clermont", "clermontauvergne", "asmclermontauvergne"],
    "northampton": ["northampton", "northamptonsaints"], "leicester": ["leicester", "leicestertigers"], "racing92": ["racing92", "racing"],
    "gloucester": ["gloucester", "gloucesterrugby"], "bristol": ["bristol", "bristolbears"], "bath": ["bath", "bathrugby"], "exeter": ["exeter", "exeterchiefs"],
    "connacht": ["connacht", "connachtrugby"], "ulster": ["ulster", "ulsterrugby"], "bayonne": ["bayonne", "avironbayonnais"],
    "montpellier": ["montpellier", "montpellierheraultrugby"], "cardiff": ["cardiff", "cardiffrugby"], "sale": ["sale", "salesharks"],
    "castres": ["castres", "castresolympique"], "edinburgh": ["edinburgh", "edinburghrugby"], "preston": ["prestonnorthend", "preston"], "burnley": ["burnley", "bernli"],
    "switzerland": ["svizzera"], "sweden": ["svezia"], "germany": ["germania", "tyskland"], "spain": ["spagna"], "france": ["francia"],
    "england": ["inghilterra"], "italy": ["italia"], "netherlands": ["olanda"], "turkey": ["turchia"], "ukraine": ["ucraina"],
    "slovenia": ["slovenia"], "slovakia": ["slovacchia"], "faroe": ["isolefaroe", "faroe"], "iceland": ["islanda"],
    "montenegro": ["montenegro"], "hungary": ["ungheria"], "denmark": ["danimarca"], "norway": ["norvegia"],
    "greece": ["grecia"], "poland": ["polonia"], "austria": ["austria"], "scotland": ["scozia"], "ireland": ["irlanda"],
    "romania": ["romania"], "czechia": ["repc", "repceca"], "egypt": ["egitto"], "tunisia": ["tunisia"], "algeria": ["algeria"],
    "brazil": ["brasile", "brazil", "vrazilia"],
    "capoverde": ["capoverde", "zoldfokiszigetek", "zoldfoki", "capeverde", "caboverde"],
    "jamaica": ["giamaica"], "australia": ["australia"], "newzealand": ["nuovazelanda", "nz", "nzl"],
    "southafrica": ["sudafrica", "sa", "rsa"], "bangladesh": ["ban"], "uae": ["emiratiarabiuniti", "emiratiarabi"],
}))
for _it_name, _f_list in _SQUADRE_RAW.items():
    _it_k = norm_team_py(_it_name)
    _canon = TEAM_PY_ALIASES.get(_it_k, _it_k)
    if _canon and _it_k:
        TEAM_PY_ALIASES.setdefault(_it_k, _canon)
        for _fn in _f_list:
            _fk = norm_team_py(_fn)
            if len(_fk) >= 3:
                TEAM_PY_ALIASES.setdefault(_fk, _canon)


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
    words = re.sub(r"[^\w\sÀ-ÿ&]", " ", titolo or "").split()
    if not (2 <= len(words) <= 6):
        return None, None
    for i in range(1, len(words)):
        l_str, r_str = " ".join(words[:i]), " ".join(words[i:])
        k1, k2 = norm_team_py(l_str), norm_team_py(r_str)
        if len(k1) >= 3 and len(k2) >= 3 and k1 != k2 and tuple(sorted((k1, k2))) in by_pair:
            return tuple(sorted((k1, k2))), f"{traduci_squadra_it(l_str)} - {traduci_squadra_it(r_str)}"
    return None, None


def ha_anno_passato(testo):
    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", testo or ""):
        try:
            d_txt = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
            if d_txt < (NOW.date() - timedelta(days=1)):
                return True
        except Exception:
            pass
    for m in re.finditer(r"\b(19[5-9]\d|20[0-2]\d)\b", testo or ""):
        yr = int(m.group(1))
        if yr < NOW.year - 1 or (yr == NOW.year - 1 and not re.match(rf"^\s*[-/]\s*(?:{str(NOW.year)[-2:]}|{NOW.year})\b", (testo or "")[m.end():m.end() + 6])):
            return True
    return False


def estrai_match_da_testo(testo):
    s_raw = _strip_match_scores(re.sub(r"\s+", " ", _norm_apos(testo)).strip())
    if not s_raw:
        return None
    s_raw = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\b(?:com\s+imagens(?:\s+e\s+narra[çc][ãa]o[^|]*)?|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s*\([^)]*(?:\d+[°º]?\s*match|dalle\s+\d{1,2}[.:]\d{2}|fino\s+alle\s+\d{1,2}[.:]\d{2}|main\s+event|undercard)[^)]*\)\s*", " ", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", s_raw).strip()
    s_raw = re.sub(r",\s*(?:Basket|Ko[šs]arka|Fudbal|Nogomet|Rukomet|Odbojka|Tenis|Vaterpolo|Hokej)\s*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"^(?:\d{0,2}[hH]\d{2}|H\d{2}|FOOTBALL|CALCIO|VOLLEY|VOLEYBOL|BASKET|HANDBALL|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET|BOXE|PUGILATO|RUKOMET|KO[ŠS]ARKA|KOSARKA|FUDBAL|ODBOJKA|VATERPOLO|DIREKTAN\s+PRENOS|U[ŽZ]IVO|MASCHILE|FEMMINILE|LIVE:?|SPORZA:?)\s*:?\s*", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"\s*\((?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|l|[\u0396\u03b6\u0395\u03b5]|skupina\s+[a-z0-9]+|gruppo\s+[a-z0-9]+)\)\s*$", "", s_raw, flags=re.I)
    s_raw = re.sub(r"\s+[-–—]\s+(?:ao\s+vivo|em\s+direto|direto|diretta|live|vt|en\s+direct|în\s+direct|canl[ıi]|živě|naživo|élő|na\s+[żz]ywo|u[žz]ivo)\b.*$", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r",\s*flutlicht.*$|\s+aus\s+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ' -]{2,25}$", "", s_raw, flags=re.I).strip()
    s_raw = _protect_hyphen_names(re.sub(r"\b[ÉE]tats[-\s]+Unis\b", "Stati Uniti", s_raw, flags=re.I))
    if not s_raw:
        return None
    uc = r"A-ZÀ-ÖØ-ÞĀČĎĚĞİŁŃŐŘŠŞȘŤŢŮŰŽËĆŹŻŚÓА-ЯЁІЇЄҐЈЉЊЋЏΑ-ΩΆΈΉΊΌΎΏ"
    lc = r"a-zà-öø-ÿāčďěğıłńőřšşșťţůűžëćźżśóßăâîșțđа-яёіїєґјљњћџα-ωςάέήίόύώ"
    team_pat = rf"(?:1\.\s*)?[{uc}][{uc}{lc}0-9.'’/&]{{1,22}}(?:\s+(?:&|di|del|della|dei|da|in|san|s\.|de|do|la|el|van|von|den|[{uc}0-9][{uc}{lc}0-9.'’/&]{{0,20}})){{0,4}}"
    sep_pat, sep_v_pat, sep_slash_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bgegen\b|\bcontro\b|\bat\b)\s+", r"\s+[vV]\.?\s+", r"\s+/\s+"
    stage_prefix_re = r"^(?:le\s+semifinali|quarti(?:\s+di\s+finale)?|semifinal[ei]|final[ei](?:\s*(?:\d+[°º]?(?:\s*/\s*\d+[°º]?)?\s*posto))?|ottavi(?:\s+di\s+finale)?|sedicesimi|16-avos|osmifin[áa]le|[čc]tvrtfin[áa]le|semifin[áa]le|fin[áa]le|achtelfinale|viertelfinale|halbfinale|endspiel|round\s+of\s+\d+|last\s+\d+|quarter-?finals?|semi-?finals?|1/\d+\s*(?:de\s+)?fin[aá]l\w*|\d+[aª°.]?\s*(?:giornata|kolo|spieltag|jornada|etapa|turul|rodada|kolejka)|week\s*\d+|thanksgiving\s+game|sunday\s+night|monday\s+night|thursday\s+night|main\s+event|diretta|live|directo|ao\s+vivo|u[žz]ivo|direktan\s+prenos|(?:1st|2nd|3rd|4th|5th)\s+(?:odi|test|t20i?)|test\s+(?:series|match)|h\d{2}|football|calcio|volley|basket|boxe|pugilato|rukomet|ko[šs]arka|kosarka|fudbal|odbojka|europei(?:\s+(?:femminili|maschili))?|mondiali(?:\s+(?:femminili|maschili))?|qualificazioni\s+mondiali)(?:\s*[-–—:,]\s*|\s+)"
    bad_side = (
        r"^(?:park|hall|cross)$|^\d+[aª°.]?\s*(?:g|giornata|round|etapa|tur|spieltag|kolo|kolejka)?$|\b(?:\d+[aª°]\s*g\.?|etapa|tur|turul|kolo|kolejka|giornata|posto|coppa|davis|superlega|credem|banca|fineco|serie\s*[ab]1?|champions|europa|conference|"
        r"stagione|episode|ep|manche|lauf|spieltag|runde|round|singolare|doppio|flutlicht|qualifiche|prove|sprint|gara|premier|laliga|bundesliga|ligue\s*1|eredivisie|"
        r"pallavolo|pallanuoto|tennis|calcio|basket|basketball|rugby|liga|kup|rukomet|kosarka|fudbal|odbojka|vaterpolo|svetsko|evropsko|prvenstvo|uživo|uzivo|direktan|prenos|snimak|baden|w[üu]rttemberg|b[üu]hne|pre|game|wrap|diretta|live|ao\s+vivo|em\s+direto|direto|"
        r"rai|supertennis|202\d|coverage|arena|stadion|stadium|pavilion|road|lane|gate|trafford|moor|molineux|anfield|bridge|emirates|wembley|field|ground|court|center|centre|challenge|academy|mnd|villa\s+park|st\.?\s*james['’]?\s+park|celtic\s+park|goodison\s+park|selhurst\s+park|albert\s+hall|town\s+hall|music\s+hall|expo\s+hall|"
        r"meias?|meia-?final|meias-?finais|semifinal\w*|quarter-?final\w*|final[ei]?|quarti|ottavi|sedicesimi|16-avos|etats|unis|campeonato|nacional|ta[çc]a|mecz|losowanie|studio|highlights|highlighty|hlts|higlights|relive|replay|sess[aáã]o|ronda|skupina|gruppo|evropi|uefa\s+ligi|in\s+[a-zäöüßà-ÿ]+(?:,\s*[a-zäöüßà-ÿ]+)?|prima|seconda|terza|quarta|giorno|today|tomorrow|itapema|"
        r"ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|veldrijden|x2o|badkamers|trofee|hofstade|loenhout|azencross|ski\s*cross|skicross|snowboard\s*cross|boardercross|cross[\s-]*country|europei\s+di\s+cross|corsa\s+campestre|belgrado|glasgow|open\s+bls|limoges|freccette|darts|snooker|remis|reihe|west|hinnehmen|gelingt|zuhause|wiedergutmachung|kader|tag|session|sessione|experte|fans|feeling|"
        r"biathlon|biatlon|fondo|sci|ski|snowboard|bob|bobsleigh|skeleton|slittino|luge|rodeln|combinata|nordica|nordic|salto|skispringen|jumping|pattinaggio|skating|freestyle|moguls|aerials|slopestyle|halfpipe|big\s*air|parallelo|gundersen|staffetta|relay|inseguimento|pursuit|mass\s*start|individuale|short\s*track|speed\s+skating|figure\s+skating|scherma|fencing|fioretto|spada|sciabola|carabina|pistola|skeet|trap|nuoto|atletica|ginnastica|ciclismo|dressage|equitazione|grand\s+prix\s+freestyle|ebu|wbc|wba|wbo|ibf|"
        r"pyeongchang|annecy|hochfilzen|oberhof|ruhpolding|davos|dobbiaco|toblach|bormio|cortina|val\s+gardena|alta\s+badia|st\.?\s*moritz|wengen|adelboden|kitzb[üu]hel|schladming|s[öo]lden|garmisch|oberstdorf|innsbruck|bischofshofen|engelberg|willingen|klingenthal|zakopane|planica|ruka|lillehammer|oslo|holmenkollen|lahti|falun|heerenveen|shanghai|secret\s+garden|zhangjiakou|chongli|val\s+thorens|arosa|san\s+candido|innichen|reiteralm|val\s+d['’]?is[èe]re|kronplatz|beaver\s+creek|killington|tremblant|copper|aspen|lake\s+placid|wisla|sigulda|winterberg|altenberg|fiemme|campiglio|3tre|slalom|discesa|super-?g|gigante)\b|\bin$|\b(?:outre|saint|ange)$"
    )
    trail_noise_re = r"(?:,\s*\d{1,2}|\s+(?:etapa|turul|kolo|giornata|spieltag|jornada|kolejka)\s*\d{0,2}|\s+\d{1,2}[.ª°]?\s*(?:etapa|kolo|giornata|spieltag|jornada|kolejka)|\s+(?:prima|seconda|terza|quarta)\s+giornata|\s+(?:k[öo]z[ée]pd[öo]nt[őo]|m[ée]rk[őo]z[ée]s|el[őo]d[öo]nt[őo]|d[öo]nt[őo]|csoportm[ée]rk[őo]z[ée]s)|\s+(?:handbal|baschet|volei|fotbal|hokej|futsal|test\s+match|test\s+series)|\s*\(\s*(?:skupina|gruppo)\s+[a-z0-9]+\s*\))+\s*$"

    def clean_side(side, is_right=False):
        s = re.sub(stage_prefix_re, "", side.strip(" -–—:.,"), flags=re.I).strip()
        return re.sub(trail_noise_re, "", s, flags=re.I).strip(" -–—:.,") if is_right else s

    def side_ok(side):
        if not (2 <= len(side) <= 45) or len(side.split()) > 5:
            return False
        if re.search(r"(?<!\bSt)(?<!\bSte)(?<!\bMt)(?<!\b1)(?<!\bU\.S)(?<!\bF\.C)(?<!\bC\.D)(?<!\bA\.F\.C)(?<!\bS\.S)(?<!\bA\.S)(?<!\bU\.D)\.\s+[A-Za-z]", side):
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
    m_pl = re.search(r"\b(?:finale\s*(?:per\s+il\s+)?|match\s+for\s+|for\s+)(\d{1,2})[°º]?(?:\s*/\s*\d{1,2}[°º]?)?\s*(?:posto|place)\b", low) or re.search(r"\b(\d{1,2})(?:th|st|nd|rd)[-\s]+place\b", low)
    if m_pl and m_pl.group(1) not in ("1", "2"):
        return f"Finale {int(m_pl.group(1))}° posto"
    for pat, lbl in (
        (r"\b(?:sedicesimi(?:\s+di\s+finale)?|16-?avos|1/16)\b", "Sedicesimi di finale"),
        (r"\b(?:ottavi(?:\s+di\s+finale)?|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le|nyolcadd[öo]nt[őo]|oim[ea]s|oitavas|huiti[èe]me|osmina\s+finala)\b", "Ottavi di finale"),
        (r"\b(?:quarti(?:\s+di\s+finale)?|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|ctvrtfinale|cvrtfinale|negyedd[öo]nt[őo]|quartas|sferturi|quarts|[çc]eyrek\s+final|četvrtfinale|четвертьфинал|kwartfinale)\b", "Quarti di finale"),
        (r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|el[őo]d[öo]nt[őo]|meias?-?fina(?:is|l)|demi-?finale|yar[ıi]\s+final|polufinale|полуфинал|halve\s+finale)\b", "Semifinale"),
        (r"\b(?:finale\s*3[°º]|3rd\s*place|3\.?\s*platz|za\s+3\.?\s*m[je]sto|utakmica\s+za\s+3\.?\s*m[je]sto|tre[ćc]e\s+m[je]sto)\b", "Finale 3° posto"),
    ):
        if re.search(pat, low):
            return lbl
    if re.search(r"\b(?:main\s+round|glavna\s+(?:faza|runda)|hauptrunde|zwischenrunde|mellemrunde|tour\s+principal|runda\s+principal[ăa]|faza\s+principal[ăa])\b", low):
        mg = re.search(r"\b(?:skupina|gruppo|group|grupa)\s+([a-z0-9]+)\b", low)
        return f"Main Round • Gruppo {mg.group(1).upper()}" if mg else "Main Round"
    if re.search(r"\b(?:play-?off\w*|bar[áa][žz]|razigravanje|doigravanje|eliminator\w*)\b", low):
        return "Playoff"
    if re.search(r"\bplay-?in\b", low):
        return "Play-In"
    m_grp = re.search(r"\b(?:skupina|gruppo|group|grupa)\s+([a-z0-9])\b", low)
    if m_grp:
        return f"Fase a gironi • Gruppo {m_grp.group(1).upper()}"
    if re.search(r"\b(?:fase\s+a\s+gironi|gironi|group\s+stage|gruppenphase|fase\s+de\s+grupos|skupina|csoportk[öo]r|league\s+phase|fase\s+campionato|grupna\s+faza|faza\s+grup\w*|vorrunde|gruppespil|tour\s+pr[ée]liminaire|faza\s+preliminar[ăa]|preliminar\w*)\b", low):
        return "Fase a gironi"
    for pat, lbl in ((r"\b(?:1st|first)\s+round\b", "1° Turno"), (r"\b(?:2nd|second)\s+round\b", "2° Turno"), (r"\b(?:3rd|third)\s+round\b", "3° Turno"), (r"\b(?:4th|fourth)\s+round\b", "4° Turno"), (r"\b(?:5th|fifth)\s+round\b", "5° Turno")):
        if re.search(pat, low):
            return lbl
    m_g = re.search(r"\b(\d{1,2})\s*[.ª°a]?\s*(?:giornata|spieltag|jornada|journ[ée]e|kolo|fordul[óo]|rodada|etapa|matchday|round|kolejka)(?:\s+(?:di\s+)?(andata|ritorno))?\b", low) or re.search(r"\b(?:giornata|matchday|round|jornada|etapa|kolo|week|ronda)\s+(\d{1,2})\b", low)
    if m_g and 1 <= int(m_g.group(1)) <= 46:
        suf = f" {m_g.group(2).title()}" if len(m_g.groups()) >= 2 and m_g.group(2) else ""
        return f"Week {int(m_g.group(1))}" if sport in ("Football Americano", "College Football") else f"{int(m_g.group(1))}ª Giornata{suf}"
    if re.search(r"\b(?:regular\s+season|z[áa]kladn[íi]\s+[čc][áa]st|alapszakasz|fase\s+regular)\b", low):
        return "Regular Season"
    if re.search(r"(?:^|[\s•:\-(])(?:final[ea]?|fin[áa]le|d[öo]nt[őo]|endspiel|mecz\s+fina[łl]owy)\b", re.sub(r"\b(?:atp|wta|next\s+gen|world|grand\s+prix)\s+finals?\b", "", low)):
        return "Finale"
    return ""


def estrai_winter_dettagli(sport, full_text, title_text="", dt=None):
    t = _norm_apos(full_text)
    t_head = _norm_apos(title_text or full_text)
    low_title, low_all = t_head.lower(), t.lower()

    if sport == "Sci Alpino" and dt is not None:
        if re.search(r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre)\b", low_all):
            m_lbl = "(1ª Manche)" if dt.hour < 19 else "(2ª Manche)"
            return "Coppa del Mondo • Madonna di Campiglio", f"Slalom Uomini {m_lbl} - Madonna di Campiglio"
        if re.search(r"\b(?:courchevel|flachau)\b", low_all) and "slalom" in low_all:
            loc_f = "Courchevel" if "courchevel" in low_all else "Flachau"
            m_lbl = "(1ª Manche)" if dt.hour < 19 else "(2ª Manche)"
            return f"Coppa del Mondo • {loc_f}", f"Slalom Donne {m_lbl} - {loc_f}"
        if "schladming" in low_all and "slalom" in low_all:
            m_lbl = "(1ª Manche)" if dt.hour < 19 else "(2ª Manche)"
            return "Coppa del Mondo • Schladming", f"Slalom Uomini {m_lbl} - Schladming"

    def detect_spec(low):
        if sport == "Pattinaggio":
            if re.search(r"\bshort[\s-]*track\b", low):
                return "Short Track"
            if re.search(r"\b(?:speed\s+skating|pattinaggio\s+di\s+velocit[àa]|eisschnelllauf|rychlobruslen[íi]|500m|1000m|1500m|3000m|5000m|10000m)\b", low):
                md = re.search(r"\b(500|1000|1500|3000|5000|10000)\s*m\b", low)
                return f"Speed Skating • {md.group(1)}m" if md else "Speed Skating"
            if re.search(r"\b(?:danza\s+(?:sul\s+ghiaccio|ritmica|libera)|rhythm\s+dance|free\s+dance|eistanz|rhythmustanz|k[üu]rtanz)\b", low):
                return f"Pattinaggio di Figura • {'Danza Ritmica' if re.search(r'rhythm|ritmic', low) else ('Danza Libera' if re.search(r'free|liber|k[üu]rtanz', low) else 'Danza sul Ghiaccio')}"
            if re.search(r"\b(?:coppie|pairs|paare)\b", low):
                seg = " - Programma Corto" if re.search(r"short|corto|kurz", low) else (" - Programma Libero" if re.search(r"free|libero|k[üu]r", low) else "")
                return f"Pattinaggio di Figura • Coppie{seg}"
            if re.search(r"\b(?:figure\s+skating|pattinaggio\s+artistico|pattinaggio\s+di\s+figura|eiskunstlauf|krasobruslen[íi]|patinage\s+artistique|patinaj\s+artistic)\b", low):
                seg = " • Programma Corto" if re.search(r"short|corto|kurz", low) else (" • Programma Libero" if re.search(r"free|libero|k[üu]r", low) else (" • Gala" if "gala" in low else ""))
                return f"Pattinaggio di Figura{seg}"
            return "Pattinaggio"
        if sport == "Slittino":
            kind = " • Doppio" if re.search(r"\b(?:doppio|doubles|doppelsitzer)\b", low) else (" • Staffetta" if re.search(r"\b(?:staffetta|relay)\b", low) else (" • Singolo" if re.search(r"\b(?:singolo|singles|einsitzer)\b", low) else ""))
            return f"Slittino{kind}"
        if sport == "Bob & Skeleton":
            if re.search(r"\bskeleton\b", low):
                return "Skeleton"
            if re.search(r"\bmonobob\b", low):
                return "Monobob"
            if re.search(r"\bbob\s*a\s*4|\bfour-?man|\bviererbob\b|\b4er[\s-]*bob\b", low):
                return "Bob a 4"
            return "Bob a 2" if re.search(r"\bbob\s*a\s*2|\btwo-?man|\bzweierbob\b|\b2er[\s-]*bob\b", low) else "Bob"
        if sport == "Snowboard":
            return next((lbl for kw, lbl in ((r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe"), (r"\b(?:snowboard\s*cross|boardercross|sbx)\b", "Snowboard Cross"), (r"\bparallel[-\s]*(?:riesen)?slalom|gigante\s+parallelo|parallelo|pgs\b", "Gigante Parallelo"), (r"\bslalom\b", "Slalom Parallelo")) if re.search(kw, low)), "Snowboard")
        if sport == "Sci Freestyle":
            hit = next((lbl for kw, lbl in ((r"\bski[\s-]*cross|\bskicross\b", "Ski Cross"), (r"\bdual\s+moguls\b", "Dual Moguls"), (r"\bmoguls\b", "Moguls"), (r"\baerials\b", "Aerials"), (r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe")) if re.search(kw, low)), "")
            return hit or ("Ski Cross" if re.search(r"\b(?:san\s+candido|innichen|val\s+thorens|arosa|reiteralm|idre|nakiska|craigleith|veysonnaz|alleghe)\b", low_title) else "Sci Freestyle")
        if sport == "Biathlon & Fondo":
            if re.search(r"\bski\s+classics\b", low):
                return "Ski Classics"
            if re.search(r"\bcombinata\s+nordica|\bnordic\s+combined|\bnordische\s+kombination\b|\bcombin[ée]\s+nordique\b|\bseversk[áa]\s+kombinace\b|\bgundersen\b", low):
                hill = "NH" if re.search(r"\b(?:nh|normal\s*hill)\b", low) else ("LH" if re.search(r"\b(?:lh|large\s*hill)\b", low) else "")
                if re.search(r"\b(?:nh|lh|hs\d+|normal\s*hill|large\s*hill|salto|trampolino|sprung|saut)\b", low) and not re.search(r"\b(?:10\s*km|7[.,]5\s*km|5\s*km|mass\s*start|fondo|gundersen)\b", low):
                    return f"Combinata Nordica • Salto{' (' + hill + ')' if hill else ''}"
                m_km_cn = re.search(r"\b(10|7[.,]5|5)\s*km\b", low)
                if re.search(r"\bmass\s*start\b", low):
                    return f"Combinata Nordica • Mass Start{f' {m_km_cn.group(1)} km' if m_km_cn else ''}"
                return f"Combinata Nordica • Fondo{f' {m_km_cn.group(1)} km' if m_km_cn else ''}" if (m_km_cn or re.search(r"\b(?:fondo|lauf|gundersen)\b", low)) else "Combinata Nordica"
            if re.search(r"\bsalto\s+con\s+gli\s+sci|\bskispringen\b|\bski\s+jumping\b|\bsaut\s+[àa]\s+ski\b|\bskoki|\bskoky\b", low):
                hill = "NH" if re.search(r"\b(?:nh|normal\s*hill)\b", low) else ("LH" if re.search(r"\b(?:lh|large\s*hill)\b", low) else "")
                return f"Salto con gli Sci{' ' + hill if hill else ''}"
            is_xc = bool(re.search(r"\b(?:sci\s+di\s+fondo|fondo|langlauf|ski\s+de\s+fond|cross[\s-]*country|bieg\s+narciarski|b[ěe]h\s+na\s+ly[žz][íi]ch|tour\s+de\s+ski|tecnica\s+(?:libera|classica)|tl\b|tc\b)\b", low))
            is_biat = bool(re.search(r"\b(?:biathlon|biatlon|inseguimento|pursuit|verfolgung|poursuite)\b", low))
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
            return "Biathlon • Individuale" if re.search(r"\bindividuale|\bindividual\b|\beinzel\b|\bindividuel\b|\bindywidualny\b", low) else ("Sci di Fondo" if is_xc else ("Biathlon" if is_biat else ""))
        return next((lbl for kw, lbl in ((r"\b(?:riesenslalom|slalom\s+g[ée]ant|giant\s+slalom|slalom\s+gigante|gigante|gs|obrovsk[ýy]\s+slalom)\b", "Slalom Gigante"), (r"\b(?:super[-\s]*g|sg|super[\s-]*obrovsk[ýy])\b", "Super-G"), (r"\b(?:discesa|abfahrt|descente|downhill|dh(?:[-\s]*[12])?|zjazd)\b", "Discesa Libera"), (r"\b(?:slalom|sl)\b", "Slalom"), (r"\bkombinat|combin\b", "Combinata")) if re.search(kw, low)), "Sci Alpino")

    spec = detect_spec(low_title)
    if not spec or spec in ("Biathlon", "Sci di Fondo", "Sci Alpino", "Bob", "Sci Freestyle"):
        spec = detect_spec(low_all) or spec or sport
    is_dp = bool(re.search(r"\b(?:danza|dance|coppie|pairs)\b", spec, re.I))
    has_w = bool(re.search(r"\b(?:femminil[ei]|donne|frauen|damen|dames|femmes|women|kobiet|ženy|zeny|žene|vrouwen)\b|\(\s*f\s*\)", low_all))
    has_m = bool(re.search(r"\b(?:maschil[ei]|uomini|m[äa]nner|herren|messieurs|hommes|men|m[ęe][żz]czyzn|muži|muzi|muškarci|mannen)\b|\(\s*[mh]\s*\)", low_all))
    gen = "" if is_dp else ("Uomini & Donne" if (has_w and has_m) else ("Donne" if has_w else ("Uomini" if has_m else ("Misto" if re.search(r"\b(?:misto|mista|mixed)\b", low_all) else ""))))
    tier_jr = "Juniores" if re.search(r"\b(?:junior|juniores)\b", low_all) else ""
    m_man = re.search(r"\b([1-4])\.?\s*(?:lauf|manche|durchgang)\b|\b([1-4])[aª]\s*manche\b|\b([1-4])[èe](?:re|me)\s*manche\b", low_all)
    m_gara = re.search(r"\bgara\s*([12])\b|\brace\s*([12])\b", low_all)
    manche = f"({m_man.group(1) or m_man.group(2) or m_man.group(3)}ª Manche)" if m_man else (f"(Gara {m_gara.group(1) or m_gara.group(2)})" if m_gara else ("(Qualificazioni)" if re.search(r"\bqualif", low_all) else ""))

    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t_head, re.I)), "")
    if not luogo:
        first_sent = re.split(r"[.\n!]+", t)[0][:90]
        if not re.search(r"\b(?:bis|von|from|saison|season|stagione|stationen|tappe)\b", first_sent, re.I):
            mv = re.search(r"\b(?:in|aus|da|dalle\s+nevi\s+di|sulle\s+nevi\s+di|from|à|au|en|w)\s+([A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,22}(?:\s+[A-ZÄÖÜÀ-ÖØ-Þ][A-Za-zÀ-ÿäöüÄÖÜ'-]{2,18})?)", first_sent)
            if mv and not re.search(r"\b(?:diretta|live|eurosport|rai|srf|rts|rsi|weltcup|coppa|italia|mondo|skating|slalom|tecnica|libera|classica|velocit[àa]|ghiaccio|figura)\b", mv.group(1), re.I):
                cand_l = re.sub(r"\b(\w+)\s+\1\b", r"\1", mv.group(1).strip(" .,:-/()"), flags=re.I)
                luogo = next((lbl for k, lbl in WINTER_VENUES if k.lower() == cand_l.lower()), "")

    if not manche and sport == "Sci Alpino" and spec in ("Slalom", "Slalom Gigante") and dt is not None and not re.search(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|sun\s+valley|mont)\b", (luogo or "").lower()):
        mins_d = dt.hour * 60 + dt.minute
        if 480 <= mins_d < 705 or (1020 <= mins_d < 1140 and re.search(r"courchevel|campiglio|flachau|schladming", (luogo or "").lower())):
            manche = "(1ª Manche)"
        elif 720 <= mins_d <= 930 or (mins_d >= 1170 and re.search(r"courchevel|campiglio|flachau|schladming", (luogo or "").lower())):
            manche = "(2ª Manche)"
    base_comp = ("Grand Prix (Finali)" if "final" in low_all else "Grand Prix") if (sport == "Pattinaggio" and "grand prix" in low_all) else ("World Tour" if (sport == "Pattinaggio" and "short track" in spec.lower() and "world tour" in low_all) else "Coppa del Mondo")
    comp, ev = (f"{base_comp} • {luogo}" if luogo else base_comp), " ".join(p for p in (spec, tier_jr, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low, classe = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower(), sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low):
        classe = "Formula E"
    elif sport == "MotoGP":
        for src in (head_low, all_low):
            hit = next((lbl for pat, lbl in ((r"\bmoto\s*3\b", "Moto3"), (r"\bmoto\s*2\b", "Moto2"), (r"\bsuperbike\b|\bwsbk\b", "Superbike"), (r"\bmoto\s*gp\b", "MotoGP")) if re.search(pat, src)), "")
            if hit:
                classe = hit
                break
    elif sport == "Motorsport":
        for src in (head_low, all_low):
            hit = next((lbl for pat, lbl in ((r"\bformula\s*2\b|\bf2\b|fia\s+f2", "Formula 2"), (r"\b(?:wec|world\s+endurance|le\s*mans)\b", "WEC"), (r"\bindycar\b|\bindy\s*500\b", "IndyCar"), (r"\bdakar\b", "Dakar"), (r"\bwrc\b|\bworld\s+rally\b|\brally", "WRC Rally")) if re.search(pat, src)), "")
            if hit:
                classe = hit
                break
    if classe == "WRC Rally":
        wrc_loc = next((lbl for pat, lbl in WRC_VENUES if re.search(pat, head_low)), "")
        if not wrc_loc and dt is not None:
            d_t = (dt.year, dt.month, dt.day)
            wrc_loc = next((lbl for d1, d2, lbl in WRC_CALENDAR_2027 if d1 <= d_t <= d2), "")
        m_ps = re.search(r"\b(?:ps|ss)\s*(\d{1,2})\b|\bprova\s+speciale\s*(\d{1,2})\b|\bstage\s*(\d{1,2})\b", all_low)
        m_tap = re.search(r"\b(?:tappa|day|giorno|leg)\s*(\d{1,2})\b|\b(\d{1,2})\s*[.ª°]?\s*(?:tappa|giornata)\b", all_low)
        parts_s = (["Shakedown"] if "shakedown" in all_low else (["Power Stage"] if "power stage" in all_low else [])) + ([f"Tappa {m_tap.group(1) or m_tap.group(2)}"] if m_tap else []) + ([f"PS {m_ps.group(1) or m_ps.group(2) or m_ps.group(3)}"] if m_ps else [])
        if not parts_s and dt is not None:
            wd = dt.weekday()
            parts_s = ["Shakedown" if wd in (2, 3) and dt.hour < 16 else ("Tappa 1" if wd in (3, 4) else ("Tappa 2" if wd == 5 else ("Tappa Finale / Power Stage" if wd == 6 else "Prove Speciali")))]
        stage_lbl = " • ".join(parts_s) if parts_s else "Tappa"
        if re.search(r"\bmattin\w*\b|\bmorning\b", all_low):
            stage_lbl += " (Mattina)"
        elif re.search(r"\bpomerigg\w*\b|\bafternoon\b", all_low):
            stage_lbl += " (Pomeriggio)"
        return (f"WRC Rally • {wrc_loc}" if wrc_loc else "WRC Rally"), f"WRC Rally - {stage_lbl}{f' ({wrc_loc})' if wrc_loc else ''}"
    sess = ""
    for src in (head_low, all_low):
        sess = next((lbl for pat, lbl in ((r"\b(?:test\w*|shakedown|prove\s+test)\b", "Test"), (r"\b(?:qualif\w*|qp|q[123]|grid)\b", "Qualifiche"), (r"\bsprint\w*", "Gara Sprint"), (r"\bfeature\s+race\b", "Feature Race"), (r"\b(?:tappa|stage|ss\d+)\b", "Tappa"), (r"\b(?:gara|gare|race|course|carrera|e-?prix|grand\s+prix|gro[ßs]er\s+preis)\b|[a-zäöüß]*rennen\b", "Gara"), (r"\b(?:prove\s*libere|libere|free\s*practice|practice|training|essai|fp[1234]|ft[123]|warm\s*up)\b", "Prove Libere")) if re.search(pat, src)), "")
        if sess:
            break
    if not sess and sport == "MotoGP" and dt is not None and "test" not in all_low:
        sess = "Gara" if (dt.weekday() == 6 and 9 <= dt.hour <= 16) else ("Qualifiche" if (dt.weekday() == 5 and 10 <= dt.hour <= 14) else "")
    gp = next((label for pat, label in MOTORS_VENUES if re.search(pat, head_low)), "") or next((label for pat, label in MOTORS_VENUES if re.search(pat, all_low)), "")
    if sess == "Test" and gp:
        luogo = gp.replace("GP ", "")
        return f"{classe} • Test {luogo}", f"{classe} - Test ({luogo})"
    ev = " - ".join(p for p in (classe, sess) if p)
    return (f"{classe} • {gp}" if gp else classe), (f"{ev} ({gp})" if gp and gp.lower() not in ev.lower() else ev)


def estrai_boxe_dettagli(title, sub_title="", desc="", cats=""):
    full = _norm_apos(f"{title} {sub_title} {cats} {desc[:250]}").strip()
    low = full.lower()
    org = next((s for s in ("EBU", "WBC", "WBA", "WBO", "IBF", "IBO") if re.search(rf"\b{s}\b", full, re.I)), "")
    if re.search(r"\beurope[ao]\b|\beuropean\b|\bebu\b", low):
        tit_lvl = f"Europeo{' ' + org if org else ' EBU'}"
    elif re.search(r"\b(?:mondiale|world\s+title|world\s+championship|undisputed|campionato\s+del\s+mondo)\b", low) or org in ("WBC", "WBA", "WBO", "IBF", "IBO"):
        tit_lvl = f"Mondiale{' ' + org if org else ''}".strip()
    elif re.search(r"\btitolo\s+italiano\b|\btricolore\b|\bitalian\s+title\b", low):
        tit_lvl = "Titolo Italiano"
    elif re.search(r"\bintercontinental\w*\b|\binternational\b", low):
        tit_lvl = f"Titolo Internazionale{' ' + org if org else ''}".strip()
    else:
        tit_lvl = next((lbl for kw, lbl in (("matchroom", "Matchroom Boxing"), ("queensberry", "Queensberry Boxing"), ("top rank", "Top Rank Boxing"), ("toprank", "Top Rank Boxing"), ("bkfc", "BKFC"), ("bare knuckle", "BKFC")) if kw in low), (f"Titolo {org}".strip() if org or re.search(r"\b(?:title\s+fight|titolo)\b", low) else "Boxe Internazionale"))
    peso = next((lbl for pat, lbl in (
        (r"\b(?:pesi\s+)?super\s*massimi|\bsuper\s*heavyweight\b", "Pesi Supermassimi"),
        (r"\b(?:pesi\s+)?massimi\s*leggeri|\bcruiserweight\b", "Pesi Massimi Leggeri"),
        (r"\b(?:pesi\s+)?massimi|\bheavyweight\b|\bschwergewicht\b", "Pesi Massimi"),
        (r"\b(?:pesi\s+)?mediomassimi|\blight\s+heavyweight\b", "Pesi Mediomassimi"),
        (r"\b(?:pesi\s+)?super\s*medi|\bsuper\s+middleweight\b", "Pesi Supermedi"),
        (r"\b(?:pesi\s+)?medi\b|\bmiddleweight\b", "Pesi Medi"),
        (r"\b(?:pesi\s+)?super\s*welter|\bsuper\s+welterweight\b|\bjunior\s+middleweight\b", "Pesi Superwelter"),
        (r"\b(?:pesi\s+)?welter\b|\bwelterweight\b", "Pesi Welter"),
        (r"\b(?:pesi\s+)?super\s*leggeri|\bsuper\s+lightweight\b|\bjunior\s+welterweight\b", "Pesi Superleggeri"),
        (r"\b(?:pesi\s+)?leggeri|\blightweight\b", "Pesi Leggeri"),
        (r"\b(?:pesi\s+)?super\s*piuma|\bsuper\s+featherweight\b", "Pesi Superpiuma"),
        (r"\b(?:pesi\s+)?piuma|\bfeatherweight\b", "Pesi Piuma"),
        (r"\b(?:pesi\s+)?super\s*gallo|\bsuper\s+bantamweight\b", "Pesi Supergallo"),
        (r"\b(?:pesi\s+)?gallo|\bbantamweight\b", "Pesi Gallo"),
        (r"\b(?:pesi\s+)?super\s*mosca|\bsuper\s+flyweight\b", "Pesi Supermosca"),
        (r"\b(?:pesi\s+)?mosca|\bflyweight\b", "Pesi Mosca"),
        (r"\b(?:pesi\s+)?paglia|\bminimumweight\b|\bstrawweight\b", "Pesi Paglia"),
    ) if re.search(pat, low)), "")
    comp = f"{tit_lvl} • {peso}" if peso else tit_lvl
    clean_t = re.sub(r"\([^)]*(?:\d+[°º]?\s*match|dalle\s+\d{1,2}[.:]\d{2}|main\s+event|title|ebu|wbc|wba|wbo|ibf|ibo)[^)]*\)", " ", _norm_apos(title), flags=re.I).strip()
    m_pair = estrai_match_da_testo(clean_t) or estrai_match_da_testo(sub_title) or estrai_match_da_testo(desc[:200])
    ev = traduci_evento_it(m_pair) if m_pair else (re.sub(r"^(?:boxe|pugilato|boxing)\s*[,:-]?\s*", "", clean_t, flags=re.I).strip(" -–—:") or "Main Event")
    return comp, ev


def estrai_equitazione_dettagli(title, sub_title="", desc="", dt=None):
    all_info = _norm_apos(f"{title} {sub_title} {desc}").strip()
    low = all_info.lower()
    disc = "Dressage" if re.search(r"\bdressage\b|\bdressur\b", low) else ("Salto Ostacoli" if re.search(r"\b(?:salto\s+ostacoli|show\s+jumping|springreiten|jumping)\b", low) else ("Concorso Completo" if re.search(r"\b(?:concorso\s+completo|eventing)\b", low) else "Equitazione"))
    circuit = "FEI World Cup" if re.search(r"\b(?:fei|world\s+cup|coppa\s+del\s+mondo)\b", low) else ("Mondiali" if re.search(r"\b(?:mondiali|world\s+championship)\b", low) else ("Europei" if re.search(r"\b(?:europei|european)\b", low) else ("Nations Cup" if "nations cup" in low else "FEI")))
    city = next((c for c in ("Londra", "London", "Verona", "Roma", "Milano", "Ginevra", "Basilea", "Amsterdam", "Lipsia", "Bordeaux", "Stoccarda", "Lione", "Madrid", "Oslo", "Helsinki", "Mechelen", "Aachen", "La Coruña", "Gothenburg", "Göteborg") if re.search(rf"\b{re.escape(c)}\b", all_info, re.I)), "")
    city_it = {"London": "Londra", "Göteborg": "Gothenburg"}.get(city, city)
    phase = next((p for pat, p in ((r"\bgrand\s+prix\s+freestyle\b", "Grand Prix Freestyle"), (r"\bgrand\s+prix\s+special\b", "Grand Prix Special"), (r"\bgrand\s+prix\b", "Grand Prix"), (r"\bfreestyle\b", "Freestyle")) if re.search(pat, low)), "")
    return (f"{circuit} {disc} • {city_it}" if city_it else f"{circuit} {disc}"), " - ".join(p for p in (f"{disc}: {phase}" if phase else disc, city_it) if p)


def _estrai_dettaglio_desc(desc, sport):
    for frase in re.split(r"[.\n!]+", desc or ""):
        f = re.sub(r"\s+", " ", frase).strip(" -–—:•")
        if 5 <= len(f) <= 85 and not re.search(r"\b(?:telecronaca|commento|a\s+cura\s+di|replica|regia|rai\s*sport|coverage\s+from|further\s+coverage|action\s+from)\b", f, re.I) and f.lower() != sport.lower():
            return traduci_testo_it(f)
    return ""


def arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=None):
    t, st, d = _norm_apos(title).strip(), _norm_apos(sub_title).strip(), _norm_apos(desc).strip()
    head_info, all_info = f"{t} {st} {cats}".strip(), f"{t} {st} {d}".strip()
    if sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton", "Slittino", "Biathlon & Fondo", "Pattinaggio"):
        return estrai_winter_dettagli(sport, all_info, title_text=f"{t} {st}".strip(), dt=dt)
    if sport in ("MotoGP", "Formula 1", "Motorsport"):
        return estrai_motori_dettagli(sport, t, st, d, dt=dt)
    if sport == "Boxe":
        return estrai_boxe_dettagli(t, st, d, cats)
    if sport == "Equitazione":
        return estrai_equitazione_dettagli(t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, head_info, re.I)), "")
    if not comp:
        comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, d[:100], re.I)), "")
    if not comp:
        c_clean = traduci_testo_it((cats or "").strip())
        is_gen = bool(re.match(r"^(?:sport\w*(?:\s+[a-z\s-]+)?|sports\w*(?:\s+[a-z\s-]+)?|esporte\w*(?:\s+[a-z\s-]+)?|:?[šs]port|altro|altri|evento|tv|spor|fotbal|nogomet|fudbal|labdarúgás|[ée]l[őo]\s*k[öo]zvet[íi]t[ée]s|k[öo]zvet[íi]t[ée]s|p[řr]enos|transmisja|calcio|basket(?:\s*&\s*nba)?|nba|basketbol|pallavolo|voleybol|volejbal|odbojka|siatk[óo]wka|pallamano|hentbol|rukomet|handball|k[ée]zilabda|pallanuoto|atletica|tennis|tenis|rugby|nuoto|ciclismo|golf|scherma|boxe|curling|vela|triathlon|badminton|tennistavolo|futsal|motorsport|equitazione|judo\s*&\s*lotta|college\s+basket\s*\(ncaa\)|pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?|eiskunstlauf|eisschnelllauf|entertainment.*|kinderen.*|factual|music|futbolli.*|match\s+sconosciuto)$", c_clean or "", re.I))
        comp = c_clean if (c_clean and not is_gen) else sport

    # Evita collisioni di nome lega tra sport/paesi diversi (es. Basket francese = "Ligue 1", Algeria = "Ligue 1", Galles = "Premier League")
    if sport != "Calcio" and comp in ("Ligue 1", "Premier League", "LaLiga", "Liga Portugal", "Eredivisie"):
        comp = sport
    if sport == "Calcio" and paese == "Algeria" and comp == "Ligue 1":
        comp = "Ligue 1 (Algeria)"
    if sport == "Calcio" and paese == "Egitto" and comp == "Premier League":
        comp = "Egyptian Premier League"
    if sport == "Calcio" and re.search(CALCIO_FEMMINILE_TOP_RE, all_info, re.I):
        comp = "Champions League Femminile" if (comp == "Champions League" or re.search(r"\b(?:uwcl|women'?s?\s+champions)\b", all_info, re.I)) else ("Serie A Femminile" if (comp == "Serie A" or re.search(r"\bserie\s*a\s*(?:women|femminil|ebay)\b", all_info, re.I)) else ("Mondiali Femminili" if comp == "Mondiali" else ("Europei Femminili" if comp == "Europei" else comp)))

    if sport == "Tiro a Segno":
        low_s = all_info.lower()
        comp = "Coppa del Mondo • Finale" if re.search(r"\bfinal[ei]\b", f"{t} {st}".lower()) else "Coppa del Mondo"
        weapon = next((lbl for kw, lbl in (("automatica", "pistola automatica"), ("sportiva", "pistola sportiva"), ("aria compressa", "pistola ad aria compressa"), ("pistola", "pistola"), ("carabina", "carabina"), ("trap", "trap"), ("skeet", "skeet")) if kw in low_s), "")
        dist = "25 metri" if "25" in low_s else ("50 metri" if "50" in low_s else ("10 metri" if "10" in low_s else ""))
        gen = "femminile" if re.search(r"\b(?:donne|femminile|women)\b", low_s) else ("maschile" if re.search(r"\b(?:uomini|maschile|men)\b", low_s) else "")
        if weapon:
            return comp, f"{'Tiro a segno, Finali Coppa del Mondo:' if 'Finale' in comp else 'Tiro a segno, Coppa del Mondo:'} {' '.join(p for p in ('finale' if 'Finale' in comp else '', gen, weapon, dist) if p)}"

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

    if sport == "Ciclismo" and re.search(r"\b(?:ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|veldrijden|x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout)\b", all_info, re.I):
        cx_city = next((v for v in ("Loenhout", "Hofstade", "Diegem", "Heusden-Zolder", "Zolder", "Baal", "Gullegem", "Glasgow", "Namur", "Hulst", "Antwerp", "Zonhoven", "Dendermonde", "Benidorm", "Hoogerheide", "Maasmechelen", "Gavere", "Flamanville", "Koksijde", "Tabor", "Dublin", "Besançon", "Sardegna", "Val di Sole") if re.search(rf"\b{re.escape(v)}\b", all_info, re.I)), "Glasgow (Scozia)" if dt and dt.strftime("%m-%d") == "12-13" else ("Loenhout (Azencross)" if dt and dt.strftime("%m-%d") == "12-23" else ""))
        comp = ("Ciclocross • X2O Trofee" if re.search(r"x2o|azencross|loenhout", all_info.lower()) else "Coppa del Mondo di Ciclocross") + (f" • {cx_city}" if cx_city else "")
        gen_cx = "Donne Élite" if re.search(r"\b(?:donne|femminil|women|vrouwen)\b", all_info, re.I) else ("Uomini Élite" if re.search(r"\b(?:uomini|maschil|men|mannen)\b", all_info, re.I) else "")
        if not estrai_match_da_testo(t):
            return comp, f"Ciclocross{' ' + gen_cx if gen_cx else ''}{' - ' + cx_city if cx_city else ''}"

    if sport == "Snooker & Darts" and re.search(r"\b(?:pdc|world\s+darts|wk\s+darts|svetsko\s+prvenstvo|darts\s*wm|freccette|pikado)\b", all_info, re.I):
        return "Mondiali PDC Darts", (f"Mondiali PDC • {'Sessione Pomeridiana' if dt.hour < 17 else 'Sessione Serale'}" if dt is not None else "Mondiali PDC Darts")

    # Non etichettare mai partite turche/estere come "Basket League GBL (Grecia)" solo perché vanno su canale greco!
    if paese == "Grecia" and comp in (sport, "Calcio", "Pallavolo", "Basket", "Pallanuoto"):
        low_gr = translit_greek(all_info).lower()
        if sport == "Calcio":
            if re.search(r"\b(?:apollon\s+kalamaria|laris|panionios|ellas\s+syrou|kalamata|iraklis|pas\s+giannina|chania|ilioupoli|makedonikos|niki\s+volou|aigaleo|kavala|kampaniakos|olympiacos\s*b|paok\s*b)\b", low_gr):
                comp = "Super League 2 (Grecia)"
            elif re.search(r"\b(?:olympiacos|panathinaikos|aek|paok|aris|ofi|asteras|atromitos|panetolikos|levadiakos|lamia|volos|kallithea|panserraikos)\b", low_gr):
                comp = "Coppa di Grecia" if re.search(r"cup|coppa|kypello", low_gr) else "Super League (Grecia)"
        elif sport == "Pallavolo":
            comp = "Volley League (Grecia)"
        elif sport == "Basket" and re.search(GREEK_BASKET_REGEX, low_gr) and not re.search(TURKISH_BASKET_REGEX, low_gr):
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

    if sport == "NBA":
        if re.search(r"\bcrunch\s*time\b|simulcast", all_info, re.I):
            return "NBA", "NBA Crunch Time (Simulcast)"
        comp = "WNBA" if "wnba" in all_info.lower() else ("NBA Cup" if "nba cup" in all_info.lower() else "NBA")

    if sport == "Hockey su ghiaccio" and re.search(HOCKEY_U20_ALLOW_RE, all_info, re.I):
        comp = "Mondiali Hockey U20"

    if sport == "Basket":
        low_b = translit_greek(all_info).lower()
        if re.search(r"\b(?:fiba\s+europe\s+cup|landau|bc\s+vienna|nitra\s+blue\s+wings|neft[cç]h?i|lokomotiv\s+plovdiv|gence|gəncə|kolossos|rilski|coretec\s+oostende|szolnoki|zastal|w[üu]rzburg\s+baskets|mzt\s+skopje|dziki|levice)\b", low_b):
            comp = "FIBA Europe Cup"
        elif re.search(r"\b(?:le\s+mans|galatasaray|cibona|tsibona|paok|murcia|bilbao|unicaja|tenerife|tenerifi|aek|promitheas|peristeri|reggio\s+emilia|tortona|derthona|trieste|sassari|brindisi|bursaspor|karşıyaka|karsiyaka|n[yý]mburk|slavia\s+praha|ostende|bonn|ludwigsburg|chemnitz|manresa|szombathely|vechta|nanterre|saint-quentin|salon\s+vilpas|vilpas|adverp|antwerp\s+giants|bamberg|baberg)\b", low_b) and comp in ("Serie A", "Basket", "Champions League"):
            if re.search(r"\b(?:champions\s+league|\bbcl\b|basketball\s+champions)\b", low_b) or "cibona" in low_b or "tsibona" in low_b or (re.search(r"\ble\s+mans\b", low_b) and re.search(r"\btortona\b|\bderthona\b", low_b)):
                comp = "Basketball Champions League"
        if comp in ("Basket", "Sports Basketball") and re.search(r"\b(?:serie\s*a|lba|lega\s+basket|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|brescia|trento|sassari|varese|trieste|reggio\s+emilia|treviso|pistoia|scafati|cremona|napoli)\b", all_info, re.I):
            if paese in ("Italia", "DAZN Free Italia") or re.search(r"\b(?:serie\s*a|lba|lega\s+basket)\b", all_info, re.I):
                comp = "Serie A"

    if sport == "Rugby" and comp in ("Rugby", "Sports Rugby"):
        urc_t = re.findall(r"\b(?:benetton|treviso|zebre|glasgow|leinster|munster|ulster|connacht|cardiff|ospreys|scarlets|dragons|edinburgh|stormers|bulls|sharks|lions)\b", all_info, re.I)
        top14_t = re.findall(r"\b(?:stade\s+fran[çc]ais|toulouse|tolosa|racing\s*92|la\s+rochelle|clermont|bordeaux|ubb|toulon|lyon|castres|montpellier|perpignan|bayonne|pau|section\s+paloise)\b", all_info, re.I)
        prem_t = re.findall(r"\b(?:northampton|leicester|saracens|harlequins|exeter|bristol|bath|gloucester|sale|newcastle)\b", all_info, re.I)
        it_e = re.findall(r"\b(?:petrarca|rovigo|viadana|valorugby|fiamme\s+oro|colorno|mogliano|lyons|vicenza|biella|parabiago)\b", all_info, re.I)
        if len({x.lower() for x in it_e}) >= 2 or re.search(r"\bserie\s*a\s*[eé]lite\b", all_info, re.I):
            comp = "Serie A Élite"
        elif len({x.lower() for x in urc_t}) >= 2 and not top14_t and not prem_t:
            comp = "United Rugby Championship"
        elif len({x.lower() for x in top14_t}) >= 2 and not urc_t and not prem_t:
            comp = "Top 14"
        elif (urc_t and top14_t) or (urc_t and prem_t) or (top14_t and prem_t):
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
        cw_m = r"\b(?:sada\s+cruzeiro|praia\s+clube\s*\(m\)|foulad\s+sirjan|shahdab\s+yazd|al\s+rayyan|foolad|zawiercie)\b"
        if re.search(r"coppa\s+italia", low_v) and re.search(r"femminil|milano|bergamo|chieri|novara|conegliano|consolini|vallefoglia|scandicci", low_v):
            comp = "Coppa Italia Femminile"
        elif (re.search(cw_w, low_v) or re.search(cw_m, low_v) or re.search(r"\b(?:club\s+world|mundial\s+de\s+clubes|mondiale\s+per\s+club|ms\s+klub[ůou]v?|d[üu]nya\s+kul[üu]pler)\b", low_v)) and not re.search(r"\b(?:sultanlar|efeler|serie\s+a1|superlega|cev\s+champions)\b", low_v):
            comp = "Mondiale per Club Femminile" if (re.search(cw_w, low_v) or re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|kad[ıi]nlar|conegliano|scandicci)\b", low_v)) else ("Mondiale per Club Maschile" if re.search(r"\b(?:maschil[ei]|uomini|masculino|men|erkekler|perugia|civitanova|trento|cruzeiro|zawiercie)\b", low_v) else "Mondiale per Club")
        elif re.search(r"\b(?:cev\s+cup|coppa\s+cev|puchar\s+cev|pokal\s+cev)\b", low_v) or (re.search(r"\bpiacenza\b", low_v) and re.search(r"\b(?:[šs]tip|stip|ugd)\b", low_v)):
            comp = "CEV Cup Maschile" if re.search(r"\b(?:maschil[ei]|uomini|men|piacenza|[šs]tip|stip)\b", low_v) else ("CEV Cup Femminile" if re.search(r"\b(?:femminil[ei]|donne|women)\b", low_v) else "CEV Cup")
        elif comp in ("Serie A", "Pallavolo"):
            comp = "Serie A1 Femminile" if re.search(r"\bfemminil[ei]|donne|fineco\b", low_v) else ("SuperLega" if re.search(r"\bmaschil[ei]|uomini\b", low_v) else comp)
        elif comp == "Champions League":
            if re.search(r"\b(?:femminil[ei]|donne|feminino|feminina|women|frauen|damen|kobiet|ženy|conegliano|milano|scandicci|novara|vak[ıi]fbank|eczac[ıi]ba[şs][ıi]|ezcacibasi|developres|chemik|schweriner|mulhouse)\b", low_v) and not re.search(r"\ballianz\s+milano\b", low_v):
                comp = "Champions League Femminile"
            elif re.search(r"\b(?:maschil[ei]|uomini|masculino|men|herren|m[äa]nner|civitanova|lube|trento|trentino|perugia|verona|tours|montpellier|ziraat|panathinaikos|zawiercie|guaguas|lüneburg|luneburg|karlovarsko|jastrz[ęe]bski|resovia|knack|berlin)\b", low_v):
                comp = "Champions League Maschile"

    if sport == "Pallanuoto":
        low_wp = all_info.lower()
        if "division 1 world cup" in low_wp:
            comp = "Division 1 World Cup Femminile" if re.search(r"\bfemminil[ei]|donne|women\b", low_wp) else "Division 1 World Cup"
        elif comp in ("Serie A", "Pallanuoto"):
            comp = "Serie A1 Femminile" if re.search(r"\bfemminil[ei]|donne\b", low_wp) else ("Serie A1 Maschile" if re.search(r"\bmaschil[ei]|uomini\b", low_wp) else comp)

    if sport == "Pallamano":
        low_all = f"{all_info} {cats}".lower()
        if re.search(PALLAMANO_IT_SUPERCOPPA_RE, low_all):
            comp = "Supercoppa Italiana"
        elif comp in ("Pallamano", "Sports Handball", "Rukomet", "Handball", "Kézilabda"):
            comp = next((lbl for pat, lbl in ((r"\b(?:evropsko|europsko|ehf\s+euro|handball-?em|h[åa]ndbold-?em|europei)\b", "Europei"), (r"\b(?:champions\s+league|liga\s+prvaka|liga\s+[šs]ampiona)\b", "Champions League"), (r"\b(?:european\s+league|europa\s+league|evropska\s+liga|europska\s+liga)\b", "Europa League"), (r"\b(?:european\s+cup|kup\s+evrope|europapokal)\b", "European Cup"), (r"\b(?:world|svjetsko|svetsko|mondiali|ihf)\b", "Mondiali")) if re.search(pat, low_all)), comp)
        if not re.search(r"\b(?:femminil[ei]|maschil[ei])\b", comp, re.I):
            is_f = bool(re.search(r"\(\s*[žz]\s*\)|\b(?:femminil[ei]|donne|feminino|women|frauen|damen|dames|femmes|feminin|femenin|n[őo]i|[žz]eny|zeny|[žz]ene|[žz]enski|kvinder|naiset|delo|gy[őo]ri|esbjerg|metz|csm\s+bucure|odense|brest|erice|salerno|γυναικ[ώω]ν)\b|женщин", low_all))
            is_m = bool(re.search(r"\(\s*m\s*\)|\b(?:maschil[ei]|uomini|men|herren|m[äa]nner|hommes|masculin|f[ée]rfi|mu[žz]i|muzi|mu[šs]karci|mu[šs]ki|herrer|m[æa]nd|miehet|kiel|magdeburg|veszpr[ée]m|aalborg|f[üu]chse|f[üu]sche|wis[łl]a|szeged|bar[çc]a|cassano|siracusa|ανδρ[ώω]ν)\b|мужчин", low_all))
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

    if re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|calcio|fotbal|futbal|fudbal|nogomet|basket|pallavolo|pallamano|nuoto|ciclismo|hockey|rugby|golf|scherma|boxe|curling|vela|triathlon|badminton|tennistavolo|futsal|sport|equitazione|pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?)$", ev.strip(), re.I):
        extra_d = _estrai_dettaglio_desc(d, sport)
        if extra_d:
            ev = extra_d
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    if (canale or "").strip().lower() in {"20 mediaset", "e.tv", "rete 4", "iris", "cine34", "la5"}:
        return None
    tl, cl = _norm_apos(title_text).lower(), _norm_apos(cats_text).lower()
    tl_with_cats, t = f"{tl} {cl}".strip(), _norm_apos(full_text_for_checks or title_text).lower()
    t_norm = re.sub(r"\s*[-–—]\s*", " ", t)
    # Versione traslitterata (così i filtri NBA, Turchia, Austria, ABA e repliche funzionano anche sul greco/cirillico!)
    tl_lat = translit_greek(translit_cyrillic(tl))
    t_lat = translit_greek(translit_cyrillic(t))
    tl_all = f"{tl} {tl_lat}"
    t_all = f"{t} {t_lat} {t_norm}"

    if re.match(r"^(?:liga\s+\w+|eurocup)\s*[-–—]\s*mecz$", tl.strip()) or (cl and re.search(NON_SPORT_CATS_REGEX, cl, re.I)) or re.search(r"\b(?:chevalier|princesse|dessin\s*anim[ée]|feuilleton|t[ée]l[ée]film|s\d+\s*e\d+|s[ée]rie\s+tv|jeunesse)\b", t_all):
        return None
    if canale in ("Sportitalia", "SoloCalcio"):
        if (re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1)\b", t_all) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", t_all)) or re.search(r"\b(?:aspettando|diretta\s+stadio|sportitalia\s+live|cronaca|speciale\s+serie\s+a)\b", tl_all):
            return None

    if not re.search(r"\b(?:judo|ijf|curling|snooker|darts|table\s+tennis|tennistavolo|wtt|badminton|bwf|golf|pga|dp\s+world|lpga)\b", t_all):
        if (re.search(r"\baustralian\s+open\b", t_all) and NOW.month not in (1, 2)) or (re.search(r"\broland\s+garros\b", t_all) and NOW.month not in (5, 6)) or (re.search(r"\bwimbledon\b", t_all) and NOW.month not in (6, 7)):
            return None
        if (canale == "SuperTennis") or re.search(r"\b(?:tennis|atp|wta|federer|nadal|djokovic|sinner|alcaraz|sabalenka|swiatek|rybakina|gauff|paolini)\b", t_all):
            for pat, m_ok in ((r"\bus\s+open\b", (8, 9)), (r"\b(?:atp\s+finals|wta\s+finals|nitto\s+atp)\b", (11,)), (r"\bnext\s+gen\s+atp\b", (11, 12)), (r"\b(?:internazionali(?:\s+d['’]italia|\s+bnl)?|foro\s+italico)\b", (5,)), (r"\b(?:indian\s+wells|miami\s+open)\b", (3,)), (r"\bmonte[-\s]*carlo\b", (4,)), (r"\bmadrid\s+open\b", (4, 5)), (r"\bcincinnati\b", (8,)), (r"\bshanghai\b", (10,)), (r"\b(?:rolex\s+)?paris\s+masters\b", (10, 11))):
                if re.search(pat, t_all) and NOW.month not in m_ok:
                    return None

    if any(p in t_all for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl_all) or BANNED_EVENT_RE.search(t_all):
        return None
    if re.search(REPLAY_REGEX, tl_all) or re.search(r"(?:live\s*/\s*zv\.?|\bzv\.?\b|zeitversetzt)", t_all, re.I):
        return None
    if re.search(REPLAY_REGEX, t_all) and not re.search(LIVE_WORDS_REGEX, tl_all):
        return None
    if ha_anno_passato(tl) or any(re.search(pat, t_all) for pat in ESCLUDI_SPORT_REGEX) or re.search(CANALI_BR_ESCLUSI_REGEX, t_all):
        return None
    if re.search(BR_VOLLEY_EXCL_REGEX, t_all) or (re.search(BR_VOLLEY_DOMESTIC_CLUBS_RE, t_all) and not VOLLEY_INTL_ALLOW_RE.search(t_all)):
        return None
    is_u17_u20_wc = bool(re.search(r"\b(?:fifa\s+u-?(?:17|20)|(?:mondiali|coppa\s+del\s+mondo|world\s+cup|copa\s+(?:del\s+)?mundo|copa\s+mundial|campionato\s+del\s+mondo|cto\.?\s*mundo|europei|euro\s*202\d)[^.\n]{0,35}(?:under\s*(?:17|19|20|21)|u-?(?:17|19|20|21)|sub[-\s]?(?:17|19|20|21))|(?:under\s*(?:17|20)|u-?(?:17|20)|sub[-\s]?(?:17|20))[^.\n]{0,35}(?:mondiali|world\s+cup|coppa\s+del\s+mondo|copa\s+mundial)|(?:italia|italy|spagna|spain)[^.\n]{0,20}(?:u-?17|under\s*17))\b", t_all)) or bool(re.search(HOCKEY_U20_ALLOW_RE, t_all))
    if not is_u17_u20_wc and re.search(SECONDA_DIVISIONE_REGEX, t_all):
        return None
    if re.search(CALCIO_FEMMINILE_REGEX, t_all) and not re.search(CALCIO_FEMMINILE_TOP_RE, t_all) and not re.search(r"\b(?:pallavolo|volley|v[ôo]lei|v[óo]leibol|voleybol|pallamano|handball|andebol|h[áa]zen[áa]|pallanuoto|water\s*polo|waterpolo|sci(?:\s+freestyle|\s+alpino|\s+di\s+fondo)?|ski\w*|langlauf|skispring\w*|skoki\w*|skoky\w*|combinata\s+nordica|nordic\s+combined|nordische\s+kombination|combin[ée]\s+nordique|freestyle|skicross|ski\s+cross|moguls|aerials|slopestyle|half[-\s]*pipe|big\s*air|snowboard\w*|super-?g|slalom|discesa|downhill|abfahrt|descente|riesenslalom|gigante|bob|bobsleigh|monobob|skeleton|slittino|luge|rodeln|rennrodeln|sanki|san[ěe]|pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|eiskunstlauf|eisschnelllauf|krasobruslen\w*|rychlobruslen\w*|patinage|[łl]y[żz]wiarstwo|biathlon|biatlon|nuoto|atletica|scherma|fioretto|spada|sciabola|curling|triathlon|vela|badminton|tennistavolo|judo|boxe|tennis|golf|ciclismo|ciclocross|cyclo[\s-]*cross|cyklokros|veldrijden|ginnastica|equitazione|dressage|salto\s+ostacoli|show\s+jumping|springreiten|eventing|fei|tiro\s+a\s+segno|shooting|issf|carabina|pistola|skeet|trap|canottaggio|rowing)\b", t_all):
        return None
    if re.search(TR_MINOR_CALCIO_REGEX, t_all) and not re.search(EURO_CUPS_REGEX, t_all):
        return None

    is_known_basket_eu = bool(re.search(BASKET_EU_CLUBS_FIX_RE, t_all) or re.search(BASKET_EURO_CUPS_REGEX, t_all))
    if not re.search(EURO_CUPS_REGEX, t_all) and not is_known_basket_eu:
        if any(re.search(rx, t_all) for rx in (AZERBAIJAN_CALCIO_REGEX, CZECH_CALCIO_REGEX, HUNGARY_CALCIO_REGEX, CROATIA_CALCIO_REGEX, POLAND_CALCIO_REGEX, DANISH_CALCIO_REGEX, CYPRUS_CALCIO_REGEX, SLOVAKIA_CALCIO_REGEX, RUSSIA_CALCIO_REGEX, AUSTRIA_CALCIO_REGEX, SERBIA_CALCIO_REGEX, ALBANIA_CALCIO_REGEX, MONTENEGRO_CALCIO_REGEX, UK_MINOR_CALCIO_REGEX, SPAIN_MINOR_CALCIO_REGEX, BOSNIA_CALCIO_REGEX)):
            return None
        if re.search(ROMANIA_CALCIO_REGEX, t_all) or (paese == "Romania" and re.search(r"\b(?:superliga|cupa\s+rom[âa]niei|craiova|dinamo|fcsb|cfr|rapid|bistri[țt]a|timi[șs]oara)\b", t_all)):
            return None
        if re.search(COLOMBIA_CALCIO_REGEX, t_all) and not re.search(r"\b(?:libertadores|sudamericana|mondiali|world\s+cup|copa\s+am[ée]rica)\b", t_all):
            return None
    if re.search(AUSTRIA_BASKET_REGEX, t_all) or re.search(ABA_EXCL_REGEX, t_all) or re.search(US_SOCCER_REGEX, t_all) or re.match(r"^\s*canada\s*$", tl):
        return None
    if not re.search(r"\b(?:world\s+cup|mondiali|eliminat|coppa\s+america|copa\s+am[ée]rica|libertadores|sudamericana|concacaf\s+champions|asian\s+cup|olimp)\b", t_all):
        if any(re.search(rx, t_all) for rx in (AFRICA_ARAB_CALCIO_REGEX, BR_STATALE_CALCIO_REGEX, UZBEK_CALCIO_REGEX, INDIAN_CALCIO_REGEX, VENEZUELA_CALCIO_REGEX, MEXICO_CALCIO_REGEX, PERU_CALCIO_REGEX, CENTROAMERICA_CALCIO_REGEX)):
            return None

    is_match_or_race = bool(re.search(
        r"(\s+-\s+|\s+–\s+|\bvs?\.?\b|×|\s+x\s+|\s+@\s+|\bcrunch\s*time\b|\bsimulcast\b|\b(?:gran\s+premio|grand\s+prix|gp|motogp|moto\s*[23]|formula\s*[12]|f[12]|formula\s*e|superbike|wec|le\s*mans|indycar|wrc|dakar|ufc|boxe|boxing|matchroom|queensberry|top\s*rank|qualif\w*|gara|race|rennen|sprint\w*|test|"
        r"slalom|riesenslalom|abfahrt|descente|discesa|super-?g|gigante|bob|bobsleigh|skeleton|slittino|luge|rodeln|rennrodeln|manche|semifinale|finale|quarti|ottavi|[čc]tvrtfin[áa]le|osmifin[áa]le|"
        r"ski[\s-]*cross|skicross|biathlon|biatlon|langlauf|ski\s+de\s+fond|sci\s+di\s+fondo|skispringen|ski\s+jumping|saut\s+[àa]\s+ski|nordische\s+kombination|combinata\s+nordica|combin[ée]\s+nordique|"
        r"snowboard|halfpipe|slopestyle|moguls|big\s*air|eiskunstlauf|eisschnelllauf|short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|weltcup|world\s+cup|coppa\s+del\s+mondo|"
        r"ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|veldrijden|x2o|azencross|loenhout|europei\s+di\s+cross|open\s+bls|beach\s*volley|beach\s+pro\s+tour|itapema|big\s*bash|\bbbl\b|fioretto|spada|sciabola|scherma|fencing|"
        r"dressage|salto\s+ostacoli|show\s+jumping|equitazione|fei|curling|sailgp|america'?s?\s*cup|triathlon|ironman|t100|badminton|bwf|tennistavolo|table\s+tennis|wtt|judo|ijf|uww|futsal|ncaa|march\s+madness|world\s+juniors?|winter\s+classic|stadium\s+series)\b)",
        tl_all,
    ))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl_all) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t_all) or re.search(MAGAZINE_NO_MATCH_REGEX, tl_all) or re.search(MAGAZINE_NO_MATCH_REGEX, t_all))):
        return None
    if canale == "Sky Sports Darts":
        return "Snooker & Darts"
    if canale in ("Sky Sport F1", "Sky Sports F1", "Sky Sport F1 DE", "DAZN F1 ES") and re.search(r"\b(?:grand\s+prix|gro[ßs]er\s+preis|gp|qualif\w*|sprint|race|rennen|practice|free\s+practice|training)\b", tl_all):
        return "Formula 1"
    if canale in ("Sky Sports Cricket", "Sky SpCricket") and is_match_or_race:
        return "Cricket"

    if re.search(BASKET_EU_CLUBS_FIX_RE, t_all) and not re.search(BASKET_FEMMINILE_REGEX, t_all) and not re.search(AUSTRIA_BASKET_REGEX, t_all):
        return "Basket"

    def valida_sport(sport_name):
        if sport_name == "Cricket":
            if re.search(r"\b(?:alba\s+berlin|veolia\s+towers|hamburg\s+towers|ratiopharm\s+ulm|ludwigsburg|bamberg|w[üu]rzburg|vechta|bayern.*basket|bonn|chemnitz|oldenburg|rostock|weissenfels)\b", t_all):
                return None
        elif sport_name == "Calcio":
            if (
                re.search(BASKET_EU_CLUBS_FIX_RE, t_all)
                or re.search(PALLAMANO_IT_SUPERCOPPA_RE, t_all)
                or re.search(r"\b(?:x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout|veldrijden|superprestige|exact\s+cross)\b", t_all)
                or re.search(r"\b(?:gp|gran\s+premio|grand\s+prix|motogp|moto\s*[23]|formula\s*[12]|f[12]|formula\s*e|rennen|trofeo\s+pirelli|superbike|wec|indycar|dakar|liga\s+endesa|liga\s+acb|\bacb\b|v[ôo]lei|v[óo]leibol|voleybol|pallavolo|volley|andebol|handball|basquet|basquetebol|basketball|h[óo]quei|futsal|serie\s*a\s*[eé]lite|the\s+rugby\s+channel)\b", t_all)
                or re.search(r"\b(?:çbk\s*mersin|cbk\s*mersin|mersin\s*[-–—x]\s*olympiacos|olympiacos\s*[-–—x]\s*mersin|eurocup\s+women|euroleague\s+women)\b", t_all)
            ):
                return None
            if re.search(CALCIO_FEMMINILE_REGEX, t_all) and not re.search(CALCIO_FEMMINILE_TOP_RE, t_all):
                return None
            if re.search(r"\bserie\s*b(?:kt)?\b", t_all) and (paese not in ("Italia", "DAZN Free Italia", "", "Europa") or re.search(r"\b(?:brasil|brasileir|argentin|ecuador|colombia|chile|rugby|basket|volley|pallavolo)\b", t_all)):
                return None
            if not re.search(EURO_CUPS_REGEX, t_all) and (re.search(SWISS_LEAGUE_REGEX, t_all) or re.search(SWISS_CLUBS_REGEX, t_all)):
                return None
        elif sport_name == "Futsal" and not re.search(FUTSAL_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "College Basket (NCAA)" and re.search(BASKET_FEMMINILE_REGEX, t_all):
            return None
        elif sport_name == "NBA":
            if re.search(r"\b(?:wnba|g[\s-]*league|2k)\b", t_all):
                return None
            if not _NBA_FRANCHISES_RE.search(tl_all) and "crunch time" not in tl_all and "simulcast" not in tl_all:
                return "Basket"
        elif sport_name == "Basket":
            if re.search(BASKET_FEMMINILE_REGEX, t_all) or re.search(AUSTRIA_BASKET_REGEX, t_all) or re.search(ABA_EXCL_REGEX, t_all):
                return None
            # Promuovi subito a NBA se nel testo/titolo ci sono NBA o franchigie NBA!
            if re.search(r"\bnba\b", t_all) and not re.search(r"\b(?:wnba|g[\s-]*league|2k)\b", t_all) and _NBA_FRANCHISES_RE.search(t_all):
                return "NBA"
            is_eu_b = bool(re.search(BASKET_EURO_CUPS_REGEX, t_all) or re.search(BASKET_EU_CLUBS_FIX_RE, t_all))
            if paese == "Turchia" and not is_eu_b:
                return None
            if not is_eu_b and (re.search(SERBIA_BASKET_REGEX, t_all) or re.search(GREEK_BASKET_REGEX, t_all) or re.search(TURKISH_BASKET_REGEX, t_all) or paese in ("Polonia", "Turchia")):
                return None
            if (paese == "Portogallo" or re.search(PT_BASKET_REGEX, t_all)) and not is_eu_b:
                return None
        elif sport_name == "Golf" and (not re.search(GOLF_ALLOWED_REGEX, t_all) or re.search(r"\b(?:tennis|atp|wta|vw|volkswagen|tuning|schraubersoap|gti|tdi|automobil\w*|mini-?golf|minigolf|tgl)\b", t_all)):
            return None
        elif sport_name == "Equitazione" and (not re.search(EQUI_ALLOWED_REGEX, t_all) or re.search(r"\b(?:galopp|ippica|trotto|scommesse|betting)\b", t_all)):
            return None
        elif sport_name == "Hockey su ghiaccio" and not (re.search(HOCKEY_ALLOWED_REGEX, t_all) or re.search(HOCKEY_U20_ALLOW_RE, t_all)):
            return None
        elif sport_name == "Pallanuoto" and paese != "Grecia" and not re.search(ITALIAN_WATERPOLO_REGEX, t_all) and not re.search(WATERPOLO_INTL_REGEX, t_all):
            return None
        elif sport_name == "Pallamano" and not (re.search(HANDBALL_EURO_REGEX, t_all) or re.search(PALLAMANO_IT_SUPERCOPPA_RE, t_all)):
            return None
        elif sport_name == "Pallavolo":
            if re.search(BR_VOLLEY_EXCL_REGEX, t_all) or re.search(AUSTRIA_BASKET_REGEX, t_all) or re.search(r"\bserie\s*b(?:kt)?\b", t_all):
                return None
            if re.search(BR_VOLLEY_DOMESTIC_CLUBS_RE, t_all) and not VOLLEY_INTL_ALLOW_RE.search(t_all):
                return None
            if paese == "Brasile YouTube" and not VOLLEY_INTL_ALLOW_RE.search(t_all):
                return None
            if (paese in ("Portogallo", "Polonia") or re.search(POLAND_VOLLEY_REGEX, t_all)) and not VOLLEY_INTL_ALLOW_RE.search(t_all):
                return None
        elif sport_name == "Boxe" and BOXE_EXCL_RE.search(t_all):
            return None
        elif sport_name == "Curling" and not re.search(OLY_CUR_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "Vela" and not re.search(OLY_SAIL_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "Triathlon" and not re.search(OLY_TRI_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "Badminton" and not re.search(OLY_BADM_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "Tennistavolo" and not re.search(OLY_TT_ALLOWED_REGEX, t_all):
            return None
        elif sport_name == "Judo & Lotta" and (not re.search(OLY_JUDO_ALLOWED_REGEX, t_all) or re.search(r"\b(?:wwe|aew|tna|impact|smackdown|wrestlemania|monday\s+night\s+raw)\b", t_all)):
            return None
        elif re.search(r"\bserie\s*b(?:kt)?\b", t_all):
            return None
        return sport_name

    if cl:
        for sport, patterns in REGOLE_SPORT:
            if sport != "Calcio" and any(re.search(pat, cl) for pat in patterns):
                res = valida_sport(sport)
                if res is not None:
                    return res
    for sport, patterns in REGOLE_SPORT:
        if any(re.search(pat, tl_all) for pat in patterns):
            res = valida_sport(sport)
            if res is not None:
                return res
    if cl:
        for sport, patterns in REGOLE_SPORT:
            if any(re.search(pat, f"{tl_with_cats} {t_lat}") for pat in patterns):
                res = valida_sport(sport)
                if res is not None:
                    return res
    if canale_solo_sport and re.search(r"(\bx\b|vs\.?|×|\s-\s|\s–\s|\s—\s|\s·\s|\s@\s|\s/\s|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}-[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,})", tl_all):
        if re.search(r"\bserie\s*b(?:kt)?\b", t_all) or re.search(BASKET_FEMMINILE_REGEX, t_all) or re.search(BR_VOLLEY_EXCL_REGEX, t_all):
            return None
        return "Match Sconosciuto"
    return None


BASKET_INTL_REGEX = r"\b(?:nba|eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|fiba\s+europe\s+cup|basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|fiba|mondiali|world\s+cup|europei|eurobasket|olimp|ncaa|march\s+madness)\b"
