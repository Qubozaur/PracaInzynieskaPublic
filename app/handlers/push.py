from app.github_client import get_github_connection, get_repo_python_files
from app.AI.pinecone_client import index_repo_files

def handle_push(payload, git_integration, owner, repo_name):
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    
    changed_files = {}
    for commit in payload.get("commits", []):
        for file_path in commit.get("added", []) + commit.get("modified", []):
            if file_path.endswith(".py") and not file_path.endswith("__init__.py"):
                try:
                    content = repo.get_contents(file_path).decoded_content.decode("utf-8")
                    changed_files[file_path] = content
                except:
                    pass
    
    if changed_files:
        index_repo_files(changed_files, repo_name)
    return True