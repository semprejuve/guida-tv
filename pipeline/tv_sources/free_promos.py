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
    "IT": {"country": "DAZN Free Italia", "channel": "DAZN App Gratis (IT)", "tz": "Europe/Rome", "link": "https://www.dazn.com/it-IT/home", "explore_urls": ["https://www.dazn.com/it-IT/home"]},
    "ES": {"country": "DAZN Free Spagna", "channel": "DAZN App Gratis (ES)", "tz": "Europe/Madrid", "link": "https://www.dazn.com/es-ES/home", "explore_urls": ["https://www.dazn.com/es-ES/home"]},
    "BE": {"country": "DAZN Free Belgio", "channel": "DAZN App Gratis (BE)", "tz": "Europe/Brussels", "link": "https://www.dazn.com/en-BE/home", "explore_urls": ["https://www.dazn.com/en-BE/home", "https://www.dazn.com/nl-BE/home", "https://www.dazn.com/fr-BE/home"]},
    "DE": {"country": "DAZN Free Germania", "channel": "DAZN App Gratis (DE)", "tz": "Europe/Berlin", "link": "https://www.dazn.com/de-DE/home", "explore_urls": ["https://www.dazn.com/de-DE/home"]},
    "PT": {"country": "DAZN Free Portogallo", "channel": "DAZN App Gratis (PT)", "tz": "Europe/Lisbon", "link": "https://www.dazn.com/pt-PT/home", "explore_urls": ["https://www.dazn.com/pt-PT/home"]},
    "CA": {"country": "DAZN Free Canada", "channel": "DAZN App Gratis (CA)", "tz": "America/Toronto", "link": "https://www.dazn.com/en-CA/home", "explore_urls": ["https://www.dazn.com/en-CA/home", "https://www.dazn.com/en-CA/welcome"]},
    "FR": {"country": "DAZN Free Francia", "channel": "DAZN App Gratis (FR)", "tz": "Europe/Paris", "link": "https://www.dazn.com/fr-FR/home", "explore_urls": ["https://www.dazn.com/fr-FR/home"]},
    "JP": {"country": "DAZN Free Giappone", "channel": "DAZN App Gratis (JP)", "tz": "Asia/Tokyo", "link": "https://www.dazn.com/ja-JP/home", "explore_urls": ["https://www.dazn.com/ja-JP/home"]},
}

_JP_TEAM_MAP: list[tuple[str, str]] = [
    ("スポルティングCP", "Sporting Lisbona"), ("スポルティング", "Sporting"), ("ベンフィカ", "Benfica"),
    ("ポルト", "Porto"), ("ブラガ", "Braga"), ("インテル", "Inter"), ("ミラン", "Milan"),
    ("ユヴェントス", "Juventus"), ("ユベントス", "Juventus"), ("ナポリ", "Napoli"), ("ローマ", "Roma"),
    ("ラツィオ", "Lazio"), ("アタランタ", "Atalanta"), ("フィオレンティーナ", "Fiorentina"),
    ("ボローニャ", "Bologna"), ("トリノ", "Torino"), ("ウディネーゼ", "Udinese"), ("ジェノア", "Genoa"),
    ("カリアリ", "Cagliari"), ("サッスオーロ", "Sassuolo"), ("ヴェローナ", "Verona"),
    ("エラス・ヴェローナ", "Verona"), ("パルマ", "Parma"), ("コモ", "Como"), ("レッチェ", "Lecce"),
    ("エンポリ", "Empoli"), ("ヴェネツィア", "Venezia"), ("モンツァ", "Monza"), ("ピサ", "Pisa"),
    ("クレモネーゼ", "Cremonese"), ("パリ・サンジェルマン", "PSG"), ("パリSG", "PSG"),
    ("マルセイユ", "Marseille"), ("リヨン", "Lyon"), ("ル・マン", "Le Mans"), ("モナコ", "Monaco"),
    ("リール", "Lille"), ("ニース", "Nice"), ("ランス", "Lens"), ("レンヌ", "Rennes"),
    ("ストラスブール", "Strasbourg"), ("トゥールーズ", "Toulouse"), ("ナント", "Nantes"),
    ("ブレスト", "Brest"), ("オセール", "Auxerre"), ("アンジェ", "Angers"), ("ロリアン", "Lorient"),
    ("ヘンク", "Genk"), ("ヘント", "Gent"), ("アントワープ", "Antwerp"), ("ロンメル", "Lommel"),
    ("クルブ・ブルッヘ", "Club Brugge"), ("アンデルレヒト", "Anderlecht"), ("ユニオンSG", "Union SG"),
    ("レアル・マドリード", "Real Madrid"), ("レアル・ソシエダ", "Real Sociedad"),
    ("バルセロナ", "Barcelona"), ("アトレティコ", "Atletico Madrid"), ("セビージャ", "Sevilla"),
    ("バレンシア", "Valencia"), ("ビジャレアル", "Villarreal"), ("アスレティック", "Athletic"),
    ("ベティス", "Betis"), ("バイエルン", "Bayern"), ("ドルトムント", "Dortmund"),
    ("レバークーゼン", "Leverkusen"), ("ライプツィヒ", "RB Leipzig"), ("フランクフルト", "Frankfurt"),
    ("シュトゥットガルト", "Stuttgart"), ("アーセナル", "Arsenal"), ("リヴァプール", "Liverpool"),
    ("リバプール", "Liverpool"), ("マンチェスター・シティ", "Manchester City"),
    ("マンチェスター・ユナイテッド", "Manchester United"), ("チェルシー", "Chelsea"),
    ("トッテナム", "Tottenham"), ("アストン・ヴィラ", "Aston Villa"), ("ニューカッスル", "Newcastle"),
    ("ブライトン", "Brighton"), ("セリエA", "Serie A"), ("リーグ・アン", "Ligue 1"),
    ("ポルトガルリーグ", "Liga Portugal"), ("ベルギーリーグ", "Pro League"),
    ("ラ・リーガ", "LaLiga"), ("ブンデスリーガ", "Bundesliga"), ("プレミアリーグ", "Premier League"),
]


