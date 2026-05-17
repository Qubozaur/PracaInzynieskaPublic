import uuid
from datetime import datetime, timezone
from google.cloud import firestore

db = firestore.Client()

def set_issue_ignored(issue_id: int, ignored: bool):
    """Ustawia lub usuwa flagę ignored dla danego issue w Firestore."""
    db = firestore.Client()
    doc_ref = db.collection("ignored_issues").document(str(issue_id))
    if ignored:
        doc_ref.set({"ignored": True})
    else:
        doc_ref.delete()


def is_issue_ignored(issue_id: int) -> bool:
    """Zwraca True jeśli issue ma ustawioną flagę ignored w Firestore."""
    db = firestore.Client()
    doc_ref = db.collection("ignored_issues").document(str(issue_id))
    doc = doc_ref.get()
    return doc.exists and doc.to_dict().get("ignored", False)

    
def log_issue(issue_id, issue_number, owner, repo_name, status, timings, error=None, message=None):
    """ Logowanie do firestore dla issue """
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


def log_push(owner, repo_name, status, timings, error=None, changed_files_count=0, author=None):
    """ Logowanie do Firestore dla pusha """
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":              str(uuid.uuid4()),
            "timestamp":           firestore.SERVER_TIMESTAMP,
            "owner":               owner,
            "author":              author,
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
    """ Logowanie do Firestore dla Merge Pulla """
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
    """ Logowanie dla komentarza dla issue """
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


def get_all_issues(limit: int = 100):
    issues = []
    from datetime import datetime, timezone
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    events = (
        db.collection("issue_logs")
        .document(day_key)
        .collection("events")
        .limit(limit)
        .stream()
    )
    for event in events:
        issues.append(event.to_dict())
    return issues


def get_all_pull_requests(limit: int = 100):
    pull_requests = []
    from datetime import datetime, timezone
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    events = (
        db.collection("pull_request_logs")
        .document(day_key)
        .collection("events")
        .limit(limit)
        .stream()
    )
    for event in events:
        pull_requests.append(event.to_dict())
    return pull_requests


def get_all_push(limit: int = 100):
    push = []
    from datetime import datetime, timezone
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    events = (
        db.collection("push_logs")
        .document(day_key)
        .collection("events")
        .limit(limit)
        .stream()
    )
    for event in events:
        push.append(event.to_dict())
    return push


def log_quality_evaluation(issue_id, issue_number, owner, repo_name, model_type, evaluation):
    """ Logowanie do Firestore ewaluacji jakości wygenerowanego przez LLM kodu (Moduł oceny jakości) """
    try:
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        doc = {
            "log_id":             str(uuid.uuid4()),
            "timestamp":          firestore.SERVER_TIMESTAMP,
            "issue_id":           issue_id,
            "issue_number":       issue_number,
            "owner":              owner,
            "repo":               repo_name,
            "model_type":         model_type,
            "files":              evaluation.get("files", []),
            "aggregate":          evaluation.get("aggregate", {}),
        }
        db.collection("quality_logs").document(day_key).collection("events").add(doc)
    except Exception as e:
        print(f"[WARN] Firestore log_quality_evaluation failed: {e}")


def get_all_quality_evaluations(limit: int = 100):
    """ Pobiera wszystkie ewaluacje jakości z dzisiejszego dnia (do dashboardu/raportów) """
    evaluations = []
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    events = (
        db.collection("quality_logs")
        .document(day_key)
        .collection("events")
        .limit(limit)
        .stream()
    )
    for event in events:
        evaluations.append(event.to_dict())
    return evaluations


def log_raport(issue_id, issue_number, owner, repo_name, status, timings, error=None, message=None):
    """ Logowanie do Firestore dla raportów """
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
            db.collection("raport_logs").document(day_key).collection("events").add(doc)
        )
    except Exception as e:
        print(f"[WARN] Firestore log failed: {e}")
