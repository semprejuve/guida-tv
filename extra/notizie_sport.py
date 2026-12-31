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
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    jaccard,
    now_roma,
    parse_pubdate,
    strip_outlet_suffix,
    title_tokens,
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
    "motorsport.com", "it.motorsport.com",
}

SPORT_NEWS_EXCL_RE = re.compile(
    r"(?:^\s*live\b|^\s*video\s*[-–:]|^\s*portale\b|^\s*news\s*[-–]|^\s*home\b|\bgestionale\s+federnuoto\b|"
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
    "OA Sport • Atletica": ("🏅 Sport Individuali", "Atletica"),
    "OA Sport • Nuoto": ("🏅 Sport Individuali", "Nuoto & Tuffi"),
    "OA Sport • Scherma": ("🏅 Sport Individuali", "Scherma"),
    "OA Sport • Ciclismo": ("🏅 Sport Individuali", "Ciclismo"),
    "OA Sport • Formula 1": ("🏎️ Motori", "Formula 1"),
    "OA Sport • MotoGP": ("🏎️ Motori", "MotoGP"),
}

INDIVIDUALI_SUBS = [
    ("Tennistavolo", r"\b(?:tennistavolo|table\s+tennis|ping\s+pong|\bwtt\b|ittf|fitet)\b"),
    ("Combattimento Olimpico", r"\b(?:judo|taekwondo|lotta\s+(?:greco|libera|olimpica)|karate|pugilato\s+olimpico|boxe\s+olimpica|ijf|uww|fijlkam|bellandi|pirelli)\b"),
    ("Tennis", r"\b(?:tennis|atp|wta|slam|davis|billie\s+jean|sinner|musetti|berrettini|paolini|alcaraz|djokovic|swiatek|sabalenka|cobolli|draper|maestrelli|australian\s+open)\b"),
    ("Atletica", r"\b(?:atletica|fidal|diamond\s+league|boclassic|cross|campestre|maratona|mezza\s+maratona|battocletti|crippa|tamberi|jacobs|furlani|100m|400m|staffett\w*)\b"),
    ("Nuoto & Tuffi", r"\b(?:nuoto|tuffi|world\s+aquatics|vasca\s+corta|federnuoto|dorso|stile\s+libero|rana|farfalla|paltrinieri|ceccon|pilato|quadarella|martinenghi|curtis|cerasuolo|razzetti|pellacani|tocci)\b"),
    ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|federscherma|macchi|marini|errigo|volpi|favaretto|caserta)\b"),
    ("Sport Invernali", r"\b(?:sci\s+alpino|sci\s+di\s+fondo|biathlon|snowboard|freestyle|skicross|slittino|\bbob\b|skeleton|salto\s+con\s+gli\s+sci|\bsalto\b|combinata\s+nordica|tour\s+de\s+ski|quattro\s+trampolini|4\s+trampolini|slalom|gigante|discesa|super-?g|flachau|gosau|bormio|pokljuka|goggia|brignone|trocker|pirovano|della\s+mea|franzoni|casse|malsiner|dominik\s+paris|vinatzer|giacomel|vittozzi|wierer|fischnaller|moioli|deromedis|pellegrino|odermatt|shiffrin|prevc|ljutic|robinson|kasper)\b"),
    ("Ciclismo", r"\b(?:ciclismo|ciclocross|giro\s+d['’]italia|tour\s+de\s+france|vuelta|namur|gavere|pogacar|vingegaard|van\s+der\s+poel|van\s+aert|ganna|casasola|viezzi|pozzovivo|brand|federciclismo)\b"),
    ("Pattinaggio", r"\b(?:pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|fisg|fontana|ghiott\w*|guignard)\b"),
    ("Arrampicata", r"\b(?:arrampicata|climbing|ifsc|boulder|lead|speed\s+climbing)\b"),
    ("Surf", r"\b(?:surf|surfing|wsl|fioravanti|pipe\s+masters)\b"),
    ("Sollevamento Pesi", r"\b(?:sollevamento\s+pesi|weightlifting|pesistica|fipe|pizzolato)\b"),
    ("Equitazione", r"\b(?:equitazione|dressage|salto\s+ostacoli|concorso\s+completo|fei\b|fise|casadei)\b"),
    ("Canottaggio", r"\b(?:canottaggio|canoa|rowing|kanu|fic\b)\b"),
    ("Vela", r"\b(?:vela|sailing|america['’]?s?\s+cup|luna\s+rossa|sailgp|tita|banti)\b"),
    ("Ginnastica", r"\b(?:ginnastica|artistica|ritmica|trampolino\s+elastico|farfalle|d['’]amato|villa|raffaeli|bonicelli)\b"),
]
MOTORI_SUBS = [
    ("Formula 1", r"\b(?:formula\s*1|\bf1\b|scuderia\s+ferrari|ferrari\s+f1|aston\s+martin|red\s+bull|mercedes|mclaren|verstappen|hamilton|leclerc|antonelli|norris|wolff|mekies|ben\s+sulayem)\b"),
    ("MotoGP", r"\b(?:motogp|moto\s*2|moto\s*3|bagnaia|marquez|ducati|aprilia|yamaha|martin|acosta|gabarrini)\b"),
    ("Superbike", r"\b(?:superbike|wsbk|razgatlioglu|bulega|bautista)\b"),
    ("Dakar & Rally", r"\b(?:rally\s+dakar|dakar\s+20\d{2}|rally\s+raid|\bwrc\b|\brally\b)\b"),
    ("Endurance & Altro", r"\b(?:wec\b|le\s+mans|hypercar|indycar|formula\s*e|formula\s*2|\bf2\b|\bf3\b|dtm\b)\b"),
]
SQUADRA_SUBS = [
    ("Basket (Serie A & Eurolega)", r"\b(?:lba\b|serie\s*a2?\s+(?:basket|old\s+wild)|serie\s*b\s+nazionale|lega\s+basket|eurolega|euroleague|eurocup|italbasket|sisalclub|virtus\s+bologna|olimpia\s+milano|reyer|derthona|tortona|dinamo\s+sassari|brescia\s+basket|aquila\s+trento|trapani\s+shark|trieste|cremona|reggio\s+emilia|reggiana|treviso|scafati|pistoia|cantu|cant[ùu]|udine|napoli\s+basketball|bc\s+roma|maxima\s+roma|virtus\s+roma|forl[ìi]|cividale|avellino|schio|banchi|magro)\b"),
    ("Pallavolo", r"\b(?:pallavolo|volley|lovb|superlega|serie\s*a1\s+(?:femminile|tigot|volley|fineco)|lvf\b|cev\b|conegliano|perugia|civitanova|modena|piacenza|verona|scandicci|novara|chieri|egonu|antropova|velasco|de\s+giorgi|fipav|vero\s+volley|millenium|cisterna|cuneo|padova|prata|michieletto|italvolley)\b"),
    ("Pallanuoto", r"\b(?:pallanuoto|water\s*polo|pro\s+recco|an\s+brescia|rn\s+savona|posillipo|ortigia|sis\s+roma|ekipe|settebello|setterosa|serie\s*a1\s+pallanuoto|len\s+champions|sardinia\s+cup)\b"),
    ("Pallamano", r"\b(?:pallamano|handball|serie\s*a\s+gold|ehf\s+(?:champions|european|euro)|ihf\b|figh\b|federhandball|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano|erice)\b"),
    ("Cricket", r"\b(?:cricket|crickitalia|icc\b|t20\s+world|coppa\s+del\s+mondo\s+di\s+cricket|italcricket)\b"),
    ("Hockey su prato", r"\b(?:hockey\s+su\s+prato|field\s+hockey|fih\b|federhockey)\b"),
    ("Baseball", r"\b(?:baseball\s+(?:italiano|serie\s*a|nazionale)|serie\s*a\s+baseball|fibs\b|nazionale\s+italiana\s+baseball)\b"),
    ("Rugby", r"\b(?:rugby|italrugby|sei\s+nazioni|six\s+nations|serie\s*a\s*[eé]lite|urc\b|united\s+rugby|champions\s+cup|challenge\s+cup|benetton\s+rugby|zebre|petrarca|rovigo|viadana|valorugby)\b"),
]

