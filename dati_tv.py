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

# FINESTRA 3 GIORNI ESATTI (Oggi + Domani + Dopodomani in Europe/Rome)
DAYS_WINDOW = 3
NOW = datetime.now(ROME_TZ)
MIN_DT = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
MAX_DT = MIN_DT + timedelta(days=DAYS_WINDOW) - timedelta(seconds=1)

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
        except Exception:
            pass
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

ABA_EXCL_REGEX = (
    r"\b(?:aba\s*(?:liga|league)(?:\s*[12])?|adriatic\s+league|"
    r"[žz]ivinice|primorje(?:\s*1945)?|zlatibor|cedevita\s+junior|virtus\s+zagreb|"
    r"sutjeska|[šs]iroki|helios\s+dom[žz]ale|dubai\s*[-–—]\s*bosna|bosna\s*[-–—]\s*dubai)\b"
)

BANNED_EVENT_RE = re.compile(
    r"\b(?:hyrox|liga\s+betclic|ta[çc]a\s+das\s+favelas|taca\s+das\s+favelas|super\s+league\s+basketball|maratona|marathon|"
    r"the\s+six\b|naver\s*x\s*hyundai|six\s+queens\s+slam|"
    r"mlb\s+(?:ultimate|classic|25)\b|ultimate\s+lineup|takes?\s+a\s+look|greatest\s+postseason|"
    r"christmas\s+day\s*[-–—]?\s*(?:smg|msg)|basket\s+room|tutti\s+convocati|fantacalcio\s+night|"
    r"washington\s+spirit|kansas\s+city\s+current|\bnwsl\b|"
    r"warrington\s+wolves|wakefield\s+trinity|wigan\s+warriors|st\.?\s*helens|leeds\s+rhinos|hull\s+(?:kr|fc)|"
    r"leigh\s+leopards|catalans\s+dragons|castleford\s+tigers|huddersfield\s+giants|bradford\s+bulls|betfred\s+super\s+league|rugby\s+league|"
    r"big\s+bang\s+theory|teorema\s+del\s+football|darts\s+features?|darts\s+helden|world\s+record|look\s+ahead\s+to\s+the\s+upcoming|wraparound|hl\s+sail\s+gp|"
    r"winning\s+moments|greatest\s+spells|ben\s+stokes\s+special|jimmy\s+anderson|nba\s+tip\s*[-–—]?\s*off|sky\s+calcio\s+club|la\s+visione\s+di\s+orsato|"
    r"pi[ùu]\s+di\s+una\s+promessa|luigi\s+suigo|nhl[\s-]*sirkus|swimming\s+lessons|tralala|"
    r"garfield|eregalerij|zappsport|aflevering|avlevering|kin\.\s*schedion|tainia|"
    r"ricorda(?:no)?|il\s+20\d{2}\s+dell['’]|il\s+campione\s+di\s+tutto|un\s+tuffo\s+nella\s+storia|is\s+back|"
    r"superliga\s+graz|graz\s*[-–—]\s*panthers|panthers\s*[-–—]\s*graz|f[üu]rstenfeld|raiffeisen\s+graz|eagles\s+graz|"
    r"aba\s*(?:liga|league)(?:\s*[12])?|adriatic\s+league|[žz]ivinice|primorje(?:\s*1945)?|zlatibor|cedevita\s+junior|virtus\s+zagreb|dubai\s*[-–—]\s*bosna|bosna\s*[-–—]\s*dubai|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|riunione\s+internazionale|ekaterinburg|"
    r"chevalier\s+au\s+prince|prince[-\s]+chevalier|migali|l'épée\s+ou\s+la\s+plume|"
    r"bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers|manchester\s+basketball|"
    r"daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar|balingen|erlangen|ostrowia|"
    r"cricket\s+reload|tnt\s+sports\s+reload|the\s+ultimate\s+fighter|wbbl\s*hlts|radiocronaca|pre\s*-\s*game|football\s*-\s*b[üu]hne|"
    r"agenda\s+setters|unfiltered:|multichampions|rob\s*&\s*romesh|zin\s+in\s+zappelin|kinderen\s+avontuur|entertainment\s+factual|"
    r"evropi\s*-\s*uefa\s+ligi|estudio\s+estadio|tablero\s+deportivo|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|"
    r"members[\s-]*only|claro\s*sports|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily|football\s+goes\s+retro|"
    r"30\s+years\s+of|date\s+with\s+destiny|higlights|outre\s*-\s*atlantique|ange\s*-\s*yoan|futebol\s+de\s+base|calcio\s+de\s+base|"
    r"sport\s+review|pro\s+football|pro\s+hockey|zoh\s+mil[áa]no|highlighty|zo\s+z[áa]znamu|"
    r"a-?league(?:\s+(?:men|women))?|australian\s+a-?league|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix|"
    r"delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra|wwe|aew|tna\s+wrestling|impact\s+wrestling|smackdown|wrestlemania|monday\s+night\s+raw|"
    r"nbb|novo\s+basquete\s+brasil|bras[ií]lia\s*[-–—]\s*sesi\s+bauru|sesi\s+bauru\s*[-–—]\s*bras[ií]lia|abo\s+qir\s+semad|abu\s+qir\s+semad|"
    r"crouchy\s+(?:and|vs\.?)\s+cole|crouch\s+v\.?\s+cole|ebony\s+rainford[- ]*brent|my\s+icon|"
    r"carsten\s+fu[ßs]{1,2}|taktik\s*[-–—]\s*fans|pub\s*[-–—]\s*feeling|jovens\s+talentos|"
    r"speciale\s+(?:il\s+202\d\s+)?atletica|una\s+stagione\s+da|oltre\s+l['’]oro|la\s+forza\s+dell['’]acqua)\b",
    re.I,
)

PAROLE_DA_ESCLUDERE = [
    "the six", "naver x hyundai", "mlb ultimate", "ultimate lineup", "mlb 25", "takes a look",
    "greatest postseason", "christmas day - msg", "christmas day smg", "washington spirit",
    "kansas city current", "warrington wolves", "wakefield trinity", "betfred super league",
    "rugby league", "tutti convocati", "fantacalcio night", "basket room",
    "big bang theory", "teorema del football", "darts features", "darts helden",
    "winning moments", "greatest spells", "ben stokes special", "jimmy anderson",
    "nba tip-off", "nba tip - off", "sky calcio club", "la visione di orsato",
    "più di una promessa", "piu di una promessa", "luigi suigo", "nhl-sirkus",
    "swimming lessons", "tralala", "superliga graz", "aba league", "aba liga",
    "garfield", "eregalerij", "zappsport", "un tuffo nella storia", "il campione di tutto",
    "telegiornale", "tg1", "tg2", "tg3", "tagesschau", "heute-journal", "meteo", "teleshopping",
    "stirile digi sport", "știrile digi sport", "fotbal club", "futbol club", "morning footy",
    "attacking third", "box 2 box", "call it what you want", "the ultimate fighter", "agenda setters",
    "tnt sports reload", "cricket reload", "radiocronaca", "pre-game", "football - bühne",
    "estudio estadio", "tablero deportivo", "sportyshow", "football goes retro",
    "zo záznamu", "highlighty", "wrestlemania", "smackdown", "monday night raw",
]

TITLE_ONLY_EXCLUDE_REGEX = (
    r"\b(?:notizie|notiziario|news|tg|rassegna\s+stampa|edizioni\s+del\s+tg|vorbericht\w*|nachbericht\w*|analyse\w*|losowanie|experte|"
    r"admiral\s+quiz|quiz|r[eé]sz|ep\.?\s*\d+|s\d+\s*e\d+|aflevering|avlevering|puntata|ricorda(?:no)?|speciale|documentari\w*|docufilm|"
    r"eregalerij|zappsport|garfield|tain[ií]a|ταιν[ίι]α|κινο[ύυ]μενα|κωμωδ[ίι]α|"
    r"știri\w*|stiri\w*|haber\w*|zpr[áa]vy|spr[áa]vy|h[íi]rad[óo]|vesti|"
    r"ειδ[ήη]σεις|x[əe]b[əe]r\w*|pregled|najava|punkte|reload|hlts|higlights|highlighty|antevis[ãa]o|informa[çc][ãa]o|magazyn|magaz[íi]n|radiocronaca|wrap|premios|programa|s[úu]hrn|ohlasy)\b"
)

NON_SPORT_CATS_REGEX = (
    r"\b(?:films?|movies?|comedyserie|sitcom|spielfilm|krimi|telenovel\w*|belgesel|dizi|tain[ií]a|ταιν[ίι]α|dokument|"
    r"kin\.\s*schedion|κιν\.\s*σχεδ[ίι]ων|κινο[ύυ]μενα|κωμωδ[ίι]α|vide|muziek|music|jeugd\w*|kids|children|"
    r"feuilleton|t[ée]l[ée]film|dessin\s*anim[ée]?|com[ée]die|aventure|drame|jeunesse|enfants|animation|carton[ei]|bambini|ragazzi|kinder\w*|avontuur|factual|entertainment|"
    r"[a-zäöüß-]*schraubersoap|[a-zäöüß-]*soap|[a-zäöüß-]*dokureihe|doc\.?\s*sport|sport\s+doc|"
    r"s[ée]ries?|serial|(?<!s[eé]rie\s)\bserie(?!\s*[abc123])|"
    r"comedy|commedia|show(?!\s+jumping)|reality|intrattenimento|divertissement|unterhaltung|divertisment|fiction|teatro|musica|musicais|premios|programa|"
    r"document[aá]ri\w*|documentar\w*|doku[a-zäöüß-]*|talk\s*show|rubrica|reportage[a-zäöüß]*|notiziario|[a-zäöüß]*magazin[es]?|magazyn\w*|magaz[íi]n|"
    r"music\s*&\s*radio|σειρ[άα]|ντοκιμαντ[έε]ρ|φιλμ|х/ф|т/с|м/ф|д/ф|д/с)\b"
)

