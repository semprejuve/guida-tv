import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "youtube_free.json"

_SPORT_RE = re.compile(
    r"\b(?:caz[ée]\s*tv|canal\s*goat|xsports|ge\s*tv|sportynet|rom[áa]rio\s*tv|jovem\s*pan|canal\s+do\s+benja|"
    r"tnt\s+sports|espn\s+brasil|cayo\s*tv|livemode\s*tv|bundesliga|lega\s+volley|pallamano\s*tv|"
    r"corriere\s+dello\s+sport|t\s*sports|gtv\s*sports|channel\s*eye|fiba|cbc\s+sports|sportsnet|"
    r"nfl|serie\s*[ab]|laliga|hypermotion|saudi|champions|cricket|volley|basket|football|soccer|futebol)\b",
    re.I,
)

_YT_FIX_RE = re.compile(
    r"(?:\b(?:free[- ]scoring|without\s+cable|senza\s+cavo|goal\s+chart|classifica\s+dei\s+gol)\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)


def aggiorna():
    queries = [
        ("🇧🇷 Brasile YT", "https://news.google.com/rss/search?q=" + quote_plus('(CazéTV OR "Canal GOAT" OR Xsports OR "GE TV" OR SportyNet OR "Romário TV" OR "Canal do Benja") ("ao vivo" OR grátis OR YouTube OR "transmissão") -disneyplus when:14d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419", "YouTube Brasile"),
        ("🇧🇷 TNT / ESPN BR YT", "https://news.google.com/rss/search?q=" + quote_plus('("TNT Sports" OR "ESPN Brasil" OR "Jovem Pan Esportes") YouTube ("ao vivo" OR grátis OR Champions OR "Serie A" OR "Liga Portugal") when:14d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419", "TNT/ESPN BR (YT)"),
        ("🇪🇸 CayoTV ES", "https://news.google.com/rss/search?q=" + quote_plus('CayoTV (NFL OR Hypermotion OR "Primera Federación" OR YouTube OR gratis OR directo) when:30d') + "&hl=es&gl=ES&ceid=ES:es", "CayoTV (YouTube)"),
        ("🇵🇹 LiveModeTV PT", "https://news.google.com/rss/search?q=" + quote_plus('LiveModeTV OR "LiveMode TV" (grátis OR YouTube OR futebol OR direto) when:30d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150", "LiveModeTV (YouTube)"),
        ("🇩🇪 Bundesliga YT", "https://news.google.com/rss/search?q=" + quote_plus('Bundesliga intitle:YouTube (free OR live OR UK OR Ireland OR Myanmar OR "2. Bundesliga") -CazeTV -"CazéTV" -"without cable" -"free-scoring" -fubo when:21d') + "&hl=en-GB&gl=GB&ceid=GB:en", "Bundesliga (YouTube)"),
        ("🇮🇹 Italia YT", "https://news.google.com/rss/search?q=" + quote_plus('("Lega Volley Femminile" OR "Corriere dello Sport" OR PallamanoTV) YouTube (diretta OR gratis OR streaming OR esclusiva) when:21d') + "&hl=it&gl=IT&ceid=IT:it", "YouTube Italia"),
        ("🌏 Asia YT", "https://news.google.com/rss/search?q=" + quote_plus('("T Sports" OR "GTV Sports" OR "Channel Eye") YouTube (live OR free) (cricket OR football OR sports) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "YouTube Asia"),
        ("🌍 FIBA / CBC / CA YT", "https://news.google.com/rss/search?q=" + quote_plus('(FIBA OR "CBC Sports" OR Sportsnet) intitle:YouTube ("free live" OR live OR free) (basketball OR curling OR hockey OR football) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "YouTube Sport Global"),
    ]
    run_gn_news_section(
        label="▶️ YouTube Free",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=_YT_FIX_RE,
        days=25,
        max_items=45,
        enrich_max=25,
        sim_thr=0.45,
    )
