import json
import re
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


def get_page(url, lang="en-US,en;q=0.9", accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", use_cffi=True):
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": accept,
        "Accept-Language": lang,
    }
    if use_cffi and cffi_requests is not None:
        try:
            r = cffi_requests.get(url, headers=hdrs, timeout=20, impersonate="chrome")
            return r.status_code, r.text
        except Exception:
            pass
    r = requests.get(url, headers=hdrs, timeout=20)
    return r.status_code, r.text


def test_futbolenlatv():
    print("\n=== 1. FUTBOLENLATV (ES) ===")
    for uc in (True, False):
        st, txt = get_page("https://www.futbolenlatv.es/", "es-ES,es;q=0.9", use_cffi=uc)
        st2, txt2 = get_page("https://www.futbolenlatv.es/canal/dazn-app-gratis", "es-ES,es;q=0.9", use_cffi=uc)
        print(f"cffi={uc}: home={st} (len={len(txt)}), dazn-gratis={st2} (len={len(txt2)})")


def test_dazn_epg_and_rail():
    print("\n=== 2. DAZN EPG (openBrowse=true, 5gg) & RAIL-ROUTER ===")
    d1 = NOW.strftime("%Y-%m-%d")
    d2 = (NOW + timedelta(days=5)).strftime("%Y-%m-%d")
    for cc in ("BE", "PT", "CA", "DE", "FR", "IT", "ES"):
        try:
            api_url = f"https://epg.discovery.indazn.com/{cc.lower()}/v3/epgWithDatesRange?country={cc.lower()}&languageCode=en&openBrowse=true&timeZoneOffset=60&startDate={d1}&endDate={d2}"
            st, txt = get_page(api_url, accept="application/json")
            if st == 200:
                data = json.loads(txt)
                tiles = []
                def walk(o):
                    if isinstance(o, dict):
                        if "Title" in o and ("Start" in o or "StartTime" in o):
                            tiles.append(o)
                        for v in o.values():
                            walk(v)
                    elif isinstance(o, list):
                        for v in o:
                            walk(v)
                walk(data)
                free_tiles = [t for t in tiles if any(w in json.dumps(t).lower() for w in ('"isfree": true', '"isfree":true', 'freemium', '"free"'))]
                print(f"EPG {cc}: status=200, tiles={len(tiles)}, free={len(free_tiles)}")
                for ft in free_tiles[:6]:
                    comp = (ft.get("Competition") or {}).get("Title", "") if isinstance(ft.get("Competition"), dict) else ""
                    print(f"  • [{ft.get('Start')}] {comp} | {ft.get('Title')}")
                if not free_tiles and tiles:
                    print("  Sample[0]:", json.dumps({k: tiles[0][k] for k in list(tiles[0].keys())[:10]}, ensure_ascii=False)[:180])
            else:
                print(f"EPG {cc}: status={st}, msg={txt[:110]}")
        except Exception as e:
            print(f"EPG {cc} err: {e}")

        try:
            r_url = f"https://rail-router.discovery.indazn.com/eu/v10/Rail?platform=web&id=Livetvschedule&country={cc}&languageCode=en"
            st_r, txt_r = get_page(r_url, accept="application/json")
            print(f"  Rail {cc}: status={st_r}, len={len(txt_r)}, sample={txt_r[:100].replace(chr(10), ' ')}")
        except Exception as e:
            print(f"  Rail {cc} err: {e}")


def test_dazn_news_nextdata():
    print("\n=== 3. DAZN NEWS DE / FR / IT (link da __NEXT_DATA__ o HTML) ===")
    for cc, url, pat in (
        ("DE", "https://www.dazn.com/de-DE/news", r"kostenlos|ohne-abo|gratis|programm"),
        ("FR", "https://www.dazn.com/fr-FR/news", r"dazn-open|gratuit|free|programme"),
        ("IT", "https://www.dazn.com/it-IT/news", r"gratis|free|chiaro|senza-abbonamento"),
    ):
        st, txt = get_page(url)
        slugs = list(dict.fromkeys(re.findall(r'"(/[^"]*?/news/[^"]+)"', txt)))
        matched = [s for s in slugs if re.search(pat, s, re.I)]
        print(f"News {cc}: status={st}, news_paths_in_json={len(slugs)}, matched={matched[:4]}")


def test_soccer_king():
    print("\n=== 4. SOCCER-KING JP (ABEMA FREE) ===")
    for u in ("https://www.soccer-king.jp/", "https://www.soccer-king.jp/news/world", "https://www.soccer-king.jp/feed"):
        st, txt = get_page(u, "ja,en;q=0.8")
        print(f"URL {u} -> status={st}, len={len(txt)}")
        if st == 200:
            urls = []
            for m in re.findall(r'https?://www\.soccer-king\.jp/news/world/[a-z]+/\d+/\d+\.html', txt):
                if m not in urls:
                    urls.append(m)
            print(f"  Articoli world trovati: {len(urls)}")
            checked = 0
            for au in urls[:15]:
                sa, ta = get_page(au, "ja,en;q=0.8")
                if sa == 200 and ("abema（無料）" in ta.lower() or "free match" in ta.lower() or "放送・配信" in ta):
                    checked += 1
                    print(f"  MATCH PAGE: {au}")
                    lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(ta, "html.parser").get_text("\n").splitlines() if x.strip()]
                    for i, l in enumerate(lines):
                        if "abema（無料）" in l.lower() or "free match" in l.lower():
                            print("    •", " | ".join(lines[max(0, i - 3):min(len(lines), i + 2)])[:130])
            if checked:
                break


if __name__ == "__main__":
    test_futbolenlatv()
    test_dazn_epg_and_rail()
    test_dazn_news_nextdata()
    test_soccer_king()