LIVE_WORDS_REGEX = (
    r"\(\s*l\s*\)|\(\s*[\u0396\u03b6]\s*\)|"
    r"\b(?:diretta|live|rechtstreeks|in\s+direct|în\s+direct|direto|em\s+direto|ao\s+vivo|canl[ıi]|"
    r"živě|naživo|přímý\s+přenos|priamy\s+prenos|élő|uživo|direktan\s+prenos|izravni\s+prijenos|v\s+živo|prenos|"
    r"drejtp[ëe]rdrejt|en\s+vivo|directo|na\s+żywo|ζωνταν[άα]|пряко|на\s+живо|во\s+живо|"
    r"пряма\s+трансляція|прямий\s+ефір|наживо|прямой\s+эфир|"
    r"otseülekanne|otse|tiesiogiai|tiesiogin[ėe]\s+transliacija|tiešraid[ēe]|bein\s+útsending|\u05e9\u05d9\u05d3\u05d5\u05e8\s+\u05d7\u05d9|"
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
    r"classic\s+(?:match|fight|bout|moments|fights)|fight\s+night\s+classic|greatest\s+fights|greatest\s+spells|winning\s+moments|best\s+fights|best\s+of|flashback|leggende|vault|"
    r"реприза|снимак|повтор\w*|запис\w*|обзор|итоги|t[əe]krar|icmal|partita\s+storica|match\s+storico|classic\s+match|archivio|amarcord|vintage|rewind|throwback|retro|memory\s*-\s*rai|memorial|kordus|siaran\s+ulang\w*)\b"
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
HOCKEY_U20_ALLOW_RE = r"\b(?:world\s+juniors?|iihf\s+(?:world\s+junior|u-?20)|(?:ms|msj|mistrovstv[íi]\s+sv[ěe]ta|mondiali|world\s+championship)[^.\n]{0,30}(?:u-?20|do\s*20|junior\w*|under\s*20)|u-?20[^.\n]{0,25}(?:hokej|hockey|ms\b|world))\b"

ESCLUDI_SPORT_REGEX = [
    r"\bhyrox\b", r"\bta[çc]a\s+das\s+favelas\b", r"\bliga\s+betclic\b", r"\bsuper\s+league\s+basketball\b",
    MASL_EXCL_REGEX, ABA_EXCL_REGEX,
    r"\b(?:a-?league(?:\s+(?:men|women))?|australian\s+a-?league|auckland\s+fc|sydney\s+fc|melbourne\s+(?:city|victory)|brisbane\s+roar|perth\s+glory|adelaide\s+united|wellington\s+phoenix)\b",
    r"\b(?:lusitanos|delta\s*[-–—]\s*lusitanos|campeonato\s+nacional\s+(?:de\s+)?honra|rugby\s+portugal)\b",
    r"\b(?:bristol\s+flyers|newcastle\s+eagles|leicester\s+riders|caledonia\s+gladiators|cheshire\s+phoenix|sheffield\s+sharks|london\s+lions|surrey\s+89ers)\b",
    r"\b(?:daikin\s+hbl|liqui\s+moly\s+hbl|handball-?bundesliga|orlen\s+superliga|eisenach|hannover-?burgdorf|g[öo]ppingen|lemgo|gummersbach|wetzlar|rhein-?neckar)\b",
    r"\bufc\s*(?:[1-9]\d?|1\d\d|2\d\d|3[01]\d)\b", r"\b(?:maratona|marathon|half\s*marathon|mezza\s+maratona)\b",
    r"\b(?:high\s*school|prep\s*school|sierra\s*canyon|eybl|ot7|3x3)\b",
    r"\b(?:tgl|atlanta\s+drive|los\s+angeles\s+golf|the\s+bay\s+golf|boston\s+common\s+golf|jupiter\s+links)\b",
    r"\b(?:j-?league|j[123]\s+league|we\s+league|b\.?\s*league)\b",
    r"\b(?:afl|aussie\s+rules|australian\s+rules|nrl|rugby\s+league|betfred\s+super\s+league|warrington\s+wolves|wakefield\s+trinity|netball|gaa|gaelic\s+football|hurling|camogie|bandy|floorball|florbal|innebandy|salibandy)\b",
    r"\b(?:ippica|horse\s*racing|h[íi]pica|pferderennen|galopp|gallop|trotto)\b",
    r"\bp[áa]del\b", r"\b(?:scacchi|chess|ajedrez|schach|xadrez|[ée]checs)\b",
    r"\b(?:surf|surfing|shortboard|longboard|wsl)\b",
    r"\bstu\s+pro\s+tour\b|\bskateboard\w*\b|\bstreet\s+league\s+skateboarding\b",
    r"\bkings?\s*(?:league|cup|world)\b",
    r"\b(?:beach\s*soccer|futebol\s+de\s+areia|f[úu]tbol\s+(?:de\s+)?playa|beach\s+football)\b",
    r"\b(?:hallenfu[ßs]{1,2}ball|kleinfeld|indoor\s+soccer|soccer\s+six|mini-?fotbal)\b",
    r"\bh[óo]quei\b|\b(?:roller\s+hockey|hockey\s+su\s+pista|field\s+hockey|hockey\s+su\s+prato)\b",
    r"\b(?:superliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei))\b|\bcopa\s+brasil\s+(?:de\s+)?v[ôo]lei\b",
    r"\b(?:basketbol\s+s[üu]per\s+ligi|sultanlar\s+ligi|efeler\s+ligi)\b",
    r"\b(?:karate|taekwondo|grappling|muay\s*thai|kickboxing|wwe|aew|tna\s+wrestling|smackdown|wrestlemania|monday\s+night\s+raw)\b",
    r"\b(?:f1h2o|motonautica|supercars|gt\s+world\s+challenge|novo\s+basquete\s+brasil|\bnbb\b)\b",
]

SECONDA_DIVISIONE_REGEX = (
    r"\b(?:primavera(?:\s*[12])?|campionato\s+primavera|coppa\s+italia\s+primavera|under\s*(?:23|21|20|19|18|17|16|15)|u-?(?:23|21|20|19|18|17|16|15)|"
    r"sub[-\s]?(?:23|21|20|19|18|17|16|15|14|13)|copinha|(?:uefa\s+)?youth\s*league|juniores|berretti|"
    r"junior|junioren|juniorky|juniorzy|"
    r"serie\s*a2|lvf\s*a2|a2\s*(?:credem|maschile|femminile|\(m\)|\(f\))|serie\s*a3|lega\s+pro|serie\s*c\d?|serie\s*c\s*now|coppa\s+italia\s+serie\s+c|"
    r"2\.?\s*bundesliga|zweite\s*bundesliga|bundesliga\s*2|2\.?\s*bl|3\.?\s*liga|regionalliga|oberliga|segunda\s*divisi[óo]n|laliga\s*hypermotion|laliga\s*2|primera\s*federaci[óo]n|primera\s*rfef|segunda\s*rfef|"
    r"ligue\s*2|ligue\s*3|(?:efl|sky\s*bet)\s*championship|league\s*one|league\s*two|national\s+league|challenge\s*league|challenger\s*pro\s*league|1b\s*pro\s*league|"
    r"eerste\s*divisie|keuken\s*kampioen|liga\s*portugal\s*2|segunda\s*liga|tff\s*[123]\.?\s*lig|trendyol\s*1\.?\s*lig|nesine\s*[23]\.?\s*lig|"
    r"g[\s-]*league|\bdel2\b|swiss\s*league|s[ée]rie\s*[cd]|serie\s*[cd]|(?:brasileir[ãa]o|campeonato\s+brasileiro)\s*s[ée]rie\s*b|second\s+division|2nd\s*division)\b"
)

AZERBAIJAN_CALCIO_REGEX = r"\b(?:misli\s+premyer|azerbaijan\s+(?:premier|cup|league)|qaraba[ğg]|qarabag|neft[çc]i|sumqay[ıi]t)\b"
TR_MINOR_CALCIO_REGEX = r"\b(?:1\.?\s*lig|trendyol\s*1\.?\s*lig|2\.?\s*lig|nesine|[çc]orum|erzurumspor|pendikspor|band[ıi]rmaspor|sakaryaspor|kocaelispor|boluspor|amedspor|ankarag[üu]c[üu]|gen[çc]lerbirli[ğg]i|manisa\s*f(?:k|utbol)|ke[çc]i[öo]reng[üu]c[üu]|ümraniyespor|istanbulspor|bodrum\s*fk|adanaspor|hatayspor|sivasspor)\b"
POLAND_CALCIO_REGEX = r"\b(?:ekstraklasa|pko\s+bp|puchar\s+polski|polska\s+liga|legia\s+wars\w*|lech\s+pozna[ńn]|rak[óo]w|jagiellonia|widzew|cracovia|wis[łl]a\s+krak[óo]w)\b"
DANISH_CALCIO_REGEX = r"\b(?:3f\s+superliga|superligaen|dbu\s+pokalen|viborg|s[øo]nderjyske|randers|silkeborg|vejle|lyngby)\b"
CYPRUS_CALCIO_REGEX = r"\b(?:cyta\s+championship|cyprus\s+first|apoel|omonia|pafos|anorthosis|aek\s+larnaca|apollon\s+limassol|ael\s+limassol|aris\s+limassol)\b"
SLOVAKIA_CALCIO_REGEX = r"\b(?:nik[eé]\s+liga|slovnaft\s+cup|[žz]ilina|podbrezov[áa]|slovan\s+bratislava|spartak\s+trnava|dunajsk[áa]\s+streda|ru[žz]omberok)\b"
CZECH_CALCIO_REGEX = r"\b(?:chance\s+liga|fortuna\s+liga|mol\s+cup|1\.?\s*(?:[čc]esk[áa]|ceska)\s+liga|slavia\s+prag\w*|slavia\s+praha|sparta\s+prag\w*|sparta\s+praha|viktoria\s+plze[ňn]|ban[íi]k\s+ostrava|slovan\s+liberec|mlad[áa]\s+boleslav|sigma\s+olomouc|jablonec|bohemians|hradec\s+kr[áa]lov[ée]|teplice|karvin[áa]|pardubice|slov[áa]cko|dukla\s+praha|fc\s+zl[íi]n)\b"
HUNGARY_CALCIO_REGEX = r"\b(?:otp\s+bank\s+liga|fizz\s+liga|\bnb\s*(?:i|1)\b|magyar\s+kupa|ferencv[áa]ros|gy[őo]ri\s+eto|zalaegerszeg|honv[ée]d|mtk|debrecen|[úu]jpest|paks|di[óo]sgy[őo]r|feh[ée]rv[áa]r)\b"
CROATIA_CALCIO_REGEX = r"\b(?:supersport\s+hnl|\bhnl\b|prva\s+hnl|hrvatski\s+nogometni\s+kup|hajduk|rijeka|osijek|dinamo\s+zagreb|slaven\s+belupo|istra\s+1961|lokomotiva\s+zagreb|gorica|vara[žz]din)\b"
RUSSIA_CALCIO_REGEX = r"\b(?:russian\s+premier|\brpl\b|zenit|spartak\s+mosc\w*|cska\s+mosc\w*|krasnodar|rubin\s+kazan)\b"
AUSTRIA_CALCIO_REGEX = r"\b(?:admiral\s+bundesliga|[öo]sterreichische\s+bundesliga|[öo]fb[\s-]*cup|rapid\s+wien|austria\s+wien|sturm\s+graz|wolfsberger|hartberg|salzburg)\b"
AUSTRIA_BASKET_REGEX = r"\b(?:win2day\s+basketball|basketball\s+superliga|superliga\s+graz|dukes\s+klosterneuburg|gunners\s+oberwart|swans\s+gmunden)\b"
SERBIA_CALCIO_REGEX = r"\b(?:mozzart\s+bet\s+super|superliga\s+srbije|kup\s+srbije|vojvodina|[čc]ukari[čc]ki|radni[čc]ki|partizan|stella\s+rossa|crvena\s+zvezda)\b"
ALBANIA_CALCIO_REGEX = r"\b(?:kategoria\s+superiore|abissnet\s+superiore|kupa\s+e\s+shqip[ëe]ris[ëe]|kosovo\s+superliga|\btirana\b|partizani|dinamo\s+city|vllaznia|egnatia|teuta|sk[ëe]nderbeu|elbasani|feronikeli|drenica|ballkani|llapi|prishtina|drita|gjilani)\b"
MONTENEGRO_CALCIO_REGEX = r"\b(?:prva\s+crnogorska|1\.?\s*cfl|sutjeska|budu[ćc]nost\s+podgorica)\b"
COLOMBIA_CALCIO_REGEX = r"\b(?:liga\s+betplay|copa\s+colombia|atl[ée]tico\s+nacional|millonarios|am[ée]rica\s+de\s+cali)\b"
UK_MINOR_CALCIO_REGEX = r"\b(?:nifl|irish\s+premiership|irish\s+cup|cymru\s+(?:premier|south|north)|welsh\s+(?:cup|premier)|scottish\s+(?:championship|league\s+(?:one|two)|challenge\s+cup)|bangor|linfield|glentoran|larne|aldershot\s+town|woking|ebbsfleet|dagenham|wealdstone|solihull\s+moors)\b"
SPAIN_MINOR_CALCIO_REGEX = r"\b(?:celta\s+fortuna|villarreal\s+(?:cf\s+)?b\b|bar[çc]a\s+atl[èe]tic|real\s+madrid\s+castilla|primera\s+rfef|segunda\s+rfef)\b"
BOSNIA_CALCIO_REGEX = r"\b(?:premijer\s+liga\s+bih|wwin\s+liga|[šs]iroki\s+brijeg|vele[žz]\s+mostar|zrinjski|sloga\s+doboj|[žz]eljezni[čc]ar|borac\s+banja\s+luka|fk\s+sarajevo)\b"
CENTROAMERICA_CALCIO_REGEX = r"\b(?:liga\s+(?:nacional|bantrab)|xelaj[úu]|comunicaciones|antigua\s+gfc|cd\s+municipal|cd\s+motagua|deportivo\s+saprissa|alajuelense|herediano)\b"
SERBIA_BASKET_REGEX = r"\b(?:\bkls\b|ko[šs]arka[šs]ka\s+liga\s+srbije|mega\s+(?:mis|superbet)|fmp\s+beograd|borac\s+[čc]a[čc]ak)\b"
GREEK_BASKET_REGEX = r"\b(?:stoiximan\s+gbl|greek\s+basket|a1\s+ethniki|esake|promitheas|peristeri|kolossos|lavrio|karditsa|maroussi|panionios)\b"
TURKISH_BASKET_REGEX = r"\b(?:basketbol\s+s[üu]per\s+ligi|t[üu]rkiye\s+sigorta\s+basketbol|t[üu]rk\s+telekom|tofa[şs]|kar[şs][ıi]yaka|dar[üu][şs][şs]afaka|bah[çc]e[şs]ehir|petkim|merkezefendi|bursaspor|be[şs]ikta[şs]|anadolu\s+efes|fenerbah[çc]e|galatasaray)\b"
BASKET_EURO_CUPS_REGEX = r"\b(?:eurolega|euroleague|evroliga|(?:thy\s+)?avrupa\s+ligi|eurocup|fiba\s+europe\s+cup|basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|fiba\s+(?:world\s+cup|eurobasket|europei|mondiali)|europei|mondiali|eurobasket|world\s+cup|liga\s+endesa|acb|nba)\b"
BR_STATALE_CALCIO_REGEX = r"\b(?:paulist[ãa]o|campeonato\s+paulista|carioca|mineiro|ga[úu]cho|paranaense|catarinense|baiano|cearense|estadual|estaduais)\b"
BR_VOLLEY_EXCL_REGEX = r"\b(?:superliga\s+(?:feminin\w*|masculin\w*|brasileir\w*|de\s+v[ôo]lei)|copa\s+brasil\s+(?:de\s+)?v[ôo]lei)\b"
BR_VOLLEY_DOMESTIC_CLUBS_RE = r"\b(?:sada\s+cruzeiro|minas\s+t[êe]nis\s+clube)\b"
POLAND_VOLLEY_REGEX = r"\b(?:plusliga|tauron\s+liga|zaksa|jastrz[ęe]bski|asseco\s+resovia|projekt\s+warszawa|zawiercie|skra\s+be[łl]chat[óo]w)\b"
MEXICO_CALCIO_REGEX = r"\b(?:liga\s*mx|liga\s+bbva\s*mx|copa\s*mx|cruz\s+azul|club\s+am[ée]rica|chivas|guadalajara|tigres\s+uanl|monterrey|pumas\s+unam)\b"
PERU_CALCIO_REGEX = r"\b(?:liga\s*1\s+(?:te\s+apuesto|peru|per[úu])|alianza\s+lima|universitario\s+de\s+deportes|sporting\s+cristal)\b"
ROMANIA_CALCIO_REGEX = r"\b(?:superliga\s+rom[âa]niei|superliga\s+romania|cupa\s+rom[âa]niei|fcsb|cfr\s+cluj|universitatea\s+craiova|rapid\s+bucure[șs]ti|dinamo\s+bucure[șs]ti|farul|sepsi|o[țt]elul|petrolul)\b"
US_SOCCER_REGEX = r"\b(?:mls|major\s+league\s+soccer|usl\s+championship|us\s+open\s+cup|nwsl|washington\s+spirit|kansas\s+city\s+current|canadian\s+premier\s+league|leagues\s+cup)\b"
AFRICA_ARAB_CALCIO_REGEX = r"\b(?:saudi\s+pro\s+league|uae\s+pro\s+league|adnoc\s+pro\s+league|qatar\s+stars\s+league|egyptian\s+premier\s+league|botola\s+pro|psl\s+south\s+africa|al[\s-]?(?:hilal|nassr|ittihad|ahli|ahly|sadd|duhail|ain|wasl))\b"
UZBEK_CALCIO_REGEX = r"\b(?:uzbek\w*|uzbekistan|pakhtakor|nasaf)\b"
INDIAN_CALCIO_REGEX = r"\b(?:indian\s+super\s+league|\bisl\b|i-?league|mohun\s+bagan|east\s+bengal|kerala\s+blasters)\b"
VENEZUELA_CALCIO_REGEX = r"\b(?:liga\s+futve|caracas\s+fc|deportivo\s+t[áa]chira)\b"
ITALIAN_WATERPOLO_REGEX = r"\b(?:italia|italy|serie\s*a1|pro\s+recco|brescia|savona|ortigia|trieste|posillipo|sis\s+roma|orizzonte|plebiscito|coppa\s+italia)\b"
WATERPOLO_INTL_REGEX = r"\b(?:world\s+cup|division\s*[12]|world\s+aquatics|mondiali|world\s+championship|europei|european\s+championship|champions\s+league|euro\s*cup|olimp\w*)\b"
EQUI_ALLOWED_REGEX = r"\b(?:fei|world\s+cup|coppa\s+del\s+mondo|dressage|dressur|salto\s+ostacoli|show\s+jumping|eventing|nations\s+cup|mondiali|europei|olimp\w*|grand\s+prix\s+freestyle)\b"

HANDBALL_EURO_REGEX = (
    r"\b(?:ehf|ihf|champions\s+league|european\s+league|european\s+cup|europapokal|europei|europeo|europeu|euro\s*202\d|handball-?em|evropsko\s+prvenstvo|svetsko\s+prvenstvo|final\s*4|"
    r"cassano\s+magnago|albatro\s+siracusa|jomi\s+salerno|handball\s+erice|supercoppa\s+italiana|"
    r"danimarca|danmark|spagna|spanien|francia|france|norvegia|norway|svezia|sweden|olanda|netherlands|germania|germany|ungheria|hungary|polonia|polska|slovenia|montenegro|islanda|turchia|ucraina|grecia|croazia|hrvatska|romania|serbia|srbija|austria|svizzera|cechia|slovacchia|italia|italy|"
    r"magdeburg|flensburg|kiel|f[üu]chse|veszpr[ée]m|szeged|gy[őo]r\w*|kielce|wis[łl]a|aalborg|esbjerg|odense|ikast|metz|brest|nantes|montpellier|psg|bar[çc]a|sporting\s+cp|porto)\b"
)
HANDBALL_NAT_OR_CUP_RE = HANDBALL_EURO_REGEX
HOCKEY_ALLOWED_REGEX = r"\b(?:nhl|\blnh\b|winter\s+classic|all-?star|stadium\s+series|champions\s+hockey\s+league|\bchl\b|spengler\s*cup|coupe\s+spengler|euro\s+hockey\s+tour|karjala\s*cup|iihf|world\s+juniors?|world\s+championship|mondiali|ms\s+u-?20|msj|ms\s+do\s*20|olimp\w*|four\s+nations)\b"
GOLF_ALLOWED_REGEX = r"\b(?:the\s+masters|masters\s+tournament|pga\s+championship|u\.?s\.?\s+open|the\s+open(?:\s+championship)?|british\s+open|ryder\s+cup|solheim\s+cup|presidents\s+cup|pga\s+tour|dp\s+world\s+tour|lpga(?:\s+tour)?|liv\s+golf|fedex\s*cup|players\s+championship|irish\s+open|scottish\s+open|italian\s+open|open\s+d['’]italia)\b"
FUTSAL_ALLOWED_REGEX = r"\b(?:uefa\s+futsal|futsal\s+champions|champions\s+league|mondiali|world\s+cup|europei|euro\s*202\d|copa\s+am[ée]rica|serie\s*a\s+futsal)\b"
OLY_CUR_ALLOWED_REGEX = r"\b(?:mondiali|world\s+(?:curling|championship)|europei|european\s+curling|olimp\w*|grand\s+slam\s+of\s+curling|brier|scotties|coppa\s+del\s+mondo)\b"
OLY_SAIL_ALLOWED_REGEX = r"\b(?:america'?s?\s*cup|louis\s+vuitton\s+cup|sailgp|sail\s*gp|mondiali|world\s+(?:sailing|championship)|europei|olimp\w*|ocean\s+race|vend[ée]e\s+globe|coppa\s+del\s+mondo|world\s+cup)\b"
OLY_TRI_ALLOWED_REGEX = r"\b(?:wtcs|world\s+triathlon|t100|ironman\s+(?:world|70\.3\s+world)|mondiali|world\s+championship|europei|olimp\w*|coppa\s+del\s+mondo|world\s+cup)\b"
OLY_BADM_ALLOWED_REGEX = r"\b(?:bwf|world\s+tour|all\s+england|thomas\s+cup|uber\s+cup|sudirman\s+cup|mondiali|europei|olimp\w*|super\s*(?:1000|750|500|300))\b"
OLY_TT_ALLOWED_REGEX = r"\b(?:wtt|ittf|grand\s+smash|star\s+contender|wtt\s+champions|wtt\s+finals|mondiali|europei|olimp\w*)\b"
OLY_JUDO_ALLOWED_REGEX = r"\b(?:ijf|uww|grand\s+slam|grand\s+prix|world\s+masters|mondiali|europei|olimp\w*|coppa\s+del\s+mondo|world\s+cup)\b"

MAGAZINE_ALWAYS_REGEX = (
    r"[a-zäöüß]*magazin[es]?|magazyn\w*|magaz[íi]n|reportage[a-zäöüß]*|\bdoku[a-zäöüß-]*|\b(?:gala|awards?|premios|programa|ceremon\w*|premiazione|doc\.?\s*sport|sport\s+doc|"
    r"ricorda(?:no)?|il\s+campione\s+di\s+tutto|un\s+tuffo\s+nella\s+storia|is\s+back|eregalerij|zappsport|"
    r"fu[ßs]{1,2}ball[\s-]*talk|sport[\s-]*talk|canal\s+rugby\s+club|jour\s+de\s+rugby|les\s+meilleurs\s+moments|najlep[šs]ie\s+momenty|št[úu]dio|"
    r"matchnight|matchday\s+(?:live|show|highlights)|rubrica|rotocalco|approfondimento|talk\s*show|podcast|resenha|mesa\s+redonda|debate|apito\s+final|p[óo]s-?jogo|pr[ée]-?jogo|antevis[ãa]o|"
    r"pre-?game|post-?game|pre\s*-\s*game|post\s*-\s*game|b[üu]hne|day\s+\d+\s+wrap|the\s+big\s+break|radiocronaca|agenda\s+setters|unfiltered:|multichampions|multiliga|"
    r"domenica\s+sportiva|90[°º]?\s*minuto|novantesimo\s+minuto|pressing|dribbling|tutti\s+convocati|fantacalcio|calciomercato|sport\s*mediaset|tg\s*sport|studio\s*sport|processo\s+del\s+luned[ìi]|"
    r"si\s+live\s*24|si\s+motori|inside\s+(?:serie\s+a|laliga|premier|bundesliga|ligue|champions|europa|calcio|nfl|nba)|diretta\s+stadio|basket\s+room|"
    r"supertennis\s+(?:today|tg)|tennis\s+talk|tie\s+break|moviola|anteprima|prepartita|postpartita|pre-?gara|post-?gara|paddock|highlights|highlighty|sintesi|zona\s+gol|"
    r"doppelpass|fantalk|sky90|bundesliga\s+pur|zusammenfassung|r[üu]ckblick|vorschau|dokumentation|[ée]mission|r[ée]sum[ée]|avant-?match|apr[èe]s-?match|documentaire|preview|review|press\s+conference|weigh-?in|documentary|docuseries|all\s+access|behind\s+the\s+scenes|"
    r"ultimate\s+lineup|takes?\s+a\s+look|mlb\s+(?:ultimate|25)|christmas\s+day\s*[-–—]?\s*(?:smg|msg)|"
    r"the\s+big\s+interview|interview|entrevista|docufilm|stirile|știri\w*|digi\s*show|fotbal\s+club|futbol\s+club|"
    r"pregled\s+kola|emisija|najava\s+programa|arena\s+specijal|sport\s+center|sportscenter|espn\s+fc|get\s+up|first\s+take|around\s+the\s+horn|pardon\s+the\s+interruption|losowanie|studio|"
    r"estudio\s+estadio|tablero\s+deportivo|sportyshow|beat\s+the\s+clock|football\s+goes\s+retro|sport\s+review|winning\s+moments|greatest\s+spells|tip\s*[-–—]?\s*off|sky\s+calcio\s+club|sirkus)\b|\bgoat:"
)

MAGAZINE_NO_MATCH_REGEX = r"[a-zäöüß]*sportstudio|\b(?:sportschau|champions\s+league\s+live|europa\s+league\s+live|conference\s+league\s+live|speciale\s+(?:calcio|sport|serie|moto|f1|formula|volley|basket|tennis|atletica)|focus\s+on|countdown|talk|studio|solo\s+calcio|show)\b"
CALCIO_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|london\s+city\s+lionesses|uwcl|wsl|nwsl|washington\s+spirit|kansas\s+city\s+current|d1\s+arkema|frauenfu[ßs]ball)\b"
CALCIO_FEMMINILE_TOP_RE = r"\b(?:uwcl|women'?s?\s+champions\s+league|uefa\s+women'?s?\s+champions\s+league|champions\s+league\s+(?:femminil[ei]|women|f[ée]minin[eo]?|frauen)|serie\s*a\s*(?:women|femminil[ei]|ebay)|(?:women'?s?\s+world\s+cup|fifa\s+women'?s?|mondiali\s+femminil[ei]|copa\s+mundial\s+femenin[ao]|women'?s?\s+euro|europei\s+femminil[ei]|uefa\s+women'?s?\s+euro|olimpiad\w*|olympic\w*))\b"
BASKET_FEMMINILE_REGEX = r"\b(?:femminil[ei]|feminino|feminina|femenin[ao]|f[ée]minin[eo]?|frauen|damen|women'?s?|woman|wnba|lbf|eurocup\s+women|euroleague\s+women|n[őo]i|kad[ıi]n\w*)\b"
PT_BASKET_REGEX = r"\b(?:liga\s+betclic|basquetebol\s+portugu[êe]s|oliveirense|ovarense|galitos|queluz|imortal|lusit[âa]nia|p[óo]voa)\b"
SWISS_LEAGUE_REGEX = r"\b(?:(?:brack\s+)?super\s+league|swiss\s+cup|schweizer\s+cup|coppa\s+svizzera|coupe\s+suisse)\b"
SWISS_CLUBS_REGEX = r"\b(?:servette|lausanne|losanna|basel|basilea|young\s+boys|lugano|luzern|lucerna|zurich|z[üu]rich|zurigo|st\.?\s*gallen|winterthur|sion|thun|grasshopper|yverdon|aarau|bellinzona|vaduz)\b"
EURO_CUPS_REGEX = r"\b(?:champions\s+league|ligue\s+des\s+champions|uwcl|europa\s+league|ligue\s+europa|conference\s+league|nations\s+league|liga\s+dos\s+campe[õo]es|mundial\s+de\s+clubes|club\s+world|cev(?:\s+cup|\s+challenge)?|vnl|liga\s+prvaka|liga\s+[šs]ampiona|e[uv]ropska\s+liga|konferencijska\s+liga|\bucl\b|\buel\b|\buecl\b|mondiali|world\s+cup|europei|euro\s*202\d|olimpiad\w*|olympic\w*|amichevol[ei]|testspiel|friendly)\b"

