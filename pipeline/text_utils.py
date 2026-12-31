# pipeline/text_utils.py
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from typing import Any

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:
    _rf_fuzz = None


def _exp_map(groups: dict[str, list[str]]) -> dict[str, str]:
    return {k.lower(): v for v, ks in groups.items() for k in ks}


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

SPONSOR_STRIP_RE = re.compile(
    r"\b(?:umana\s+reyer|reyer|bertram|derthona\s+basket|dolomiti\s+energia|ea7\s+emporio\s+armani|emporio\s+armani|"
    r"virtus\s+(?:olidata|segafredo|costa)|germani|pallacanestro\s+reggiana|unahotels|banco\s+di\s+sardegna|openjobmetis|"
    r"estra|vanoli(?:\s+basket)?|nutribullet|givova|acqua\s+s\.?\s*bernardo|ma\s+acqua\s+s\.?\s*bernardo|apu\s+old\s+wild\s+west|maxima|"
    r"cucine\s+lube|itas|sir\s+susa(?:\s+vim|\s+scai)?|valsa\s+group|gas\s+sales(?:\s+bluenergy)?|sonepar|yuasa\s+battery|"
    r"rana|mint|gioiella\s+prisma|powervolley|"
    r"numia\s+vero\s+volley|vero\s+volley|allianz|prosecco\s+doc(?:\s+a\.?\s*carraro)?\s+imoco|imoco|"
    r"savino\s+del\s+bene|igor\s+gorgonzola|reale\s+mutua\s+fenera|eurotek|laica\s+cioccolato|honda\s+olivero|"
    r"megabox|choruslife|omag(?:-?mt)?|cbf\s+balducci(?:\s+hr)?|il\s+bisonte|wash4green|bartoccini(?:-?mc\s+restauri)?|"
    r"femi[\s-]*cz|ldlc|beko|tarfin|aktor|kosner|"
    r"meridianbet|mozzart\s+bet|fuzul|fibabanka|hdi\s+sigorta|dynavit|aluron\s+cmc|bogdanka\s+luk|asseco|wks)\b",
    re.I,
)

_NOISE_PREFIX_RE = re.compile(
    r"^(?:en\s+cours\s*|[\u2600-\u27bf\U0001f300-\U0001faff·•⭐✨⚽🏀🏈🏉🏒🎾🏁🏐]+\s*)+",
    re.I,
)

_LEADING_COMP_PREFIX_RE = re.compile(
    r"^(?:[\(\[]?\s*(?:femminile\s+serie\s*a1|serie\s*a1(?:\s+femminile)?(?:\s+(?:tigot[àa]|fineco))?|"
    r"serie\s*a\s*(?:sisalclub|unipol|basket|volley)?|superlega(?:\s+credem\s+banca)?|"
    r"basket(?:\s+serie\s*a)?|pallavolo(?:\s+serie\s*a1)?|volley(?:\s+femminile)?|"
    r"lba|lega\s+basket(?:\s+serie\s*a)?|eurolega|eurocup|bcl|six\s+kings\s+slam)\b"
    r"(?:\s*[\)\]]\s*[:\-–—·]?\s*|\s*[:\-–—·]\s*|\s+))+",
    re.I,
)

_TEAM_COMP_PREFIX_RE = re.compile(
    r"^(?:[\(\[]?\s*(?:femminile\s+serie\s*a1|serie\s*a1(?:\s+femminile)?(?:\s+(?:tigot[àa]|fineco))?|"
    r"serie\s*a\s*(?:sisalclub|unipol|basket|volley)?|superlega(?:\s+credem\s+banca)?|"
    r"del\s+monte|coppa\s+italia(?:\s+(?:volley|superlega|a1|frecciarossa))?|"
    r"basket(?:\s+serie\s*a)?|basketball|basketbols?|korvpall|pallavolo(?:\s+serie\s*a1)?|volley(?:\s+femminile)?|volleyball|"
    r"pallanuoto|water\s*polo|handball|pallamano|foot|futebol|f[úu]tbol|soccer|calcio|"
    r"liga\s+portugal|liga\s+endesa(?:\s+acb)?|liga\s+regular|\bacb\b|national\s+league|"
    r"premier\s+league|efl\s+championship|scottish\s+premiership|jupiler\s+pro\s+league|"
    r"eredivisie|la\s*liga|ligue\s*1|bundesliga|nba|nfl|nhl|"
    r"lba|lega\s+basket(?:\s+serie\s*a)?|eurolega|eurocup|bcl|six\s+kings\s+slam|"
    r"1/4\s+de\s+final|octavos\s+de\s+final|semifinales)\b"
    r"(?:\s*[\)\]]\s*[:\-–—·,]?\s*|\s*[:\-–—·,]\s*|\s+))+",
    re.I,
)

_PROTECTED_COMPOUNDS: list[tuple[str, str]] = [
    (r"\bman(?:chester)?\.?\s*(?:utd|united)\b", "manutd"),
    (r"\bman(?:chester)?\.?\s*city\b", "mancity"),
    (r"\bsheffield\s+wed(?:nesday)?\b", "sheffieldwed"),
    (r"\bsheff(?:ield)?\.?\s*(?:utd|united)\b", "sheffieldutd"),
    (r"\bdundee\s+(?:utd|united)\b", "dundeeutd"),
    (r"\bbristol\s+rovers\b", "bristolrovers"),
    (r"\bbristol\s+city\b", "bristolcity"),
    (r"\bcardiff\s+city\b", "cardiffcity"),
    (r"\bcardiff\s+rugby\b", "cardiffrugby"),
    (r"\badelaide\s+(?:utd|united)\b", "adelaideutd"),
    (r"\bmelbourne\s+city\b", "melbournecity"),
    (r"\bmelbourne\s+victory\b", "melbournevictory"),
    (r"\bnew\s+york\s+city\b", "nycity"),
    (r"\bnew\s+york\s+red\s+bulls\b", "nyredbulls"),
    (r"\bwest\s+ham\s+(?:utd|united)\b", "westham"),
    (r"\bnewcastle\s+(?:utd|united)\b", "newcastle"),
    (r"\bleeds\s+(?:utd|united)\b", "leeds"),
    (r"\bbirmingham\s+city\b", "birmingham"),
    (r"\bcoventry\s+city\b", "coventry"),
    (r"\bhull\s+city\b", "hull"),
    (r"\bnorwich\s+city\b", "norwich"),
    (r"\bswansea\s+city\b", "swansea"),
    (r"\bleicester\s+city\b", "leicester"),
    (r"\bstoke\s+city\b", "stoke"),
    (r"\bbolton\s+wanderers\b", "bolton"),
    (r"\bbc\s+(?:roma|spqr)\b", "bcroma"),
    (r"\blou\s+rugby\b", "lourugby"),
]

_SPORT_TEAM_OVERRIDES: dict[str, dict[str, str]] = {
    "Calcio": {
        "cardiff": "cardiffcity", "spurs": "tottenham", "wolves": "wolverhampton",
        "milan": "milan", "inter": "inter", "lione": "lione", "lyon": "lione",
        "dundee": "dundee",
    },
    "Rugby": {"cardiff": "cardiffrugby", "lyon": "lourugby", "lione": "lourugby"},
    "NBA": {"kings": "sacramentokings", "spurs": "sanantoniospurs", "wolves": "minnesotatimberwolves"},
    "Hockey su ghiaccio": {
        "glasgow": "glasgowclan", "belfast": "belfastgiants", "dundee": "dundeestars",
        "kings": "losangeleskings", "panthers": "floridapanthers", "jets": "winnipegjets",
        "rangers": "newyorkrangers", "blues": "stlouisblues", "wild": "minnesotawild",
        "flames": "calgaryflames", "devils": "newjerseydevils", "bruins": "bostonbruins",
        "islanders": "newyorkislanders", "canadiens": "montrealcanadiens", "mapleleafs": "torontomapleleafs",
        "sabres": "buffalosabres", "redwings": "detroitredwings", "predators": "nashvillepredators",
        "penguins": "pittsburghpenguins", "hurricanes": "carolinahurricanes", "capitals": "washingtoncapitals",
        "bluejackets": "columbusbluejackets", "sharks": "sanjosesharks", "goldenknights": "vegasgoldenknights",
        "canucks": "vancouvercanucks", "ducks": "anaheimducks", "stars": "dallasstars",
        "blackhawks": "chicagoblackhawks", "flyers": "philadelphiaflyers", "lightning": "tampabaylightning",
        "oilers": "edmontonoilers", "avalanche": "coloradoavalanche", "senators": "ottawasenators",
        "kraken": "seattlekraken", "mammoth": "utahmammoth",
    },
    "Football Americano": {
        "giants": "newyorkgiants", "jets": "newyorkjets", "panthers": "carolinapanthers",
        "cardinals": "arizonacardinals", "bears": "chicagobears", "bulls": "chicagobears",
        "browns": "clevelandbrowns", "ravens": "baltimoreravens", "falcons": "atlantafalcons",
        "buccaneers": "tampabaybuccaneers", "saints": "neworleanssaints", "dolphins": "miamidolphins",
        "chargers": "losangeleschargers", "patriots": "newenglandpatriots", "steelers": "pittsburghsteelers",
        "raiders": "lasvegasraiders", "titans": "tennesseetitans", "chiefs": "kansascitychiefs",
        "49ers": "sanfrancisco49ers", "cowboys": "dallascowboys", "jaguars": "jacksonvillejaguars",
        "lions": "detroitlions", "vikings": "minnesotavikings", "commanders": "washingtoncommanders",
        "eagles": "philadelphiaeagles", "texans": "houstontexans", "bills": "buffalobills",
        "broncos": "denverbroncos", "bengals": "cincinnatibengals", "colts": "indianapoliscolts",
        "packers": "greenbaypackers", "seahawks": "seattleseahawks", "rams": "losangelesrams",
    },
    "Basket": {
        "milano": "olimpiamilano", "bologna": "virtusbologna", "barcellona": "barcellona",
        "barca": "barcellona", "realmadrid": "realmadrid", "tenerife": "tenerife",
        "bilbao": "surnebilbaobasket", "bilbaobasket": "surnebilbaobasket",
        "bosnasarajevo": "kkbosna", "bosnaroyal": "kkbosna", "bosna": "kkbosna",
        "romabasketball": "bcroma", "romabasket": "bcroma",
        "galatasarai": "galatasaray",
    },
}

