import concurrent.futures
import html as html_lib
import re
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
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
    "fibs.it", "federhockey.it", "gazzetta.it", "corrieredellosport.it", "tuttosport.com", "raisport.rai.it",
    "rainews.it", "sport.sky.it", "eurosport.it", "ansa.it", "agi.it", "repubblica.it", "corriere.it",
    "volleynews.it", "ivolleymagazine.it", "onrugby.it", "pianetabasket.com", "sportando.basketball",
    "backdoorpodcast.com", "basketinside.com", "legabasket.it", "formulapassion.it", "motorsport.com", "it.motorsport.com",
}

SPORT_NEWS_EXCL_RE = re.compile(
    r"(?:^\s*live\b|^\s*video\s*[-–:]|\bdiretta\s+(?:testuale|live)\b|\bin\s+diretta\b|"
    r"\bdove\s+veder(?:la|lo|e)\b|\ba\s+che\s+ora\b|\borari[o]?\s+(?:e|finale|tv|canale|streaming)\b|"
    r"\bprogramma\s+tv\b|\bpalinsesto\b|\bsport\s+in\s+tv\b|\boggi\s+in\s+tv\b|"
    r"\balle\s+\d{1,2}[:.]\d{2}\s+su\b|\bstasera\b.{0,40}\bsu\s+(?:sky|dazn|rai|eurosport)\b|"
    r"\bdettaglio\s+gare\b|\btop\s+dunk\b|\bteam\s+lead\b|\bcagiva\s+varese\b|\bfontanafredda\s+siena\b|"
    r"\b\d+[ª°]\s+giornata\s*[-–]\s*andata\b|"
    r"\bprobabili\s+formazioni\b|\bcalciomercato\b|\bfantacalcio\b|\bpronostico\b|\bquote\s+scommesse\b|"
    r"\boroscopo\b|\bsanremo\b|\bgossip\b|\bpaywall\b|\babbonati\b)",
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
    "OA Sport • Invernali": ("🏅 Sport Individuali", "Sport Invernali"),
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
    ("Combattimento Olimpico", r"\b(?:judo|taekwondo|lotta\s+(?:greco|libera|olimpica)|karate|pugilato\s+olimpico|boxe\s+olimpica|ijf|uww|fijlkam)\b"),
    ("Tennis", r"\b(?:tennis|atp|wta|slam|davis|billie\s+jean|sinner|musetti|berrettini|paolini|alcaraz|djokovic|swiatek|sabalenka|cobolli|draper|maestrelli|australian\s+open)\b"),
    ("Atletica", r"\b(?:atletica|fidal|diamond\s+league|boclassic|cross|campestre|maratona|mezza\s+maratona|battocletti|crippa|tamberi|jacobs|furlani|100m|400m)\b"),
    ("Nuoto & Tuffi", r"\b(?:nuoto|tuffi|world\s+aquatics|vasca\s+corta|paltrinieri|ceccon|pilato|quadarella|martinenghi|pellacani|tocci)\b"),
    ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|federscherma|macchi|marini|errigo|volpi|favaretto)\b"),
    ("Sport Invernali", r"\b(?:sci\s+alpino|sci\s+di\s+fondo|biathlon|snowboard|freestyle|skicross|slittino|\bbob\b|skeleton|salto\s+con\s+gli\s+sci|combinata\s+nordica|tour\s+de\s+ski|quattro\s+trampolini|4\s+trampolini|goggia|brignone|paris|vinatzer|giacomel|vittozzi|wierer|fischnaller|moioli|deromedis|pellegrino|odermatt|shiffrin|prevc)\b"),
    ("Ciclismo", r"\b(?:ciclismo|ciclocross|giro\s+d['’]italia|tour\s+de\s+france|vuelta|pogacar|vingegaard|van\s+der\s+poel|ganna|casasola|viezzi|pozzovivo|federciclismo)\b"),
    ("Pattinaggio", r"\b(?:pattinaggio|short[\s-]*track|speed\s+skating|figure\s+skating|fisg|fontana|ghiott\w*|guignard)\b"),
    ("Arrampicata", r"\b(?:arrampicata|climbing|ifsc|boulder|lead|speed\s+climbing)\b"),
    ("Surf", r"\b(?:surf|surfing|wsl|fioravanti|pipe\s+masters)\b"),
    ("Sollevamento Pesi", r"\b(?:sollevamento\s+pesi|weightlifting|pesistica|fipe|pizzolato)\b"),
    ("Equitazione", r"\b(?:equitazione|dressage|salto\s+ostacoli|concorso\s+completo|fei\b|fise)\b"),
    ("Canottaggio", r"\b(?:canottaggio|canoa|rowing|kanu|fic\b)\b"),
    ("Vela", r"\b(?:vela|sailing|america['’]?s?\s+cup|luna\s+rossa|sailgp|tita|banti)\b"),
    ("Ginnastica", r"\b(?:ginnastica|artistica|ritmica|trampolino\s+elastico|farfalle|d['’]amato|villa|raffaeli)\b"),
]
MOTORI_SUBS = [
    ("Formula 1", r"\b(?:formula\s*1|\bf1\b|scuderia\s+ferrari|ferrari\s+f1|aston\s+martin|red\s+bull|mercedes|mclaren|verstappen|hamilton|leclerc|antonelli|norris|wolff|mekies|ben\s+sulayem)\b"),
    ("MotoGP", r"\b(?:motogp|moto\s*2|moto\s*3|bagnaia|marquez|ducati|aprilia|yamaha|martin|acosta|gabarrini)\b"),
    ("Superbike", r"\b(?:superbike|wsbk|razgatlioglu|bulega|bautista)\b"),
    ("Dakar & Rally", r"\b(?:dakar|rally|wrc|rally\s+raid)\b"),
    ("Endurance & Altro", r"\b(?:wec\b|le\s+mans|hypercar|indycar|formula\s*e|formula\s*2|\bf2\b|\bf3\b|dtm\b)\b"),
]
SQUADRA_SUBS = [
    ("Basket (Serie A & Eurolega)", r"\b(?:lba\b|serie\s*a\s+basket|lega\s+basket|eurolega|euroleague|eurocup|italbasket|sisalclub|virtus\s+bologna|olimpia\s+milano|reyer\s+venezia|derthona|tortona|dinamo\s+sassari|brescia\s+basket|aquila\s+trento|trapani\s+shark|trieste|cremona|reggio\s+emilia|treviso|scafati|pistoia|cantu|udine|napoli\s+basketball|bc\s+roma|maxima\s+roma)\b"),
    ("Pallavolo", r"\b(?:pallavolo|volley|lovb|superlega|serie\s*a1\s+(?:femminile|tigot|volley|fineco)|lvf\b|conegliano|perugia|civitanova|modena|piacenza|verona|scandicci|novara|chieri|egonu|antropova|velasco|de\s+giorgi|fipav)\b"),
    ("Pallanuoto", r"\b(?:pallanuoto|water\s*polo|pro\s+recco|an\s+brescia|rn\s+savona|settebello|setterosa|serie\s*a1\s+pallanuoto|len\s+champions)\b"),
    ("Pallamano", r"\b(?:pallamano|handball|serie\s*a\s+gold|ehf\s+(?:champions|european|euro)|ihf\b|figh\b|cassano\s+magnago|albatro\s+siracusa|conversano|brixen|fasano)\b"),
    ("Hockey su prato", r"\b(?:hockey\s+su\s+prato|field\s+hockey|fih\b|federhockey)\b"),
    ("Baseball", r"\b(?:baseball\s+(?:italiano|serie\s*a|nazionale)|serie\s*a\s+baseball|fibs\b|nazionale\s+italiana\s+baseball)\b"),
    ("Rugby", r"\b(?:rugby|italrugby|sei\s+nazioni|six\s+nations|serie\s*a\s*[eé]lite|urc\b|united\s+rugby|benetton\s+rugby|zebre|petrarca|rovigo|viadana|valorugby)\b"),
]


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


