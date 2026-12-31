# pipeline/http_client.py
from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import json
import os
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from pipeline.config import CACHE_DIR

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}

META_FILE = CACHE_DIR / "http_meta.json"
BLOBS_DIR = CACHE_DIR / "blobs"
BLOBS_DIR.mkdir(parents=True, exist_ok=True)

MAX_CACHE_BLOB_BYTES = 12_000_000


def _url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


def _is_cf_block(text: str) -> bool:
    low = (text or "")[:3000].lower()
    return (
        "just a moment" in low
        or "attention required" in low
        or "cf-browser-verification" in low
        or "enable javascript and cookies to continue" in low
    )


def _atomic_write_bytes(path: Any, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class AsyncHttpClient:
    """Client HTTP asincrono condiviso con limiti per host, IPv4, retry e cache ETag."""

    def __init__(self, max_connections: int = 32, max_epgshare: int = 2) -> None:
        self.force_refresh = os.environ.get("FORCE_REFRESH", "0") == "1"
        self._client: httpx.AsyncClient | None = None
        self._global_sem = asyncio.Semaphore(max_connections)
        self._cffi_executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=8, thread_name_prefix="cffi"
        )
        self._host_sems: dict[str, asyncio.Semaphore] = {
            "epgshare01.online": asyncio.Semaphore(max_epgshare),
            "www.open-epg.com": asyncio.Semaphore(2),
            "site.api.espn.com": asyncio.Semaphore(10),
            "site.web.api.espn.com": asyncio.Semaphore(4),
            "www.fotmob.com": asyncio.Semaphore(4),
            "www.livesportsontv.com": asyncio.Semaphore(5),
            "www.trillertv.com": asyncio.Semaphore(2),
            "www.goal.com": asyncio.Semaphore(2),
            "maxsport.live": asyncio.Semaphore(2),
            "stats.swehockey.se": asyncio.Semaphore(2),
            "www.thesportsdb.com": asyncio.Semaphore(3),
            "www.legavolley.it": asyncio.Semaphore(3),
            "www.legavolleyfemminile.it": asyncio.Semaphore(3),
            "www.legabasket.it": asyncio.Semaphore(3),
            "www.rsi.ch": asyncio.Semaphore(3),
            "www.rtp.pt": asyncio.Semaphore(3),
            "desporto.rtp.pt": asyncio.Semaphore(2),
            "www.rtve.es": asyncio.Semaphore(3),
            "www.ert.gr": asyncio.Semaphore(2),
            "www.svtplay.se": asyncio.Semaphore(2),
            "www.ceskatelevize.cz": asyncio.Semaphore(2),
            "on.orf.at": asyncio.Semaphore(2),
            "sport.periodicodaily.com": asyncio.Semaphore(2),
            "www.virgilio.it": asyncio.Semaphore(2),
            "onlinepubblico.fisi.org": asyncio.Semaphore(2),
            "www.fis-ski.com": asyncio.Semaphore(3),
        }
        self._meta: dict[str, dict[str, Any]] = self._load_meta()
        self.last_errors: dict[str, str] = {}
        self.last_latency_ms: dict[str, int] = {}

    def _load_meta(self) -> dict[str, dict[str, Any]]:
        if not META_FILE.exists():
            return {}
        try:
            data = json.loads(META_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_meta_and_prune(self, max_age_hours: int = 18) -> None:
        cutoff = time.time() - max_age_hours * 3600
        alive_keys: set[str] = set()
        for blob in BLOBS_DIR.glob("*.bin"):
            try:
                if blob.stat().st_mtime < cutoff:
                    blob.unlink(missing_ok=True)
                else:
                    alive_keys.add(blob.name)
            except OSError:
                pass
        self._meta = {k: v for k, v in self._meta.items() if v.get("blob") in alive_keys}
        try:
            _atomic_write_bytes(META_FILE, json.dumps(self._meta, ensure_ascii=False).encode("utf-8"))
        except OSError:
            pass

    async def __aenter__(self) -> AsyncHttpClient:
        transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=2)
        self._client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            http2=False,
            transport=transport,
            limits=httpx.Limits(max_connections=40, max_keepalive_connections=20),
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        self.save_meta_and_prune()
        self._cffi_executor.shutdown(wait=False, cancel_futures=True)
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _sem_for(self, url: str) -> asyncio.Semaphore:
        host = (urlparse(url).hostname or "").lower()
        if host not in self._host_sems:
            self._host_sems[host] = asyncio.Semaphore(6)
        return self._host_sems[host]

    async def get_text(
        self,
        url: str,
        *,
        timeout: float = 12.0,
        headers: dict[str, str] | None = None,
        impersonate: bool = False,
        retries: int = 1,
    ) -> str | None:
        self.last_errors.pop(url, None)
        last_reason = ""
        host_sem = self._sem_for(url)

        if impersonate and cffi_requests is not None:
            async with host_sem, self._global_sem:
                t_cffi = time.monotonic()
                txt, cffi_err = await self._cffi_get_text(url, timeout=timeout, headers=headers)
                self.last_latency_ms[url] = int((time.monotonic() - t_cffi) * 1000)
            if txt is not None:
                return txt
            if cffi_err:
                last_reason = cffi_err
                if cffi_err in ("Cloudflare", "HTTP 401", "HTTP 403", "HTTP 404"):
                    self.last_errors[url] = cffi_err
                    return None

        assert self._client is not None, "Usa AsyncHttpClient con 'async with'"
        for attempt in range(retries + 1):
            try:
                async with host_sem, self._global_sem:
                    t_req = time.monotonic()
                    resp = await asyncio.wait_for(
                        self._client.get(
                            url,
                            headers=headers,
                            timeout=httpx.Timeout(connect=10.0, read=timeout, write=5.0, pool=12.0),
                        ),
                        timeout=timeout + 8.0,
                    )
                    self.last_latency_ms[url] = int((time.monotonic() - t_req) * 1000)
                if resp.status_code == 200:
                    if not _is_cf_block(resp.text):
                        self.last_errors.pop(url, None)
                        return resp.text
                    last_reason = "Cloudflare"
                    break
                last_reason = f"HTTP {resp.status_code}"
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                    await asyncio.sleep(0.9 * (attempt + 1))
                    continue
                break
            except Exception as e:
                last_reason = type(e).__name__
                if attempt < retries:
                    await asyncio.sleep(0.6)
                    continue
                break
        if last_reason:
            self.last_errors[url] = last_reason
        return None

    async def get_json(
        self,
        url: str,
        *,
        timeout: float = 10.0,
        headers: dict[str, str] | None = None,
        impersonate: bool = False,
    ) -> Any | None:
        hdrs = {"Accept": "application/json"}
        if headers:
            hdrs.update(headers)
        raw = await self.get_text(url, timeout=timeout, headers=hdrs, impersonate=impersonate)
        if not raw:
            return None
        if not raw.lstrip().startswith(("{", "[")):
            self.last_errors[url] = "non-JSON"
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            self.last_errors[url] = "JSONDecodeError"
            return None

    async def get_bytes_cached(
        self,
        url: str,
        *,
        timeout: float = 45.0,
        max_age_sec: int = 14400,
        max_bytes: int = 40_000_000,
        persist_blob: bool = False,
        retries: int = 2,
    ) -> bytes | None:
        key = _url_hash(url)
        blob_path = BLOBS_DIR / f"{key}.bin"
        meta = self._meta.get(key) or {}
        self.last_errors.pop(url, None)

        if (
            not self.force_refresh
            and persist_blob
            and blob_path.exists()
            and (time.time() - blob_path.stat().st_mtime) < max_age_sec
        ):
            try:
                self.last_latency_ms[url] = 0
                return blob_path.read_bytes()
            except OSError:
                pass

        req_headers: dict[str, str] = {}
        if not self.force_refresh and persist_blob and blob_path.exists():
            if meta.get("etag"):
                req_headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                req_headers["If-Modified-Since"] = meta["last_modified"]

        assert self._client is not None, "Usa AsyncHttpClient con 'async with'"
        host_sem = self._sem_for(url)
        last_reason = "errore sconosciuto"

        for attempt in range(retries + 1):
            try:
                async with host_sem, self._global_sem:
                    t_req = time.monotonic()
                    async with asyncio.timeout(timeout + 15.0):
                        async with self._client.stream(
                            "GET",
                            url,
                            headers=req_headers,
                            timeout=httpx.Timeout(connect=15.0, read=timeout, write=5.0, pool=25.0),
                        ) as resp:
                            if resp.status_code == 304 and blob_path.exists():
                                self.last_latency_ms[url] = int((time.monotonic() - t_req) * 1000)
                                blob_path.touch(exist_ok=True)
                                return blob_path.read_bytes()
                            if resp.status_code in (429, 500, 502, 503, 504):
                                self.last_latency_ms[url] = int((time.monotonic() - t_req) * 1000)
                                last_reason = f"HTTP {resp.status_code}"
                                if attempt < retries:
                                    await asyncio.sleep(1.5 * (attempt + 1))
                                    continue
                                break
                            if resp.status_code != 200:
                                self.last_latency_ms[url] = int((time.monotonic() - t_req) * 1000)
                                last_reason = f"HTTP {resp.status_code}"
                                break
                            buf = bytearray()
                            too_big = False
                            async for chunk in resp.aiter_bytes(chunk_size=131072):
                                buf.extend(chunk)
                                if len(buf) > max_bytes:
                                    too_big = True
                                    break
                            self.last_latency_ms[url] = int((time.monotonic() - t_req) * 1000)
                            if too_big:
                                last_reason = f">{max_bytes // 1_000_000}MB"
                                break
                            data = bytes(buf)
                            if persist_blob and data and len(data) <= MAX_CACHE_BLOB_BYTES:
                                _atomic_write_bytes(blob_path, data)
                                self._meta[key] = {
                                    "url": url,
                                    "blob": blob_path.name,
                                    "etag": resp.headers.get("etag", ""),
                                    "last_modified": resp.headers.get("last-modified", ""),
                                    "ts": int(time.time()),
                                }
                            return data
            except Exception as e:
                last_reason = type(e).__name__
                if attempt < retries:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue

        if persist_blob and blob_path.exists():
            try:
                print(f"⚠️ Cache scaduta usata per {url} ({last_reason})")
                return blob_path.read_bytes()
            except OSError:
                pass
        self.last_errors[url] = last_reason
        return None

    async def _cffi_get_text(
        self, url: str, *, timeout: float, headers: dict[str, str] | None
    ) -> tuple[str | None, str]:
        def _run() -> tuple[str | None, str]:
            try:
                hdrs = {k: v for k, v in (headers or {}).items() if k.lower() != "user-agent"}
                if "accept-language" not in {k.lower() for k in hdrs}:
                    hdrs["Accept-Language"] = DEFAULT_HEADERS["Accept-Language"]
                r = cffi_requests.get(url, headers=hdrs, timeout=timeout, impersonate="chrome")
                if r.status_code == 200:
                    if not _is_cf_block(r.text):
                        return r.text, ""
                    return None, "Cloudflare"
                return None, f"HTTP {r.status_code}"
            except Exception as e:
                return None, type(e).__name__

        try:
            loop = asyncio.get_running_loop()
            return await asyncio.wait_for(
                loop.run_in_executor(self._cffi_executor, _run),
                timeout=timeout + 3.0,
            )
        except Exception as e:
            return None, type(e).__name__
