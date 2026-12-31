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
_DECODE_SEMAPHORE = threading.Semaphore(3)

_ITALIA_HIGHLIGHT_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s*team|coni|fisi|fidal|figc|fipav|fip\b|fis\b|fci\b|fise\b|"
    r"fijlkam|fitet|fipe|fic\b|federnuoto|federscherma|federhandball|federugby|federciclismo|crickitalia|f\.i\.n\.|fir\b|figh\b|fibs\b|fih\b|"
    r"serie\s*a2?|serie\s*b|coppa\s+italia|supercoppa\s+italiana|rai\s*(?:sport|1|2|3|play)?|mediaset|tv8|"
    r"sky\s+italia|dazn\s+italia|sportitalia|supertennis|corriere\s+dello\s+sport|lba|lbatv|superlega|settebello|setterosa|"
    r"italrugby|italbasket|italvolley|italnuoto|nazionale\s+italiana|"
    r"juventus|juve|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|calcio\s+como|como\s+1907|il\s+como|del\s+como|al\s+como|parma|genoa|cagliari|udinese|"
    r"verona|lecce|pisa|palermo|sampdoria|sassuolo|spezia|cremonese|modena|bari|brescia|cesena|catanzaro|salernitana|"
    r"frosinone|reggiana|cosenza|carrarese|mantova|juve\s+stabia|s[üu]dtirol|empoli|venezia|monza|scafati|pistoia|cant[ùu]|"
    r"virtus\s+bologna|olimpia\s+milano|reyer|dolomiti\s+energia|derthona|tortona|dinamo\s+sassari|aquila\s+trento|trento|"
    r"varese|trieste|trapani|cremona|reggio\s+emilia|treviso|udine|bc\s+roma|maxima\s+roma|virtus\s+roma|banchi|magro|schio|pesaro|forl[ìi]|cividale|avellino|"
    r"galbiati|scariolo|trinchieri|messina|poeta|spagnolo|procida|tonut|melli|pajola|polonara|spissu|mannion|ricci|fontecchio|banchero|gallinari|"
    r"benetton|zebre|petrarca|rovigo|viadana|valorugby|"
    r"conegliano|scandicci|novara|chieri|civitanova|lube|perugia|piacenza|vero\s+volley|millenium|cisterna|cuneo|padova|prata|"
    r"velasco|de\s+giorgi|egonu|antropova|orro|sylla|danesi|fahr|cambi|nervini|giovannini|piomboni|bracchi|"
    r"giannelli|michieletto|lavia|balaso|roman[òo]|galassi|bottolo|sbertoli|bovolenta|rychlicki|sanguinetti|"
    r"pro\s+recco|an\s+brescia|rn\s+savona|savona|posillipo|ortigia|de\s+akker|sis\s+roma|ekipe|"
    r"cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano|erice|"
    r"bolzano|ancona|montichiari|bormio|cortina|firenze|milano|genova|bergamo|pisano|trentino|friulano|carrarino|lucano|romagnolo|"
    r"sinner|musetti|berrettini|paolini|errani|cobolli|cocciaretto|nardi|maestrelli|goggia|brignone|trocker|pirovano|della\s+mea|franzoni|casse|malsiner|dominik\s+paris|vinatzer|"
    r"giacomel|vittozzi|wierer|pellegrino|fischnaller|moioli|deromedis|bagnis|battocletti|crippa|tamberi|jacobs|furlani|"
    r"paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|tocci|"
    r"fioravanti|macchi|marini|errigo|volpi|favaretto|casasola|viezzi|pozzovivo|ganna|jonathan\s+milan|ciccone|tiberi|pellizzari|longo\s+borghini|balsamo|"
    r"dell['’]aquila|simone\s+alessio|bonicelli|casadei|bellandi|pirelli|antonelli|bagnaia|bulega|gabarrini|ducati|aprilia)\b",
    re.I,
)

