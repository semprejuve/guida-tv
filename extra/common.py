import concurrent.futures
import email.utils
import html as html_lib
import json
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urlparse
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None

TZ_ROMA = ZoneInfo("Europe/Rome")
TZ_UTC = ZoneInfo("UTC")

CACHE_TRANSL_FILE = "cache_traduzioni.json"
CACHE_PREVIEW_FILE = "cache_url_preview.json"

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}
_THREAD_LOCAL = threading.local()
_PREVIEW_LOCK = threading.Lock()
_TRANSL_LOCK = threading.Lock()
_DECODE_SEMAPHORE = threading.Semaphore(3)


def has_pro_translator():
    return bool((os.environ.get("DEEPL_API_KEY") or "").strip() or (os.environ.get("GEMINI_API_KEY") or "").strip())


_ITALIA_HIGHLIGHT_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|fip\b|fis\b|fci\b|fise\b|"
    r"fijlkam|fitet|fipe|fic\b|federnuoto|federscherma|federhandball|federugby|federciclismo|crickitalia|fir\b|figh\b|fibs\b|fih\b|"
    r"serie\s*a2?|serie\s*b|coppa\s+italia|supercoppa\s+italiana|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|corriere\s+dello\s+sport|lba|lbatv|superlega|settebello|setterosa|"
    r"italrugby|italbasket|italvolley|italnuoto|nazionale\s+italiana|"
    r"juventus|juve|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|calcio\s+como|como\s+1907|il\s+como|del\s+como|al\s+como|parma|genoa|cagliari|udinese|"
    r"verona|lecce|pisa|palermo|sampdoria|sassuolo|spezia|cremonese|modena|bari|brescia|cesena|catanzaro|salernitana|"
    r"frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza|scafati|pistoia|cant[ùu]|"
    r"virtus\s+bologna|olimpia\s+milano|reyer|dolomiti\s+energia|derthona|tortona|dinamo\s+sassari|aquila\s+trento|trento|"
    r"varese|trieste|trapani|cremona|reggio\s+emilia|treviso|udine|bc\s+roma|maxima\s+roma|virtus\s+roma|banchi|magro|schio|pesaro|forl[ìi]|cividale|avellino|"
    r"galbiati|scariolo|trinchieri|messina|poeta|spagnolo|procida|tonut|melli|pajola|polonara|spissu|mannion|ricci|fontecchio|banchero|gallinari|"
    r"benetton|zebre|petrarca|rovigo|viadana|valorugby|conegliano|scandicci|novara|chieri|civitanova|lube|perugia|piacenza|vero\s+volley|millenium|cisterna|cuneo|padova|prata|"
    r"velasco|de\s+giorgi|egonu|antropova|orro|sylla|danesi|fahr|cambi|nervini|giovannini|piomboni|bracchi|"
    r"giannelli|michieletto|lavia|balaso|roman[òo]|galassi|bottolo|sbertoli|bovolenta|rychlicki|sanguinetti|"
    r"pro\s+recco|an\s+brescia|rn\s+savona|savona|posillipo|ortigia|de\s+akker|sis\s+roma|ekipe|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano|erice|"
    r"sinner|musetti|berrettini|paolini|errani|cobolli|cocciaretto|nardi|maestrelli|goggia|brignone|trocker|pirovano|della\s+mea|franzoni|casse|malsiner|dominik\s+paris|vinatzer|"
    r"giacomel|vittozzi|wierer|pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|crippa|tamberi|jacobs|furlani|"
    r"paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|tocci|"
    r"fioravanti|macchi|marini|errigo|volpi|favaretto|casasola|viezzi|pozzovivo|ganna|jonathan\s+milan|ciccone|tiberi|pellizzari|longo\s+borghini|balsamo|"
    r"dell['’]aquila|simone\s+alessio|bonicelli|casadei|bellandi|pirelli|antonelli|bagnaia|bulega|gabarrini|ducati|aprilia)\b",
    re.I,
)

_ITALIA_STRONG_RE = _ITALIA_HIGHLIGHT_RE

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "degli", "delle", "da", "dal", "in", "nel",
    "nella", "su", "con", "per", "tra", "che", "non", "una", "uno", "un", "alla", "sono", "come", "dove", "oggi",
    "diritti", "tv", "streaming", "gratis", "gratuito", "gratuita", "gratuitamente", "diretta", "chiaro", "partita",
    "partite", "guardare", "vedere", "accordo", "ufficiale", "nuovo", "nuova", "stagione", "trasmette",
    "the", "and", "for", "with", "from", "over", "after", "into", "will", "new", "how", "watch", "free", "live",
    "rights", "deal", "stream", "broadcast", "les", "des", "pour", "avec", "dans", "sur", "los", "las", "para",
    "por", "der", "die", "das", "und", "mit", "von", "secures", "wins", "signs", "lands", "says", "report", "reportedly",
}

