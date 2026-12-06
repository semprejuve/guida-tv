import concurrent.futures
import gzip
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import requests
from dati_tv import *
from fonti_italia_eu import (
    scarica_albania_sport,
    scarica_arena_sport_ufficiale,
    scarica_digisport_ro_online,
    scarica_guide_italiane,
    scarica_raiplay_sport,
    scarica_rsi_play,
    scarica_rtp_play,
    scarica_uk_live_sources,
)
from fonti_mondo import (
    scarica_auvaromaia_br,
    scarica_azerbaijan_e_armenia,
    scarica_fotmob_multi_e_livesoccertv,
    scarica_gfesporte_br,
    scarica_icc_tv_cricket,
    scarica_livesportsontv_usa_canada,
    scarica_portal_midia_esporte_br,
    scarica_worldsoccertalk_usa,
    scarica_youtube_streams,
)


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (ESPN Calcio/US/Tennis/Rugby/UFC -10/+7 gg + OpenLigaDB)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/por.1", "Calcio", "Liga Portugal"),
        ("soccer/ned.1", "Calcio", "Eredivisie"), ("soccer/bel.1", "Calcio", "Campionato Belga"), ("soccer/tur.1", "Calcio", "Campionato Turco"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.europa", "Calcio", "Europa League"),
        ("soccer/uefa.europa.conf", "Calcio", "Conference League"), ("soccer/uefa.nations", "Calcio", "Nations League"),
        ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/arg.1", "Calcio", "Campionato Argentino"),
        ("soccer/conmebol.libertadores", "Calcio", "Coppa Libertadores"), ("soccer/conmebol.sudamericana", "Calcio", "Coppa Sudamericana"),
        ("soccer/fifa.world", "Calcio", "Mondiali"),
        ("basketball/nba", "Basket & NBA", "NBA"),
        ("basketball/mens-college-basketball", "College Basket (NCAA)", "NCAA Basket"),
        ("football/nfl", "Football Americano", "NFL"),
        ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"),
        ("tennis/atp", "Tennis", "ATP"), ("tennis/wta", "Tennis", "WTA"),
        ("rugby/270557", "Rugby", "United Rugby Championship"),
        ("rugby/271937", "Rugby", "Champions Cup"),
        ("rugby/272073", "Rugby", "Challenge Cup"),
        ("rugby/270559", "Rugby", "Top 14"),
        ("rugby/267979", "Rugby", "Premiership Rugby"),
        ("rugby/180659", "Rugby", "Sei Nazioni"),
        ("mma/ufc", "UFC & MMA", "UFC"),
    ]
    start_ref = MIN_DT - timedelta(days=10)
    months = sorted({(start_ref + timedelta(days=d)).strftime("%Y%m") for d in range(18)})
    date_range_str = f"{start_ref.strftime('%Y%m%d')}-{MAX_DT.strftime('%Y%m%d')}"
    fixtures = []
    sess = requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            if sport == "UFC & MMA":
                dt_raw = ev.get("date") or ""
                ev_name = (ev.get("name") or "").strip()
                if not dt_raw or not ev_name: continue
                try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                except Exception: continue
                if start_ref <= dt_rome <= MAX_DT:
                    out.append({"dt": dt_rome, "sport": "UFC & MMA", "comp": "UFC", "t1": ev_name, "t2": "", "keys_list": [], "team_keys": set(), "nets": set()})
                continue

            if sport == "Tennis" and ev.get("groupings"):
                tourn_name = (ev.get("name") or comp_lbl).strip()
                for grp in ev.get("groupings", []):
                    for comp in grp.get("competitions", []):
                        dt_raw = comp.get("date") or ev.get("date") or ""
                        competitors = comp.get("competitors") or []
                        if not dt_raw or len(competitors) < 2: continue
                        t1 = ((competitors[0].get("athlete") or {}).get("displayName") or "").strip()
                        t2 = ((competitors[1].get("athlete") or {}).get("displayName") or "").strip()
                        if not t1 or not t2: continue
                        try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception: continue
                        if start_ref <= dt_rome <= MAX_DT:
                            k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                            ln1, ln2 = norm_team_py(t1.split()[-1]), norm_team_py(t2.split()[-1])
                            keys_t = {k_full}
                            if len(ln1) >= 3 and len(ln2) >= 3 and ln1 != ln2:
                                keys_t.add(tuple(sorted((ln1, ln2))))
                            out.append({"dt": dt_rome, "sport": "Tennis", "comp": tourn_name, "t1": t1, "t2": t2, "keys_list": list(keys_t), "team_keys": {ln1, ln2}, "nets": set()})
                continue

            dt_raw, comps = ev.get("date") or "", ev.get("competitions") or []
            if not dt_raw or not comps or len(comps[0].get("competitors") or []) < 2: continue
            c0 = comps[0]
            competitors = c0["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1 = (ht.get("displayName") or ht.get("shortDisplayName") or ht.get("name") or "").strip()
            t2 = (at.get("displayName") or at.get("shortDisplayName") or at.get("name") or "").strip()
            if not t1 or not t2 or t1.upper() == "TBD" or t2.upper() == "TBD": continue
            nets = set()
            for br in (c0.get("broadcasts") or []):
                for nm in (br.get("names") or []):
                    if nm: nets.add(str(nm).strip().upper())
            for gb in (c0.get("geoBroadcasts") or []):
                nm = ((gb.get("media") or {}).get("shortName") or "").strip()
                if nm: nets.add(nm.upper())
            try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception: continue
            if start_ref <= dt_rome <= MAX_DT:
                k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                s1, s2 = (ht.get("shortDisplayName") or ht.get("name") or t1), (at.get("shortDisplayName") or at.get("name") or t2)
                k_short = tuple(sorted((norm_team_py(s1), norm_team_py(s2))))
                keys_set = {k_full, k_short}
                t_keys = {norm_team_py(t1), norm_team_py(t2), norm_team_py(s1), norm_team_py(s2)}
                if sport == "Rugby":
                    n1 = {norm_team_py(x) for x in (t1, s1, ht.get("name") or "") if len(norm_team_py(x)) >= 4}
                    n2 = {norm_team_py(x) for x in (t2, s2, at.get("name") or "") if len(norm_team_py(x)) >= 4}
                    for a in n1:
                        for b in n2:
                            if a != b:
                                keys_set.add(tuple(sorted((a, b))))
                    t_keys.update(n1 | n2)
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list(keys_set), "team_keys": t_keys, "nets": nets})
        return out

    def fetch_espn(path, sport, comp_lbl, date_param):
        out = []
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={date_param}&limit=250", timeout=(6, 12))
            if r.ok: out.extend(parse_espn_events(r.json(), sport, comp_lbl))
            if not out and (date_param == NOW.strftime("%Y%m") or path.startswith(("rugby/", "mma/"))):
                r2 = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=200", timeout=(6, 12))
                if r2.ok: out.extend(parse_espn_events(r2.json(), sport, comp_lbl))
        except Exception:
            pass
        return out

    espn_tasks = []
    for p, s, c in leagues:
        if p.startswith(("rugby/", "mma/")):
            espn_tasks.append((p, s, c, date_range_str))
        else:
            for ym in months:
                espn_tasks.append((p, s, c, ym))

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = [ex.submit(fetch_espn, p, s, c, dp) for p, s, c, dp in espn_tasks]
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try: fixtures.extend(fut.result())
        except Exception: pass
    ex.shutdown(wait=False, cancel_futures=True)

    for ol_slug, ol_comp in (("bl1", "Bundesliga"), ("dfb", "Coppa di Germania")):
        try:
            r = sess.get(f"https://api.openligadb.de/getmatchdata/{ol_slug}", timeout=(6, 12))
            if r.ok:
                for mt in r.json():
                    utc_s, t1, t2 = mt.get("matchDateTimeUTC") or "", ((mt.get("team1") or {}).get("teamName") or "").strip(), ((mt.get("team2") or {}).get("teamName") or "").strip()
                    if not utc_s or not t1 or not t2: continue
                    dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if start_ref <= dt_rome <= MAX_DT:
                        k1, k2 = norm_team_py(t1), norm_team_py(t2)
                        fixtures.append({"dt": dt_rome, "sport": "Calcio", "comp": ol_comp, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
        except Exception:
            pass

    print(f"✅ Calendari reali base caricati: {len(fixtures)} partite")
    return fixtures


def _is_tv8_differita(date_str, sport, title_low, has_live, dt, tv8_differite, tv8_dirette):
    if re.search(r"\bdifferit|\breplica\b|\bsintesi\b|\bhighlights\b", title_low): return True
    mins = dt.hour * 60 + dt.minute
    for d_str, sp_l, o_l in tv8_dirette:
        if d_str == date_str and (not sp_l or sp_l == sport) and abs(mins - (int(o_l[:2]) * 60 + int(o_l[3:]))) <= 60:
            return False
    for d_str, sp_d, o_d, info_d in tv8_differite:
        if d_str != date_str: continue
        if o_d and abs(mins - (int(o_d[:2]) * 60 + int(o_d[3:]))) <= 75: return True
        if sport in ("Formula 1", "MotoGP") and (sp_d == sport or sport.lower().replace(" ", "") in info_d.replace(" ", "")): return True
        if sport == "Calcio" and ("calcio" in info_d or "europa league" in info_d or "conference" in info_d): return True
    if sport in ("Formula 1", "MotoGP") and not has_live: return True
    if sport == "Calcio" and not has_live and (dt.hour >= 22 or dt.hour < 18): return True
    return False
    def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati = []
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    it_events, it_dates = it_events or [], it_dates or set()
    rai_sport_it_slots = {(e["data"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events if e.get("canale") == "Rai Sport" and not e.get("_epg")}
    NO_ARCHIVE_SPORTS = {"Formula 1", "MotoGP", "Atletica", "Nuoto", "Vela", "Snooker & Darts", "Sci Alpino", "Snowboard", "Biathlon & Fondo", "Ciclismo", "Golf", "Tennis"}
    PLEX_EXCLUDE_CH_RE = r"\b(?:poker|wpt|tna|wwe|impact|billiard|cornhole|fishing|hunting|fubo|nascar|pbr|rodeo|golfpass|pickleball|news|weather|fox\s+soul|real\s+madrid\s+tv|chelsea|barca)\b"

    def parse_single_feed(paese_key, cfg, epg_url):
        paese_base = cfg.get("paese_label", paese_key)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            val = (nome_can, info["link"], info.get("paese_override", paese_base), info.get("sport_only", False), info.get("tipo", "free"), False)
            for cid_raw in info.get("ids", []): ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []): alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val

        local_res = []
        try:
            resp = requests.get(epg_url, timeout=(15, 45), headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
        except Exception as e:
            print(f"⚠️ Errore EPG {paese_key}: {e}")
            return local_res, 0

        matched_ids, count, root = {}, 0, None
        auto_plex_chans = set()
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                for event_xml, elem in ET.iterparse(gz, events=("start", "end")):
                    if event_xml == "start":
                        if root is None: root = elem
                        continue
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        cid_low = cid.strip().lower()
                        if cid_low in ids_map:
                            matched_ids[cid] = ids_map[cid_low]
                        else:
                            found_dn = ""
                            for dn in elem.findall("display-name"):
                                raw_dn = (dn.text or "").strip()
                                k = re.sub(r"\s+", " ", raw_dn.lower())
                                if not found_dn and raw_dn:
                                    found_dn = raw_dn
                                if k in alias_map:
                                    matched_ids[cid] = alias_map[k]
                                    break
                            if cid not in matched_ids and paese_key == "USA (Plex Free)" and found_dn:
                                if not re.search(PLEX_EXCLUDE_CH_RE, found_dn.lower()):
                                    matched_ids[cid] = (found_dn, "https://watch.plex.tv/live-tv", "USA", True, "free", True)
                        elem.clear()
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid in matched_ids:
                            s = (elem.attrib.get("start") or "").strip()
                            if s and " " not in s: s = s[:14] + " +0000"
                            try: dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
                            except Exception: dt = None
                            if dt and MIN_DT <= dt <= MAX_DT:
                                title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
                                cats = " ".join((c.text or "") for c in elem.findall("category"))
                                if elem.find("previously-shown") is None and not re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower()):
                                    nc, lk, paese_eff, sport_only, tipo_ch, is_auto = matched_ids[cid]
                                    title_sub, full_text = f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip()
                                    has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:300]}".lower()))

                                    skip = False
                                    if is_auto and not has_live: skip = True
                                    elif paese_eff == "Portogallo" and nc.startswith("DAZN ") and not has_live: skip = True
                                    elif nc == "Das Erste" and "sportschau" in title.lower() and not re.search(r"\blive\b", title.lower()): skip = True
                                    elif nc in ("Eurosport 1 DE", "Eurosport 2 DE", "Eurosport 1 IT", "Eurosport 2 IT") and not has_live: skip = True
                                    elif nc in ("Sky Sport F1", "Sky Sport MotoGP", "Sky Sport Golf", "Sky Sport Tennis", "Sky Sport Tennis DE") and not has_live: skip = True
                                    elif nc.startswith("Arena Fight") and not has_live: skip = True
                                    elif nc == "SuperTennis" and (not has_live or dt.hour < 9): skip = True
                                    elif nc == "Rai Sport" and (dt.hour < 9 or dt.hour >= 22) and not has_live: skip = True
                                    elif nc in ("Sky Sport F1 DE", "Sky Sport Mix DE", "Sky Sport Top Event") and not has_live and re.search(r"\b(?:formula\s*1|formel\s*1|\bf1\b|motogp|moto\s*[23]|superbike)\b", full_text.lower()): skip = True
                                    elif (dt.hour * 60 + dt.minute) < 510 and not has_live and not re.search(r"\b(?:nfl|nba|ncaa|nhl|mlb|ufc|usa|canada|giappone|tokyo|japan|china|cina|copper\s+mountain|killington|beaver\s+creek|aspen|qatar|brasile|argentin)\b", full_text.lower()):
                                        skip = True

                                    if not skip:
                                        sport = classifica_sport(title_sub, full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                        if sport and title:
                                            d_str, mins_day = dt.strftime("%Y-%m-%d"), dt.hour * 60 + dt.minute
                                            low_all = full_text.lower()
                                            if nc == "TV8" and _is_tv8_differita(d_str, sport, f"{title} {sub_title} {desc}".lower(), has_live, dt, tv8_differite, tv8_dirette):
                                                pass
                                            elif nc == "Rai Sport" and d_str in it_dates and sport in ("Nuoto", "Atletica", "Pattinaggio", "Sci Alpino", "Snowboard", "Biathlon & Fondo", "Ciclismo") and not any(d == d_str and abs(mins_day - m_oa) <= 35 for d, m_oa in rai_sport_it_slots):
                                                pass
                                            elif nc in ("Das Erste", "ZDF") and sport in ("Sci Alpino", "Snowboard", "Biathlon & Fondo") and not has_live:
                                                pass
                                            elif paese_eff == "Italia" and tipo_ch == "pay" and not has_live and sport in NO_ARCHIVE_SPORTS:
                                                pass
                                            elif sport == "Pallamano" and (dt.hour < 14 or re.search(r"\b(?:world\s+championship|mondiali|svjetsko|svetsko)\b", low_all)) and not has_live:
                                                pass
                                            elif sport == "Baseball" and NOW.month in (11, 12, 1, 2) and not has_live:
                                                pass
                                            elif sport in ("Formula 1", "MotoGP") and not has_live and (dt.hour < 11 or dt.hour >= 22 or dt.weekday() in (0, 1, 2, 3)):
                                                pass
                                            elif sport == "MotoGP" and nc in ("RSI La 1", "RSI La 2", "DF1") and re.search(r"\bmoto\s*3\b", f"{title} {sub_title}".lower()) and dt.hour >= 14:
                                                pass
                                            elif sport == "Calcio" and 0 <= dt.hour < 12 and not has_live and not re.search(r"\b(?:argentin|boca|river|racing|independiente|san lorenzo|brasile|brasil|flamengo|palmeiras|botafogo|corinthians|sao paulo|libertadores|sudamericana)\b", low_all):
                                                pass
                                            elif nc in ("Sportitalia", "SoloCalcio") and sport == "Calcio" and re.search(r"\b(?:premier\s+league|champions\s+league|europa\s+league|conference\s+league|bundesliga|laliga|la\s+liga|ligue\s*1|eredivisie|serie\s+a|serie\s+b|coppa\s+italia|fa\s+cup|dfb)\b", low_all):
                                                pass
                                            else:
                                                comp, ev_fin = arricchisci_epg(title, sub_title, desc, cats, sport, paese_eff, dt=dt)
                                                if is_auto:
                                                    auto_plex_chans.add(nc)
                                                local_res.append({"data": d_str, "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_fin, "paese": paese_eff, "canale": nc, "link": lk, "tipo": tipo_ch, "_live": has_live, "_raw": full_text, "_epg": True})
                                                count += 1
                        elem.clear()
                        if root is not None: root.clear()
        except Exception as e:
            print(f"⚠️ Errore XML {paese_key}: {e}")
        if auto_plex_chans:
            print(f"🆕 Auto-scoperti canali Plex Free: {sorted(auto_plex_chans)}")
        return local_res, count

    def process_feed(paese_key, cfg):
        print(f"📡 Scarico guida TV per {paese_key}...")
        res, cnt = parse_single_feed(paese_key, cfg, cfg["epg_url"])
        if cnt == 0 and cfg.get("epg_fallback_url"):
            print(f"ℹ️ {paese_key}: 0 eventi dal feed primario, provo fallback...")
            res, cnt = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
        print(f"✅ {paese_key}: trovati {cnt} eventi")
        return res

    feeds = dict(PAESI_TV)
    feeds["USA (Plex Free)"] = {
        "paese_label": "USA",
        "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
        "canali": {
            "CBS Sports Golazo": {"ids": ["cbs.sports.golazo.network.plex", "cbs-sports-golazo-network"], "alias": ["cbs sports golazo network", "cbs sports golazo"], "link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "sport_only": True, "tipo": "free"},
            "beIN SPORTS XTRA": {"ids": ["bein.sports.xtra.plex", "bein-sports-xtra"], "alias": ["bein sports xtra", "bein sports xtra en espanol"], "link": "https://www.beinsports.com/en-us/bein-sports-xtra", "sport_only": True, "tipo": "free"},
            "Yahoo Sports Network": {"ids": ["yahoo!.sports.network.plex", "yahoo.sports.network.plex"], "alias": ["yahoo! sports network", "yahoo sports network"], "link": "https://www.yahoosports.tv/", "sport_only": True, "tipo": "free"},
        },
    }

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = [ex.submit(process_feed, p_key, cfg) for p_key, cfg in feeds.items()]
    for fut in concurrent.futures.as_completed(futs):
        try: risultati.extend(fut.result())
        except Exception: pass
    ex.shutdown(wait=True)
    return risultati


def carica_manuali():
    if not os.path.exists("eventi_manuali.json"):
        return []
    try:
        with open("eventi_manuali.json", "r", encoding="utf-8") as f:
            eventi = []
            for ev in json.load(f):
                if ev.get("data", "") < NOW.strftime("%Y-%m-%d"): continue
                if ev.get("sport") == "Programmi & Magazine" and ev.get("paese") != "DAZN Free Italia": continue
                if BANNED_EVENT_RE.search(f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}"): continue
                if ev.get("canale") in REMOVED_CHANNELS: continue
                ev.setdefault("tipo", "free")
                eventi.append(ev)
            print(f"✍️ Eventi manuali caricati: {len(eventi)}")
            return eventi
    except Exception as e:
        print(f"⚠️ Errore lettura eventi_manuali.json: {e}")
        return []


def _non_team_anchor_key(ev):
    sport = ev.get("sport", "")
    comp = ev.get("competizione", "")
    tit = ev.get("evento", "")
    low = f"{comp} {tit}".lower()
    if sport in ("Formula 1", "MotoGP"):
        cls = "fe" if "formula e" in low else ("f1" if sport == "Formula 1" else ("moto3" if "moto3" in low else ("moto2" if "moto2" in low else ("sbk" if "superbike" in low else "motogp"))))
        sess = "gara" if re.search(r"\b(?:gara|race|e-?prix)\b", low) and "sprint" not in low else ("quali" if "qualif" in low else ("sprint" if "sprint" in low else ""))
        if sess in ("gara", "quali", "sprint"):
            return ("motor", cls, sess)
    elif sport in ("Sci Alpino", "Snowboard"):
        disc = "race"
        for kw, lbl in (("big air", "bigair"), ("slopestyle", "slopestyle"), ("halfpipe", "halfpipe"), ("snowboard cross", "sbx"), ("gigante parallelo", "pgs"), ("slalom parallelo", "psl"), ("slalom gigante", "gs"), ("super-g", "sg"), ("discesa", "dh"), ("slalom", "sl"), ("combinata", "comb")):
            if kw in low: disc = lbl; break
        gen = "MF" if "uomini & donne" in low else ("F" if "donne" in low else ("M" if "uomini" in low else ""))
        manche = "1" if "1ª manche" in low else ("2" if "2ª manche" in low else "")
        if disc != "race" and gen:
            return ("winter", sport, disc, gen, manche)
    elif sport == "Nuoto" and ("mondiali" in low or "vasca corta" in low):
        return ("swim", "mondiali", "matt" if "mattutina" in low else "ser")
    return None


NOISE_TOKENS = {"city", "united", "utd", "real", "club", "sport", "sports", "team", "athletic", "atletico", "dinamo", "dynamo", "st", "new", "york", "los", "san", "las", "de", "la", "el", "fc", "sc", "ac"}


def _side_tokens(side):
    s = norm_team_py(side)
    raw_words = re.findall(r"[a-z]{4,}", translit_cyrillic((side or "").lower()))
    toks = {w for w in raw_words if w not in NOISE_TOKENS}
    if len(s) >= 4:
        toks.add(s)
    return s, toks


def _sides_match_fuzzy(a1, a2, b1, b2):
    sa1, ta1 = _side_tokens(a1)
    sa2, ta2 = _side_tokens(a2)
    sb1, tb1 = _side_tokens(b1)
    sb2, tb2 = _side_tokens(b2)
    if not (sa1 and sa2 and sb1 and sb2):
        return False

    def one_match(s1, t1, s2, t2):
        if s1 == s2: return True
        if len(s1) >= 4 and len(s2) >= 4 and (s1 in s2 or s2 in s1): return True
        return bool(t1 & t2)

    return (one_match(sa1, ta1, sb1, tb1) and one_match(sa2, ta2, sb2, tb2)) or (one_match(sa1, ta1, sb2, tb2) and one_match(sa2, ta2, sb1, tb1))


def _fuzzy_find_fixture(titolo, sport, dt, real_fixtures):
    parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(titolo) or titolo, maxsplit=1)
    if len(parts) != 2:
        return None
    s1, s2 = parts[0].strip(), parts[1].strip()
    cands = [fx for fx in real_fixtures if fx.get("t1") and fx.get("t2") and (not fx["sport"] or fx["sport"] == sport) and -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 and _sides_match_fuzzy(s1, s2, fx["t1"], fx["t2"])]
    uniq = {}
    for fx in cands:
        uniq[(fx["t1"], fx["t2"])] = fx
    return list(uniq.values())[0] if len(uniq) == 1 else None
    def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=None, tv8_differite=None, tv8_dirette=None):
    manual_ids = {id(m) for m in manuali}
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    TOP_LEAGUE_COMPS = {"Serie A", "Coppa Italia", "Premier League", "FA Cup", "Coppa di Lega Inglese", "LaLiga", "Coppa del Re", "Bundesliga", "Coppa di Germania", "Ligue 1", "Eredivisie", "Liga Portugal", "Campionato Belga", "Campionato Turco", "Champions League", "Europa League", "Conference League", "NBA", "NCAA Basket", "NFL", "NCAA Football", "NHL"}
    by_pair, by_comp, top_clubs, tennis_fx = {}, {}, set(), []
    for fx in real_fixtures:
        for pk in fx["keys_list"]:
            by_pair.setdefault(pk, []).append(fx)
        if fx["comp"]:
            by_comp.setdefault((fx["sport"], fx["comp"]), []).append(fx)
        if fx["comp"] in TOP_LEAGUE_COMPS and fx["sport"]:
            for k in fx.get("team_keys", set()):
                if len(k) >= 3:
                    top_clubs.add((fx["sport"], k))
        if fx["sport"] == "Tennis" and fx.get("t1") and fx.get("t2"):
            tennis_fx.append(fx)

    it_live_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in (it_events or []) if not e.get("_epg")}

    def ev_dt(ev):
        return datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)

    MATCH_SPORTS = {"Calcio", "Basket & NBA", "College Basket (NCAA)", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball"}
    OUTSIDE_EU_FOOTBALL_RE = r"\b(?:brasile|brasileir|coppa\s+del\s+brasile|libertadores|sudamericana|argentin|copa\s+argentina|uruguay|uruguaio|boca|river|racing|flamengo|palmeiras|botafogo|corinthians|sao paulo|asia|giappone|corea|concacaf)\b"

    fase1 = []
    for ev in tutti:
        ev.setdefault("tipo", "free")
        if id(ev) in manual_ids:
            fase1.append(ev); continue
        if ev.get("canale") in REMOVED_CHANNELS:
            continue
        dt = ev_dt(ev)
        sport, comp, titolo = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
        raw_txt = (ev.get("_raw") or titolo).lower()
        paese = ev.get("paese", "")
        canale = ev.get("canale", "")

        txt_check = f"{comp} {titolo} {raw_txt}"
        if BANNED_EVENT_RE.search(txt_check) or re.search(r"\b(?:further\s+coverage|coverage\s+from\s+the)\b", txt_check, re.I):
            continue

        if canale == "TV8" and ev.get("_epg") and _is_tv8_differita(ev.get("data", ""), sport, raw_txt, bool(ev.get("_live")), dt, tv8_differite, tv8_dirette):
            continue

        comp_parts = comp.split(" • ", 1)
        comp_base = comp_parts[0].strip()
        if comp_base == "Match Sconosciuto" or re.match(r"^(?:sport\s+\w+|sports\s+\w+|esporte\s+\w+|basquete|basquetebol)$", comp_base, re.I):
            comp_base = sport
            comp = ev["competizione"] = f"{sport}{f' • {comp_parts[1].strip()}' if len(comp_parts) > 1 else ''}"
        comp_stage = f" • {comp_parts[1].strip()}" if len(comp_parts) > 1 else ""

        if comp_base in ("Europa League", "Conference League") and dt.weekday() not in (2, 3):
            continue

        if sport in ("Formula 1", "MotoGP") and re.match(r"^(?:formula\s*1|motogp|moto\s*[23]|superbike)$", titolo.strip(), re.I) and not ev.get("_live"):
            continue

        if sport == "Pallavolo" and (dt.hour < 13 or dt.hour >= 23) and not re.search(r"\b(?:vnl|mondiali|world\s+cup|olimp)\b", raw_txt):
            continue
        if sport == "Basket & NBA" and comp_base in ("Eurolega", "Eurocup", "Serie A", "Liga Endesa", "Champions League") and dt.hour < 13:
            continue
        if sport == "Pallamano" and dt.hour < 13 and not ev.get("_live"):
            continue

        pair = extract_team_pair_py(titolo)
        if not pair:
            pair, rescued_ev = match_pair_senza_trattino(titolo, by_pair)
            if pair and rescued_ev: ev["evento"] = rescued_ev

        if not pair and (sport in MATCH_SPORTS or sport in ("Tennis", "Match Sconosciuto")):
            fuzzy_fx = _fuzzy_find_fixture(titolo, "" if sport == "Match Sconosciuto" else sport, dt, real_fixtures)
            if fuzzy_fx and fuzzy_fx.get("keys_list"):
                if sport == "Match Sconosciuto" and fuzzy_fx["sport"]:
                    sport = ev["sport"] = fuzzy_fx["sport"]
                pair = fuzzy_fx["keys_list"][0]
                ev["evento"] = f"{fuzzy_fx['t1']} - {fuzzy_fx['t2']}"
                if fuzzy_fx["comp"]:
                    comp_base = fuzzy_fx["comp"]
                    comp = ev["competizione"] = f"{comp_base}{comp_stage}"

        if sport == "Tennis" and not pair and tennis_fx:
            cand_t = [fx for fx in tennis_fx if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            matched_t = [fx for fx in cand_t if all(len(ln) >= 4 and re.search(rf"\b{re.escape(ln)}", norm_team_py(raw_txt)) for ln in (norm_team_py(fx["t1"].split()[-1]), norm_team_py(fx["t2"].split()[-1])))]
            if len(matched_t) == 1:
                ev["evento"] = f"{matched_t[0]['t1']} - {matched_t[0]['t2']}"; pair = matched_t[0]["keys_list"][0]
            elif len(cand_t) == 1:
                ev["evento"] = f"{cand_t[0]['t1']} - {cand_t[0]['t2']}"; pair = cand_t[0]["keys_list"][0]

        if sport == "Match Sconosciuto":
            if pair and pair in by_pair:
                fx0 = next((x for x in by_pair[pair] if x.get("sport") and x.get("comp")), next((x for x in by_pair[pair] if x.get("sport")), by_pair[pair][0]))
                if not fx0["sport"]: continue
                sport = ev["sport"] = fx0["sport"]
                comp_base = fx0["comp"] if fx0["comp"] else sport
                comp = ev["competizione"] = f"{comp_base}{comp_stage}"
                if sport == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, f"{comp} {raw_txt}".lower()): continue
                if sport == "Calcio" and re.search(ROMANIA_CALCIO_REGEX, raw_txt) and not re.search(EURO_CUPS_REGEX, raw_txt): continue
                if sport == "Calcio" and (re.search(US_SOCCER_REGEX, raw_txt) or re.search(AFRICA_ARAB_CALCIO_REGEX, raw_txt)): continue
                if sport == "Pallanuoto" and not re.search(ITALIAN_WATERPOLO_REGEX, raw_txt): continue
                if sport == "Pallamano" and not re.search(HANDBALL_EURO_REGEX, f"{comp} {raw_txt}".lower()): continue
            else:
                continue

        if not pair and (sport, comp_base) in by_comp:
            cand_raw = [fx for fx in by_comp[(sport, comp_base)] if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            seen_cand = {}
            for fx in cand_raw:
                if fx.get("keys_list"):
                    seen_cand.setdefault(tuple(fx["keys_list"][0]), fx)
            cand_fx = list(seen_cand.values())
            if not cand_fx and sport != "UFC & MMA":
                continue
            words_hint = [w for w in re.findall(r"[a-z]{3,}", raw_txt) if w not in ("premier", "league", "serie", "coppa", "italia", "liga", "bundesliga", "dfb", "pokal", "live", "diretta", "direto", "germania", "champions", "europa", "conference")]
            matched_cand = [fx for fx in cand_fx if any(re.search(rf"\b{re.escape(w)}", f"{fx['t1']} {fx['t2']}".lower()) for w in words_hint)]
            if len(matched_cand) == 1:
                ev["evento"] = f"{matched_cand[0]['t1']} - {matched_cand[0]['t2']}"; pair = matched_cand[0]["keys_list"][0]
            elif len(cand_fx) == 1:
                ev["evento"] = f"{cand_fx[0]['t1']} - {cand_fx[0]['t2']}"; pair = cand_fx[0]["keys_list"][0]
            elif len(cand_fx) > 1:
                if re.search(r"\b(?:konferenz|multiplex|simulcast|diretta\s+gol|multi)\b", raw_txt):
                    ev["evento"] = f"Diretta Gol • {comp_base}"
                else:
                    continue

        if paese == "Germania" and sport == "Calcio" and (canale.startswith("Sky Sport Bundesliga") or comp_base == "Bundesliga"):
            if not pair or pair not in by_pair:
                continue

        confirmed_by_espn = False
        if pair and pair in by_pair:
            fx_list = [fx for fx in by_pair[pair] if not fx["sport"] or fx["sport"] == sport]
            if fx_list:
                fx_now = [fx for fx in fx_list if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35]
                if not fx_now: continue
                confirmed_by_espn = True
                best_fx = next((fx for fx in fx_now if fx.get("comp")), min(fx_now, key=lambda fx: abs((dt - fx["dt"]).total_seconds())))
                if abs((best_fx["dt"] - dt).total_seconds()) <= 2700:
                    dt = best_fx["dt"]
                    ev["data"], ev["ora"] = dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
                if best_fx["comp"]:
                    comp_base = best_fx["comp"]
                    ev["competizione"] = f"{comp_base}{comp_stage}"
                if best_fx.get("t1") and best_fx.get("t2") and "Diretta Gol" not in ev.get("evento", ""):
                    ev["evento"] = f"{best_fx['t1']} - {best_fx['t2']}"
            else:
                fx_other = [fx for fx in by_pair[pair] if fx["sport"] and -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35]
                other_sports = {fx["sport"] for fx in fx_other}
                if len(other_sports) == 1:
                    best_fx = fx_other[0]
                    sport = ev["sport"] = best_fx["sport"]
                    confirmed_by_espn = True
                    if abs((best_fx["dt"] - dt).total_seconds()) <= 2700:
                        dt = best_fx["dt"]
                        ev["data"], ev["ora"] = dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
                    if best_fx["comp"]:
                        comp_base = best_fx["comp"]
                        comp = ev["competizione"] = f"{comp_base}{comp_stage}"
                    if best_fx.get("t1") and best_fx.get("t2"):
                        ev["evento"] = f"{best_fx['t1']} - {best_fx['t2']}"
                    if sport == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, f"{comp} {raw_txt}".lower()): continue
                    if sport == "Calcio" and (re.search(US_SOCCER_REGEX, raw_txt) or re.search(AFRICA_ARAB_CALCIO_REGEX, raw_txt)): continue
        elif pair and (sport, pair[0]) in top_clubs and (sport, pair[1]) in top_clubs:
            continue
        elif (sport, comp_base) in by_comp and len(by_comp[(sport, comp_base)]) >= 3:
            if not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 for fx in by_comp[(sport, comp_base)]): continue

        if ev.get("_epg") and not ev.get("_live") and not confirmed_by_espn:
            if paese in ("Serbia", "Croazia", "Bosnia") and canale.startswith("Arena "):
                continue
            if sport in ("Rugby", "Tennis"):
                continue
            if sport == "UFC & MMA":
                if not any(-60 <= (dt - fx["dt"]).total_seconds() / 60 <= 360 for fx in by_comp.get(("UFC & MMA", "UFC"), [])):
                    continue

        if paese == "Italia" and ev.get("_epg") and ev.get("tipo") == "pay" and not ev.get("_live") and not confirmed_by_espn:
            mins_ev = dt.hour * 60 + dt.minute
            if not any(d == ev["data"] and c == canale and abs(mins_ev - m_it) <= 45 for d, c, m_it in it_live_slots):
                continue

        if sport == "Calcio" and (dt.hour >= 23 or dt.hour < 11 or (dt.hour == 11 and dt.minute < 30)):
            has_real_now = pair and pair in by_pair and any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in by_pair[pair])
            if not has_real_now and not re.search(OUTSIDE_EU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {paese}".lower()):
                continue

        if sport in MATCH_SPORTS and not pair and "Diretta Gol" not in ev.get("evento", "") and " / " not in ev.get("evento", ""):
            if not re.search(r"\b(?:redzone|coppa\s+davis|billie\s+jean\s+king|sei\s+nazioni)\b", f"{comp} {ev.get('evento', '')}".lower()):
                continue
        if sport == "Tennis" and not pair and not re.search(r"\b(?:coppa\s+davis|billie\s+jean\s+king|united\s+cup)\b", f"{comp} {ev.get('evento', '')}".lower()):
            continue
        if sport in ("Nuoto", "Pattinaggio", "Atletica", "Ciclismo", "Biathlon & Fondo", "Golf", "Snooker & Darts", "Badminton", "Ginnastica", "Scherma", "Triathlon", "Vela", "Canottaggio"):
            ev_full_low = f"{comp} {ev.get('evento', '')}".lower()
            has_place = bool(re.search(r"(?:\b(?:a|di|in|da)\s+[a-z]{3,}|[•-]|\b(?:meeting|grand\s+prix|gran\s+premio|tappa|pechino|beijing|cina|italia|torino|milano|roma|firenze|osaka|tokyo|helsinki|anversa|berlino|parigi|londra|zurigo|ginevra|oberhof|ruhpolding|antholz|anterselva|lenzerheide|holmenkollen|trondheim|planica|innsbruck|bischofshofen|garmisch|oberstdorf|cortina|val\s+di\s+fiemme|dobbiaco|davos|ruka|lillehammer|pdc|world\s+darts|ally\s+pally|vasca\s+corta|25m)\b)", ev_full_low))
            if not has_place or re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|nuoto|ciclismo|pattinaggio(?:\s+di\s+figura)?|golf|sport)$", (ev.get("evento") or "").strip(), re.I):
                continue

        ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
        ev["evento"] = traduci_evento_it(ev.get("evento", ""))
        fase1.append(ev)

    match_times = {}
    non_team_times = {}
    for ev in fase1:
        is_lv = bool(ev.get("_live")) or (id(ev) in manual_ids)
        pair = extract_team_pair_py(ev.get("evento", ""))
        if pair:
            match_times.setdefault((ev.get("sport", ""), pair), []).append((ev_dt(ev), is_lv))
        else:
            ntk = _non_team_anchor_key(ev)
            if ntk:
                non_team_times.setdefault(ntk, []).append((ev_dt(ev), is_lv))

    anchors = {k: (min([dt for dt, lv in times if lv]) if any(lv for _, lv in times) else min(dt for dt, _ in times)) for k, times in match_times.items()}
    nt_anchors = {}
    for k, times in non_team_times.items():
        live_list = [dt for dt, lv in times if lv]
        if live_list:
            nt_anchors[k] = live_list
        elif k[0] == "winter":
            day_list = [dt for dt, _ in times if 4 <= dt.hour <= 21]
            if day_list:
                nt_anchors[k] = [min(day_list)]

    puliti = []
    for ev in fase1:
        if id(ev) not in manual_ids:
            dt = ev_dt(ev)
            pair = extract_team_pair_py(ev.get("evento", ""))
            if pair and (ev.get("sport", ""), pair) in anchors:
                anc = anchors[(ev.get("sport", ""), pair)]
                if (dt - anc).total_seconds() / 60 > 60:
                    continue
            elif not pair:
                ntk = _non_team_anchor_key(ev)
                if ntk:
                    if ntk[0] == "motor":
                        if ev.get("_epg") and not ev.get("_live"):
                            if ntk not in nt_anchors or not any(abs((dt - ldt).total_seconds() / 60) <= 75 for ldt in nt_anchors[ntk]):
                                continue
                    elif ntk[0] == "winter":
                        if ntk in nt_anchors and not ev.get("_live"):
                            if not any(abs((dt - ldt).total_seconds() / 60) <= 75 for ldt in nt_anchors[ntk]):
                                continue
                        elif dt.hour < 4 or dt.hour >= 22:
                            if not ev.get("_live"):
                                continue
                    elif ntk[0] == "swim" and dt.hour >= 22 and not ev.get("_live"):
                        continue
        puliti.append(ev)

    # Uniformazione fuzzy finale tra fonti diverse (stesso sport, orario vicino, nomi simili o stesso evento non-team)
    clusters = []
    for ev in puliti:
        dt = ev_dt(ev)
        sp = ev.get("sport", "")
        tit = ev.get("evento", "")
        parts = re.split(r"\s+[-–—]\s+", tit, maxsplit=1)
        ntk = _non_team_anchor_key(ev)
        placed = False
        if len(parts) == 2 and id(ev) not in manual_ids:
            for cl in clusters:
                if cl["sport"] != sp or not cl["sides"]: continue
                if abs((dt - cl["dt"]).total_seconds()) <= 2700 and _sides_match_fuzzy(parts[0], parts[1], cl["sides"][0], cl["sides"][1]):
                    cl["items"].append(ev)
                    if not ev.get("_epg") and len(tit) > len(cl["best_title"]):
                        cl["best_title"] = tit
                    if "•" in ev.get("competizione", "") and "•" not in cl["best_comp"]:
                        cl["best_comp"] = ev.get("competizione", "")
                    placed = True
                    break
        elif ntk and id(ev) not in manual_ids:
            for cl in clusters:
                if cl["ntk"] == ntk and abs((dt - cl["dt"]).total_seconds()) <= 4500:
                    cl["items"].append(ev)
                    if "•" in ev.get("competizione", "") and "•" not in cl["best_comp"]:
                        cl["best_comp"] = ev.get("competizione", "")
                    placed = True
                    break
        if not placed:
            clusters.append({"sport": sp, "dt": dt, "sides": parts if len(parts) == 2 else None, "ntk": ntk, "best_title": tit, "best_comp": ev.get("competizione", ""), "items": [ev]})

    for cl in clusters:
        if len(cl["items"]) > 1:
            for ev in cl["items"]:
                if id(ev) not in manual_ids:
                    if cl["sides"]: ev["evento"] = cl["best_title"]
                    if cl["best_comp"] and cl["best_comp"] != cl["sport"]:
                        ev["competizione"] = cl["best_comp"]

    print(f"🛡️ Anti-repliche: tenuti {len(puliti)} eventi su {len(tutti)}")
    return puliti
    import concurrent.futures
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from dati_tv import *