REGOLE_SPORT = [
    ("Equitazione", [r"\bequitazione\b", r"\bequestrian\b", r"\bdressage\b", r"\bdressur\b", r"\bsalto\s+ostacoli\b", r"\bshow\s+jumping\b", r"\bspringreiten\b", r"\bconcorso\s+completo\b", r"\beventing\b", r"\bfei\s+(?:world\s+cup|dressage|jumping|eventing|tv)\b"]),
    ("Cricket", [r"\bcricket\b", r"\bicc\b", r"\bt20i?\b", r"\bodi\b(?=.*\b(?:cricket|match|series|world\s+cup|icc|india|australia|england|pakistan|south\s+africa|new\s+zealand)\b)", r"\bipl\b", r"\bbig\s*bash\b", r"\bkfc\s*bbl\b", r"\bbbl\b(?!.*(?:berlin|hamburg|towers|ulm|bayern|bonn|chemnitz|ludwigsburg|oldenburg|braunschweig|alba|bamberg|w[üu]rzburg|vechta|basket))", r"\b(?:renegades|scorchers|sixers|hurricanes|strikers|super\s+smash)\b", r"\btest\s+cricket\b", r"\btest\s+series\b", r"\bboxing\s+day\s+test\b"]),
    ("Tiro a Segno", [r"\btiro\s+a\s+segno\b", r"\btiro\s+a\s+volo\b", r"\bshooting\b", r"\bissf\b", r"\bcarabina\b", r"\bpistola\b(?=.*\b(?:10|25|50|metr|issf|world\s+cup|coppa|olimp)\b)", r"\bfossa\s+olimpica\b", r"\b(?:skeet|trap)\b(?=.*\b(?:issf|tiro|shooting|world\s+cup|olimp)\b)"]),
    ("Slittino", [r"\bslittino\b", r"\bluge\b", r"\brodeln\b", r"\brennrodeln\b", r"\bfil\s+luge\b", r"\bsanki\b", r"\bsan[ěe]\b"]),
    ("Bob & Skeleton", [r"\bbob\s+a\s+[24]\b", r"\bbob\b(?=.*\b(?:ibsf|skeleton|coppa\s+del\s+mondo|world\s+cup|weltcup|igls|cortina|winterberg|altenberg|sigulda|st\.?\s*moritz|manche|lauf)\b)", r"\bbobsleigh\b", r"\bskeleton\b", r"\bmonobob\b", r"\b(?:2er|4er)[\s-]*bob\b"]),
    ("College Football", [r"\bcollege football\b", r"\bncaa football\b", r"\bncaaf\b"]),
    ("Football Americano", [r"\bnfl\b", r"\bfoot us\b", r"\bfutebol americano\b", r"\bfootball americano\b", r"\bamerican football\b", r"\bsuper bowl\b", r"\bran football\b", r"\bred\s*zone\b"]),
    ("Formula 1", [r"\bformula 1\b", r"\bf[óo]rmula 1\b", r"\bformula uno\b", r"\bformel 1\b", r"\bformule 1\b", r"\bf1\b", r"\bformula\s*e\b", r"\be-?prix\b"]),
    ("MotoGP", [r"\bmotogp\b", r"\bmoto gp\b", r"\bmoto\s*2\b", r"\bmoto\s*3\b", r"\bmotomondiale\b", r"\bsuperbike\b", r"\bwsbk\b"]),
    ("Motorsport", [r"\b(?:formula\s*2|\bf2\b|fia\s+f2|wec\b|world\s+endurance|24\s*(?:ore|h|hours?)\s+(?:di\s+|du\s+|of\s+)?le\s*mans|indycar|indy\s*500|\bwrc\b|world\s+rally|rally[\s-]*(?:raid|monte[\s-]*carlo|dakar|sardegna|svezia|sweden|safari|finland|portugal|acropolis|japan|kenya|chile|croatia|estonia|roma|saudi)|rallye|dakar)\b"]),
    ("Snowboard", [r"\bsnowboard\w*\b", r"\bsnowboardcross\b", r"\bboardercross\b", r"\bparallel-?riesenslalom\b", r"\bgigante\s+parallelo\b", r"\bslalom\s+parallelo\b"]),
    ("Sci Freestyle", [r"\bski[\s-]*cross\b", r"\bskicross\b", r"\bfreestyle[\s-]*ski\w*\b", r"\bfreeski\w*\b", r"\bsci\s+freestyle\b", r"\bski\s+acrobatique\b", r"\bmoguls\b", r"\bdual\s+moguls\b", r"\baerials\b", r"\bslopestyle\b", r"\bhalf[-\s]*pipe\b", r"\bbig\s*air\b"]),
    ("Sci Alpino", [r"\bsci\s+alpino\b", r"\bski\s+alpin\w*\b", r"\balpine\s+ski\w*\b", r"\bski[\s-]*weltcup\b", r"\bslalom\b", r"\bdiscesa(?:\s+libera)?\b", r"\bdescente\b", r"\bdownhill\b", r"\bsuper-?g\b", r"\briesenslalom\b", r"\bslalom\s+g[ée]ant\b", r"\bgiant\s+slalom\b", r"\bslalom\s+gigante\b", r"\babfahrt\b", r"\b3\s*tre\b", r"\bmadonna\s+di\s+campiglio\b", r"\bcoppa\s+del\s+mondo\s+di\s+sci\b"]),
    ("Salto con gli Sci", [r"\b(?:salto\s+con\s+gli\s+sci|skispringen|ski\s+jump(?:ing)?|saut\s+[àa]\s+ski|skoki(?:\s+narciarskie)?|skoky\s+na\s+ly[žz][íi]ch|vierschanzentournee|four\s+hills|quattro\s+trampolini)\b"]),
    ("Biathlon & Fondo", [r"\b(?:biathlon|biatlon|sci\s+di\s+fondo|langlauf|ski\s+de\s+fond|cross[\s-]*country(?:\s+ski\w*)?|b[ěe]h\s+na\s+ly[žz][íi]ch|biegi\s+narciarskie|combinata\s+nordica|nordic\s+combined|nordische\s+kombination|combin[ée]\s+nordique|seversk[áa]\s+kombinace|gundersen|ski\s+classics|tour\s+de\s+ski)\b"]),
    ("Pattinaggio", [r"\b(?:short[\s-]*track|speed\s+skating|figure\s+skating|pattinaggio|schaatsen|skating\s+isu|isu\s+(?:world\s+cup|grand\s+prix|championship)|eiskunstlauf|eisschnelllauf|krasobruslen[íi]|rychlobruslen[íi]|[łl]y[żz]wiarstwo)\b"]),
    ("Curling", [r"\bcurling\b"]),
    ("Pallanuoto", [r"\bpallanuoto\b", r"\bwater\s*polo\b", r"\bwasserball\b", r"\bwaterpolo\b", r"\bv[íi]zilabda\b", r"\bsutopu\b", r"\bvaterpolo\b", r"\bpro\s+recco\b", r"\ban\s+brescia\b"]),
    ("Pallavolo", [r"\bpallavolo\b", r"\bvolley\b", r"\bvolleybal\b", r"\bvolleyball\b", r"\bbeach\s*volley\b", r"\bbeach\s+pro\s+tour\b", r"\bv[ôo]lei\b", r"\bv[óo]leibol\b", r"\bvolei\b", r"\bvoleybol\b", r"\bodbojka\b", r"\bvolejbal\b", r"\bsiatk[óo]wka\b", r"\bcev\b", r"\bsuperlega\b", r"\blvf\b", r"\bvnl\b"]),
    ("College Basket (NCAA)", [r"\b(?:college\s+basket\w*|men'?s\s+college\s+basket\w*|ncaa\s+basket\w*|ncaab|ncaaw|march\s+madness)\b"]),
    ("NBA", [r"\bnba\b", r"\bwnba\b", r"\bcrunch\s*time\b"]),
    ("Basket", [r"\bbasket\b", r"\bbasketboll\b", r"\bb[áa]squet\b", r"\bbasquete\b", r"\bbaloncesto\b", r"\bpallacanestro\b", r"\bbasketball\b", r"\bbasketbal\b", r"\bbaschet\b", r"\bkos[áa]rlabda\b", r"\bbasketbol\b", r"\bko[šs]arka\b", r"\beurolega\b", r"\beuroleague\b", r"\bevroliga\b", r"\beurocup\b", r"\bfiba\b", r"\blega basket\b", r"\blba(?:\s*tv)?\b", r"\bliga endesa\b", r"\bliga acb\b", r"\bacb\b", r"\bbasketball champions league\b", BASKET_EU_CLUBS_FIX_RE]),
    ("Tennistavolo", [r"\b(?:tennistavolo|table\s+tennis|ping\s+pong|\bwtt\b|ittf)\b"]),
    ("Badminton", [r"\b(?:badminton|bwf|thomas\s+cup|uber\s+cup|sudirman\s+cup|all\s+england)\b"]),
    ("Tennis", [r"\btennis\b", r"\bt[êe]nis\b", r"\btenis\b", r"\batp\b", r"\bwta\b", r"\bcoppa davis\b", r"\bdavis cup\b", r"\bbillie jean king\b", r"\broland garros\b", r"\bwimbledon\b", r"\baustralian open\b", r"\bus open\b", r"\bunited cup\b"]),
    ("Hockey su ghiaccio", [r"\b(?:hockey|eishockey|hokej|jégkorong|nhl|lnh|chl|spengler\s*cup|euro\s+hockey\s+tour|world\s+juniors?|ms\s+u-?20|msj|winter\s+classic|stadium\s+series)\b"]),
    ("Pallamano", [r"\b(?:pallamano(?:tv)?|handball|handbal|handboll|h[åa]ndbold|rukomet|k[ée]zilabda|h[áa]zen[áa]|h[áa]dzan[áa]|andebol|balonmano|hentbol|pi[łl]ka\s+r[ęe]czna)\b", PALLAMANO_IT_SUPERCOPPA_RE]),
    ("Rugby", [r"\b(?:rugby|six nations|sei nazioni|top\s*14|united\s+rugby\s+championship|\burc\b|dreigiau|caerdydd|gweilch|ospreys|scarlets|munster|leinster|investec\s+champions|champions\s+cup|challenge\s+cup|premiership\s+rugby|serie\s*a\s*[eé]lite|the\s+rugby\s+channel)\b"]),
    ("Boxe", [r"\b(?:boxe|boxing|boxeo|boxen|pugilato|pugilismo|boks|matchroom|queensberry|top\s*rank|bare\s*knuckle|bkfc|title\s+fight|world\s+title|europeo\s+ebu|pesi\s+(?:massimi|medi|welter|leggeri|piuma)|heavyweight|welterweight|middleweight)\b"]),
    ("UFC & MMA", [r"\bufc\b", r"\bmma\b", r"\bpfl\b", r"\bbellator\b", r"\boktagon\b", r"\bone\s*championship\b", r"\bcage\s*warriors\b"]),
    ("Judo & Lotta", [r"\b(?:judo|ijf|lotta\s+(?:greco-?romana|libera|olimpica)|uww|olympic\s+wrestling|freestyle\s+wrestling|greco-?roman\s+wrestling)\b"]),
    ("Triathlon", [r"\b(?:triathlon|ironman|t100|world\s+triathlon|wtcs)\b"]),
    ("Vela", [r"\b(?:vela|sailing|sailgp|sail\s*gp|america'?s?\s*cup|louis\s+vuitton\s+cup|regat[ae]|regatta|vend[ée]e\s+globe|ocean\s+race)\b"]),
    ("Nuoto", [r"\b(?:nuoto|swimming|zwemmen|world\s+aquatics|úszás|natação|tuffi|diving)\b"]),
    ("Atletica", [r"\b(?:atletica|athletics|atletiek|atlétika|atletism|leichtathletik|diamond league|world\s+athletics|corsa\s+campestre|veldlopen|europei\s+di\s+cross)\b"]),
    ("Ciclismo", [r"\b(?:ciclismo|cycling|kerékpár|wielrennen|veldrijden|x2o\s+badkamers|badkamers\s+trofee|azencross|loenhout|heusden-?zolder|zolder|gavere|namur|diegem|besan[çc]on|baal|zonhoven|superprestige|exact\s+cross|ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|giro d'italia|tour de france|vuelta)\b"]),
    ("Baseball", [r"\b(?:baseball|mlb|softball|wbsc)\b"]),
    ("Golf", [r"\b(?:golf|pga|dp\s+world\s+tour|lpga|liv\s+golf|ryder\s+cup|solheim\s+cup|presidents\s+cup|the\s+masters|masters\s+tournament)\b"]),
    ("Snooker & Darts", [r"\b(?:snooker|darts|freccette|pikado)\b"]),
    ("Ginnastica", [r"\b(?:ginnastica|gymnastics|turnen)\b"]),
    ("Scherma", [r"\b(?:scherma|fencing|fechten|esgrima|escrime|szermierka|fioretto|sciabola|federscherma|fencing\s*tv|\bfie\b)\b"]),
    ("Canottaggio", [r"\b(?:canottaggio|canoa|rowing|kanu)\b"]),
    ("Futsal", [r"\b(?:futsal|calcio\s+a\s*5|futebol\s+de\s+sal[ãa]o|f[úu]tbol\s+sala)\b"]),
    ("Calcio", [
        r"\bcalcio\b", r"\bfutebol\b", r"\bf[úu]tbol\b", r"\bfootball\b", r"\bsoccer\b", r"\bfu[ßs]ball\b", r"\bvoetbal\b", r"\bfotbal\b", r"\bnogomet\b", r"\bfudbal\b", r"\bpi[łl]ka\s+no[żz]na\b",
        r"\bserie a\b", r"\bserie b(?:kt)?\b", r"\bcoppa italia\b", r"\bsupercoppa\b", r"\bs[üu]per\s*kupa\b", r"\bchampions league\b", r"\beuropa league\b", r"\bconference league\b", r"\bnations league\b",
        r"\bscottish\s+premiership\b", r"\bpremier league\b", r"\bbundesliga\b", r"\bdfb-?pokal\b", r"\blaliga\b", r"\bla liga\b", r"\bligue 1\b", r"\beredivisie\b",
        r"\bjupiler\b", r"\bcroky cup\b", r"\bliga portugal\b", r"\bfa cup\b", r"\bcopa del rey\b", r"\bs[üu]per lig\b", r"\bt[üu]rkiye kupas[ıi]\b",
        r"\bbrasileir[ãa]o\b", r"\blibertadores\b", r"\bsudamericana\b",
        r"\b(?:club\s+brugge|charleroi|anderlecht|gent|hearts|hibernian|celtic|rangers|feyenoord|ajax|psv|benfica|porto|sporting|galatasaray|fenerbahce|besiktas|trabzonspor)\b",
    ]),
]

