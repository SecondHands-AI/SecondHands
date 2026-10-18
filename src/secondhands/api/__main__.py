"""Start the local service on the loopback interface.

SECONDHANDS_API_PORT selects the port (default 8765). SECONDHANDS_SERVE_UI=1 also serves the
compiled interface from ui/dist on the same origin, so the browser needs no second server.
"""

import os

import uvicorn

from .app import api_port, app

if __name__ == "__main__":
    if os.environ.get("SECONDHANDS_SERVE_UI") == "1":
        from secondhands.webapp import attach_frontend

        attach_frontend(app)
    uvicorn.run(app, host="127.0.0.1", port=api_port(), ws_max_size=8192, ws_max_queue=1)
