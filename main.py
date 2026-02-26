import os
import requests
from flask import Flask, request
from app.github_client import get_github_integration, get_github_connection

app = Flask(__name__)
git_integration = get_github_integration()


@app.route("/", methods=['POST'])
def bot():
    payload = request.json
    git_connection, owner, repo_name = get_github_connection(git_integration)
    if git_connection is None:
        return "ok"

    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    issue = repo.get_issue(number=payload['pull_request']['number'])

    response = requests.get(url='https://meme-api.com/gimme')
    if response.status_code != 200:
        return 'ok'

    meme_url = response.json()['preview'][-1]
    issue.create_comment(f"![Alt Text]({meme_url})")
    return "ok"


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))