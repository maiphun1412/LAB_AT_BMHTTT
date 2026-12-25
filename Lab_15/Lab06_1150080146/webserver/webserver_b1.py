from http.server import BaseHTTPRequestHandler, HTTPServer
from os import getenv

PORT = int(getenv("LAB6_PORT", "8080"))


class LabHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"Hello, this is a simple web server!"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", PORT), LabHandler) as server:
        print(f"Server listening: http://127.0.0.1:{PORT}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Server stopped.")
