import concurrent.futures
import html as html_lib
import re
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from extra.common import (
    TZ_ROMA,
    ascii_fold,
    clean_desc,
    detect_lang,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    jaccard,
    lang_label,
    load_transl_cache,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    should_translate,
    strip_outlet_suffix,
    title_tokens,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_NOTIZIE = "notizie_sport.json"
OUTPUT_BASKET_IT = "basket_italia.json"

TRUSTED_SPORT_NEWS_DOMAINS = {
    "oasport.it", "coni.it", "fisi.org", "fidal.it", "federscherma.it", "federvolley.it", "legavolley.it",
    "legavolleyfemminile.it", "federnuoto.it", "federugby.it", "federciclismo.it", "fisg.it", "federhandball.it",
    "fibs.it", "federhockey.it", "crickitalia.org", "neveitalia.it", "gazzetta.it", "corrieredellosport.it",
    "tuttosport.com", "raisport.rai.it", "rainews.it", "sport.sky.it", "eurosport.it", "ansa.it", "agi.it",
    "repubblica.it", "corriere.it", "volleynews.it", "ivolleymagazine.it", "onrugby.it", "pianetabasket.com",
    "sportando.basketball", "backdoorpodcast.com", "basketinside.com", "legabasket.it", "formulapassion.it",
    "motorsport.com", "it.motorsport.com", "tuttobiciweb.it", "spaziociclismo.it",
    "bbc.co.uk", "bbc.com", "theguardian.com", "cyclingnews.com", "skysports.com",
    "marca.com", "uecdn.es", "as.com", "lequipe.fr",
}

SPORT_NEWS_EXCL_RE = re.compile(
    r"(?:^\s*live\b|^\s*video\s*[-–:\s]|^\s*portale\b|^\s*news\s+[-–A-Z]|^\s*home\b|\bgestionale\s+federnuoto\b|"
    r"^\s*(?:calendario|organigramma|dettaglio\s+giocatori)\b|\s-\s*lba\s*$|"
    r"\bpast\s+winners\b|/race-history/|"
    r"\bgalleria\s+fotografica\b|\bfiocco\s+(?:rosa|azzurro)\b|\b[èe]\s+nat[oa]\b|\bprimogenit[oa]\b|"
    r"\bwhat\s+a\s+time\s+to\s+be\s+alive\b|\boscar\s+20\d{2}\b|\bviaggio\s+nel\s+tempo\b|"
    r"\bdiretta\s+(?:testuale|live)\b|\bin\s+diretta\b|"
    r"\bfine\s+[1-4]\s*°?\s*q\b|\b[1-4]\s*°?\s*q\s*$|\b\d{1,3}\s*[-–]\s*\d{1,3}\s+[1-4]\s*°?\s*q\b|"
    r"\bpodcast(?:elli)?\b|\bvodcast\b|\bdream\s+team\s+umana\b|\bsixth\s+man\s+dole\b|\bbest\s+ita\s+fastweb\b|"
    r"\bbest\s+defensive\s+player\b|\bmiglior\s+giocatore\b.*\bgiornata\b|\bmvp\s+sisalclub\b|\broadshow\s+trophy\b|"
    r"\bsu\s+lbatv\s+lo\s+speciale\b|\bvs\.?\s+.*?\b\d+°?\s+giornata\s*$|"
    r"\bsu\s+che\s+canale\s+vedere\b|\bdove\s+veder(?:la|lo|e)\b|\ba\s+che\s+ora\b|\borari[o]?\s+(?:e|finale|tv|canale|streaming)\b|"
    r"\bprogramma\s+tv\b|\bpalinsesto\b|\bsport\s+in\s+tv\b|\boggi\s+in\s+tv\b|"
    r"\balle\s+\d{1,2}[:.]\d{2}\s+su\b|\bstasera\b.{0,40}\bsu\s+(?:sky|dazn|rai|eurosport)\b|"
    r"\bdettaglio\s+gare\b|\btop\s+dunk\b|\bteam\s+lead\b|\bcagiva\s+varese\b|\bfontanafredda\s+siena\b|"
    r"\b\d+[ª°]\s+giornata\s*[-–]\s*andata\b|"
    r"\bprobabili\s+formazioni\b|\bcalciomercato\b|\bfantacalcio\b|\bpronostico\b|\bquote\s+scommesse\b|"
    r"\bblack\s+friday\b|\bbest\s+bike\b|\bbuying\s+guide\b|\breview\s*:|\bdeals?\b|\bdiscount\b|"
    r"\boroscopo\b|\bsanremo\b|\bgossip\b|\bpaywall\b|\babbonati\b|\btraining\s+academy\b|\bformazione\s+prima\s+di\s+tutto\b)",
    re.I,
)

US_LEAGUES_ONLY_RE = re.compile(r"\b(?:nba|nfl|nhl|mlb|ncaa|super\s+bowl|march\s+madness|stanley\s+cup|world\s+series)\b", re.I)
_FOREIGN_CLUB_LEAGUE_RE = re.compile(
    r"\b(?:liga\s+endesa|\bacb\b|\bbsl\b|lnb\s+pro\s*a|vtb\s+united|orlen\s+basket|plusliga|tauron\s+liga|"
    r"turkey\s+bsl|fenerbahce|anadolu\s+efes|galatasaray|besiktas|panathinaikos|olympiacos|maccabi|partizan|"
    r"stella\s+rossa|crvena\s+zvezda|zalgiris|baskonia|unicaja|valencia\s+basket|real\s+madrid|barcellona|barcelona|"
    r"manchester|arsenal|liverpool|chelsea|tottenham|psg|bayern|dortmund|benfica|porto|sporting|ajax)\b",
    re.I,
)

_NAZIONALE_BOOST_RE = re.compile(
    r"\b(?:velasco|de\s+giorgi|italvolley|italbasket|italrugby|italnuoto|settebello|setterosa|"
    r"convocat[eia]|pre-?convocat[eia]|collegial[ei]|nazionale\s+(?:italiana|maschile|femminile))\b",
    re.I,
)

_BIG_INTL_RE = re.compile(
    r"\b(?:sinner|alcaraz|zverev|djokovic|medvedev|draper|fonseca|swiatek|sabalenka|gauff|rybakina|paolini|"
    r"pogacar|vingegaard|van\s+der\s+poel|van\s+aert|evenepoel|roglic|vollering|kopecky|"
    r"shiffrin|odermatt|gut-?behrami|brignone|goggia|prevc|ljutic|"
    r"duplantis|lyles|ingebrigtsen|warholm|kipyegon|hassan|femke\s+bol|mcintosh|ledecky|marchand|biles|"
    r"verstappen|hamilton|leclerc|norris|piastri|antonelli|marc\s+marquez|bagnaia|martin|acosta)\b",
    re.I,
)
_RECORD_WIN_RE = re.compile(
    r"\b(?:record|primato|world\s+record|storico|storia|vince|vittoria|wins?|trionf\w*|campion\w*|oro|gold|titol\w*|slam|grand\s+slam)\b",
    re.I,
)

_RSS_FEED_CLASS_MAP = {
    "VolleyNews.it": ("🤝 Sport di Squadra", "Pallavolo"),
    "OA Sport • Volley": ("🤝 Sport di Squadra", "Pallavolo"),
    "OA Sport • Basket": ("🤝 Sport di Squadra", "Basket (Serie A & Eurolega)"),
    "Sportando": ("🤝 Sport di Squadra", "Basket (Serie A & Eurolega)"),
    "OA Sport • Rugby": ("🤝 Sport di Squadra", "Rugby"),
    "OnRugby": ("🤝 Sport di Squadra", "Rugby"),
    "OA Sport • Pallanuoto": ("🤝 Sport di Squadra", "Pallanuoto"),
    "OA Sport • Pallamano": ("🤝 Sport di Squadra", "Pallamano"),
    "OA Sport • Invernali": ("🏅 Sport Individuali", "Sport Invernali"),
    "NeveItalia": ("🏅 Sport Individuali", "Sport Invernali"),
    "OA Sport • Tennis": ("🏅 Sport Individuali", "Tennis"),
    "BBC Sport • Tennis": ("🏅 Sport Individuali", "Tennis"),
    "The Guardian • Tennis": ("🏅 Sport Individuali", "Tennis"),
    "OA Sport • Atletica": ("🏅 Sport Individuali", "Atletica"),
    "OA Sport • Nuoto": ("🏅 Sport Individuali", "Nuoto & Tuffi"),
    "OA Sport • Scherma": ("🏅 Sport Individuali", "Scherma"),
    "OA Sport • Ciclismo": ("🏅 Sport Individuali", "Ciclismo"),
    "The Guardian • Cycling": ("🏅 Sport Individuali", "Ciclismo"),
    "Cyclingnews": ("🏅 Sport Individuali", "Ciclismo"),
    "OA Sport • Formula 1": ("🏎️ Motori", "Formula 1"),
    "OA Sport • MotoGP": ("🏎️ Motori", "MotoGP"),
}

INDIVIDUALI_SUBS = [
    ("Tennistavolo", r"\b(?:tennistavolo|table\s+tennis|ping\s+pong|\bwtt\b|ittf|fitet)\b"),
    ("Combattimento Olimpico", r"\b(?:judo|taekwondo|lotta\s+(?:greco|libera|olimpica)|karate|pugilato\s+olimpico|boxe\s+olimpica|ijf|uww|fijlkam|bellandi|pirelli)\b"),
    ("Tennis", r"\b(?:tennis|atp|wta|slam|davis|billie\s+jean|sinner|musetti|berrettini|paolini|alcaraz|zverev|djokovic|swiatek|sabalenka|gauff|rybakina|cobolli|draper|maestrelli|australian\s+open|six\s+kings)\b"),
    ("Atletica", r"\b(?:atletica|fidal|diamond\s+league|boclassic|cross|campestre|maratona|mezza\s+maratona|battocletti|crippa|tamberi|jacobs|furlani|duplantis|lyles|kipyegon|hassan|femke\s+bol|100m|400m|staffett\w*)\b"),
    ("Nuoto & Tuffi", r"\b(?:nuoto|swimming|tuffi|world\s+aquatics|vasca\s+corta|federnuoto|dorso|stile\s+libero|rana|farfalla|paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|tocci|mcintosh|ledecky|marchand)\b"),
    ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|federscherma|macchi|marini|errigo|volpi|favaretto|caserta)\b"),
    ("Sport Invernali", r"\b(?:sci\s+alpino|sci\s+di\s+fondo|biathlon|snowboard|freestyle|skicross|slittino|\bbob\b|skeleton|salto\s+con\s+gli\s+sci|\bsalto\b|combinata\s+nordica|tour\s+de\s+ski|quattro\s+trampolini|4\s+trampolini|slalom|gigante|discesa|super-?g|flachau|gosau|bormio|pokljuka|goggia|brignone|trocker|pirovano|della\s+mea|franzoni|casse|malsiner|dominik\s+paris|vinatzer|giacomel|vittozzi|wierer|fischnaller|moioli|deromedis|pellegrino|odermatt|shiffrin|gut-?behrami|prevc|ljutic|robinson|kasper)\b"),
    ("Ciclismo", r"\b(?:ciclismo|cycling|ciclocross|cyclo-?cross|giro\s+d['’]italia|tour\s+de\s+france|vuelta|namur|gavere|diegem|roubaix|pogacar|vingegaard|van\s+der\s+poel|van\s+aert|evenepoel|roglic|vollering|kopecky|ganna|jonathan\s+milan|ciccone|tiberi|pellizzari|longo\s+borghini|balsamo|casasola|viezzi|pozzovivo|brand|federciclismo)\b"),
    ("Pattinaggio", r"\b(?:pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|fisg|fontana|ghiott\w*|guignard)\b"),
    ("Arrampicata", r"\b(?:arrampicata|climbing|ifsc|boulder|lead|speed\s+climbing)\b"),
    ("Surf", r"\b(?:surf|surfing|wsl|fioravanti|pipe\s+masters)\b"),
    ("Sollevamento Pesi", r"\b(?:sollevamento\s+pesi|weightlifting|pesistica|fipe|pizzolato)\b"),
    ("Equitazione", r"\b(?:equitazione|dressage|salto\s+ostacoli|concorso\s+completo|fei\b|fise|casadei)\b"),
    ("Canottaggio", r"\b(?:canottaggio|canoa|rowing|kanu|fic\b)\b"),
    ("Vela", r"\b(?:vela|sailing|america['’]?s?\s+cup|luna\s+rossa|sailgp|tita|banti)\b"),
    ("Ginnastica", r"\b(?:ginnastica|artistica|ritmica|trampolino\s+elastico|farfalle|d['’]amato|villa|raffaeli|bonicelli|biles)\b"),
]
MOTORI_SUBS = [
    ("Formula 1", r"\b(?:formula\s*1|\bf1\b|scuderia\s+ferrari|ferrari\s+f1|aston\s+martin|red\s+bull|mercedes|mclaren|verstappen|hamilton|leclerc|antonelli|norris|piastri|wolff|mekies|ben\s+sulayem)\b"),
    ("MotoGP", r"\b(?:motogp|moto\s*2|moto\s*3|bagnaia|marquez|ducati|aprilia|yamaha|martin|acosta|gabarrini)\b"),
    ("Superbike", r"\b(?:superbike|wsbk|razgatlioglu|bulega|bautista)\b"),
    ("Dakar & Rally", r"\b(?:rally\s+dakar|dakar\s+20\d{2}|rally\s+raid|\bwrc\b|\brally\b)\b"),
    ("Endurance & Altro", r"\b(?:wec\b|le\s+mans|hypercar|indycar|formula\s*e|formula\s*2|\bf2\b|\bf3\b|dtm\b)\b"),
]
SQUADRA_SUBS = [
    ("Basket (Serie A & Eurolega)", r"\b(?:lba\b|serie\s*a2?\s+(?:basket|old\s+wild)|serie\s*b\s+nazionale|lega\s+basket|eurolega|euroleague|eurocup|italbasket|sisalclub|virtus\s+bologna|olimpia\s+milano|reyer|derthona|tortona|dinamo\s+sassari|brescia\s+basket|aquila\s+trento|trapani\s+shark|trieste|cremona|reggio\s+emilia|reggiana|treviso|scafati|pistoia|cantu|cant[ùu]|udine|napoli\s+basketball|bc\s+roma|maxima\s+roma|virtus\s+roma|forl[ìi]|cividale|avellino|schio|banchi|magro|galbiati|scariolo|trinchieri|messina|poeta|spagnolo|procida|tonut|melli|pajola|polonara|spissu|mannion|ricci)\b"),
    ("Pallavolo", r"\b(?:pallavolo|volley|lovb|superlega|serie\s*a1\s+(?:femminile|tigot|volley|fineco)|lvf\b|cev\b|conegliano|perugia|civitanova|modena|piacenza|verona|scandicci|novara|chieri|egonu|antropova|orro|sylla|danesi|fahr|cambi|nervini|giovannini|piomboni|bracchi|velasco|de\s+giorgi|fipav|vero\s+volley|millenium|cisterna|cuneo|padova|prata|michieletto|giannelli|lavia|balaso|roman[òo]|galassi|bottolo|sbertoli|bovolenta|rychlicki|italvolley)\b"),
    ("Pallanuoto", r"\b(?:pallanuoto|water\s*polo|pro\s+recco|an\s+brescia|rn\s+savona|posillipo|ortigia|sis\s+roma|ekipe|settebello|setterosa|serie\s*a1\s+pallanuoto|len\s+champions|sardinia\s+cup)\b"),
    ("Pallamano", r"\b(?:pallamano|handball|serie\s*a\s+gold|ehf\s+(?:champions|european|euro)|ihf\b|figh\b|federhandball|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano|erice)\b"),
    ("Cricket", r"\b(?:cricket|crickitalia|icc\b|t20\s+world|coppa\s+del\s+mondo\s+di\s+cricket|italcricket)\b"),
    ("Hockey su prato", r"\b(?:hockey\s+su\s+prato|field\s+hockey|fih\b|federhockey)\b"),
    ("Baseball", r"\b(?:baseball\s+(?:italiano|serie\s*a|nazionale)|serie\s*a\s+baseball|fibs\b|nazionale\s+italiana\s+baseball)\b"),
    ("Rugby", r"\b(?:rugby|italrugby|sei\s+nazioni|six\s+nations|serie\s*a\s*[eé]lite|urc\b|united\s+rugby|champions\s+cup|challenge\s+cup|benetton\s+rugby|zebre|petrarca|rovigo|viadana|valorugby)\b"),
]

