import uuid
from datetime import datetime, timezone

from google.cloud import firestore

db = firestore.Client()


def log_issue(issue_id, issue_number, owner, repo_name, status, timings, error=None, message=None):
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":       str(uuid.uuid4()),
            "timestamp":    firestore.SERVER_TIMESTAMP,
            "issue_id":     issue_id,
            "issue_number": issue_number,
            "owner":        owner,
            "repo":         repo_name,
            "status":       status,
            "error":        error,
            "timings_ms":   timings,
            "message":      message,
        }
        (
            db.collection("issue_logs").document(day_key).collection("events").add(doc)
        )
    except Exception as e:
        print(f"[WARN] Firestore log failed: {e}")


def log_push(owner, repo_name, status, timings, error=None, changed_files_count=0):
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":              str(uuid.uuid4()),
            "timestamp":           firestore.SERVER_TIMESTAMP,
            "owner":               owner,
            "repo":                repo_name,
            "status":              status,
            "error":               error,
            "changed_files_count": changed_files_count,
            "timings_ms":          timings,
        }
        db.collection("push_logs").document(day_key).collection("events").add(doc)
    except Exception as e:
        print(f"[WARN] Firestore log_push failed: {e}")

def log_pull(pull_request_id, pull_request_number, owner, repo_name, status, timings, error=None, message=None):
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":           str(uuid.uuid4()),
            "timestamp":        firestore.SERVER_TIMESTAMP,
            "pull_request_id":  pull_request_id,
            "issue_number":     pull_request_number,
            "owner":            owner,
            "repo":             repo_name,
            "status":           status,
            "error":            error,
            "timings_ms":       timings,
            "message":      message,
        }
        (
            db.collection("pull_request_logs").document(day_key).collection("events").add(doc)
        )
    except Exception as exc:
        print(f"[WARN] Firestore log failed: {exc}")


def log_issue_comment(issue_id, issue_number, owner, repo_name, status, timings, error=None):
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":       str(uuid.uuid4()),
            "timestamp":    firestore.SERVER_TIMESTAMP,
            "issue_id":     issue_id,
            "issue_number": issue_number,
            "owner":        owner,
            "repo":         repo_name,
            "status":       status,
            "error":        error,
            "timings_ms":   timings,
        }
        (
            db.collection("issue_comment_logs").document(day_key).collection("events").add(doc)
        )
    except Exception as e:
        print(f"[WARN] Firestore log failed: {e}")
