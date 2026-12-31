import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "youtube_free.json"

_SPORT_RE = re.compile(
    r"\b(?:caz[ée]\s*tv|canal\s*goat|xsports|ge\s*tv|sportynet|rom[áa]rio\s*tv|jovem\s*pan|canal\s+do\s+benja|"
    r"tnt\s+sports|espn\s+brasil|cayo\s*tv|livemode\s*tv|bundesliga|lega\s+volley|pallamano\s*tv|"
    r"corriere\s+dello\s+sport|t\s*sports|gtv\s*sports|channel\s*eye|fiba|cbc\s+sports|sportsnet|"
    r"channel\s*4\s*sport|s4c\s*chwaraeon|sp[óo]rt\s*tg4|"
    r"nfl|nba|nhl|mlb|serie\s*[ab]|laliga|hypermotion|saudi|champions|liga\s+portugal|bundesliga|"
    r"cricket|volley|v[ôo]lei|pallavolo|basket|basquete|nbb|eurolega|handebol|pallamano|futsal|"
    r"t[êe]nis|tennis|f1|formula\s*1|motogp|ciclismo|cycling|rugby|curling|hockey|boxe|ufc|olimp\w*|"
    r"football|soccer|futebol)\b",
    re.I,
)

# Accetta annunci gratis/ao vivo + accordi di trasmissione/novità sui canali YouTube
_YT_KEEP_RE = re.compile(
    r"(?:" + FREE_PROG_KW_RE.pattern + r"|"
    r"\b(?:transmite|transmitir|transmiss[aã]o|exibe|exibir|direitos|novidade|acordo|exclusiv\w*|emite|diretta\s+youtube|in\s+chiaro)\b)",
    re.I,
)

# Blocca le liste ripetitive quotidiane generiche ("jogos de hoje: onde assistir futebol ao vivo")
_YT_FIX_RE = re.compile(
    r"(?:\b(?:free[- ]scoring|without\s+cable|senza\s+cavo|goal\s+chart|classifica\s+dei\s+gol|"
    r"jogos\s+de\s+hoje|jogos\s+hoje|partidas\s+de\s+hoje|futebol\s+ao\s+vivo\s+hoje|agenda\s+do\s+dia|"
    r"confira\s+os\s+jogos|le\s+partite\s+di\s+oggi|partite\s+di\s+calcio\s+in\s+diretta\s+oggi)\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)


def aggiorna():
    queries = [
        # --- BRASILE YT: Multi-sport & accordi (NO liste giornaliere "jogos de hoje") ---
        (
            "🇧🇷 Brasile YT • Sport Vari",
            "https://news.google.com/rss/search?q="
            + quote_plus(
                '(CazéTV OR "Canal GOAT" OR Xsports OR "GE TV" OR SportyNet OR "Romário TV" OR "Canal do Benja") '
                '(NFL OR NBA OR vôlei OR basquete OR NBB OR tênis OR F1 OR MotoGP OR ciclismo OR handebol OR futsal OR boxe OR UFC OR "Serie A" OR Champions OR Bundesliga) '
                '("ao vivo" OR grátis OR YouTube OR transmite OR direitos OR transmissão) '
                '-"jogos de hoje" -"jogos hoje" -"partidas de hoje" -disneyplus when:18d'
            )
            + "&hl=pt-BR&gl=BR&ceid=BR:pt-419",
            "YouTube Brasile",
        ),
        (
            "🇧🇷 Brasile YT • Novità Canali",
            "https://news.google.com/rss/search?q="
            + quote_plus(
                '(CazéTV OR "Canal GOAT" OR Xsports OR "GE TV" OR SportyNet) '
                '(direitos OR acordo OR transmite OR novidade OR temporada OR programação OR "novo canal") '
                'YouTube -"jogos de hoje" -"jogos hoje" -disneyplus when:21d'
            )
            + "&hl=pt-BR&gl=BR&ceid=BR:pt-419",
            "YouTube Brasile",
        ),
        (
            "🇧🇷 TNT / ESPN BR YT",
            "https://news.google.com/rss/search?q="
            + quote_plus(
                '("TNT Sports" OR "ESPN Brasil" OR "Jovem Pan Esportes") YouTube '
                '(Champions OR "Serie A" OR "Liga Portugal" OR NBA OR NFL OR vôlei OR basquete OR transmite OR direitos) '
                '-"jogos de hoje" -"jogos hoje" -"partidas de hoje" when:18d'
            )
            + "&hl=pt-BR&gl=BR&ceid=BR:pt-419",
            "TNT/ESPN BR (YT)",
        ),
        # --- ALTRI CANALI YOUTUBE FREE DAL TUO CONFIG ---
        (
            "🇪🇸 CayoTV ES",
            "https://news.google.com/rss/search?q="
            + quote_plus('CayoTV (NFL OR Hypermotion OR "Primera Federación" OR YouTube OR gratis OR directo) when:30d')
            + "&hl=es&gl=ES&ceid=ES:es",
            "CayoTV (YouTube)",
        ),
        (
            "🇵🇹 LiveModeTV PT",
            "https://news.google.com/rss/search?q="
            + quote_plus('LiveModeTV OR "LiveMode TV" (grátis OR YouTube OR futebol OR direto) when:30d')
            + "&hl=pt-PT&gl=PT&ceid=PT:pt-150",
            "LiveModeTV (YouTube)",
        ),
        (
            "🇩🇪 Bundesliga YT",
            "https://news.google.com/rss/search?q="
            + quote_plus('Bundesliga intitle:YouTube (free OR live OR UK OR Ireland OR Myanmar OR "2. Bundesliga") -CazeTV -"CazéTV" -"without cable" -"free-scoring" -fubo when:21d')
            + "&hl=en-GB&gl=GB&ceid=GB:en",
            "Bundesliga (YouTube)",
        ),
        (
            "🇮🇹 Italia YT",
            "https://news.google.com/rss/search?q="
            + quote_plus('("Lega Volley Femminile" OR "Corriere dello Sport" OR PallamanoTV) YouTube (diretta OR gratis OR streaming OR esclusiva) when:21d')
            + "&hl=it&gl=IT&ceid=IT:it",
            "YouTube Italia",
        ),
        (
            "🇬🇧🇮🇪 UK / IE YT",
            "https://news.google.com/rss/search?q="
            + quote_plus('("Channel 4 Sport" OR "S4C Chwaraeon" OR "Spórt TG4") YouTube (live OR free OR stream OR highlights OR rugby OR football OR GAA) when:25d')
            + "&hl=en-GB&gl=GB&ceid=GB:en",
            "YouTube UK/IE",
        ),
        (
            "🌏 Asia YT",
            "https://news.google.com/rss/search?q="
            + quote_plus('("T Sports" OR "GTV Sports" OR "Channel Eye") YouTube (live OR free) (cricket OR football OR sports) when:21d')
            + "&hl=en-US&gl=US&ceid=US:en",
            "YouTube Asia",
        ),
        (
            "🌍 FIBA / CBC / CA YT",
            "https://news.google.com/rss/search?q="
            + quote_plus('(FIBA OR "CBC Sports" OR Sportsnet) intitle:YouTube ("free live" OR live OR free) (basketball OR curling OR hockey OR football) when:21d')
            + "&hl=en-US&gl=US&ceid=US:en",
            "YouTube Sport Global",
        ),
    ]
    run_gn_news_section(
        label="▶️ YouTube Free",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_SPORT_RE,
        kw_re=_YT_KEEP_RE,
        block_re=_YT_FIX_RE,
        days=25,
        max_items=45,
        enrich_max=25,
        sim_thr=0.45,
    )
