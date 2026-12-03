import os
from dotenv import load_dotenv

load_dotenv()

import json
import uuid
import hmac
from datetime import datetime
from urllib.parse import urlparse
from flask import (
    Flask,
    request,
    jsonify,
    render_template,
    Response,
    session,
    redirect,
    url_for,
    flash,
)
from accessibility_checker import (
    scan_url,
    STANDARDS,
    get_standard_by_id,
)
from ai_service import suggest_alt_text, explain_issue_for_developers

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production-use-env-SECRET_KEY")


def _openai_configured():
    """True when OPENAI_API_KEY is set — enables richer AI responses for alt + developer checklist."""
    return bool((os.environ.get("OPENAI_API_KEY") or "").strip())


MAX_RECENT_SCANS = 10
SCANS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "scans")


def _ensure_scans_dir():
    os.makedirs(SCANS_DIR, exist_ok=True)


def _valid_scan_id(scan_id):
    return scan_id and len(scan_id) == 36 and scan_id.replace("-", "").isalnum()


def get_scan(scan_id):
    if not _valid_scan_id(scan_id):
        return None
    _ensure_scans_dir()
    path = os.path.join(SCANS_DIR, scan_id + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        sm = data.get("summary")
        if not isinstance(sm, dict):
            sm = {}
        data["summary"] = {
            "critical": int(sm.get("critical") or 0),
            "serious": int(sm.get("serious") or 0),
            "moderate": int(sm.get("moderate") or 0),
            "minor": int(sm.get("minor") or 0),
        }
        issues = data.get("issues")
        data["issues"] = issues if isinstance(issues, list) else []
        return data
    except (json.JSONDecodeError, OSError):
        return None


def save_scan(scan_id, data):
    _ensure_scans_dir()
    path = os.path.join(SCANS_DIR, scan_id + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=None)


def get_recent_scan_ids():
    _ensure_scans_dir()
    ids = []
    for f in os.listdir(SCANS_DIR):
        if f.endswith(".json"):
            p = os.path.join(SCANS_DIR, f)
            ids.append((f[:-5], os.path.getmtime(p)))
    ids.sort(key=lambda x: x[1], reverse=True)
    return [x[0] for x in ids[:MAX_RECENT_SCANS]]


def list_all_scans_admin():
    """All saved scans for admin dashboard (newest first)."""
    _ensure_scans_dir()
    rows = []
    for f in os.listdir(SCANS_DIR):
        if not f.endswith(".json"):
            continue
        sid = f[:-5]
        if not _valid_scan_id(sid):
            continue
        path = os.path.join(SCANS_DIR, f)
        try:
            st = os.stat(path)
        except OSError:
            continue
        data = get_scan(sid) or {}
        rows.append({
            "scan_id": sid,
            "mtime": st.st_mtime,
            "size": st.st_size,
            "url": data.get("final_url") or data.get("url", ""),
            "total": data.get("total", 0),
            "score": data.get("score"),
            "standard_name": data.get("standard_name", ""),
            "scan_date": data.get("scan_date", ""),
        })
    rows.sort(key=lambda x: x["mtime"], reverse=True)
    return rows


def delete_scan_file(scan_id):
    if not _valid_scan_id(scan_id):
        return False
    path = os.path.join(SCANS_DIR, scan_id + ".json")
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def _admin_password_configured():
    return bool((os.environ.get("ADMIN_PASSWORD") or "").strip())


def _admin_logged_in():
    return session.get("admin") is True


@app.route("/")
def index():
    return render_template(
        "index.html",
        standards=STANDARDS,
        ai_configured=_openai_configured(),
    )


@app.route("/results")
def results_page():
    scan_id = request.args.get("scan_id")
    return render_template(
        "results.html",
        standards=STANDARDS,
        scan_id=scan_id,
        ai_configured=_openai_configured(),
    )


@app.route("/report")
def report_page():
    scan_id = request.args.get("scan_id")
    return render_template("report.html", standards=STANDARDS, scan_id=scan_id)


@app.route("/admin", methods=["GET", "POST"])
def admin_dashboard():
    configured = _admin_password_configured()
    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        if action == "logout":
            session.pop("admin", None)
            flash("Signed out.", "info")
            return redirect(url_for("admin_dashboard"))
        if action == "login" and configured:
            pw = (request.form.get("password") or "").strip().encode("utf-8")
            good = (os.environ.get("ADMIN_PASSWORD") or "").strip().encode("utf-8")
            try:
                ok = hmac.compare_digest(pw, good)
            except ValueError:
                ok = False
            if ok:
                session["admin"] = True
                flash("Welcome.", "info")
            else:
                flash("Incorrect password.", "error")
            return redirect(url_for("admin_dashboard"))
        if action == "delete" and _admin_logged_in():
            sid = (request.form.get("scan_id") or "").strip()
            if delete_scan_file(sid):
                flash("Scan deleted.", "info")
            else:
                flash("Could not delete scan.", "error")
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("admin_dashboard"))

    scans = list_all_scans_admin() if configured and _admin_logged_in() else []
    total_bytes = sum(s["size"] for s in scans) if scans else 0
    ai_configured = _openai_configured()
    return render_template(
        "admin.html",
        configured=configured,
        logged_in=_admin_logged_in(),
        scans=scans,
        scan_count=len(scans),
        total_bytes=total_bytes,
        ai_configured=ai_configured,
    )