_SUB_CAPS = {
    "Pallanuoto": 6, "Rugby": 6, "Pallamano": 5, "Cricket": 3, "Pallavolo": 10,
    "Basket (Serie A & Eurolega)": 11, "Scherma": 5, "Nuoto & Tuffi": 6, "Atletica": 6,
    "Tennis": 9, "Sport Invernali": 8, "Ciclismo": 8, "Formula 1": 5, "MotoGP": 4,
    "Endurance & Altro": 2, "Superbike": 2, "Dakar & Rally": 2,
}
_NICHE_PRIORITY = {"Pallanuoto", "Rugby", "Pallamano", "Cricket", "Scherma", "Nuoto & Tuffi", "Atletica", "Pallavolo", "Sport Invernali", "Ciclismo", "Tennis", "Basket (Serie A & Eurolega)"}
_ITALIAN_LEAGUE_OR_NT_RE = re.compile(
    r"\b(?:nazionale|azzurr[oaie]|italia\s*team|settebello|setterosa|italrugby|italbasket|italvolley|italnuoto|"
    r"serie\s*a1?|serie\s*a2|serie\s*a\s+gold|serie\s*a\s*[eé]lite|superlega|lba\b|coppa\s+italia|"
    r"eurolega|eurocup|champions\s+cup|challenge\s+cup|len\s+champions|ehf|cev|urc\b|sei\s+nazioni|"
    r"fidal|federnuoto|federscherma|federhandball|federugby|crickitalia|coni|velasco|de\s+giorgi|galbiati|convocat\w*)\b",
    re.I,
)

