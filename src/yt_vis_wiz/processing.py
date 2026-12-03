import urllib.parse
from dataclasses import dataclass

import gradio as gr
import httpx
import yt_dlp
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from yt_vis_wiz.constants import (
    ALLOWED_STREAM_HOST_SUFFIXES,
    ALLOWED_STREAM_HOSTS,
    PASSTHROUGH_RESPONSE_HEADERS,
)


@dataclass
class AudioStream:
    url: str
    title: str | None
    thumbnail: str | None = None


def get_audio_stream(youtube_url: str) -> AudioStream | None:
    """Resolve a YouTube URL to a direct, playable audio stream URL and title."""
    youtube_url = (youtube_url or "").strip()
    if not youtube_url:
        return None

    info = _extract_info(youtube_url, noplaylist=True)

    stream_url = info.get("url")
    if not stream_url:
        raise gr.Error("No playable audio stream found for that URL.")
    return AudioStream(
        url=stream_url,
        title=info.get("title"),
        thumbnail=_entry_thumbnail_url(info),
    )


def get_playlist_entries(youtube_url: str) -> list[AudioStream] | None:
    """If `youtube_url` points at a YouTube playlist, return its entries."""
    youtube_url = (youtube_url or "").strip()
    if not youtube_url:
        return None

    info = _extract_info(youtube_url, noplaylist=False, flat=True)
    entries = info.get("entries")
    if not entries:
        return None

    playlist_entries = []
    for entry in entries:
        if not entry:
            continue
        entry_url = entry.get("url") or entry.get("webpage_url")
        if not entry_url:
            video_id = entry.get("id")
            if video_id:
                entry_url = f"https://www.youtube.com/watch?v={video_id}"
        if not entry_url:
            continue
        playlist_entries.append(
            AudioStream(
                url=entry_url,
                title=entry.get("title"),
                thumbnail=_entry_thumbnail_url(entry),
            )
        )

    if len(playlist_entries) < 2:
        return None
    return playlist_entries


async def audio_proxy(request: Request, url: str):
    """Re-serve a resolved YouTube CDN audio URL from our own origin."""
    if not _is_allowed_stream_url(url):
        raise HTTPException(status_code=400, detail="Disallowed stream URL host.")

    upstream_headers = {}
    range_header = request.headers.get("range")
    if range_header:
        upstream_headers["range"] = range_header

    client = httpx.AsyncClient(
        timeout=httpx.Timeout(10.0, read=30.0), follow_redirects=True
    )
    try:
        upstream_request = client.build_request("GET", url, headers=upstream_headers)
        upstream_response = await client.send(upstream_request, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        raise HTTPException(
            status_code=502, detail=f"Could not reach stream: {exc}"
        ) from exc

    async def stream_body():
        try:
            async for chunk in upstream_response.aiter_bytes():
                yield chunk
        finally:
            await upstream_response.aclose()
            await client.aclose()

    response_headers = {
        key: upstream_response.headers[key]
        for key in PASSTHROUGH_RESPONSE_HEADERS
        if key in upstream_response.headers
    }
    response_headers.setdefault("accept-ranges", "bytes")

    return StreamingResponse(
        stream_body(),
        status_code=upstream_response.status_code,
        headers=response_headers,
        media_type=upstream_response.headers.get("content-type", "audio/webm"),
    )


def upcoming_indices(entries: list, index: int, count: int) -> list[int]:
    """Indices (into `entries`) of the next `count` tracks after `index`."""
    n = len(entries)
    if n <= 1:
        return []
    count = min(count, n - 1)
    return [(index + 1 + i) % n for i in range(count)]


def index_of_entry(entries: list, target) -> int | None:
    """Find the position of the entry matching `target`'s URL in `entries`."""
    for i, entry in enumerate(entries):
        if entry.url == target.url:
            return i
    return None


def _entry_thumbnail_url(entry: dict) -> str | None:
    """Pick a small thumbnail URL from a yt-dlp info/entry dict."""
    thumbnails = [t for t in (entry.get("thumbnails") or []) if t.get("url")]
    if thumbnails:
        thumbnails.sort(key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
        return thumbnails[0]["url"]
    return entry.get("thumbnail")


def _extract_info(youtube_url: str, *, noplaylist: bool, flat: bool = False) -> dict:
    """Generate and return video info. Shape of return dict is from
    yt_dlp's YoutubeDL.extract_info.
    """
    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": noplaylist,
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    if flat:
        ydl_opts["extract_flat"] = "in_playlist"
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(youtube_url, download=False)
    except yt_dlp.utils.DownloadError as e:
        raise gr.Error(f"Could not load audio from URL: {e}") from e


def _is_allowed_stream_url(url: str) -> bool:
    """Validate if url is permitted according to allowed hosts."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host in ALLOWED_STREAM_HOSTS or host.endswith(ALLOWED_STREAM_HOST_SUFFIXES)
    )