_ITALIA_STRONG_RE = re.compile(
    r"\b(?:italia(?:n[oaie])?|azzurr[oaie]|italia\s+team|nazionale\s+italiana|settebello|setterosa|"
    r"italrugby|italbasket|italvolley|italnuoto|crickitalia|"
    r"serie\s*a2?|serie\s*b|coppa\s+italia|supercoppa\s+italiana|lba|lbatv|lnp|superlega|serie\s*a\s+gold|serie\s*a\s*[eé]lite|"
    r"fidal|fisi|federnuoto|federscherma|federhandball|federugby|federciclismo|fci|fipav|fip|figh|fir|fibs|fisg|coni|"
    r"sinner|musetti|berrettini|paolini|errani|cobolli|cocciaretto|nardi|maestrelli|goggia|brignone|trocker|pirovano|della\s+mea|franzoni|casse|malsiner|dominik\s+paris|vinatzer|"
    r"giacomel|vittozzi|wierer|pellegrino|fischnaller|moioli|deromedis|battocletti|crippa|tamberi|jacobs|furlani|"
    r"paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|macchi|marini|"
    r"errigo|volpi|favaretto|casasola|viezzi|pozzovivo|ganna|jonathan\s+milan|ciccone|tiberi|pellizzari|longo\s+borghini|balsamo|"
    r"dell['’]aquila|simone\s+alessio|bonicelli|casadei|bellandi|pirelli|antonelli|bagnaia|bulega|ducati|aprilia|"
    r"galbiati|scariolo|trinchieri|messina|poeta|banchi|magro|spagnolo|procida|tonut|melli|pajola|polonara|spissu|mannion|ricci|fontecchio|banchero|"
    r"velasco|de\s+giorgi|egonu|antropova|orro|sylla|danesi|fahr|cambi|nervini|giovannini|piomboni|bracchi|"
    r"giannelli|michieletto|lavia|balaso|roman[òo]|galassi|bottolo|sbertoli|bovolenta|rychlicki|sanguinetti|"
    r"virtus\s+bologna|olimpia\s+milano|reyer|dolomiti\s+energia|derthona|tortona|cant[ùu]|pistoia|trieste|reggio\s+emilia|"
    r"trento|venezia|treviso|udine|bc\s+roma|maxima\s+roma|virtus\s+roma|schio|varese|pesaro|forl[ìi]|milano-cortina|"
    r"benetton\s+rugby|benetton|zebre|petrarca|rovigo|viadana|pro\s+recco|an\s+brescia|rn\s+savona|vero\s+volley|millenium|conegliano|scandicci|perugia|civitanova|modena|piacenza|cisterna|cuneo|"
    r"juventus|juve|inter|milan|napoli|roma|lazio|atalanta|fiorentina|bologna|torino|calcio\s+como|como\s+1907|il\s+como|del\s+como|al\s+como|"
    r"parma|genoa|cagliari|udinese|verona|lecce|pisa|sampdoria|mantova|palermo|monza|avellino|carrarese|juve\s+stabia|cassano\s+magnago|erice|sassari|brixen)\b",
    re.I,
)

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
    r"diverse\s+line\s+in\s+victory|partenza/sedenza|mine\s+antiuomo|giochi\s+di\s+bocce|"
    r"obiettivi\s+commerciali|discorsi\s+commerciali|lucca\s+al\s+genova|"
    r"potenziali\s+clienti|ormeggi\s+post-stagionali|ormeggi\s+playoff|parate\s+in\s+cambio|"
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
    r"sportico|sports\s+video\s+group|telecompaper|sat\s*kurier|totaal\s*tv|free\s+press\s+journal|"
    r"oa\s*sport|gazzetta|corriere\s+dello\s+sport|tuttosport|sportmediaset|tuttomercatoweb|tmw|calciomercato\.com|alfredo\s+pedull[aà]|"
    r"rai\s*sport|ansa|coni|fisi|fidal|fin\b|federnuoto|on\s*rugby|federhandball|federscherma|neveitalia|cyclingnews|tuttobiciweb|spaziociclismo|"
    r"huddle\s*magazine|huddle\.org|dunkest|basket\s*usa|basketusa|trashtalk|play\.?it\s*usa|nba\s*passion|ran\.de|sport1|spox|kicker|"
    r"daily\s+faceoff|fangraphs|baseball\s+prospectus|pitcher\s+list|backdoorpodcast(?:\.com)?|"
    r"lega\s+basket\s+serie\s+a|sports\s+illustrated|gigantes\s+del\s+basket|basketeurope|bolavip|tribunnews|mind-?rakyat|pikiran-?rakyat|"
    r"cbs\s+sports|nbc\s+sports|fox\s+sports|volley\s*news|gianluca\s+di\s+marzio|nicol[oò]\s+schira|fabrizio\s+romano|matteo\s+moretto|"
    r"the\s+real\s+champs|madrid\s+universal|calcionapoli24|notizie\s+napoli\s+calcio|napoli\s+magazine|radio\s+rossonera|voce\s+giallorossa|giallorossi\.net|"
    r"pianeta\s*basket|sportando|rotowire|fantasypros|rotoballer|fftoday|indian\s+television|sportsmint|profootballtalk|abema\s*times|"
    r"kompas|bolasport|detik|geo\s+super|ary\s+news|dawn|pptv|daily\s+star|channel\s*news\s*asia|cord\s*cutters|"
    r"isportconnect|sport\s+industry|broadcastpro|sportbuzzbusiness|mirror\s+us|empire\s+of\s+the\s+kop|suara\s+merdeka|"
    r"antenados\s+na\s+tv|dazn\s+notizie|footballr\.at|footballtransfers|livescore|caughtoffside|teamtalk|the\s+scottish\s+sun|sbk|"
    r"diario\s+de\s+santiago|la\s+opini[oó]n\s+de\s+m[aá]laga|l['’]opinione\s+di\s+malaga|pianeta\s+serie\s+b|augsburger\s+allgemeine|xataka\s+smart\s+home|estenerife|maistecnologia|la\s+nueva\s+tendencia|la\s+nuova\s+tendenza)",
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
    "mercato", "basket", "volley", "tennis", "ciclismo", "notice", "note", "notes", "more", "latest",
    "inside", "why", "how", "top", "who", "what", "where", "when", "here", "transfer", "transfers",
    "diritti", "news", "flash", "rapid", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "quick", "final", "round", "game", "playoffs", "draft", "deadline", "morning", "evening",
    "fantasy football", "fantasy basketball", "fantasy hockey", "fantasy baseball", "breaking news", "latest news",
    "trade deadline", "injury update", "injury report", "power rankings", "start sit",
    "the bounce", "nfl wake-up call", "pro bowl", "world juniors", "here we go", "outgoing", "best of bp",
}

_PROTECT_LEADING_NAME_RE = re.compile(
    r"^([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+(?:\s+(?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’.-]+|de|del|la|van|von|Jr\.|Sr\.|II|III|IV)){1,3})\s*:"
)