WINTER_VENUES = [
    ("3Tre", "Madonna di Campiglio"), ("3tre", "Madonna di Campiglio"), ("Campiglio", "Madonna di Campiglio"),
    ("Snow Ruyi", "Snow Ruyi (Cina)"), ("Zhangjiakou", "Snow Ruyi (Cina)"), ("Chongli", "Snow Ruyi (Cina)"),
    ("Bergisel", "Innsbruck"), ("Igls", "Innsbruck"), ("Innichen", "San Candido"), ("San Candido", "San Candido"),
    ("Le Grand-Bornand", "Annecy"), ("Le Grand Bornand", "Annecy"), ("Grand-Bornand", "Annecy"),
    ("Nové Město", "Nové Město"), ("Nove Mesto", "Nové Město"), ("Anterselva", "Anterselva"), ("Antholz", "Anterselva"),
    ("Val d'Isère", "Val d'Isère"), ("Val d'Isere", "Val d'Isère"), ("Titisee-Neustadt", "Titisee-Neustadt"),
    ("Toblach", "Dobbiaco"), ("Sankt Moritz", "St. Moritz"), ("Val di Fiemme", "Val di Fiemme"),
    ("Plan de Corones", "Kronplatz"), ("Königssee", "Königssee"), ("Konigssee", "Königssee"),
    *[(v, v) for v in (
        "Innsbruck", "Beaver Creek", "Killington", "Tremblant", "Copper Mountain", "Gurgl", "Sölden", "Levi",
        "Courchevel", "Val Gardena", "Alta Badia", "Madonna di Campiglio", "Bormio", "Gosau", "St. Moritz",
        "Adelboden", "Wengen", "Kitzbühel", "Schladming", "Garmisch", "Cortina", "Kronplatz", "Kranjska Gora",
        "Flachau", "Semmering", "Kvitfjell", "Crans-Montana", "Carezza", "Davos", "Lillehammer", "Ruka",
        "Kontiolahti", "Sigulda", "Winterberg", "Altenberg", "Hochfilzen", "Annecy", "Pokljuka", "Oslo",
        "Heerenveen", "Wisla", "Engelberg", "Willingen", "Klingenthal", "Zakopane", "Oberstdorf", "Bischofshofen",
        "Planica", "Oberhof", "Ruhpolding", "Lenzerheide", "Dobbiaco", "Val Thorens", "Arosa", "Reiteralm",
        "Sapporo", "PyeongChang", "Lake Placid", "Lake Louise", "Whistler", "Aspen", "Park City", "Falun", "Lahti",
    )],
]

WRC_VENUES = [
    (r"\bmonte[\s-]*carlo\b|\bgap\b", "Rallye Monte-Carlo"), (r"\bsweden\b|\bsvezia\b", "Rally Sweden"),
    (r"\bsafari\b|\bkenya\b", "Safari Rally Kenya"), (r"\bcroatia\b|\bcroazia\b", "Croatia Rally"),
    (r"\bcanari\w*\b", "Rally Islas Canarias"), (r"\bportugal\b|\bportogallo\b", "Rally de Portugal"),
    (r"\bjapan\b|\bgiappone\b", "Rally Japan"), (r"\bacropolis\b|\bgreece\b|\bgrecia\b", "Acropolis Rally"),
    (r"\bestonia\b", "Rally Estonia"), (r"\bfinland\w*\b", "Rally Finland"), (r"\bparaguay\b", "Rally del Paraguay"),
    (r"\bchile\b|\bcile\b", "Rally Chile"), (r"\bsardegna\b|\bsardinia\b", "Rally Italia Sardegna"),
    (r"\bsaudi\b|\barabia\b", "Rally Saudi Arabia"), (r"\bcentral\s+europe", "Central European Rally"),
]

WRC_CALENDAR_2027 = [
    ((2027, 1, 20), (2027, 1, 25), "Rallye Monte-Carlo"),
    ((2027, 2, 17), (2027, 2, 22), "Rally Sweden"),
    ((2027, 3, 17), (2027, 3, 22), "Safari Rally Kenya"),
]

MOTORS_VENUES = [
    (r"\bvalencian?[ao]?\b", "GP Valencia"), (r"\bqatar\b|\blusail\b", "GP Qatar"), (r"\babu\s*dhabi\b", "GP Abu Dhabi"),
    (r"\bmisano\b", "GP San Marino"), (r"\bmugello\b", "GP Italia (Mugello)"), (r"\bmonza\b", "GP Italia (Monza)"),
    (r"\bimola\b", "GP Emilia-Romagna"), (r"\bsilverstone\b", "GP Gran Bretagna"), (r"\bmonaco\b|\bmontecarlo\b", "GP Monaco"),
    (r"\bspa[-\s]*francorchamps\b", "GP Belgio"), (r"\bsuzuka\b", "GP Giappone"), (r"\bmelbourne\b", "GP Australia"),
    (r"\b(?:24\s*(?:ore|h|hours?)\s+(?:di\s+|du\s+|of\s+)?)?le\s*mans\b", "24 Ore di Le Mans"),
    (r"\bindy\s*500\b", "Indianapolis"), (r"\bdakar\b", "Dakar"),
]

