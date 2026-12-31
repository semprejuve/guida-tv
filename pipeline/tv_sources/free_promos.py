# pipeline/tv_sources/free_promos.py
from __future__ import annotations

import asyncio
import html as html_lib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig, ChannelConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, Fixture, SourceReport
from pipeline.text_utils import extract_team_pair, norm_text_spaced

JP_TZ = ZoneInfo("Asia/Tokyo")

DAZN_FREE_REGIONS: dict[str, dict[str, Any]] = {
    "IT": {
        "country": "DAZN Free Italia",
        "channel": "DAZN App Gratis (IT)",
        "tz": "Europe/Rome",
        "link": "https://www.dazn.com/it-IT/home",
        "explore_urls": ["https://www.dazn.com/it-IT/home"],
    },
    "ES": {
        "country": "DAZN Free Spagna",
        "channel": "DAZN App Gratis (ES)",
        "tz": "Europe/Madrid",
        "link": "https://www.dazn.com/es-ES/home",
        "explore_urls": ["https://www.dazn.com/es-ES/home"],
    },
    "BE": {
        "country": "DAZN Free Belgio",
        "channel": "DAZN App Gratis (BE)",
        "tz": "Europe/Brussels",
        "link": "https://www.dazn.com/en-BE/home",
        "explore_urls": [
            "https://www.dazn.com/en-BE/home",
            "https://www.dazn.com/nl-BE/home",
            "https://www.dazn.com/fr-BE/home",
        ],
    },
    "DE": {
        "country": "DAZN Free Germania",
        "channel": "DAZN App Gratis (DE)",
        "tz": "Europe/Berlin",
        "link": "https://www.dazn.com/de-DE/home",
        "explore_urls": ["https://www.dazn.com/de-DE/home"],
    },
    "PT": {
        "country": "DAZN Free Portogallo",
        "channel": "DAZN App Gratis (PT)",
        "tz": "Europe/Lisbon",
        "link": "https://www.dazn.com/pt-PT/home",
        "explore_urls": ["https://www.dazn.com/pt-PT/home"],
    },
    "CA": {
        "country": "DAZN Free Canada",
        "channel": "DAZN App Gratis (CA)",
        "tz": "America/Toronto",
        "link": "https://www.dazn.com/en-CA/home",
        "explore_urls": [
            "https://www.dazn.com/en-CA/home",
            "https://www.dazn.com/en-CA/welcome",
        ],
    },
    "FR": {
        "country": "DAZN Free Francia",
        "channel": "DAZN App Gratis (FR)",
        "tz": "Europe/Paris",
        "link": "https://www.dazn.com/fr-FR/home",
        "explore_urls": ["https://www.dazn.com/fr-FR/home"],
    },
    "GB": {
        "country": "DAZN Free UK",
        "channel": "DAZN App Gratis (UK)",
        "tz": "Europe/London",
        "link": "https://www.dazn.com/en-GB/home",
        "explore_urls": ["https://www.dazn.com/en-GB/home"],
    },
    "JP": {
        "country": "DAZN Free Giappone",
        "channel": "DAZN App Gratis (JP)",
        "tz": "Asia/Tokyo",
        "link": "https://www.dazn.com/ja-JP/home",
        "explore_urls": ["https://www.dazn.com/ja-JP/home"],
    },
}