# Ogni sostituzione pre-traduzione viene TOKENIZZATA così Google Translate non la storpia mai più!
_PRE_REWRITES_EN = [
    (r"\bwaiv(?:e|er)\s+wire\s+pickups?\b", "obiettivi al waiver wire"),
    (r"\bwaiv(?:e|er)\s+wire\s+targets?\b", "obiettivi al waiver wire"),
    (r"\bwaiv(?:e|er)\s+wire\b", "waiver wire"),
    (r"\boff\s+(?:the\s+)?injury\s+report\b", "disponibile (fuori dal report infortuni)"),
    (r"\bon\s+injured\s+reserve\b", "in lista infortunati (IR)"),
    (r"\boff\s+injured\s+reserve\b", "dalla lista infortunati (IR)"),
    (r"\binjured\s+reserve\b", "lista infortunati (IR)"),
    (r"\btrade\s+targets?\b", "obiettivi di scambio"),
    (r"\btrade\s+talks?\b", "voci di scambio"),
    (r"\btrade\s+rumors?\b", "voci di scambio"),
    (r"\btrade\s+value\b", "valore di scambio"),
    (r"\btrade\s+impact\b", "impatto dello scambio"),
    (r"\btrade\s+candidates?\b", "candidati a uno scambio"),
    (r"\bblockbuster\s+trade\b", "maxi-scambio"),
    (r"\bmock\s+trade\b", "ipotesi di scambio"),
    (r"\btraded\b", "ceduto in uno scambio"),
    (r"\btrade\b", "scambio"),
    (r"\bplayoff\s+berths?\b", "posti ai playoff"),
    (r"\bpostseason\s+berths?\b", "posti ai playoff"),
    (r"\bplayoff\s+picture\b", "quadro playoff"),
    (r"\bbowl\s+games?\b", "Bowl"),
    (r"\bdraft\s+prospects?\b", "prospetti del Draft"),
    (r"\bprospects?\b", "prospetti"),
    (r"\blineup\s+landmines?\b", "rischi di formazione"),
    (r"\bsmash\s+starts?\b", "scelte top di giornata"),
    (r"\bwho\s+should\s+i\s+start\b", "chi schierare"),
    (r"\bstart\s*(?:/|and|,)\s*sit\b|\bstart\s*'em,?\s*sit\s*'em\b", "Start/Sit"),
    (r"\bmust-?start\b", "titolare fisso"),
    (r"\bmust-?sit\b", "da lasciare in panchina"),
    (r"\bmust-?add\b", "priorità al waiver wire"),
    (r"\bcut\s+list\b", "lista tagli"),
    (r"\bbench\s+stash(?:es)?\b", "colpo da panchina"),
    (r"\bgame-?time\s+decision\b", "decisione pre-partita (GTD)"),
    (r"\bday-?to-?day\b", "valutato giorno per giorno"),
    (r"\bweek-?to-?week\b", "valutato settimana per settimana"),
    (r"\bruled\s+out\b", "dichiarato indisponibile"),
    (r"\bruled\s+in\b", "dichiarato disponibile"),
    (r"\bquestionable\b", "in dubbio"),
    (r"\bdoubtful\b", "improbabile"),
    (r"\bfull\s+practice\b", "allenamento completo"),
    (r"\blimited\s+(?:in\s+)?practice\b", "allenamento limitato"),
    (r"\bdid\s+not\s+practice\b|\bno\s+practice\b", "nessun allenamento"),
    (r"\bminutes?\s+restriction\b", "limitazione di minuti"),
    (r"\bshut(?:s)?\s+down\b", "ferma"),
    (r"\bshootouts?\b", "rigori (shootout)"),
    (r"\bin\s+return\b", "al rientro"),
    (r"\bpoints?\s+mark\b", "punti in carriera"),
    (r"\brelievers?\b", "rilievo"),
    (r"\bholds?\s+off\b", "supera di misura"),
    (r"\bon\s+the\s+hot\s+seat\b", "a rischio esonero"),
    (r"\(\s*head\s*\)", "(testa)"),
    (r"\(\s*back\s*\)", "(schiena)"),
    (r"\bfree-?to-?air\b", "in chiaro"),
    (r"\bmedia\s+rights\b", "diritti TV e media"),
    (r"\bbroadcast(?:ing)?\s+rights\b", "diritti televisivi"),
    (r"\brights\s+deal\b", "accordo sui diritti TV"),
    (r"\bcommercial\s+deal\b", "accordo commerciale"),
    (r"\bsublicen[cs]e\b", "sublicenza"),
    (r"\bcarriage\s+deal\b", "accordo di distribuzione"),
    (r"\bFAST\s+channel\b", "canale FAST"),
]
_PRE_REWRITES_FR = [
    (r"\bs['’]offre\b", "si aggiudica"),
    (r"\bdroits\s+t[ée]l[ée]\b", "diritti TV"),
    (r"\ben\s+clair\b", "in chiaro"),
]

_PROTECT_TERMS = [
    (r"\bHere\s+we\s+go\b", "Here we go"),
    (r"\bStart/Sit\b", "Start/Sit"),
    (r"\btrade\s+deadline\b", "trade deadline"),
    (r"\bwaiver\s+wire\b", "waiver wire"),
    (r"\bpower\s+play\b", "power play"),
    (r"\bpenalty\s+kill\b", "penalty kill"),
    (r"\bplay-?in\b", "Play-In"),
    (r"\bpower\s+rankings?\b", "Power Rankings"),
    (r"\bstarting\s+pitcher\b", "starting pitcher"),
    (r"\bbullpen\b", "bullpen"),
    (r"\bshutout\b", "shutout"),
    (r"\bhat\s+trick\b", "hat trick"),
    (r"\btouchdowns?\b", "touchdown"),
    (r"\bfield\s+goals?\b", "field goal"),
    (r"\bpick-?six\b", "pick-six"),
    (r"\bhome\s+runs?\b", "home run"),
    (r"\bfumbles?\b", "fumble"),
    (r"\bsacks?\b", "sack"),
    (r"\broster\b", "roster"),
    (r"\bhandcuffs?\b", "handcuff"),
    (r"\bsleepers?\b", "sleeper"),
    (r"\bstreamers?\b", "streamer"),
    (r"\bSuperflex\b", "Superflex"),
    (r"\bHalf-?PPR\b", "Half-PPR"),
    (r"\bFull-?PPR\b", "Full-PPR"),
    (r"\bPPR\b", "PPR"),
    (r"\bFAAB\b", "FAAB"),
    (r"\bDynasty\b", "Dynasty"),
    (r"\bD/ST\b", "D/ST"),
    (r"\bStatcast\b", "Statcast"),
    (r"\bxwOBA\b", "xwOBA"),
    (r"\bWHIP\b", "WHIP"),
    (r"\bGTD\b", "GTD"),
    (r"\bDNP\b", "DNP"),
    (r"\bIR\b", "IR"),
    (r"\bMCL\b", "MCL"),
    (r"\bACL\b", "ACL"),
    (r"\bLCL\b", "LCL"),
    (r"\bPCL\b", "PCL"),
    (r"\bbuy-?low\b", "buy-low"),
    (r"\bsell-?high\b", "sell-high"),
    (r"\bWorld\s+Juniors?\b", "World Juniors"),
    (r"\bWinter\s+Classic\b", "Winter Classic"),
    (r"\bPro\s+Bowl\b", "Pro Bowl"),
    (r"\bAll-?Star\b", "All-Star"),
    (r"\bHall\s+of\s+Fame\b", "Hall of Fame"),
    (r"\bFree\s+Agenc(?:y|ies)\b", "Free Agency"),
    (r"\bFree\s+Agents?\b", "Free Agent"),
    (r"\b(?:Genoa|DAZN|ABEMA|TVer|Caz[ée]TV|Canal\s+GOAT|Xsports|GE\s+TV|SportyNet|Eurovision\s+Sport|Sky\s+Sports|TNT\s+Sports|RotoWire|RotoBaller|FantasyPros|FFToday|FanGraphs|Baseball\s+Prospectus|Daily\s+Faceoff|CBS\s+Sports|ESPN|BBC|ITV)\b", None),
    (rf"\b(?:{_US_TEAMS_ALT})\b", None),
]

_TEAM_ARTICLE_RE = re.compile(
    rf"\b(lo|il|la|dello|del|della|allo|al|alla|nello|nel|nella|sullo|sul|sulla|dallo|dal|dalla)\s+({_US_TEAMS_ALT})\b",
    re.I,
)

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