COMP_PATTERNS = [
    (r"\bufc\b", "UFC"), (r"\bmatchroom\b", "Matchroom Boxing"), (r"\bqueensberry\b", "Queensberry Boxing"),
    (r"\btop\s*rank\b", "Top Rank Boxing"), (r"\bbare\s*knuckle\b|\bbkfc\b", "BKFC"),
    (r"\bdressage\s+world\s+cup\b", "FEI Dressage World Cup"), (r"\bfei\s+world\s+cup\b", "FEI World Cup"),
    (r"\b(?:kfc\s+)?(?:big\s*bash(?:\s+league)?|\bbbl\b(?!.*(?:berlin|hamburg|towers|ulm|bamberg|w[üu]rzburg|vechta|bonn|chemnitz)))\b", "Big Bash League"),
    (r"\bsuper\s+smash\b", "Super Smash (NZ)"),
    (r"\bt20\s+world\s+cup\b", "ICC T20 World Cup"), (r"\bicc\b", "ICC Cricket"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+odi\b|\bone\s+day\s+international\b", "One Day International"),
    (r"\b(?:1st|2nd|3rd|4th|5th)\s+test\b|\btest\s+(?:series|match|cricket)\b|\bboxing\s+day\s+test\b", "Test Series"),
    (r"\bt20i\b", "T20I"),
    # Ciclocross distinto correttamente tra Superprestige / X2O / Exact Cross / Coppa del Mondo
    (r"\bx2o\s+badkamers|badkamers\s+trofee|\bazencross\b|\bloenhout\b|\bbaal\b|\bsven\s+nys\b", "Ciclocross • X2O Trofee"),
    (r"\bsuperprestige\b|\bheusden-?zolder\b|\bzolder\b|\bdiegem\b", "Ciclocross • Superprestige"),
    (r"\bexact\s+cross\b", "Ciclocross • Exact Cross"),
    (r"\b(?:coppa\s+del\s+mondo\s+di\s+)?ciclo[\s-]*cross\b|\bcyclo[\s-]*cross\b|\bcyklokros\b|\bveldrijden\b", "Ciclocross"),
    (r"\bcontinental\s+cup\b|\bcoc\b", "Continental Cup"),
    (r"\bfour\s+hills\b|\bvierschanzentournee\b|\bquattro\s+trampolini\b", "Tournée dei 4 Trampolini"),
    (r"\b(?:coppa\s+davis|davis\s+cup)\b", "Coppa Davis"), (r"\bbillie\s+jean\s+king\b", "Billie Jean King Cup"), (r"\bunited\s+cup\b", "United Cup"),
    (r"\baustralian\s+open\b", "Australian Open"), (r"\broland\s+garros\b", "Roland Garros"), (r"\bwimbledon\b", "Wimbledon"), (r"\bus\s+open\b", "US Open"),
    (r"\b(?:the\s+masters|masters\s+tournament)\b", "The Masters"), (r"\bpga\s+tour\b", "PGA Tour"), (r"\bdp\s+world\s+tour\b", "DP World Tour"),
    (r"\b(?:mondiali|world\s+cup|copa\s+(?:del\s+)?mundo|coppa\s+del\s+mondo)[^.\n]{0,30}(?:under\s*17|u-?17|sub[-\s]?17)|\bfifa\s+u-?17\b", "Mondiali Under 17"),
    (HOCKEY_U20_ALLOW_RE, "Mondiali Hockey U20"),
    (r"\b(?:champions\s+hockey\s+league|\bchl\b)\b", "Champions Hockey League"), (r"\bspengler\s*cup\b", "Spengler Cup"),
    (r"\bfiba\s+europe\s+cup\b", "FIBA Europe Cup"), (r"\bbasketball\s+champions\s+league\b|\bfiba\s+champions\s+league\b|\bbcl\b", "Basketball Champions League"),
    (r"\bmarch\s+madness\b|\b(?:ncaa|college)\s+basket\w*|\bncaab\b|\bncaaw\b", "NCAA Basket"),
    (r"\b(?:uwcl|women'?s?\s+champions\s+league|uefa\s+women'?s?\s+champions\s+league)\b", "Champions League Femminile"),
    (r"\b(?:ehf\s+|cev\s+)?champions\s+league\b|\bligue\s+des\s+champions\b|liga\s+campionilor|liga\s+prvaka", "Champions League"),
    (r"\b(?:uefa\s+|ehf\s+)?europa\s+league\b|\bligue\s+europa\b|\b(?:ehf\s+)?european\s+league\b", "Europa League"),
    (r"\b(?:uefa\s+)?(?:europa\s+)?conf[eé]rence\s+(?:league|ligue)\b", "Conference League"),
    (r"\b(?:uefa\s+)?nations\s+league\b", "Nations League"),
    (r"\b(?:urc|united\s+rugby\s+championship)\b", "United Rugby Championship"),
    (r"\b(?:investec\s+champions|champions\s+cup)\b", "Champions Cup"),
    (r"\b(?:epcr\s+challenge|challenge\s+cup)\b", "Challenge Cup"),
    (r"\btop\s*14\b", "Top 14"), (r"\b(?:gallagher\s+)?premiership\s+rugby\b", "Premiership Rugby"),
    (r"\bserie\s*a\s*[eé]lite\b", "Serie A Élite"), (r"\bliga\s+endesa\b|\bliga\s+acb\b|\bacb\b", "Liga Endesa"),
    (r"\b(?:scottish\s+premiership|william\s+hill\s+premiership)\b", "Scottish Premiership"),
    (r"\bsuper\s*lega\b", "SuperLega"), (r"\bserie\s*a1?\s+(?:femminile|fineco|donne)\b", "Serie A1 Femminile"),
    (r"\bserie\s*b(?:kt)?\b", "Serie BKT"), (r"\bcoppa\s+italia\s+femminile\b", "Coppa Italia Femminile"),
    (r"\bserie\s*a\b", "Serie A"), (r"\bcoppa\s+italia\b", "Coppa Italia"), (r"\bsupercoppa\b|\bs[üu]per\s*kupa\b", "Supercoppa"),
    (r"\bbundesliga\b", "Bundesliga"), (r"\bdfb[-\s]*pokal\b", "Coppa di Germania"),
    (r"\bla\s*liga\b", "LaLiga"), (r"\bpremier\s+league\b", "Premier League"),
    (r"\bfa\s+cup\b", "FA Cup"), (r"\b(?:efl\s+cup|carabao\s+cup)\b", "Coppa di Lega Inglese"), (r"\bcopa\s+del\s+rey\b", "Coppa del Re"),
    (r"\bligue\s*1\b", "Ligue 1"), (r"\bcoupe\s+de\s+france\b", "Coppa di Francia"),
    (r"\bliga\s+portugal\b|\bprimeira\s+liga\b", "Liga Portugal"), (r"\beredivisie\b", "Eredivisie"),
    (r"\bjupiler\b|\bpro\s+league\b", "Campionato Belga"), (r"\bcroky\s+cup\b", "Coppa del Belgio"),
    (r"\bs[üu]per\s+lig\b", "Campionato Turco"), (r"\b(?:ziraat\s+)?t[üu]rkiye\s+kupas[ıi]\b", "Coppa di Turchia"),
    (r"\blibertadores\b", "Coppa Libertadores"), (r"\bsudamericana\b|\bsul-americana\b", "Coppa Sudamericana"),
    (r"\bfifa\s+intercontinental\b", "FIFA Intercontinental Cup"),
    (r"\bformula\s*e\b|\be-?prix\b", "Formula E"), (r"\bformula\s*1\b|\bf1\b", "Formula 1"), (r"\bformula\s*2\b|\bf2\b", "Formula 2"),
    (r"\bwec\b|\bworld\s+endurance\b", "WEC"), (r"\bindycar\b|\bindy\s*500\b", "IndyCar"), (r"\bwrc\b|\bworld\s+rally\b", "WRC Rally"), (r"\bdakar\b", "Dakar"),
    (r"\bmotogp\b", "MotoGP"), (r"\bmoto\s*2\b", "Moto2"), (r"\bmoto\s*3\b", "Moto3"), (r"\bsuperbike\b|\bwsbk\b", "Superbike"),
    (r"\bnfl\b", "NFL"), (r"\bnba\b", "NBA"), (r"\b(?:nhl|lnh)\b", "NHL"),
    (r"\beurolega\b|\beuroleague\b|\bevroliga\b", "Eurolega"), (r"\beurocup\b", "Eurocup"),
    (r"\bsix\s+nations\b|\bsei\s+nazioni\b", "Sei Nazioni"),
    (r"\b(?:ehf\s+euro|europei|european\s+championships?)\b", "Europei"),
    (r"\b(?:world\s+championships?|mondiali|mundial)\b", "Mondiali"),
    (r"\b(?:coppa\s+del\s+mondo|weltcup|coupe\s+du\s+monde|world\s+cup)\b", "Coppa del Mondo"),
]
def _exp_map(groups):
    return {k: v for v, ks in groups.items() for k in ks}


SPONSOR_STRIP_RE = re.compile(
    r"\b(?:umana\s+reyer|reyer|bertram|derthona\s+basket|dolomiti\s+energia|ea7\s+emporio\s+armani|emporio\s+armani|"
    r"virtus\s+(?:olidata|segafredo)|germani|pallacanestro\s+reggiana|unahotels|banco\s+di\s+sardegna|openjobmetis|"
    r"estra|vanoli(?:\s+basket)?|nutribullet|givova|acqua\s+s\.?\s*bernardo|apu\s+old\s+wild\s+west|old\s+wild\s+west|maxima|"
    r"cucine\s+lube|lube\s+j\.?p\.?\s*myn[èe]|itas|sir\s+susa(?:\s+vim|\s+scai)?|valsa\s+group|gas\s+sales(?:\s+bluenergy)?|"
    r"numia\s+vero\s+volley|vero\s+volley|allianz|prosecco\s+doc\s+(?:a\.?\s*carraro\s+)?imoco|imoco|savino\s+del\s+bene|igor\s+gorgonzola|"
    r"reale\s+mutua\s+fenera|eurotek|laica\s+cioccolato|honda\s+olivero|megabox|choruslife|omag(?:-?mt)?|cbf\s+balducci(?:\s+hr)?|"
    r"femi[\s-]*cz|sitav|petrarca\s+rugby|proger|teamnetwork|volley\s+1907|"
    r"kosner|td\s+systems|cazoo|morabanc|hiopos|leyma|casademont|fiatc|unicaja|lenovo|dreamland|"
    r"ldlc|fenerbahce\s+(?:beko|tarfin)|beko|tarfin|anadolu\s+efes\s+istanbul|panathinaikos\s+aktor|aktor|olympiacos\s+sfp|"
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
    "Svizzera": ["switzerland", "schweiz", "suisse", "suica", "suíça", "suiza", "švýcarsko", "elvetia", "elveția", "švajcarska", "svajcarska", "švicarska", "svicarska", "ελβετία", "svájc", "szwajcaria"],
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
    "Lettonia": ["latvia", "lotyšsko", "łotwa", "lettland", "lettonie", "letonia"],
    "Stati Uniti": ["united states", "usa", "etats-unis", "états-unis", "sad"],
    "Canada": ["canada", "kanada"],
    "Brasile": ["brazil", "brasil", "brasilien", "brésil", "vrazilia"],
    "Argentina": ["argentína", "argentina"],
    "Sudafrica": ["sa", "rsa", "south africa", "južna afrika"],
    "Australia": ["aus"],
    "Nuova Zelanda": ["nz", "nzl", "new zealand", "novi zeland"],
    "India": ["ind"],
    "Pakistan": ["pak"],
    "Sri Lanka": ["sl"],
    "Bangladesh": ["ban"],
    "West Indies": ["wi"],
    "Afghanistan": ["afg"],
    "Zimbabwe": ["zim"],
    # BBL Cricket (inclusi codici abbreviati Sky Sports UK)
    "Sydney Sixers": ["sydney.s", "sydney s", "sydneys", "sydney sixers"],
    "Sydney Thunder": ["sydney.t", "sydney t", "sydneyt", "sydney thunder"],
    "Brisbane Heat": ["brisbane.h", "brisbane h", "brisbaneh", "brisbane heat", "brisbane"],
    "Perth Scorchers": ["perth.s", "perth s", "perths", "perth scorchers", "perth"],
    "Melbourne Stars": ["melbourne.s", "melbourne s", "melbournes", "melbourne stars"],
    "Melbourne Renegades": ["melbourne.r", "melbourne r", "melbourner", "melbourne renegades"],
    "Hobart Hurricanes": ["hobart.h", "hobart h", "hobarth", "hobart hurricanes", "hobart"],
    "Adelaide Strikers": ["adelaide.s", "adelaide s", "adelaides", "adelaide strikers", "adelaide"],
    # URC Rugby (inclusi nomi in gallese usati da S4C!)
    "Dragons": ["dreigiau", "dragons rfc", "dragons rugby"],
    "Cardiff Rugby": ["caerdydd", "cardiff blues", "cardiff rugby", "cardiff"],
    "Ospreys": ["gweilch", "ospreys rugby", "ospreys"],
    "Scarlets": ["scarlets rugby", "scarlets"],
    "Munster": ["munster rugby", "munster"],
    "Leinster": ["leinster rugby", "leinster"],
    "Ulster": ["ulster rugby", "ulster"],
    "Connacht": ["connacht rugby", "connacht"],
    "Edinburgh": ["edinburgh rugby", "edinburgh"],
    "Glasgow Warriors": ["glasgow", "glasgow warriors"],
    "Zebre": ["zebre parma"],
    "Benetton Treviso": ["benetton rugby", "benetton"],
    "Bordeaux-Bègles": ["ubb", "union bordeaux-bègles", "bordeaux begles", "bordeaux-bègles"],
    "Stormers": ["dhl stormers", "stormers"],
    "Pau": ["section paloise", "pau"],
    "Clermont": ["clermont auvergne", "asm clermont auvergne", "clermont"],
    "Stade Français": ["stade francais paris", "stade francais", "stade français"],
    "Petrarca Padova": ["petrarca rugby", "petrarca padova", "petrarca"],
    "Rugby Rovigo": ["femi cz rugby rovigo", "femi-cz rugby rovigo", "rugby rovigo", "rovigo"],
    "Rugby Viadana": ["rugby viadana 1970", "rugby viadana", "viadana"],
    "Valorugby Emilia": ["valorugby emilia", "valorugby"],
    "Fiamme Oro": ["fiamme oro rugby", "fiamme oro"],
    # NCAA alias
    "Mississippi": ["ole miss", "ole miss rebels", "mississippi rebels"],
    "USC": ["southern cal", "usc trojans", "southern california"],
    # Club Calcio / Basket / Volley
    "Blackburn Rovers": ["blackburn", "blackburn rovers"],
    "Birmingham City": ["birmingham", "birmingham city"],
    "Club Brugge": ["club brugge", "brugge", "club bruges"],
    "Charleroi": ["royal charleroi sc", "sporting charleroi", "charleroi"],
    "Sint-Truiden": ["saint-trond", "st. truiden", "st.truiden", "sint-truidense"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "b. munique", "munique", "bajern", "fc bayern basketball"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "bayer leverkusen", "b04"],
    "Lipsia": ["rb leipzig", "rb lipsk", "rbl", "lajpcig"],
    "Stoccarda": ["vfb stuttgart", "estugarda", "štutgart"],
    "Borussia Dortmund": ["bvb", "borusija dortmund"],
    "Eintracht Francoforte": ["eintracht frankfurt", "ajntraht", "sge"],
    "Colonia": ["1. fc köln", "1. fc koln", "fc cologne"],
    "Friburgo": ["sc freiburg", "frajburg", "scf"],
    "Magonza": ["1. fsv mainz 05", "fsv mainz 05", "mainz 05", "mainz"],
    "Werder Brema": ["sv werder bremen", "werder bremen"],
    "Union Berlino": ["1. fc union berlin", "union berlin"],
    "ALBA Berlino": ["alba berlin", "alba berlino", "berlin albatrosse"],
    "Barcellona": ["fc barcelona", "barcelona", "barca", "barça", "barselona", "fc barcelona basquet"],
    "Real Madrid": ["real madryt", "real madryt cf", "real madrid baloncesto"],
    "Real Sociedad": ["real sociedad", "real sosijedad"],
    "Atlético Madrid": ["atlético madrid", "atletico madrid", "at. madrid"],
    "Siviglia": ["sevilla fc", "sevilla", "sevilha"],
    "Athletic Bilbao": ["athletic club", "ath. bilbao", "athletic bilbao", "bilbao"],
    "Betis Siviglia": ["real betis", "betis séville", "betis seville"],
    "Celta Vigo": ["rc celta", "celta de vigo", "thelta"],
    "PSG": ["paris saint-germain", "paris sg", "paris saint - germain", "paris-sg", "psž"],
    "Paris": ["paris basketball", "pariz"],
    "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille"],
    "Lione": ["olympique lyonnais", "lyon", "lou rugby"],
    "Gent": ["la gantoise", "kaa gent", "gantoise", "gent"],
    "ASVEL Lyon-Villeurbanne": ["asvel", "ldlc asvel", "asvel lyon-villeurbanne", "asvel lyon"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale", "inter milano"],
    "Milan": ["ac milan"],
    "Roma": ["as roma", "maxima roma"],
    "Napoli": ["ssc napoli", "naples", "napoli basket"],
    "Lazio": ["ss lazio"],
    "Fiorentina": ["acf fiorentina"],
    "Verona": ["hellas verona", "rana verona"],
    "Juventus": ["juventus torino", "fc juventus"],
    "Virtus Bologna": ["virtus olidata bologna", "virtus segafredo bologna", "virtus pallacanestro bologna"],
    "Olimpia Milano": ["ea7 emporio armani milan", "armani milano", "armani olimpia milano", "armani olimpia milan", "olimpia milano"],
    "Sporting Lisbona": ["sporting cp", "sporting club portugal", "sporting lisboa"],
    "Benfica": ["sl benfica", "benfika"],
    "Porto": ["fc porto"],
    "Union St.-Gilloise": ["union st.-gilloise", "union st. gilloise", "union saint-gilloise"],
    "Stella Rossa": ["crvena zvezda", "red star belgrade", "crvena zvezda meridianbet", "kk crvena zvezda"],
    "Partizan": ["partizan mozzart bet belgrade", "partizan belgrade", "kk partizan"],
    "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor", "panatinaikos"],
    "Olympiacos": ["olympiacos piraeus", "olympiacos sfp", "olimpijakos", "olympiacos bc"],
    "Anadolu Efes": ["anadolu efes istanbul", "anadolu efes", "efes"],
    "Fenerbahçe": ["fenerbahce tarfin istanbul", "fenerbahce beko istanbul", "fenerbahce beko", "fenerbahce", "fenerbahçe"],
    "Dubai Basketball": ["bc dubai", "dubai bc", "dubai basketball", "dubai basket"],
    "Besiktas": ["besiktas fuzul", "besiktas gain", "besiktas fibabanka", "besiktas", "bešiktaš"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd"],
    "Manchester City": ["man. city", "man city"],
    "Tottenham": ["tottenham hotspur"],
    "Wolverhampton": ["wolverhampton wanderers"],
    "Newcastle": ["newcastle united"],
    "Brighton": ["brighton & hove albion"],
    "Bournemouth": ["afc bournemouth"],
    "Pro Recco": ["pro recco waterpolo", "pro recco"],
    "AN Brescia": ["an brescia"],
    "Consolini": ["consolini", "omag consolini", "san giovanni in marignano", "san giovanni"],
    "Macerata": ["cbf balducci hr macerata", "balducci macerata", "macerata"],
    "Busto Arsizio": ["eurotek uyba busto arsizio", "laica cioccolato uyba", "uyba busto arsizio", "uyba"],
    "Bergamo": ["choruslife bergamo", "volley bergamo", "bergamo"],
    "Civitanova": ["cucine lube civitanova", "lube civitanova", "lube"],
    "Trento": ["itas trentino", "trentino", "trentino itas", "aquila basket trento"],
    "Milano": ["numia vero volley milano", "vero volley milano", "allianz milano"],
    "Conegliano": ["prosecco doc imoco conegliano", "imoco conegliano"],
    "Scandicci": ["savino del bene scandicci"],
    "Novara": ["igor gorgonzola novara"],
    "Chieri": ["reale mutua fenera chieri", "fenera chieri"],
    "Cuneo": ["honda olivero cuneo"],
    "Vallefoglia": ["megabox vallefoglia"],
    "Perugia": ["sir susa vim perugia", "sir susa scai perugia"],
    "Modena": ["valsa group modena"],
    "Piacenza": ["gas sales bluenergy piacenza", "gas sales piacenza"],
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
    "sydney.s": "Sydney Sixers", "sydney.t": "Sydney Thunder", "brisbane.h": "Brisbane Heat", "perth.s": "Perth Scorchers",
    "melbourne.s": "Melbourne Stars", "melbourne.r": "Melbourne Renegades", "hobart.h": "Hobart Hurricanes", "adelaide.s": "Adelaide Strikers",
}

DUTCH_PHRASES_IT = [
    (r"\b(?:sporza|rechtstreeks|live)\s*:\s*", ""),
    (r"\bx2o\s+badkamers\s+trofee\b", "X2O Trofee (Ciclocross)"),
    (r"\bwk\s+darts\b", "Mondiali PDC Darts"),
    (r"\bveldrijden\b", "Ciclocross"), (r"\bwielrennen\b", "Ciclismo"), (r"\bveldlopen\b", "Corsa campestre"),
    (r"\bvoetbal\b", "Calcio"), (r"\bzaalvoetbal\b", "Futsal"), (r"\bbasketbal\b", "Basket"),
    (r"\bvolleybal\b", "Pallavolo"), (r"\bhandbal\b", "Pallamano"), (r"\bzwemmen\b", "Nuoto"),
    (r"\bschaatsen\b", "Pattinaggio"), (r"\batletiek\b", "Atletica"),
    (r"\bvrouwen\b|\bdames\b", "Donne"), (r"\bmannen\b|\bheren\b", "Uomini"),
    (r"\bherhaling\w*\b", "Replica"), (r"\bsamenvatting\b", "Sintesi"),
]

GRE_PHRASES_IT = [
    (r"\(\s*[\u0396\u03b6\u0395\u03b5]\s*\)", ""),
    (r"\b(?:ζωντανά|ζωντανα|ζωντανή\s+μετάδοση|απευθείας(?:\s+μετάδοση)?|μαγνητοσκόπηση|αγώνας)\b", ""),
    (r"\b(?:επαν[άα]ληψη|αρχε[ίι]ο)\b", "Replica"),
    (r"\bποδόσφαιρο\b", "Calcio"), (r"\bμπάσκετ|καλαθοσφαίριση\b", "Basket"),
    (r"\bβόλεϊ|πετοσφαίριση\b", "Pallavolo"), (r"\bτένις|αντισφαίριση\b", "Tennis"), (r"\bυδατοσφαίριση\b|\bπόλο\b", "Pallanuoto"),
    (r"\bγυναικών\b", "Donne"), (r"\bανδρών\b", "Uomini"),
    (r"\bπρέμιερ\s+λιγκ\b", "Premier League"), (r"\bλα\s+λίγκα\b", "LaLiga"), (r"\bμπουντεσλίγκα\b", "Bundesliga"), (r"\bσέριε\s+α\b", "Serie A"),
    (r"\bτσάμπιονς\s+λιγκ\b", "Champions League"), (r"\bγιουρόπα\s+λιγκ\b", "Europa League"), (r"\bευρωλίγκα\b", "Eurolega"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"), (r"\bαεκ\b", "AEK"), (r"\bπαοκ\b", "PAOK"),
    (r"\bφενερμπαχτσ[έε]\b", "Fenerbahçe"), (r"\bγαλατασαρ[άα][ϊι]\b", "Galatasaray"),
    (r"\bρεάλ\s+μαδρίτης\b", "Real Madrid"), (r"\bμπαρτσελόνα\b", "Barcellona"),
]

CYR_PHRASES_IT = [
    (r"\b(?:футбол|хоккей|баскетбол|волейбол|теннис|гандбол|прямой\s+эфир|пряко|на\s+живо|во\s+живо|наживо)\b\.?", ""),
    (r"\bлига\s+чемпионов\b", "Champions League"), (r"\bлига\s+европы\b", "Europa League"),
    (r"\bкубок\s+мира\b", "Coppa del Mondo"), (r"\bнхл\b", "NHL"), (r"\bнба\b", "NBA"),
    (r"\bженщины\b", "Donne"), (r"\bмужчины\b", "Uomini"),
]

TUR_PHRASES_IT = [
    (r"\bthy\s+avrupa\s+ligi\b|\bavrupa\s+ligi\b", "Eurolega"),
    (r"\bvoleybol\b", "Pallavolo"), (r"\bbasketbol\b", "Basket"), (r"\bfutbol\b", "Calcio"), (r"\bhentbol\b", "Pallamano"),
    (r"\bkad[ıi]nlar\b", "Donne"), (r"\berkekler\b", "Uomini"), (r"\bcanl[ıi]\b", ""),
    (r"\bs[üu]per\s*kupa\b", "Supercoppa di Turchia"),
]

EURO_PHRASES_IT = [
    (r"\bamerican\s+football\b", "Football Americano"), (r"\bledn[íi]\s+hokej\b|\bhokej\b|\bhokej\s+na\s+lodzie\b", "Hockey su ghiaccio"),
    (r"\bh[áa]zen[áa]\b|\bh[áa]dzan[áa]\b|\brukomet\b|\bhendboll\b|\bh[åa]ndbold\b|\bhandboll\b|\bpi[łl]ka\s+r[ęe]czna\b|\bandebol\b|\bbalonmano\b", "Pallamano"),
    (r"\bfotbal\b|\bfutbal\b|\bfudbal\b|\bnogomet\b|\bpi[łl]ka\s+no[żz]na\b|\bfutebol\b|\bf[úu]tbol\b|\bfu[ßs]ball\b", "Calcio"),
    (r"\bbasketbal\b|\bko[šs]arka\b|\bkosarka\b|\bbasketboll\b|\bkoszyk[óo]wka\b|\bbasquetebol\b|\bbasquete\b|\bbaloncesto\b|\bbasketbol\b", "Basket"),
    (r"\bvolejbal\b|\bodbojka\b|\bvolejboll\b|\bvoleybol\b|\bsiatk[óo]wka\b|\bvoleibol\b|\bv[ôo]lei\b", "Pallavolo"), (r"\bvaterpolo\b", "Pallanuoto"),
    (r"\bcyklokros\b", "Ciclocross"), (r"\bbiatlon\b", "Biathlon"), (r"\bskoky\s+na\s+ly[žz][íi]ch\b|\bsaut\s+[àa]\s+ski\b|\bskispringen\b", "Salto con gli Sci"),
    (r"\bseversk[áa]\s+kombinace\b|\bcombin[ée]\s+nordique\b|\bnordische\s+kombination\b", "Combinata Nordica"),
    (r"\bb[ěe]h\s+na\s+ly[žz][íi]ch\b|\bski\s+de\s+fond\b|\blanglauf\b", "Sci di Fondo"),
    (r"\bsjezdov[ée]\s+ly[žz]ov[áa]n[íi]\b|\balpsk[ée]\s+ly[žz]ov[áa]n[íi]\b|\bski\s+alpin\b", "Sci Alpino"),
    (r"\bherren\b|\bm[äa]nner\b|\bmu[šs]karci\b|\bmu[žz]i\b", "uomini"), (r"\bdamen\b|\bfrauen\b|\b[žz]ene\b|\b[žz]eny\b", "donne"),
    (r"\b(?:česko|ceska|tschechien)\b", "Rep. Ceca"), (r"\bnorsko\b", "Norvegia"), (r"\bšvédsko\b|\bsvedsko\b", "Svezia"),
    (r"\bfinsko\b", "Finlandia"), (r"\bkanada\b", "Canada"), (r"\bšvýcarsko\b", "Svizzera"), (r"\bněmecko\b|\bnemecko\b", "Germania"),
    (r"\bslovensko\b", "Slovacchia"), (r"\blotyšsko\b", "Lettonia"),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bpriamy\s+prenos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bdrejtp[ëe]rdrejt\b|\bna\s+[żz]ywo\b|\bna[žz]ivo\b|\bu[žz]ivo\b", ""),
    (r"\b[čc]tvrtfin[áa]le\b|\bviertelfinale\b|\bquarter-?final\w*\b|\bčetvrtfinale\b", "Quarti di finale"),
    (r"\bsemifin[áa]le\b|\bhalbfinale\b|\bdemi-?finale\b|\bpolufinale\b", "Semifinale"),
    (r"\bsvetsko\s+prvenstvo\b|\bsvjetsko\s+prvenstvo\b|\bmistrovstv[íi]\s+sv[ěe]ta\b", "Mondiali"),
    (r"\bms\s*(?:v\s+hokeji\s*)?u-?20\b|\bmsj\b", "Mondiali Hockey U20"),
    (r"\b(\d+)ga\s+diretta\s+gol\b", r"Diretta Gol (\1ª giornata)"),
    (r"\bcampionato\s+di\s+rugby\s+unito\b", "United Rugby Championship"),
    (r"\bz[öo]ld[-\s]?foki[-\s]?szigetek\b", "Capo Verde"), (r"\bsuiza\b", "Svizzera"),
]

_NBA_FRANCHISES_RE = re.compile(
    r"\b(?:hawks|celtics|nets|hornets|bulls|cavaliers|cavs|mavericks|mavs|nuggets|pistons|warriors|"
    r"rockets|pacers|clippers|lakers|grizzlies|heat|bucks|timberwolves|wolves|pelicans|knicks|"
    r"thunder|magic|76ers|sixers|suns|trail\s*blazers|blazers|kings|spurs|raptors|jazz|wizards|"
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
    return re.sub(r"\s+", " ", s).strip()


def _protect_hyphen_names(s):
    s = re.sub(r"\bZ[öo]ld\s*[-–—]\s*foki(?:\s*[-–—]\s*szigetek)?\b", "Capo Verde", s or "", flags=re.I)
    res = re.sub(
        r"\b(?:Chaban|Jean|Parc\s+des|San|Allianz|Stade|Santiago|Heusden|ASVEL\s+Lyon|Lyon|Les\s+Saint|Saint|St\.?|Ste|Clermont|Bordeaux|Union\s+St\.?|Al|Bruk|Tel|Cluj|Bourg|Chalon|Aix|Rhein|Vitoria|Pyeong|Crans|Le\s+Grand|Grand|Titisee|Kranjska|Bad|Femi|Sint)\s*[-–—]\s*"
        r"(Delmas|Bouin|Princes|Siro|Arena|V[ée]lodrome|Velodrome|Bernab[ée]u|Zolder|Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Gillois|Hilal|Nassr|Ittihad|Ahli|Ahly|Sadd|Duhail|Rayyan|Bet|Villeurbanne|Aviv|Trond|Napoca|Bresse|Sa[ôo]ne|Provence|Neckar|Gasteiz|Chang|Montana|Bornand|Neustadt|Moritz|Gora|Gastein|CZ|Truiden)\b",
        lambda m: re.sub(r"\s*[-–—]\s*", " ", m.group(0)), s, flags=re.I,
    )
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
    for pat, repl in DUTCH_PHRASES_IT + TUR_PHRASES_IT + EURO_PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    s = re.sub(r":(?=\S)", ": ", s)
    s = re.sub(r"\s*[.]\s*[.]\s*", ". ", s)
    return re.sub(r"\s+", " ", s).strip(" .,-–—:")


def traduci_squadra_it(nome, is_cricket=False):
    n = re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5]|ž|z|m|w)\s*\)\s*$", "", nome or "", flags=re.I).strip()
    n = re.sub(r"^(?:kfc\s+)?(?:bbl|wbbl)\s+", "", n, flags=re.I).strip()
    n = re.sub(r"\s+", " ", traduci_testo_it(_strip_match_scores(n))).strip()
    if not n:
        return n
    n = re.sub(r"^(?:il\s+big\s+match|big\s+match|football|calcio|volley|basket|basketball|handball|pallamano|pallavolo|pallanuoto|rukomet|ko[šs]arka|fudbal|odbojka|direktan\s+prenos|prenos|u[žz]ivo|maschile|femminile)\s*:?\s*", "", n, flags=re.I).strip()
    low = n.lower()
    if is_cricket and low in CRICKET_TEAMS_IT:
        return CRICKET_TEAMS_IT[low]
    if low in SQUADRE_IT:
        return SQUADRE_IT[low]
    m_u = re.match(r"^(.+?)\s+(u-?(?:17|19|20|21|23))$", low)
    if m_u:
        base_raw = re.sub(r"\s+", " ", SPONSOR_STRIP_RE.sub(" ", m_u.group(1))).strip() or m_u.group(1).strip()
        base_it = SQUADRE_IT.get(m_u.group(1).strip()) or SQUADRE_IT.get(base_raw) or m_u.group(1).strip().title()
        return f"{base_it} {m_u.group(2).upper().replace('-', '')}"
    low_ns = re.sub(r"\s+", " ", SPONSOR_STRIP_RE.sub(" ", low)).strip()
    if low_ns and low_ns in SQUADRE_IT:
        return SQUADRE_IT[low_ns]
    low_clean = re.sub(r"\s+", " ", re.sub(r"\b(?:fc|cf|sc|ac|as|us|ss|cd|ca|sv|vfb|vfl|tsg|fsv|rcd|rc|ogc|losc|afc|sl|sk|gnk|bc|aj|kk|rk|bk)\b", "", low_ns or low)).strip()
    return SQUADRE_IT.get(low_clean, n)