_IT_MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
}


def _fetch_coni_archive(cutoff_dt):
    html = http_text("https://www.coni.it/it/archivio-dal-mondo-sportivo.html", timeout=12, impersonate=True)
    if not html:
        return []
    out = []
    date_re = re.compile(r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(\d{4})", re.I)
    try:
        sp = BeautifulSoup(html, "html.parser")
        seen = set()
        for a in sp.find_all("a", href=True):
            txt = " ".join(a.get_text(" ", strip=True).split())
            if len(txt) < 24 or len(txt) > 220:
                continue
            href = urljoin("https://www.coni.it", a["href"])
            if href in seen or "/it/news/" not in href:
                continue
            block_txt = ""
            node = a.parent
            for _ in range(3):
                if node is None:
                    break
                cand = " ".join(node.get_text(" | ", strip=True).split())
                if date_re.search(cand) and len(cand) < 420:
                    block_txt = cand
                    break
                node = node.parent
            if not block_txt:
                continue
            m = date_re.search(block_txt)
            if not m:
                continue
            dt = datetime(int(m.group(3)), _IT_MONTHS[m.group(2).lower()], int(m.group(1)), 12, 0, tzinfo=TZ_ROMA)
            if dt < cutoff_dt:
                continue
            sport_lbl = re.sub(r"[\s|•–—-]+", " ", block_txt.replace(txt, "").replace(m.group(0), "")).strip()
            clean_title = f"{sport_lbl}: {txt}" if sport_lbl and len(sport_lbl) <= 28 and sport_lbl.lower() not in txt.lower() else txt
            seen.add(href)
            out.append({"title": clean_title, "desc": "", "url": href, "pub": dt.isoformat(), "source": "CONI • Dal mondo sportivo", "source_url": "https://www.coni.it", "_feed_src": "CONI", "_is_gn": False})
    except Exception:
        pass
    return out


def _classify_from_url(url):
    u = (url or "").lower()
    if "cyclingnews.com" in u:
        return "🏅 Sport Individuali", "Ciclismo"
    if any(d in u for d in ("formulapassion.it", "motorsport.com")):
        if "/f1/" in u or "/formula-1/" in u:
            return "🏎️ Motori", "Formula 1"
        if "/motogp/" in u or "/moto2/" in u or "/moto3/" in u:
            return "🏎️ Motori", "MotoGP"
        if "/superbike/" in u or "/wsbk/" in u:
            return "🏎️ Motori", "Superbike"
        if "/wec/" in u or "/indycar/" in u or "/formula-e/" in u:
            return "🏎️ Motori", "Endurance & Altro"
        if "/wrc/" in u or "/dakar/" in u or "/rally/" in u:
            return "🏎️ Motori", "Dakar & Rally"
    return None, None


def _classify_sport_news(title, full_txt, url="", src_lbl="", feed_hint=None):
    low_t = ascii_fold(title)
    low_f = ascii_fold(full_txt)
    low_s = ascii_fold(src_lbl)
    if US_LEAGUES_ONLY_RE.search(low_f) and not re.search(r"\b(?:eurolega|euroleague|eurocup|lba|italbasket|serie\s*a\s+baseball|fibs|galbiati|scariolo|trinchieri|banchi)\b", low_f):
        return None, None

    um, us = _classify_from_url(url)
    if um:
        return um, us

    if "federazione italiana nuoto" in low_s or "federnuoto" in low_s:
        return ("🤝 Sport di Squadra", "Pallanuoto") if re.search(r"\bpallanuoto|settebello|setterosa\b", low_f) else ("🏅 Sport Individuali", "Nuoto & Tuffi")
    if "federscherma" in low_s:
        return "🏅 Sport Individuali", "Scherma"
    if "figh" in low_s or "federhandball" in low_s:
        return "🤝 Sport di Squadra", "Pallamano"
    if "federugby" in low_s or "onrugby" in low_s:
        return "🤝 Sport di Squadra", "Rugby"
    if "neveitalia" in low_s:
        return "🏅 Sport Individuali", "Sport Invernali"
    if any(k in low_s for k in ("cyclingnews", "tuttobiciweb", "spaziociclismo")):
        return "🏅 Sport Individuali", "Ciclismo"

    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low_t):
            if sub == "Basket (Serie A & Eurolega)" and not (re.search(r"\b(?:eurolega|euroleague|eurocup|barcellona|barcelona|real\s+madrid)\b", low_f) or is_italia_news(full_txt)):
                return None, None
            return "🤝 Sport di Squadra", sub
    for sub, pat in INDIVIDUALI_SUBS:
        if re.search(pat, low_t):
            return "🏅 Sport Individuali", sub
    if not re.search(r"\bgiochi\s+olimpici\b", low_t):
        for sub, pat in MOTORI_SUBS:
            if re.search(pat, low_t):
                return "🏎️ Motori", sub

    if feed_hint is not None:
        macro, sub = feed_hint
        if macro == "🤝 Sport di Squadra":
            is_euro, is_it = bool(re.search(r"\b(?:eurolega|euroleague|eurocup)\b", low_f)), is_italia_news(full_txt)
            if sub == "Basket (Serie A & Eurolega)" and not (is_euro or is_it):
                return None, None
            if sub not in ("Basket (Serie A & Eurolega)", "Cricket", "Rugby", "Pallanuoto", "Pallamano") and _FOREIGN_CLUB_LEAGUE_RE.search(low_f) and not is_it:
                return None, None
        return macro, sub

    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low_f):
            if sub == "Basket (Serie A & Eurolega)" and not (re.search(r"\b(?:eurolega|euroleague|eurocup)\b", low_f) or is_italia_news(full_txt)):
                return None, None
            if sub != "Cricket" and _FOREIGN_CLUB_LEAGUE_RE.search(low_f) and not is_italia_news(full_txt):
                return None, None
            return "🤝 Sport di Squadra", sub
    for sub, pat in INDIVIDUALI_SUBS:
        if re.search(pat, low_f):
            return "🏅 Sport Individuali", sub
    if not re.search(r"\bgiochi\s+olimpici\b", low_f):
        for sub, pat in MOTORI_SUBS:
            if re.search(pat, low_f):
                return "🏎️ Motori", sub
    return None, None