def _fix_italian_articles(text):
    def _is_gli_word(word):
        w = word.lower()
        return bool(re.match(r"^(?:[aeiou]|s[bcdfglmnprtvw]|z|ps|gn|x)", w))

    def _repl(m):
        art, team = m.group(1), m.group(2)
        low_a = art.lower()
        is_gli = _is_gli_word(team)
        mapping = {
            "lo": "gli" if is_gli else "i",
            "il": "gli" if is_gli else "i",
            "la": "gli" if is_gli else "i",
            "dello": "degli" if is_gli else "dei",
            "del": "degli" if is_gli else "dei",
            "della": "degli" if is_gli else "dei",
            "allo": "agli" if is_gli else "ai",
            "al": "agli" if is_gli else "ai",
            "alla": "agli" if is_gli else "ai",
            "nello": "negli" if is_gli else "nei",
            "nel": "negli" if is_gli else "nei",
            "nella": "negli" if is_gli else "nei",
            "sullo": "sugli" if is_gli else "sui",
            "sul": "sugli" if is_gli else "sui",
            "sulla": "sugli" if is_gli else "sui",
            "dallo": "dagli" if is_gli else "dai",
            "dal": "dagli" if is_gli else "dai",
            "dalla": "dagli" if is_gli else "dai",
        }
        new_a = mapping.get(low_a, art)
        if art[0].isupper():
            new_a = new_a.capitalize()
        return f"{new_a} {team}"

    t = _TEAM_ARTICLE_RE.sub(_repl, text)
    fixes = [
        (r"\b(?:lo|il)\s+qualificazione\s+playoff\b", "la qualificazione playoff"),
        (r"\b(?:il|gli)\s+diritti\s+TV\b", "i diritti TV"),
        (r"\blista\s+degli\s+sfortunati\b", "lista infortunati"),
        (r"\blista\s+sfortunati\b", "lista infortunati"),
        (r"\bobiettivi\s+commerciali\b", "obiettivi di scambio"),
        (r"\bdiscorsi\s+commerciali\b", "voci di scambio"),
        (r"\bpotenziali\s+clienti\b", "prospetti"),
        (r"\bgiochi\s+di\s+bocce\b", "Bowl"),
        (r"\bormeggi\s+post-stagionali\b", "posti ai playoff"),
        (r"\bormeggi\s+playoff\b", "posti ai playoff"),
        (r"\bpartenza/sedenza\b", "Start/Sit"),
        (r"\bChi\s+dovrei\s+iniziare\b", "Chi schierare"),
        (r"\bChi\s+dovrei\s+sedermi\b", "Chi lasciare in panchina"),
        (r"\bmine\s+antiuomo\s+della\s+formazione\b", "rischi di formazione"),
        (r"\bparate\s+in\s+cambio\b", "parate al rientro"),
        (r"\balle\s+prove\s+di\s+(lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)\b", r"all'allenamento di \1"),
        (r"\bregistra\s+le\s+prove\s+complete\b", "completa l'allenamento"),
        (r"\blimitato\s+nelle\s+prove\b", "limitato in allenamento"),
        (r"\bfornito\s+quattro\s+valide\b", "messo a segno quattro cariche (hits)"),
        (r"\bpropone\s+i\s+Mondiali\b", "si aggiudica i Mondiali"),
        (r"\bLucca\s+al\s+Genova\b", "Lucca al Genoa"),
        (rf"\b({_US_TEAMS_ALT})\s+ha\b", r"\1 hanno"),
        (rf"\b({_US_TEAMS_ALT})\s+è\s+andat[oa]\b", r"\1 sono andati"),
        (rf"\b({_US_TEAMS_ALT})\s+sospende\b", r"\1 sospendono"),
    ]
    for pat, repl in fixes:
        t = re.sub(pat, repl, t, flags=re.I)
    return t


def http_get(url, headers=None, timeout=12, impersonate=False):
    hdrs = dict(DEFAULT_HEADERS)
    if headers:
        hdrs.update(headers)
    if impersonate and cffi_requests is not None:
        sess = getattr(_THREAD_LOCAL, "cffi_sess", None)
        if sess is None:
            sess = cffi_requests.Session(impersonate="chrome")
            _THREAD_LOCAL.cffi_sess = sess
        try:
            cffi_hdrs = {k: v for k, v in hdrs.items() if k.lower() != "user-agent"}
            r = sess.get(url, headers=cffi_hdrs, timeout=timeout, allow_redirects=True)
            if r.status_code not in (403, 500, 502, 503, 504):
                return r
        except Exception:
            pass
    sess = getattr(_THREAD_LOCAL, "req_sess", None)
    if sess is None:
        sess = requests.Session()
        _THREAD_LOCAL.req_sess = sess
    return sess.get(url, headers=hdrs, timeout=timeout, allow_redirects=True)


def write_json_atomic(path, payload):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def now_roma():
    return datetime.now(TZ_ROMA)


def is_italia_news(txt, strict=False):
    pat = _ITALIA_STRONG_RE if strict else _ITALIA_HIGHLIGHT_RE
    return bool(pat.search(txt or ""))


