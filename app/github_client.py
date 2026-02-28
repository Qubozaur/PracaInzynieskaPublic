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


def get_github_connection(git_integration, owner, repo_name):
    git_connection = Github(
        login_or_token=git_integration.get_access_token(
            git_integration.get_repo_installation(owner, repo_name).id
        ).token
    )
    return git_connection, owner, repo_name


def get_repo_python_files(repo, max_files: int = 5) -> dict:
    python_files = {}
    contents = repo.get_contents("")
    while contents:
        if len(python_files) >= max_files:
            break
        file_content = contents.pop(0)
        if file_content.type == "dir":
            contents.extend(repo.get_contents(file_content.path))
        elif file_content.path.endswith(".py") and not file_content.path.endswith("__init__.py"):
            python_files[file_content.path] = file_content.decoded_content.decode("utf-8")
    return python_files