def traduci_evento_it(ev_str, is_cricket=False):
    s0 = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", ev_str or "", flags=re.I)
    s0 = re.sub(r"^\s*(?:kfc\s+)?(?:bbl|wbbl)\s*[:\-–—]?\s*", "", s0, flags=re.I)
    s0 = re.sub(r"^\s*(?:il\s+big\s+match|big\s+match|maschile|femminile|live:?|sporza:?|rechtstreeks:?)\s+", "", s0, flags=re.I)
    s = traduci_testo_it(_strip_match_scores(re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5])\s*\)\s*", " ", s0).strip()))
    if not s:
        return s
    s = _protect_hyphen_names(s)
    s = re.sub(r"^(?:NBA|NFL|NHL|URC|FOOTBALL|CALCIO|VOLLEY|BASKET|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET)\s*:?\s+", "", s, flags=re.I).strip()
    m = re.match(r"^(NFL:\s*)?(.+?)\s+[-–—]\s+(.+)$", s)
    if m and not re.search(r"\b(?:test|gara|qualifiche|prove|sprint|slalom|discesa|super-?g|gigante|sessione|biathlon|slittino|bob|skeleton|combinata|salto|freestyle|snowboard|pattinaggio|scherma|ciclocross|dressage|equitazione|wrc|rally)\b", s, re.I):
        return f"{m.group(1) or ''}{traduci_squadra_it(m.group(2), is_cricket)} - {traduci_squadra_it(m.group(3), is_cricket)}"
    return s


TEAM_PY_ALIASES = {}


