import uvicorn

from .app import create_app

HOST = "127.0.0.1"  # local only; never listen on 0.0.0.0
PORT = 8765


def main() -> None:
    uvicorn.run(create_app(), host=HOST, port=PORT)