_SUB_CAPS = {
    "Pallanuoto": 7, "Rugby": 7, "Pallamano": 6, "Cricket": 4, "Pallavolo": 7,
    "Basket (Serie A & Eurolega)": 9, "Scherma": 6, "Nuoto & Tuffi": 6, "Atletica": 6,
    "Tennis": 6, "Sport Invernali": 8, "Ciclismo": 6, "Formula 1": 5, "MotoGP": 4,
    "Endurance & Altro": 2, "Superbike": 2, "Dakar & Rally": 2,
}
_NICHE_PRIORITY = {"Pallanuoto", "Rugby", "Pallamano", "Cricket", "Scherma", "Nuoto & Tuffi", "Atletica", "Pallavolo", "Sport Invernali", "Ciclismo"}
_ITALIAN_LEAGUE_OR_NT_RE = re.compile(
    r"\b(?:nazionale|azzurr[oaie]|italia\s*team|settebello|setterosa|italrugby|italbasket|italvolley|italnuoto|"
    r"serie\s*a1?|serie\s*a2|serie\s*a\s+gold|serie\s*a\s*[eé]lite|superlega|lba\b|coppa\s+italia|"
    r"eurolega|eurocup|champions\s+cup|challenge\s+cup|len\s+champions|ehf|cev|urc\b|sei\s+nazioni|"
    r"fidal|federnuoto|federscherma|federhandball|federugby|crickitalia|coni)\b",
    re.I,
)