_JP_TEAM_MAP: list[tuple[str, str]] = [
    ("スポルティングCP", "Sporting Lisbona"),
    ("スポルティング", "Sporting"),
    ("ベンフィカ", "Benfica"),
    ("ポルト", "Porto"),
    ("ブラガ", "Braga"),
    ("インテル", "Inter"),
    ("ミラン", "Milan"),
    ("ユヴェントス", "Juventus"),
    ("ユベントス", "Juventus"),
    ("ナポリ", "Napoli"),
    ("ローマ", "Roma"),
    ("ラツィオ", "Lazio"),
    ("アタランタ", "Atalanta"),
    ("フィオレンティーナ", "Fiorentina"),
    ("ボローニャ", "Bologna"),
    ("トリノ", "Torino"),
    ("ウディネーゼ", "Udinese"),
    ("ジェノア", "Genoa"),
    ("カリアリ", "Cagliari"),
    ("サッスオーロ", "Sassuolo"),
    ("ヴェローナ", "Verona"),
    ("エラス・ヴェローナ", "Verona"),
    ("パルマ", "Parma"),
    ("コモ", "Como"),
    ("レッチェ", "Lecce"),
    ("エンポリ", "Empoli"),
    ("ヴェネツィア", "Venezia"),
    ("モンツァ", "Monza"),
    ("ピサ", "Pisa"),
    ("クレモネーゼ", "Cremonese"),
    ("パリ・サンジェルマン", "PSG"),
    ("パリSG", "PSG"),
    ("マルセイユ", "Marseille"),
    ("リヨン", "Lyon"),
    ("ル・マン", "Le Mans"),
    ("モナコ", "Monaco"),
    ("リール", "Lille"),
    ("ニース", "Nice"),
    ("ランス", "Lens"),
    ("レンヌ", "Rennes"),
    ("ストラスブール", "Strasbourg"),
    ("トゥールーズ", "Toulouse"),
    ("ナント", "Nantes"),
    ("ブレスト", "Brest"),
    ("オセール", "Auxerre"),
    ("アンジェ", "Angers"),
    ("ロリアン", "Lorient"),
    ("ヘンク", "Genk"),
    ("ヘント", "Gent"),
    ("アントワープ", "Antwerp"),
    ("ロンメル", "Lommel"),
    ("クルブ・ブルッヘ", "Club Brugge"),
    ("アンデルレヒト", "Anderlecht"),
    ("ユニオンSG", "Union SG"),
    ("レアル・マドリード", "Real Madrid"),
    ("レアル・ソシエダ", "Real Sociedad"),
    ("バルセロナ", "Barcelona"),
    ("アトレティコ", "Atletico Madrid"),
    ("セビージャ", "Sevilla"),
    ("バレンシア", "Valencia"),
    ("ビジャレアル", "Villarreal"),
    ("アスレティック", "Athletic"),
    ("ベティス", "Betis"),
    ("バイエルン", "Bayern"),
    ("ドルトムント", "Dortmund"),
    ("レバークーゼン", "Leverkusen"),
    ("ライプツィヒ", "RB Leipzig"),
    ("フランクフルト", "Frankfurt"),
    ("シュトゥットガルト", "Stuttgart"),
    ("アーセナル", "Arsenal"),
    ("リヴァプール", "Liverpool"),
    ("リバプール", "Liverpool"),
    ("マンチェスター・シティ", "Manchester City"),
    ("マンチェスター・ユナイテッド", "Manchester United"),
    ("チェルシー", "Chelsea"),
    ("トッテナム", "Tottenham"),
    ("アストン・ヴィラ", "Aston Villa"),
    ("ニューカッスル", "Newcastle"),
    ("ブライトン", "Brighton"),
    ("セリエA", "Serie A"),
    ("リーグ・アン", "Ligue 1"),
    ("ポルトガルリーグ", "Liga Portugal"),
    ("ベルギーリーグ", "Pro League"),
    ("ラ・リーガ", "LaLiga"),
    ("ブンデスリーガ", "Bundesliga"),
    ("プレミアリーグ", "Premier League"),
]

