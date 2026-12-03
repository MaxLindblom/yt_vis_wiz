import html
import random
import urllib.parse

import gradio as gr

from yt_vis_wiz.constants import PLACEHOLDER_THUMBNAIL, UPCOMING_COUNT
from yt_vis_wiz.processing import (
    AudioStream,
    get_audio_stream,
    get_playlist_entries,
    index_of_entry,
    upcoming_indices,
)


def render_audio_player(stream: AudioStream | None, position: str | None = None) -> str:
    """Render an HTML5 audio player for an already-resolved audio stream.

    The player points at our own `/audio-proxy` route (mounted in
    `build_fastapi_app`) rather than the CDN URL directly, so the browser's
    request is same-origin.
    """
    if not stream:
        return "<audio controls></audio>"
    proxy_url = "/audio-proxy?url=" + urllib.parse.quote(stream.url, safe="")
    safe_url = html.escape(proxy_url, quote=True)
    title_html = ""
    if stream.title:
        safe_title = html.escape(stream.title)
        prefix = f"{html.escape(position)} " if position else ""
        title_html = f'<div id="audio-title">{prefix}Now playing: {safe_title}</div>'
    return f'{title_html}<audio controls autoplay src="{safe_url}"></audio>'


def render_now_playing_thumbnail(stream: AudioStream | None) -> str:
    """Render a small thumbnail (plus title) for the currently playing video."""
    if not stream:
        return ""
    thumbnail = stream.thumbnail or PLACEHOLDER_THUMBNAIL
    safe_thumbnail = html.escape(thumbnail, quote=True)
    caption_html = ""
    if stream.title:
        safe_title = html.escape(stream.title)
        caption_html = f'<div class="now-playing-caption">{safe_title}</div>'
    return (
        '<div id="now-playing-thumbnail">'
        f'<img src="{safe_thumbnail}" alt="" />'
        f"{caption_html}"
        "</div>"
    )


def render_upcoming_thumbnails(entries: list, indices: list[int]) -> str:
    """Render the "Up next" section of thumbnails."""
    if not entries:
        return ""
    htmls = "".join(
        _render_upcoming_thumbnail(entries[i], position)
        for position, i in enumerate(indices)
    )
    return f'<div id="upcoming-label">Up next</div><div id="upcoming-thumbnails">{htmls}</div>'


def load_source(youtube_url: str, shuffle: bool):
    """Resolve `video_source` input, which may be a single video or a playlist."""
    youtube_url = (youtube_url or "").strip()
    entries = get_playlist_entries(youtube_url)
    if entries:
        active_entries = list(entries)
        if shuffle:
            random.shuffle(active_entries)
        audio_html, thumbnail_html, upcoming_thumbnails_html, indices = (
            _playback_update(active_entries, 0)
        )
        return (
            audio_html,
            thumbnail_html,
            upcoming_thumbnails_html,
            active_entries,
            entries,
            0,
            gr.Button(visible=True),
            indices,
        )

    stream = get_audio_stream(youtube_url)
    return (
        render_audio_player(stream),
        render_now_playing_thumbnail(stream),
        render_upcoming_thumbnails([], []),
        None,
        None,
        0,
        gr.Button(visible=False),
        [],
    )


def play_next(entries: list | None, index: int):
    """Advance to the next track in the current playlist, wrapping around."""
    if not entries:
        return gr.skip(), gr.skip(), gr.skip(), entries, index, gr.skip(), []

    new_index = (index + 1) % len(entries)
    audio_html, thumbnail_html, upcoming_thumbnails_html, indices = _playback_update(
        entries, new_index
    )
    return (
        audio_html,
        thumbnail_html,
        upcoming_thumbnails_html,
        entries,
        new_index,
        gr.Button(visible=True),
        indices,
    )


def jump_to(entries: list | None, upcoming_state: list | None, evt: gr.EventData):
    """Play whichever "Up next" thumbnail was just clicked."""
    if not entries or not upcoming_state:
        return (
            gr.skip(),
            gr.skip(),
            gr.skip(),
            entries,
            gr.skip(),
            gr.skip(),
            upcoming_state,
        )

    position = evt.index
    if not isinstance(position, int) or not (0 <= position < len(upcoming_state)):
        return (
            gr.skip(),
            gr.skip(),
            gr.skip(),
            entries,
            gr.skip(),
            gr.skip(),
            upcoming_state,
        )

    target_index = upcoming_state[position]
    (
        audio_html,
        thumbnail_html,
        upcoming_thumbnails_html,
        new_upcoming_state,
    ) = _playback_update(entries, target_index)
    return (
        audio_html,
        thumbnail_html,
        upcoming_thumbnails_html,
        entries,
        target_index,
        gr.Button(visible=True),
        new_upcoming_state,
    )


def toggle_shuffle(
    original_entries: list | None,
    active_entries: list | None,
    index: int,
    shuffle: bool,
):
    """Reshuffle, or restore order of, the playlist's queue, without
    interrupting the track currently playing.
    """
    if not original_entries or not active_entries:
        return gr.skip(), gr.skip(), gr.skip(), active_entries, index, []

    current_entry = active_entries[index]

    if shuffle:
        pos = index_of_entry(original_entries, current_entry)
        remaining = list(original_entries)
        if pos is not None:
            remaining.pop(pos)
        random.shuffle(remaining)
        new_active = [current_entry] + remaining
        new_index = 0
    else:
        new_active = list(original_entries)
        new_index = index_of_entry(new_active, current_entry) or 0

    indices = upcoming_indices(new_active, new_index, UPCOMING_COUNT)
    upcoming_thumbnails_html = render_upcoming_thumbnails(new_active, indices)

    return (
        gr.skip(),
        gr.skip(),
        upcoming_thumbnails_html,
        new_active,
        new_index,
        indices,
    )


def _render_upcoming_thumbnail(
    stream: AudioStream | None, position: int | None = None
) -> str:
    """Render thumbnail for the "Up next" queue."""
    if not stream:
        return ""
    thumbnail = stream.thumbnail or PLACEHOLDER_THUMBNAIL
    safe_thumbnail = html.escape(thumbnail, quote=True)
    caption_html = ""
    title_attr = ""
    if stream.title:
        safe_title = html.escape(stream.title)
        caption_html = f'<div class="video-caption">{safe_title}</div>'
        safe_title_attr = html.escape(stream.title, quote=True)
        title_attr = f' title="{safe_title_attr}"'
    index_attr = f' data-index="{position}"' if position is not None else ""
    return (
        f'<div class="upcoming-thumbnail"{index_attr}{title_attr}>'
        f'<img src="{safe_thumbnail}" alt="" />{caption_html}</div>'
    )


def _playback_update(entries: list, index: int):
    """Resolve and render the audio player, the now-playing thumbnail, and
    the "Up next" preview for `entries[index]`.
    """
    stream = get_audio_stream(entries[index].url)
    position = f"({index + 1}/{len(entries)})"
    audio_html = render_audio_player(stream, position)
    thumbnail_html = render_now_playing_thumbnail(stream)
    indices = upcoming_indices(entries, index, UPCOMING_COUNT)
    upcoming_thumbnails_html = render_upcoming_thumbnails(entries, indices)
    return audio_html, thumbnail_html, upcoming_thumbnails_html, indices
