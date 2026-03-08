import time
from app.github_client import get_github_connection
from app.AI.pinecone_client import index_repo_files
from app.firestore.main import log_push

def handle_push(payload, git_integration, owner, repo_name):
    start_function = time.perf_counter()
    timings = {}

    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)

    if git_connection is None:
        log_push(owner=owner, repo_name=repo_name, status="error", timings={}, error="github_connection_failed", changed_files_count=0)
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)

        changed_files = {}
        start = time.perf_counter()
        for commit in payload.get("commits", []):
            for file_path in commit.get("added", []) + commit.get("modified", []):
                if file_path.endswith(".py") and not file_path.endswith("__init__.py"):
                    try:
                        content = repo.get_contents(file_path).decoded_content.decode("utf-8")
                        changed_files[file_path] = content
                    except:
                        pass
        timings["collect_files_ms"] = round((time.perf_counter() - start), 2)

        if changed_files:
            start = time.perf_counter()
            index_repo_files(changed_files, repo_name)
            timings["index_repo_ms"]= round((time.perf_counter() - start), 2)
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)

        log_push(owner=owner, repo_name=repo_name, status="succes", timings=timings, changed_files_count=len(changed_files))
        return True
    
    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function) * 1000, 2)
        print(f"[ERROR] Error while handling push: {e}")
        log_push(owner=owner, repo_name=repo_name, status="succes", timings=timings, error=str(e), changed_files_count=0)
        return False
