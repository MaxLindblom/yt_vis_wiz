# YT Vis Wiz

A small interactive app for playing YouTube videos/playlists as audio with a live visualizer in the browser.

- **UI:** [Gradio](https://www.gradio.app/) (single-page, live-updating, runs in the browser)
- **Audio/metadata:** [yt-dlp](https://github.com/yt-dlp/yt-dlp) (resolves YouTube videos/playlists to streamable audio)

## Features

- Input source as URL
- Supports either standalone videos or playlists. Only Youtube videos are supported
- Displays a small thumbnail of the video playing
- Visualizer based on audio
- For playlists:
    - Shows the upcoming three videos as well as thumbnails. Click on either to skip to that video
    - Shuffle button to enable/disable order scrambling
- Inputting a new source will overwrite the previously playing video

## Setup

```sh
cd yt_vis_wiz
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Run the app

```sh
python -m yt_vis_wiz.app
```
