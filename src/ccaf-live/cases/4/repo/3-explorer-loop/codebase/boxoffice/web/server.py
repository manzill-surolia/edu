"""A small web server: finds the function for an address, and sends its answer."""

from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit


class Request:
    def __init__(self, form, cookies):
        self.form, self.cookies = form, cookies


def page(title, *lines, status=200):
    body = "".join(f"<p>{escape(line)}</p>" for line in lines)
    return status, {"Content-Type": "text/html; charset=utf-8"}, f"<h1>{escape(title)}</h1>{body}"


def redirect(address, cookie=None):
    headers = {"Location": address}
    if cookie is not None:
        headers["Set-Cookie"] = f"session={cookie}; HttpOnly; SameSite=Lax; Path=/"
    return 303, headers, ""


def serve(routes, port):
    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            address = urlsplit(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            fields = self.rfile.read(length).decode() if length else address.query
            cookies = {name: value.value for name, value in SimpleCookie(self.headers.get("Cookie")).items()}
            function = routes.get((self.command, address.path))
            status, headers, body = (function(Request(dict(parse_qsl(fields)), cookies)) if function
                                     else page("Not found", status=404))
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())

        do_GET = do_POST = answer

    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
