"""Run: python payments_api.py  ->  GET http://localhost:8000/payments?page=1&limit=500"""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

API_HOST = os.getenv("PAYMENTS_API_HOST", "localhost")

DATA = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "payments.json")))

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/payments":
            return self.send_error(404)
        q = parse_qs(url.query)
        try:
            page = max(int(q.get("page", [1])[0]), 1)
            limit = min(max(int(q.get("limit", [500])[0]), 1), 1000)
        except ValueError:
            return self.send_error(400)
        body = json.dumps({"page": page, "limit": limit, "total": len(DATA),
                           "data": DATA[(page - 1) * limit: page * limit]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

HTTPServer((API_HOST, 8000), Handler).serve_forever()