_SQUADRE_RAW: dict[str, list[str]] = {
    "Germania": ["germany", "deutschland", "allemagne", "alemanha", "alemania", "německo", "niemcy", "nemačka", "nemacka", "njemačka", "németország", "tyskland"],
    "Spagna": ["spain", "spanien", "espagne", "espanha", "espana", "españa", "španělsko", "hiszpania", "spania", "španija", "spanyolország", "španjolska"],
    "Francia": ["france", "frankreich", "franca", "frança", "francie", "francja", "franta", "franța", "francija", "franciaország", "francuska"],
    "Inghilterra": ["england", "angleterre", "inglaterra", "anglia", "engleska", "eng"],
    "Gran Bretagna": ["great britain", "gbr", "uk", "united kingdom"],
    "Italia": ["italy", "italien", "italie", "itália", "itálie", "włochy", "olaszország", "italija"],
    "Olanda": ["netherlands", "niederlande", "pays-bas", "holanda", "holland", "nizozemsko", "holandia", "paesi bassi", "olanda", "holandija", "nizozemska", "hollandia"],
    "Belgio": ["belgium", "belgien", "belgique", "belgica", "bélgica", "belgia", "belgija"],
    "Svizzera": ["switzerland", "schweiz", "suisse", "suíça", "suiza", "švýcarsko", "elvetia", "švajcarska", "švicarska", "svájc", "szwajcaria"],
    "Portogallo": ["portugal", "portugalia", "portugalija", "portugália"],
    "Austria": ["austria", "österreich", "autriche", "rakousko", "austrija", "ausztria"],
    "Turchia": ["turkey", "türkiye", "turkiye", "türkei", "turquia", "turquía", "turecko", "turcja", "turcia", "turska", "törökország"],
    "Polonia": ["poland", "polen", "pologne", "polônia", "polónia", "polsko", "polska", "poljska", "lengyelország"],
    "Svezia": ["sweden", "schweden", "sverige", "suécia", "suecia", "švédsko", "szwecja", "suedia", "švedska", "svédország"],
    "Norvegia": ["norway", "norwegen", "norge", "noruega", "norsko", "norveška", "norveska", "norvégia"],
    "Danimarca": ["denmark", "dänemark", "danmark", "dinamarca", "dánsko", "dania", "danemarca", "danska", "dánia"],
    "Finlandia": ["finland", "finnland", "suomi", "finsko", "finlanda", "finska"],
    "Scozia": ["scotland", "schottland", "écosse", "escócia", "szkocja", "škotska", "sco"],
    "Galles": ["wales", "vels"],
    "Irlanda": ["ireland", "irland", "irlandia", "irska", "ire"],
    "Repubblica Ceca": ["rep. ceca", "czech republic", "czechia", "tschechien", "česko", "češka", "ceska", "cehia", "csehország"],
    "Ungheria": ["hungary", "ungarn", "magyarország", "hungria", "hungría", "maďarsko", "węgry", "ungaria", "mađarska", "madarska"],
    "Croazia": ["croatia", "kroatien", "croácia", "hrvatska", "chorvatsko", "chorwacja", "horvátország"],
    "Serbia": ["serbia", "serbien", "srbija", "sérvia", "srbsko", "szerbia"],
    "Grecia": ["greece", "griechenland", "grécia", "grčka", "grcka", "görögország"],
    "Slovacchia": ["slovakia", "slovensko", "eslováquia", "eslovaquia", "slovacia", "slovačka", "szlovákia"],
    "Romania": ["romenia", "roménia", "românia", "rumunia", "rumunija", "rumunjska", "románia", "rumänien", "rumunsko"],
    "Slovenia": ["eslovénia", "eslovenia", "slowenien", "słowenia", "szlovénia", "slovenija"],
    "Ucraina": ["ucrânia", "ucrania", "ukraine", "ukraina", "ukrajina", "ukrajna"],
    "Lettonia": ["latvia", "lotyšsko", "łotwa", "lettland", "lettonie", "letonia"],
    "Estonia": ["estonia", "estland", "estonie", "eesti", "estónia"],
    "Corea del Sud": ["south korea", "korea republic", "korea", "coree du sud"],
    "Giappone": ["japan", "japon", "japonia", "japão"],
    "Kazakistan": ["kazakhstan", "kasachstan", "kazahstan", "kazajistán", "cazaquistão"],
    "Stati Uniti": ["united states", "usa", "etats-unis", "états-unis", "sad"],
    "Canada": ["canada", "kanada"], "Brasile": ["brazil", "brasil", "brasilien", "brésil"],
    "Argentina": ["argentína", "argentina"], "Sudafrica": ["sa", "rsa", "south africa", "južna afrika"],
    "Australia": ["aus"], "Nuova Zelanda": ["nz", "nzl", "new zealand", "novi zeland"],
    "India": ["ind"], "Pakistan": ["pak"], "Sri Lanka": ["sl"], "Bangladesh": ["ban"],
    "West Indies": ["wi"], "Afghanistan": ["afg"],
    "Sydney Sixers": ["sydney.s", "sydney s", "sydneys"], "Sydney Thunder": ["sydney.t", "sydney t", "sydneyt"],
    "Brisbane Heat": ["brisbane.h", "brisbane h", "brisbaneh"], "Perth Scorchers": ["perth.s", "perth s", "perths"],
    "Melbourne Stars": ["melbourne.s", "melbourne s", "melbournes"], "Melbourne Renegades": ["melbourne.r", "melbourne r", "melbourner"],
    "Hobart Hurricanes": ["hobart.h", "hobart h", "hobarth"], "Adelaide Strikers": ["adelaide.s", "adelaide s", "adelaides"],
    "Al-Ahli": ["al ahli saudi", "al-ahli saudi", "al ahli", "al ahli jed", "al ahli jeddah"],
    "Al-Fateh": ["al fateh fc", "al fateh"],
    "Al Nassr": ["al nassr fc", "al-nassr"],
    "Al Hilal": ["al hilal fc", "al-hilal", "al hilal sfc"],
    "Al Ittihad": ["al ittihad fc", "al-ittihad", "al ittihad jeddah"],
    "Al Taawoun": ["al taawoun fc", "al-taawoun", "al taawon"],
    "Al Shabab": ["al shabab fc", "al-shabab"],
    "Neom SC": ["neom", "neom s.c."],
    "Galatasaray": ["galatasarai"],
    "Frölunda HC": ["frolunda", "frolunda indians", "frölunda goteborg", "frölunda göteborg"],
    "Ilves Tampere": ["ilves", "tampereen ilves"],
    "U.S. Collegiate Selects": ["us collegiate selects", "collegiate selects"],
    "Sheffield United": ["sheff utd", "sheffield utd"],
    "Dragons": ["dreigiau", "dragons rfc", "dragons rugby"],
    "Cardiff Rugby": ["caerdydd", "cardiff blues", "cardiff rugby"], "Cardiff City": ["cardiff city"],
    "Ospreys": ["gweilch", "ospreys rugby"], "Benetton Treviso": ["benetton rugby", "benetton"],
    "Zebre": ["zebre parma"], "Bordeaux-Bègles": ["ubb", "union bordeaux-bègles", "bordeaux begles"],
    "Clermont": ["clermont auvergne", "asm clermont auvergne"], "Stade Français": ["stade francais paris", "stade francais"],
    "Mississippi": ["ole miss", "ole miss rebels", "mississippi rebels"], "USC": ["southern cal", "usc trojans", "southern california"],
    "Blackburn Rovers": ["blackburn"], "Birmingham City": ["birmingham"], "Bolton Wanderers": ["bolton"], "Burnley": ["burnley fc"],
    "Club Brugge": ["brugge", "club bruges"], "Charleroi": ["royal charleroi sc", "sporting charleroi"],
    "Sint-Truiden": ["saint-trond", "st. truiden", "st.truiden", "sint-truidense"], "Union St.-Gilloise": ["union st. gilloise", "union saint-gilloise"],
    "Bayern Monaco": ["fc bayern munich", "bayern munich", "bayern münchen", "b. munique", "fc bayern basketball"],
    "Bayer Leverkusen": ["bayer 04 leverkusen", "b04"], "Lipsia": ["rb leipzig", "rb lipsk", "rbl"],
    "Stoccarda": ["vfb stuttgart", "estugarda", "štutgart"], "Borussia Dortmund": ["bvb", "borusija dortmund"],
    "Eintracht Francoforte": ["eintracht frankfurt", "sge"],
    "Inter": ["fc internazionale milano", "inter milan", "internazionale"], "Milan": ["ac milan"],
    "Roma": ["as roma"], "Napoli": ["ssc napoli", "naples", "napoli basket", "napoli basketball"],
    "Lazio": ["ss lazio"], "Juventus": ["fc juventus", "juventus torino"],
    "Barcellona": ["fc barcelona", "barcelona", "barca", "barça", "barselona", "bartselona", "mpartselona", "barca basket", "barça basket"],
    "Real Madrid": ["real madryt", "real madryt cf", "real madrid baloncesto", "real madritis", "real madrid basket"],
    "Atlético Madrid": ["atletico madrid", "at. madrid"], "Siviglia": ["sevilla fc", "sevilla", "sevilha"],
    "Athletic Bilbao": ["athletic club", "ath. bilbao", "athletic bilbao"], "Surne Bilbao Basket": ["bilbao basket", "surne bilbao"],
    "UCAM Murcia": ["ucam murcia cb", "murcia", "mourthia"], "Joventut Badalona": ["cb joventut badalona", "joventut", "badalona"],
    "Tenerife": ["tenerifi", "cb canarias", "lenovo tenerife", "la laguna tenerife"], "Betis Siviglia": ["real betis", "betis seville"],
    "PSG": ["paris saint-germain", "paris sg", "paris-sg", "psž"], "Marsiglia": ["olympique de marseille", "olympique marseille", "marseille", "marselha"],
    "Lione": ["olympique lyonnais", "lyon"],
    "Manchester Utd": ["manchester united", "man. united", "man. utd", "man utd"], "Manchester City": ["manchester city", "man. city", "man city"],
    "Tottenham": ["tottenham hotspur"], "Newcastle": ["newcastle united"], "Brighton": ["brighton & hove albion"],
    "Bournemouth": ["afc bournemouth"], "Wolverhampton": ["wolverhampton wanderers"], "Hearts": ["heart of midlothian"],
    "Sporting Lisbona": ["sporting cp", "sporting lisboa", "sporting clube de portugal", "sporting clube portugal"],
    "Benfica": ["sl benfica"], "Porto": ["fc porto"],
    "C.D. Nacional": ["cd nacional", "nacional madeira", "nacional da madeira", "nacional"], "Marítimo": ["maritimo", "cs maritimo", "c.s. maritimo"],
    "FC Famalicão": ["famalicao", "fc famalicao"],
    "Olimpia Milano": ["ea7 emporio armani milan", "armani milano", "armani olimpia milano", "ea7 milano", "olimpiya milano"],
    "Virtus Bologna": ["virtus olidata bologna", "virtus segafredo bologna", "virtus costa bologna", "virtus bolonya"],
    "BC Roma": ["bc spqr", "bc spqr roma", "roma basketball", "roma basket", "pallacanestro roma"],
    "KK Bosna": ["bosna sarajevo", "bosna royal", "kk bosna sarajevo", "bosna"],
    "Denizli": ["denizli basket", "yukatel merkezefendi", "merkezefendi"],
    "Fenerbahçe": ["fenerbahce beko", "fenerbahce tarfin", "fenerbahce", "fenerbachtse", "fenerbahçe"],
    "Anadolu Efes": ["anadolu efes istanbul", "efes"], "Panathinaikos": ["panathinaikos athens", "panathinaikos aktor", "panatinaikos"],
    "Olympiacos": ["olympiacos piraeus", "olympiacos sfp", "olimpijakos"], "Stella Rossa": ["crvena zvezda", "red star belgrade", "kk crvena zvezda"],
    "Partizan": ["partizan belgrade", "kk partizan"],
    "Conegliano": ["prosecco doc imoco conegliano", "imoco conegliano"], "Scandicci": ["savino del bene scandicci"],
    "Novara": ["igor gorgonzola novara"], "Chieri": ["reale mutua fenera chieri", "fenera chieri"],
    "Cuneo": ["honda olivero cuneo"], "Vallefoglia": ["megabox vallefoglia"],
    "Bergamo": ["choruslife bergamo", "volley bergamo"], "Busto Arsizio": ["eurotek uyba busto arsizio", "uyba busto arsizio", "uyba"],
    "Firenze": ["il bisonte firenze", "bisonte firenze"],
    "Civitanova": ["cucine lube civitanova", "lube civitanova", "lube", "lube chivitanova", "chivitanova"],
    "Perugia": ["sir susa vim perugia", "sir susa scai perugia", "sir sicoma monini perugia", "perudzha"],
    "Trento": ["itas trentino", "trentino", "trentino itas", "aquila trento"],
    "Piacenza": ["gas sales bluenergy piacenza", "gas sales piacenza"], "Modena": ["valsa group modena"],
    "Verona": ["rana verona", "tezenis verona", "scaligera verona"],
    "Monza": ["mint vero volley monza", "vero volley monza", "mint monza", "montsa"],
    "Milano Volley": ["allianz milano", "powervolley milano"], "Padova": ["sonepar padova", "pallavolo padova"],
    "Cisterna": ["cisterna volley", "chisterna"], "Grottazzolina": ["yuasa battery grottazzolina"],
    "Derthona": ["bertram derthona", "derthona basket", "tortona"], "Brescia": ["germani brescia", "pallacanestro brescia", "millenium brescia"],
    "Sassari": ["banco di sardegna sassari", "dinamo sassari"], "Varese": ["openjobmetis varese", "pallacanestro varese"],
    "Trieste": ["pallacanestro trieste"], "Treviso": ["nutribullet treviso", "treviso basket"],
    "Reggio Emilia": ["unahotels reggio emilia", "pallacanestro reggiana"], "Cremona": ["vanoli cremona", "vanoli basket"],
    "Pistoia": ["estra pistoia", "pistoia basket"], "Scafati": ["givova scafati", "scafati basket"],
    "Trapani": ["trapani shark"], "Cantù": ["acqua s.bernardo cantu", "pallacanestro cantu", "cantu"],
    "Udine": ["apu udine", "apu old wild west udine"],
    "Colorado Avalanche": ["avalanche", "kolorado avelansh"],
    "Utah Mammoth": ["mammoth", "yuta mamut"],
    "Los Angeles Kings": ["la kings"], "Los Angeles Lakers": ["la lakers", "lakers", "los angeles sparks lakers", "leikers", "los adzeles leikers"],
    "Los Angeles Clippers": ["la clippers", "clippers", "klipers", "los adzeles klipers"],
    "New York Knicks": ["ny knicks", "knicks", "niou giork niks", "niks"],
    "San Antonio Spurs": ["san adonio spers", "san antonio spers", "spers"],
    "Boston Celtics": ["celtics", "boston college celtics", "boston seltiks", "seltiks"],
    "Miami Heat": ["heat", "maiami chit"],
    "Golden State Warriors": ["gsw", "warriors", "golden steit ouoriors", "golden steit", "ouoriors", "gkolnten steit", "gouoriors"],
    "Oklahoma City Thunder": ["okc", "thunder", "thunders", "oklachoma siti thanter", "oklachoma", "thanter"],
    "Denver Nuggets": ["nuggets", "dever nagets", "denver nagkets", "ntenver nagkets", "nagets", "nagkets"],
    "Minnesota Timberwolves": ["timberwolves", "minnesota lynx timberwolves", "minesota tibergoulvs", "tibergoulvs", "timpergoulvs"],
    "Philadelphia 76ers": ["76ers", "sixers", "philadelphie 76ers", "filadelfeia 76ers", "siksters"],
    "Atlanta Hawks": ["hawks", "atlanta dream hawks", "atlada choks", "adlanda choks", "atlanta choks", "atlada"],
    "Washington Wizards": ["wizards", "ouizards", "ouasigkton ouizards", "ouasington ouizards", "washington ouizards"],
    "Charlotte Hornets": ["hornets", "sarlot chornets", "chornets"],
    "Dallas Mavericks": ["mavs", "mavericks", "dalas maveriks", "maveriks"],
    "Houston Rockets": ["rockets", "chiouston rokets", "rokets"],
    "Milwaukee Bucks": ["bucks", "baks", "milgouoki baks"],
    "Chicago Bulls": ["bulls", "bouls", "sikago bouls", "mpouls"],
    "Cleveland Cavaliers": ["cavaliers", "cavs", "klivelad kavaliers", "kavaliers"],
    "Phoenix Suns": ["suns", "foinix sans", "finiks sans"],
    "Indiana Pacers": ["pacers", "idiana peisers", "peisers"],
    "Utah Jazz": ["jazz", "giouta tzaz", "tzaz"],
    "Orlando Magic": ["magic", "orlado matzik", "matzik"],
    "Brooklyn Nets": ["nets", "brouklin nets"], "Toronto Raptors": ["raptors", "torodo raptors"],
    "Memphis Grizzlies": ["grizzlies", "memfis grizlis", "grizlis", "gkrizlis"],
    "New Orleans Pelicans": ["pelicans", "niou orleans pelikans", "pelikans"],
    "Portland Trail Blazers": ["trail blazers", "blazers", "portlad treil bleizers", "treil bleizers", "bleizers", "mpleizers"],
    "Sacramento Kings": ["sakramedo kings", "sakramento kings"], "Detroit Pistons": ["pistons", "ditroit pistons", "ntitroit pistons"],
}
SQUADRE_IT: dict[str, str] = _exp_map(_SQUADRE_RAW)

