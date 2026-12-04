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
    for url in (
        "https://www.futbolenlatv.es/canal/dazn-app-gratis",
        "https://www.futbolenlatv.es/otros-deportes",
    ):
        try:
            st, txt = get_page(url, "es-ES,es;q=0.9")
            print(f"URL: {url} -> status={st}, len={len(txt)}")
            if st != 200:
                continue
            sp = BeautifulSoup(txt, "html.parser")
            rows = sp.find_all("tr")
            found = []
            cur_date = ""
            for tr in rows:
                t_row = re.sub(r"\s+", " ", tr.get_text(" | ", strip=True))
                if not t_row:
                    continue
                if re.search(r"\b\d{2}/\d{2}/\d{4}\b", t_row) and len(t_row) < 50:
                    cur_date = t_row
                    continue
                if "otros-deportes" in url and "app gratis" not in t_row.lower():
                    continue
                if re.search(r"\b\d{1,2}:\d{2}\b", t_row):
                    found.append(f"[{cur_date}] {t_row}")
            print(f"Trovate {len(found)} righe:")
            for line in found[:30]:
                print("  •", line[:150])
        except Exception as e:
            print(f"Errore {url}: {e}")


def test_dazn_it_news():
    print("\n=== 2. DIGITAL-NEWS & DAZN IT (DAZN FREE IT) ===")
    try:
        st, txt = get_page("https://www.digital-news.it/news/dazn", "it-IT,it;q=0.9")
        print(f"digital-news/dazn -> status={st}")
        if st == 200:
            links = []
            for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.digital-news.it/", a["href"])
                t = a.get_text(" ", strip=True)
                if "/news/" in h and re.search(r"gratis|free|senza abbonamento", f"{t} {h}", re.I) and h not in links:
                    links.append(h)
            print(f"Articoli GRATIS trovati: {links[:3]}")
            for u in links[:2]:
                su, tu = get_page(u, "it-IT,it;q=0.9")
                print(f"  Articolo {u} -> status={su}")
                if su == 200:
                    sp = BeautifulSoup(tu, "html.parser")
                    art = sp.find("article") or sp
                    lines = [re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in art.find_all(["p", "li", "h3", "h4"])]
                    ev_lines = [l for l in lines if re.search(r"(?:\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s+(?:dicembre|gennaio)|vs\b| - )", l, re.I)]
                    for l in ev_lines[:25]:
                        print("    •", l[:150])
    except Exception as e:
        print(f"Errore digital-news: {e}")

    try:
        st, txt = get_page("https://www.dazn.com/it-IT/news", "it-IT,it;q=0.9")
        print(f"dazn.com/it-IT/news -> status={st}")
        if st == 200:
            links = []
            for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.dazn.com", a["href"])
                t = a.get_text(" ", strip=True)
                if "/news/" in h and re.search(r"gratis|free|chiaro|senza-abbonamento", f"{t} {h}", re.I) and h not in links:
                    links.append(h)
            print(f"Link DAZN IT gratis: {links[:4]}")
    except Exception as e:
        print(f"Errore dazn IT news: {e}")


def test_dazn_de_fr_news():
    for label, base_urls, kw_pat in (
        ("3. DAZN DE NEWS", ["https://www.dazn.com/de-DE/news", "https://www.dazn.com/de-DE/news/fussball"], r"kostenlos|ohne-abo|gratis"),
        ("4. DAZN FR NEWS", ["https://www.dazn.com/fr-FR/news"], r"dazn-open|gratuit|free"),
    ):
        print(f"\n=== {label} ===")
        links = []
        for u in base_urls:
            try:
                st, txt = get_page(u)
                print(f"URL: {u} -> status={st}")
                if st != 200:
                    continue
                for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True):
                    h = urljoin("https://www.dazn.com", a["href"])
                    t = a.get_text(" ", strip=True)
                    if "/news/" in h and re.search(kw_pat, f"{t} {h}", re.I) and h not in links:
                        links.append(h)
            except Exception as e:
                print(f"Errore {u}: {e}")
        print(f"Articoli trovati: {links[:4]}")
        for art_u in links[:2]:
            try:
                st, txt = get_page(art_u)
                print(f"  Articolo {art_u} -> status={st}")
                if st != 200:
                    continue
                sp = BeautifulSoup(txt, "html.parser")
                lines = [re.sub(r"\s+", " ", x.get_text(" ", strip=True)) for x in sp.find_all(["p", "li", "tr", "h2", "h3"])]
                shown = 0
                for l in lines:
                    if re.search(r"(?:\d{1,2}\.\d{1,2}\.|\d{1,2}[h:]\d{2}|vs\.?\b|\s[-–—]\s)", l, re.I) and len(l) < 180:
                        print("    •", l)
                        shown += 1
                        if shown >= 25:
                            break
            except Exception as e:
                print(f"  Errore articolo: {e}")