def _gn(q: str, hl: str = "en-US", gl: str = "US", ceid: str = "US:en") -> str:
    return f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={hl}&gl={gl}&ceid={ceid}"


_FREE_RSS_SOURCES: list[tuple[str, str]] = [
    ("IT", _gn('site:dazn.com/it-IT/news (gratis OR gratuita OR "in chiaro" OR FreeZone OR "B Free") when:10d', "it", "IT", "IT:it")),
    ("ES", _gn('site:dazn.com/es-ES/news (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") when:10d', "es", "ES", "ES:es")),
    ("PT", _gn('site:dazn.com/pt-PT/news (grátis OR gratis OR gratuito OR gratuitamente OR "Boxing Week") when:10d', "pt-PT", "PT", "PT:pt-150")),
    ("BE", _gn('site:dazn.com/fr-BE/news (gratuit OR gratis OR free OR "FA Cup" OR "Lotto Super League") when:10d', "fr", "BE", "BE:fr")),
    ("BE", _gn('site:dazn.com/nl-BE/news (gratis OR free OR "FA Cup" OR "Lotto Super League") when:10d', "nl", "BE", "BE:nl")),
    ("DE", _gn('site:dazn.com/de-DE/news (gratis OR kostenlos OR "free") when:10d', "de", "DE", "DE:de")),
    ("FR", _gn('site:dazn.com/fr-FR/news (gratuit OR "en clair" OR free) when:10d', "fr", "FR", "FR:fr")),
    ("CA", _gn('site:dazn.com/en-CA/news (free OR "watch free" OR gratis OR Championship OR Bundesliga) when:10d', "en-CA", "CA", "CA:en")),
    ("JP", _gn('site:dazn.com/ja-JP/news ("DAZN Freemium" OR "フリーミアム" OR "無料配信予定" OR "無料") when:10d', "ja", "JP", "JP:ja")),
    ("IT", _gn('DAZN (gratis OR "in chiaro" OR "modalità gratuita" OR freemium OR "B Free" OR "FreeZone") when:10d', "it", "IT", "IT:it")),
    ("IT", _gn('DAZN (gratis OR "modalità gratuita" OR "in chiaro") (darts OR freccette OR PDC OR SuperLega OR Volley) when:10d', "it", "IT", "IT:it")),
    ("IT", _gn('site:digital-news.it DAZN ("modalità gratuita" OR gratis OR "in chiaro" OR "B Free") when:10d', "it", "IT", "IT:it")),
    ("IT", _gn('DAZN ("Serie B" OR "Serie BKT") (gratis OR "in chiaro" OR gratuita OR "B Free") when:10d', "it", "IT", "IT:it")),
    ("IT", "https://www.digital-news.it/rss/"),
    ("IT", "https://www.sportintv.eu/feed/"),
    ("ES", _gn('DAZN (gratis OR "ver gratis" OR "en abierto" OR "App Gratis") (NBA OR "Premier League" OR "Liga Endesa" OR LaLiga OR NFL OR "Pro League") when:7d', "es", "ES", "ES:es")),
    ("BE", _gn('DAZN (gratuit OR gratis OR free) ("FA Cup" OR "Coppa Italia" OR "DFB-Pokal" OR "Pro League" OR "Ligue 1" OR "Liga Portugal") when:7d', "fr", "BE", "BE:fr")),
    ("BE", _gn('DAZN (gratis OR free) ("FA Cup" OR "Coppa Italia" OR "Pro League" OR "DFB-Pokal" OR "Ligue 1" OR "Liga Portugal") when:7d', "nl", "BE", "BE:nl")),
    ("DE", _gn('DAZN (gratis OR kostenlos OR "free-to-air") (Bundesliga OR NBA OR NFL OR "Champions League") when:7d', "de", "DE", "DE:de")),
    ("PT", _gn('DAZN (gratis OR grátis OR gratuitamente OR "vê grátis" OR aberto) ("Premier League" OR "todos os jogos" OR LaLiga OR NBA OR NFL) when:10d', "pt-PT", "PT", "PT:pt-150")),
    ("CA", _gn('DAZN Canada (free OR "watch free" OR gratis) (Bundesliga OR Championship OR "FA Cup" OR Millwall OR NCAA OR "college football" OR NFL) when:7d', "en-CA", "CA", "CA:en")),
    ("FR", _gn('DAZN (gratuit OR "en clair" OR free) (Ligue OR NFL OR NBA OR Serie) when:7d', "fr", "FR", "FR:fr")),
    ("JP", _gn('DAZN ("フリーミアム" OR "無料配信" OR "無料ライブ配信") (セリエA OR リーグ・アン OR ポルトガル OR ベルギー OR Jリーグ) when:10d', "ja", "JP", "JP:ja")),
]