CRICKET_TEAMS_IT: dict[str, str] = {
    "sa": "Sudafrica", "rsa": "Sudafrica", "ban": "Bangladesh", "eng": "Inghilterra", "aus": "Australia",
    "ind": "India", "nz": "Nuova Zelanda", "nzl": "Nuova Zelanda", "pak": "Pakistan", "sl": "Sri Lanka",
    "wi": "West Indies", "afg": "Afghanistan", "zim": "Zimbabwe", "ire": "Irlanda", "sco": "Scozia",
    "sydney.s": "Sydney Sixers", "sydney.t": "Sydney Thunder", "brisbane.h": "Brisbane Heat",
    "perth.s": "Perth Scorchers", "melbourne.s": "Melbourne Stars", "melbourne.r": "Melbourne Renegades",
    "hobart.h": "Hobart Hurricanes", "adelaide.s": "Adelaide Strikers",
}

_TRAILING_LIVE_TAG_RE = re.compile(
    r"\s*\(\s*(?:diretta|direto|directo|direct|en\s+direct|en\s+directo|live|na\s+[żz]ywo|u[žz]ivo|canl[ıi]|suora|în\s+direct)\s*\)\s*$",
    re.I,
)

_PHRASES_IT: list[tuple[str, str]] = [
    (r"\b(?:sporza|rechtstreeks|live)\s*:\s*|\b(?:en\s+direct|în\s+direct|suora\s+l[äa]hetys|canl[ıi]\s+yay[ıi]n)\b\s*:?\s*", ""),
    (r"\bameri[čc]ki\s+(?:fudbal|calcio)\b|\bamerick[ýy]\s+(?:fotbal|calcio)\b|\bfootball\s+am[ée]ricain\b|\bamerikkalainen\s+jalkapallo\b", "Football Americano"),
    (r"\bveldrijden\b", "Ciclocross"), (r"\bwielrennen\b", "Ciclismo"),
    (r"\bvoetbal\b|\bfotbal\b|\bfutbal\b|\bfudbal\b|\bnogomet\b|\bpi[łl]ka\s+no[żz]na\b|\bjalkapallo\b|\bfotbol\b|\bfutbol\b|\bכדורגל\b", "Calcio"),
    (r"\bbasketbal\b|\bbasket-ball\b|\bkoripallo\b|\bkorvpall\b|\bko[šs]arka\b|\bkosarka\b|\bkoszyk[óo]wka\b|\bbaloncesto\b|\bbaschet\b|\bbasketbols?\b|\bכדורסל\b", "Basket"),
    (r"\bvolleybal\b|\bvolejbal\b|\bodbojka\b|\bsiatk[óo]wka\b|\bvoleibol\b|\bv[ôo]lei\b|\bvoleybol\b|\blentopallo\b|\bvolei\b|\bכדורעף\b", "Pallavolo"),
    (r"\bh[áa]zen[áa]\b|\brukomet\b|\bpi[łl]ka\s+r[ęe]czna\b|\bbalonmano\b|\bhandbal\b|\bk[äa]sipallo\b", "Pallamano"),
    (r"\bledn[íi]\s+hokej\b|\bhockey\s+sur\s+glace\b|\bj[äa][äa]kiekko\b|\bbuz\s+hokeyi\b|\bhochei\b|\bhokej\b|\bהוקי\b", "Hockey su ghiaccio"),
    (r"\bvrouwen\b|\bdames\b|\bnaiset\b", "Donne"), (r"\bmannen\b|\bheren\b|\bmiehet\b", "Uomini"),
    (r"\bποδόσφαιρο\b", "Calcio"), (r"\bμπάσκετ|καλαθοσφαίριση\b", "Basket"),
    (r"\bβόλεϊ|πετοσφαίριση\b", "Pallavolo"), (r"\bτένις\b", "Tennis"), (r"\bυδατοσφαίριση\b|\bπόλο\b", "Pallanuoto"),
    (r"\bπρέμιερ\s+λιγκ\b", "Premier League"), (r"\bευρωλίγκα\b|\beuroligue\b", "Eurolega"),
    (r"\bολυμπιακός\b", "Olympiacos"), (r"\bπαναθηναϊκός\b", "Panathinaikos"),
    (r"\b(?:футбол|хоккей|баскетбол|волейбол|теннис|гандбол|прямой\s+эфир|пряко|на\s+живо|во\s+живо|наживо)\b\.?", ""),
    (r"\bкупа\s+италия\b", "Coppa Italia"),
    (r"\bлига\s+чемпионов\b", "Champions League"), (r"\bлига\s+европы\b", "Europa League"),
    (r"\bкубок\s+мира\b", "Coppa del Mondo"), (r"\bнхл\b", "NHL"), (r"\bнба\b", "NBA"),
    (r"\bcanl[ıi]\b", ""),
    (r"\bcyklokros\b", "Ciclocross"), (r"\bbiatlon\b|\bampumahiihto\b", "Biathlon"),
    (r"\bskoky\s+na\s+ly[žz][íi]ch\b|\bsaut\s+[àa]\s+ski\b|\bskispringen\b|\bm[äa]kihyppy\b", "Salto con gli Sci"),
    (r"\bseversk[áa]\s+kombinace\b|\bcombin[ée]\s+nordique\b|\bnordische\s+kombination\b|\byhdistetty\b", "Combinata Nordica"),
    (r"\bb[ěe]h\s+na\s+ly[žz][íi]ch\b|\bski\s+de\s+fond\b|\blanglauf\b|\bmaastohiihto\b", "Sci di Fondo"),
    (r"\balppihiihto\b", "Sci Alpino"),
    (r"\b(?:der\s+)?(?:herren|m[äa]nner|mu[šs]karci|mu[žz]i)\b", "uomini"),
    (r"\b(?:der\s+)?(?:damen|frauen|[žz]ene|[žz]eny)\b", "donne"),
    (r"\b[čc]tvrtfin[áa]le\b|\bviertelfinale\b|\bquarter-?final\w*\b|\bčetvrtfinale\b", "Quarti di finale"),
    (r"\bsemifin[áa]le\b|\bhalbfinale\b|\bdemi-?finale\b|\bpolufinale\b", "Semifinale"),
    (r"\bp[řr][íi]m[ýy]\s+p[řr]enos\b|\bdirektan\s+prenos\b|\bizravni\s+prijenos\b|\bna\s+[żz]ywo\b|\bu[žz]ivo\b|\bשידור\s+חי\b", ""),
    (r"\bms\s*(?:v\s+hokeji\s*)?u-?20\b|\bmsj\b", "Mondiali Hockey U20"),
    (r"\b(?:česko|ceska|tschechien|rep\.\s*ceca)\b", "Repubblica Ceca"), (r"\bnorsko\b", "Norvegia"),
    (r"\bšvédsko\b|\bsvedsko\b", "Svezia"), (r"\bfinsko\b", "Finlandia"),
    (r"\bkanada\b", "Canada"), (r"\bšvýcarsko\b", "Svizzera"), (r"\blotyšsko\b", "Lettonia"),
]

