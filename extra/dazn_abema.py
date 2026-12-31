import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "dazn_abema.json"

_SPORT_RE = re.compile(
    r"(?:\b(?:dazn|abema|premier\s+league|liga\s+endesa|acb\b|laliga|serie\s*[ab]|bundesliga|ligue\s*1|lnb\b|"
    r"eredivisie|champions\s+league|europa\s+league|conference\s+league|fa\s+cup|championship|millwall|jupiler|pro\s+league|lotto\s+super\s+league|liga\s+portugal|dfb-?pokal|coppa\s+italia|"
    r"nba|nfl|nhl|mlb|formula\s*1|f1\b|motogp|darts|volley|superlega|boxing|boxe|ufc|tennis|golf|rugby|"
    r"handball|cricket|basketball|football|soccer|f[úu]tbol|futebol|baloncesto|cl[áa]sico|freemium)\b|"
    r"プレミア|ブンデス|ラ・リーガ|セリエA|バスケ|野球|サッカー|無料|放送|配信|NFL|MLB)",
    re.I,
)

_DAZN_JUNK_RE = re.compile(
    r"(?:\b(?:come\s+risparmiare|codici?\s+promozional|t[ée]l[ée]charger\s+dazn|probemonat|prezzi\s+e\s+come|dem[óo]crata)\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)


def aggiorna():
    queries = [
        ("🇮🇹 DAZN IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR gratuito) ("Serie A" OR "Serie B" OR Volley OR "A1" OR LaLiga OR NFL OR "Liga Portugal" OR boxe) -retesport -"come risparmiare" when:14d') + "&hl=it&gl=IT&ceid=IT:it", "DAZN App Gratis (IT)"),
        ("🇪🇸 DAZN ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "en abierto" OR gratuito) ("Liga Endesa" OR ACB OR "Premier League" OR NBA OR NFL OR "Serie A" OR Bundesliga OR Clásico) -precio when:14d') + "&hl=es&gl=ES&ceid=ES:es", "DAZN App Gratis (ES)"),
        ("🇵🇹 DAZN PT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (grátis OR gratis OR aberto) ("Premier League" OR Bundesliga OR LaLiga OR "Liga Endesa" OR NFL OR NBA OR "Serie A") when:14d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150", "DAZN App Gratis (PT)"),
        ("🇧🇪 DAZN BE", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN (gratuit OR "en clair" OR gratis OR freemium)) (Belgique OR België OR Belgium OR "FA Cup" OR "Ligue 1" OR "Liga Portugal" OR "Lotto Super League" OR "Pro League" OR "DFB-Pokal" OR "Coppa Italia" OR Anderlecht OR Leuven) when:30d') + "&hl=fr&gl=BE&ceid=BE:fr", "DAZN App Gratis (BE)"),
        ("🇧🇪 DAZN BE", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN (gratis OR vrij OR freemium)) (België OR "FA Cup" OR "Ligue 1" OR "Liga Portugal" OR "Lotto Super League" OR "Pro League" OR Anderlecht OR Leuven OR "DFB-Pokal") when:30d') + "&hl=nl&gl=BE&ceid=BE:nl", "DAZN App Gratis (BE)"),
        ("🇧🇪 DAZN BE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/fr-BE OR site:dazn.com/nl-BE OR site:sporza.be OR site:dhnet.be DAZN (gratuit OR gratis OR "FA Cup" OR "Ligue 1" OR "Liga Portugal") when:30d') + "&hl=fr&gl=BE&ceid=BE:fr", "DAZN App Gratis (BE)"),
        ("🇩🇪 DAZN DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (kostenlos OR gratis) (Bundesliga OR Champions OR NBA OR NFL OR Darts OR "Serie A" OR LaLiga) -Probemonat when:14d') + "&hl=de&gl=DE&ceid=DE:de", "DAZN App Gratis (DE)"),
        ("🇫🇷 DAZN FR", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR gratuitement OR "en clair") ("Ligue 1" OR "Serie A" OR Betclic OR LNB OR NFL OR NBA OR boxe) -Télécharger when:14d') + "&hl=fr&gl=FR&ceid=FR:fr", "DAZN Free FR"),
        ("🇬🇧 DAZN UK", "https://news.google.com/rss/search?q=" + quote_plus('DAZN ("free to watch" OR "for free" OR "free to stream") ("FA Cup" OR "National League" OR boxing OR NFL OR FIFA) -steady -promo when:14d') + "&hl=en-GB&gl=GB&ceid=GB:en", "DAZN Free UK"),
        ("🇨🇦 DAZN CA", "https://news.google.com/rss/search?q=" + quote_plus('(DAZN ("for free" OR "free on DAZN" OR freemium OR "free to watch")) (Canada OR Canadian OR Bundesliga OR Championship OR Millwall OR "FA Cup" OR "Champions League" OR "Europa League" OR NFL) -España -México -Demócrata when:30d') + "&hl=en-CA&gl=CA&ceid=CA:en", "DAZN App Gratis (CA)"),
        ("🇨🇦 DAZN CA", "https://news.google.com/rss/search?q=" + quote_plus('(site:dazn.com/en-CA OR site:dazn.com/fr-CA) (free OR gratuit OR freemium OR Bundesliga OR Championship OR "FA Cup") when:30d') + "&hl=en-CA&gl=CA&ceid=CA:en", "DAZN App Gratis (CA)"),
        ("🇯🇵 DAZN JP", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (無料 OR 無料配信 OR フリーミアム) (サッカー OR プレミア OR セリエA OR ポルトガル OR リーグ・アン OR ベルギー OR ラ・リーガ OR ブンデス OR 野球 OR F1 OR NFL OR バスケ) when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "DAZN App Gratis (JP)"),
        ("🇯🇵 ABEMA JP", "https://news.google.com/rss/search?q=" + quote_plus('ABEMA (無料 OR 無料生中継 OR 無料配信) (NFL OR MLB OR プレミア OR ブンデス OR ラ・リーガ OR サッカー OR 格闘 OR F1 OR NBA) when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "ABEMA (JP)"),
    ]
    run_gn_news_section(
        label="⚡ DAZN + ABEMA",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=_DAZN_JUNK_RE,
        days=30,
        max_items=50,
        enrich_max=25,
        sim_thr=0.40,
    )