def _classify_sport_news(title, full_txt, url="", feed_hint=None):
    low_t = ascii_fold(title)
    low_f = ascii_fold(full_txt)
    if US_LEAGUES_ONLY_RE.search(low_f) and not re.search(r"\b(?:eurolega|euroleague|eurocup|lba|italbasket|serie\s*a\s+baseball|fibs)\b", low_f):
        return None, None

    # 1) Path URL esplicito per FormulaPassion / Motorsport IT (zero errori F1 vs MotoGP!)
    um, us = _classify_from_url(url)
    if um:
        return um, us

    # 2) Corrispondenza sul TITOLO (prima del feed_hint così "tennistavolo" non diventa "Tennis"!)
    if re.search(r"\btennistavolo\b", low_t):
        return "🏅 Sport Individuali", "Tennistavolo"
    for sub, pat in MOTORI_SUBS:
        if re.search(pat, low_t):
            return "🏎️ Motori", sub

    # 3) Feed hint
    if feed_hint is not None:
        macro, sub = feed_hint
        if macro == "🤝 Sport di Squadra":
            is_euro, is_it = bool(re.search(r"\b(?:eurolega|euroleague|eurocup)\b", low_f)), is_italia_news(full_txt)
            if sub == "Basket (Serie A & Eurolega)" and not (is_euro or is_it):
                return None, None
            if sub != "Basket (Serie A & Eurolega)" and _FOREIGN_CLUB_LEAGUE_RE.search(low_f) and not is_it:
                return None, None
        return macro, sub

    # 4) Fallback sul testo completo
    for sub, pat in SQUADRA_SUBS:
        if re.search(pat, low_t) or re.search(pat, low_f):
            is_euro, is_it = bool(re.search(r"\b(?:eurolega|euroleague|eurocup)\b", low_f)), is_italia_news(full_txt)
            if sub == "Basket (Serie A & Eurolega)":
                if not (is_euro or is_it):
                    return None, None
            else:
                if _FOREIGN_CLUB_LEAGUE_RE.search(low_f) and not is_it:
                    return None, None
                if not is_it and not re.search(r"\b(?:sei\s+nazioni|six\s+nations|superlega|serie\s*a1|urc\b)\b", low_f):
                    return None, None
            return "🤝 Sport di Squadra", sub
    for sub, pat in INDIVIDUALI_SUBS:
        if re.search(pat, low_t) or re.search(pat, low_f):
            return "🏅 Sport Individuali", sub
    for sub, pat in MOTORI_SUBS:
        if re.search(pat, low_f):
            return "🏎️ Motori", sub
    return None, None