WINTER_KNOWN_VENUES: tuple[str, ...] = (
    "sölden", "solden", "levi", "gurgl", "beaver creek", "killington", "tremblant", "copper mountain",
    "aspen", "sun valley", "val d'isère", "val d'isere", "val gardena", "gröden", "groden", "saslong",
    "alta badia", "la villa", "gran risa", "courchevel", "madonna di campiglio", "campiglio",
    "bormio", "stelvio", "gosau", "dachstein", "dachstein west", "semmering", "kranjska gora",
    "adelboden", "wengen", "kitzbühel", "kitzbuhel", "schladming", "cortina", "tofane",
    "les rousses", "premanon", "prémanon", "les tuffes",
    "san candido", "innsbruck", "bergisel", "dobbiaco", "toblach", "val di fiemme", "tesero", "cermis",
    "davos", "engelberg", "oberstdorf", "schattenberg", "schattenbergschanze",
    "garmisch", "olympiaschanze", "bischofshofen", "ausserleitner", "kontiolahti",
    "hochfilzen", "annecy", "grand-bornand", "oberhof", "ruhpolding", "anterselva", "antholz", "pokljuka",
    "gelsenkirchen", "schalke", "veltins", "lenzerheide", "st. moritz", "kronplatz", "plan de corones",
    "flachau", "kvitfjell", "sigulda", "altenberg", "winterberg", "lillehammer", "ruka", "lahti",
    "oslo", "holmenkollen", "falun", "tour de ski", "sapporo", "heerenveen", "zakopane",
    "planica", "wisla", "willingen", "klingenthal", "nové město", "nove mesto", "lake placid", "lake louise",
    "park city", "whistler", "yanqing", "zhangjiakou", "chongli", "pyeongchang", "crans-montana", "carezza",
    "seefeld", "villach", "hinzenbach", "ljubno", "zauchensee", "st. anton", "st anton",
    "tarvisio", "la thuile", "soldeu", "are", "åre", "lohja", "kisakallio",
    "vierschanzentournee", "four hills", "4 trampolini",
)

_VENUE_ALIAS_MAP: dict[str, str] = {
    "solden": "sölden", "campiglio": "madonna di campiglio", "antholz": "anterselva",
    "grand bornand": "annecy", "heusden zolder": "zolder", "toblach": "dobbiaco",
    "groden": "val gardena", "gröden": "val gardena", "saslong": "val gardena",
    "dachstein west": "gosau", "dachstein": "gosau", "plan de corones": "kronplatz",
    "schattenbergschanze": "oberstdorf", "schattenberg": "oberstdorf", "olympiaschanze": "garmisch",
    "bergisel": "innsbruck", "ausserleitner": "bischofshofen", "stelvio": "bormio",
    "gelsenkirchen": "schalke", "veltins": "schalke", "holmenkollen": "oslo",
    "tesero": "val di fiemme", "cermis": "val di fiemme", "la villa": "alta badia",
    "gran risa": "alta badia", "tofane": "cortina", "st anton": "st. anton", "åre": "are",
    "premanon": "les rousses", "prémanon": "les rousses", "les tuffes": "les rousses",
    "vierschanzentournee": "4 trampolini", "four hills": "4 trampolini", "kisakallio": "lohja",
}

CYCLOCROSS_KNOWN_VENUES: tuple[str, ...] = (
    "loenhout", "heusden-zolder", "heusden zolder", "zolder", "gavere", "namur", "besançon", "besancon",
    "diegem", "baal", "zonhoven", "dendermonde", "benidorm", "hoogerheide", "maasmechelen", "hulst",
    "koksijde", "antwerp", "dublin", "gullegem", "val di sole", "sardegna", "tabor", "flamanville",
)

CX_TROFEE_RE = re.compile(
    r"\b(?:ciclo[\s-]*cross|cyclo[\s-]*cross|cyklokros|veldrijden|x2o\s+badkamers|azencross|"
    r"superprestige|exact\s+cross|loenhout|heusden[-\s]?zolder|zolder|gavere|namur|"
    r"besan[çc]on|diegem|baal|zonhoven)\b",
    re.I,
)

CX_CALENDAR_26_27: dict[str, tuple[str, str, tuple[int, int], tuple[int, int]]] = {
    "2026-12-23": ("Loenhout", "Ciclocross • X2O Trofee Azencross", (13, 45), (15, 0)),
    "2026-12-25": ("Heusden-Zolder", "Ciclocross • Superprestige", (13, 40), (15, 10)),
    "2026-12-26": ("Gavere", "Coppa del Mondo di Ciclocross", (13, 40), (15, 10)),
    "2026-12-27": ("Namur", "Coppa del Mondo di Ciclocross", (13, 40), (15, 10)),
    "2026-12-29": ("Besançon", "Coppa del Mondo di Ciclocross", (13, 40), (15, 10)),
    "2026-12-30": ("Diegem", "Ciclocross • Superprestige", (18, 30), (20, 0)),
    "2027-01-01": ("Baal", "Ciclocross • X2O Trofee GP Sven Nys", (13, 45), (15, 0)),
    "2027-01-03": ("Zonhoven", "Coppa del Mondo di Ciclocross", (13, 40), (15, 10)),
}

_PROTECT_HYPHEN_RE = re.compile(
    r"\b(?:Heusden|ASVEL\s+Lyon|Lyon|Saint|St\.?|Ste|Clermont|Bordeaux|Union\s+St\.?|Al|Tel|Cluj|"
    r"Bourg|Chalon|Rhein|Pyeong|Crans|Le\s+Grand|Grand|Titisee|Kranjska|Femi|Sint|Paris|"
    r"All|Semi|Quarter|Play|Pre|Post|Re|Pro|Under|Cross|Emilia|Milan|Zulte|Hove)\s*[-–—]\s*"
    r"(Zolder|Germain|Étienne|Etienne|Ferrand|Bègles|Begles|Gilloise|Hilal|Nassr|Ittihad|Ahli|Ahly|"
    r"Sadd|Duhail|Rayyan|Villeurbanne|Aviv|Trond|Napoca|Bresse|Sa[ôo]ne|Neckar|Chang|Montana|"
    r"Bornand|Neustadt|Gora|CZ|Truiden|SG|Star|Final|Off|Partita|Match|Game|Am|20|Country|Romagna|Cortina|Waregem|Albion)\b",
    re.I,
)

_NON_MATCH_SIDE_RE = re.compile(
    r"^(?:park|hall|cross|msg|smg|live|diretta|replay|studio|highlights?|season|nba\s+season|prepartita|postpartita|\d{4}|\d+[aª°.]?\s*(?:g|giornata|round)?)$|"
    r"\b(?:stadion|stadium|arena|pavilion|christmas\s+day|ultimate\s+lineup|ciclocross|biathlon|slalom|"
    r"discesa|super-?g|gigante|skicross|snowboard|bob|skeleton|slittino|combinata|salto|pattinaggio|"
    r"scherma|equitazione|dressage|wrc|rally|dakar|le\s+mans|test\s+match|"
    r"kupa|pokal|coppa|trofeo|trofee|turnaj|tournament|tournoi|spengler|six\s+kings|mondiali|world\s+cup|"
    r"finale|semifinal\w*|quarti|posto|sessione|manche)\b",
    re.I,
)

_UNTRACKED_SPORT_RE = re.compile(
    r"\b(?:judo|karate|taekwondo|arrampicata|climbing|scherma|fencing|equitazione|dressage|"
    r"canottaggio|rowing|ginnastica|gymnastics|tennistavolo|table\s+tennis|sollevamento\s+pesi|"
    r"weightlifting|poker|biliardo|wrestling|wwe|esports?|e-sport)\b",
    re.I,
)

_DOCU_MAG_TITLE_RE = re.compile(
    r"^(?:ep(?:isodio)?\.?\s*\d+|speciale\b|storie\s+di\b|pi[uù]\s+di\s+una\s+promessa\b|"
    r"generazione\s+olimpia\b|il\s+viaggio\s+di\b|oltre\s+l'oro\b|the\s+story\s+of\b|"
    r"anatomy\s+of\s+a\b|saisonr[uü]ckblick\b)",
    re.I,
)

