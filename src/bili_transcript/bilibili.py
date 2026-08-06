"""Public Bilibili metadata and audio access."""

import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

import requests


VIEW_API = "https://api.bilibili.com/x/web-interface/view"
PLAY_API = "https://api.bilibili.com/x/player/playurl"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)


class BilibiliError(RuntimeError):
    """Raised when a public Bilibili resource cannot be fetched."""


def extract_bvid(value: str) -> str:
    """Extract a BV identifier from either a URL or a bare identifier."""
    match = re.search(r"(BV[0-9A-Za-z]+)", value.strip())
    if not match:
        raise ValueError("No Bilibili BV id found in: {0}".format(value))
    return match.group(1)


def safe_filename(text: str, limit: int = 72) -> str:
    text = re.sub(r"[\\/:*?\"<>|]+", "_", text)
    text = re.sub(r"\s+", " ", text).strip()
    cleaned = text[:limit].rstrip(" ._")
    return cleaned or "untitled"


def canonical_url(bvid: str) -> str:
    return "https://www.bilibili.com/video/{0}".format(bvid)


def request_headers(referer: str) -> Dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Referer": referer,
        "Origin": "https://www.bilibili.com",
        "Accept": "*/*",
    }


class BilibiliClient:
    def __init__(self, session: Optional[requests.Session] = None) -> None:
        self.session = session or requests.Session()

    def _get_json(self, url: str, params: Dict[str, str], referer: str) -> Dict[str, Any]:
        last_error: Optional[BaseException] = None
        for attempt in range(1, 4):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=request_headers(referer),
                    timeout=(10, 30),
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("code") != 0:
                    raise BilibiliError(
                        "Bilibili API code={0}: {1}".format(
                            payload.get("code"), payload.get("message") or "unknown error"
                        )
                    )
                data = payload.get("data")
                if not isinstance(data, dict):
                    raise BilibiliError("Bilibili API returned no data")
                return data
            except (requests.RequestException, ValueError, BilibiliError) as exc:
                last_error = exc
                if attempt < 3:
                    time.sleep(float(attempt))
        raise BilibiliError("Failed to fetch public Bilibili data: {0}".format(last_error))

    def fetch(self, source: str) -> Dict[str, Any]:
        bvid = extract_bvid(source)
        referer = canonical_url(bvid)
        view = self._get_json(VIEW_API, {"bvid": bvid}, referer)
        cid = view.get("cid")
        if cid is None:
            raise BilibiliError("No playable part found for {0}".format(bvid))
        play = self._get_json(
            PLAY_API,
            {"bvid": bvid, "cid": str(cid), "fnval": "4048", "fourk": "1"},
            referer,
        )
        streams = ((play.get("dash") or {}).get("audio") or [])
        if not streams:
            raise BilibiliError("No public DASH audio stream found for {0}".format(bvid))
        audio = max(streams, key=lambda item: int(item.get("bandwidth") or 0))
        primary = audio.get("baseUrl") or audio.get("base_url")
        backups = audio.get("backupUrl") or audio.get("backup_url") or []
        audio_urls = [url for url in [primary] + list(backups) if url]
        if not audio_urls:
            raise BilibiliError("No downloadable audio URL found for {0}".format(bvid))
        return {
            "source_url": referer,
            "bvid": bvid,
            "aid": view.get("aid"),
            "cid": cid,
            "title": view.get("title") or bvid,
            "owner": (view.get("owner") or {}).get("name") or "",
            "duration_seconds": float(view.get("duration") or 0),
            "audio_id": audio.get("id"),
            "audio_bandwidth": audio.get("bandwidth"),
            "_audio_urls": audio_urls,
        }

    def download_audio(
        self,
        urls: Iterable[str],
        target: Path,
        referer: str,
        force: bool = False,
    ) -> None:
        if not force and target.exists() and target.stat().st_size > 64 * 1024:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".part")
        last_error: Optional[BaseException] = None
        for url in urls:
            try:
                if temporary.exists():
                    temporary.unlink()
                with self.session.get(
                    url,
                    headers=request_headers(referer),
                    stream=True,
                    timeout=(10, 60),
                ) as response:
                    response.raise_for_status()
                    with temporary.open("wb") as handle:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if chunk:
                                handle.write(chunk)
                if temporary.stat().st_size <= 64 * 1024:
                    raise BilibiliError("Downloaded audio was unexpectedly small")
                temporary.replace(target)
                return
            except (OSError, requests.RequestException, BilibiliError) as exc:
                last_error = exc
        if temporary.exists():
            temporary.unlink()
        raise BilibiliError("Unable to download audio: {0}".format(last_error))


def public_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Remove signed, expiring media URLs before persisting metadata."""
    return {key: value for key, value in metadata.items() if not key.startswith("_")}