def http_text(url, headers=None, timeout=12, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            raw = getattr(r, "content", None)
            if isinstance(raw, (bytes, bytearray)):
                ctype = (getattr(r, "headers", {}) or {}).get("Content-Type", "").lower()
                enc = (getattr(r, "encoding", "") or "").lower()
                if "iso-8859-1" in ctype or "latin" in ctype:
                    return raw.decode("iso-8859-1", errors="replace")
                if not enc or enc in ("iso-8859-1", "latin-1", "latin1", "ascii"):
                    try:
                        return raw.decode("utf-8")
                    except UnicodeDecodeError:
                        return raw.decode(getattr(r, "apparent_encoding", None) or "utf-8", errors="replace")
            return r.text or ""
    except Exception:
        pass
    return ""


def load_preview_cache():
    if os.path.exists(CACHE_PREVIEW_FILE):
        try:
            with open(CACHE_PREVIEW_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                cutoff = int(time.time()) - 25 * 86400
                return {
                    k: v for k, v in d.items()
                    if isinstance(k, str) and isinstance(v, dict) and v.get("ts", 0) >= cutoff
                }
        except Exception:
            pass
    return {}


def save_preview_cache(cache):
    try:
        if len(cache) > 3000:
            items = sorted(cache.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)[:2200]
            cache = dict(items)
        write_json_atomic(CACHE_PREVIEW_FILE, cache)
    except Exception:
        pass


def decode_gn_url(url, preview_cache=None):
    if not url or "news.google.com" not in url:
        return url
    if preview_cache is not None:
        hit = preview_cache.get(url)
        if hit and hit.get("u") and "news.google.com" not in hit["u"]:
            return hit["u"]
    if gnewsdecoder is None:
        return url
    with _DECODE_SEMAPHORE:
        try:
            res = gnewsdecoder(url, interval=0.3)
            if isinstance(res, dict) and res.get("status") and res.get("decoded_url"):
                dec = str(res["decoded_url"]).strip()
                if dec.startswith("http") and not _CONSENT_HOST_RE.search(dec):
                    return dec
        except Exception:
            pass
    return url


def trusted_source(url_or_dom, src_lbl, domain_set):
    if url_or_dom:
        host = urlparse(url_or_dom if "://" in url_or_dom else f"https://{url_or_dom}").netloc.lower().removeprefix("www.")
        if any(host == d or host.endswith(f".{d}") for d in domain_set):
            return True
    low_s = (src_lbl or "").strip().lower()
    if not low_s:
        return False
    for d in domain_set:
        root = d.split(".")[0]
        if len(root) >= 4 and re.search(rf"\b{re.escape(root)}\b", low_s):
            return True
        if root in ("bbc", "svt", "rsi", "srf", "uol", "sky", "as", "si", "ran") and re.search(rf"\b{re.escape(root)}\b", low_s):
            return True
    return False


def clean_html(txt):
    if not txt:
        return ""
    s = BeautifulSoup(str(txt), "html.parser").get_text(" ", strip=True) if ("<" in str(txt) and ">" in str(txt)) else str(txt)
    return re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s+", " ", html_lib.unescape(s)).strip())


def ascii_fold(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch)).lower()


def title_tokens(txt):
    return {w for w in re.findall(r"[a-z0-9]{3,}", ascii_fold(txt)) if w not in _STOPWORDS}


def jaccard(a, b):
    return (len(a & b) / float(len(a | b))) if (a and b) else 0.0


def strip_photo_boilerplate(text):
    t = html_lib.unescape(str(text or "")).strip()
    if not t:
        return ""
    t = _PHOTO_DATELINE_RE.sub("", t).strip()
    t = _NOISE_CREDIT_RE.sub("", t).strip()
    t = re.sub(r"^[A-Z][A-Z\s.,'-]{2,40}[-—–]\s*(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z.]*\s+\d{1,2}(?:,\s*\d{4})?\s*:\s*", "", t).strip()
    if "NOTE TO USER:" in t.upper() or "CONSENTING TO THE TERMS" in t.upper():
        return ""
    return re.sub(r"\s+", " ", t).strip()


def smart_truncate(text, max_len=340):
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= max_len:
        return t
    cut = t[:max_len]
    last_sent = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if last_sent >= 110:
        return cut[:last_sent + 1].strip()
    return cut.rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."


def strip_outlet_suffix(title, is_gn=False):
    t = re.sub(r"\s+", " ", html_lib.unescape(title or "")).strip()
    t = _NOISE_CREDIT_RE.sub("", t).strip()
    t = re.sub(r"\s*[-–—]\s*(?:X|Twitter)\s*$", "", t, flags=re.I).strip()
    for sep in (" - ", " | ", " – ", " — "):
        if sep in t:
            head, tail = t.rsplit(sep, 1)
            tail_c = tail.strip().rstrip("-–—|•")
            if len(head.strip()) >= 16 and 2 <= len(tail_c) <= 45 and (OUTLET_TAIL_RE.search(tail_c) or (is_gn and len(tail_c.split()) <= 5)):
                return head.strip(), tail_c
    return t, ""


def detect_lang(text, url="", source=""):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return "other"
    if re.search(r"[\u3040-\u30ff\u4e00-\u9faf\uac00-\ud7af\u0e00-\u0e7f\u0400-\u04ff\u0600-\u06ff]", txt):
        return "other"
    host = urlparse(url).netloc.lower() if url and "://" in url else ""
    if "news.google.com" not in host:
        if any(host.endswith(ext) for ext in (".it", ".sm")) or any(d in host for d in (
            "huddle.org", "dunkest.com", "pianetabasket.com", "sportando.basketball", "backdoorpodcast.com",
            "playitusa.com", "nbapassion.com", "tuttomercatoweb.com", "alfredopedulla.com",
            "calciomercato.com", "corrieredellosport.it", "tuttosport.com", "sportmediaset.mediaset.it",
            "tuttobiciweb.it", "spaziociclismo.it", "oasport.it", "volleynews.it", "onrugby.it", "neveitalia.it",
            "calcioefinanza.it", "digital-news.it",
        )):
            return "it"
        if any(d in host for d in (
            "sportspro.com", "sportbusiness.com", "sportcal.com", "broadbandtvnews.com", "advanced-television.com",
            "sportico.com", "telecompaper.com", "sportsvideo.org", "isportconnect.com", "sportindustry.co.uk",
            "nytimes.com", "theringer.com", "bbc.co.uk", "bbc.com", "theguardian.com", "reuters.com", "espn.com",
            "cbssports.com", "nbcsports.com", "sportsnet.ca", "skysports.com", "sports.yahoo.com",
            "nfl.com", "nba.com", "nhl.com", "mlb.com", "dailyfaceoff.com", "fangraphs.com",
            "baseballprospectus.com", "pitcherlist.com", "cyclingnews.com", "broadcastprome.com",
            "sportsmintmedia.com", "dazngroup.com", "cordcuttersnews.com", "techcentral.co.za", "mybroadband.co.za",
            "rotowire.com", "fantasypros.com", "rotoballer.com", "fftoday.com", "si.com",
        )):
            return "en"
        if host.endswith(".fr") or any(d in host for d in ("lequipe.fr", "mediasportif.fr", "sportbuzzbusiness.fr", "basketusa.com", "trashtalk.co")):
            return "fr"
        if host.endswith(".de") or any(d in host for d in ("dwdl.de", "digitalfernsehen.de", "quotenmeter.de", "ran.de", "sport1.de", "spox.com", "kicker.de")):
            return "de"
        if host.endswith(".es") or any(d in host for d in ("mundoplus.tv", "2playbook.com", "palco23.com", "marca.com", "uecdn.es", "as.com", "mundodeportivo.com", "gigantes.com")):
            return "es"
        if host.endswith(".br") or host.endswith(".pt") or "maquinadoesporte" in host or "mktesportivo" in host:
            return "pt"
        if host.endswith(".pl") or "satkurier.pl" in host:
            return "pl"
        if host.endswith(".nl") or "totaaltv.nl" in host:
            return "nl"
    low = f" {ascii_fold(txt)} "
    scores = {
        "it": sum(1 for w in (" il ", " lo ", " gli ", " della ", " dello ", " dei ", " delle ", " alla ", " nel ", " sul ", " che ", " non ", " piu ", " diritti ", " chiaro ", " esclusiva ", " rinnova ", " acquisisce ", " accordo ", " ufficiale ", " trattativa ", " mercato ", " azzurr", " diretta ", " squadra ", " sfida ", " contro ", " giornata ", " partita ", " ecco ", " oggi ") if w in low),
        "en": sum(1 for w in (" the ", " and ", " with ", " from ", " over ", " rights ", " deal ", " broadcast ", " acquires ", " extends ", " renews ", " matches ", " stream ", " streaming ", " free-to-air ", " injury ", " trade ", " week ", " rankings ", " season ", " reports ", " reportedly ", " agrees ", " signs ", " strikes ", " to ", " in ", " of ", " vs ", " game ", " player ", " team ", " coach ", " starts ", " expected ", " questionable ", " doubtful ", " waiver ", " practice ", " saves ", " points ", " win ", " loss ") if w in low),
        "fr": sum(1 for w in (" droits ", " diffusion ", " chaine ", " clair ", " gratuit ", " gratuitement ", " des ", " les ", " dans ", " pour ", " avec ", " sur ", " s'offre ", " offre ", " evenement ", " suivre ", " diffuseur ", " championnat ", " mais ", " est ", " une ", " face ", " match ") if w in low),
        "es": sum(1 for w in (" derechos ", " adquiere ", " compra ", " cadena ", " los ", " las ", " para ", " abierto ", " hoy ", " donde ", " ver ", " partido ", " jornada ", " gratis ", " atraves ", " horario ", " por ", " con ", " del ", " una ") if w in low),
        "pt": sum(1 for w in (" direitos ", " transmissao ", " aberto ", " nao ", " pela ", " pelo ", " com ", " hoje ", " assistir ", " ao vivo ", " libera ", " grade ", " completa ", " jogos ", " onde ", " gratis ") if w in low),
        "de": sum(1 for w in (" ubertragungsrechte ", " fernsehrechte ", " sichert ", " fur ", " kostenlos ", " spiel ", " heute ", " quoten ", " und ", " mit ", " der ", " die ", " das ", " im ", " tv ", " free-tv ", " nach ", " gegen ", " saison ", " verletzt ") if w in low),
        "pl": sum(1 for w in (" prawa ", " transmisje ", " transmisja ", " kanal ", " kanaly ", " ogladac ", " gdzie ", " oraz ", " dla ", " przez ", " sezon ") if w in low),
        "nl": sum(1 for w in (" rechten ", " uitzendrechten ", " kijken ", " gratis ", " vandaag ", " bij ", " van ", " het ", " voor ", " en ", " met ", " zijn ") if w in low),
    }
    best_lang, best_score = max(scores.items(), key=lambda kv: kv[1])
    if best_score >= 2 or (best_lang in ("it", "en") and best_score >= 1 and scores["fr"] == 0 and scores["es"] == 0 and scores["pt"] == 0 and scores["de"] == 0):
        return best_lang
    src_low = (source or "").lower()
    if any(k in src_low for k in ("calcio e finanza", "digital-news", "sport in media", "sportinmedia", "sport in tv", "sporteconomy", "oa sport", "di marzio", "schira", "moretto", "pedull", "tuttomercatoweb", "calciomercato", "corriere dello sport", "sportmediaset", "tuttosport", "milano finanza", "gazzetta", "huddle", "dunkest", "play.it", "nbapassion", "sky sport it", "coni", "neveitalia", "tuttobiciweb", "backdoorpodcast")):
        return "it"
    if any(k in src_low for k in ("rotowire", "rotoballer", "fantasypros", "fftoday", "cbs ", "espn", "yahoo", "athletic", "ringer", "bbc", "guardian", "sky sports uk", "sportsnet", "fangraphs", "baseball prospectus", "daily faceoff", "profootballtalk", "cyclingnews", "pitcher list", "sports illustrated", "rotoworld", "nbc sports", "broadband tv news", "advanced television", "sportspro", "sportbusiness", "sportcal", "broadcastpro", "sportico", "mlb", "nhl", "nfl", "nba")):
        return "en"
    if any(k in src_low for k in ("trashtalk", "basketusa", "equipe", "mediasportif", "sportbuzzbusiness")):
        return "fr"
    if any(k in src_low for k in ("marca", "diario as", "mundo deportivo", "gigantes")):
        return "es"
    if any(k in src_low for k in ("ran.de", "sport1", "spox", "kicker", "dwdl")):
        return "de"
    return "en" if scores["en"] >= 1 else "other"


def looks_italian(text, url="", source=""):
    return detect_lang(text, url=url, source=source) == "it"


def should_translate(text, url="", source=""):
    return detect_lang(text, url=url, source=source) != "it"


def lang_label(lang):
    return "IT" if lang == "it" else "Tradotta IT"


def load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                out = {}
                for k, v in d.items():
                    if not (isinstance(k, str) and isinstance(v, str)):
                        continue
                    ks, vs = k.strip(), html_lib.unescape(v.strip())
                    if len(ks) < 12 or vs.lower() in BAD_TRANSL_CACHE_VALUES:
                        continue
                    if ks.lower() == vs.lower() and not looks_italian(ks):
                        continue
                    if re.search(r"__TOK_|ZXQ\d+", vs) or _BAD_CACHE_SUBSTR_RE.search(vs):
                        continue
                    out[ks] = vs
                return out
        except Exception:
            pass
    return {}


def save_transl_cache(cache):
    try:
        if len(cache) > 6500:
            cache = dict(list(cache.items())[-5000:])
        write_json_atomic(CACHE_TRANSL_FILE, cache)
    except Exception:
        pass


def translate_text(text, cache, *, url="", source="", force=False):
    txt = re.sub(r"\s+", " ", html_lib.unescape(text or "")).strip()
    if not txt:
        return txt
    lang = detect_lang(txt, url=url, source=source)
    if not force and lang == "it":
        return txt
    if txt in cache:
        return _fix_italian_articles(cache[txt])

    pre = txt[:950]
    used = []
    idx = 0

    def _add_tok(val):
        nonlocal idx
        tok = f"ZXQ{idx:02d}"
        idx += 1
        used.append((tok, val))
        return tok

    # 1) Protegge "Nome Cognome:" iniziale
    m_name = _PROTECT_LEADING_NAME_RE.match(pre)
    if m_name and m_name.group(1).strip().lower() not in _NON_NAME_HEADS:
        tok = _add_tok(m_name.group(1).strip())
        pre = f"{tok}:{pre[m_name.end():]}"

    # 2) Riscritture idiomatiche TOKENIZZATE (Google Translate NON può più ri-tradurre l'italiano!)
    if lang == "en":
        if re.search(r"\b(?:nhl|hockey|goal|shot|puck|panthers|oilers|bruins|rangers|maple\s+leafs|sabres)\b", pre, re.I):
            if re.search(r"\bfour\s+hits\b", pre, re.I):
                pre = re.sub(r"\bfour\s+hits\b", _add_tok("quattro cariche (hits)"), pre, flags=re.I)
        for pat, repl in _PRE_REWRITES_EN:
            if re.search(pat, pre, re.I):
                pre = re.sub(pat, lambda _, r=repl: _add_tok(r), pre, flags=re.I)
    elif lang == "fr":
        for pat, repl in _PRE_REWRITES_FR:
            if re.search(pat, pre, re.I):
                pre = re.sub(pat, lambda _, r=repl: _add_tok(r), pre, flags=re.I)

    # 3) Protegge brand, squadre USA e sigle tecniche
    for pat, repl in _PROTECT_TERMS:
        if repl is None:
            pre = re.sub(pat, lambda m: _add_tok(m.group(0)), pre, flags=re.I)
        else:
            if re.search(pat, pre, re.I):
                pre = re.sub(pat, lambda _, r=repl: _add_tok(r), pre, flags=re.I)

    sl = lang if lang in ("en", "fr", "es", "de", "pt", "nl", "pl") else "auto"
    endpoint = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={sl}&tl=it&dt=t&q={quote_plus(pre)}"
    for attempt in range(2):
        raw = http_text(endpoint, timeout=7, impersonate=False)
        if not raw:
            time.sleep(0.35 * (attempt + 1))
            continue
        try:
            arr = json.loads(raw)
            tr = html_lib.unescape(re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip())
            for tok, repl in used:
                tr = re.sub(rf"\b{re.escape(tok)}\b", repl, tr, flags=re.I)
            tr = _fix_italian_articles(tr)
            if tr and tr.lower() not in BAD_TRANSL_CACHE_VALUES and not re.search(r"ZXQ\d+", tr):
                if tr.strip().lower() != txt.strip().lower():
                    cache[txt] = tr
                return tr
        except Exception:
            pass
    return txt


def parse_pubdate(s):
    if not s:
        return None
    s = html_lib.unescape(str(s)).strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        return (dt.replace(tzinfo=TZ_UTC) if dt.tzinfo is None else dt).astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 12), int(m.group(5) or 0), tzinfo=TZ_ROMA)
        except Exception:
            pass
    return None


