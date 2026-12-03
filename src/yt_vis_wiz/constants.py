from pathlib import Path

APP_CSS = Path(__file__).parent / "styles.css"

VISUALIZER_JS = (Path(__file__).parent / "visualizer.js").read_text()

FAVICON_PATH = Path(__file__).parent.parent / "assets" / "favicon.svg"

FAVICON_JS = """
() => {
    document.querySelectorAll('link[rel~="icon"]').forEach((el) => el.remove());
    const link = document.createElement('link');
    link.rel = 'icon';
    link.type = 'image/svg+xml';
    link.href = '/favicon.ico?v=1';
    document.head.appendChild(link);
}
"""

ALLOWED_STREAM_HOSTS = {"googlevideo.com"}

ALLOWED_STREAM_HOST_SUFFIXES = (".googlevideo.com",)

PASSTHROUGH_RESPONSE_HEADERS = (
    "content-type",
    "content-length",
    "content-range",
    "accept-ranges",
)

PLACEHOLDER_THUMBNAIL = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMjAiIGhlaWdodD0iOTAi"
    "PjxyZWN0IHdpZHRoPSIxMjAiIGhlaWdodD0iOTAiIGZpbGw9IiMzMzMiLz48L3N2Zz4="
)

UPCOMING_COUNT = 3
