import time
from app.AI.pull_request_analysis import run_pull_request_analysis
from app.github_client import get_github_connection
import threading

_processed_issues = set()
_lock = threading.Lock()

def handle_pull_request(payload, git_integration, owner, repo_name):
    print("======HANDLE PULL REQUEST======")
    start_function = time.perf_counter()
    if payload.get("action") != "opened":
        return False

    pr_data = payload.get("pull_request")
    pr_id = payload["pull_request"]["id"]
    pr_number = pr_data.get("number")

    
    if not pr_data or not pr_id or not pr_number:
        return False

    with _lock:
        if pr_id in _processed_issues:
            return False
        _processed_issues.add(pr_id)
    
    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    if git_connection is None:
        return False
    end = time.perf_counter()
    print(f"[INFO] Get github connection: {end-start:0.2f} seconds")

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        end = time.perf_counter()
        print(f"[INFO] Get repo: {end-start:0.2f} seconds")

        start = time.perf_counter()
        pr = repo.get_pull(pr_number)
        end = time.perf_counter()
        print(f"[INFO] Get pull number: {end-start:0.2f} seconds")
        
        start = time.perf_counter()
        files = pr.get_files()
        end = time.perf_counter()
        print(f"[INFO] Get diff files: {end-start:0.2f} seconds")
        
        diff = "\n".join([
            f"### {f.filename}\n{f.patch}" 
            for f in files 
            if f.patch
        ])
        
        if not diff:
            return False
        
        start = time.perf_counter()
        pull_request_comment = run_pull_request_analysis(diff, repo, pr)
        end = time.perf_counter()
        print(f"[INFO] LLM issue analysis: {end-start:0.2f} seconds")

        if pull_request_comment:
            start = time.perf_counter()
            pr.create_issue_comment(pull_request_comment)
            end = time.perf_counter()
            print(f"[INFO] Issue create comment: {end-start:0.2f} seconds")
        
        end_function = time.perf_counter()
        print(f"[INFO] Function runtime: {end_function-start_function:0.2f} seconds")
        return True

    except Exception as e:
        print(f"[ERROR] Error while handling pull request {e}")
        return False