@app.route("/api/ai/suggest-alt", methods=["POST"])
def api_suggest_alt():
    data = request.get_json() or {}
    src = (data.get("img_src") or "").strip()[:800]
    page_url = (data.get("page_url") or "").strip()[:800]
    context = (data.get("context") or "").strip()[:2000]
    title_attr = (data.get("title") or "").strip()[:200]
    if not src and not context:
        return jsonify({"success": False, "error": "img_src or context required"}), 400
    out = suggest_alt_text(src or "", page_url, context, title_attr or None)
    return jsonify({"success": True, **out})


@app.route("/api/ai/explain-fix", methods=["POST"])
def api_explain_fix():
    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify({"success": False, "error": "title required"}), 400
    payload = {
        "title": title,
        "description": (data.get("description") or "").strip(),
        "how_to_fix": (data.get("how_to_fix") or "").strip(),
        "severity": (data.get("severity") or "").strip(),
        "instances": data.get("instances") if isinstance(data.get("instances"), list) else [],
    }
    out = explain_issue_for_developers(payload)
    return jsonify({"success": True, **out})


@app.route("/api/standards", methods=["GET"])
def api_standards():
    return jsonify({"standards": STANDARDS})


@app.route("/api/scans/recent", methods=["GET"])
def api_recent_scans():
    recent = []
    for sid in get_recent_scan_ids():
        s = get_scan(sid)
        if s:
            recent.append({
                "scan_id": sid,
                "url": s.get("url", ""),
                "final_url": s.get("final_url", s.get("url", "")),
                "standard_name": s.get("standard_name", ""),
                "scan_date": s.get("scan_date", ""),
                "total": s.get("total", 0),
                "score": s.get("score", 100),
                "score_label": s.get("score_label", "Good"),
            })
    return jsonify({"recent": recent})


@app.route("/api/scan", methods=["POST"])
def api_scan():
    data = request.get_json() or {}
    url = (data.get("url") or "").strip()
    standard_id = (data.get("standard_id") or "section508").strip()

    if not url:
        return jsonify({"success": False, "error": "Website URL is required"}), 400

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    p = urlparse(url)
    if not p.netloc or not p.scheme:
        return jsonify({"success": False, "error": "Invalid URL. Use a full address like https://example.com"}), 400

    result = scan_url(url, standard_id)

    if not result.get("success"):
        return jsonify({"success": False, "error": result.get("error", "Scan failed")}), 400

    scan_id = str(uuid.uuid4())
    result["scan_id"] = scan_id
    d = datetime.utcnow()
    result["scan_date"] = d.strftime("%Y-%m-%d %H:%M UTC")
    result["scan_timestamp"] = d.isoformat() + "Z"
    # Normalize summary so clients and templates always have all severity keys
    sm = result.get("summary") or {}
    result["summary"] = {
        "critical": int(sm.get("critical") or 0),
        "serious": int(sm.get("serious") or 0),
        "moderate": int(sm.get("moderate") or 0),
        "minor": int(sm.get("minor") or 0),
    }
    save_scan(scan_id, result)

    resp = jsonify({
        "success": True,
        "scan_id": scan_id,
        "url": result["url"],
        "final_url": result.get("final_url", result["url"]),
        "standard_id": result["standard_id"],
        "standard_name": result["standard_name"],
        "standard_url": result["standard_url"],
        "standard_profile_note": result.get("standard_profile_note", ""),
        "summary": result["summary"],
        "total": result["total"],
        "scan_date": result["scan_date"],
        "score": result.get("score", 100),
        "score_label": result.get("score_label", "Good"),
    })
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return resp


@app.route("/api/scan/<scan_id>", methods=["GET"])
def api_scan_result(scan_id):
    data = get_scan(scan_id)
    if not data:
        return jsonify({"error": "Scan not found"}), 404
    return jsonify(data)


@app.route("/api/report/<scan_id>")
def api_report(scan_id):
    data = get_scan(scan_id)
    if not data:
        return jsonify({"error": "Scan not found"}), 404
    html = render_template("report_print.html", data=data)
    return Response(html, mimetype="text/html", headers={
        "Content-Disposition": "attachment; filename=accessibility-report.html"
    })


if __name__ == "__main__":
    app.run(debug=True, port=5029)
