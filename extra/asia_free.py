import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "asia_free.json"

_SPORT_RE = re.compile(
    r"(?:\b(?:zee5|dd\s*sports|waves|prasar\s+bharati|antv|gtv|inews|kompas\s*tv|rcti|indosiar|moji|tvri|"
    r"tamasha|tapmad|ptv\s*sports|a\s*sports|t\s*sports|channel\s*eye|pptv|thairath|mewatch|sukan\s*rtm|rtm|"
    r"naver|chzzk|jtbc|sbs|kbs|viutv|hoy\s*tv|rthk|tver|qazsport|varzish|"
    r"serie\s*a|bundesliga|premier\s+league|laliga|eredivisie|champions|europa|cricket|psl|hockey|nhl|"
    r"football|soccer|badminton|squash|shopee\s*cup|acl\b|carabao|kbo|epl)\b|"
    r"ถ่ายทอดสด|ดูฟรี|무료|無料)",
    re.I,
)


def aggiorna():
    queries = [
        ("🇮🇳 India Free", "https://news.google.com/rss/search?q=" + quote_plus('(ZEE5 ("Serie A" OR Bundesliga OR free OR "no subscription") OR "DD Sports" OR "WAVES OTT" OR "Prasar Bharati") (free OR live OR cricket OR hockey OR football) when:21d') + "&hl=en-IN&gl=IN&ceid=IN:en", "ZEE5 / DD Sports"),
        ("🇮🇩 Indonesia Free", "https://news.google.com/rss/search?q=" + quote_plus('(ANTV OR GTV OR "GTV Sports" OR iNews OR "Kompas TV" OR RCTI OR Indosiar OR Moji OR TVRI) ("Serie A" OR Bundesliga OR Eredivisie OR "Shopee Cup" OR "siaran langsung" OR gratis OR "live YouTube") when:14d') + "&hl=id&gl=ID&ceid=ID:id", "Free Indonesia"),
        ("🇵🇰 Pakistan Free", "https://news.google.com/rss/search?q=" + quote_plus('(Tamasha OR tapmad OR "PTV Sports" OR "A Sports") (Bundesliga OR cricket OR PSL OR squash OR football OR free OR live) when:14d') + "&hl=en-PK&gl=PK&ceid=PK:en", "Free Pakistan"),
        ("🇧🇩 Bangladesh Free", "https://news.google.com/rss/search?q=" + quote_plus('("T Sports" OR "T Sports Football") (YouTube OR free OR live) (cricket OR football OR BFL) when:14d') + "&hl=en-BD&gl=BD&ceid=BD:en", "T Sports (BD)"),
        ("🇱🇰 Sri Lanka Free", "https://news.google.com/rss/search?q=" + quote_plus('("Channel Eye" Rupavahini) (live OR free OR cricket OR football OR sports) when:30d') + "&hl=en-US&gl=US&ceid=US:en", "Channel Eye (LK)"),
        ("🇹🇭 Thailandia Free", "https://news.google.com/rss/search?q=" + quote_plus('("PPTV HD 36" OR "Thairath TV") (Bundesliga OR LaLiga OR "ถ่ายทอดสด" OR "ดูฟรี") when:14d') + "&hl=th&gl=TH&ceid=TH:th", "PPTV / Thairath (TH)"),
        ("🇸🇬🇲🇾 SG / MY Free", "https://news.google.com/rss/search?q=" + quote_plus('(mewatch OR "Sukan RTM" OR "RTM Klik") (free OR live) (ACL OR "Shopee Cup" OR Carabao OR football OR badminton) when:14d') + "&hl=en-SG&gl=SG&ceid=SG:en", "mewatch / RTM"),
        ("🇰🇷 Corea Free", "https://news.google.com/rss/search?q=" + quote_plus('("네이버 스포츠" OR "치지직" OR JTBC OR SBS OR KBS) (무료 OR "무료 중계") (축구 OR 야구 OR 농구 OR 올림픽 OR EPL OR KBO) when:14d') + "&hl=ko&gl=KR&ceid=KR:ko", "Free Corea"),
        ("🇭🇰 Hong Kong Free", "https://news.google.com/rss/search?q=" + quote_plus('(ViuTV OR "HOY TV" OR "RTHK 32") (free OR live) (football OR basketball OR sports OR Premier OR NBA) when:21d') + "&hl=en-HK&gl=HK&ceid=HK:en", "Free Hong Kong"),
        ("🇯🇵 TVer JP", "https://news.google.com/rss/search?q=" + quote_plus('TVer (無料 OR 無料配信 OR ライブ配信) (スポーツ OR サッカー OR 野球 OR バスケ OR 駅伝 OR フィギュア) when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "TVer (JP)"),
        ("🇰🇿🇹🇯 Asia Centrale", "https://news.google.com/rss/search?q=" + quote_plus('(Qazsport OR "Varzish TV") (Champions OR Europa OR Conference OR NHL OR hockey OR football OR live OR free) when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Qazsport / Varzish"),
    ]
    run_gn_news_section(
        label="🌏 Asia Free",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=NOT_FREE_TV_RE,
        days=21,
        max_items=65,
        enrich_max=14,
    )