def sanitize_xml(xml_text):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", xml_text or "")
    s = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)", "&amp;", s)
    return s.strip()


def extract_rss_items(xml_text):
    items = []
    if not xml_text or "<" not in xml_text:
        return items
    root = None
    for candidate in (xml_text.strip(), sanitize_xml(xml_text)):
        try:
            root = ET.fromstring(candidate.encode("utf-8", errors="ignore"))
            break
        except Exception:
            root = None
    if root is None:
        return items
    loc = lambda el: el.tag.split("}", 1)[-1].lower() if isinstance(el.tag, str) else ""
    tag_item = "entry" if loc(root) == "feed" else "item"
    for it in root.iter():
        if loc(it) != tag_item:
            continue
        title = desc = link = pub = source = source_url = ""
        for ch in it:
            t = loc(ch)
            if t == "title" and ch.text:
                title = clean_html(ch.text)
            elif t in ("description", "encoded", "summary", "content") and ch.text:
                cand = clean_html(ch.text)
                if len(cand) > len(desc):
                    desc = cand
            elif t == "link" and (ch.attrib.get("href") or ch.text) and (not link or ch.attrib.get("rel", "alternate") == "alternate"):
                link = (ch.attrib.get("href") or ch.text or "").strip()
            elif t in ("pubdate", "date", "published", "updated") and ch.text and not pub:
                pub = ch.text.strip()
            elif t == "source" and ch.text:
                cand_src = clean_html(ch.text)
                if not cand_src.startswith("http"):
                    source = cand_src
                source_url = (ch.attrib.get("url") or "").strip()
        if title and link:
            items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": source, "source_url": source_url})
    return items


