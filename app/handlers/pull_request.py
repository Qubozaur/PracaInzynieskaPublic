import time
import threading
from app.AI.pull_request_analysis import run_pull_request_analysis
from app.github_client import get_github_connection
from app.firestore.main import log_pull


_processed_issues = set()
_lock = threading.Lock()

def handle_pull_request(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini"):
    print("======HANDLE PULL REQUEST======")
    start_function = time.perf_counter()
    timings = {}

    if payload.get("action") != "opened":
        return False

    pull_request_data = payload.get("pull_request")
    pull_request_id = payload["pull_request"]["id"]
    pull_request_number = pull_request_data.get("number")

    
    if not pull_request_data or not pull_request_id or not pull_request_number:
        return False

    with _lock:
        if pull_request_id in _processed_issues:
            return False
        _processed_issues.add(pull_request_id)
    
    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        pr = repo.get_pull(pull_request_number)
        timings["get_pull_request_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get pull number: {timings['get_pull_request_ms']} seconds")
        
        start = time.perf_counter()
        files = pr.get_files()
        timings["get_diff_files_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get diff files: {timings['get_diff_files_ms']} seconds")
        
        diff = "\n".join([
            f"### {f.filename}\n{f.patch}" 
            for f in files 
            if f.patch
        ])
        
        if not diff:
            return False
        
        start = time.perf_counter()
        pull_request_comment = run_pull_request_analysis(diff, repo, pr, model_type)
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM pull request analysis: {timings['llm_analysis_ms']} seconds")

        if pull_request_comment:
            start = time.perf_counter()
            pr.create_issue_comment(pull_request_comment)
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="success", timings=timings, message=str(pull_request_comment))
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling pull request {e}")
        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error=str(e))
        return False