_FREE_RSS_SOURCES: list[tuple[str, str]] = [
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/it-IT/news (gratis OR gratuita OR "in chiaro" OR FreeZone OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/es-ES/news (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") when:10d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("PT", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/pt-PT/news (grátis OR gratis OR gratuito OR gratuitamente OR "Boxing Week") when:10d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/fr-BE/news (gratuit OR gratis OR free OR "FA Cup" OR "Lotto Super League") when:10d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/nl-BE/news (gratis OR free OR "FA Cup" OR "Lotto Super League") when:10d') + "&hl=nl&gl=BE&ceid=BE:nl"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/de-DE/news (gratis OR kostenlos OR "free") when:10d') + "&hl=de&gl=DE&ceid=DE:de"),
    ("FR", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/fr-FR/news (gratuit OR "en clair" OR free) when:10d') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ("GB", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/en-GB/news (free OR "free-to-air" OR "watch free") when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
    ("CA", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/en-CA/news (free OR "watch free" OR gratis OR Championship OR Bundesliga) when:10d') + "&hl=en-CA&gl=CA&ceid=CA:en"),
    ("JP", "https://news.google.com/rss/search?q=" + quote_plus('site:dazn.com/ja-JP/news ("DAZN Freemium" OR "フリーミアム" OR "無料配信予定" OR "無料") when:10d') + "&hl=ja&gl=JP&ceid=JP:ja"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "in chiaro" OR "modalità gratuita" OR freemium OR "B Free" OR "FreeZone") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('site:digital-news.it DAZN ("modalità gratuita" OR gratis OR "in chiaro" OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN ("Serie B" OR "Serie BKT") (gratis OR "in chiaro" OR gratuita OR "B Free") when:10d') + "&hl=it&gl=IT&ceid=IT:it"),
    ("IT", "https://www.digital-news.it/rss/"),
    ("IT", "https://www.sportintv.eu/feed/"),
    ("ES", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") (NBA OR "Premier League" OR "Liga Endesa" OR LaLiga OR NFL OR "Pro League") when:7d') + "&hl=es&gl=ES&ceid=ES:es"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR gratis OR free) ("FA Cup" OR "Coppa Italia" OR "DFB-Pokal" OR "Pro League" OR "Ligue 1" OR "Liga Portugal") when:7d') + "&hl=fr&gl=BE&ceid=BE:fr"),
    ("BE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR free) ("FA Cup" OR "Coppa Italia" OR "Pro League" OR "DFB-Pokal" OR "Ligue 1" OR "Liga Portugal") when:7d') + "&hl=nl&gl=BE&ceid=BE:nl"),
    ("DE", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR kostenlos OR "free-to-air") (Bundesliga OR NBA OR NFL OR "Champions League") when:7d') + "&hl=de&gl=DE&ceid=DE:de"),
    ("PT", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratis OR grátis OR gratuitamente OR "vê grátis" OR aberto) ("Premier League" OR "todos os jogos" OR LaLiga OR NBA OR NFL) when:10d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
    ("CA", "https://news.google.com/rss/search?q=" + quote_plus('DAZN Canada (free OR "watch free" OR gratis) (Bundesliga OR Championship OR "FA Cup" OR Millwall OR NCAA OR "college football" OR NFL) when:7d') + "&hl=en-CA&gl=CA&ceid=CA:en"),
    ("FR", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (gratuit OR "en clair" OR free) (Ligue OR NFL OR NBA OR Serie) when:7d') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ("GB", "https://news.google.com/rss/search?q=" + quote_plus('DAZN (free OR "free-to-air") (Serie OR NFL OR NBA OR boxing OR football) when:7d') + "&hl=en-GB&gl=GB&ceid=GB:en"),
    ("JP", "https://news.google.com/rss/search?q=" + quote_plus('DAZN ("フリーミアム" OR "無料配信" OR "無料ライブ配信") (セリエA OR リーグ・アン OR ポルトガル OR ベルギー OR Jリーグ) when:10d') + "&hl=ja&gl=JP&ceid=JP:ja"),
]

_SPECIAL_CHANNELS_RSS: list[tuple[str, str, str, str, str]] = [
    ("Italia", "Lega Volley Femminile (YouTube IT)", "https://news.google.com/rss/search?q=" + quote_plus('("Serie A1" OR "Lega Volley Femminile") (YouTube OR gratis OR "in chiaro") when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|gratis|in\s+chiaro", "free"),
    ("Italia", "Rai Sport", "https://news.google.com/rss/search?q=" + quote_plus('("Coppa Italia SuperLega" OR "SuperLega") ("Rai Sport" OR RaiSport) when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"rai\s*sport", "free"),
    ("Italia", "PallamanoTV", "https://news.google.com/rss/search?q=" + quote_plus('(PallamanoTV OR "Pallamano TV" OR FIGH) (diretta OR gratis OR YouTube) when:7d') + "&hl=it&gl=IT&ceid=IT:it", r"pallamano\s*tv|figh|diretta|youtube", "free"),
    ("Italia", "Corriere dello Sport TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('"Corriere dello Sport" (YouTube OR diretta OR Supercoppa) when:14d') + "&hl=it&gl=IT&ceid=IT:it", r"youtube|diretta|supercoppa", "free"),
    ("Italia", "Prime Video IT", "https://news.google.com/rss/search?q=" + quote_plus('"Prime Video" NBA (diretta OR orari OR streaming OR Timberwolves OR Nuggets OR Spurs OR Lakers OR Rockets OR Thunder OR Knicks OR Celtics OR Warriors OR Bucks) when:5d') + "&hl=it&gl=IT&ceid=IT:it", r"prime\s*video|amazon", "pay"),
    ("Spagna", "CayoTV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('(CayoTV OR "Cayo TV") NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cayo\s*tv|nfl", "free"),
    ("Spagna", "Cuatro", "https://news.google.com/rss/search?q=" + quote_plus('(Cuatro OR "Be Mad" OR Mediaset) NFL "en abierto" when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"cuatro|be\s*mad|nfl", "free"),
    ("Spagna", "Be Mad", "https://news.google.com/rss/search?q=" + quote_plus('"Be Mad" NFL when:10d') + "&hl=es&gl=ES&ceid=ES:es", r"be\s*mad|nfl", "free"),
    ("Portogallo", "LiveModeTV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('LiveModeTV (YouTube OR "Premier League" OR Champions OR grátis OR gratis) when:14d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150", r"livemode|youtube|premier|champions", "free"),
    ("Inghilterra", "Bundesliga (YouTube UK)", "https://news.google.com/rss/search?q=" + quote_plus('Bundesliga YouTube ("UK" OR Britain OR Friday) free when:10d') + "&hl=en-GB&gl=GB&ceid=GB:en", r"youtube|free|friday", "free"),
    ("Irlanda", "Bundesliga (YouTube IE)", "https://news.google.com/rss/search?q=" + quote_plus('Bundesliga YouTube (Ireland OR free OR Friday) when:10d') + "&hl=en-IE&gl=IE&ceid=IE:en", r"youtube|free|ireland|friday", "free"),
    ("USA", "Fandango at Home", "https://news.google.com/rss/search?q=" + quote_plus('"Fandango at Home" Bundesliga free when:14d') + "&hl=en-US&gl=US&ceid=US:en", r"fandango|bundesliga|free", "free"),
    ("USA", "Telemundo Deportes Ahora", "https://news.google.com/rss/search?q=" + quote_plus('"Telemundo Deportes Ahora" (Bundesliga OR "Premier League") when:14d') + "&hl=es-419&gl=US&ceid=US:es-419", r"telemundo|bundesliga|premier", "free"),
    ("Brasile", "GE TV (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('("GE TV" OR CazéTV OR CazeTV) NFL when:7d') + "&hl=pt-BR&gl=BR&ceid=BR:pt-419", r"ge\s*tv|nfl", "free"),
    ("Europa", "Eurovision Sport", "https://news.google.com/rss/search?q=" + quote_plus('"Eurovision Sport" (biathlon OR swimming OR athletics OR ski OR free OR live) when:10d') + "&hl=en-US&gl=US&ceid=US:en", r"eurovision\s*sport|biathlon|free|live", "free"),
    ("Giappone", "ABEMA", "https://news.google.com/rss/search?q=" + quote_plus('ABEMA (NFL OR "Sunday Night Football" OR "Serie A" OR "Jupiler" OR "Liga Portugal") when:14d') + "&hl=en-US&gl=US&ceid=US:en", r"abema|nfl|serie\s*a|jupiler|portugal", "free"),
    ("Indonesia", "GTV Sports (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('("GTV Sports" OR GTV) (Bundesliga OR "Shopee Cup") (live OR YouTube OR gratis) when:10d') + "&hl=id&gl=ID&ceid=ID:id", r"gtv|bundesliga|shopee|youtube|live|gratis", "free"),
    ("Indonesia", "ANTV", "https://news.google.com/rss/search?q=" + quote_plus('ANTV ("Serie A" OR "Liga Italia") (live OR "siaran langsung" OR jadwal) when:10d') + "&hl=id&gl=ID&ceid=ID:id", r"antv|serie\s*a|italia|siaran|jadwal", "free"),
    ("Indonesia", "iNews", "https://news.google.com/rss/search?q=" + quote_plus('iNews (Bundesliga OR "Nations League" OR "Shopee Cup") (live OR "siaran langsung" OR jadwal) when:10d') + "&hl=id&gl=ID&ceid=ID:id", r"inews|bundesliga|nations|siaran|jadwal", "free"),
    ("Indonesia", "Kompas TV", "https://news.google.com/rss/search?q=" + quote_plus('"Kompas TV" Eredivisie (live OR "siaran langsung" OR jadwal) when:10d') + "&hl=id&gl=ID&ceid=ID:id", r"kompas|eredivisie|siaran|jadwal", "free"),
    ("Pakistan", "Tamasha", "https://news.google.com/rss/search?q=" + quote_plus('Tamasha (Bundesliga OR cricket OR PSL OR squash OR "live free") when:10d') + "&hl=en-PK&gl=PK&ceid=PK:en", r"tamasha|bundesliga|cricket|live|free", "free"),
    ("Pakistan", "PTV Sports", "https://news.google.com/rss/search?q=" + quote_plus('"PTV Sports" live (cricket OR football OR hockey) when:10d') + "&hl=en-PK&gl=PK&ceid=PK:en", r"ptv\s*sports|live", "free"),
    ("Pakistan", "A Sports", "https://news.google.com/rss/search?q=" + quote_plus('"A Sports" live (cricket OR football OR Bundesliga) when:10d') + "&hl=en-PK&gl=PK&ceid=PK:en", r"a\s*sports|live", "free"),
    ("Bangladesh", "T Sports (YouTube)", "https://news.google.com/rss/search?q=" + quote_plus('"T Sports" YouTube live (cricket OR football OR BFL) when:10d') + "&hl=en-BD&gl=BD&ceid=BD:en", r"t\s*sports|youtube|live", "free"),
    ("Thailandia", "PPTV HD 36", "https://news.google.com/rss/search?q=" + quote_plus('"PPTV HD 36" (Bundesliga OR LaLiga OR "ถ่ายทอดสด") when:10d') + "&hl=th&gl=TH&ceid=TH:th", r"pptv|bundesliga|laliga|ถ่ายทอดสด", "free"),
    ("Singapore", "mewatch", "https://news.google.com/rss/search?q=" + quote_plus('mewatch (free OR live) ("ACL" OR "Shopee Cup" OR "Carabao" OR football) when:10d') + "&hl=en-SG&gl=SG&ceid=SG:en", r"mewatch|live|free", "free"),
    ("India", "DD Sports", "https://news.google.com/rss/search?q=" + quote_plus('"DD Sports" live (free OR WAVES OR cricket OR hockey OR football) when:10d') + "&hl=en-IN&gl=IN&ceid=IN:en", r"dd\s*sports|waves|live|free", "free"),
    ("Myanmar", "Bundesliga (YouTube MM)", "https://news.google.com/rss/search?q=" + quote_plus('Bundesliga YouTube Myanmar free when:14d') + "&hl=en-US&gl=US&ceid=US:en", r"bundesliga|myanmar|youtube|free", "free"),
    ("Kazakistan", "Qazsport", "https://news.google.com/rss/search?q=" + quote_plus('Qazsport (Champions OR Europa OR Conference OR NHL OR hockey OR live) when:10d') + "&hl=en-US&gl=US&ceid=US:en", r"qazsport|live|champions|europa|hockey", "free"),
    ("Tagikistan", "Varzish TV", "https://news.google.com/rss/search?q=" + quote_plus('"Varzish TV" (live OR football OR Champions OR Premier OR LaLiga) when:14d') + "&hl=en-US&gl=US&ceid=US:en", r"varzish|live|football", "free"),
]

_FREE_KW_RE = re.compile(
    r"\b(?:gratis|gr[áa]tis|gratuitamente|gratuit\w*|modalit[àa]\s+gratuit\w*|a\s+titolo\s+gratuito|"
    r"in\s+chiaro|en\s+abierto|ver\s+gratis|v[êe]\s+gr[áa]tis|b\s+free|aberto|app\s+gratis|"
    r"free\s+on\s+dazn|free\s+game\s+of\s+the\s+week|free-to-air|freemium|kostenlos|sin\s+coste|"
    r"senza\s+abbonamento|solo\s+registr\w*|siaran\s+langsung|\bfree\b)\b|無料|フリーミアム|ถ่ายทอดสด|ดูฟรี",
    re.I,
)
_FREE_NEG_RE = re.compile(
    r"\b(?:non\s+(?:è|sono)\s+gratis|no\s+(?:es|son)\s+gratis|n[ãa]o\s+(?:é|s[ãa]o)\s+gr[áa]tis|"
    r"solo\s+con\s+abbonamento|apenas\s+subscritores|solo\s+suscriptores|paid\s+only|niet\s+gratis)\b|有料のみ",
    re.I,
)
_WHOLE_SLATE_RE = re.compile(
    r"\b(?:todos\s+los\s+partidos|toda\s+la\s+jornada|todos\s+os\s+jogos|toda\s+a\s+jornada|"
    r"duas\s+jornadas\s+completas|dos\s+jornadas\s+completas|jornada\s+completa|"
    r"gratuitamente\s+todos|all\s+(?:matches|games|fixtures)|"
    r"tutt[ei]\s+(?:i\s+match|le\s+partite|gli\s+incontri))\b",
    re.I,
)
_FREE_RAIL_START_RE = re.compile(
    r"(?:free\s+on\s+dazn|gratis\s+su\s+dazn|gratis\s+en\s+dazn|ver\s+gratis|"
    r"v[êe]\s+gr[áa]tis|gr[áa]tis\s+na\s+dazn|gratuit\s+sur\s+dazn|"
    r"kostenlos\s+auf\s+dazn|b\s+free|freemium|無料で視聴|無料配信)",
    re.I,
)
_NEXT_RAIL_STOP_RE = re.compile(
    r'(?:"(?:title|railTitle)"\s*:\s*"(?:coming\s+up|live\s*[-–]|trending|highlights|replays|'
    r'shows|documentaries|originals|top\s+picks|schedule|jupiler\s+pro\s+league|nfl\s+game\s+pass|'
    r'boxing|all\s+sports|prossimamente|in\s+diretta\s+ora|en\s+directo|em\s+direto|a\s+seguir)"|'
    r'"id"\s*:\s*"Rail:)',
    re.I,
)

_COMP_KEYWORDS_FOR_SLATE: list[tuple[str, str, str]] = [
    ("NBA", "NBA", r"\bnba\b"),
    ("Football Americano", "NFL", r"\bnfl\b"),
    ("Calcio", "Premier League", r"\bpremier\s+league\b"),
    ("Calcio", "FA Cup", r"\bfa\s+cup\b"),
    ("Calcio", "LaLiga", r"\blaliga\b|\bla\s+liga\b"),
    ("Calcio", "Liga Portugal", r"\bliga\s+portugal\b"),
    ("Calcio", "Serie A", r"\bserie\s*a\b"),
    ("Calcio", "Serie BKT", r"\bserie\s*b\b"),
    ("Calcio", "Coppa Italia", r"\bcoppa\s+italia\b"),
    ("Basket", "Liga Endesa", r"\bliga\s+endesa\b|\bacb\b"),
    ("Pallavolo", "Serie A1 Femminile", r"\bserie\s*a1\b"),
    ("Pallavolo", "SuperLega", r"\bsuperlega\b"),
    ("Pallavolo", "Coppa Italia SuperLega", r"\bcoppa\s+italia\s+superlega\b"),
]

_STRUCTURAL_FREEMIUM: list[tuple[str, str, set[str]]] = [
    ("BE", "Calcio", {"FA Cup", "Coppa Italia", "Coppa di Germania", "Lotto Super League", "Women's Pro League"}),
]


def _normalize_multilang_text(txt: str) -> str:
    s = txt or ""
    for jp, lat in _JP_TEAM_MAP:
        if jp in s:
            s = s.replace(jp, f" {lat} ")
    return s


def _ensure_free_channel(cfg: AppConfig, region_code: str) -> ChannelConfig:
    meta = DAZN_FREE_REGIONS[region_code]
    ch = cfg.resolve_channel(meta["channel"], country=meta["country"])
    if ch:
        return ch
    return cfg.register_dynamic_channel(
        name=meta["channel"],
        country=meta["country"],
        tz=meta["tz"],
        tier="free",
        sport_only=True,
        link=meta["link"],
        xmltv_id=f"dazn_free:{region_code.lower()}",
    )


def _to_sighting(
    cfg: AppConfig,
    ch: ChannelConfig,
    dt_utc: datetime,
    sport: str,
    comp: str,
    title: str,
    raw_txt: str,
    source_kind: str = "api_trusted",
    tier: str = "free",
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    return BroadcastSighting(
        channel_id=ch.id,
        channel_name=ch.name,
        country=ch.country,
        tier=tier,
        sport_only=True,
        eurosport_strict=False,
        link=ch.link,
        start_utc=dt_utc,
        date_local=dt_loc.strftime("%Y-%m-%d"),
        time_local=dt_loc.strftime("%H:%M"),
        sport=sport,
        competition=comp,
        title=title,
        source_key="dazn_free_promos",
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_txt[:260],
        xmltv_previously_shown=False,
        has_live_flag=True,
        pair=extract_team_pair(title),
    )


def _team_match_tokens(fx: Fixture) -> list[tuple[str, str]]:
    h = norm_text_spaced(fx.home)
    a = norm_text_spaced(fx.away)
    out: list[tuple[str, str]] = []
    if len(h) >= 4 and len(a) >= 4:
        out.append((h, a))
    h_short = (
        h.replace("manchester ", "man ").replace("nottingham ", "")
        .replace(" city", "").replace(" town", "").replace(" united", "")
        .replace(" rovers", "").replace(" wanderers", "")
        .replace(" lisbona", "").replace(" cp", "").replace(" clube de portugal", "")
        .replace("tottenham", "spurs").replace("wolverhampton", "wolves")
        .replace("as ", "").replace("c d ", "").strip()
    )
    a_short = (
        a.replace("manchester ", "man ").replace("nottingham ", "")
        .replace(" city", "").replace(" town", "").replace(" united", "")
        .replace(" rovers", "").replace(" wanderers", "")
        .replace(" lisbona", "").replace(" cp", "").replace(" clube de portugal", "")
        .replace("tottenham", "spurs").replace("wolverhampton", "wolves")
        .replace("as ", "").replace("c d ", "").strip()
    )
    if len(h_short) >= 4 and len(a_short) >= 4 and (h_short, a_short) not in out:
        out.append((h_short, a_short))
    # Alias aggiuntivo per "Sporting CP" (DAZN BE scrive "Sporting CP - Santa Clara")
    if "sporting" in h:
        out.append(("sporting", a_short or a))
    if "sporting" in a:
        out.append((h_short or h, "sporting"))
    return out


def _pair_in_spaced_text(spaced_txt: str, fx_tokens: list[tuple[str, str]]) -> bool:
    for h_tok, a_tok in fx_tokens:
        if len(h_tok) < 3 or len(a_tok) < 3:
            continue
        if re.search(rf"\b{re.escape(h_tok)}\b", spaced_txt) and re.search(rf"\b{re.escape(a_tok)}\b", spaced_txt):
            return True
    return False


def _extract_free_rail_snippets(html: str) -> list[str]:
    """Estrae tutta la sezione SSR 'Free on DAZN' fino alla rail successiva (max 60KB)."""
    snippets: list[str] = []
    for m in _FREE_RAIL_START_RE.finditer(html):
        start_i = m.end()
        tail = html[start_i:min(len(html), start_i + 60000)]
        stop_m = _NEXT_RAIL_STOP_RE.search(tail)
        if stop_m and stop_m.start() > 200:
            tail = tail[:stop_m.start()]
        # 1) Estrae eventuali coppie JSON "title":"Home - Away" (es. carousel Contentful/Next.js)
        json_titles = re.findall(r'"(?:title|name|shortTitle|heading)"\s*:\s*"([^"]{5,120})"', tail)
        if json_titles:
            clean_j = " | ".join(html_lib.unescape(t) for t in json_titles if "image" not in t.lower() and "http" not in t.lower())
            if clean_j:
                snippets.append(f"Free on DAZN DAZN {clean_j}")
        # 2) Estrae anche il testo HTML visibile (per card renderizzate direttamente in DOM)
        vis = BeautifulSoup(tail[:30000], "html.parser").get_text(" ", strip=True)
        if vis:
            snippets.append(f"Free on DAZN DAZN {vis}")
    return snippets


def _extract_jp_schedule_sightings(cfg: AppConfig, ch: ChannelConfig, texts: list[str], seen_keys: set[tuple[str, str, str]], out: list[BroadcastSighting]) -> None:
    """Estrae righe esplicite tipo '12/30(水) 5:45 ... ベンフィカ vs スポルティングCP' in JST -> UTC."""
    ref_jp = cfg.now_local.astimezone(JP_TZ).date()
    row_re = re.compile(
        r"(\d{1,2})/(\d{1,2})\s*(?:\([^)]*\))?\s*(\d{1,2}):(\d{2})[^0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff]{0,8}(.{4,90}?)(?:vs\.?|対)(.{2,45})",
        re.I,
    )
    for raw in texts:
        norm_raw = _normalize_multilang_text(raw)
        for m in row_re.finditer(norm_raw):
            mo, dy, hh, mm = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
            if not (1 <= mo <= 12 and 1 <= dy <= 31 and 0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            yr = ref_jp.year + (1 if ref_jp.month == 12 and mo == 1 else (-1 if ref_jp.month == 1 and mo == 12 else 0))
            try:
                dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=JP_TZ).astimezone(timezone.utc)
            except ValueError:
                continue
            if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                continue
            left = re.split(r"[,|、。\n:]", m.group(5))[-1].strip(" -–—:・")
            right = re.split(r"[,|、。\n:：(（解説実況第]", m.group(6))[0].strip(" -–—:・")
            if not left or not right:
                continue
            if any(ord(c) > 0x3000 for c in left + right):
                continue
            title = f"{left} - {right}"
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
            if k not in seen_keys:
                seen_keys.add(k)
                out.append(_to_sighting(cfg, ch, dt_utc, "Calcio", "Calcio", title, raw, source_kind="api_trusted", tier="free"))


async def fetch_free_promos(
    client: AsyncHttpClient,
    cfg: AppConfig,
    fixtures: list[Fixture],
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    active_fx = [
        fx for fx in fixtures
        if not fx.excluded and cfg.window_start_utc <= fx.start_utc <= cfg.window_end_utc
    ]
    fx_tokens_map: dict[str, list[tuple[str, str]]] = {fx.id: _team_match_tokens(fx) for fx in active_fx}
    out: list[BroadcastSighting] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def _emit_ch(
        ch: ChannelConfig,
        dt_utc: datetime,
        sport: str,
        comp: str,
        title: str,
        raw: str,
        kind: str = "api_trusted",
        tier: str | None = None,
    ) -> None:
        k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
        if k not in seen_keys:
            seen_keys.add(k)
            out.append(_to_sighting(cfg, ch, dt_utc, sport, comp, title, raw, source_kind=kind, tier=tier or ch.tier))

    def _emit(region_code: str, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted") -> None:
        _emit_ch(_ensure_free_channel(cfg, region_code), dt_utc, sport, comp, title, raw, kind, tier="free")

    for fx in active_fx:
        for reg_code, sp_req, comps_req in _STRUCTURAL_FREEMIUM:
            if fx.sport == sp_req and fx.competition in comps_req:
                _emit(reg_code, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "DAZN Freemium Cup")
        if fx.sport == "Pallavolo" and fx.competition == "Serie A1 Femminile":
            ch_mondo = cfg.resolve_channel("Lega Volley Femminile (YouTube Mondo)", country="Italia")
            if ch_mondo:
                _emit_ch(ch_mondo, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", "LVF YouTube Mondo (free)", tier="free")

    async def _fetch_rss(region: str, url: str, require_dazn: bool = True, kw_re: re.Pattern[str] = _FREE_KW_RE) -> tuple[str, list[str]]:
        xml_txt = await client.get_text(url, timeout=8.0)
        texts: list[str] = []
        if xml_txt and ("<item>" in xml_txt or "<entry>" in xml_txt):
            try:
                root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
                for it in root.iter():
                    tag = it.tag.split("}", 1)[-1].lower()
                    if tag not in ("item", "entry"):
                        continue
                    tit = html_lib.unescape(it.findtext("title") or "")
                    desc = html_lib.unescape(it.findtext("description") or it.findtext("summary") or "")
                    clean = BeautifulSoup(f"{tit} {desc}", "html.parser").get_text(" ", strip=True)
                    if require_dazn and "dazn" not in clean.lower():
                        continue
                    if kw_re.search(clean) and not _FREE_NEG_RE.search(clean):
                        texts.append(clean)
            except ET.ParseError:
                pass
        return region, texts

    async def _fetch_dazn_home(region: str, url: str) -> tuple[str, list[str]]:
        html = await client.get_text(url, timeout=10.0, impersonate=True)
        if not html:
            return region, []
        return region, _extract_free_rail_snippets(html)

    home_tasks = [
        _fetch_dazn_home(r, u)
        for r, meta in DAZN_FREE_REGIONS.items()
        for u in meta["explore_urls"]
    ]
    rss_res, home_res, spec_res = await asyncio.gather(
        asyncio.gather(*(_fetch_rss(r, u) for r, u in _FREE_RSS_SOURCES), return_exceptions=True),
        asyncio.gather(*home_tasks, return_exceptions=True),
        asyncio.gather(*(
            _fetch_rss(f"{country}|{ch_name}|{tier_s}", u, require_dazn=False, kw_re=re.compile(pat, re.I))
            for country, ch_name, u, pat, tier_s in _SPECIAL_CHANNELS_RSS
        ), return_exceptions=True),
    )

    by_region_texts: dict[str, list[str]] = {}
    for res in list(rss_res) + list(home_res):
        if isinstance(res, tuple):
            reg, txts = res
            by_region_texts.setdefault(reg, []).extend(txts)

    for reg, texts in by_region_texts.items():
        if reg == "JP":
            _extract_jp_schedule_sightings(cfg, _ensure_free_channel(cfg, "JP"), texts, seen_keys, out)
        for txt in texts:
            norm_txt = _normalize_multilang_text(txt) if reg == "JP" else txt
            spaced_txt = norm_text_spaced(norm_txt)
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)

            if reg == "JP":
                continue

            for sent in re.split(r"[.!?\n]+", txt):
                sent_low = sent.lower()
                if not _FREE_KW_RE.search(sent_low) or _FREE_NEG_RE.search(sent_low):
                    continue
                if "dazn" not in txt.lower():
                    continue
                if not _WHOLE_SLATE_RE.search(sent_low):
                    continue
                for sp_name, comp_name, comp_re in _COMP_KEYWORDS_FOR_SLATE:
                    if re.search(comp_re, sent_low):
                        for fx in active_fx:
                            if fx.sport == sp_name and fx.competition == comp_name:
                                _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", sent)

    for res in spec_res:
        if not isinstance(res, tuple):
            continue
        key, txts = res
        country, ch_name, tier_s = key.split("|", 2)
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch:
            continue
        for txt in txts:
            spaced_txt = norm_text_spaced(_normalize_multilang_text(txt))
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit_ch(ch, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt, kind="editorial", tier=tier_s)

    return out, SourceReport(
        key="dazn_free_promos",
        kind="tv_source",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
    )