def _select_balanced(deduped, max_total=95):
    intl_pool = [it for it in deduped if not it["italia"] and it.get("_big_intl")]
    intl_pool.sort(key=lambda x: (x["_sel_score"], x["ts"]), reverse=True)
    intl_picked = intl_pool[:18]
    intl_urls = {it["url"] for it in intl_picked}

    by_sub = defaultdict(list)
    for it in deduped:
        if it["url"] in intl_urls:
            continue
        by_sub[it["sotto_categoria"]].append(it)

    picked = list(intl_picked)
    for sub in sorted(_NICHE_PRIORITY):
        items = by_sub.pop(sub, [])
        items.sort(key=lambda x: (1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        picked.extend(items[: _SUB_CAPS.get(sub, 5)])

    leftovers = []
    for sub, items in by_sub.items():
        items.sort(key=lambda x: (1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        cap = _SUB_CAPS.get(sub, 3)
        picked.extend(items[:cap])
        leftovers.extend(items[cap:])

    if len(picked) > max_total:
        picked.sort(key=lambda x: (1 if x.get("_big_intl") and not x["italia"] else 0, 1 if x["sotto_categoria"] in _NICHE_PRIORITY else 0, 1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        picked = picked[:max_total]
    elif len(picked) < max_total and leftovers:
        leftovers.sort(key=lambda x: (1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        picked.extend(leftovers[: max_total - len(picked)])

    picked.sort(key=lambda x: x["ts"], reverse=True)
    return picked


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    cutoff_dt, future_limit = now - timedelta(days=14), now + timedelta(days=1)
    print("🏆 Aggiorno Notizie Sportive (OA Sport /feed/ + NeveItalia + Velasco/Galbiati + Big esteri tradotti IT)...")

    rss_sport = [
        ("OA Sport • Tutte", "https://www.oasport.it/feed/", True),
        ("OnRugby", "https://www.onrugby.it/feed/", True),
        ("VolleyNews.it", "https://www.volleynews.it/feed/", True),
        ("Sportando", "https://sportando.basketball/feed/", True),
        ("NeveItalia", "https://www.neveitalia.it/rss.php", True),
        ("OA Sport • Pallanuoto", "https://www.oasport.it/category/pallanuoto/feed/", True),
        ("OA Sport • Pallamano", "https://www.oasport.it/category/pallamano/feed/", True),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/", True),
        ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/", True),
        ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/", True),
        ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/", True),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/", True),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/", True),
        ("OA Sport • Tennis", "https://www.oasport.it/category/tennis/feed/", True),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/", True),
        ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/", True),
        ("OA Sport • Formula 1", "https://www.oasport.it/category/formula-1/feed/", True),
        ("OA Sport • MotoGP", "https://www.oasport.it/category/motogp/feed/", True),
        ("FormulaPassion", "https://www.formulapassion.it/feed", True),
        ("Motorsport IT", "https://it.motorsport.com/rss/all/news/", False),
        ("BBC Sport • Tennis", "https://feeds.bbci.co.uk/sport/tennis/rss.xml", False),
        ("The Guardian • Tennis", "https://www.theguardian.com/sport/tennis/rss", False),
        ("The Guardian • Cycling", "https://www.theguardian.com/sport/cycling/rss", False),
        ("Cyclingnews", "https://www.cyclingnews.com/feeds.xml", False),
    ]

    gn_queries = [
        ("GN Nazionali Volley", '(Velasco OR "De Giorgi" OR Italvolley) (convocate OR convocati OR azzurr OR Nazionale OR Mondiali OR VNL OR collegiale OR lista) -"oggi in tv" -"in diretta" when:14d'),
        ("GN Basket IT & Coach Estero", '(site:pianetabasket.com OR site:basketinside.com OR site:backdoorpodcast.com OR site:sportando.basketball OR site:oasport.it) ("Paolo Galbiati" OR Galbiati OR "Luca Banchi" OR Scariolo OR Trinchieri OR Messina OR Italbasket OR LBA OR Eurolega OR EuroCup OR Virtus OR Olimpia) -NBA -ACB -BSL -"dettaglio gare" -"Team Lead" -"Podcastelli" -"Organigramma" -"Video -" when:7d'),
        ("GN Pallanuoto", '(site:federnuoto.it OR pallanuoto OR Settebello OR Setterosa OR "Pro Recco" OR "AN Brescia" OR "LEN Champions") (pallanuoto OR acqua OR A1 OR Champions OR azzurr OR Mondiale OR "Sardinia Cup") -gestionale -portale -galleria -"oggi in tv" -"in diretta" when:14d'),
        ("GN Pallamano", '(site:federhandball.it OR pallamano OR "Serie A Gold" OR "Cassano Magnago" OR Conversano OR Albatro OR "EHF Champions") (Italia OR azzurr OR Serie OR EHF OR Coppa OR Mondiale) -"News - FIGH" -"oggi in tv" -"in diretta" when:14d'),
        ("GN Rugby EU & IT", '(site:federugby.it OR site:onrugby.it OR Italrugby OR "Serie A Elite" OR "Benetton Rugby" OR Zebre OR "Investec Champions Cup" OR "Challenge Cup" OR "Sei Nazioni") -"oggi in tv" -"in diretta" when:14d'),
        ("GN Volley EU & IT", '(site:volleynews.it OR "CEV Champions League" OR "SuperLega" OR "Italvolley" OR Conegliano OR Perugia OR Civitanova OR Modena OR Trento) (vittoria OR finale OR semifinale OR Champions OR Coppa OR azzurr OR convocate OR convocati) -"oggi in tv" -"in diretta" when:14d'),
        ("GN Cricket", '(cricket (Italia OR azzurr OR crickitalia OR "World Cup" OR "Champions Trophy" OR T20)) -"oggi in tv" -"in diretta" when:21d'),
        ("GN Scherma & Nuoto", '(site:federscherma.it OR (site:federnuoto.it nuoto) OR scherma OR fioretto OR spada OR sciabola) (Italia OR azzurr OR Coppa OR Mondiale OR Europeo) -"fiocco rosa" -gestionale -portale -galleria -"oggi in tv" -"in diretta" when:14d'),
        ("GN Individuali-Olimpici", '(arrampicata OR surf OR pattinaggio OR judo OR taekwondo OR "sollevamento pesi" OR equitazione OR canottaggio OR vela OR ginnastica OR tennistavolo) (Italia OR azzurr OR Mondiale OR Europeo OR Coppa) -"in diretta" -"oggi in tv" when:14d'),
        ("GN Big Tennis IT & Estero", '(Sinner OR Alcaraz OR Zverev OR Djokovic OR Swiatek OR Sabalenka OR Gauff OR Paolini OR Musetti) (vince OR vittoria OR finale OR torneo OR record OR titolo OR Australian OR ranking) -"oggi in tv" -"in diretta" when:10d'),
        ("GN Record & Big Donne", '(record OR primato OR mondiale OR oro OR trionfa OR vince) (femminile OR donna OR Swiatek OR Sabalenka OR Gauff OR Shiffrin OR Ledecky OR McIntosh OR "Femke Bol" OR Kipyegon OR Hassan OR Biles OR Paolini OR Brignone OR Goggia OR Battocletti OR Curtis OR Egonu) -"oggi in tv" when:14d'),
        ("GN Ciclismo Italia & Vincitori", '(site:tuttobiciweb.it OR site:spaziociclismo.it) (ciclismo OR ciclocross OR Giro OR Tour OR Vuelta) (vince OR vittoria OR tappa OR trionfa OR Pogacar OR Vingegaard OR "van der Poel" OR Ganna OR Milan OR Ciccone OR Casasola OR Viezzi OR "Longo Borghini") -"oggi in tv" -"in diretta" when:14d'),
    ]
    gn_calls = [(lbl, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=it&gl=IT&ceid=IT:it", False) for lbl, q in gn_queries]
    all_calls = rss_sport + gn_calls

    raw_items = _fetch_coni_archive(cutoff_dt)
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 11, imp): src for src, u, imp in all_calls}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        src = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                raw_src = (it["source"] or src)
                if raw_src.startswith("http"):
                    raw_src = src
                it["_feed_src"], it["source"], it["_is_gn"] = src, raw_src, src.startswith("GN ")
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        src_lbl = html_lib.unescape(it.get("source", "")).strip()
        if src_lbl.startswith("http") or not src_lbl:
            src_lbl = it.get("_feed_src") or "Sport News"
        if it.get("_is_gn") and not trusted_source(it.get("source_url", ""), src_lbl, TRUSTED_SPORT_NEWS_DOMAINS):
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        if "lega basket serie a" in src_lbl.lower() and re.match(r"^(?:calendario|organigramma|dettaglio|video|news)\b", title.strip(), re.I):
            continue
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if SPORT_NEWS_EXCL_RE.search(f"{title} {url}") or re.search(r"diretta\s+testuale|la\s+diretta\s+live", desc_c, re.I):
            continue
        macro, sub = _classify_sport_news(title, f"{src_lbl} {full}", url=url, src_lbl=src_lbl, feed_hint=_RSS_FEED_CLASS_MAP.get(it.get("_feed_src", "")))
        if not macro:
            continue

        is_it = (
            it.get("_feed_src") == "CONI"
            or is_italia_news(title, strict=True)
            or bool(re.search(r"(?:federnuoto|federscherma|federhandball|federugby|crickitalia|onrugby|legabasket|neveitalia|tuttobiciweb|backdoorpodcast)", (it.get("source_url") or url).lower()))
        )
        is_naz = bool(_NAZIONALE_BOOST_RE.search(full))
        is_big_intl = bool(_BIG_INTL_RE.search(full) and (_RECORD_WIN_RE.search(full) or sub in ("Tennis", "Ciclismo", "Sport Invernali", "Atletica", "Nuoto & Tuffi")))
        lente_italiana = bool(sub == "Ciclismo" and is_italia_news(full))
        lang = detect_lang(title, url=url, source=src_lbl)
        direct_pts = 80 if not it.get("_is_gn") else 0
        sel_score = (
            direct_pts
            + (30 if len(desc_c) >= 55 else (10 if desc_c else 0))
            + (40 if is_naz else 0)
            + (32 if is_it else 0)
            + (30 if is_big_intl else 0)
            + (22 if _RECORD_WIN_RE.search(title) else 0)
            + (18 if lente_italiana else 0)
            + (22 if _ITALIAN_LEAGUE_OR_NT_RE.search(title) else 0)
            + (12 if sub in _NICHE_PRIORITY else 0)
        )
        candidates.append({
            "titolo": title, "titolo_orig": "", "riassunto": desc_c, "url": url, "fonte": src_lbl or "Sport News",
            "categoria": macro, "sotto_categoria": sub, "italia": is_it,
            "lingua": lang_label(lang), "lente_italiana": lente_italiana,
            "evidenza": "Italia" if is_it else ("Big Estero" if is_big_intl else "Mondo"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_sel_score": sel_score, "_big_intl": is_big_intl, "_lang": lang, "_is_gn": it.get("_is_gn", False),
            "_toks": title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:56],
        })

    candidates.sort(key=lambda x: (0 if x["_is_gn"] else 1, 1 if len(x["riassunto"]) >= 55 else 0, x["_sel_score"], x["ts"]), reverse=True)
    deduped, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(jaccard(item["_toks"], ot) >= 0.38 and abs(ots - item["ts"]) <= 3 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        deduped.append(item)

    for it in deduped[:140]:
        if it["_lang"] != "it":
            orig_t = it["titolo"]
            tr_t = translate_text(orig_t, transl_cache, url=it["url"], source=it["fonte"])
            if tr_t != orig_t:
                it["titolo_orig"] = orig_t
                it["titolo"] = tr_t
                it["lingua"] = "Tradotta IT"
            else:
                it["lingua"] = "EN" if it["_lang"] == "en" else it["lingua"]
            if it["riassunto"] and should_translate(it["riassunto"], url=it["url"], source=it["fonte"]):
                it["riassunto"] = translate_text(it["riassunto"], transl_cache, url=it["url"], source=it["fonte"])

    picked = _select_balanced(deduped, max_total=95)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in picked]
    enrich_missing_summaries(results, max_fetch=50, transl_cache=transl_cache)

    basket_only = [
        {k: v for k, v in it.items() if not k.startswith("_")}
        for it in deduped
        if "Basket" in (it.get("sotto_categoria") or "")
        and not re.match(r"^(?:calendario|organigramma|dettaglio|video|news)\b", it.get("titolo", "").strip(), re.I)
    ]
    basket_only.sort(key=lambda x: x["ts"], reverse=True)
    basket_only = basket_only[:30]
    enrich_missing_summaries(basket_only, max_fetch=20, transl_cache=transl_cache)

    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_NOTIZIE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    write_json_atomic(OUTPUT_BASKET_IT, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only})
    print(f"🏆 Salvate {len(results)} notizie sportive in {OUTPUT_NOTIZIE} ({len(basket_only)} in {OUTPUT_BASKET_IT})")
