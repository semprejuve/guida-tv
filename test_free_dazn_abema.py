import concurrent.futures
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from aggiorna import scarica_calendari_reali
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
ICE_ALIASES = {
    "bolzano": "Bolzano", "hcb": "Bolzano", "südtirol": "Bolzano", "pustertal": "Val Pusteria", "val pusteria": "Val Pusteria",
    "milano": "Milano Bears", "salzburg": "Salisburgo", "linz": "Black Wings Linz", "blackwings": "Black Wings Linz",
    "kac": "Klagenfurt", "klagenfurt": "Klagenfurt", "vsv": "Villach", "villach": "Villach", "graz": "Graz 99ers",
    "graz99ers": "Graz 99ers", "ljubljana": "Olimpija Ljubljana", "olimpija": "Olimpija Ljubljana", "fehervar": "Fehérvár",
    "fehérvár": "Fehérvár", "vienna": "Vienna Capitals", "capitals": "Vienna Capitals", "innsbruck": "Innsbruck", "vorarlberg": "Vorarlberg",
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


def fetch_ice_hockey_fixtures():
    out, seen = [], set()
    try:
        r = http_get("https://newsroom.ice.hockey/", timeout=14, impersonate=True)
        if r.status_code == 200:
            sp = BeautifulSoup(r.text, "html.parser")
            art_urls = []
            for a in sp.find_all("a", href=True):
                h = urljoin("https://newsroom.ice.hockey/", a["href"])
                if "newsroom.ice.hockey" in h and h not in art_urls and any(k in a.get_text(" ", strip=True).lower() for k in ("round", "schedule", "derby", "bolzano", "linz", "pustertal", "ljubljana")):
                    art_urls.append(h)
            for u in art_urls[:4]:
                rp = http_get(u, timeout=12, impersonate=True)
                if rp.status_code != 200:
                    continue
                cur_d = NOW.date()
                for raw in BeautifulSoup(rp.text, "html.parser").get_text("\n").splitlines():
                    ln = re.sub(r"\s+", " ", raw).strip()
                    md = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(202\d)\b", ln)
                    if md:
                        try:
                            cur_d = datetime(int(md.group(3)), int(md.group(2)), int(md.group(1))).date()
                        except Exception:
                            pass
                    mt = re.match(r"^(\d{2}):(\d{2})\s*\|\s*(.+?)\s+(?:vs\.?|-)\s+(.+)$", ln, re.I)
                    if mt:
                        dt_i = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                        t1, t2 = mt.group(3).strip(), re.split(r"\bReferees\b", mt.group(4), maxsplit=1)[0].strip()
                        k1, k2 = norm_team_py(t1), norm_team_py(t2)
                        pair = tuple(sorted((k1, k2)))
                        if (dt_i.strftime("%Y-%m-%d"), pair) not in seen:
                            seen.add((dt_i.strftime("%Y-%m-%d"), pair))
                            out.append({"dt": dt_i, "sport": "Hockey su ghiaccio", "comp": "ICE Hockey League", "t1": t1, "t2": t2, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})
    except Exception:
        pass
    print(f"🏒 ICE Hockey League extra fixtures: {len(out)}")
    return out


def _build_fixture_index(real_fixtures):
    by_pair, upcoming = {}, []
    for fx in real_fixtures:
        if fx.get("comp") == "__EXCLUDED__" or not fx.get("t1") or not fx.get("t2"):
            continue
        if not (MIN_DT <= fx["dt"] <= MAX_DT):
            continue
        upcoming.append(fx)
        for pk in fx.get("keys_list", []):
            by_pair.setdefault(pk, []).append(fx)
    return by_pair, upcoming


def _team_search_tokens(name):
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
        if fx["sport"] not in ("Calcio", "Basket & NBA", "Pallavolo", "Rugby", "Football Americano", "College Football", "Hockey su ghiaccio"):
            continue
        t1_toks, t2_toks = _team_search_tokens(fx["t1"]), _team_search_tokens(fx["t2"])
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


def _parse_dated_free_table(html_text, paese, ch_lbl, url_src, upcoming, by_pair):
    out, sp = [], BeautifulSoup(html_text or "", "html.parser")
    text = sp.get_text("\n")
    for raw in text.splitlines():
        ln = re.sub(r"\s+", " ", raw).strip()
        if len(ln) < 10 or NEWS_FALSE_POS_RE.search(ln):
            continue
        m_dt = re.search(r"(\d{1,2})[./](\d{1,2})(?:[./](202\d))?[^0-9]{1,8}(\d{1,2})(?:[:.](\d{2})|\s*uhr)\b", ln.lower())
        if m_dt:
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
                continue
            if re.search(r"ice\s+hockey|pustertal|bolzano|milano|villach|salzburg|ljubljana|graz|linz|fehervar", ln, re.I):
                m_ice = estrai_match_da_testo(re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", ln))
                if m_ice:
                    out.append((paese, ch_lbl, dt_ev.strftime("%Y-%m-%d %H:%M"), "Hockey su ghiaccio", "ICE Hockey League", m_ice, url_src))
                    continue
            hits = _find_fixtures_in_text(ln, upcoming, by_pair)
            for fx in hits:
                out.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url_src))
    return out