_SOCCER_CLUB_U23_RE = re.compile(
    r"\b(?:juventus\s+next\s+gen|atalanta\s+u-?23|milan\s+futuro|inter\s+u-?23|serie\s*c)\b",
    re.I,
)

_SWISS_NL_HOCKEY_RE = re.compile(
    r"\b(?:hc\s+ajoie|hc\s+davos|hc\s+ambr[ìi][\s-]*piotta|ambr[ìi][\s-]*piotta|lausanne\s+hc|"
    r"ehc\s+kloten|fribourg[\s-]*gott[ée]ron|rapperswil[\s-]*jona|hc\s+lugano|"
    r"ehc\s+biel(?:[\s-]*bienne)?|scl\s+tigers|zsc\s+lions|ev\s+zug|ev\s+zoug|"
    r"gen[èe]ve[\s-]*servette|sc\s+bern|cp\s+berne|slow\s+hockey)\b",
    re.I,
)

_FOREIGN_EURO_BASKET_CLUBS_RE = re.compile(
    r"\b(?:buducnost|budu[ćc]nost|siauliai|[šs]iauliai|balkan\s+botevgrad|cedevita|turk\s*telekom|"
    r"cluj|london\s+lions|bourg|rostock|chemnitz|ulm|paris\s*basket|monaco|real\s+madrid|"
    r"barcellona|barcelona|baskonia|unicaja|valencia|fenerbah|efes|panathinaikos|olympiacos|"
    r"partizan|crvena|stella\s+rossa|zalgiris|maccabi|hapoel|dubai|asvel|besiktas|bayern|"
    r"paok|aris|slask|neptunas|lietkabelis|riga|tofas|bahcesehir|bosna|skyliners|le\s+mans|"
    r"tenerife|tenerifi|gran\s+canaria|joventut|manresa|bilbao|murcia|mourthia|burgos|zaragoza|girona|breogan|coruna|lleida)\b",
    re.I,
)

_NON_IT_EUROLEAGUE_CLUBS_RE = re.compile(
    r"\b(?:fenerbah|panathinaikos|olympiacos|real\s+madrid|barcellona|barcelona|anadolu\s+efes|\befes\b|"
    r"partizan|zalgiris|crvena|stella\s+rossa|maccabi|hapoel|baskonia|asvel|monaco|dubai\s+basketball|paris\s*basket)\b",
    re.I,
)

_SOCCER_DIV_GUARD_RE = re.compile(
    r"\b(?:league\s+one|league\s+two|national\s+league|\befl\b|carabao|fa\s+cup|premier\s+league|championship)\b",
    re.I,
)

_CYMRU_CLUBS_RE = re.compile(
    r"\b(?:cardiff\s+met|barry\s+town|new\s+saints|penybont|connah'?s\s+quay|caernarfon|"
    r"bala\s+town|haverfordwest|newtown|flint\s+town|colwyn\s+bay|llanelli|briton\s+ferry)\b",
    re.I,
)

_ISRAELI_LEAGUE_CLUBS_RE = re.compile(
    r"\b(?:maccabi\s+haifa|maccabi\s+netanya|maccabi\s+petach\s+tikva|maccabi\s+bnei\s+reineh|"
    r"bnei\s+sakhnin|beitar\s+jerusalem|hapoel\s+haifa|hapoel\s+jerusalem|hapoel\s+beer\s+sheva|"
    r"hapoel\s+hadera|hapoel\s+ironi\s+kiryat\s+shmona|ironi\s+tiberias|hapoel\s+ramat\s+gan|"
    r"ms\s+ashdod|bnei\s+yehuda|hapoel\s+kfar\s+saba|hapoel\s+raanana|hapoel\s+afula|maccabi\s+herzliya)\b",
    re.I,
)

_IT_VOLLEY_UNAMBIG_RE = re.compile(
    r"\b(?:civitanova|lube\s+civitanova|conegliano|scandicci|chieri|vallefoglia|grottazzolina|cisterna\s+volley|powervolley)\b",
    re.I,
)

_NBA_GLEAGUE_RE = re.compile(
    r"\b(?:g[\s-]*league|osceola\s+magic|westchester\s+knicks|south\s+bay\s+lakers|austin\s+spurs|"
    r"delaware\s+blue\s+coats|long\s+island\s+nets|maine\s+celtics|raptors\s+905|santa\s+cruz\s+warriors|"
    r"texas\s+legends|wisconsin\s+herd|windy\s+city\s+bulls|motor\s+city\s+cruise|grand\s+rapids\s+gold|"
    r"memphis\s+hustle|oklahoma\s+city\s+blue|stockton\s+kings|salt\s+lake\s+city\s+stars|valley\s+suns|"
    r"rip\s+city\s+remix|iowa\s+wolves|sioux\s+falls\s+skyforce|birmingham\s+squadron|greensboro\s+swarm|"
    r"college\s+park\s+skyhawks|capital\s+city\s+go-?go|cleveland\s+charge|indiana\s+mad\s+ants|"
    r"mexico\s+city\s+capitanes|san\s+diego\s+clippers|rio\s+grande\s+valley\s+vipers)\b",
    re.I,
)

_TEAM_ALIASES: dict[str, str] = {}


def _norm_apos(text: str) -> str:
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


def translit_cyrillic(text: str) -> str:
    out = []
    for ch in text or "":
        low = ch.lower()
        if low in CYR_MAP:
            rep = CYR_MAP[low]
            out.append(rep.capitalize() if ch.isupper() and rep else rep)
        else:
            out.append(ch)
    return "".join(out)


def translit_greek(text: str) -> str:
    s = text or ""
    for g, lat in ((r"ο[υύ]", "ou"), (r"α[υύ]", "av"), (r"ε[υύ]", "ev"), ("μπ", "b"), ("ντ", "d"), ("γκ", "g"), ("τσ", "ts"), ("τζ", "tz")):
        s = re.sub(g, lat, s, flags=re.I)
    out = []
    for ch in s:
        low = ch.lower()
        if low in GRE_MAP:
            rep = GRE_MAP[low]
            out.append(rep.capitalize() if ch.isupper() and rep else rep)
        else:
            out.append(ch)
    return "".join(out)


def strip_scores(text: str) -> str:
    s = re.sub(r"\(\s*\d{1,2}\s*[-:]\s*\d{1,2}\s*\)", "", text or "")
    s = re.sub(r"\s+\d{1,2}\s*[-:]\s*\d{1,2}\s*$", "", s)
    return re.sub(r"\s+", " ", s).strip()


def translate_text_it(text: str) -> str:
    s = _NOISE_PREFIX_RE.sub("", _norm_apos(text).strip())
    if not s:
        return ""
    s = _TRAILING_LIVE_TAG_RE.sub("", s).strip()
    for pat, repl in _PHRASES_IT:
        s = re.sub(pat, repl, s, flags=re.I)
    if re.search(r"[а-яА-ЯёЁіІїЇєЄґҐ]", s):
        s = translit_cyrillic(s)
    if re.search(r"[α-ωΑ-ΩάέήίόύώΆΈΉΊΌΎΏ]", s):
        s = translit_greek(s)
    s = _LEADING_COMP_PREFIX_RE.sub("", s).strip()
    return re.sub(r"\s+", " ", s).strip(" .,-–—:·⭐✨")


