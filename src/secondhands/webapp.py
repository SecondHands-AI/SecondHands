"""Serve the built assessment UI alongside the loopback API when requested."""

from pathlib import Path

from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles


def attach_frontend(app, directory=None):
    """Mount only the compiled UI; never serve the repository or local evidence directory."""
    build = Path(directory) if directory else Path(__file__).resolve().parents[2] / "ui" / "dist"
    if (build / "index.html").is_file():
        app.mount("/", StaticFiles(directory=build, html=True), name="assessment-ui")
    else:

        @app.get("/", response_class=HTMLResponse)
        def missing_build():
            return HTMLResponse(
                "<!doctype html><html lang='en'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width, initial-scale=1'>"
                "<title>SecondHands setup</title>"
                "<body style='font:18px system-ui;max-width:700px;margin:10vh auto;padding:24px'>"
                "<h1>Build the SecondHands interface</h1>"
                "<p>The local API is running. From the repository root, run:</p>"
                "<pre>bun install --cwd ui --frozen-lockfile\nbun run --cwd ui build</pre>"
                "<p>Then restart the service and open this page again.</p></body></html>",
                status_code=503,
            )