BAD_TRANSL_CACHE_VALUES = {
    "la squadra", "francia occidentale", "televisione francese", "mercato del piede", "televisione avanzata",
    "oggi", "orologio multimediale sportivo", "circolo aziendale sportivo", "mondo dello sport",
    "notizie tv a banda larga", "lo sport illustrato", "televisione digitale", "il gruppo informatico",
}

_BAD_CACHE_SUBSTR_RE = re.compile(
    r"(?:rotowire\.com\s+per\s+ulteriori|antipasto\s+previsto|guardia\s+della\s+porta|eccoci\s+qui!|artemi\s+shooter|"
    r"lista\s+degli\s+sfortunati|lista\s+sfortunati|potenziali\s+bersagli\s+cablati|il\s+pi[uù]\s+grande\s+scambio|"
    r"partenza/sedenza|mine\s+antiuomo|giochi\s+di\s+bocce|obiettivi\s+commerciali|discorsi\s+commerciali|voci\s+commerciali|lucca\s+al\s+genova|"
    r"altri\s+scambio|di\s+non\s+segnalare|non\s+riferir[aà]|non\s+si\s+segnaler[aà]|mercato\s+(?:di|delle?)\s+acquisizion|"
    r"carta\s+wild|l['’]offesa\s+di|nello\s+roster|\b(?:il|del|al|nel|sul|dal|un)\s+scambio\b|\b(?:i|dei|ai|nei|sui|dai)\s+scambi\b|"
    r"dei\s+senatori|i\s+senatori|tra\s+i\s+lupi|mitigatore\s+in|nelle\s+sparatorie|la\s+williams\s+ottiene|"
    r"lo\s+trade\s+deadline|lo\s+winter\s+classic|lo\s+pro\s+bowl|dello\s+pro\s+bowl|"
    r"potenziali\s+clienti|ormeggi\s+post-stagionali|ormeggi\s+playoff|parate\s+in\s+cambio|"
    r"\bgli\s+(?:bengals|ravens|celtics|broncos|rams|pacers|lightning|wizards|warriors|wolves|timberwolves|lakers|rockets|bucks|knicks|nets|bulls|suns|mavericks|clippers|pelicans|magic|cavaliers|nuggets|jazz|raptors|blazers|grizzlies|pistons|thunder|senators|bills|packers|chiefs|kings|leafs|maple\s+leafs|sharks|dodgers)\b|"
    r"\b(?:lo|dello|allo|nello|sullo)\s+(?:warriors|lakers|celtics|knicks|nets|bulls|bucks|sixers|76ers|clippers|"
    r"suns|mavericks|mavs|rockets|pelicans|heat|magic|cavaliers|cavs|nuggets|jazz|kings|hawks|raptors|blazers|"
    r"grizzlies|pistons|pacers|hornets|spurs|thunder|timberwolves|wolves|bills|chargers|commanders|wizards|giants|saints|"
    r"bears|lions|cowboys|ravens|steelers|browns|raiders|packers|jets|chiefs|49ers|seahawks|rams|cardinals|panthers|"
    r"falcons|buccaneers|eagles|jaguars|colts|titans|texans|vikings|bengals|broncos|dolphins|patriots|qualificazione)|"
    r"\b(?:il|gli)\s+diritti\s+tv\b)",
    re.I,
)

