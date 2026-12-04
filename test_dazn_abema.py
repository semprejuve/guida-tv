import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

ROME_TZ = ZoneInfo("Europe/Rome")
NOW = datetime.now(ROME_TZ)


def get_page(url, lang="en-US,en;q=0.9"):
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept-Language": lang,
    }
    if cffi_requests is not None:
        try:
            r = cffi_requests.get(url, headers=hdrs, timeout=20, impersonate="chrome")
            return r.status_code, r.text
        except Exception:
            pass
    r = requests.get(url, headers=hdrs, timeout=20)
    return r.status_code, r.text


def test_futbolenlatv_es():
    print("\n=== 1. FUTBOLENLATV (DAZN APP GRATIS ES) ===")
    urls = [
        "https://www.futbolenlatv.es/canal/dazn-app-gratis",
        "https://www.futbolenlatv.es/deportes",
        "https://www.futbolenlatv.es/baloncesto",
        "https://www.futbolenlatv.es/futbol-americano",
    ]
    for url in urls:
        try:
            st, txt = get_page(url, "es-ES,es;q=0.9")
            if st != 200:
                print(f"URL: {url} -> status={st}")
                continue
            sp = BeautifulSoup(txt, "html.parser")
            found = []
            cur_date = ""
            for tr in sp.find_all("tr"):
                t_row = re.sub(r"\s+", " ", tr.get_text(" | ", strip=True))
                if not t_row:
                    continue
                if re.search(r"\b\d{2}/\d{2}/\d{4}\b", t_row) and len(t_row) < 60:
                    cur_date = t_row
                    continue
                if "dazn-app-gratis" not in url and "app gratis" not in t_row.lower():
                    continue
                if re.search(r"\b\d{1,2}:\d{2}\b", t_row):
                    found.append(f"[{cur_date}] {t_row}")
            print(f"URL: {url} -> status=200, righe={len(found)}")
            for line in found[:12]:
                print("  •", line[:140])
        except Exception as e:
            print(f"Errore {url}: {e}")


def test_digital_news_it():
    print("\n=== 2. DIGITAL-NEWS DAZN FREE IT ===")
    try:
        st, txt = get_page("https://www.digital-news.it/news/dazn", "it-IT,it;q=0.9")
        if st != 200:
            print(f"status={st}")
            return
        links = []
        for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True):
            h = urljoin("https://www.digital-news.it/", a["href"])
            t = a.get_text(" ", strip=True)
            if "/news/" in h and re.search(r"gratis|free|senza abbonamento", f"{t} {h}", re.I) and h not in links:
                links.append(h)
        print(f"Articoli trovati: {len(links)}")
        for u in links[:1]:
            su, tu = get_page(u, "it-IT,it;q=0.9")
            if su == 200:
                sp = BeautifulSoup(tu, "html.parser")
                art = sp.find("article") or sp
                rows = []
                for blk in art.find_all(["p", "li", "tr"]):
                    for ln in blk.get_text(" | ", strip=True).splitlines():
                        ln = re.sub(r"\s+", " ", ln).strip()
                        if re.match(r"^\d{2}/\d{2}/\d{4}\s*-\s*(?:\d{2}:\d{2}|Da definire)", ln, re.I):
                            rows.append(ln)
                print(f"Righe tabella DD/MM/YYYY estratte: {len(rows)}")
                for r_txt in rows[:6]:
                    print("  •", r_txt[:130])
                if len(rows) > 6:
                    print("  ... ultima:", rows[-1][:130])
    except Exception as e:
        print(f"Errore: {e}")


