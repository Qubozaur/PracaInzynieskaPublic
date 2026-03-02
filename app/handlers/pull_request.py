from math import exp
from turtle import pos
from unittest import expectedFailure
from app.AI.pull_request_analysis import run_pull_request_analysis
from app.github_client import get_github_connection
import threading

_processed_issues = set()
_lock = threading.Lock()

def handle_pull_request(payload, git_integration, owner, repo_name):
    if payload.get("action") != "opened":
        return False

    pr_data = payload.get("pull_request")
    if not pr_data:
        return False

    pr_id = payload["pull_request"]["id"]
    pr_number = pr_data.get("number")
    problem = pr_data.get("body") 
    if not pr_id or not pr_number:
        return False

    with _lock:
        if pr_id in _processed_issues:
            return False
        _processed_issues.add(pr_id)

    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    if git_connection is None:
        return False

    try:
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        issue = repo.get_issue(number=pr_number)
        pull_request_comment = run_pull_request_analysis(problem, repo, issue)

        if pull_request_comment:
            issue.create_comment(pull_request_comment)

        return True

    except Exception as e:
        print(f"[ERROR] Error while handling pull request {e}")
        return False