def _extract_jsonld_desc(soup):
    for sc in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw = sc.string or sc.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            cand = node.get("description") or node.get("articleBody") or ""
            if isinstance(cand, str) and len(cand.strip()) >= 55:
                val = strip_photo_boilerplate(clean_html(cand))
                if len(val) >= 50 and not re.search(r"cookie|privacy|javascript|accedi|abbonati|subscribe", val, re.I):
                    return smart_truncate(val, 350)
    return ""


def _fetch_article_preview(url, preview_cache=None, timeout=9):
    if not url or not url.startswith("http"):
        return "", url
    if preview_cache is not None:
        hit = preview_cache.get(url)
        if hit and hit.get("d") and hit.get("u") and "news.google.com" not in hit["u"]:
            return hit["d"], hit["u"]
    real_url = decode_gn_url(url, preview_cache=preview_cache)
    if not real_url or _CONSENT_HOST_RE.search(real_url):
        return "", url
    html = http_text(real_url, timeout=timeout, impersonate=True)
    if not html:
        if preview_cache is not None:
            with _PREVIEW_LOCK:
                preview_cache[url] = {"u": real_url, "d": "", "ts": int(time.time())}
        return "", real_url
    found_desc = ""
    try:
        sp = BeautifulSoup(html[:180000], "html.parser")
        for attrs in ({"property": "og:description"}, {"name": "twitter:description"}, {"name": "description"}):
            meta = sp.find("meta", attrs=attrs)
            if meta and meta.get("content"):
                val = strip_photo_boilerplate(clean_html(meta.get("content")))
                if len(val) >= 50 and not re.search(r"cookie|privacy|javascript|accedi|abbonati|log\s*in|subscribe", val, re.I):
                    found_desc = smart_truncate(val, 350)
                    break
        if not found_desc:
            found_desc = _extract_jsonld_desc(sp)
        if not found_desc:
            for p in sp.find_all("p"):
                txt = strip_photo_boilerplate(clean_html(p.get_text(" ", strip=True)))
                if len(txt) >= 70 and not re.search(r"cookie|privacy|all rights reserved|riproduzione riservata|©|newsletter|abbonati|subscribe", txt, re.I):
                    found_desc = smart_truncate(txt, 350)
                    break
    except Exception:
        pass
    if preview_cache is not None:
        with _PREVIEW_LOCK:
            preview_cache[url] = {"u": real_url, "d": found_desc, "ts": int(time.time())}
    return found_desc, real_url