_SPECIAL_CHANNELS_RSS: list[tuple[str, str, str, str, str]] = [
    ("Italia", "LBA TV", _gn('"LBA TV" (gratis OR gratuita OR "in chiaro" OR free OR "a titolo gratuito") when:10d', "it", "IT", "IT:it"), r"lba\s*tv|gratis|in\s+chiaro|gratuit", "free"),
    ("Italia", "Lega Volley Femminile (YouTube IT)", _gn('("Serie A1" OR "Lega Volley Femminile") (YouTube OR gratis OR "in chiaro") when:7d', "it", "IT", "IT:it"), r"youtube|gratis|in\s+chiaro", "free"),
    ("Italia", "VBTV", _gn('("SuperLega" OR "Serie A1" OR "CEV Champions League" OR "Coppa Italia") (VBTV OR "Volleyball World") when:7d', "it", "IT", "IT:it"), r"vbtv|volleyball\s*world|superlega|serie\s*a1|cev", "pay"),
    ("Italia", "DAZN IT", _gn('("SuperLega" OR "Serie A1" OR "CEV Champions League") DAZN (diretta OR orari OR streaming) when:7d', "it", "IT", "IT:it"), r"dazn|superlega|serie\s*a1|cev", "pay"),
    ("Italia", "Sky Sport Arena", _gn('("CEV Champions League" OR "Champions League") volley ("Sky Sport") when:7d', "it", "IT", "IT:it"), r"sky\s*sport|cev|volley", "pay"),
    ("Italia", "Rai Sport", _gn('("Coppa Italia SuperLega" OR "SuperLega" OR "Serie A1") ("Rai Sport" OR RaiSport) when:7d', "it", "IT", "IT:it"), r"rai\s*sport", "free"),
    ("Italia", "PallamanoTV", _gn('(PallamanoTV OR "Pallamano TV" OR FIGH) (diretta OR gratis OR YouTube) when:7d', "it", "IT", "IT:it"), r"pallamano\s*tv|figh|diretta|youtube", "free"),
    ("Italia", "Corriere dello Sport TV (YouTube)", _gn('"Corriere dello Sport" (YouTube OR diretta OR Supercoppa) when:14d', "it", "IT", "IT:it"), r"youtube|diretta|supercoppa", "free"),
    ("Italia", "FISG TV", _gn('"FISG TV" OR "fisg.tv" (diretta OR streaming OR hockey) when:10d', "it", "IT", "IT:it"), r"fisg|hockey|diretta", "free"),
    ("Italia", "20 Mediaset", _gn('"20 Mediaset" OR "Canale 20" (diretta OR "Coppa Italia" OR calcio) when:7d', "it", "IT", "IT:it"), r"20\s*mediaset|canale\s*20|diretta", "free"),
    ("Italia", "Prime Video IT", _gn('"Prime Video" NBA (diretta OR orari OR streaming OR Timberwolves OR Nuggets OR Spurs OR Lakers OR Rockets OR Thunder OR Knicks OR Celtics OR Warriors OR Bucks) when:5d', "it", "IT", "IT:it"), r"prime\s*video|amazon", "pay"),
    ("Francia", "beIN SPORTS 1 FR", _gn('"beIN Sports" (NBA OR Euroleague OR Euroligue) (direct OR "ce soir" OR programme) when:5d', "fr", "FR", "FR:fr"), r"bein\s*sports|nba|euroligue|direct", "pay"),
    ("Francia", "Canal+ Sport", _gn('"Canal+" "Top 14" (direct OR programme OR "ce week-end") when:7d', "fr", "FR", "FR:fr"), r"canal\+|top\s*14|direct", "pay"),
    ("Francia", "Sport en France", _gn('"Sport en France" (direct OR live OR basket OR volley OR hockey) when:10d', "fr", "FR", "FR:fr"), r"sport\s*en\s*france|direct|live", "free"),
    ("Francia", "L'Équipe Live", _gn('"L\'Équipe Live" OR "L\'Equipe live" (direct OR biathlon OR ski OR foot) when:7d', "fr", "FR", "FR:fr"), r"l'[ée]quipe\s*live|direct", "free"),
    ("Spagna", "CayoTV (YouTube)", _gn('(CayoTV OR "Cayo TV") NFL when:10d', "es", "ES", "ES:es"), r"cayo\s*tv|nfl", "free"),
    ("Spagna", "GolStadium", _gn('GolStadium (gratis OR directo OR LaLiga OR "Liga F") when:10d', "es", "ES", "ES:es"), r"golstadium|directo|gratis", "free"),
    ("Spagna", "Cuatro", _gn('(Cuatro OR "Be Mad" OR Mediaset) NFL "en abierto" when:10d', "es", "ES", "ES:es"), r"cuatro|be\s*mad|nfl", "free"),
    ("Spagna", "Be Mad", _gn('"Be Mad" NFL when:10d', "es", "ES", "ES:es"), r"be\s*mad|nfl", "free"),
    ("Portogallo", "LiveModeTV (YouTube)", _gn('LiveModeTV (YouTube OR "Premier League" OR Champions OR grátis OR gratis) when:14d', "pt-PT", "PT", "PT:pt-150"), r"livemode|youtube|premier|champions", "free"),
    ("Germania", "DAZN Darts (Pluto TV)", _gn('"DAZN Darts" ("Pluto TV" OR kostenlos OR live OR WM) when:10d', "de", "DE", "DE:de"), r"dazn\s*darts|pluto|live", "free"),
    ("Svizzera", "Swiss Sport TV", _gn('"Swiss Sport TV" OR "swiss-sport.tv" (live OR stream OR volley) when:10d', "de", "CH", "CH:de"), r"swiss\s*sport|live|stream", "free"),
    ("Inghilterra", "Bundesliga (YouTube UK)", _gn('Bundesliga YouTube ("UK" OR Britain OR Friday) free when:10d', "en-GB", "GB", "GB:en"), r"youtube|free|friday", "free"),
    ("Inghilterra", "Channel 4 Sport (YouTube)", _gn('"Channel 4 Sport" YouTube (live OR free OR AFCON OR CAF) when:10d', "en-GB", "GB", "GB:en"), r"channel\s*4|youtube|live|free", "free"),
    ("Inghilterra", "BBC Alba", _gn('"BBC Alba" (live OR SPFL OR rugby OR SWPL) when:10d', "en-GB", "GB", "GB:en"), r"bbc\s*alba|live", "free"),
    ("Irlanda", "Bundesliga (YouTube IE)", _gn('Bundesliga YouTube (Ireland OR free OR Friday) when:10d', "en-IE", "IE", "IE:en"), r"youtube|free|ireland|friday", "free"),
    ("Irlanda", "Spórt TG4 (YouTube)", _gn('"Spórt TG4" OR "Sport TG4" (YouTube OR live OR GAA OR rugby) when:10d', "en-IE", "IE", "IE:en"), r"tg4|youtube|live|gaa", "free"),
    ("Rep. Ceca", "Prima SPORT", _gn('"Prima SPORT" OR "prima+" (živě OR fotbal OR hokej OR Superliga OR Ekstraklasa) when:10d', "cs", "CZ", "CZ:cs"), r"prima\s*sport|prima\+|živě", "free"),
    ("Lituania", "LRT Plius", _gn('"LRT Plius" (tiesiogiai OR krepšinis OR futbolas OR biatlonas) when:10d', "lt", "LT", "LT:lt"), r"lrt\s*plius|tiesiogiai", "free"),
    ("Turchia", "TRT 1", _gn('"TRT 1" (canlı OR Şampiyonlar OR Avrupa OR Konferans OR UEFA) when:7d', "tr", "TR", "TR:tr"), r"trt\s*1|canl[ıi]|uefa", "free"),
    ("Turchia", "HT Spor", _gn('"HT Spor" (canlı OR maç OR kupa OR basketbol OR football) when:7d', "tr", "TR", "TR:tr"), r"ht\s*spor|canl[ıi]|ma[çc]", "free"),
    ("Turchia", "TV8,5", _gn('"TV8,5" OR "TV8.5" (canlı OR maç OR boks OR UEFA) when:7d', "tr", "TR", "TR:tr"), r"tv\s*8[,.]5|canl[ıi]", "free"),
    ("Azerbaigian", "İdman TV", _gn('"İdman TV" OR "Idman TV" (canlı OR Premier OR LaLiga OR Bundesliga) when:7d'), r"idman|[iİ]dman|premier|laliga|bundesliga", "free"),
    ("Azerbaigian", "CBC Sport", _gn('"CBC Sport" (canlı OR live OR football OR basketball) when:7d'), r"cbc\s*sport|live", "free"),
    ("Georgia", "1TV Sport", _gn('"1TV Sport" OR "First Channel Sport" Georgia (live OR football OR basketball) when:10d'), r"1tv|first\s*channel|live", "free"),
    ("Russia", "Match TV", _gn('"Match TV" OR "Матч ТВ" (RPL OR live OR прямая) when:7d'), r"match\s*tv|матч\s*тв|live", "free"),
    ("Ucraina", "Suspilne Sport", _gn('"Suspilne Sport" OR "Суспільне Спорт" (live OR biathlon OR athletics OR наживо) when:7d'), r"suspilne|суспільне|live", "free"),
    ("Arabia Saudita", "Thmanyah", _gn('Thmanyah ("Saudi Pro League" OR live OR free OR Al Nassr OR Al Hilal OR Al Ittihad) when:10d'), r"thmanyah|saudi|live|free", "free"),
    ("USA", "Fandango at Home", _gn('"Fandango at Home" Bundesliga free when:14d'), r"fandango|bundesliga|free", "free"),
    ("USA", "Telemundo Deportes Ahora", _gn('"Telemundo Deportes Ahora" (Bundesliga OR "Premier League") when:14d', "es-419", "US", "US:es-419"), r"telemundo|bundesliga|premier", "free"),
    ("USA", "NWSL+", _gn('"NWSL+" OR "NWSL Plus" (live OR free OR watch) when:10d'), r"nwsl|live|free", "free"),
    ("USA", "Ski & Snowboard World Cup", _gn('"Ski & Snowboard World Cup" (FIS OR live OR free OR Plex OR Roku) when:14d'), r"ski|snowboard|world\s*cup|live", "free"),
    ("Canada", "CBC Sports", _gn('"CBC Sports" (live OR free OR FIS OR skiing) when:10d', "en-CA", "CA", "CA:en"), r"cbc\s*sports|live|free", "free"),
    ("Messico", "Azteca Deportes", _gn('"Azteca Deportes" OR "Azteca 7" (en vivo OR Liga MX OR box OR gratis) when:7d', "es-419", "MX", "MX:es-419"), r"azteca|vivo|liga\s*mx", "free"),
    ("Brasile", "GE TV (YouTube)", _gn('("GE TV" OR CazéTV OR CazeTV) NFL when:7d', "pt-BR", "BR", "BR:pt-419"), r"ge\s*tv|nfl", "free"),
    ("Brasile", "TV Globo", _gn('"TV Globo" OR Globoplay (ao vivo OR F1 OR Brasileirão OR Copa) when:7d', "pt-BR", "BR", "BR:pt-419"), r"globo|ao\s*vivo", "free"),
    ("Brasile", "SBT", _gn('("SBT" OR "+SBT") ("ao vivo" OR Sul-Americana OR Champions) when:7d', "pt-BR", "BR", "BR:pt-419"), r"sbt|ao\s*vivo", "free"),
    ("Brasile", "Record", _gn('("Record" OR PlayPlus) ("ao vivo" OR Brasileirão OR Paulistão) when:7d', "pt-BR", "BR", "BR:pt-419"), r"record|playplus|ao\s*vivo", "free"),
    ("Australia", "7plus", _gn('"7plus" (live OR free OR AFL OR cricket OR rugby OR NFL) when:7d', "en-AU", "AU", "AU:en"), r"7plus|live|free", "free"),
    ("Australia", "SBS On Demand", _gn('"SBS On Demand" (live OR free OR cycling OR football) when:7d', "en-AU", "AU", "AU:en"), r"sbs|live|free", "free"),
    ("Australia", "9Gem", _gn('"9Gem" OR "9Now" (live OR free OR tennis OR rugby) when:7d', "en-AU", "AU", "AU:en"), r"9gem|9now|live|free", "free"),
    ("Nuova Zelanda", "ThreeNow", _gn('"ThreeNow" OR "Sky Open" NZ (live OR free OR rugby OR league) when:10d', "en-NZ", "NZ", "NZ:en"), r"threenow|sky\s*open|live|free", "free"),
    ("Fiji", "VITI+", _gn('"VITI+" OR "FBC Sports" Fiji (live OR rugby) when:10d'), r"viti\+|fbc|live", "free"),
    ("Europa", "Eurovision Sport", _gn('"Eurovision Sport" (biathlon OR swimming OR athletics OR ski OR free OR live) when:10d'), r"eurovision\s*sport|biathlon|free|live", "free"),
    ("Giappone", "ABEMA", _gn('ABEMA (NFL OR "Sunday Night Football" OR "Serie A" OR "Jupiler" OR "Liga Portugal") when:14d'), r"abema|nfl|serie\s*a|jupiler|portugal", "free"),
    ("Giappone", "TVer", _gn('TVer (スポーツ OR ライブ OR 野球 OR サッカー OR マラソン OR live) when:10d', "ja", "JP", "JP:ja"), r"tver|ライブ|live", "free"),
    ("Indonesia", "GTV Sports (YouTube)", _gn('("GTV Sports" OR GTV) (Bundesliga OR "Shopee Cup") (live OR YouTube OR gratis) when:10d', "id", "ID", "ID:id"), r"gtv|bundesliga|shopee|youtube|live|gratis", "free"),
    ("Indonesia", "ANTV", _gn('ANTV ("Serie A" OR "Liga Italia") (live OR "siaran langsung" OR jadwal) when:10d', "id", "ID", "ID:id"), r"antv|serie\s*a|italia|siaran|jadwal", "free"),
    ("Indonesia", "iNews", _gn('iNews (Bundesliga OR "Nations League" OR "Shopee Cup") (live OR "siaran langsung" OR jadwal) when:10d', "id", "ID", "ID:id"), r"inews|bundesliga|nations|siaran|jadwal", "free"),
    ("Indonesia", "Kompas TV", _gn('"Kompas TV" Eredivisie (live OR "siaran langsung" OR jadwal) when:10d', "id", "ID", "ID:id"), r"kompas|eredivisie|siaran|jadwal", "free"),
    ("Pakistan", "Tamasha", _gn('Tamasha (Bundesliga OR cricket OR PSL OR squash OR "live free") when:10d', "en-PK", "PK", "PK:en"), r"tamasha|bundesliga|cricket|live|free", "free"),
    ("Pakistan", "PTV Sports", _gn('"PTV Sports" live (cricket OR football OR hockey) when:10d', "en-PK", "PK", "PK:en"), r"ptv\s*sports|live", "free"),
    ("Pakistan", "A Sports", _gn('"A Sports" live (cricket OR football OR Bundesliga) when:10d', "en-PK", "PK", "PK:en"), r"a\s*sports|live", "free"),
    ("Bangladesh", "T Sports (YouTube)", _gn('"T Sports" YouTube live (cricket OR football OR BFL) when:10d', "en-BD", "BD", "BD:en"), r"t\s*sports|youtube|live", "free"),
    ("Thailandia", "PPTV HD 36", _gn('"PPTV HD 36" (Bundesliga OR LaLiga OR "ถ่ายทอดสด") when:10d', "th", "TH", "TH:th"), r"pptv|bundesliga|laliga|ถ่ายทอดสด", "free"),
    ("Singapore", "mewatch", _gn('mewatch (free OR live) ("ACL" OR "Shopee Cup" OR "Carabao" OR football) when:10d', "en-SG", "SG", "SG:en"), r"mewatch|live|free", "free"),
    ("India", "DD Sports", _gn('"DD Sports" live (free OR WAVES OR cricket OR hockey OR football) when:10d', "en-IN", "IN", "IN:en"), r"dd\s*sports|waves|live|free", "free"),
    ("Myanmar", "Bundesliga (YouTube MM)", _gn('Bundesliga YouTube Myanmar free when:14d'), r"bundesliga|myanmar|youtube|free", "free"),
    ("Kazakistan", "Qazsport", _gn('Qazsport (Champions OR Europa OR Conference OR NHL OR hockey OR live) when:10d'), r"qazsport|live|champions|europa|hockey", "free"),
    ("Tagikistan", "Varzish TV", _gn('"Varzish TV" (live OR football OR Champions OR Premier OR LaLiga) when:14d'), r"varzish|live|football", "free"),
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
    r"gratuitamente\s+todos|all\s+(?:matches|games|fixtures)|tutt[ei]\s+(?:i\s+match|le\s+partite|gli\s+incontri))\b",
    re.I,
)
_FREE_RAIL_START_RE = re.compile(
    r"(?:free\s+on\s+dazn|gratis\s+su\s+dazn|gratis\s+en\s+dazn|ver\s+gratis|"
    r"v[êe]\s+gr[áa]tis|gr[áa]tis\s+na\s+dazn|gratuit\s+sur\s+dazn|kostenlos\s+auf\s+dazn|b\s+free|freemium|無料で視聴|無料配信)",
    re.I,
)
_NEXT_RAIL_STOP_RE = re.compile(
    r'(?:"(?:title|railTitle)"\s*:\s*"(?:coming\s+up|live\s*[-–]|trending|highlights|replays|'
    r'shows|documentaries|originals|top\s+picks|schedule|jupiler\s+pro\s+league|nfl\s+game\s+pass|'
    r'boxing|all\s+sports|prossimamente|in\s+diretta\s+ora|en\s+directo|em\s+direto|a\s+seguir)"|"id"\s*:\s*"Rail:)',
    re.I,
)
_COMP_KEYWORDS_FOR_SLATE: list[tuple[str, str, str]] = [
    ("NBA", "NBA", r"\bnba\b"), ("Football Americano", "NFL", r"\bnfl\b"),
    ("Calcio", "Premier League", r"\bpremier\s+league\b"), ("Calcio", "FA Cup", r"\bfa\s+cup\b"),
    ("Calcio", "LaLiga", r"\blaliga\b|\bla\s+liga\b"), ("Calcio", "Liga Portugal", r"\bliga\s+portugal\b"),
    ("Calcio", "Serie A", r"\bserie\s*a\b"), ("Calcio", "Serie BKT", r"\bserie\s*b\b"),
    ("Calcio", "Coppa Italia", r"\bcoppa\s+italia\b"), ("Basket", "Liga Endesa", r"\bliga\s+endesa\b|\bacb\b"),
    ("Pallavolo", "Serie A1 Femminile", r"\bserie\s*a1\b"), ("Pallavolo", "SuperLega", r"\bsuperlega\b"),
    ("Pallavolo", "Coppa Italia SuperLega", r"\bcoppa\s+italia\s+superlega\b"),
    ("Snooker & Darts", "Mondiali PDC Darts", r"\b(?:darts|freccette|pdc)\b"),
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
        name=meta["channel"], country=meta["country"], tz=meta["tz"],
        tier="free", sport_only=True, link=meta["link"], xmltv_id=f"dazn_free:{region_code.lower()}",
    )