OUTLET_TAIL_RE = re.compile(
    r"(?:sport\s*in\s*tv|sport\s*in\s*media|sportinmedia|sportcal|sportbusiness|sportspro|broadband\s+tv\s+news|advanced\s+television|digital-?news(?:\.it)?|"
    r"calcio\s+e\s+finanza|sporteconomy|dday(?:\.it)?|dwdl|digital\s*fernsehen|quotenmeter|l['’]?[eé]quipe|rmc\s*sport|"
    r"reuters|bbc|sky\s+sports|espn|yahoo\s+sports|yahoo\s+news|yahoo\s+nachrichten|the\s+athletic|the\s+ringer|hoops\s+rumors|"
    r"2playbook|palco23|mundoplus|la\s+raz[oó]n|marca|diario\s+as|sport\.es|mundo\s+deportivo|dazn\s+news|mkt\s*esportivo|m[áa]quina\s+do\s+esporte|"
    r"sportico|sports\s+video\s+group|telecompaper|sat\s*kurier|totaal\s*tv|oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|sportmediaset|"
    r"tuttomercatoweb|tmw|calciomercato\.com|alfredo\s+pedull[aà]|rai\s*sport|ansa|coni|fisi|fidal|fin\b|federnuoto|on\s*rugby|federhandball|federscherma|"
    r"neveitalia|cyclingnews|tuttobiciweb|spaziociclismo|huddle\s*magazine|huddle\.org|dunkest|basket\s*usa|basketusa|trashtalk|play\.?it\s*usa|nba\s*passion|"
    r"ran\.de|sport1|spox|kicker|daily\s+faceoff|fangraphs|baseball\s+prospectus|pitcher\s+list|backdoorpodcast(?:\.com)?|"
    r"lega\s+basket\s+serie\s+a|sports\s+illustrated|gigantes\s+del\s+basket|basketeurope|bolavip|tribunnews|pikiran-?rakyat|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|matteo\s+moretto|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|fftoday|profootballtalk|abema\s*times|kompas|bolasport|detik|"
    r"isportconnect|broadcastpro|sportbuzzbusiness|suara\s+merdeka|dazn\s+notizie|footballr\.at|pianeta\s+serie\s+b|augsburger\s+allgemeine)",
    re.I,
)

_PHOTO_DATELINE_RE = re.compile(
    r"^(?:\s*\([^)]{0,120}(?:getty|imagn|icon\s+sportswire|reuters|ap\s+photo)[^)]{0,80}\)\s*\|?\s*(?:getty\s+images|imagn\s+images|icon\s+sportswire|reuters(?:\s+connect)?)?\s*)?"
    r"(?:mandatory\s+credit\s*:[^|]{0,120}\|\s*[^.]{0,60}\s+)?"
    r"(?:[A-Z][A-Z\s.,'-]{2,35}-\s*(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUN(?:E)?|JUL(?:Y)?|AUG(?:UST)?|SEP(?:TEMBER)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)\s+\d{1,2}(?:,\s*\d{4})?\s*:\s*)?"
    r"(?:.{0,380}?NOTE\s+TO\s+USER\s*:.*?(?:terms\s+and\s+conditions(?:\s+of\s+(?:the\s+)?(?:getty(?:\s+images)?|[^.]{0,30}))?\.{0,3}|consenting\s+to[^.]{0,60}\.{0,3}|$))?",
    re.I | re.S,
)

_NOISE_CREDIT_RE = re.compile(
    r"(?:\s*\(?(?:photo|foto|image|credit|via|credito)\s*(?:by|obbligatorio|:)\s*[^)|]{0,90}(?:getty\s+images?|imagn|reuters|cbs|usa\s+today|icon\s+sportswire|ap\s+photo)[^)|]*\)?|"
    r"\s*\|\s*(?:getty\s+images?|imagn\s+images?|icon\s+sportswire|usa\s+today\s+network)[^.]{0,60}|"
    r"\s*Visit\s+RotoWire\.com\s+for\s+more\s+analysis\s+on\s+this\s+update\.?|"
    r"\s*Visita\s+RotoWire\.com\s+per\s+ulteriori\s+analisi\s+su\s+questo\s+aggiornamento\.?|"
    r"\s*L['’]articolo\s+.{3,160}?\s+proviene\s+da\s+[^.]{2,40}\.?|"
    r"\s*(?:the\s+following\s+article|il\s+seguente\s+articolo|l['’]articolo|il\s+post|the\s+post)\s+.*?(?:appeared\s+first\s+on|apparso\s+per\s+la\s+prima\s+volta\s+su|originally\s+appeared\s+on|[èe]\s+apparso\s+originariamente\s+su)\s+[^.]{2,60}\.?|"
    r"\s*(?:originally\s+appeared\s+on|apparso\s+originariamente\s+su)\s+[A-Za-z0-9\s.'&-]{2,40}|"
    r"\s*(?:Fonte|Source)\s*\.?\s*$|"
    r"\s*(?:abbonati\s+per\s+leggere|leggi\s+l['’]articolo\s+completo|iscriviti\s+alla\s+newsletter|subscribe\s+to\s+read|sign\s+up\s+for\s+our\s+newsletter|this\s+content\s+is\s+for\s+members\s+only).*$)",
    re.I,
)