def clean_desc(desc, title, src_lbl, max_len=350):
    d = strip_photo_boilerplate(desc)
    d = re.sub(r"\s*\[(?:\.\.\.|…)\]\s*$", "", d).strip()
    if not d:
        return ""
    if src_lbl:
        d = re.sub(rf"\s*[-–—|•]?\s*{re.escape(src_lbl.strip())}\s*[-–—|•]?\s*$", "", d, flags=re.I).strip()
    for sep in (" - ", " | ", " • "):
        if sep in d:
            h, t = d.rsplit(sep, 1)
            if OUTLET_TAIL_RE.search(t) or (src_lbl and ascii_fold(t.strip()) == ascii_fold(src_lbl.strip())):
                d = h.strip()
    m_tail = re.search(rf"\s+(?:{OUTLET_TAIL_RE.pattern})\s*[-–—|•.]*\s*$", d, flags=re.I)
    if m_tail:
        d = d[:m_tail.start()].strip()

    d_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(d))
    s_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(src_lbl))
    t_fold = re.sub(r"[^a-z0-9]", "", ascii_fold(title))
    if not d_fold or (s_fold and d_fold == s_fold):
        return ""
    if t_fold and (
        d_fold == t_fold
        or (len(d_fold) <= len(t_fold) + 28 and (t_fold[:24] in d_fold or d_fold[:24] in t_fold))
    ):
        return ""
    if len(d) <= len(title) + 40 and jaccard(title_tokens(d), title_tokens(title)) >= 0.65:
        return ""
    if len(d.split()) <= 5 or OUTLET_TAIL_RE.fullmatch(d.strip(" .|-–—")):
        return ""
    if len(d) > len(title) + 25 and ascii_fold(d[:len(title)]) == ascii_fold(title):
        d = d[len(title):].lstrip(" -–—:.,|")
    if len(d.split()) <= 5:
        return ""
    return smart_truncate(d, max_len)


def enrich_missing_summaries(results, max_fetch=40, transl_cache=None):
    missing = [it for it in results if len((it.get("riassunto") or "").strip()) < 45 and it.get("url")][:max_fetch]
    if not missing:
        return
    preview_cache = load_preview_cache()
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    futs = {ex.submit(_fetch_article_preview, it["url"], preview_cache, 9): it for it in missing}
    done, _ = concurrent.futures.wait(futs, timeout=65)
    for fut in done:
        it = futs[fut]
        try:
            raw_desc, real_url = fut.result()
            if real_url and real_url.startswith("http") and not _CONSENT_HOST_RE.search(real_url):
                it["url"] = real_url
            desc = clean_desc(raw_desc or "", it.get("titolo", ""), it.get("fonte", ""), max_len=350)
            if desc:
                if transl_cache is not None and should_translate(desc, url=it.get("url", ""), source=it.get("fonte", "")):
                    desc = translate_text(desc, transl_cache, url=it.get("url", ""), source=it.get("fonte", ""))
                it["riassunto"] = desc
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)
    save_preview_cache(preview_cache)


def dedup_translated(items, *, sim_thr=0.45, window_days=7, sig_fn=None):
    picked, seen_u, seen_t, seen_toks, seen_sigs = [], set(), set(), [], set()
    for item in items:
        u = item.get("url") or ""
        t_it = item.get("titolo") or ""
        t_norm = re.sub(r"[^a-z0-9]", "", ascii_fold(t_it))[:56]
        toks = title_tokens(t_it)
        if u in seen_u or (t_norm and t_norm in seen_t):
            continue
        if sig_fn is not None:
            sig = sig_fn(item)
            if sig and sig in seen_sigs:
                continue
        else:
            sig = None
        if len(toks) >= 2 and any(
            jaccard(toks, ot) >= sim_thr and abs(ots - item["ts"]) <= window_days * 86400
            for ot, ots in seen_toks
        ):
            continue
        seen_u.add(u)
        if t_norm:
            seen_t.add(t_norm)
        if sig:
            seen_sigs.add(sig)
        seen_toks.append((toks, item["ts"]))
        picked.append(item)
    return picked


def run_gn_news_section(
    *,
    label,
    output_file,
    queries,
    sport_re,
    kw_re=FREE_PROG_KW_RE,
    block_re=NOT_FREE_TV_RE,
    days=18,
    max_items=50,
    enrich_max=35,
    default_ita=False,
    extra_rss=None,
    sim_thr=0.45,
):
    now = now_roma()
    transl_cache = load_transl_cache()
    print(f"{label} -> aggiorno {output_file}...")

    all_calls = [(cat, u, ch_hint, True) for cat, u, ch_hint in queries]
    if extra_rss:
        all_calls += [(cat, u, ch_hint, False) for cat, u, ch_hint in extra_rss]

    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, not is_gn): (cat, ch_hint, is_gn) for cat, u, ch_hint, is_gn in all_calls}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        cat, ch_hint, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_cat"] = cat
                it["_ch_hint"] = ch_hint
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=days), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", True))
        src_lbl = html_lib.unescape(it.get("source", "") or tail or it["_cat"]).strip().rstrip("-–—|• ")
        if src_lbl.startswith("http"):
            src_lbl = it["_cat"]
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if block_re and block_re.search(f"{full} {url} {src_lbl}"):
            continue
        if kw_re and not kw_re.search(full):
            continue
        if sport_re and not sport_re.search(full):
            continue
        lang = detect_lang(title, url=url, source=src_lbl)
        score = (0 if it.get("_is_gn") else 55) + (20 if BIG_COMP_RE.search(full) else 0) + (20 if len(desc_c) >= 50 else 0) + (10 if lang == "it" else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": it["_cat"],
            "canali": [it["_ch_hint"]],
            "italia": default_ita or is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": lang_label(lang),
            "_score": score,
            "_is_it_orig": (lang == "it"),
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    seen_raw_u, pre = set(), []
    for c in candidates:
        if c["url"] in seen_raw_u:
            continue
        seen_raw_u.add(c["url"])
        pre.append(c)
        if len(pre) >= max_items * 2:
            break

    translated = []
    for item in pre:
        if not item.get("_is_it_orig"):
            tr_t = translate_text(item["titolo"], transl_cache, url=item["url"], source=item["fonte"])
            if tr_t != item["titolo"]:
                item["titolo_orig"] = item["titolo"]
            item["titolo"] = tr_t
        if item["riassunto"] and should_translate(item["riassunto"], url=item["url"], source=item["fonte"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache, url=item["url"], source=item["fonte"])
        translated.append(item)

    deduped = dedup_translated(translated, sim_thr=sim_thr, window_days=5)
    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in deduped[:max_items]]

    enrich_missing_summaries(results, max_fetch=enrich_max, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(output_file, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"{label} -> salvate {len(results)} news in {output_file}")
