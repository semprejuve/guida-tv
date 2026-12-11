import concurrent.futures
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from dati_tv import *

JP_TEAMS_MAP = {
    "ボルシアMG": "Borussia M'gladbach", "メンヒェングラートバッハ": "Borussia M'gladbach",
    "フランクフルト": "Eintracht Francoforte", "バイエルン": "Bayern Monaco", "ドルトムント": "Borussia Dortmund",
    "レバークーゼン": "Bayer Leverkusen", "レヴァークーゼン": "Bayer Leverkusen", "ライプツィヒ": "Lipsia",
    "シュトゥットガルト": "Stoccarda", "フライブルク": "Friburgo", "マインツ": "Magonza", "ケルン": "Colonia",
    "ブレーメン": "Werder Brema", "ウニオン・ベルリン": "Union Berlino", "ハンブルガーSV": "Amburgo", "シャルケ": "Schalke 04",
    "アウクスブルク": "Augusta", "ホッフェンハイム": "TSG Hoffenheim", "ヴォルフスブルク": "Wolfsburg", "ザンクトパウリ": "St. Pauli",
    "ラツィオ": "Lazio", "ローマ": "Roma", "インテル": "Inter", "ミラン": "Milan", "ユベントス": "Juventus", "ユヴェントス": "Juventus",
    "ナポリ": "Napoli", "アタランタ": "Atalanta", "ボローニャ": "Bologna", "フィオレンティーナ": "Fiorentina", "トリノ": "Torino",
    "コモ": "Como", "パルマ": "Parma", "ウディネーゼ": "Udinese", "レッチェ": "Lecce", "ヴェローナ": "Verona", "ジェノア": "Genoa",
    "カリアリ": "Cagliari", "サッスオーロ": "Sassuolo", "クレモネーゼ": "Cremonese", "ヴェネツィア": "Venezia",
    "モナコ": "Monaco", "レンヌ": "Rennes", "PSG": "PSG", "パリSG": "PSG", "パリ・サンジェルマン": "PSG",
    "マルセイユ": "Marsiglia", "リヨン": "Lione", "リール": "Lilla", "ニース": "Nizza", "ストラスブール": "Strasburgo",
    "ブレスト": "Brest", "ランス": "Lens", "トゥールーズ": "Tolosa", "オセール": "Auxerre", "ナント": "Nantes",
    "クルブ・ブルッヘ": "Club Brugge", "ウェステルロー": "Westerlo", "ゲンク": "Genk", "アンデルレヒト": "Anderlecht",
    "ユニオンSG": "Union St.-Gilloise", "シント＝トロイデン": "Sint-Truiden", "シントトロイデン": "Sint-Truiden",
    "アントワープ": "Antwerp", "ヘント": "Gent", "レアル・マドリード": "Real Madrid", "R・マドリード": "Real Madrid",
    "バルセロナ": "Barcellona", "アトレティコ": "Atlético Madrid", "ソシエダ": "Real Sociedad", "ベティス": "Betis Siviglia",
    "セビージャ": "Siviglia", "ビジャレアル": "Villarreal", "アスレティック": "Athletic Bilbao", "バレンシア": "Valencia",
    "アーセナル": "Arsenal", "リヴァプール": "Liverpool", "リバプール": "Liverpool", "マンチェスター・C": "Manchester City",
    "マンチェスター・U": "Manchester Utd", "チェルシー": "Chelsea", "トッテナム": "Tottenham", "ブライトン": "Brighton",
    "アヤックス": "Ajax", "PSV": "PSV", "フェイエノールト": "Feyenoord",
    "ベンフィカ": "Benfica", "ポルト": "Porto", "スポルティング": "Sporting Lisbona",
}
NEWS_FALSE_POS_RE = re.compile(
    r"\b(?:sconto|sconti|abbonamento\s+annuale|piano\s+mensile|rimborso|dazn\s+bet|scommesse|pronostici|"
    r"apuestas|tarif|highlights\s+gratis|solo\s+highlights|résumés\s+gratuits|resúmenes|samenvatting|ハイライト|月額料金)\b",
    re.I,
)
FREE_CUE_RE = re.compile(
    r"(?:gratis|gratuit\w*|gr[áa]tis|kostenlos|ohne\s+abo|for\s+free|in\s+chiaro|senza\s+abbonamento|modalit[àa]\s+free|"
    r"en\s+abierto|sinal\s+aberto|free\s+to\s+watch|free\s+game|free\s+on\s+dazn|freemium|watch\s+free|無料)",
    re.I,
)
DAY_NUM_RE = re.compile(r"\b([1-9]|[12]\d|3[01])\s*(?:dicembre|gennaio|diciembre|enero|dezembro|janeiro|décembre|janvier|december|january|dic|dec)\b", re.I)


