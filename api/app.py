import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from flask import Flask, request, jsonify, render_template
from analyzer.analyzer import analyze_file, analyze_directory
from notifications.notifier import send_slack_notification
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
import time

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "..", "dashboard")

app = Flask(__name__, template_folder=TEMPLATE_DIR)

# --- Prometheus Metrics ---
files_analyzed = Counter("files_analyzed_total", "Total files analyzed")
security_issues_found = Counter("security_issues_total", "Total security issues found")
analysis_duration = Histogram("analysis_duration_seconds", "Time spent analyzing files")

# ✅ NEW ROUTE (for dashboard)
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/analyze/file", methods=["POST"])
def analyze_single_file():
    data = request.get_json()
    if not data or "filepath" not in data:
        return jsonify({"error": "Missing 'filepath' in request body"}), 400

    filepath = data["filepath"]
    use_ai = data.get("use_ai", True)

    if not os.path.exists(filepath):
        return jsonify({"error": f"File not found: {filepath}"}), 404

    start = time.time()
    result = analyze_file(filepath, use_ai=use_ai)
    elapsed = time.time() - start

    # Update Prometheus metrics
    files_analyzed.inc()
    security_count = result.get("summary", {}).get("security_issues", 0)
    security_issues_found.inc(security_count)
    analysis_duration.observe(elapsed)

    # Send Slack notification if issues found
    if security_count > 0 or result.get("summary", {}).get("total_issues", 0) > 5:
        send_slack_notification(result)

    return jsonify(result)


@app.route("/analyze/directory", methods=["POST"])
def analyze_dir():
    data = request.get_json()
    if not data or "directory" not in data:
        return jsonify({"error": "Missing 'directory' in request body"}), 400

    directory = data["directory"]
    use_ai = data.get("use_ai", False)  # Default off for dirs to save API calls

    if not os.path.isdir(directory):
        return jsonify({"error": f"Directory not found: {directory}"}), 404

    results = analyze_directory(directory, use_ai=use_ai)
    files_analyzed.inc(len(results))

    return jsonify({"total_files": len(results), "results": results})


@app.route("/metrics", methods=["GET"])
def metrics():
    return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)