def norm_text_spaced(raw: str) -> str:
    s = translit_greek(translit_cyrillic(_norm_apos(raw).lower()))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.replace("ß", "ss").replace("đ", "d").replace("ø", "o").replace("ł", "l").replace("ı", "i")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_team(raw: str, sport: str = "") -> str:
    s = translit_greek(translit_cyrillic(re.sub(r"\([^)]*\)", " ", _norm_apos(raw).lower())))
    s = _NOISE_PREFIX_RE.sub(" ", s)
    s = _TEAM_COMP_PREFIX_RE.sub(" ", s)
    s = re.sub(r"^(?:kfc\s+)?(?:bbl|wbbl|live:?|diretta:?|nba|nfl|nhl|calcio|football|basket|volley|rugby|handball)\s+", "", s).strip()
    s = SPONSOR_STRIP_RE.sub(" ", s)
    s = re.sub(r"\b(?:di\s+(?:pallanuoto|calcio|basket|pallavolo|pallamano|rugby)|pallanuoto|water\s*polo)\b", " ", s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = s.replace("ß", "ss").replace("đ", "d").replace("ø", "o").replace("ł", "l").replace("ı", "i")
    for pat, repl in _PROTECTED_COMPOUNDS:
        s = re.sub(pat, repl, s)
    s = re.sub(r"\b(?:c\.d\.|f\.c\.|a\.c\.|a\.s\.|u\.s\.|s\.s\.|s\.c\.|s\.l\.|c\.a\.|e\.c\.)\s*", " ", s)
    s = re.sub(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|ec|cr|ud|sd|sv|vfb|vfl|tsg|fsv|sk|sl|bk|hk|rfc|rovers|city|united|utd|town|wanderers|rb|1)\b", " ", s)
    s = re.sub(r"\b(?:05|07|96|98|18\d{2}|19\d{2})\b", " ", s)
    key = re.sub(r"[^a-z0-9]", "", s)
    if sport and sport in _SPORT_TEAM_OVERRIDES and key in _SPORT_TEAM_OVERRIDES[sport]:
        return _SPORT_TEAM_OVERRIDES[sport][key]
    return _TEAM_ALIASES.get(key, key)


def load_extra_aliases(aliases_json: dict[str, Any]) -> None:
    teams = aliases_json.get("teams") if isinstance(aliases_json, dict) else {}
    if not isinstance(teams, dict):
        return
    for canonical, variants in teams.items():
        c_key = norm_team(canonical)
        if not c_key:
            continue
        SQUADRE_IT.setdefault(canonical.lower(), canonical)
        _TEAM_ALIASES.setdefault(c_key, c_key)
        for v in variants or []:
            vk = norm_team(str(v))
            if len(vk) >= 2:
                _TEAM_ALIASES[vk] = c_key
                SQUADRE_IT.setdefault(str(v).lower(), canonical)


for _it_name, _variants in _SQUADRE_RAW.items():
    _ck = norm_team(_it_name)
    if not _ck:
        continue
    _TEAM_ALIASES.setdefault(_ck, _ck)
    for _var in _variants:
        _vk = norm_team(_var)
        if len(_vk) >= 2:
            _TEAM_ALIASES.setdefault(_vk, _ck)


def translate_team_it(name: str, is_cricket: bool = False) -> str:
    n = re.sub(r"\s*\(\s*(?:[lL\u0396\u03b6\u0395\u03b5]|ž|z|m|w)\s*\)\s*$", "", name or "", flags=re.I).strip()
    n = re.sub(r"^(?:kfc\s+)?(?:bbl|wbbl)\s+", "", n, flags=re.I).strip()
    n = _NOISE_PREFIX_RE.sub("", n).strip()
    n = _TEAM_COMP_PREFIX_RE.sub("", n).strip()
    n = translate_text_it(strip_scores(n))
    if not n:
        return ""
    low = n.lower()
    if is_cricket and low in CRICKET_TEAMS_IT:
        return CRICKET_TEAMS_IT[low]
    if low in SQUADRE_IT:
        return SQUADRE_IT[low]
    low_ns = re.sub(r"\s+", " ", SPONSOR_STRIP_RE.sub(" ", low)).strip()
    res = SQUADRE_IT.get(low_ns, n)
    return res[:1].upper() + res[1:] if res and res.islower() else res


def _strip_scraped_tail_noise(text: str) -> str:
    s = _NOISE_PREFIX_RE.sub("", text or "")
    s = re.sub(r"\s+(?:french\s+top\s+14|top\s+14|gallagher\s+prem\w*|united\s+rugby\s+championship)(?:\s+\d{1,2}:\d{2})?.*$", "", s, flags=re.I)
    s = re.sub(r"\s+(?:nba\s+league\s+pass|m\+\s*basket\s*\d+|catalu[ñn]a|ver\s+gratis)\b.*$", "", s, flags=re.I)
    s = re.sub(r"[\u2600-\u27bf\U0001f300-\U0001faff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -–—.,·")


def _split_raw_pair(text: str) -> tuple[str, str] | None:
    s = _strip_scraped_tail_noise(strip_scores(re.sub(r"\s+", " ", _TRAILING_LIVE_TAG_RE.sub("", _norm_apos(text))).strip()))
    if not s:
        return None
    s = _TEAM_COMP_PREFIX_RE.sub("", s).strip()
    s = re.sub(
        r"^(?:live:?|diretta:?|kfc\s+bbl|bbl|wbbl|nba|nfl|nhl|calcio|football|basket|basketball|basketbols?|korvpall|volley|volleyball|pallavolo|rugby|handball|cricket|tennis|curling)\s*[:·]?\s*",
        "", s, flags=re.I,
    ).strip()
    s = _PROTECT_HYPHEN_RE.sub(lambda m: re.sub(r"\s*[-–—]\s*", " ", m.group(0)), s)
    sep_patterns = (
        r"\s+(?:vs\.?|–|—|-|/|x|×|@|\bgegen\b|\bcontro\b|\bsreshchu\b|\bat\b)\s+",
        r"\s+[-–—](?=[A-Za-zÀ-ÿ])",
        r"\s+[vV]\.?\s+",
        r"(?<=[A-Za-zÀ-ÿ0-9])-(?=[A-Za-zÀ-ÿ])",
    )
    chunks = [c.strip() for c in re.split(r"[\n!?|:,·]+", s) if c.strip()]
    for chunk in reversed(chunks):
        for pat in sep_patterns:
            parts = re.split(pat, chunk, flags=re.I)
            if len(parts) < 2:
                continue
            a = _TEAM_COMP_PREFIX_RE.sub("", parts[-2]).strip(" -–—.,")
            b = parts[-1].strip(" -–—.,")
            if not (2 <= len(a) <= 46 and 2 <= len(b) <= 46) or len(a.split()) > 6 or len(b.split()) > 6:
                continue
            if _NON_MATCH_SIDE_RE.search(a) or _NON_MATCH_SIDE_RE.search(b):
                continue
            return a, b
    return None


def extract_team_pair(text: str, sport: str = "") -> tuple[str, str] | None:
    raw_pair = _split_raw_pair(text)
    if not raw_pair:
        return None
    k1, k2 = norm_team(raw_pair[0], sport), norm_team(raw_pair[1], sport)
    if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
        return tuple(sorted((k1, k2)))
    return None


def translate_event_title_it(title: str, sport: str = "") -> str:
    s = _strip_scraped_tail_noise(translate_text_it(title))
    if sport in ("Sci Alpino", "Biathlon & Fondo", "Salto con gli Sci", "Snowboard", "Bob & Skeleton", "Pattinaggio", "Ciclismo"):
        return s
    raw_pair = _split_raw_pair(s)
    if not raw_pair:
        return s
    is_crk = sport == "Cricket"
    t1, t2 = translate_team_it(raw_pair[0], is_cricket=is_crk), translate_team_it(raw_pair[1], is_cricket=is_crk)
    return f"{t1} - {t2}" if t1 and t2 else s


def detect_subdisc(sport: str, text: str) -> str:
    low = _norm_apos(text).lower()
    if sport == "Snooker & Darts":
        if re.search(r"\b(?:darts|freccette|pdc|alexandra\s+palace|ally\s+pally)\b", low):
            return "darts"
        if re.search(r"\b(?:snooker|british\s+seniors|crucible|masters\s+snooker|world\s+snooker)\b", low):
            return "snooker"
    elif sport == "Biathlon & Fondo":
        if "biathlon" in low or "biatlon" in low or "ampumahiihto" in low:
            return "biathlon"
        if re.search(r"\b(?:combinata\s+nordica|nordic\s+combined|nordische\s+kombination|yhdistetty)\b", low):
            return "nordic_combined"
        if re.search(r"\b(?:fondo|cross[\s-]*country|langlauf|ski\s+de\s+fond|tour\s+de\s+ski|maastohiihto|les\s+rousses)\b", low):
            return "cross_country"
    elif sport == "Ciclismo":
        if CX_TROFEE_RE.search(low):
            return "cyclocross"
    elif sport == "Motorsport":
        if re.search(r"\b(?:x-?trial|xtrial)\b", low):
            return "xtrial"
        if re.search(r"\b(?:dakar|rally\s+raid)\b", low):
            return "dakar"
        if re.search(r"\b(?:wrc|rallye?)\b", low):
            return "wrc"
        if re.search(r"\b(?:formula\s*1|\bf1\b)\b", low):
            return "f1"
        if re.search(r"\b(?:motogp|moto\s*[23])\b", low):
            return "motogp"
    return ""


def infer_competition(sport: str, title: str, raw_text: str = "") -> str:
    low = f"{title} {raw_text}".lower()
    if sport == "NBA" and _NBA_GLEAGUE_RE.search(low):
        return "NBA G League"
    if sport == "Basket":
        if _NBA_GLEAGUE_RE.search(low):
            return "NBA G League"
        if re.search(r"\b(?:basketball\s+champions\s+league|krep[šs]inio\s+[čc]empion[ųu]\s+lyga|\bbcl\b)\b", low):
            return "Basketball Champions League"
        if re.search(r"\b(?:eurolega|euroleague|euroligue)\b", low):
            return "Eurolega"
        if re.search(r"\beurocup\b", low):
            return "Eurocup"
        if _BASKET_BBL_GER_RE.search(low):
            return "BBL Germania (Basket)"
        if re.search(r"fenerba[hc]\w*", low) and re.search(r"galatasar\w*", low) and not re.search(r"eurolega|euroleague|eurocup|\bbcl\b|champions", low):
            return "BSL Turchia (Basket)"
        if re.search(r"\b(?:denizli|merkezefendi|bahcesehir|trabzonspor|turk\s*telekom|tofas|karsiyaka|bursaspor|petkim|darussafaka|bsl|türkiye\s+sigorta|turkiye\s+sigorta|basketbol\s+süper\s+ligi)\b", low):
            return "BSL Turchia (Basket)"
        has_it_club = bool(re.search(r"\b(?:lba\b|legabasket|serie\s*a\s+(?:sisalclub|unipol|basket)|olimpia\s+milano|virtus\s+bologna|venezia|reyer|napoli|brescia|trento|sassari|tortona|derthona|varese|trieste|trapani|cremona|reggio\s+emilia|treviso|scafati|pistoia|cant[uù]|udine|bc\s+roma|maxima\s+roma)\b", low))
        if has_it_club:
            if _FOREIGN_EURO_BASKET_CLUBS_RE.search(title.lower()) and not re.search(r"\b(?:lba\b|legabasket|serie\s*a\s+(?:sisalclub|unipol|basket)|sisalclub)\b", low):
                return "Coppe Europee Basket"
            return "Serie A SisalClub"
        if len(_NON_IT_EUROLEAGUE_CLUBS_RE.findall(title.lower())) >= 2 and not re.search(r"\b(?:acb|endesa|liga\s+endesa|lnb|pro\s*a|super\s+ligi|bsl|bbl)\b", low):
            return "Eurolega"
        if re.search(r"\b(?:zaragoza|real\s+madrid|barcellona|barcelona|bartselona|valencia|tenerife|tenerifi|unicaja|baskonia|murcia|mourthia|gran\s+canaria|joventut|badalona|manresa|bilbao\s+basket|surne\s+bilbao|breogan|coruna|lleida|girona|acb|endesa)\b", low):
            return "Liga Endesa ACB"
        if re.search(r"\b(?:asvel|paris|monaco|dijon|le\s+mans|cholet|nanterre|bourg|strasbourg|saint-quentin|limoges|gravelines)\b", low):
            return "LNB Pro A (Francia)"
        if re.search(r"\b(?:slask|śląsk|czarni|zastal|szczecin|anwil|torun|toruń|trefl|olsztyn|ostrow|ostrów|arka|dziki|dabrowa|dąbrowa|lublin)\b", low):
            return "Orlen Basket Liga (Polonia)"
        if re.search(r"\b(?:cska|unics|lokomotiv|zenit|parma|samara|uralmash|igokea)\b", low):
            return "VTB United League"
    if sport == "Calcio":
        if _CYMRU_CLUBS_RE.search(low):
            return "Cymru Premier (Galles)"
        if _ISRAELI_LEAGUE_CLUBS_RE.search(low) or "ligat ha'al" in low:
            return "Ligat ha'Al"
        if re.search(r"\b(?:saudi\s+(?:pro\s+)?league|roshn|al[\s-]*(?:nassr|hilal|ittihad|ahli|shabab|qadsiah|ettifaq|taawoun|fateh|okhdood|khaleej|riyadh|fayha|damac|kholood|orobah|raed|wehda|hazem|najma)|neom\s*sc)\b", low):
            return "Saudi Pro League"
        if re.search(r"\b(?:first\s+division\s+a|campionato\s+belga|jupiler\s+pro\s+league)\b", low):
            return "Jupiler Pro League"
        if re.search(r"\b(?:nifl|linfield|coleraine|glentoran|larne|crusaders|cliftonville|ballymena|dungannon|glenavon|carrick\s+rangers)\b", low):
            return "NIFL Premiership"
    if sport == "Pallavolo" and not _SOCCER_CLUB_U23_RE.search(low):
        if re.search(r"\bcoppa\s+italia\b", low):
            if re.search(r"\b(?:superlega|perugia|trento|piacenza|civitanova|modena|verona|monza|padova|cisterna|grottazzolina)\b", low):
                return "Coppa Italia SuperLega"
            return "Coppa Italia A1 Femminile"
        if re.search(r"\b(?:cev|champions\s+league\s+volley|volley\s+champions\s+league)\b", low):
            return "CEV Champions League"
        if re.search(r"\b(?:conegliano|talmassons|bergamo|busto\s+arsizio|chieri|cuneo|vallefoglia|scandicci|novara|firenze|pinerolo|macerata|consolini|serie\s*a1|tigot[àa]|fineco|lvf)\b", low):
            return "Serie A1 Femminile"
        if re.search(r"\b(?:perugia|trento|trentino|piacenza|civitanova|modena|verona|monza|padova|cisterna|grottazzolina|superlega|legavolley)\b", low):
            return "SuperLega"
        if re.search(r"\b(?:zawiercie|lublin|warszawa|resovia|zaksa|skra|trefl|olsztyn|katowice|jastrz|suwalki|suwałki|czestochowa|częstochowa|gorzow|gorzów)\b", low):
            return "PlusLiga (Polonia)"
        if re.search(r"\b(?:vakifbank|eczacibasi|ziraat|halkbank|altekma|istanbul|fenerbah|galatasaray|besiktas)\b", low):
            return "Campionato Turco (Volley)"
    if sport == "Hockey su ghiaccio":
        if re.search(r"\b(?:u-?20|world\s+juniors?|mondiali\s+hockey|iihf|msj|ms\s+u20)\b", low):
            return "Mondiali Hockey U20"
        if re.search(r"\bspengler\b", low):
            return "Coppa Spengler"
        if re.search(r"\b(?:eihl|elite\s+ice\s+hockey|belfast|glasgow|sheffield\s+steelers|cardiff\s+devils|nottingham\s+panthers|coventry\s+blaze|guildford\s+flames|manchester\s+storm|fife\s+flyers|dundee\s+stars)\b", low):
            return "EIHL (UK)"
        if re.search(r"\b(?:icehl|ice\s+hockey\s+league|win2day\s+ice)\b", low):
            return "ICE Hockey League"
        if re.search(r"\bnational\s+league\b", low) or _SWISS_NL_HOCKEY_RE.search(low):
            return "National League"
        if re.search(r"\b(?:shl|svenska\s+hockeyligan)\b", low):
            return "SHL"
    if sport == "Pallanuoto" and "sardinia cup" in low:
        return "Sardinia Cup"
    if sport == "Curling" and re.search(r"\b(?:doppio\s+misto|mixed\s+doubles|mondiali)\b", low):
        return "Mondiali Curling Doppio Misto"
    if sport == "Tennis":
        if re.search(r"\bsix\s+kings(?:\s+slam)?\b", low):
            return "Six Kings Slam"
        if re.search(r"\bunited\s+cup\b", low):
            return "United Cup"
    if sport == "Cricket":
        if re.search(r"\b(?:bbl|big\s+bash|sydney|brisbane|perth|melbourne|hobart|adelaide)\b", low):
            return "Big Bash League"
        if re.search(r"\b(?:test\s+match|test\s+series|2nd\s+test|1st\s+test|3rd\s+test|boxing\s+day\s+test)\b", low):
            return "Test Series"
        if re.search(r"\bsuper\s+smash\b|\bauckland\b|\bnorthern\s+brave\b", low):
            return "Super Smash (NZ)"
        if re.search(r"\bt20\b", low):
            return "T20 Internazionale"
    return sport


def canon_pair(t1: str, t2: str, sport: str = "") -> tuple[str, str] | None:
    k1, k2 = norm_team(t1, sport), norm_team(t2, sport)
    if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
        return tuple(sorted((k1, k2)))
    return None


def _pair_sim(a: str, b: str) -> float:
    if a == b:
        return 100.0
    if _rf_fuzz is not None:
        return float(_rf_fuzz.token_sort_ratio(a, b))
    return SequenceMatcher(None, a, b).ratio() * 100.0


def fuzzy_find_pair(
    target: tuple[str, str],
    candidates: list[tuple[str, str]],
    threshold: int = 84,
) -> tuple[str, str] | None:
    if target in candidates:
        return target
    best_pair, best_score = None, 0.0
    t0, t1 = target
    for cand in candidates:
        c0, c1 = cand
        s_direct = min(_pair_sim(t0, c0), _pair_sim(t1, c1))
        s_swap = min(_pair_sim(t0, c1), _pair_sim(t1, c0))
        score = max(s_direct, s_swap)
        if score > best_score:
            best_score, best_pair = score, cand
    return best_pair if best_score >= threshold else None


def extract_session_tag(text: str, multi_session_tokens: tuple[str, ...] = ()) -> str:
    low = _norm_apos(text).lower()
    tags: list[str] = []
    m_day = re.search(r"\b(?:day|giorno)\s*(\d)\b", low)
    if m_day:
        tags.append(f"d{m_day.group(1)}")
    m_game = re.search(r"\b(?:gara|game)\s*(\d)\b", low)
    if m_game:
        tags.append(f"g{m_game.group(1)}")
    m_race = re.search(r"\b(?:race|heat)\s*(\d)\b", low)
    if m_race:
        tags.append(f"rc{m_race.group(1)}")
    m_run = re.search(r"\b([1-3])[aª°.]?\s*(?:manche|lauf|run)\b", low)
    if m_run:
        tags.append(f"r{m_run.group(1)}")
    if re.search(r"\b(?:sessione\s+pomeridiana|afternoon\s+session)\b", low):
        tags.append("aft")
    elif re.search(r"\b(?:sessione\s+serale|evening\s+session)\b", low):
        tags.append("eve")
    if re.search(r"\b(?:fp[123]|qualif\w*|sprint)\b", low):
        m_q = re.search(r"\b(fp[123]|qualif\w*|sprint)\b", low)
        if m_q:
            tags.append(m_q.group(1)[:4])
    if re.search(r"\b(?:donne|women|femminil\w*|damen|frauen|feminino|naiset)\b", low):
        tags.append("w")
    elif re.search(r"\b(?:uomini|men|maschil\w*|herren|masculino|miehet)\b", low):
        tags.append("m")
    if not tags and multi_session_tokens:
        for tok in multi_session_tokens:
            if tok in low:
                tags.append(re.sub(r"[^a-z0-9]", "", tok)[:6])
    return "_".join(sorted(set(tags)))


def extract_venue_tokens(text: str, sport: str = "") -> set[str]:
    low = _norm_apos(text).lower()
    tokens: set[str] = set()
    pool = CYCLOCROSS_KNOWN_VENUES if sport == "Ciclismo" else WINTER_KNOWN_VENUES
    for v in pool:
        if v in low:
            key = v.replace("-", " ")
            tokens.add(_VENUE_ALIAS_MAP.get(key, key))
    if sport == "Ciclismo" and re.search(r"\b(?:x2o|badkamers|sven\s+nys|cyclo[\s-]*cross|ciclo[\s-]*cross)\b", low):
        if re.search(r"\bball\b", low):
            tokens.add("baal")
    return tokens


def has_past_year(text: str, now_local: datetime) -> bool:
    for m in re.finditer(r"\b(\d{1,2})[./](\d{1,2})[./](202\d)\b", text or ""):
        try:
            if datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date() < (now_local.date() - timedelta(days=1)):
                return True
        except ValueError:
            pass
    for m in re.finditer(r"\b(19[5-9]\d|20[0-2]\d)\b", text or ""):
        yr = int(m.group(1))
        if yr < now_local.year - 1:
            return True
        if yr == now_local.year - 1:
            tail = (text or "")[m.end():m.end() + 6]
            if not re.match(rf"^\s*[-/]\s*(?:{str(now_local.year)[-2:]}|{now_local.year})\b", tail):
                return True
    return False


_NBA_TEAM_HINT_RE = re.compile(
    r"\b(?:hawks|choks|celtics|seltiks|nets|hornets|chornets|bulls|bouls|cavaliers|cavs|kavaliers|"
    r"mavericks|mavs|maveriks|nuggets|nagets|nagkets|pistons|warriors|ouoriors|golden\s+steit|"
    r"rockets|rokets|pacers|peisers|clippers|klipers|lakers|leikers|grizzlies|grizlis|gkrizlis|"
    r"heat|bucks|baks|timberwolves|tibergoulvs|timpergoulvs|pelicans|pelikans|knicks|thunder|thanter|"
    r"magic|matzik|76ers|sixers|siksters|suns|trail\s*blazers|blazers|bleizers|mpleizers|"
    r"kings|spurs|spers|raptors|jazz|tzaz|wizards|ouizards)\b",
    re.I,
)
_BASKET_BBL_GER_RE = re.compile(
    r"\b(?:easycredit\s+bbl|basketball\s+bundesliga|bbl\s+germania|alba\s+berlin|veolia\s+towers|hamburg\s+towers|"
    r"ratiopharm\s+ulm|telekom\s+baskets|brose\s+bamberg|niners\s+chemnitz|riesen\s+ludwigsburg|"
    r"ewe\s+baskets|rasta\s+vechta|baskets\s+oldenburg|syntainics\s+mbc|mlp\s+academics|bg\s+gottingen|"
    r"fit/one\s+wurzburg|s\.oliver\s+wurzburg|science\s+city\s+jena)\b",
    re.I,
)
_BASKET_BBL_NBL_RE = re.compile(
    r"\b(?:alba\s+berlin|veolia\s+towers|hamburg\s+towers|ulm|bamberg|bonn|chemnitz|ludwigsburg|oldenburg|vechta|"
    r"easycredit\s+bbl|basketball\s+bundesliga|"
    r"south\s+east\s+melbourne|tasmania\s+jackjumpers|melbourne\s+united|sydney\s+kings|perth\s+wildcats|adelaide\s+36ers|"
    r"brisbane\s+bullets|cairns\s+taipans|illawarra\s+hawks|nz\s+breakers|new\s+zealand\s+breakers)\b",
    re.I,
)
_IT_BASKET_HINT_RE = re.compile(
    r"\b(?:lba\b|legabasket|serie\s*a\s+(?:sisalclub|unipol|basket)|sisalclub|olimpia\s+milano|virtus\s+(?:bologna|olidata|segafredo)|"
    r"derthona|tortona|reyer\s+venezia|bc\s+roma|maxima\s+roma|trapani\s+shark|openjobmetis|banco\s+di\s+sardegna)\b",
    re.I,
)
_NON_SOCCER_CHAMP_CTX_RE = re.compile(
    r"\b(?:golf|dp\s+world|abu\s+dhabi|danish\s+golf|tour\s+championship|darts|snooker|pdc|"
    r"rugby|volley|pallavolo|basket|basketball|boxing|boxe|mma|ufc|f1|formula|moto|rally|"
    r"tennis|cricket|hockey|nhl|nba|nfl|cycling|ciclismo|curling|world|european|masters)\b",
    re.I,
)
_SOCCER_CTX_RE = re.compile(
    r"\b(?:premier\s+league|fa\s+cup|carabao|efl|championship|europa\s+league|champions\s+league|"
    r"football|soccer|calcio|caf|confederations|sky\s+sports?\s+(?:premier\s+league|football|calcio))\b",
    re.I,
)
_NON_NBA_BASKET_CTX_RE = re.compile(
    r"\b(?:nhl|hockey|nfl|cricket|tennis|rugby|six\s+kings|eurolega|euroleague|eurocup|\bbcl\b|"
    r"acb|lba|endesa|win2day|kapfenberg|gmunden|wels|oberwart|traiskirchen)\b",
    re.I,
)


def classify_sport(
    title: str,
    full_text: str,
    sport_only: bool,
    sports_cfg: dict[str, dict[str, Any]],
    channel_name: str = "",
) -> str | None:
    tl = translate_text_it(title).lower()
    tl_all = f"{title} {tl}".lower()
    t_all = f"{title} {full_text} {tl}".lower() if sport_only else tl_all
    ch_low = (channel_name or "").lower()

    if _DOCU_MAG_TITLE_RE.search(title.strip()):
        return None

    tl_noboxing = re.sub(r"\bboxing\s+day\b", " ", tl_all)
    t_noboxing = re.sub(r"\bboxing\s+day\b", " ", t_all)

    if _SOCCER_CLUB_U23_RE.search(tl_noboxing):
        return "Calcio"

    if _SWISS_NL_HOCKEY_RE.search(t_noboxing) or (
        re.search(r"\bnational\s+league\b", t_noboxing)
        and ("mysports" in ch_low or "hockey" in t_noboxing or "hokej" in t_noboxing)
    ):
        return "Hockey su ghiaccio"

    if _SOCCER_DIV_GUARD_RE.search(tl_noboxing) and not _NON_SOCCER_CHAMP_CTX_RE.search(tl_noboxing):
        return "Calcio"

    if "sky sports darts" in ch_low:
        return "Snooker & Darts"
    if "sky sports cricket" in ch_low or "willow" in ch_low:
        return "Cricket"
    if "sky sports nfl" in ch_low:
        return "Football Americano"
    if "sky sport golf" in ch_low or "sky sports golf" in ch_low:
        return "Golf"
    if "sky sport f1" in ch_low or "sky sports f1" in ch_low or "sky sport motogp" in ch_low or "aci sport" in ch_low:
        return "Motorsport"
    if "sky sport tennis" in ch_low or "sky sports tennis" in ch_low or "supertennis" in ch_low or "tennis channel" in ch_low:
        return "Tennis"
    if "lba tv" in ch_low or "lnp pass" in ch_low:
        return "Basket"
    if "lega volley" in ch_low or "vbtv" in ch_low:
        return "Pallavolo"
    if "sky sport basket" in ch_low:
        if re.search(r"\bnba\b", tl_all) or _NBA_TEAM_HINT_RE.search(tl_all):
            return "NBA"
        return "Basket"

    if _UNTRACKED_SPORT_RE.search(tl_noboxing):
        return None

    if re.search(r"\b(?:curling|doppio\s+misto|mixed\s+doubles)\b", tl_noboxing):
        return "Curling"
    if re.search(r"\b(?:sci\s+alpino|ski\s+alpin|alpine\s+ski\w*|sci\s*[-–]\s*coppa\s+del\s+mondo|odermatt|discesa\s+libera|slalom\s+gigante|super[\s-]*g)\b", tl_noboxing):
        return "Sci Alpino"

    if _IT_VOLLEY_UNAMBIG_RE.search(tl_noboxing):
        return "Pallavolo"

    if re.search(r"\bnba\b", tl_all) and not re.search(r"\b(?:eurolega|euroleague|euroligue|acb|lba|endesa)\b", tl_noboxing):
        return "NBA"

    if _BASKET_BBL_NBL_RE.search(tl_all) or _BASKET_BBL_NBL_RE.search(t_all):
        return "Basket"
    if re.search(
        r"\b(?:pallavolo|volley|volleyball|siatk[óo]wka|odbojka|voleibol|superlega|legavolley|lvf|"
        r"cev|cev\s+cup|challenge\s+cup\s+volley|champions\s+league\s+volley|"
        r"del\s+monte|coppa\s+italia\s+(?:volley|superlega|a1|frecciarossa)|vbtv|lega\s+volley|"
        r"nations\s+league\s+volley|\bvnl\b|serie\s*a1\s+(?:femminile|fineco|tigot[àa]|volley))\b",
        tl_noboxing,
    ):
        return "Pallavolo"
    if re.search(r"\b(?:rugby|united\s+rugby|\burc\b|top\s*14|premiership\s+rugby|sei\s+nazioni|six\s+nations|benetton\s+rugby|zebre)\b", tl_noboxing):
        return "Rugby"
    if re.search(r"\b(?:pallanuoto|water\s*polo|vaterpolo)\b", tl_noboxing):
        return "Pallanuoto"
    if re.search(r"\b(?:pallamano|handball|rukomet|balonmano|pi[łl]ka\s+r[ęe]czna)\b", tl_noboxing):
        return "Pallamano"
    if re.search(r"\b(?:golf|pga|lpga|dp\s+world|ryder\s+cup|solheim\s+cup|presidents\s+cup|the\s+masters|masters\s+tournament|augusta\s+masters|abu\s+dhabi\s+championship|danish\s+golf)\b", tl_noboxing):
        return "Golf"
    if re.search(r"\b(?:formula\s*[123e]|\bf[123]\b|frec\b|motogp|moto\s*[23]|wsbk|superbike|wrc|rallye?|dakar|indycar|nascar|x-?trial|mlmc|ciar)\b", tl_noboxing):
        return "Motorsport"
    if re.search(r"\b(?:six\s+kings\s+slam|six\s+kings|united\s+cup|tennis|tenis|atp|wta|wimbledon|roland\s+garros|australian\s+open|us\s+open|davis\s+cup)\b", tl_noboxing):
        return "Tennis"
    if re.search(r"\b(?:swimming|nuoto|natation|schwimmen)\b", t_noboxing):
        return "Nuoto"
    if CX_TROFEE_RE.search(t_noboxing):
        return "Ciclismo"
    if re.search(r"\b(?:world\s+juniors?|iihf\s+u-?20|mondiali\s+hockey\s+u20|pwhl|nhl|shl|svenska\s+hockeyligan|icehl|ice\s+hockey\s+league|win2day\s+ice|eihl|elite\s+ice\s+hockey|spengler\s*(?:cup|kupa)|(?:la|los\s+angeles)\s+kings)\b", t_noboxing):
        return "Hockey su ghiaccio"
    if re.search(r"\b(?:nfl|red\s*zone|hawai'?i\s+bowl|college\s+football|ncaaf|american\s+football|football\s+americano)\b", t_noboxing):
        return "Football Americano"
    if re.search(r"\b(?:big\s*bash|super\s+smash|test\s+(?:match|series)|boxing\s+day\s+test|t20i?|brisbane\s+heat|adelaide\s+strikers)\b", t_all) or (
        re.search(r"\bODI\b", f"{title} {full_text}") and not re.search(r"\b(?:sci|ski|fis|odermatt|slalom)\b", t_all)
    ):
        return "Cricket"

    is_calcio_title = bool(
        re.search(
            r"\b(?:ligue\s*1|efl\s+championship|premier\s+league|la\s*liga|laliga|saudi\s+(?:pro\s+)?league|"
            r"(?<!basketball\s)bundesliga|fa\s+cup|scottish\s+premiership|jupiler\s+pro\s+league|"
            r"eredivisie|liga\s+portugal|coppa\s+italia|football|soccer|calcio|f[úu]tbol|futebol)\b",
            tl_noboxing,
        )
    )
    if re.search(r"\b(?:american\s+football|football\s+americano|nfl|red\s*zone)\b", tl_noboxing):
        is_calcio_title = False
    if not is_calcio_title and re.search(r"\bserie\s*[abc](?:\s*(?:bkt|now|enilive))?\b", tl_noboxing):
        if not re.search(r"\b(?:basket|volley|pallavolo|rugby|pallanuoto|pallamano|golf|tennis|hockey|baseball|f1|moto|a1|a2|gold|elite|sisalclub|unipol|fineco|tigot[àa])\b", tl_noboxing):
            is_calcio_title = True
    if not is_calcio_title and re.search(r"\bchampionship\b", tl_noboxing) and not _NON_SOCCER_CHAMP_CTX_RE.search(tl_noboxing):
        is_calcio_title = True
    if is_calcio_title:
        return "Calcio"

    if _NBA_TEAM_HINT_RE.search(tl_all) and not _SOCCER_CTX_RE.search(f"{t_noboxing} {ch_low}") and not _NON_NBA_BASKET_CTX_RE.search(t_noboxing):
        return "NBA"

    if re.search(r"\b(?:basket|basketball|basketbols?|korvpall|baloncesto|koszyk[óo]wka|ko[šs]arka|kosarka|eurolega|euroleague|euroligue|eurocup|basketball\s+champions\s+league|\bbcl\b|liga\s+endesa|\bacb\b)\b", tl_noboxing) or _IT_BASKET_HINT_RE.search(tl_noboxing):
        return "Basket"

    priority_order = [
        "Bob & Skeleton", "Salto con gli Sci", "Biathlon & Fondo", "Sci Alpino", "Snowboard", "Pattinaggio", "Curling",
        "Ciclismo", "Snooker & Darts", "Cricket", "Rugby", "Football Americano", "Hockey su ghiaccio",
        "Baseball", "NBA", "Basket", "Pallavolo", "Pallamano", "Pallanuoto", "Tennis", "Golf",
        "UFC & MMA", "Boxe", "Motorsport", "Atletica", "Nuoto", "Vela", "Calcio",
    ]
    for sp_name in priority_order:
        cfg = sports_cfg.get(sp_name)
        if not cfg:
            continue
        for kw in cfg.get("epg_keywords") or []:
            kw_l = str(kw).lower().strip()
            if kw_l == "boxing":
                if re.search(r"\bboxing(?!\s*day)\b", tl_all):
                    return "Boxe"
                continue
            if kw_l and re.search(rf"\b{re.escape(kw_l)}\b", tl_all):
                return sp_name

    if sport_only:
        for sp_name in priority_order:
            cfg = sports_cfg.get(sp_name)
            if not cfg:
                continue
            for kw in cfg.get("epg_keywords") or []:
                kw_l = str(kw).lower().strip()
                if kw_l == "boxing":
                    if re.search(r"\bboxing(?!\s*day)\b", t_noboxing):
                        return "Boxe"
                    continue
                if kw_l and re.search(rf"\b{re.escape(kw_l)}\b", t_noboxing):
                    return sp_name
    return None
