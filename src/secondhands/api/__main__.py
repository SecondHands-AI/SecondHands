"""Start the local dashboard and tracker service.

The port is `SECONDHANDS_API_PORT` (default 8765); the Vite development server proxies
`/api` to the same variable. The service binds to the loopback address only.
"""

import os

import uvicorn

DEFAULT_PORT = 8765
PORT_ENV = "SECONDHANDS_API_PORT"


def api_port(environ=os.environ) -> int:
    """The configured port, or the default when the variable is unset or invalid."""
    raw = environ.get(PORT_ENV, "")
    try:
        port = int(raw)
    except ValueError:
        return DEFAULT_PORT
    return port if 1 <= port <= 65535 else DEFAULT_PORT


if __name__ == "__main__":
    uvicorn.run(
        "secondhands.api.app:app",
        host="127.0.0.1",
        port=api_port(),
        ws_max_size=8192,
        ws_max_queue=1,
    )