def test_wosti_sources(by_pair, upcoming):
    print("\n=== [TEST 1] WOSTI (Spagna / Italia / PT / FR / CA / JP) ===")
    results = []
    targets = [
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/canal/dazn-app-gratis", "Calcio"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/deporte/baloncesto", "Basket & NBA"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/deporte/voleibol", "Pallavolo"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/deporte/rugby-u", "Rugby"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.futbolenlatv.es/deporte/futbol-americano", "Football Americano"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.calcio-tv.com/canale/dazn-gratuito", "Calcio"),
    ]
    try:
        rw = http_get("https://www.wosti.com/", timeout=14, impersonate=True)
        print(f"  wosti.com HTTP {rw.status_code}")
        if rw.status_code == 200:
            for a in BeautifulSoup(rw.text, "html.parser").find_all("a", href=True):
                txt, href = a.get_text(" ", strip=True), a["href"]
                if any(k in txt.lower() for k in ("portugal", "france", "canada", "japan", "germany", "deutschland", "belg")):
                    print(f"    🔗 {txt} -> {href}")
    except Exception as e:
        print(f"  wosti.com err: {e}")

    for paese, ch_lbl, url, sp_hint in targets:
        try:
            r = http_get(url, timeout=16, impersonate=True)
            cnt_url = 0
            if r.status_code == 200:
                sp = BeautifulSoup(r.text, "html.parser")
                cur_date = NOW.date()
                for tr in sp.find_all("tr"):
                    row_txt = re.sub(r"\s+", " ", tr.get_text(" ", strip=True)).strip()
                    md = re.search(r"(\d{1,2})/(\d{1,2})/(202\d)", row_txt)
                    if md and len(row_txt) < 60:
                        try:
                            cur_date = datetime(int(md.group(3)), int(md.group(2)), int(md.group(1))).date()
                        except Exception:
                            pass
                        continue
                    if "dazn-app-gratis" not in url and "dazn-gratuito" not in url and not re.search(r"dazn\s+app\s+gratis|dazn\s+gratuito|ver\s+gratis|guardare\s+gratis", row_txt.lower()):
                        continue
                    mt = re.search(r"\b(\d{2}):(\d{2})\b", row_txt)
                    if not mt:
                        continue
                    hits = _find_fixtures_in_text(row_txt, upcoming, by_pair)
                    if hits:
                        for fx in hits[:1]:
                            results.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url))
                            cnt_url += 1
                    else:
                        results.append((paese, ch_lbl, f"{cur_date} {mt.group(1)}:{mt.group(2)}", sp_hint, "WOSTI", row_txt[:75], url))
                        cnt_url += 1
            print(f"  [{paese}] {url} -> HTTP {r.status_code}, trovati={cnt_url}")
        except Exception as e:
            print(f"  [{paese}] {url} -> ERR {e}")
    return results


