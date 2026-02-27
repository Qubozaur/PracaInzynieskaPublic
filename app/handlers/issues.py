from app.github_client import get_github_connection
import requests
from app.handlers.pull_request import get_random_meme

def handle_issue(payload, git_integration):
    git_connection, owner, repo_name = get_github_connection(git_integration)
    if git_connection is None:
        return False

    if payload.get("action") != "opened":
        return False

    repo = git_connection.get_repo(f"{owner}/{repo_name}")

    issue_number = payload["issue"]["number"]
    issue = repo.get_issue(number=issue_number)

    meme_url = get_random_meme()
    if meme_url is None:
        return False

    issue.create_comment(f"![meme]({meme_url})")

    return True