_US_TEAMS = (
    "49ers", "Bills", "Chargers", "Commanders", "Wizards", "Warriors", "Timberwolves", "Wolves", "Bulls", "Nets", "Bucks",
    "Giants", "Saints", "Bears", "Lions", "Cowboys", "Ravens", "Steelers", "Browns", "Raiders", "Packers", "Jets",
    "Chiefs", "Seahawks", "Rams", "Cardinals", "Panthers", "Falcons", "Buccaneers", "Eagles", "Jaguars", "Colts",
    "Titans", "Texans", "Vikings", "Bengals", "Broncos", "Dolphins", "Patriots", "Thunder", "Spurs", "Knicks",
    "Celtics", "Lakers", "Sixers", "76ers", "Clippers", "Suns", "Mavericks", "Mavs", "Rockets", "Pelicans", "Heat",
    "Magic", "Cavaliers", "Cavs", "Nuggets", "Jazz", "Kings", "Hawks", "Raptors", "Trail Blazers", "Blazers",
    "Grizzlies", "Pistons", "Pacers", "Hornets", "Maple Leafs", "Leafs", "Oilers", "Canucks", "Flames", "Bruins",
    "Sabres", "Kraken", "Red Wings", "Blackhawks", "Penguins", "Capitals", "Avalanche", "Lightning", "Senators",
    "Canadiens", "Blue Jackets", "Flyers", "Predators", "Hurricanes", "Devils", "Islanders", "Ducks", "Sharks",
    "Blues", "Wild", "Stars", "Mammoth", "Golden Knights", "Yankees", "Dodgers", "Padres", "Cubs", "Phillies",
    "Braves", "Mets", "Astros", "Red Sox", "White Sox", "Blue Jays", "Orioles", "Mariners", "Pirates", "Guardians",
)
_US_TEAMS_ALT = "|".join(re.escape(t) for t in _US_TEAMS)

_NON_NAME_HEADS = {
    "nfl", "nba", "mlb", "nhl", "ncaa", "wnba", "cfb", "breaking", "update", "updates", "injury", "injuries",
    "trade", "trades", "fantasy", "report", "reports", "source", "sources", "preview", "recap", "analysis",
    "stats", "week", "watch", "live", "video", "podcast", "free", "official", "confirmed", "exclusive",
    "mercato", "basket", "volley", "tennis", "ciclismo", "sunday notes", "game preview", "the bounce",
    "power rankings", "injury report", "injury update", "trade deadline", "pro bowl", "world juniors",
}

_PROTECT_LEADING_NAME_RE = re.compile(
    r"^([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+(?:\s+(?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+|de|del|la|van|von|Jr\.|Sr\.|II|III|IV)){1,3})\s*:"
)

# Disambiguazione IN INGLESE prima di Google GTX (zero parole italiane mescolate!)
_EN_DISAMBIG = [
    (r"(?<!Ottawa )\bSenators\b", "Ottawa Senators"),
    (r"(?<!Timber)\bWolves\b", "Timberwolves"),
    (r"(?<!Maple )\bLeafs\b", "Maple Leafs"),
    (r"\bCavs\b", "Cavaliers"),
    (r"\bMavs\b", "Mavericks"),
    (r"\bBucs\b", "Buccaneers"),
    (r"\brelievers?\b", "relief pitcher"),
    (r"\bshootouts?\b", "penalty shootout"),
    (r"\bwon['’]t\s+report\b", "will stay away from the team"),
    (r"\bnot\s+to\s+report\b", "to stay away from the team"),
    (r"\bto\s+not\s+report\b", "to stay away from the team"),
    (r"\bpermission\s+to\s+remain\s+away\b", "permission to stay away"),
    (r"\bbought\s+out\b", "released via buyout"),
    (r"\bwild\s+card\s+spot\b", "wild-card playoff spot"),
    (r"\blineup\s+landmines?\b", "risky lineup picks"),
    (r"\bwho\s+should\s+i\s+start\b", "best players to start"),
    (r"\bplayoff\s+berths?\b", "playoff spots"),
    (r"\bpostseason\s+berths?\b", "playoff spots"),
    (r"\bon\s+the\s+hot\s+seat\b", "facing firing pressure"),
    (r"\bholds?\s+off\b", "narrowly beats"),
    (r"\bpoints?\s+mark\b", "career points"),
    (r"\bwaiv(?:e|er)\s+wire\s+targets?\b", "waiver-wire additions"),
    (r"\bwaiv(?:e|er)\s+wire\b", "waiver-wire"),
    (r"\bblockbuster\s+trade\b", "major player swap"),
    (r"\bmock\s+trade\b", "hypothetical player swap"),
    (r"\btrade\s+targets?\b", "swap targets"),
    (r"\bother\s+trades?\b", "other swaps"),
]