_IT_MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
}


def _fetch_coni_archive(cutoff_dt):
    """Legge i bollettini quotidiani ufficiali da coni.it/it/archivio-dal-mondo-sportivo.html."""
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
            # Risale al contenitore card/item per leggere data e sport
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
            # Rimuove la data e il titolo dal blocco per ricavare lo sport (es. "Pallanuoto", "Sci Alpino")
            sport_lbl = block_txt.replace(txt, "").replace(m.group(0), "")
            sport_lbl = re.sub(r"[\s|•–—-]+", " ", sport_lbl).strip()
            clean_title = txt.strip()
            if sport_lbl and len(sport_lbl) <= 28 and sport_lbl.lower() not in clean_title.lower():
                clean_title = f"{sport_lbl}: {clean_title}"
            seen.add(href)
            out.append({
                "title": clean_title,
                "desc": "",
                "url": href,
                "pub": dt.isoformat(),
                "source": "CONI • Dal mondo sportivo",
                "source_url": "https://www.coni.it",
                "_feed_src": "CONI",
                "_is_gn": False,
            })
    except Exception:
        pass
    return out


def _classify_from_url(url):
    u = (url or "").lower()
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
    if US_LEAGUES_ONLY_RE.search(low_f) and not re.search(r"\b(?:eurolega|euroleague|eurocup|lba|italbasket|serie\s*a\s+baseball|fibs)\b", low_f):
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

    # Priorità assoluta al TITOLO (risolve mis-tag di OA Sport su articoli cross-pubblicati!)
    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low_t):
            if sub == "Basket (Serie A & Eurolega)" and not (re.search(r"\b(?:eurolega|euroleague|eurocup)\b", low_f) or is_italia_news(full_txt)):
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