def _translate_jp(text):
    s = text or ""
    for jp, it in sorted(JP_TEAMS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        s = s.replace(jp, f" {it} ")
    return re.sub(r"\s+", " ", s).strip()


def fetch_fast_match_index():
    """Scarica in 2 secondi solo le gare dei prossimi 7 giorni (Calcio/NFL/NBA/Rugby/Volley) per risolvere date e orari."""
    by_pair, upcoming = {}, []

    def add_fx(dt_r, sp, comp, t1, t2):
        if not dt_r or not (MIN_DT <= dt_r <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        fx = {"dt": dt_r, "sport": sp, "comp": comp, "t1": t1_it, "t2": t2_it, "keys_list": [pair]}
        upcoming.append(fx)
        by_pair.setdefault(pair, []).append(fx)

    def fetch_fm(day_dt):
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matches?date={day_dt.strftime('%Y%m%d')}&timezone=UTC", timeout=10, impersonate=True)
            if r.status_code == 200 and r.text.strip().startswith("{"):
                for lg in (r.json().get("leagues") or []):
                    comp = (lg.get("name") or "Calcio").strip()
                    for mt in (lg.get("matches") or []):
                        h, a = ((mt.get("home") or {}).get("name") or "").strip(), ((mt.get("away") or {}).get("name") or "").strip()
                        utc_s = ((mt.get("status") or {}).get("utcTime") or "").strip()
                        if h and a and "T" in utc_s:
                            add_fx(datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ), "Calcio", comp, h, a)
        except Exception:
            pass

    def fetch_espn(path, sp, comp):
        try:
            dp = f"{NOW.strftime('%Y%m%d')}-{MAX_DT.strftime('%Y%m%d')}"
            r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={dp}&limit=100", timeout=8)
            if r.ok:
                for ev in r.json().get("events", []):
                    comps = ev.get("competitions") or []
                    if not comps or len(comps[0].get("competitors") or []) < 2:
                        continue
                    c = comps[0]["competitors"]
                    t1 = (c[0].get("team") or {}).get("displayName") or ""
                    t2 = (c[1].get("team") or {}).get("displayName") or ""
                    if ev.get("date") and t1 and t2:
                        add_fx(datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(ROME_TZ), sp, comp, t1, t2)
        except Exception:
            pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for d in range(8):
            ex.submit(fetch_fm, NOW + timedelta(days=d))
        for p, s, c in (("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA"), ("basketball/nba", "Basket & NBA", "NBA"), ("rugby/271937", "Rugby", "Champions Cup"), ("rugby/272073", "Rugby", "Challenge Cup")):
            ex.submit(fetch_espn, p, s, c)
    print(f"⚡ Mini-indice partite (7 gg) caricato in un attimo: {len(upcoming)} match")
    return by_pair, upcoming


def _team_tokens(name):
    raw = norm_team_py(name)
    words = [w for w in re.findall(r"[a-z0-9]{4,}", (name or "").lower()) if w not in {"real", "club", "city", "united", "sport", "sports", "state", "saint", "inter", "athletic", "atletico", "dinamo", "dynamo", "bears"}]
    toks = set(words)
    if len(raw) >= 4:
        toks.add(raw)
    if words:
        toks.add(words[-1])
    return toks


def _find_fixtures_in_text(text, upcoming, by_pair, default_sport=""):
    clean = _translate_jp(text)
    clean = re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", clean)
    found, seen = [], set()

    for m_str in [estrai_match_da_testo(clean)] + [estrai_match_da_testo(ch) for ch in re.split(r"[,.;|\n]+", clean)]:
        if not m_str:
            continue
        pair = extract_team_pair_py(m_str)
        if pair and pair in by_pair:
            for fx in by_pair[pair]:
                if not default_sport or fx["sport"] == default_sport:
                    k = (fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["t1"], fx["t2"])
                    if k not in seen:
                        seen.add(k)
                        found.append(fx)

    low_norm = re.sub(r"[^a-z0-9\s]", " ", clean.lower())
    mentioned_days = {int(d) for d in DAY_NUM_RE.findall(clean)}
    for fx in upcoming:
        if default_sport and fx["sport"] != default_sport:
            continue
        t1_toks, t2_toks = _team_tokens(fx["t1"]), _team_tokens(fx["t2"])
        pos1 = [m.start() for tk in t1_toks if len(tk) >= 4 for m in re.finditer(rf"\b{re.escape(tk)}\b", low_norm)]
        pos2 = [m.start() for tk in t2_toks if len(tk) >= 4 for m in re.finditer(rf"\b{re.escape(tk)}\b", low_norm)]
        if pos1 and pos2 and any(abs(p1 - p2) <= 95 for p1 in pos1 for p2 in pos2):
            if mentioned_days and fx["dt"].day not in mentioned_days:
                continue
            k = (fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["t1"], fx["t2"])
            if k not in seen:
                seen.add(k)
                found.append(fx)
    return found


def _parse_dated_free_lines(html_text, paese, ch_lbl, url_src, upcoming, by_pair):
    out, sp = [], BeautifulSoup(html_text or "", "html.parser")
    for raw in sp.get_text("\n").splitlines():
        ln = re.sub(r"\s+", " ", raw).strip()
        if len(ln) < 10 or NEWS_FALSE_POS_RE.search(ln):
            continue
        m_dt = re.search(r"(\d{1,2})[./](\d{1,2})(?:[./](202\d))?[^0-9]{1,8}(\d{1,2})(?:[:.](\d{2})|\s*uhr)\b", ln.lower())
        if not m_dt:
            continue
        g, m_num = int(m_dt.group(1)), int(m_dt.group(2))
        yr = int(m_dt.group(3)) if m_dt.group(3) else NOW.year
        hh, mm = int(m_dt.group(4)), int(m_dt.group(5) or "0")
        try:
            dt_ev = datetime(yr, m_num, g, hh, mm, tzinfo=ROME_TZ)
        except Exception:
            continue
        if not (MIN_DT <= dt_ev <= MAX_DT):
            continue
        if re.search(r"world\s+darts|pdc\s+world\s+darts", ln, re.I):
            out.append((paese, ch_lbl, dt_ev.strftime("%Y-%m-%d %H:%M"), "Snooker & Darts", "PDC World Darts Championship", ln[:75], url_src))
        elif re.search(r"ice\s+hockey|pustertal|bolzano|milano|villach|salzburg|ljubljana|graz|linz|fehervar", ln, re.I):
            m_ice = estrai_match_da_testo(re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", ln))
            if m_ice:
                out.append((paese, ch_lbl, dt_ev.strftime("%Y-%m-%d %H:%M"), "Hockey su ghiaccio", "ICE Hockey League", m_ice, url_src))
        else:
            for fx in _find_fixtures_in_text(ln, upcoming, by_pair):
                out.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url_src))
    return out


