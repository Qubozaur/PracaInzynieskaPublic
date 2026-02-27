from app.AI.main import run_issue_analysis
from app.github_client import get_github_connection, get_repo_python_files
from app.handlers.issue_context import get_issue_context


def handle_issue(payload, git_integration):
    git_connection, owner, repo_name = get_github_connection(git_integration)
    if git_connection is None:
        return False

    if payload.get("action") != "opened":
        return False

    repo = git_connection.get_repo(f"{owner}/{repo_name}")

    issue_number = payload["issue"]["number"]
    issue = repo.get_issue(number=issue_number)

    problem = issue.body

    possible_solution = run_issue_analysis(problem, repo)

    issue.create_comment(f"{possible_solution}")

    return True