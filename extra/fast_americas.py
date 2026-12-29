import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "fast_americas.json"

_SPORT_RE = re.compile(
    r"\b(?:golazo|yahoo\s+sports\s+network|yahoosports|roku\s+sports?|pluto\s*tv|plex\b|tubi\b|"
    r"telemundo\s+deportes\s+ahora|fandango\s+at\s+home|destination\s+calcio|bein\s+sports?\s+xtra|"
    r"fifa\+|mercado\s+play|xumo|sling\s+freestream|fast\s+channel|"
    r"nfl|nba|mlb|nhl|liga\s+mx|concacaf|serie\s*a|premier\s+league|champions|soccer|football|g\s+league|formula\s*e)\b",
    re.I,
)


def aggiorna():
    queries = [
        ("🇺🇸 Golazo / Yahoo / Roku", "https://news.google.com/rss/search?q=" + quote_plus('("CBS Sports Golazo" OR "Yahoo Sports Network" OR "Roku Sports Channel") (free OR live OR FAST OR streaming OR schedule) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "FAST Nord America"),
        ("🇺🇸 Pluto / Plex / Tubi", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR Tubi OR Plex OR Xumo OR "Sling Freestream") (sports OR NFL OR soccer OR "FAST channel") (free OR live OR launch) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Pluto / Plex / Tubi"),
        ("🇺🇸 Telemundo / beIN / FIFA+", "https://news.google.com/rss/search?q=" + quote_plus('("Telemundo Deportes Ahora" OR "beIN SPORTS XTRA" OR "Fandango at Home" OR "Destination Calcio" OR "FIFA+") (free OR live OR streaming OR FAST) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "FAST Calcio & Altro"),
        ("🇲🇽 FOX en Tubi MX", "https://news.google.com/rss/search?q=" + quote_plus('(Tubi ("FOX" OR "FOX Deportes" OR "Liga MX" OR NFL OR Premier OR Concacaf)) (gratis OR vivo OR México OR Mexico OR streaming) when:21d') + "&hl=es-419&gl=MX&ceid=MX:es-419", "FOX (Tubi MX)"),
        ("🌎 FAST LatAm", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR "Mercado Play" OR "beIN SPORTS XTRA" OR "Telemundo Deportes Ahora") (deportes OR fútbol OR futbol OR vivo OR gratis) when:21d') + "&hl=es-419&gl=AR&ceid=AR:es-419", "FAST Sud/Centro AM"),
    ]
    run_gn_news_section(
        label="📺 FAST Americhe",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=NOT_FREE_TV_RE,
        days=21,
        max_items=55,
        enrich_max=14,
    )