def test_wosti_dazn_only(by_pair, upcoming):
    print("\n=== [1] WOSTI (solo pagine DAZN Gratis) ===")
    results = []
    targets = [
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/canal/dazn-app-gratis"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.calcio-tv.com/canale/dazn-gratuito"),
    ]
    for paese, ch_lbl, url in targets:
        try:
            r = http_get(url, timeout=14, impersonate=True)
            cnt = 0
            if r.status_code == 200:
                for tr in BeautifulSoup(r.text, "html.parser").find_all("tr"):
                    row_txt = re.sub(r"\s+", " ", tr.get_text(" ", strip=True)).strip()
                    if not re.search(r"\b\d{2}:\d{2}\b", row_txt):
                        continue
                    for fx in _find_fixtures_in_text(row_txt, upcoming, by_pair)[:1]:
                        results.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url))
                        cnt += 1
            print(f"  [{paese}] {url} -> HTTP {r.status_code}, match={cnt}")
        except Exception as e:
            print(f"  [{paese}] err: {e}")
    return results


def test_abema_and_dazn_official(by_pair, upcoming):
    print("\n=== [2] Pagine Ufficiali ABEMA & DAZN (sport/Free + news) ===")
    results = []

    feature_urls = set()
    for u in ("https://abema.tv/genre/soccer", "https://abema.tv/sports"):
        try:
            r = http_get(u, headers={"User-Agent": HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=14, impersonate=True)
            print(f"  [ABEMA] {u} -> HTTP {r.status_code} (len={len(r.text)})")
            if r.status_code == 200:
                for m_f in re.findall(r"(?:https://abema\.tv)?/feature/[A-Za-z0-9_-]+", r.text):
                    feature_urls.add(urljoin("https://abema.tv/", m_f))
        except Exception as e:
            print(f"  [ABEMA] err: {e}")
    for fu in sorted(feature_urls)[:8]:
        try:
            rf = http_get(fu, headers={"User-Agent": HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=14, impersonate=True)
            if rf.status_code != 200 or "無料" not in rf.text:
                continue
            for line in BeautifulSoup(rf.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", line).strip()
                if ln and "ハイライト" not in ln and "【再】" not in ln:
                    for fx in _find_fixtures_in_text(ln, upcoming, by_pair, default_sport="Calcio"):
                        results.append(("Giappone ABEMA Free", "ABEMA Free (JP)", fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", fu))
        except Exception:
            pass

    dazn_locales = [
        ("it-IT", "DAZN Free Italia", "DAZN App Gratis (IT)"),
        ("de-DE", "DAZN Free Germania", "DAZN Free Germania"),
        ("de-AT", "DAZN Free Austria", "DAZN Free Austria"),
        ("de-CH", "DAZN Free Svizzera", "DAZN Free Svizzera"),
        ("es-ES", "DAZN Free Spagna", "DAZN App Gratis (ES)"),
        ("pt-PT", "DAZN Free Portogallo", "DAZN Free Portogallo"),
        ("fr-FR", "DAZN Free Francia", "DAZN Free Francia"),
        ("fr-BE", "DAZN Free Belgio", "DAZN Free Belgio"),
        ("nl-BE", "DAZN Free Belgio", "DAZN Free Belgio"),
        ("en-CA", "DAZN Free Canada", "DAZN Free Canada"),
        ("en-GB", "DAZN Free UK", "DAZN Free UK"),
        ("en-US", "DAZN Free USA", "DAZN Free USA"),
        ("ja-JP", "DAZN Free Giappone", "DAZN Free Giappone"),
    ]
    for loc, paese, ch_lbl in dazn_locales:
        for path in ("sport/Free", "news"):
            url = f"https://www.dazn.com/{loc}/{path}"
            try:
                r = http_get(url, timeout=14, impersonate=True)
                if r.status_code != 200:
                    print(f"  [{paese}] {url} -> HTTP {r.status_code}")
                    continue
                sp = BeautifulSoup(r.text, "html.parser")
                if path == "sport/Free":
                    txt = sp.get_text(" ", strip=True)
                    hits = _find_fixtures_in_text(txt, upcoming, by_pair) if FREE_CUE_RE.search(txt) else []
                    for fx in hits:
                        results.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url))
                    print(f"  [{paese}] {url} -> HTTP 200, len={len(txt)}, hits={len(hits)}")
                else:
                    art_links = []
                    for a in sp.find_all("a", href=True):
                        h, t = urljoin(url, a["href"]), a.get_text(" ", strip=True)
                        if f"/{loc}/news/" in h and FREE_CUE_RE.search(f"{h} {t}") and h not in art_links:
                            art_links.append(h)
                    print(f"  [{paese}] {url} -> HTTP 200, articoli free trovati={len(art_links)}")
                    for au in art_links[:3]:
                        ra = http_get(au, timeout=14, impersonate=True)
                        if ra.status_code == 200:
                            results.extend(_parse_dated_free_lines(ra.text, paese, ch_lbl, au, upcoming, by_pair))
                            for fx in _find_fixtures_in_text(BeautifulSoup(ra.text, "html.parser").get_text(" ", strip=True), upcoming, by_pair):
                                results.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", au))
            except Exception as e:
                print(f"  [{paese}] {url} -> ERR {e}")
    return results


def test_news_feeds(by_pair, upcoming):
    print("\n=== [3] Ricerca Notizie Multilingue (solo DAZN Free & ABEMA) ===")
    results, seen = [], set()

    direct_feeds = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.telefonino.net/feed/", r"dazn.*gratis|gratis.*dazn"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.melablog.it/feed/", r"dazn.*gratuit|eventi\s+gratuiti\s+su\s+dazn"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.tecnoandroid.it/feed/", r"dazn.*gratis|gratis.*dazn"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.neogol.com/feed/", r"laliga\s+gratis\s+en\s+dazn|en\s+abierto.*dazn"),
    ]
    for paese, ch_lbl, f_url, tit_pat in direct_feeds:
        try:
            r = http_get(f_url, timeout=14, impersonate=True)
            if r.status_code == 200 and "<item>" in r.text:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(r.content).findall("./channel/item")[:10]:
                    tit = it.findtext("title") or ""
                    if not re.search(tit_pat, tit, re.I):
                        continue
                    body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""
                    if len(body) < 400 and it.findtext("link"):
                        ra = http_get(it.findtext("link").strip(), timeout=12, impersonate=True)
                        if ra.status_code == 200:
                            body = ra.text
                    for row in _parse_dated_free_lines(body, paese, ch_lbl, f_url, upcoming, by_pair):
                        if row[:6] not in seen:
                            seen.add(row[:6]); results.append(row)
        except Exception:
            pass

    gnews_queries = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://news.google.com/rss/search?q=(%22gratis+su+dazn%22+OR+%22gratuiti+su+dazn%22+OR+%22in+chiaro+su+dazn%22)+when:7d&hl=it&gl=IT&ceid=IT:it"),
        ("DAZN Free Germania", "DAZN Free Germania", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22DAZN+kostenlos%22+%22ohne+Abo%22)+when:7d&hl=de&gl=DE&ceid=DE:de"),
        ("DAZN Free Austria", "DAZN Free Austria", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22gratis+auf+DAZN%22)+(%C3%B6sterreich+OR+champions+cup)+when:10d&hl=de&gl=AT&ceid=AT:de"),
        ("DAZN Free Svizzera", "DAZN Free Svizzera", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22gratuit+sur+DAZN%22)+(schweiz+OR+suisse)+when:10d&hl=de&gl=CH&ceid=CH:de"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://news.google.com/rss/search?q=(%22gratis+en+DAZN%22+OR+%22en+abierto+en+DAZN%22+OR+%22free+game+of+the+week%22+DAZN)+when:7d&hl=es&gl=ES&ceid=ES:es"),
        ("DAZN Free Portogallo", "DAZN Free Portogallo", "https://news.google.com/rss/search?q=(%22gr%C3%A1tis+na+DAZN%22+OR+%22gratuito+na+DAZN%22+OR+%22sinal+aberto%22+DAZN)+when:7d&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
        ("DAZN Free Francia", "DAZN Free Francia", "https://news.google.com/rss/search?q=(%22gratuit+sur+DAZN%22+OR+%22gratuitement+sur+DAZN%22+OR+%22Free+Game+of+the+Week%22+DAZN)+when:7d&hl=fr&gl=FR&ceid=FR:fr"),
        ("DAZN Free Belgio", "DAZN Free Belgio", "https://news.google.com/rss/search?q=(%22gratuit+sur+DAZN%22+OR+%22gratis+op+DAZN%22+OR+%22gratis+te+bekijken%22+DAZN)+when:7d&hl=nl&gl=BE&ceid=BE:nl"),
        ("DAZN Free Canada", "DAZN Free Canada", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22free+to+watch%22+DAZN)+canada+when:10d&hl=en-CA&gl=CA&ceid=CA:en"),
        ("DAZN Free UK", "DAZN Free UK", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22free+to+watch%22+DAZN)+(uk+OR+%22Champions+Cup%22+OR+darts)+when:10d&hl=en-GB&gl=GB&ceid=GB:en"),
        ("DAZN Free USA", "DAZN Free USA", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22watch+free%22+DAZN)+(%22Serie+A%22+OR+%22Intercontinental%22+OR+soccer)+when:10d&hl=en-US&gl=US&ceid=US:en"),
        ("Giappone ABEMA Free", "ABEMA Free (JP)", "https://news.google.com/rss/search?q=ABEMA+(%22%E7%84%A1%E6%96%99%E7%94%9F%E4%B8%AD%E7%B6%99%22+OR+%22%E7%84%A1%E6%96%99%E9%85%8D%E4%BF%A1%22+OR+%22%E4%BB%8A%E9%80%B1%E3%81%AE%E7%84%A1%E6%96%99%E8%A9%A6%E5%90%88%22)+when:7d&hl=ja&gl=JP&ceid=JP:ja"),
        ("DAZN Free Giappone", "DAZN Free Giappone", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+Japan+OR+(DAZN+%22%E7%84%A1%E6%96%99%22+(%E3%83%A9%E3%82%B0%E3%83%93%E3%83%BC+OR+%E3%83%9D%E3%83%AB%E3%83%88%E3%82%AC%E3%83%AB)))+when:10d&hl=ja&gl=JP&ceid=JP:ja"),
    ]
    for paese, ch_lbl, rss_url in gnews_queries:
        try:
            r = http_get(rss_url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
            if r.status_code != 200 or "<item>" not in r.text:
                print(f"  [{paese}] HTTP {r.status_code}")
                continue
            items = ET.fromstring(r.content).findall("./channel/item")
            matched_cnt, sample_titles = 0, []
            for it in items[:12]:
                tit = it.findtext("title") or ""
                desc = BeautifulSoup(it.findtext("description") or "", "html.parser").get_text(" ", strip=True)
                try:
                    pub_dt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(ROME_TZ)
                    if (NOW - pub_dt).days > 10:
                        continue
                except Exception:
                    pass
                blob = f"{tit} {desc}".strip()
                if NEWS_FALSE_POS_RE.search(blob) or not FREE_CUE_RE.search(blob):
                    continue
                if len(sample_titles) < 2:
                    sample_titles.append(tit[:90])
                for fx in _find_fixtures_in_text(blob, upcoming, by_pair):
                    row = (paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", tit[:65])
                    if row[:6] not in seen:
                        seen.add(row[:6]); matched_cnt += 1; results.append(row)
            print(f"  [{paese}] GNews={len(items)}, match={matched_cnt} | esempi: {sample_titles}")
        except Exception as e:
            print(f"  [{paese}] err: {e}")
    return results


def main():
    by_pair, upcoming = fetch_fast_match_index()
    r1 = test_wosti_dazn_only(by_pair, upcoming)
    r2 = test_abema_and_dazn_official(by_pair, upcoming)
    r3 = test_news_feeds(by_pair, upcoming)
    all_rows = sorted(set(r1 + r2 + r3))
    print("\n================ RIEPILOGO EVENTI FREE TROVATI ================")
    for row in all_rows:
        print(f"  • [{row[0]}] {row[2]} | {row[3]} | {row[4]} | {row[5]} ({row[1]}) <- {row[6]}")
    print(f"\n✅ Totale eventi estratti dal test: {len(all_rows)}")


if __name__ == "__main__":
    main()
