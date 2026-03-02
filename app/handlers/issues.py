from app.AI.issue_analysis import run_issue_analysis
from app.github_client import get_github_connection
import threading

_processed_issues = set()
_lock = threading.Lock()

def handle_issue(payload, git_integration, owner, repo_name):
    if payload.get("action") != "opened":
        return False

    if "issue" not in payload:
        return False

    issue_id = payload["issue"]["id"]
    
    with _lock:
        if issue_id in _processed_issues:
            print(f"[SKIP] Issue {issue_id} already processing")
            return False
        _processed_issues.add(issue_id)

    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    if git_connection is None:
        return False

    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    issue_number = payload["issue"]["number"]
    problem = payload["issue"]["body"]
    issue = repo.get_issue(number=issue_number)
    possible_solution = run_issue_analysis(problem, repo, issue)
    issue.create_comment(possible_solution)
    return True