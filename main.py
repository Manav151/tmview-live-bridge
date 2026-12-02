import logging
from flask import Flask, jsonify, request
from tmview import get_egress_ip, search_trademarks

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.json.sort_keys = False


@app.get("/")
def index():
    return jsonify(
        {
            "service": "tmview-live-bridge",
            "status": "running",
            "endpoints": {
                "health": {
                    "method": "GET",
                    "path": "/health",
                    "description": "Checks proxy connectivity and returns the active exit IP.",
                },
                "search": {
                    "method": "GET",
                    "path": "/search",
                    "description": "Fetches live trademark results from TMview.",
                    "query_params": {
                        "q": "required (string) - trademark search term",
                        "page": "optional (integer >= 1, default: 1) - result page",
                    },
                    "example": "/search?q=nike&page=1",
                },
            },
        }
    ), 200


@app.get("/health")
def health():
    try:
        return jsonify({"status": "ok", "egress_ip": get_egress_ip()}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.get("/search")
def search():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"error": "Query parameter 'q' is required."}), 400

    raw_page = request.args.get("page", "1")
    try:
        page = int(raw_page)
        if page < 1:
            raise ValueError
    except ValueError:
        return jsonify({"error": "Query parameter 'page' must be an integer >= 1."}), 400

    try:
        data = search_trademarks(q, page)
        return jsonify(data), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8080, debug=True)