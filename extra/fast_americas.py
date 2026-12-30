import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "fast_americas.json"

# SOLO veri sport/leghe! Rimosso "pluto", "tubi", "plex", "roku" da sport_re!
_REAL_SPORT_RE = re.compile(
    r"\b(?:nfl|nba|mlb|nhl|mls|nwsl|wnba|ncaa|ufc|mma|boxing|f1|formula\s*e|nascar|indycar|"
    r"liga\s+mx|concacaf|serie\s*a|premier\s+league|champions\s+league|europa\s+league|libertadores|"
    r"soccer|football|f[úu]tbol|baloncesto|basketball|baseball|hockey|golazo|yahoo\s+sports\s+network|"
    r"telemundo\s+deportes|bein\s+sports?\s+xtra|roku\s+sports|g\s+league|sports?\s+channel|fast\s+channel|"
    r"deportes|sports?\s+live|man\s+city\s+24/7|fifa\+)\b",
    re.I,
)

_MOVIE_JUNK_RE = re.compile(
    r"(?:\b(?:movie|movies|film|pel[íi]cula|series?|clash\s+of\s+the\s+titans|furia\s+de\s+titanes|"
    r"knock\s+knock|statham|working\s+man|jackie\s+chan|nicolas\s+cage|gyllenhaal|condorito|"
    r"ender['’]?s\s+game|homefront|besides\s+roku|not\s+roku|horror|thriller|comedy|sci-?fi|action\s+film)\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)


def aggiorna():
    extra_rss = [
        ("🇺🇸 Cord Cutters Sport", "https://www.cordcuttersnews.com/feed/", "FAST Nord America"),
    ]
    queries = [
        ("🇺🇸 Golazo / Yahoo / Roku", "https://news.google.com/rss/search?q=" + quote_plus('("CBS Sports Golazo" OR "Yahoo Sports Network" OR "Roku Sports Channel") (free OR live OR soccer OR NFL OR NBA OR MLB OR "G League" OR "Formula E") when:21d') + "&hl=en-US&gl=US&ceid=US:en", "FAST Nord America"),
        ("🇺🇸 Pluto / Plex / Tubi Sport", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR Tubi OR Plex OR Xumo OR "Sling Freestream") (NFL OR NBA OR soccer OR UFC OR "FAST channel" OR "Man City" OR "sports channel") (free OR live OR launch) -movie -film -leaving -arrives when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Pluto / Plex / Tubi"),
        ("🇺🇸 Telemundo / beIN / FIFA+", "https://news.google.com/rss/search?q=" + quote_plus('("Telemundo Deportes Ahora" OR "beIN SPORTS XTRA" OR "Fandango at Home" OR "Destination Calcio" OR "FIFA+") (soccer OR football OR NFL OR live OR free) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "FAST Calcio & Altro"),
        ("🇲🇽 FOX en Tubi MX", "https://news.google.com/rss/search?q=" + quote_plus('Tubi (FOX OR "Liga MX" OR NFL OR "Premier League" OR Concacaf) (gratis OR vivo OR streaming OR México) when:21d') + "&hl=es-419&gl=MX&ceid=MX:es-419", "FOX (Tubi MX)"),
        ("🌎 FAST LatAm", "https://news.google.com/rss/search?q=" + quote_plus('("Pluto TV" OR "Mercado Play" OR "beIN SPORTS XTRA") (deportes OR fútbol OR futbol OR UFC OR Liga MX) (gratis OR vivo) -película -cine when:21d') + "&hl=es-419&gl=AR&ceid=AR:es-419", "FAST Sud/Centro AM"),
    ]
    run_gn_news_section(
        label="📺 FAST Americhe",
        output_file=OUTPUT_FILE,
        queries=queries,
        extra_rss=extra_rss,
        sport_re=_REAL_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=_MOVIE_JUNK_RE,
        days=21,
        max_items=40,
        enrich_max=25,
        sim_thr=0.45,
    )
