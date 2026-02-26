import os
from github import Github, GithubIntegration
from flask import request
from app.google.main import get_secret

app_id = os.environ.get('APP_ID')

try:
    app_key = get_secret('github-app-key')
    print("Secret loaded successfully")
except Exception as e:
    print(f"Error loading secret: {e}")
    app_key = None


def get_github_integration():
    return GithubIntegration(app_id, app_key)


def get_github_connection(git_integration):
    payload = request.json
    if not all(k in payload.keys() for k in ['action', 'pull_request']) or \
            payload['action'] != 'opened':
        return None, None, None

    owner = payload['repository']['owner']['login']
    repo_name = payload['repository']['name']

    git_connection = Github(
        login_or_token=git_integration.get_access_token(
            git_integration.get_repo_installation(owner, repo_name).id
        ).token
    )

    return git_connection, owner, repo_name