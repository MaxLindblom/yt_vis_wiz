import gradio as gr
from fastapi import FastAPI

from yt_vis_wiz.components import (
    jump_to,
    load_source,
    play_next,
    render_audio_player,
    render_now_playing_thumbnail,
    render_upcoming_thumbnails,
    toggle_shuffle,
)
from yt_vis_wiz.constants import (
    APP_CSS,
    FAVICON_JS,
    FAVICON_PATH,
    VISUALIZER_JS,
)
from yt_vis_wiz.processing import audio_proxy


def build_app() -> gr.Blocks:
    """Build the Gradio UI app."""
    with gr.Blocks(title="YT Vis Wiz") as demo:
        gr.HTML(
            '<canvas id="audio-visualizer"></canvas>',
            elem_id="visualizer-background",
        )

        example_url = (
            "https://www.youtube.com/playlist?list=PL8gSB2xqDUbAqqQAbWt7MQDuENtlkORAd"
        )

        with gr.Row():
            example_button = gr.Button("Load example")
            next_button = gr.Button("Next", visible=False)
            shuffle_checkbox = gr.Checkbox(label="Shuffle", value=True)
        with gr.Row():
            video_source = gr.Text(
                label="Video source",
                placeholder="Paste a Youtube link! Standalone video or playlist",
            )
        with gr.Row():
            audio_output = gr.HTML(
                render_audio_player(None),
                label="Audio",
                elem_id="audio-player",
            )
        with gr.Row():
            now_playing_thumbnail = gr.HTML(
                render_now_playing_thumbnail(None),
                elem_id="now-playing-container",
            )
        with gr.Row():
            upcoming_thumbnails = gr.HTML(
                render_upcoming_thumbnails([], []),
                elem_id="up-next-container",
                js_on_load=(
                    "element.addEventListener('click', (e) => {"
                    " const thumb = e.target.closest('.upcoming-thumbnail');"
                    " if (!thumb) return;"
                    " trigger('click', {index: parseInt(thumb.dataset.index, 10)});"
                    "});"
                ),
            )

        playlist_state = gr.State(value=None)
        original_playlist_state = gr.State(value=None)
        playlist_index_state = gr.State(value=0)
        upcoming_state = gr.State(value=[])

        load_outputs = [
            audio_output,
            now_playing_thumbnail,
            upcoming_thumbnails,
            playlist_state,
            original_playlist_state,
            playlist_index_state,
            next_button,
            upcoming_state,
        ]

        video_source.submit(
            fn=load_source,
            inputs=[video_source, shuffle_checkbox],
            outputs=load_outputs,
            show_progress="minimal",
        )

        example_button.click(
            fn=lambda: example_url,
            outputs=video_source,
            show_progress="minimal",
        ).then(
            fn=load_source,
            inputs=[video_source, shuffle_checkbox],
            outputs=load_outputs,
            show_progress="minimal",
        )

        next_button.click(
            fn=play_next,
            inputs=[playlist_state, playlist_index_state],
            outputs=[
                audio_output,
                now_playing_thumbnail,
                upcoming_thumbnails,
                playlist_state,
                playlist_index_state,
                next_button,
                upcoming_state,
            ],
            show_progress="minimal",
        )

        upcoming_thumbnails.click(
            fn=jump_to,
            inputs=[playlist_state, upcoming_state],
            outputs=[
                audio_output,
                now_playing_thumbnail,
                upcoming_thumbnails,
                playlist_state,
                playlist_index_state,
                next_button,
                upcoming_state,
            ],
            show_progress="minimal",
        )

        shuffle_checkbox.change(
            fn=toggle_shuffle,
            inputs=[
                original_playlist_state,
                playlist_state,
                playlist_index_state,
                shuffle_checkbox,
            ],
            outputs=[
                audio_output,
                now_playing_thumbnail,
                upcoming_thumbnails,
                playlist_state,
                playlist_index_state,
                upcoming_state,
            ],
            show_progress="minimal",
        )

        demo.load(js=VISUALIZER_JS)
        demo.load(js=FAVICON_JS)

    return demo


def build_fastapi_app() -> FastAPI:
    """Build the FastAPI app that serves the Gradio UI plus endpoint `/audio-proxy`."""
    app = FastAPI()
    app.add_api_route("/audio-proxy", audio_proxy, methods=["GET"])
    gr.mount_gradio_app(
        app,
        build_app(),
        path="/",
        css_paths=APP_CSS,
        favicon_path=str(FAVICON_PATH),
    )
    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        build_fastapi_app(),
        host="127.0.0.1",
        port=7860,
        timeout_graceful_shutdown=1,
    )
