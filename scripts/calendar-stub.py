"""Stand in for the API of sports-scraper: every distance has the same height profile."""

import http.server


class Calendar(http.server.BaseHTTPRequestHandler):
    """Answer a height profile, and 404 to everything else."""

    def do_GET(self) -> None:  # pylint: disable=invalid-name
        """Write the profile."""
        found = self.path.endswith("/elevation")
        body = b'{"samples": [[0, 100], [12.5, 480]]}' if found else b"{}"
        self.send_response(200 if found else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


http.server.HTTPServer(("", 8000), Calendar).serve_forever()