# Solo sigle e brand davvero invariabili vengono tokenizzati
_INVAR_TOKENS = [
    (r"\bHere\s+we\s+go\b", "Here we go"),
    (r"\bStart\s*(?:/|,|and)\s*Sit\b", "Start/Sit"),
    (r"\btrade\s+deadline\b", "trade deadline"),
    (r"\btrade\s+kicker\b", "trade kicker"),
    (r"\bfirst\s+tax\s+apron\b", "first tax apron"),
    (r"\bsecond\s+tax\s+apron\b", "second tax apron"),
    (r"\bbuyout[- ]market\b", "mercato dei buyout"),
    (r"\bbuyout\b", "buyout"),
    (r"\bwaiver[-\s]+wire\b", "waiver wire"),
    (r"\bpower\s+play\b", "power play"),
    (r"\bPower\s+Rankings?\b", "Power Rankings"),
    (r"\bWinter\s+Classic\b", "Winter Classic"),
    (r"\bPro\s+Bowl\b", "Pro Bowl"),
    (r"\bAll-?Star\b", "All-Star"),
    (r"\bHall\s+of\s+Fame\b", "Hall of Fame"),
    (r"\bWorld\s+Juniors?\b", "World Juniors"),
    (r"\bPPR\b", "PPR"),
    (r"\bFAAB\b", "FAAB"),
    (r"\bGTD\b", "GTD"),
    (r"\bIR\b", "IR"),
    (r"\bGenoa\b", "Genoa"),
]

_ART_PLUR_MAP = {
    "il": ("i", "gli"), "lo": ("i", "gli"), "la": ("i", "gli"), "i": ("i", "gli"), "gli": ("i", "gli"), "le": ("i", "gli"),
    "del": ("dei", "degli"), "dello": ("dei", "degli"), "della": ("dei", "degli"), "dei": ("dei", "degli"), "degli": ("dei", "degli"),
    "al": ("ai", "agli"), "allo": ("ai", "agli"), "alla": ("ai", "agli"), "ai": ("ai", "agli"), "agli": ("ai", "agli"),
    "nel": ("nei", "negli"), "nello": ("nei", "negli"), "nella": ("nei", "negli"), "nei": ("nei", "negli"), "negli": ("nei", "negli"),
    "sul": ("sui", "sugli"), "sullo": ("sui", "sugli"), "sulla": ("sui", "sugli"), "sui": ("sui", "sugli"), "sugli": ("sui", "sugli"),
    "dal": ("dai", "dagli"), "dallo": ("dai", "dagli"), "dalla": ("dai", "dagli"), "dai": ("dai", "dagli"), "dagli": ("dai", "dagli"),
}

_TEAM_ART_RE = re.compile(
    rf"\b(il|lo|la|i|gli|le|del|dello|della|dei|degli|al|allo|alla|ai|agli|nel|nello|nella|nei|negli|sul|sullo|sulla|sui|sugli|dal|dallo|dalla|dai|dagli)\s+({_US_TEAMS_ALT})\b",
    re.I,
)
_CITY_TEAM_ART_RE = re.compile(
    rf"\b(il|lo|la|del|dello|della|al|allo|alla|nel|nello|nella|sul|sullo|sulla|dal|dallo|dalla)\s+((?:New\s+York|New\s+England|New\s+Orleans|New\s+Jersey|Los\s+Angeles|San\s+Francisco|San\s+Antonio|San\s+Diego|Golden\s+State|Tampa\s+Bay|Kansas\s+City|Green\s+Bay|Las\s+Vegas|Utah|Oklahoma\s+City|Salt\s+Lake|Colorado|Minnesota|Detroit|Chicago|Boston|Buffalo|Denver|Seattle|Miami|Houston|Dallas|Atlanta|Arizona|Philadelphia|Pittsburgh|Baltimore|Cleveland|Cincinnati|Tennessee|Indianapolis|Jacksonville|Carolina|Washington|Toronto|Montreal|Ottawa|Vancouver|Calgary|Edmonton|Memphis|Charlotte|Milwaukee|Brooklyn|Sacramento|Phoenix|Portland|Indiana|Orlando|Nashville)\s+(?:{_US_TEAMS_ALT}))\b",
    re.I,
)
_VERB_SG_TO_PL = [
    ("ha", "hanno"), ("è", "sono"), ("può", "possono"), ("deve", "devono"), ("sta", "stanno"), ("fa", "fanno"),
    ("va", "vanno"), ("dice", "dicono"), ("cerca", "cercano"), ("vuole", "vogliono"), ("segue", "seguono"),
    ("segua", "seguano"), ("consente", "consentono"), ("concede", "concedono"), ("effettua", "effettuano"),
    ("ottiene", "ottengono"), ("sospende", "sospendono"), ("piazza", "piazzano"), ("elenca", "elencano"),
    ("adotta", "adottano"), ("mantiene", "mantengono"), ("attiva", "attivano"), ("si muove", "si muovono"),
]
_VERB_PL_RE = re.compile(
    rf"\b({_US_TEAMS_ALT})\s+(" + "|".join(re.escape(sg) for sg, _ in _VERB_SG_TO_PL) + r")\b",
    re.I,
)
_VERB_PL_MAP = dict(_VERB_SG_TO_PL)