def test_dazn_api_and_home():
    print("\n=== 5. DAZN /home & EPG API (BE / PT / CA / DE / FR / IT / ES) ===")
    d1 = NOW.strftime("%Y-%m-%d")
    d2 = (NOW + timedelta(days=7)).strftime("%Y-%m-%d")
    for cc, path in (("BE", "en-BE"), ("PT", "pt-PT"), ("CA", "en-CA"), ("DE", "de-DE"), ("FR", "fr-FR"), ("IT", "it-IT"), ("ES", "es-ES")):
        try:
            st, txt = get_page(f"https://www.dazn.com/{path}/home")
            has_free_lbl = "free on dazn" in txt.lower() or "watch for free" in txt.lower() or "free to watch" in txt.lower() or "gratis" in txt.lower()
            next_data = BeautifulSoup(txt, "html.parser").find("script", id="__NEXT_DATA__")
            titles = []
            if next_data and next_data.string:
                def walk(o):
                    if isinstance(o, dict):
                        t = o.get("title") or o.get("name")
                        ent = str(o.get("entitlements") or o.get("isFree") or o.get("freeToWatch") or "").lower()
                        if isinstance(t, str) and (" - " in t or " vs " in t.lower() or " x " in t.lower()) and ("free" in ent or "true" in ent):
                            titles.append(t)
                        for v in o.values():
                            walk(v)
                    elif isinstance(o, list):
                        for v in o:
                            walk(v)
                walk(json.loads(next_data.string))
            print(f"  /home {cc}: status={st}, len={len(txt)}, free_label={has_free_lbl}, __NEXT_DATA__={'si' if next_data else 'no'}, free_titles={len(titles)}")
            for t in titles[:10]:
                print("    •", t)
        except Exception as e:
            print(f"  /home {cc} errore: {e}")

        try:
            api_url = f"https://epg.discovery.indazn.com/{cc.lower()}/v3/epgWithDatesRange?country={cc}&languageCode=en&openBrowse=true&timeZoneOffset=60&startDate={d1}&endDate={d2}"
            st_api, txt_api = get_page(api_url)
            print(f"  EPG API {cc}: status={st_api}, len={len(txt_api)}, sample={txt_api[:120].replace(chr(10), ' ')}")
        except Exception as e:
            print(f"  EPG API {cc} errore: {e}")


def test_abema_jp():
    print("\n=== 6. ABEMA JP ===")
    url = "https://abema.tv/feature/8uTS3SadDwvqMH?moduleType=0"
    try:
        st, txt = get_page(url, "ja,en;q=0.8")
        print(f"ABEMA status={st}, len={len(txt)}")
        if st == 200:
            sp = BeautifulSoup(txt, "html.parser")
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            matches = [l for l in lines if re.search(r"(?:\bvs\b|対|\d{1,2}\.\d{1,2}\s+\w{3}|\d{1,2}:\d{2})", l, re.I)]
            print(f"Righe match trovate nel testo: {len(matches)}")
            for m in matches[:25]:
                print("  •", m[:140])
            if not matches:
                print("Prime righe HTML:", lines[:10])
    except Exception as e:
        print(f"Errore ABEMA: {e}")


if __name__ == "__main__":
    test_futbolenlatv_es()
    test_dazn_it_news()
    test_dazn_de_fr_news()
    test_dazn_api_and_home()
    test_abema_jp()