def _select_balanced(deduped, max_total=90):
    by_sub = defaultdict(list)
    for it in deduped:
        by_sub[it["sotto_categoria"]].append(it)

    picked = []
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
        picked.sort(key=lambda x: (1 if x["sotto_categoria"] in _NICHE_PRIORITY else 0, 1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        picked = picked[:max_total]
    elif len(picked) < max_total and leftovers:
        leftovers.sort(key=lambda x: (1 if x["italia"] else 0, x["_sel_score"], x["ts"]), reverse=True)
        picked.extend(leftovers[: max_total - len(picked)])

    picked.sort(key=lambda x: x["ts"], reverse=True)
    return picked


def aggiorna():
    now = now_roma()
    cutoff_dt, future_limit = now - timedelta(days=14), now + timedelta(days=1)
    print("🏆 Aggiorno Notizie Sportive (CONI + NeveItalia + Europee/Nazionali + Azzurri)...")
    rss_sport = [
        ("OnRugby", "https://www.onrugby.it/feed/"),
        ("VolleyNews.it", "https://www.volleynews.it/feed/"),
        ("Sportando", "https://sportando.basketball/feed/"),
        ("NeveItalia", "https://www.neveitalia.it/rss.php"),
        ("OA Sport • Pallanuoto", "https://www.oasport.it/category/pallanuoto/feed/"),
        ("OA Sport • Pallamano", "https://www.oasport.it/category/pallamano/feed/"),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/"),
        ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/"),
        ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/"),
        ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/"),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/"),
        ("OA Sport • Tennis", "https://www.oasport.it/category/tennis/feed/"),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/"),
        ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/"),
        ("OA Sport • Formula 1", "https://www.oasport.it/category/formula-1/feed/"),
        ("OA Sport • MotoGP", "https://www.oasport.it/category/motogp/feed/"),
        ("FormulaPassion", "https://www.formulapassion.it/feed"),
        ("Motorsport IT", "https://it.motorsport.com/rss/all/news/"),
    ]
    gn_queries = [
        ("GN Pallanuoto", '(site:federnuoto.it OR pallanuoto OR Settebello OR Setterosa OR "Pro Recco" OR "AN Brescia" OR "LEN Champions") (pallanuoto OR acqua OR A1 OR Champions OR azzurr OR Mondiale OR "Sardinia Cup") -gestionale -portale -galleria -"oggi in tv" -"in diretta" when:14d'),
        ("GN Pallamano", '(site:federhandball.it OR pallamano OR "Serie A Gold" OR "Cassano Magnago" OR Conversano OR Albatro OR "EHF Champions") (Italia OR azzurr OR Serie OR EHF OR Coppa OR Mondiale) -"News - FIGH" -"oggi in tv" -"in diretta" when:14d'),
        ("GN Rugby EU & IT", '(site:federugby.it OR site:onrugby.it OR Italrugby OR "Serie A Elite" OR "Benetton Rugby" OR Zebre OR "Investec Champions Cup" OR "Challenge Cup" OR "Sei Nazioni") -"oggi in tv" -"in diretta" when:14d'),
        ("GN Volley EU & IT", '(site:volleynews.it OR "CEV Champions League" OR "SuperLega" OR "Italvolley" OR Conegliano OR Perugia OR Civitanova OR Modena OR Trento) (vittoria OR finale OR semifinale OR Champions OR Coppa OR azzurr) -"oggi in tv" -"in diretta" when:14d'),
        ("GN NeveItalia", 'site:neveitalia.it (Coppa OR azzurr OR Trocker OR Brignone OR Goggia OR Pirovano OR Franzoni OR Casse OR Vinatzer OR podio OR vittoria) when:14d'),
        ("GN Cricket", '(cricket (Italia OR azzurr OR crickitalia OR "World Cup" OR "Champions Trophy" OR T20)) -"oggi in tv" -"in diretta" when:21d'),
        ("GN Scherma & Nuoto", '(site:federscherma.it OR (site:federnuoto.it nuoto) OR scherma OR fioretto OR spada OR sciabola) (Italia OR azzurr OR Coppa OR Mondiale OR Europeo) -"fiocco rosa" -gestionale -portale -galleria -"oggi in tv" -"in diretta" when:14d'),
        ("GN Individuali-Olimpici", '(arrampicata OR surf OR pattinaggio OR judo OR taekwondo OR "sollevamento pesi" OR equitazione OR canottaggio OR vela OR ginnastica OR tennistavolo) (Italia OR azzurr OR Mondiale OR Europeo OR Coppa) -"in diretta" -"oggi in tv" when:14d'),
        ("GN Basket IT & Eurolega", '(site:pianetabasket.com OR site:basketinside.com OR site:legabasket.it) (LBA OR "Serie A" OR Eurolega OR EuroCup OR Italbasket OR Virtus OR Olimpia OR Reyer OR Derthona) -NBA -ACB -BSL -"dettaglio gare" -"Team Lead" -"Podcastelli" -"Dream Team UMANA" -"Sixth Man" -"Best Defensive" -"Best ITA" -"Roadshow" -"Video -" when:7d'),
    ]
    gn_urls = [(lbl, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=it&gl=IT&ceid=IT:it") for lbl, q in gn_queries]
    raw_items = _fetch_coni_archive(cutoff_dt)
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 10, False): src for src, u in rss_sport + gn_urls}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        src = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_feed_src"], it["source"], it["_is_gn"] = src, (it["source"] or src), src.startswith("GN ")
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
        if it.get("_is_gn") and not trusted_source(it.get("source_url", ""), src_lbl, TRUSTED_SPORT_NEWS_DOMAINS):
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", False))
        if tail and (it.get("_is_gn") or not src_lbl):
            src_lbl = tail
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if SPORT_NEWS_EXCL_RE.search(title) or re.search(r"diretta\s+testuale|la\s+diretta\s+live", desc_c, re.I):
            continue
        macro, sub = _classify_sport_news(title, f"{src_lbl} {full}", url=url, src_lbl=src_lbl, feed_hint=_RSS_FEED_CLASS_MAP.get(it.get("_feed_src", "")))
        if not macro:
            continue
        is_it = (
            it.get("_feed_src") == "CONI"
            or is_italia_news(title, strict=True)
            or bool(re.search(r"(?:federnuoto|federscherma|federhandball|federugby|crickitalia|onrugby|legabasket|neveitalia)", (it.get("source_url") or url).lower()))
        )
        sel_score = (
            (38 if it.get("_feed_src") == "CONI" else (30 if not it.get("_is_gn") else 0))
            + (20 if len(desc_c) >= 60 else (8 if desc_c else 0))
            + (35 if is_it else 0)
            + (25 if _ITALIAN_LEAGUE_OR_NT_RE.search(title) else 0)
            + (20 if sub in _NICHE_PRIORITY else 0)
        )
        candidates.append({
            "titolo": title, "riassunto": desc_c, "url": url, "fonte": src_lbl or "Sport News",
            "categoria": macro, "sotto_categoria": sub, "italia": is_it,
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_sel_score": sel_score, "_toks": title_tokens(title),
            "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:56],
        })

    candidates.sort(key=lambda x: (x["_sel_score"], x["ts"]), reverse=True)
    deduped, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(jaccard(item["_toks"], ot) >= 0.45 and abs(ots - item["ts"]) <= 4 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        deduped.append(item)

    picked = _select_balanced(deduped, max_total=90)
    results = [{k: v for k, v in it.items() if not k.startswith("_")} for it in picked]
    enrich_missing_summaries(results, max_fetch=28)

    basket_only = [
        {k: v for k, v in it.items() if not k.startswith("_")}
        for it in deduped
        if "Basket" in (it.get("sotto_categoria") or "")
    ]
    basket_only.sort(key=lambda x: x["ts"], reverse=True)
    basket_only = basket_only[:30]
    enrich_missing_summaries(basket_only, max_fetch=15)

    write_json_atomic(OUTPUT_NOTIZIE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    write_json_atomic(OUTPUT_BASKET_IT, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only})
    print(f"🏆 Salvate {len(results)} notizie sportive bilanciate in {OUTPUT_NOTIZIE} ({len(basket_only)} in {OUTPUT_BASKET_IT})")