def norm_team_py(raw):
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = re.sub(r"^(?:kfc\s+)?(?:bbl|wbbl|il\s+big\s+match|big\s+match|football|calcio|pallavolo|pallamano|pallanuoto|rukomet|kosarka|fudbal|odbojka|basket|maschile|femminile|nba|nfl|nhl)\s+", "", s).strip()
    for src, dst in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("á", "a"), ("à", "a"), ("ã", "a"), ("é", "e"), ("è", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ò", "o"), ("ô", "o"), ("ø", "o"), ("đ", "d"), ("æ", "ae"), ("œ", "oe"), ("ú", "u"), ("ù", "u"), ("ñ", "n"), ("ç", "c"), ("ş", "s"), ("ș", "s"), ("ț", "t"), ("ğ", "g"), ("ı", "i"), ("č", "c"), ("ř", "r"), ("ž", "z"), ("š", "s"), ("ł", "l"), ("ń", "n"), ("ë", "e"), ("ź", "z"), ("ż", "z"), ("ą", "a"), ("ę", "e"), ("ć", "c"), ("ś", "s"), ("ő", "o"), ("ű", "u"), ("ě", "e"), ("ů", "u")):
        s = s.replace(src, dst)
    s = re.sub(r"\b(?:reyer|bertram|umana|cucine|lube|itas|sir\s+susa|rana|valsa\s+group|gas\s+sales|bluenergy|allianz|numia|vero\s+volley|prosecco\s+doc|carraro|imoco|savino\s+del\s+bene|honda\s+olivero|igor\s+gorgonzola|eurotek|laica\s+cioccolato|morabanc|fiatc|hiopos|leyma|casademont|7bet|tarfin|beko|aktor|kosner|ibi|rapyd|olidata|segafredo|ea7|emporio|armani|meridianbet|mozzart|bet|ldlc|basketball|fuzul|fibabanka|sitav|femi\s*cz|waterpolo|choruslife|omag(?:\s*mt)?|cbf\s+balducci(?:\s*hr)?|volley|apu|old\s+wild\s+west|maxima)\b", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|rfc|rovers|city|wanderers|united|town|1|rb)\b", " ", s)
    s = re.sub(r"\b(?:05|07|96|98|18\d{2}|19\d{2})\b", " ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return TEAM_PY_ALIASES.get(s, s)


TEAM_PY_ALIASES.update(_exp_map({
    # Gallese <-> Inglese URC
    "dragons": ["dragons", "dreigiau", "dragonsrfc", "dragonsrugby"],
    "cardiffrugby": ["cardiff", "cardiffblues", "cardiffrugby", "caerdydd"],
    "ospreys": ["ospreys", "ospreysrugby", "gweilch"],
    "scarlets": ["scarlets", "scarletsrugby"],
    # BBL Cricket UK <-> AU
    "sydneysixers": ["sydneysixers", "sydneys"],
    "sydneythunder": ["sydneythunder", "sydneyt"],
    "brisbaneheat": ["brisbaneheat", "brisbaneh", "brisbane"],
    "perthscorchers": ["perthscorchers", "perths", "perth"],
    "melbournestars": ["melbournestars", "melbournes"],
    "melbournerenegades": ["melbournerenegades", "melbourner"],
    "hobarthurricanes": ["hobarthurricanes", "hobarth", "hobart"],
    "adelaidestrikers": ["adelaidestrikers", "adelaides", "adelaide"],
    # NCAA
    "mississippi": ["olemiss", "olemissrebels", "mississippi", "mississippirebels"],
    "usc": ["usc", "usctrojans", "southerncal", "southerncalifornia"],
    # Soccer / Volley / Basket / Rugby
    "blackburn": ["blackburn", "blackburnrovers"],
    "birmingham": ["birmingham", "birminghamcity"],
    "bayern": ["bayernmonaco", "bayern"], "barcelona": ["barcellona", "barca"],
    "dortmund": ["borussiadortmund", "bvb"], "leverkusen": ["bayerleverkusen", "b04"],
    "leipzig": ["rblipsia", "lipsia", "rbl"], "stuttgart": ["stoccarda", "vfb"],
    "mancity": ["manchestercity"], "manunited": ["manchesterutd", "manchesterunited", "manutd"],
    "lyon": ["lione", "lyonrugby", "lourugby"], "marseille": ["marsiglia"],
    "sporting": ["sportinglisbona", "sportingcp"], "gent": ["gent", "gantoise"],
    "prorecco": ["prorecco", "recco"], "anbrescia": ["anbrescia"],
    "bustoarsizio": ["bustoarsizio", "uyba", "uybabustoarsizio"],
    "macerata": ["macerata", "balduccimacerata"],
    "consolini": ["consolini", "sangiovanni", "sangiovanniinmarignano"],
    "olimpiamilano": ["olimpiamilano", "armanimilano", "armaniolimpiamilano"],
    "virtusbologna": ["virtusbologna"], "fenerbahce": ["fenerbahce", "fenerbahcetarfin"],
    "bordeauxbegles": ["bordeauxbegles", "bordeaux", "ubb"],
    "clermont": ["clermont", "clermontauvergne"], "pau": ["pau", "sectionpaloise"],
    "munster": ["munster", "munsterrugby"], "leinster": ["leinster", "leinsterrugby"],
    "losangeleslakers": ["losangeleslakers", "lalakers", "lakers"],
    "losangelesclippers": ["losangelesclippers", "laclippers", "clippers"],
    "newyorkknicks": ["newyorkknicks", "newyork", "knicks", "nyknicks"],
    "sanantoniospurs": ["sanantoniospurs", "sanantonio", "spurs"],
    "bostonceltics": ["bostonceltics", "boston", "celtics"],
    "miamiheat": ["miamiheat", "miami", "heat"],
    "goldenstatewarriors": ["goldenstatewarriors", "goldenstate", "warriors", "gsw"],
    "oklahomacitythunder": ["oklahomacitythunder", "oklahoma", "oklahomacity", "thunder", "okc"],
    "denvernuggets": ["denvernuggets", "denver", "nuggets"],
    "minnesotatimberwolves": ["minnesotatimberwolves", "minnesota", "timberwolves", "wolves"],
    "philadelphia76ers": ["philadelphia76ers", "philadelphia", "76ers", "sixers"],
    "atlantahawks": ["atlantahawks", "atlanta", "hawks"],
    "charlottehornets": ["charlottehornets", "charlotte", "hornets"],
    "dallas": ["dallasmavericks", "dallas", "mavericks", "mavs"],
    "houstonrockets": ["houstonrockets", "houston", "rockets"],
    "southafrica": ["sudafrica", "sa", "rsa", "southafrica"],
    "newzealand": ["nuovazelanda", "nz", "nzl", "newzealand"],
    "switzerland": ["svizzera", "suiza", "switzerland"],
    "czechia": ["repc", "repceca", "czechia", "czechrepublic", "cesko"],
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
    return tuple(sorted((k1, k2))) if len(k1) >= 2 and len(k2) >= 2 and k1 != k2 else None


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
            if datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date() < (NOW.date() - timedelta(days=1)):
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
    s_raw = re.sub(r"^(?:kfc\s+)?(?:bbl|wbbl)\s*[:\-–—]?\s*", "", s_raw, flags=re.I).strip()
    s_raw = re.sub(r"^(?:il\s+big\s+match|big\s+match|FOOTBALL|CALCIO|VOLLEY|BASKET|HANDBALL|PALLAVOLO|PALLAMANO|PALLANUOTO|CRICKET|BOXE|LIVE:?|SPORZA:?|NBA|NFL|NHL|URC)\s*:?\s*", "", s_raw, flags=re.I).strip()
    s_raw = _protect_hyphen_names(re.sub(r"\b[ÉE]tats[-\s]+Unis\b", "Stati Uniti", s_raw, flags=re.I))
    if not s_raw:
        return None
    sep_pat, sep_v_pat, sep_slash_pat = r"\s+(?:vs\.?|–|—|-|x|×|@|\bgegen\b|\bcontro\b|\bat\b)\s+", r"\s+[vV]\.?\s+", r"\s+/\s+"
    bad_side = (
        r"^(?:park|hall|cross|msg|smg|delmas|chaban)$|^\d+[aª°.]?\s*(?:g|giornata|round|kolo)?$|"
        r"\b(?:chaban|delmas|stadion|stadium|arena|pavilion|field|ground|court|center|centre|highlights?|replay|studio|wrap|christmas\s+day|ultimate\s+lineup|"
        r"ciclocross|biathlon|slalom|discesa|super-?g|gigante|skicross|snowboard|bob|skeleton|slittino|combinata|salto|pattinaggio|scherma|equitazione|dressage|wrc|rally|dakar)\b"
    )

    def side_ok(side):
        if not (2 <= len(side) <= 45) or len(side.split()) > 6:
            return False
        return not re.search(bad_side, side, re.I)

    for frase in re.split(r"[\n!?|]+", s_raw):
        for chunk in reversed([c.strip() for c in frase.split(":") if c.strip()]):
            for active_sep in (sep_pat, sep_v_pat, sep_slash_pat):
                if active_sep != sep_pat and re.search(sep_pat, chunk, flags=re.I):
                    continue
                parts = re.split(active_sep, chunk, flags=re.I)
                if len(parts) >= 2:
                    a, b = parts[-2].strip(" -–—:.,"), parts[-1].strip(" -–—:.,")
                    if a.lower() != b.lower() and side_ok(a) and side_ok(b):
                        return f"{a} - {b}"
    return None


def estrai_fase_it(testo, sport=""):
    low = (testo or "").lower()
    for pat, lbl in (
        (r"\b(?:sedicesimi|16-?avos|1/16)\b", "Sedicesimi di finale"),
        (r"\b(?:ottavi|achtelfinale|round\s+of\s+16|last\s+16|1/8|osmifin[áa]le)\b", "Ottavi di finale"),
        (r"\b(?:quarti|viertelfinale|quarter-?final\w*|1/4|[čc]tvrtfin[áa]le|četvrtfinale)\b", "Quarti di finale"),
        (r"\b(?:semifinal\w*|halbfinale|1/2|semifin[áa]le|demi-?finale|polufinale)\b", "Semifinale"),
        (r"\b(?:finale\s*3[°º]|3rd\s*place)\b", "Finale 3° posto"),
    ):
        if re.search(pat, low):
            return lbl
    if re.search(r"\b(?:play-?off\w*)\b", low):
        return "Playoff"
    m_g = re.search(r"\b(\d{1,2})\s*[.ª°a]?\s*(?:giornata|spieltag|jornada|journ[ée]e|kolo|rodada|etapa|matchday|round)\b", low) or re.search(r"\b(?:giornata|matchday|round|week)\s+(\d{1,2})\b", low)
    if m_g and 1 <= int(m_g.group(1)) <= 46:
        return f"Week {int(m_g.group(1))}" if sport in ("Football Americano", "College Football") else f"{int(m_g.group(1))}ª Giornata"
    if re.search(r"\bregular\s+season\b", low):
        return "Regular Season"
    if re.search(r"(?:^|[\s•:\-(])(?:final[ea]?|fin[áa]le|endspiel)\b", re.sub(r"\b(?:atp|wta|next\s+gen|world|grand\s+prix)\s+finals?\b", "", low)):
        return "Finale"
    return ""


def estrai_winter_dettagli(sport, full_text, title_text="", dt=None):
    t = _norm_apos(full_text)
    t_head = _norm_apos(title_text or full_text)
    low_title, low_all = t_head.lower(), t.lower()

    if sport == "Sci Alpino" and dt is not None and re.search(r"\b(?:madonna\s+di\s+campiglio|campiglio|3\s*tre)\b", low_all):
        return "Coppa del Mondo • Madonna di Campiglio", f"Slalom Uomini ({'1ª Manche' if dt.hour < 19 else '2ª Manche'}) - Madonna di Campiglio"

    def detect_spec(low):
        if sport == "Salto con gli Sci":
            hill = "NH" if re.search(r"\b(?:nh|normal\s*hill)\b", low) else ("LH" if re.search(r"\b(?:lh|large\s*hill)\b", low) else "")
            return f"Salto con gli Sci{' ' + hill if hill else ''}"
        if sport == "Pattinaggio":
            if re.search(r"\bshort[\s-]*track\b", low):
                return "Short Track"
            if re.search(r"\b(?:speed\s+skating|pattinaggio\s+di\s+velocit[àa]|eisschnelllauf)\b", low):
                return "Speed Skating"
            return "Pattinaggio di Figura"
        if sport == "Slittino":
            return "Slittino • Doppio" if re.search(r"\b(?:doppio|doubles)\b", low) else ("Slittino • Staffetta" if re.search(r"\b(?:staffetta|relay)\b", low) else "Slittino")
        if sport == "Bob & Skeleton":
            if "skeleton" in low:
                return "Skeleton"
            if "monobob" in low:
                return "Monobob"
            return "Bob a 4" if re.search(r"\bbob\s*a\s*4|four-?man|viererbob\b", low) else "Bob a 2"
        if sport == "Snowboard":
            return next((lbl for kw, lbl in ((r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe"), (r"\b(?:snowboard\s*cross|sbx)\b", "Snowboard Cross"), (r"\bgigante\s+parallelo|pgs\b", "Gigante Parallelo")) if re.search(kw, low)), "Snowboard")
        if sport == "Sci Freestyle":
            return next((lbl for kw, lbl in ((r"\bski[\s-]*cross|\bskicross\b", "Ski Cross"), (r"\bmoguls\b", "Moguls"), (r"\baerials\b", "Aerials"), (r"\bbig\s*air\b", "Big Air"), (r"\bslopestyle\b", "Slopestyle"), (r"\bhalf[-\s]*pipe\b", "Halfpipe")) if re.search(kw, low)), "Sci Freestyle")
        if sport == "Biathlon & Fondo":
            if "combinata nordica" in low or "nordic combined" in low:
                return "Combinata Nordica"
            if "tour de ski" in low:
                return "Sci di Fondo • Tour de Ski"
            if "biathlon" in low:
                return "Biathlon • Staffetta" if "staffetta" in low or "relay" in low else ("Biathlon • Inseguimento" if "inseguimento" in low or "pursuit" in low else ("Biathlon • Sprint" if "sprint" in low else "Biathlon"))
            return "Sci di Fondo"
        return next((lbl for kw, lbl in ((r"\bgigante|riesenslalom|giant\s+slalom\b", "Slalom Gigante"), (r"\bsuper-?g\b", "Super-G"), (r"\bdiscesa|abfahrt|downhill\b", "Discesa Libera"), (r"\bslalom\b", "Slalom")) if re.search(kw, low)), "Sci Alpino")

    spec = detect_spec(low_title) or detect_spec(low_all) or sport
    gen = "Donne" if re.search(r"\b(?:donne|femminil|women|damen|frauen)\b", low_all) else ("Uomini" if re.search(r"\b(?:uomini|maschil|men|herren)\b", low_all) else "")
    m_man = re.search(r"\b([1-4])[aª.]?\s*(?:manche|lauf|run)\b", low_all)
    manche = f"({m_man.group(1)}ª Manche)" if m_man else ("(Qualificazioni)" if "qualif" in low_all else "")
    luogo = next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", t_head, re.I)), "") or next((label for key, label in WINTER_VENUES if re.search(rf"\b{re.escape(key)}\b", low_all, re.I)), "")

    # FIX Engelberg / gare Continental Cup: non etichettarle MAI come Coppa del Mondo!
    if re.search(r"\b(?:continental\s+cup|\bcoc\b|fis\s+cup)\b", low_all):
        base_comp = "FIS Continental Cup"
    elif sport == "Salto con gli Sci" and re.search(r"\b(?:four\s+hills|vierschanzen|quattro\s+trampolini)\b", low_all):
        base_comp = "Tournée dei 4 Trampolini"
    elif sport == "Salto con gli Sci" and luogo.lower() == "engelberg" and dt is not None and dt.day >= 25 and dt.month == 12:
        base_comp = "FIS Continental Cup"
    elif sport == "Pattinaggio" and "grand prix" in low_all:
        base_comp = "Grand Prix"
    else:
        base_comp = "Coppa del Mondo"

    comp = f"{base_comp} • {luogo}" if luogo else base_comp
    ev = " ".join(p for p in (spec, gen, manche) if p)
    return comp, (f"{ev} - {luogo}" if luogo else ev)


def estrai_motori_dettagli(sport, title, sub_title, desc, dt=None):
    head_low, all_low, classe = f"{title} {sub_title}".lower(), f"{title} {sub_title} {desc}".lower(), sport
    if sport == "Formula 1" and re.search(r"\bformula\s*e\b|\be-?prix\b", all_low):
        classe = "Formula E"
    elif sport == "MotoGP":
        classe = next((lbl for pat, lbl in ((r"\bmoto\s*3\b", "Moto3"), (r"\bmoto\s*2\b", "Moto2"), (r"\bsuperbike\b|\bwsbk\b", "Superbike"), (r"\bmoto\s*gp\b", "MotoGP")) if re.search(pat, all_low)), "MotoGP")
    elif sport == "Motorsport":
        classe = next((lbl for pat, lbl in ((r"\bformula\s*2\b|\bf2\b", "Formula 2"), (r"\bwec|le\s*mans\b", "WEC"), (r"\bindycar|indy\s*500\b", "IndyCar"), (r"\bdakar\b", "Dakar"), (r"\bwrc|rally\b", "WRC Rally")) if re.search(pat, all_low)), "Motorsport")
    sess = next((lbl for pat, lbl in ((r"\bqualif\w*|q[123]\b", "Qualifiche"), (r"\bsprint\w*", "Gara Sprint"), (r"\b(?:gara|race|e-?prix|rennen)\b", "Gara"), (r"\b(?:prove\s*libere|practice|fp[123])\b", "Prove Libere"), (r"\btappa|stage\b", "Tappa")) if re.search(pat, head_low)), "")
    gp = next((label for pat, label in MOTORS_VENUES if re.search(pat, all_low)), "")
    ev = " - ".join(p for p in (classe, sess) if p)
    return (f"{classe} • {gp}" if gp else classe), (f"{ev} ({gp})" if gp and gp.lower() not in ev.lower() else ev)


def estrai_boxe_dettagli(title, sub_title="", desc="", cats=""):
    full = _norm_apos(f"{title} {sub_title} {cats} {desc[:200]}").strip()
    m_pair = estrai_match_da_testo(title) or estrai_match_da_testo(sub_title)
    ev = traduci_evento_it(m_pair) if m_pair else (re.sub(r"^(?:boxe|pugilato|boxing)\s*[,:-]?\s*", "", _norm_apos(title), flags=re.I).strip(" -–—:") or "Main Event")
    return "Boxe Internazionale", ev


def estrai_equitazione_dettagli(title, sub_title="", desc="", dt=None):
    all_info = _norm_apos(f"{title} {sub_title} {desc}").strip()
    disc = "Dressage" if "dressage" in all_info.lower() else ("Salto Ostacoli" if re.search(r"salto|jumping", all_info.lower()) else "Equitazione")
    return f"FEI {disc}", disc


def arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=None):
    t, st, d = _norm_apos(title).strip(), _norm_apos(sub_title).strip(), _norm_apos(desc).strip()
    head_info, all_info = f"{t} {st} {cats}".strip(), f"{t} {st} {d}".strip()
    if sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton", "Slittino", "Salto con gli Sci", "Biathlon & Fondo", "Pattinaggio"):
        return estrai_winter_dettagli(sport, all_info, title_text=f"{t} {st}".strip(), dt=dt)
    if sport in ("MotoGP", "Formula 1", "Motorsport"):
        return estrai_motori_dettagli(sport, t, st, d, dt=dt)
    if sport == "Boxe":
        return estrai_boxe_dettagli(t, st, d, cats)
    if sport == "Equitazione":
        return estrai_equitazione_dettagli(t, st, d, dt=dt)

    comp = next((label for pat, label in COMP_PATTERNS if re.search(pat, head_info, re.I)), "") or (next((label for pat, label in COMP_PATTERNS if re.search(pat, d[:100], re.I)), "") if d else "") or sport
    if sport != "Calcio" and comp in ("Ligue 1", "Premier League", "LaLiga", "Liga Portugal", "Eredivisie"):
        comp = sport
    if sport == "Calcio" and re.search(r"\b(\d+)ga\s+diretta\s+gol\b", all_info, re.I):
        m_dg = re.search(r"\b(\d+)ga\s+diretta\s+gol\b", all_info, re.I)
        return "Premier League", f"Diretta Gol Premier League ({m_dg.group(1)}ª giornata)"

    # Ciclocross: distingue esattamente Superprestige / X2O / Coppa del Mondo (Gavere, Namur, Besançon, Zonhoven)!
    if sport == "Ciclismo" and re.search(r"\b(?:ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|veldrijden|x2o|azencross|loenhout|superprestige|zolder|diegem|gavere|namur|besan[çc]on|baal|zonhoven)\b", all_info, re.I):
        cx_city = next((v for v in ("Loenhout", "Heusden-Zolder", "Zolder", "Diegem", "Baal", "Gavere", "Namur", "Besançon", "Zonhoven", "Dendermonde", "Benidorm", "Hoogerheide", "Maasmechelen", "Hulst", "Antwerp", "Koksijde", "Dublin") if re.search(rf"\b{re.escape(v)}\b", all_info, re.I)), "")
        if not cx_city and dt is not None:
            cx_by_date = {
                "2026-12-23": ("Loenhout", "Ciclocross • X2O Trofee"),
                "2026-12-25": ("Heusden-Zolder", "Ciclocross • Superprestige"),
                "2026-12-26": ("Gavere", "Coppa del Mondo di Ciclocross"),
                "2026-12-27": ("Namur", "Coppa del Mondo di Ciclocross"),
                "2026-12-29": ("Besançon", "Coppa del Mondo di Ciclocross"),
                "2026-12-30": ("Diegem", "Ciclocross • Superprestige"),
                "2027-01-01": ("Baal", "Ciclocross • X2O Trofee"),
                "2027-01-03": ("Zonhoven", "Coppa del Mondo di Ciclocross"),
            }
            if dt.strftime("%Y-%m-%d") in cx_by_date:
                cx_city, base_cx = cx_by_date[dt.strftime("%Y-%m-%d")]
            else:
                base_cx = "Ciclocross"
        elif re.search(r"x2o|azencross|loenhout|baal|sven\s+nys", all_info.lower()):
            base_cx = "Ciclocross • X2O Trofee"
        elif re.search(r"superprestige|zolder|diegem", all_info.lower()):
            base_cx = "Ciclocross • Superprestige"
        elif cx_city in ("Gavere", "Namur", "Besançon", "Zonhoven", "Dendermonde", "Benidorm", "Hoogerheide", "Maasmechelen", "Hulst"):
            base_cx = "Coppa del Mondo di Ciclocross"
        else:
            base_cx = "Ciclocross"
        comp = f"{base_cx} • {cx_city}" if cx_city else base_cx
        gen_cx = "Donne Élite" if re.search(r"\b(?:donne|femminil|women|vrouwen)\b", all_info, re.I) else ("Uomini Élite" if re.search(r"\b(?:uomini|maschil|men|mannen)\b", all_info, re.I) else "")
        if not estrai_match_da_testo(t):
            return comp, f"Ciclocross{' ' + gen_cx if gen_cx else ''}{' - ' + cx_city if cx_city else ''}"

    if sport == "Snooker & Darts" and re.search(r"\b(?:pdc|world\s+darts|wk\s+darts|freccette|pikado)\b", all_info, re.I):
        return "Mondiali PDC Darts", (f"Mondiali PDC • {'Sessione Pomeridiana' if dt.hour < 17 else 'Sessione Serale'}" if dt is not None else "Mondiali PDC Darts")

    if sport == "Cricket":
        m_odi = re.search(r"\b(1st|2nd|3rd|4th|5th)\s+(odi|test|t20i?)\b", head_info, re.I)
        if m_odi:
            ord_it = {"1st": "1°", "2nd": "2°", "3rd": "3°", "4th": "4°", "5th": "5°"}[m_odi.group(1).lower()]
            kind = "One Day International" if m_odi.group(2).lower() == "odi" else ("Test Match" if m_odi.group(2).lower() == "test" else m_odi.group(2).upper())
            comp = f"{kind} • {ord_it} Match"
        elif comp in ("Cricket", "T20") and re.search(r"\b(?:big\s*bash|\bbbl\b|melbourne|perth|renegades|scorchers|sixers|thunder|heat|strikers|hurricanes)\b", all_info, re.I):
            comp = "Big Bash League"
        elif re.search(r"\b(?:auckland\s+aces|northern\s+brave|central\s+stags|canterbury|otago|wellington\s+firebirds)\b", all_info, re.I):
            comp = "Super Smash (NZ)"

    if sport == "Hockey su ghiaccio" and re.search(HOCKEY_U20_ALLOW_RE, all_info, re.I):
        comp = "Mondiali Hockey U20"

    if sport == "Rugby" and re.search(r"\b(?:urc|united\s+rugby|dreigiau|caerdydd|gweilch|ospreys|scarlets|munster|leinster|benetton|zebre)\b", all_info, re.I) and comp in ("Rugby", ""):
        comp = "United Rugby Championship"

    if sport == "NBA":
        if re.search(r"\bcrunch\s*time\b|simulcast", all_info, re.I):
            return "NBA", "NBA Crunch Time (Simulcast)"
        comp = "NBA Cup" if "nba cup" in all_info.lower() else "NBA"

    fase = estrai_fase_it(head_info, sport=sport)
    if fase and fase.lower() not in comp.lower():
        comp = f"{comp} • {fase}"

    is_crk = sport == "Cricket"
    match_str = estrai_match_da_testo(t) or estrai_match_da_testo(st)
    if match_str:
        match_str = traduci_evento_it(match_str, is_cricket=is_crk)
        ev = f"NFL: {match_str}" if comp.startswith("NFL") and "nfl" not in match_str.lower() else match_str
    else:
        ev = traduci_evento_it(t, is_cricket=is_crk)
    return comp, ev


def classifica_sport(title_text, full_text_for_checks, canale_solo_sport=False, paese="", cats_text="", canale=""):
    if (canale or "").strip().lower() in {"20 mediaset", "e.tv", "rete 4", "iris", "cine34", "la5", "ketnet"}:
        return None
    tl, cl = _norm_apos(title_text).lower(), _norm_apos(cats_text).lower()
    t = _norm_apos(full_text_for_checks or title_text).lower()
    tl_lat = translit_greek(translit_cyrillic(tl)).lower()
    cl_lat = translit_greek(translit_cyrillic(cl)).lower()
    t_lat = translit_greek(translit_cyrillic(t)).lower()
    tl_all = f"{tl} {tl_lat}"
    t_all = f"{t} {t_lat}" if canale_solo_sport else f"{tl_all} {cl} {cl_lat}"

    if (cl and re.search(NON_SPORT_CATS_REGEX, f"{cl} {cl_lat}", re.I)) or re.search(NON_SPORT_CATS_REGEX, tl_all, re.I):
        return None
    if any(p in t_all for p in PAROLE_DA_ESCLUDERE) or re.search(TITLE_ONLY_EXCLUDE_REGEX, tl_all) or BANNED_EVENT_RE.search(t_all):
        return None
    if re.search(REPLAY_REGEX, tl_all) or (re.search(REPLAY_REGEX, t_all) and not re.search(LIVE_WORDS_REGEX, tl_all)):
        return None
    if ha_anno_passato(tl) or any(re.search(pat, t_all) for pat in ESCLUDI_SPORT_REGEX) or re.search(CANALI_BR_ESCLUSI_REGEX, t_all):
        return None

    # Mondiali U17 ammessi SOLO nei mesi di torneo reale (ott/nov); Mondiali U20 Hockey sempre ammessi!
    is_hockey_u20 = bool(re.search(HOCKEY_U20_ALLOW_RE, t_all))
    is_u17_season = (NOW.month in (10, 11)) and bool(re.search(r"\b(?:fifa\s+u-?17|(?:mondiali|world\s+cup)[^.\n]{0,30}(?:u-?17|under\s*17))\b", t_all))
    if not (is_hockey_u20 or is_u17_season) and re.search(SECONDA_DIVISIONE_REGEX, t_all):
        return None
    if re.search(CALCIO_FEMMINILE_REGEX, t_all) and not re.search(CALCIO_FEMMINILE_TOP_RE, t_all) and not re.search(r"\b(?:cricket|t20i?|odi|pallavolo|volley|pallamano|handball|pallanuoto|sci|ski|snowboard|biathlon|nuoto|atletica|scherma|tennis|ciclocross|pattinaggio)\b", t_all):
        return None
    if re.search(TR_MINOR_CALCIO_REGEX, t_all) and not re.search(EURO_CUPS_REGEX, t_all):
        return None

    is_known_basket_eu = bool(re.search(BASKET_EU_CLUBS_FIX_RE, t_all) or re.search(BASKET_EURO_CUPS_REGEX, t_all))
    if not re.search(EURO_CUPS_REGEX, t_all) and not is_known_basket_eu:
        if any(re.search(rx, t_all) for rx in (AZERBAIJAN_CALCIO_REGEX, CZECH_CALCIO_REGEX, HUNGARY_CALCIO_REGEX, CROATIA_CALCIO_REGEX, POLAND_CALCIO_REGEX, DANISH_CALCIO_REGEX, CYPRUS_CALCIO_REGEX, SLOVAKIA_CALCIO_REGEX, RUSSIA_CALCIO_REGEX, AUSTRIA_CALCIO_REGEX, SERBIA_CALCIO_REGEX, ALBANIA_CALCIO_REGEX, MONTENEGRO_CALCIO_REGEX, UK_MINOR_CALCIO_REGEX, SPAIN_MINOR_CALCIO_REGEX, BOSNIA_CALCIO_REGEX, ROMANIA_CALCIO_REGEX)):
            return None
    if re.search(AUSTRIA_BASKET_REGEX, t_all) or re.search(ABA_EXCL_REGEX, t_all) or re.search(US_SOCCER_REGEX, t_all):
        return None

    is_match_or_race = bool(re.search(r"(\s+-\s+|\s+–\s+|\bvs?\.?\b|×|\s+x\s+|\s+@\s+|\b(?:slalom|discesa|super-?g|gigante|biathlon|salto|ski\s+jump|skispringen|snowboard|ciclocross|cyclo[\s-]*cross|superprestige|x2o|gavere|namur|zolder|diegem|big\s*bash|\bbbl\b|test\s+match|t20i?|world\s+juniors?|ms\s+u-?20|diretta\s+gol|red\s*zone)\b)", tl_all))
    if re.search(MAGAZINE_ALWAYS_REGEX, tl_all) or (not is_match_or_race and (re.search(MAGAZINE_ALWAYS_REGEX, t_all) or re.search(MAGAZINE_NO_MATCH_REGEX, tl_all))):
        return None

    if is_hockey_u20:
        return "Hockey su ghiaccio"
    if re.search(r"\b(?:pro\s+recco|an\s+brescia|pallanuoto|water\s*polo|waterpolo|vaterpolo)\b", tl_all):
        return "Pallanuoto"
    if re.search(r"\bnfl\b", tl_all):
        return "Football Americano"
    if canale == "Sky Sports Darts":
        return "Snooker & Darts"
    if canale in ("Sky Sports Cricket", "Sky SpCricket") and is_match_or_race:
        return "Cricket"
    if re.search(BASKET_EU_CLUBS_FIX_RE, tl_all) and not re.search(BASKET_FEMMINILE_REGEX, t_all):
        return "Basket"

    def valida(sp):
        if sp == "Golf" and not re.search(GOLF_ALLOWED_REGEX, t_all):
            return None
        if sp == "Hockey su ghiaccio" and not (re.search(HOCKEY_ALLOWED_REGEX, t_all) or is_hockey_u20):
            return None
        if sp == "Pallamano" and not (re.search(HANDBALL_EURO_REGEX, t_all) or re.search(PALLAMANO_IT_SUPERCOPPA_RE, t_all)):
            return None
        if sp == "Pallanuoto" and paese != "Grecia" and not (re.search(ITALIAN_WATERPOLO_REGEX, t_all) or re.search(WATERPOLO_INTL_REGEX, t_all)):
            return None
        if sp == "Boxe" and BOXE_EXCL_RE.search(t_all):
            return None
        if sp == "NBA" and not _NBA_FRANCHISES_RE.search(tl_all) and "crunch time" not in tl_all:
            return "Basket"
        if sp == "Basket" and (re.search(BASKET_FEMMINILE_REGEX, t_all) or re.search(ABA_EXCL_REGEX, t_all)):
            return None
        if sp == "Calcio" and re.search(CALCIO_FEMMINILE_REGEX, t_all) and not re.search(CALCIO_FEMMINILE_TOP_RE, t_all):
            return None
        if sp == "Equitazione" and not re.search(EQUI_ALLOWED_REGEX, t_all):
            return None
        if sp == "Curling" and not re.search(OLY_CUR_ALLOWED_REGEX, t_all):
            return None
        if sp == "Vela" and not re.search(OLY_SAIL_ALLOWED_REGEX, t_all):
            return None
        if sp == "Triathlon" and not re.search(OLY_TRI_ALLOWED_REGEX, t_all):
            return None
        if sp == "Badminton" and not re.search(OLY_BADM_ALLOWED_REGEX, t_all):
            return None
        if sp == "Tennistavolo" and not re.search(OLY_TT_ALLOWED_REGEX, t_all):
            return None
        if sp == "Judo & Lotta" and not re.search(OLY_JUDO_ALLOWED_REGEX, t_all):
            return None
        return sp

    for sport, patterns in REGOLE_SPORT:
        if any(re.search(pat, tl_all) for pat in patterns):
            r = valida(sport)
            if r is not None:
                return r
    if cl:
        for sport, patterns in REGOLE_SPORT:
            if sport != "Calcio" and any(re.search(pat, f"{cl} {cl_lat}") for pat in patterns):
                r = valida(sport)
                if r is not None:
                    return r
    if canale_solo_sport:
        for sport, patterns in REGOLE_SPORT:
            if any(re.search(pat, f"{t} {t_lat}") for pat in patterns):
                r = valida(sport)
                if r is not None:
                    return r
        if re.search(r"(\bvs\.?\b|\s-\s|\s–\s|\s—\s|\s@\s)", tl_all):
            return "Match Sconosciuto"
    return None


BASKET_INTL_REGEX = r"\b(?:nba|eurolega|euroleague|evroliga|eurocup|fiba\s+europe\s+cup|basketball\s+champions\s+league|\bbcl\b|fiba|mondiali|world\s+cup|europei|eurobasket|olimp|ncaa|march\s+madness)\b"