def _to_sighting(
    cfg: AppConfig, ch: ChannelConfig, dt_utc: datetime, sport: str, comp: str,
    title: str, raw_txt: str, source_kind: str = "api_trusted", tier: str = "free",
) -> BroadcastSighting:
    dt_loc = dt_utc.astimezone(cfg.display_tz)
    return BroadcastSighting(
        channel_id=ch.id, channel_name=ch.name, country=ch.country, tier=tier,
        sport_only=True, eurosport_strict=False, link=ch.link, start_utc=dt_utc,
        date_local=dt_loc.strftime("%Y-%m-%d"), time_local=dt_loc.strftime("%H:%M"),
        sport=sport, competition=comp, title=title, source_key="dazn_free_promos",
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=raw_txt[:260], xmltv_previously_shown=False, has_live_flag=True,
        pair=extract_team_pair(title),
    )


def _team_match_tokens(fx: Fixture) -> list[tuple[str, str]]:
    h, a = norm_text_spaced(fx.home), norm_text_spaced(fx.away)
    out: list[tuple[str, str]] = []
    if len(h) >= 4 and len(a) >= 4:
        out.append((h, a))
    def _sh(x: str) -> str:
        return (
            x.replace("manchester ", "man ").replace("nottingham ", "")
            .replace(" city", "").replace(" town", "").replace(" united", "")
            .replace(" rovers", "").replace(" wanderers", "").replace(" lisbona", "")
            .replace(" cp", "").replace(" clube de portugal", "").replace("tottenham", "spurs")
            .replace("wolverhampton", "wolves").replace("as ", "").replace("c d ", "").strip()
        )
    hs, a_s = _sh(h), _sh(a)
    if len(hs) >= 4 and len(a_s) >= 4 and (hs, a_s) not in out:
        out.append((hs, a_s))
    if "sporting" in h:
        out.append(("sporting", a_s or a))
    if "sporting" in a:
        out.append((hs or h, "sporting"))
    return out


