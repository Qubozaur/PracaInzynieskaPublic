from app.github_client import get_github_connection
import requests

def get_random_meme():
    try:
        response = requests.get(
            "https://meme-api.com/gimme",
            timeout=5
        )
        response.raise_for_status()

        data = response.json()
        previews = data.get("preview")

        if not previews:
            return None

        return previews[-1]

    except (requests.RequestException, ValueError):
        return None

 

def handle_pull_request(payload, git_integration):
    git_connection, owner, repo_name = get_github_connection(git_integration)
    if git_connection is None:
        return False

    if "pull_request" not in payload or payload.get("action") != "opened":
        return False

    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    pr_number = payload["pull_request"]["number"]
    pr = repo.get_pull(number=pr_number)

    meme_url = get_random_meme()
    if meme_url is None:
        return False

    pr.create_issue_comment(f"![meme]({meme_url})")

    return True