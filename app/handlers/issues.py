from math import log
import time
from app.AI.issue_analysis import run_issue_analysis
from app.github_client import get_github_connection
import threading
from app.firestore.main import log_issue

_processed_issues = set()
_lock = threading.Lock()

def handle_issue(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini"):
    print("======HANDLE ISSUE======")
    start_function = time.perf_counter()
    timings = {}
    if payload.get("action") != "opened":
        return False
    
    if "issue" not in payload:
        return False
    
    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]
    problem = payload["issue"]["body"]
    
    with _lock:
        if issue_id in _processed_issues:
            return False
        _processed_issues.add(issue_id)

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False
        
    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")
        
        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")
        
        start = time.perf_counter()
        possible_solution = run_issue_analysis(problem, repo, issue, model_type)
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM issue analysis: {timings['llm_analysis_ms']} seconds")
        if possible_solution:
            start = time.perf_counter()
            issue.create_comment(possible_solution)
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings, message=possible_solution)
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue {e}")
        log_issue(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False