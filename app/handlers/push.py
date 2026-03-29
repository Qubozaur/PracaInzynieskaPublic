import time
from app.github_client import get_github_connection
from app.AI.pinecone_client import index_repo_files
from app.firestore.main import log_push
import re

def handle_push_sequential(payload, git_integration, owner, repo_name):
    handle_push_code_review(payload, git_integration, owner, repo_name)
    handle_push(payload, git_integration, owner, repo_name)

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

        log_push(owner=owner, repo_name=repo_name, status="success", timings=timings, changed_files_count=len(changed_files))
        return True
    
    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling push: {e}")
        log_push(owner=owner, repo_name=repo_name, status="success", timings=timings, error=str(e), changed_files_count=0)
        return False


def extract_issue_numbers(commit_message):
    return re.findall(r'#(\d+)', commit_message)


def get_next_issue_number(repo):
    try:
        issues = repo.get_issues(state="all", sort="created", direction="desc")
        last_issue = next(iter(issues), None)
        if last_issue:
            return last_issue.number + 1
        return 1
    except Exception as e:
        print(f"[WARN] Nie udało się pobrać ostatniego issue: {e}")
        return None


def create_next_issue(repo, title="Automatyczne issue", body=""):
    next_number = get_next_issue_number(repo)
    if next_number is None:
        print("[WARN] Nie udało się ustalić numeru nowego issue.")
        return None
    try:
        new_issue = repo.create_issue(title=title, body=body)
        print(f"[INFO] Utworzono issue #{new_issue.number} (oczekiwano #{next_number})")
        return new_issue
    except Exception as e:
        print(f"[ERROR] Nie udało się stworzyć issue: {e}")
        return None


def post_issue_comment(repo, issue_numbers, message):
    for issue_number in issue_numbers:
        try:
            issue = repo.get_issue(int(issue_number))
            issue.create_comment(message)
        except Exception as e:
            print(f"[WARN] Nie udało się dodać komentarza do issue #{issue_number}: {e}")


def handle_push_code_review(payload, git_integration, owner, repo_name):
    print("======HANDLE PUSH CODE REVIEW======")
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
        all_issue_numbers = set()

        start = time.perf_counter()
        for commit in payload.get("commits", []):
            issue_numbers = extract_issue_numbers(commit.get("message", ""))
            all_issue_numbers.update(issue_numbers)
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
            timings["index_repo_ms"] = round((time.perf_counter() - start), 2)

        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        log_push(owner=owner, repo_name=repo_name, status="success", timings=timings, changed_files_count=len(changed_files))

        if all_issue_numbers:
            post_issue_comment(repo, all_issue_numbers, "Push przetworzony pomyślnie.")
        else:
            create_next_issue(
                repo,
                title=f"Push bez powiązanego issue – {repo_name}",
                body="Automatycznie wygenerowane issue dla push bez referencji #."
            )

        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling push: {e}")
        log_push(owner=owner, repo_name=repo_name, status="error", timings=timings, error=str(e), changed_files_count=0)
        if 'repo' in locals() and all_issue_numbers:
            post_issue_comment(repo, all_issue_numbers, f"Push nie powiódł się: `{e}`")
        return False