def test_abema_and_dazn_official(by_pair, upcoming):
    print("\n=== [TEST 2] Pagine Ufficiali ABEMA & DAZN Freemium ===")
    results = []

    feature_urls = set()
    for u in ("https://abema.tv/genre/soccer", "https://abema.tv/sports"):
        try:
            r = http_get(u, headers={"User-Agent": HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=15, impersonate=True)
            print(f"  [ABEMA] {u} -> HTTP {r.status_code} (len={len(r.text)})")
            if r.status_code == 200:
                for m_f in re.findall(r"(?:https://abema\.tv)?/feature/[A-Za-z0-9_-]+", r.text):
                    feature_urls.add(urljoin("https://abema.tv/", m_f))
        except Exception as e:
            print(f"  [ABEMA] err {u}: {e}")
    for fu in sorted(feature_urls)[:8]:
        try:
            rf = http_get(fu, headers={"User-Agent": HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=14, impersonate=True)
            if rf.status_code != 200 or "無料" not in rf.text:
                continue
            for line in BeautifulSoup(rf.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", line).strip()
                if not ln or "ハイライト" in ln or "【再】" in ln:
                    continue
                for fx in _find_fixtures_in_text(ln, upcoming, by_pair, default_sport="Calcio"):
                    results.append(("Giappone ABEMA Free", "ABEMA Free (JP)", fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", fu))
        except Exception:
            pass

    dazn_pages = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/sport/Free"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home"),
        ("DAZN Free Germania", "DAZN Free Germania", "https://www.dazn.com/de-DE/sport/Free"),
        ("DAZN Free Austria", "DAZN Free Austria", "https://www.dazn.com/de-AT/sport/Free"),
        ("DAZN Free Svizzera", "DAZN Free Svizzera", "https://www.dazn.com/de-CH/sport/Free"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/sport/Free"),
        ("DAZN Free Portogallo", "DAZN Free Portogallo", "https://www.dazn.com/pt-PT/sport/Free"),
        ("DAZN Free Francia", "DAZN Free Francia", "https://www.dazn.com/fr-FR/sport/Free"),
        ("DAZN Free Belgio", "DAZN Free Belgio", "https://www.dazn.com/fr-BE/sport/Free"),
        ("DAZN Free Belgio", "DAZN Free Belgio", "https://www.dazn.com/nl-BE/sport/Free"),
        ("DAZN Free Canada", "DAZN Free Canada", "https://www.dazn.com/en-CA/sport/Free"),
        ("DAZN Free UK", "DAZN Free UK", "https://www.dazn.com/en-GB/sport/Free"),
        ("DAZN Free USA", "DAZN Free USA", "https://www.dazn.com/en-US/sport/Free"),
        ("DAZN Free Giappone", "DAZN Free Giappone", "https://www.dazn.com/ja-JP/sport/Free"),
    ]
    for paese, ch_lbl, url in dazn_pages:
        try:
            r = http_get(url, timeout=15, impersonate=True)
            txt = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True) if r.status_code == 200 else ""
            free_m = re.search(r"(?:Free on DAZN|Gratis op DAZN|Gratuit sur DAZN|Gratis su DAZN|Kostenlos auf DAZN|Gratis en DAZN|Gr[áa]tis na DAZN|Watch free)(.{0,1600})", txt, re.I)
            hits = _find_fixtures_in_text(free_m.group(1), upcoming, by_pair) if free_m else []
            for fx in hits:
                results.append((paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", url))
            print(f"  [{paese}] {url} -> HTTP {r.status_code}, len={len(txt)}, hits={len(hits)}")
        except Exception as e:
            print(f"  [{paese}] {url} -> ERR {e}")
    return results


def test_news_and_calendar_articles(by_pair, upcoming):
    print("\n=== [TEST 3] Notizie Multilingue & Articoli Calendari Free ===")
    results, seen = [], set()

    # 1. Feed RSS italiani che pubblicano spesso tabelle mensili DAZN Free
    direct_feeds = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.telefonino.net/feed/", r"dazn.*gratis|gratis.*dazn"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.melablog.it/feed/", r"dazn.*gratuit|eventi\s+gratuiti\s+su\s+dazn"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.tecnoandroid.it/feed/", r"dazn.*gratis|gratis.*dazn"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.neogol.com/feed/", r"laliga\s+gratis\s+en\s+dazn|en\s+abierto.*dazn"),
        ("DAZN Free Giappone", "DAZN Free Giappone", "https://www.rugbyjp.com/feed/", r"free\s+on\s+dazn"),
    ]
    for paese, ch_lbl, f_url, tit_pat in direct_feeds:
        try:
            r = http_get(f_url, timeout=15, impersonate=True)
            if r.status_code != 200 or "<item>" not in r.text:
                continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r.content).findall("./channel/item")[:10]:
                tit = it.findtext("title") or ""
                if not re.search(tit_pat, tit, re.I):
                    continue
                body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""
                if len(body) < 400 and it.findtext("link"):
                    ra = http_get(it.findtext("link").strip(), timeout=14, impersonate=True)
                    if ra.status_code == 200:
                        body = ra.text
                rows = _parse_dated_free_table(body, paese, ch_lbl, f_url, upcoming, by_pair)
                for row in rows:
                    if row[:6] not in seen:
                        seen.add(row[:6])
                        results.append(row)
                for fx in _find_fixtures_in_text(BeautifulSoup(body, "html.parser").get_text(" ", strip=True), upcoming, by_pair):
                    row = (paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", tit[:65])
                    if row[:6] not in seen:
                        seen.add(row[:6])
                        results.append(row)
        except Exception as e:
            print(f"  Err direct {f_url}: {e}")

    # 2. Google News RSS su tutte le lingue e competizioni richieste
    gnews_queries = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://news.google.com/rss/search?q=(%22gratis+su+dazn%22+OR+%22gratuiti+su+dazn%22+OR+%22in+chiaro+su+dazn%22)+when:7d&hl=it&gl=IT&ceid=IT:it"),
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://news.google.com/rss/search?q=site:dazn.com/it-IT/news+(gratis+OR+%22in+chiaro%22)+when:10d&hl=it&gl=IT&ceid=IT:it"),
        ("DAZN Free Germania", "DAZN Free Germania", "https://news.google.com/rss/search?q=site:dazn.com/de-DE/news+(%22dazn+kostenlos%22+OR+%22ohne+abo%22)+when:10d&hl=de&gl=DE&ceid=DE:de"),
        ("DAZN Free Germania", "DAZN Free Germania", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22gratis+auf+DAZN%22)+when:7d&hl=de&gl=DE&ceid=DE:de"),
        ("DAZN Free Austria", "DAZN Free Austria", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22gratis+auf+DAZN%22)+(%C3%B6sterreich+OR+austria+OR+champions+cup)+when:10d&hl=de&gl=AT&ceid=AT:de"),
        ("DAZN Free Svizzera", "DAZN Free Svizzera", "https://news.google.com/rss/search?q=(%22kostenlos+auf+DAZN%22+OR+%22gratuit+sur+DAZN%22)+(schweiz+OR+suisse)+when:10d&hl=de&gl=CH&ceid=CH:de"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://news.google.com/rss/search?q=(%22gratis+en+DAZN%22+OR+%22en+abierto+en+DAZN%22+OR+%22free+game+of+the+week%22+DAZN)+when:7d&hl=es&gl=ES&ceid=ES:es"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://news.google.com/rss/search?q=site:dazn.com/es-ES/news+(gratis+OR+%22en+abierto%22)+when:10d&hl=es&gl=ES&ceid=ES:es"),
        ("DAZN Free Portogallo", "DAZN Free Portogallo", "https://news.google.com/rss/search?q=(%22gr%C3%A1tis+na+DAZN%22+OR+%22gratuito+na+DAZN%22+OR+%22sinal+aberto%22+DAZN)+when:7d&hl=pt-PT&gl=PT&ceid=PT:pt-150"),
        ("DAZN Free Francia", "DAZN Free Francia", "https://news.google.com/rss/search?q=(%22gratuit+sur+DAZN%22+OR+%22gratuitement+sur+DAZN%22+OR+%22Free+Game+of+the+Week%22+DAZN)+when:7d&hl=fr&gl=FR&ceid=FR:fr"),
        ("DAZN Free Francia", "DAZN Free Francia", "https://news.google.com/rss/search?q=site:dazn.com/fr-FR/news+(gratuit+OR+%22Free+Game%22)+when:10d&hl=fr&gl=FR&ceid=FR:fr"),
        ("DAZN Free Belgio", "DAZN Free Belgio", "https://news.google.com/rss/search?q=(%22gratuit+sur+DAZN%22+OR+%22gratis+op+DAZN%22+OR+%22gratis+te+bekijken%22+DAZN)+when:7d&hl=nl&gl=BE&ceid=BE:nl"),
        ("DAZN Free Canada", "DAZN Free Canada", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22free+to+watch%22+DAZN)+canada+when:10d&hl=en-CA&gl=CA&ceid=CA:en"),
        ("DAZN Free UK", "DAZN Free UK", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22free+to+watch%22+DAZN)+(uk+OR+%22Champions+Cup%22+OR+%22Serie+A%22+OR+darts)+when:10d&hl=en-GB&gl=GB&ceid=GB:en"),
        ("DAZN Free USA", "DAZN Free USA", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+OR+%22watch+free%22+DAZN)+(%22Serie+A%22+OR+%22Intercontinental%22+OR+soccer)+when:10d&hl=en-US&gl=US&ceid=US:en"),
        ("Giappone ABEMA Free", "ABEMA Free (JP)", "https://news.google.com/rss/search?q=ABEMA+(%22%E7%84%A1%E6%96%99%E7%94%9F%E4%B8%AD%E7%B6%99%22+OR+%22%E7%84%A1%E6%96%99%E9%85%8D%E4%BF%A1%22+OR+%22%E4%BB%8A%E9%80%B1%E3%81%AE%E7%84%A1%E6%96%99%E8%A9%A6%E5%90%88%22)+when:7d&hl=ja&gl=JP&ceid=JP:ja"),
        ("DAZN Free Giappone", "DAZN Free Giappone", "https://news.google.com/rss/search?q=(%22free+on+DAZN%22+Japan+OR+(DAZN+%22%E7%84%A1%E6%96%99%22+(%E3%83%A9%E3%82%B0%E3%83%93%E3%83%BC+OR+%E3%83%9D%E3%83%AB%E3%83%88%E3%82%AC%E3%83%AB+OR+NFL)))+when:10d&hl=ja&gl=JP&ceid=JP:ja"),
    ]
    for paese, ch_lbl, rss_url in gnews_queries:
        try:
            r = http_get(rss_url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=15, impersonate=False)
            if r.status_code != 200 or "<item>" not in r.text:
                print(f"  [{paese}] HTTP {r.status_code} (0 items)")
                continue
            items = ET.fromstring(r.content).findall("./channel/item")
            matched_cnt = 0
            for it in items[:15]:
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
                for fx in _find_fixtures_in_text(blob, upcoming, by_pair):
                    row = (paese, ch_lbl, fx["dt"].strftime("%Y-%m-%d %H:%M"), fx["sport"], fx["comp"], f"{fx['t1']} - {fx['t2']}", tit[:65])
                    if row[:6] not in seen:
                        seen.add(row[:6])
                        matched_cnt += 1
                        results.append(row)
            print(f"  [{paese}] GNews items={len(items)}, match estratti={matched_cnt}")
        except Exception as e:
            print(f"  [{paese}] GNews err: {e}")
    return results


def main():
    real_fixtures = scarica_calendari_reali() + fetch_ice_hockey_fixtures()
    by_pair, upcoming = _build_fixture_index(real_fixtures)
    print(f"📦 Fixtures reali attive (7 gg): {len(upcoming)}")

    r1 = test_wosti_sources(by_pair, upcoming)
    r2 = test_abema_and_dazn_official(by_pair, upcoming)
    r3 = test_news_and_calendar_articles(by_pair, upcoming)

    all_rows = sorted(set(r1 + r2 + r3))
    print("\n================ RIEPILOGO EVENTI FREE TROVATI ================")
    for row in all_rows:
        print(f"  • [{row[0]}] {row[2]} | {row[3]} | {row[4]} | {row[5]} ({row[1]}) <- {row[6]}")
    print(f"\n✅ Totale eventi estratti dal test: {len(all_rows)}")


if __name__ == "__main__":
    main()