def aggiorna():
    now = now_roma()
    print("🏆 Aggiorno Notizie Sportive (zero dirette testuali, zero oggi in tv)...")
    rss_sport = [
        ("VolleyNews.it", "https://www.volleynews.it/feed/"),
        ("Sportando", "https://sportando.basketball/feed/"),
        ("OA Sport • Invernali", "https://www.oasport.it/category/sport-invernali/feed/"),
        ("OA Sport • Tennis", "https://www.oasport.it/category/tennis/feed/"),
        ("OA Sport • Atletica", "https://www.oasport.it/category/atletica/feed/"),
        ("OA Sport • Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport • Scherma", "https://www.oasport.it/category/scherma/feed/"),
        ("OA Sport • Ciclismo", "https://www.oasport.it/category/ciclismo/feed/"),
        ("OA Sport • Motori", "https://www.oasport.it/category/motori/feed/"),
        ("OA Sport • Formula 1", "https://www.oasport.it/category/formula-1/feed/"),
        ("OA Sport • MotoGP", "https://www.oasport.it/category/motogp/feed/"),
        ("OA Sport • Volley", "https://www.oasport.it/category/volley/feed/"),
        ("OA Sport • Rugby", "https://www.oasport.it/category/rugby/feed/"),
        ("OA Sport • Basket", "https://www.oasport.it/category/basket/feed/"),
        ("FormulaPassion", "https://www.formulapassion.it/feed"),
        ("Motorsport IT", "https://it.motorsport.com/rss/all/news/"),
    ]
    gn_queries = [
        ("GN Individuali-Olimpici", '(arrampicata OR surf OR pattinaggio OR judo OR taekwondo OR "sollevamento pesi" OR equitazione OR canottaggio OR vela OR ginnastica OR tennistavolo) (Italia OR azzurr OR Mondiale OR Europeo OR Coppa) -"in diretta" -"oggi in tv" when:14d'),
        ("GN Motori", '("Formula 1" OR MotoGP OR Superbike OR Dakar OR WEC OR WRC) (Ferrari OR Ducati OR Bagnaia OR Leclerc OR Verstappen OR Hamilton OR Antonelli) -"in diretta" -"oggi in tv" when:7d'),
        ("GN Squadra-IT", '(pallanuoto OR pallamano OR "hockey su prato" OR "Serie A baseball" OR FIBS OR "Serie A Elite" OR URC OR Eurolega OR "Serie A basket" OR LBA OR SisalClub) (Italia OR azzurr OR Virtus OR Olimpia OR Benetton OR Zebre OR finale OR vittoria) -NBA -MLB -ACB -BSL -"diretta testuale" -"oggi in tv" when:14d'),
        ("GN Basket IT & Eurolega", '(site:pianetabasket.com OR site:basketinside.com OR site:legabasket.it) (LBA OR "Serie A" OR SisalClub OR Eurolega OR Virtus OR Olimpia OR Reyer OR Derthona) -NBA -ACB -BSL -"dettaglio gare" -"Team Lead" -"Video -" when:7d'),
    ]
    gn_urls = [(lbl, f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=it&gl=IT&ceid=IT:it") for lbl, q in gn_queries]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): src for src, u in rss_sport + gn_urls}
    done, _ = concurrent.futures.wait(futs, timeout=40)
    for fut in done:
        src = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_feed_src"], it["source"], it["_is_gn"] = src, (it["source"] or src), src.startswith("GN ")
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=14), now + timedelta(days=1)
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
        macro, sub = _classify_sport_news(title, f"{src_lbl} {full}", url=url, feed_hint=_RSS_FEED_CLASS_MAP.get(it.get("_feed_src", "")))
        if not macro:
            continue
        score = (0 if it.get("_is_gn") else 45) + (20 if len(desc_c) >= 60 else (10 if desc_c else 0)) + (15 if is_italia_news(full) else 0)
        candidates.append({
            "titolo": title, "riassunto": desc_c, "url": url, "fonte": src_lbl or "Sport News",
            "categoria": macro, "sotto_categoria": sub, "italia": is_italia_news(f"{full} {src_lbl}"),
            "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"), "ts": int(dt.timestamp()),
            "_score": score, "_toks": title_tokens(title), "_t_norm": re.sub(r"[^a-z0-9]", "", ascii_fold(title))[:56],
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    deduped, seen_u, seen_t, seen_toks = [], set(), set(), []
    for item in candidates:
        if item["url"] in seen_u or item["_t_norm"] in seen_t:
            continue
        if any(jaccard(item["_toks"], ot) >= 0.50 and abs(ots - item["ts"]) <= 4 * 86400 for ot, ots in seen_toks):
            continue
        seen_u.add(item["url"])
        seen_t.add(item["_t_norm"])
        seen_toks.append((item["_toks"], item["ts"]))
        deduped.append({k: v for k, v in item.items() if not k.startswith("_")})

    deduped.sort(key=lambda x: x["ts"], reverse=True)
    results = deduped[:80]
    enrich_missing_summaries(results, max_fetch=26)
    basket_only = [it for it in results if "Basket" in (it.get("sotto_categoria") or "")][:35]
    write_json_atomic(OUTPUT_NOTIZIE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    write_json_atomic(OUTPUT_BASKET_IT, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(basket_only), "notizie": basket_only})
    print(f"🏆 Salvate {len(results)} notizie sportive pulite in {OUTPUT_NOTIZIE}")
