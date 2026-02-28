from app.github_client import get_github_connection, get_repo_python_files
from app.AI.pinecone_client import index_repo_files

def handle_push(payload, git_integration, owner, repo_name):
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    if git_connection is None:
        return False
    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    files = get_repo_python_files(repo, max_files=50)
    index_repo_files(files, repo_name)
    return True