def _parse_italian_article_date(text, fallback_dt):
    mesi = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
    m = re.search(r"\b(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b", (text or "").lower())
    if not m:
        return fallback_dt
    g, mese = int(m.group(1)), mesi[m.group(2)]
    anno = int(m.group(3)) if m.group(3) else fallback_dt.year
    if not m.group(3):
        if fallback_dt.month == 12 and mese == 1: anno += 1
        elif fallback_dt.month == 1 and mese == 12: anno -= 1
    try:
        return datetime(anno, mese, g, tzinfo=ROME_TZ)
    except Exception:
        return fallback_dt


def _extract_html_lines(html_content):
    sp = BeautifulSoup(html_content or "", "html.parser")
    root = sp.find("article") or sp
    for br in root.find_all("br"):
        br.replace_with("\n")
    lines = []
    blocks = root.find_all(["p", "li", "h2", "h3", "h4", "tr"])
    if blocks:
        for blk in blocks:
            txt = blk.get_text(" ", strip=True)
            for sub in txt.splitlines():
                ln = re.sub(r"\s+", " ", sub).strip()
                if ln:
                    lines.append(ln)
    else:
        for sub in root.get_text("\n").splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            if ln:
                lines.append(ln)
    return lines


def _extract_it_channels_and_delays(canali_txt, default_ora, sport_hint=""):
    raw_txt = canali_txt or ""
    low = raw_txt.lower()
    delays, dirette, seen_names = [], [], set()

    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low) or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
                seen_names.add("TV8")
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
            seen_names.add("TV8")

    channel_specs = [
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley\s+femminile|lvf)|canale\s+youtube\s+(?:della\s+)?lega|legavolleyfemminile|youtube\s+lvf", "free"),
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", r"rai\s*play\s*sport\s*1", "free"),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", r"rai\s*play\s*sport\s*2", "free"),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", r"rai\s*play\s*sport\s*3", "free"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd)?", "free"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*1(?:\s*hd)?\b", "free"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*2(?:\s*hd)?\b", "free"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*3(?:\s*hd)?\b", "free"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b", "free"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b", "free"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b", "free"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b", "free"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b", "free"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b", "free"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b", "free"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b", "free"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b", "free"),
        ("Eurovision Sport", "https://eurovisionsport.com/", r"\beurovision(?:\s*sport)?\b", "free"),
        ("FIFA+", "https://www.plus.fifa.com/", r"\bfifa\s*\+", "free"),
        ("Sky Sport Uno", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:uno|1)\b", "pay"),
        ("Sky Sport Calcio", "https://sport.sky.it/", r"\bsky\s*sport\s*calcio\b", "pay"),
        ("Sky Sport F1", "https://sport.sky.it/", r"\bsky\s*sport\s*f1\b", "pay"),
        ("Sky Sport MotoGP", "https://sport.sky.it/", r"\bsky\s*sport\s*moto\s*gp\b", "pay"),
        ("Sky Sport Tennis", "https://sport.sky.it/", r"\bsky\s*sport\s*tennis\b", "pay"),
        ("Sky Sport Arena", "https://sport.sky.it/", r"\bsky\s*sport\s*arena\b", "pay"),
        ("Sky Sport Basket", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:basket|nba)\b", "pay"),
        ("Sky Sport Max", "https://sport.sky.it/", r"\bsky\s*sport\s*max\b", "pay"),
        ("Sky Sport Mix", "https://sport.sky.it/", r"\bsky\s*sport\s*mix\b", "pay"),
        ("Sky Sport Golf", "https://sport.sky.it/", r"\bsky\s*sport\s*golf\b", "pay"),
        ("Eurosport 1 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*1\b", "pay"),
        ("Eurosport 2 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*2\b", "pay"),
        ("Discovery+", "https://www.discoveryplus.com/it/sport", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b", "pay"),
        ("Prime Video IT", "https://www.primevideo.com/", r"\bamazon\s+prime\b|\bprime\s+video\b", "pay"),
        ("Disney+ IT", "https://www.disneyplus.com/", r"\bdisney\s*\+|\bdisney\s+plus\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*1\b|\bcanale\s*214\b|\bzona\s+dazn\b", "pay"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*2\b|\bcanale\s*215\b|\bzona\s+dazn\s*2\b", "pay"),
    ]

    for ch_name, ch_link, ch_pat, ch_tipo in channel_specs:
        for m in re.finditer(ch_pat, low):
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 35)]
            if re.search(r"\bdifferita\b|\breplica\b", prefix) or re.search(r"\bdifferita\b|\breplica\b", suffix):
                delays.append((sport_hint, default_ora))
                continue
            ora_ch = default_ora
            m_dalle = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            if ch_name not in seen_names:
                dirette.append((ch_name, ch_link, ora_ch, ch_tipo))
                seen_names.add(ch_name)
            break

    if not any(n.startswith("Sky Sport") for n in seen_names):
        m_sky = re.search(r"\bsky\s*sport\b", low)
        if m_sky:
            pref_s, suff_s = low[max(0, m_sky.start() - 55):m_sky.start()], low[m_sky.end():min(len(low), m_sky.end() + 35)]
            if not re.search(r"\bdifferita\b|\breplica\b", pref_s) and not re.search(r"\bdifferita\b|\breplica\b", suff_s):
                dirette.append(("Sky Sport", "https://sport.sky.it/", default_ora, "pay"))
                seen_names.add("Sky Sport")

    if not any(n.startswith("Eurosport") for n in seen_names):
        m_es = re.search(r"\beurosport\b", low)
        if m_es:
            pref_e, suff_e = low[max(0, m_es.start() - 55):m_es.start()], low[m_es.end():min(len(low), m_es.end() + 35)]
            if not re.search(r"\bdifferita\b|\breplica\b", pref_e) and not re.search(r"\bdifferita\b|\breplica\b", suff_e):
                dirette.append(("Eurosport IT", "https://www.discoveryplus.com/it/sport", default_ora, "pay"))
                seen_names.add("Eurosport IT")

    m_now = re.search(r"\bNOW(?:\s*TV)?\b", raw_txt) or re.search(r"\bnow\s*tv\b|\bsu\s+now\b", low)
    if m_now:
        pref_n, suff_n = low[max(0, m_now.start() - 55):m_now.start()], low[m_now.end():min(len(low), m_now.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_n) and not re.search(r"\bdifferita\b|\breplica\b", suff_n):
            dirette.append(("NOW", "https://www.nowtv.it/", default_ora, "pay"))
            seen_names.add("NOW")

    m_dazn = re.search(r"\bdazn\b", low)
    if m_dazn:
        pref_d, suff_d = low[max(0, m_dazn.start() - 55):m_dazn.start()], low[m_dazn.end():min(len(low), m_dazn.end() + 55)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_d) and not re.search(r"\bdifferita\b|\breplica\b", suff_d):
            is_dazn_free = bool(re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|free|freemium|senza\s+abbonamento)\b", f"{pref_d} {suff_d}"))
            if is_dazn_free:
                dirette.append(("DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", default_ora, "free"))
            elif ("DAZN 1 IT" not in seen_names and "DAZN 2 IT" not in seen_names) or not re.match(r"^\s*[123]\b", suff_d):
                dirette.append(("DAZN IT", "https://www.dazn.com/it-IT/home", default_ora, "pay"))

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp:
        pref_rp, suff_rp = low[max(0, m_rp.start() - 55):m_rp.start()], low[m_rp.end():min(len(low), m_rp.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_rp) and not re.search(r"\bdifferita\b|\breplica\b", suff_rp):
            ora_rp = default_ora
            m_rp_t = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_rp) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suff_rp)
            if m_rp_t and 0 <= int(m_rp_t.group(1)) <= 23 and 0 <= int(m_rp_t.group(2)) <= 59:
                ora_rp = f"{int(m_rp_t.group(1)):02d}:{m_rp_t.group(2)}"
            dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp, "free"))

    return dirette, delays
