import re
from urllib.parse import quote_plus

from extra.common import FREE_PROG_KW_RE, NOT_FREE_TV_RE, run_gn_news_section

OUTPUT_FILE = "asia_free.json"

_REAL_SPORT_RE = re.compile(
    r"(?:\b(?:sepakbola|sepak\s*bola|liga\s+italia|serie\s*a|bundesliga|premier\s+league|liga\s+inggris|"
    r"champions\s+league|europa\s+league|laliga|eredivisie|bri\s+super\s+league|shopee\s*cup|afc\s+champions|"
    r"proliga|livoli|voli|volley|football|soccer|cricket|psl|bbl|ipl|t20|odi|test\s+match|badminton|squash|"
    r"hockey|nhl|nba|nfl|mlb|kbo|epl|acl\b|carabao|bfl|fifa|f1|motogp|olimpiad|asian\s+games|sport)\b|"
    r"サッカー|野球|バスケ|駅伝|フィギュア|バレー|テニス|ラグビー|フットサル|選手権|축구|야구|농구|배구|올림픽|ฟุตบอล|แบดมินตัน|มวย)",
    re.I,
)

_ASIA_JUNK_RE = re.compile(
    r"(?:\b(?:tvri\s+news|shuttle\s+bus|bus\s+navetta|bts\b|konser|concert|sertipikat|tanah|bedah\s+rumah|"
    r"angkutan\s+motor|mudik|makan\s+gratis|ruas\s+tol|pendidikan|mahasiswa|sunatan|circoncisione|asdp|logistik|"
    r"countdown\s+celebration|drama|드라마|ドラマ|放送大賞|방송대상|award|scholarship|tuition|itmo|"
    r"golden\s+card|biglietto|황금\s*카드|평생\s*무료|ticket|tickets|the\s+scottish\s+sun|celtic\s+vs\s+motherwell|"
    r"free\s+bets?|free\s+press\s+journal|killed|injured|uccis[eioa]|ferit[eioa]|lightning|fulmine|tragic|tragich[eia]?|dead|death|accident|crash)\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)


def aggiorna():
    queries = [
        ("🇮🇩 Indonesia Free", "https://news.google.com/rss/search?q=" + quote_plus('(ANTV OR GTV OR "GTV Sports" OR iNews OR RCTI OR Indosiar OR Moji OR "TVRI Sport") ("Serie A" OR Bundesliga OR "Liga Inggris" OR "Shopee Cup" OR "BRI Super League" OR "AFC Champions" OR Livoli OR Proliga OR voli OR sepakbola) ("siaran langsung" OR gratis OR "live streaming") -BTS -mudik -makan -tol -sunatan -beasiswa when:14d') + "&hl=id&gl=ID&ceid=ID:id", "Free Indonesia"),
        ("🇮🇳 India Free", "https://news.google.com/rss/search?q=" + quote_plus('(ZEE5 OR "DD Sports" OR "WAVES OTT") (Serie A OR Bundesliga OR cricket OR hockey OR football OR badminton OR tennis) (free OR live) -"free bets" -odds -killed -lightning when:21d') + "&hl=en-IN&gl=IN&ceid=IN:en", "ZEE5 / DD Sports"),
        ("🇵🇰 Pakistan Free", "https://news.google.com/rss/search?q=" + quote_plus('(Tamasha OR tapmad OR "PTV Sports" OR "A Sports") (Bundesliga OR cricket OR PSL OR squash OR football OR hockey) (free OR live) -"free bets" -bet -sbk -odds -Scottish -killed -lightning when:14d') + "&hl=en-PK&gl=PK&ceid=PK:en", "Free Pakistan"),
        ("🇧🇩 Bangladesh Free", "https://news.google.com/rss/search?q=" + quote_plus('("T Sports" OR "T Sports Football") (cricket OR football OR BFL OR BPL) (YouTube OR free OR live) -"free bets" when:14d') + "&hl=en-BD&gl=BD&ceid=BD:en", "T Sports (BD)"),
        ("🇹🇭 Thailandia Free", "https://news.google.com/rss/search?q=" + quote_plus('("PPTV HD 36" OR "Thairath TV") (Bundesliga OR LaLiga OR football OR volleyball OR "ฟุตบอล") ("ถ่ายทอดสด" OR "ดูฟรี") -countdown -concert when:14d') + "&hl=th&gl=TH&ceid=TH:th", "PPTV / Thairath (TH)"),
        ("🇸🇬🇲🇾 SG / MY Free", "https://news.google.com/rss/search?q=" + quote_plus('(mewatch OR "Sukan RTM" OR "RTM Klik") (ACL OR "Shopee Cup" OR Carabao OR football OR badminton) (free OR live) -"free bets" when:14d') + "&hl=en-SG&gl=SG&ceid=SG:en", "mewatch / RTM"),
        ("🇰🇷 Corea Free", "https://news.google.com/rss/search?q=" + quote_plus('("네이버 스포츠" OR "치지직" OR JTBC OR SBS OR KBS) (무료 OR "무료 중계") (축구 OR 야구 OR 농구 OR 배구 OR EPL OR KBO) -티켓 -시상식 -방송대상 when:14d') + "&hl=ko&gl=KR&ceid=KR:ko", "Free Corea"),
        ("🇯🇵 TVer JP", "https://news.google.com/rss/search?q=" + quote_plus('TVer (無料配信 OR ライブ配信) (サッカー OR 野球 OR バスケ OR 駅伝 OR フィギュア OR ラグビー) -ドラマ -予告 -ハイライト when:14d') + "&hl=ja&gl=JP&ceid=JP:ja", "TVer (JP)"),
        ("🇰🇿🇹🇯 Asia Centrale", "https://news.google.com/rss/search?q=" + quote_plus('(Qazsport OR "Varzish TV") (Champions OR Europa OR Conference OR NHL OR hockey OR football OR futsal) (live OR free) -"free bets" when:21d') + "&hl=en-US&gl=US&ceid=US:en", "Qazsport / Varzish"),
    ]
    run_gn_news_section(
        label="🌏 Asia Free",
        output_file=OUTPUT_FILE,
        queries=queries,
        sport_re=_REAL_SPORT_RE,
        kw_re=FREE_PROG_KW_RE,
        block_re=_ASIA_JUNK_RE,
        days=21,
        max_items=40,
        enrich_max=25,
        sim_thr=0.45,
    )