def _pair_in_spaced_text(spaced_txt: str, fx_tokens: list[tuple[str, str]]) -> bool:
    return any(
        len(ht) >= 3 and len(at) >= 3
        and re.search(rf"\b{re.escape(ht)}\b", spaced_txt)
        and re.search(rf"\b{re.escape(at)}\b", spaced_txt)
        for ht, at in fx_tokens
    )


def _extract_free_rail_snippets(html: str) -> list[str]:
    snippets: list[str] = []
    for m in _FREE_RAIL_START_RE.finditer(html):
        tail = html[m.end():min(len(html), m.end() + 60000)]
        stop_m = _NEXT_RAIL_STOP_RE.search(tail)
        if stop_m and stop_m.start() > 200:
            tail = tail[:stop_m.start()]
        json_titles = re.findall(r'"(?:title|name|shortTitle|heading)"\s*:\s*"([^"]{5,120})"', tail)
        if json_titles:
            clean_j = " | ".join(html_lib.unescape(t) for t in json_titles if "image" not in t.lower() and "http" not in t.lower())
            if clean_j:
                snippets.append(f"Free on DAZN DAZN {clean_j}")
        vis = BeautifulSoup(tail[:30000], "html.parser").get_text(" ", strip=True)
        if vis:
            snippets.append(f"Free on DAZN DAZN {vis}")
    return snippets


