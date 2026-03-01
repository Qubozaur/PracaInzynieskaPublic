import os
from github import Github, GithubIntegration

app_id = os.environ.get('APP_ID')
app_key = os.environ.get('GITHUB_APP_KEY')

_git_integration = None

def get_github_integration():
    global _git_integration
    if _git_integration is None:
        _git_integration = GithubIntegration(app_id, app_key)
    return _git_integration

def get_github_connection(git_integration, owner, repo_name):
    git_connection = Github(
        login_or_token=git_integration.get_access_token(
            git_integration.get_repo_installation(owner, repo_name).id
        ).token
    )
    return git_connection, owner, repo_name

def get_repo_python_files(repo, max_files: int = 20) -> dict:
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