FREE_PROG_KW_RE = re.compile(
    r"(?:\b(?:gratis|gratuit[oaie]?|gratuitement|en\s+abierto|in\s+chiaro|kostenlos|frei\s+empfangbar|"
    r"free-?to-?air|free\s+to\s+(?:watch|stream)|watch\s+free|stream\s+free|live\s+free|for\s+free|\bfree\b|"
    r"en\s+clair|gr[áa]tis|de\s+gra[çc]a|em\s+aberto|sin\s+coste|sin\s+pago|no\s+subscription|ao\s+vivo|"
    r"siaran\s+langsung|tayang\s+gratis|nonton\s+gratis|tanpa\s+langganan|live\s+on\s+youtube|jadwal\s+siaran|"
    r"en\s+vivo|en\s+directo|streaming\s+gratis|libre|gratis\s+ver|freemium)\b|"
    r"無料|生中継|ฟรี|ดูฟรี|ถ่ายทอดสด|무료|무료\s*중계)",
    re.I,
)

NOT_FREE_TV_RE = re.compile(
    r"(?:\[\s*dazn\s*/\s*free\s*\]|~\!\(|LIVE@FREE|\*{2,}|steady\.page|36kr|abvmucet|demokratis\.co\.id|beritajejaring|cwibc\.co\.id|懂球帝|"
    r"\b(?:free\s+(?:agenc|agent|throw|kick|practice|transfer|hit|agency|trial|bets?|press|scoring)|prova\s+gratuit\w*|"
    r"prueba\s+gratuit\w*|essai\s+gratuit|gratis\s+test\w*|kostenlos\s+testen|free\s+trial|duty\s*free|tax\s*free|"
    r"injury[- ]free|spoiler[- ]free|tuition[- ]free|scholarship|codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|"
    r"bonus\s+bet|betting\s+promo|sportsbook|odds\b|parlay|best\s+bets|casino|bet365|betmgm|bwin|snai|sisal|goldbet|"
    r"draftkings|fanduel|sbk\b|bet\s*£?\d+|£\s*\d+\s+in\s+(?:football\s+)?free\s+bets|"
    r"rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|vipbox|totalsportek|livetv\.sx)\b)",
    re.I,
)

BIG_COMP_RE = re.compile(
    r"\b(?:premier\s+league|liga\s+endesa|acb|fa\s+cup|nba|nfl|nhl|mlb|serie\s*[ab]|bundesliga|laliga|ligue\s*1|"
    r"eredivisie|champions\s+league|europa\s+league|cl[áa]sico|saudi\s+pro|liga\s+mx|concacaf|copa\s+do\s+brasil|hypermotion|shopee\s+cup|championship|liga\s+portugal)\b",
    re.I,
)

_CONSENT_HOST_RE = re.compile(r"(?:news\.google\.com|consent\.google\.|accounts\.google\.|privacy\.|cookie)", re.I)


def _cap_match(orig, repl):
    return repl.capitalize() if orig and orig[0].isupper() else repl


def _is_gli_word(word):
    w = word.lower().strip()
    if w.startswith(("sh", "th", "ph", "ch", "wh")):
        return False
    return bool(re.match(r"^(?:[aeiou]|s[bcdfglmnprtvw]|z|ps|gn|x)", w))


def _pick_plur_art(art, next_word):
    pair = _ART_PLUR_MAP.get(art.lower())
    if not pair:
        return art
    out = pair[1] if _is_gli_word(next_word) else pair[0]
    return out.capitalize() if art[0].isup
