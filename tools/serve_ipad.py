"""Open the static iPad prototype on this computer without exposing a network port."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


class AppHandler(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)
        return None

    def log_message(self, _format, *_args):
        # Deep links are identifiers. Local preview has no request log.
        return


def main():
    directory = Path(__file__).resolve().parents[1] / "ipad"
    handler = partial(AppHandler, directory=directory)
    with ThreadingHTTPServer(("127.0.0.1", 8765), handler) as server:
        address = "http://127.0.0.1:8765/"
        print(f"OneClick iPad browser preview: {address}", flush=True)
        print("Press Ctrl+C or close this window to stop.", flush=True)
        webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