def _extract_jp_schedule_sightings(cfg: AppConfig, ch: ChannelConfig, texts: list[str], seen_keys: set[tuple[str, str, str]], out: list[BroadcastSighting]) -> None:
    ref_jp = cfg.now_local.astimezone(JP_TZ).date()
    row_re = re.compile(r"(\d{1,2})/(\d{1,2})\s*(?:\([^)]*\))?\s*(\d{1,2}):(\d{2})[^0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff]{0,8}(.{4,90}?)(?:vs\.?|対)(.{2,45})", re.I)
    for raw in texts:
        for m in row_re.finditer(_normalize_multilang_text(raw)):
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
            if not left or not right or any(ord(c) > 0x3000 for c in left + right):
                continue
            title = f"{left} - {right}"
            k = (ch.id, dt_utc.strftime("%Y-%m-%d %H:%M"), title.lower())
            if k not in seen_keys:
                seen_keys.add(k)
                out.append(_to_sighting(cfg, ch, dt_utc, "Calcio", "Calcio", title, raw, source_kind="api_trusted", tier="free"))


async def fetch_free_promos(client: AsyncHttpClient, cfg: AppConfig, fixtures: list[Fixture]) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    active_fx = [fx for fx in fixtures if not fx.excluded and cfg.window_start_utc <= fx.start_utc <= cfg.window_end_utc]
    fx_tokens_map: dict[str, list[tuple[str, str]]] = {fx.id: _team_match_tokens(fx) for fx in active_fx}
    out: list[BroadcastSighting] = []
    seen_keys: set[tuple[str, str, str]] = set()
    rss_sem = asyncio.Semaphore(8)

    def _emit_ch(ch: ChannelConfig, dt_utc: datetime, sport: str, comp: str, title: str, raw: str, kind: str = "api_trusted", tier: str | None = None) -> None:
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
        async with rss_sem:
            xml_txt = await client.get_text(url, timeout=8.0)
        texts: list[str] = []
        if xml_txt and ("<item>" in xml_txt or "<entry>" in xml_txt):
            try:
                root = ET.fromstring(xml_txt.encode("utf-8", errors="ignore"))
                for it in root.iter():
                    if it.tag.split("}", 1)[-1].lower() not in ("item", "entry"):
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
        return region, _extract_free_rail_snippets(html) if html else []

    home_tasks = [_fetch_dazn_home(r, u) for r, meta in DAZN_FREE_REGIONS.items() for u in meta["explore_urls"]]
    rss_res, home_res, spec_res = await asyncio.gather(
        asyncio.gather(*(_fetch_rss(r, u) for r, u in _FREE_RSS_SOURCES), return_exceptions=True),
        asyncio.gather(*home_tasks, return_exceptions=True),
        asyncio.gather(*(_fetch_rss(f"{c}|{ch_n}|{ts}", u, require_dazn=False, kw_re=re.compile(pat, re.I)) for c, ch_n, u, pat, ts in _SPECIAL_CHANNELS_RSS), return_exceptions=True),
    )

    by_region_texts: dict[str, list[str]] = {}
    for res in list(rss_res) + list(home_res):
        if isinstance(res, tuple):
            by_region_texts.setdefault(res[0], []).extend(res[1])

    for reg, texts in by_region_texts.items():
        if reg == "JP":
            _extract_jp_schedule_sightings(cfg, _ensure_free_channel(cfg, "JP"), texts, seen_keys, out)
        for txt in texts:
            spaced_txt = norm_text_spaced(_normalize_multilang_text(txt) if reg == "JP" else txt)
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt)
            if reg == "JP":
                continue
            for sent in re.split(r"[.!?\n]+", txt):
                sent_low = sent.lower()
                if not _FREE_KW_RE.search(sent_low) or _FREE_NEG_RE.search(sent_low) or "dazn" not in txt.lower() or not _WHOLE_SLATE_RE.search(sent_low):
                    continue
                for sp_name, comp_name, comp_re in _COMP_KEYWORDS_FOR_SLATE:
                    if re.search(comp_re, sent_low):
                        for fx in active_fx:
                            if fx.sport == sp_name and fx.competition == comp_name:
                                _emit(reg, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", sent)

    for res in spec_res:
        if not isinstance(res, tuple):
            continue
        country, ch_name, tier_s = res[0].split("|", 2)
        ch = cfg.resolve_channel(ch_name, country=country)
        if not ch:
            continue
        for txt in res[1]:
            spaced_txt = norm_text_spaced(_normalize_multilang_text(txt))
            for fx in active_fx:
                if _pair_in_spaced_text(spaced_txt, fx_tokens_map[fx.id]):
                    _emit_ch(ch, fx.start_utc, fx.sport, fx.competition, f"{fx.home} - {fx.away}", txt, kind="editorial", tier=tier_s)

    return out, SourceReport(key="dazn_free_promos", kind="tv_source", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))