def test_dazn_epg_api():
    print("\n=== 3. DAZN EPG API & RAIL-ROUTER (BE / PT / CA / DE / FR / IT / ES) ===")
    d1 = NOW.strftime("%Y-%m-%d")
    d2 = (NOW + timedelta(days=5)).strftime("%Y-%m-%d")
    for cc in ("BE", "PT", "CA", "DE", "FR", "IT", "ES"):
        try:
            api_url = f"https://epg.discovery.indazn.com/{cc.lower()}/v3/epgWithDatesRange?country={cc.lower()}&languageCode=en&openBrowse=false&timeZoneOffset=60&startDate={d1}&endDate={d2}"
            st, txt = get_page(api_url)
            if st != 200:
                print(f"EPG {cc}: status={st}, msg={txt[:120]}")
                continue
            data = json.loads(txt)
            tiles = []
            def collect_tiles(obj):
                if isinstance(obj, dict):
                    if "Title" in obj and ("Start" in obj or "StartTime" in obj):
                        tiles.append(obj)
                    for v in obj.values():
                        collect_tiles(v)
                elif isinstance(obj, list):
                    for v in obj:
                        collect_tiles(v)
            collect_tiles(data)
            free_tiles = []
            for t in tiles:
                ent = json.dumps(t).lower()
                if '"isfree": true' in ent or '"isfree":true' in ent or 'freemium' in ent or '"free"' in ent:
                    free_tiles.append(t)
            sample_keys = list(tiles[0].keys()) if tiles else list(data.keys())
            print(f"EPG {cc}: status=200, totale_tiles={len(tiles)}, free_tiles={len(free_tiles)}, keys={sample_keys[:10]}")
            for ft in free_tiles[:8]:
                comp = (ft.get("Competition") or {}).get("Title", "") if isinstance(ft.get("Competition"), dict) else ""
                print(f"  • [{ft.get('Start')}] {comp} | {ft.get('Title')} | ent={ft.get('Entitlements') or ft.get('IsFree') or ft.get('AccessType')}")
            if not free_tiles and tiles:
                t0 = tiles[0]
                print("  Sample tile[0]:", json.dumps({k: t0[k] for k in list(t0.keys())[:14]}, ensure_ascii=False)[:220])
        except Exception as e:
            print(f"EPG {cc} errore: {e}")

        try:
            r_url = f"https://rail-router.discovery.indazn.com/eu/v10/Rail?platform=web&id=Livetvschedule&country={cc}&languageCode=en"
            st_r, txt_r = get_page(r_url)
            print(f"  Rail {cc}: status={st_r}, len={len(txt_r)}")
        except Exception as e:
            print(f"  Rail {cc} errore: {e}")


def test_soccer_king_abema():
    print("\n=== 4. SOCCER-KING JP (ABEMA FREE) ===")
    try:
        st, txt = get_page("https://www.soccer-king.jp/?s=%E6%94%BE%E9%80%81%E3%83%BB%E9%85%8D%E4%BF%A1%E6%83%85%E5%A0%B1", "ja,en;q=0.8")
        print(f"Search status={st}, len={len(txt)}")
        if st != 200:
            return
        art_urls = []
        for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True):
            h = urljoin("https://www.soccer-king.jp/", a["href"])
            t = a.get_text(" ", strip=True)
            if "broadcast" in h.lower() or "放送" in t or "配信情報" in t:
                if h not in art_urls:
                    art_urls.append(h)
        print(f"Articoli trovati: {art_urls[:5]}")
        for u in art_urls[:3]:
            su, tu = get_page(u, "ja,en;q=0.8")
            print(f"  {u} -> status={su}")
            if su == 200:
                sp = BeautifulSoup(tu, "html.parser")
                lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
                for i, l in enumerate(lines):
                    if "abema（無料）" in l.lower() or "free match" in l.lower():
                        ctx = " | ".join(lines[max(0, i - 3):min(len(lines), i + 2)])
                        print("    •", ctx[:140])
    except Exception as e:
        print(f"Errore soccer-king: {e}")


if __name__ == "__main__":
    test_futbolenlatv_es()
    test_digital_news_it()
    test_dazn_epg_api()
    test_soccer_king_abema()
