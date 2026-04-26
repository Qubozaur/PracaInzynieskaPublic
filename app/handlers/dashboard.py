from flask import Blueprint, jsonify
from app.firestore.main import get_all_push, get_all_issues, get_all_pull_requests
from datetime import datetime, timezone

dashboard_bp = Blueprint("dashboard", __name__)

def _aggregate_authors(push_logs):
    authors = {}
    for log in push_logs:
        author = log.get("author", "unknown")
        if author not in authors:
            authors[author] = {"author": author, "pushes": 0, "files_changed": 0}
        authors[author]["pushes"] += 1
        authors[author]["files_changed"] += log.get("changed_files_count", 0)
    return sorted(authors.values(), key=lambda x: x["pushes"], reverse=True)

def _aggregate_statuses(logs):
    success = sum(1 for l in logs if l.get("status") == "success")
    error   = sum(1 for l in logs if l.get("status") == "error")
    return {"success": success, "error": error, "total": success + error}

def _aggregate_hourly(push_logs):
    hours = {str(h): 0 for h in range(24)}
    for log in push_logs:
        ts = log.get("timestamp")
        if ts and hasattr(ts, "hour"):
            hours[str(ts.hour)] = hours.get(str(ts.hour), 0) + 1
    return [{"hour": h, "count": hours[h]} for h in hours]

@dashboard_bp.route("/api/dashboard/repos")
def get_repos():
    push_logs = get_all_push()
    repos = list(set(l.get("repo") for l in push_logs if l.get("repo")))
    return jsonify({"repos": sorted(repos)})
    
@dashboard_bp.route("/api/dashboard/today")
def get_dashboard_today():
    push_logs  = get_all_push()
    issue_logs = get_all_issues()
    pull_logs  = get_all_pull_requests()

    return jsonify({
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "summary": {
            "pushes":        len(push_logs),
            "issues":        len(issue_logs),
            "pull_requests": len(pull_logs),
            "files_changed": sum(l.get("changed_files_count", 0) for l in push_logs),
        },
        "statuses": {
            "pushes":        _aggregate_statuses(push_logs),
            "issues":        _aggregate_statuses(issue_logs),
            "pull_requests": _aggregate_statuses(pull_logs),
        },
        "authors": _aggregate_authors(push_logs),
        "hourly":  _aggregate_hourly(push_logs),
    })