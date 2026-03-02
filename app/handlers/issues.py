import time
from app.AI.issue_analysis import run_issue_analysis
from app.github_client import get_github_connection
import threading

_processed_issues = set()
_lock = threading.Lock()

def handle_issue(payload, git_integration, owner, repo_name):
    print("======HANDLE ISSUE======")
    start_function = time.perf_counter()
    if payload.get("action") != "opened":
        return False
    
    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]
    problem = payload["issue"]["body"]

    if "issue" not in payload:
        return False
    
    with _lock:
        if issue_id in _processed_issues:
            return False
        _processed_issues.add(issue_id)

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
        issue = repo.get_issue(number=issue_number)
        end = time.perf_counter()
        print(f"[INFO] Get issue number: {end-start:0.2f} seconds")
        
        start = time.perf_counter()
        possible_solution = run_issue_analysis(problem, repo, issue)
        end = time.perf_counter()
        print(f"[INFO] LLM issue analysis: {end-start:0.2f} seconds")

        if possible_solution:
            start = time.perf_counter()
            issue.create_comment(possible_solution)
            end = time.perf_counter()
            print(f"[INFO] Issue create comment: {end-start:0.2f} seconds")
        
        end_function = time.perf_counter()
        print(f"[INFO] Function runtime: {end_function-start_function:0.2f} seconds")
        return True

    except Exception as e:
        print(f"[ERROR] Error while handling issue {e}")
        return False