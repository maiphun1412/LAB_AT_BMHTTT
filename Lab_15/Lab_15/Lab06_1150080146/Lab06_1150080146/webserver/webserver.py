from http.server import BaseHTTPRequestHandler, HTTPServer
from os import getenv

PORT = int(getenv("LAB6_PORT", "8080"))


class LabHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            text = "Hello, this is a simple web server!"
            status = 200
        elif self.path == "/admin":
            text = "Welcome to the admin page!"
            status = 200
        else:
            text = "Page not found"
            status = 404
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", PORT), LabHandler) as server:
        print(f"Server listening: http://127.0.0.1:{PORT}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Server stopped.")
