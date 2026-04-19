import time
from app.github_client import get_github_connection
from app.AI.pinecone_client import index_repo_files
from app.firestore.main import log_push
from app.AI.push_code_review_analysis import run_push_code_review_analysis

def handle_push_sequential(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    handle_push(payload, git_integration, owner, repo_name)
    handle_push_code_review(git_integration, owner, repo_name, payload, model_type,temperature)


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
                    except Exception as e:
                        pass
        timings["collect_files_ms"] = round((time.perf_counter() - start), 2)

        if changed_files:
            start = time.perf_counter()
            index_repo_files(changed_files, repo_name)
            timings["index_repo_ms"] = round((time.perf_counter() - start), 2)
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)

        log_push(owner=owner, repo_name=repo_name, status="success", timings=timings, changed_files_count=len(changed_files))
        return True
    
    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling push: {e}")
        log_push(owner=owner, repo_name=repo_name, status="error", timings=timings, error=str(e), changed_files_count=0)
        return False


def create_issue(repo, title="Automatic issue", body=""):
    """
    Funkcja tworząca nowe issue.

    Parametry:
        repo - obiekt repozytorium
        title - tytuł issue (domyślnie "Automatic issue")
        body - treść issue
    
    Zwraca:
        issue - przy sukcesie
        None - przy porażce 
    """
    try:
        new_issue = repo.create_issue(title=title, body=body, labels=["auto-generated"])
        print(f"[INFO] Created new issue #{new_issue.number}")
        return new_issue
    except Exception as e:
        print(f"[ERROR] Error while creating new issue: {e}")
        return None


def handle_push_code_review(git_integration, owner, repo_name, payload, model_type="gpt-4o-mini", temperature=0):
    """
    Funkcja obsługująca automatyczny code review podczas każdorazowego uaktualnienia repozytorium
    Loguje, liczy czasy, zapisuje do Firestore, tworzy komentarz

    Parametry:
        git_integration - obiekt
        owner - właściciel repozytorium 
        repo_name - nazwa repozytroium 

    Zwraca: 
        True - przy sukcesie
        False - przy porażce
    """

    start_function = time.perf_counter()         # zaczyna liczyć czas wykonywania się funkcji
    timings = {}                                 # słownik, który trzyma wszystkie ważne czasy wywołań 

    print("======HANDLE PUSH CODE REVIEW======") # logowanie w Google Cloud console dla widoczności 

    start = time.perf_counter()                  # zaczyna liczyć dla get_github_connection
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)                   # zapisuje czas w timings w dalszym kodzie nie bede tego komentować 
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")           # logging w Google Cloud console dla widoczności 
    if git_connection is None:                                                                  # jeśli nie ma obiektu git_connection to loguje to w Google Cloud Firestore, kończy działanie 
        log_push(owner=owner, repo_name=repo_name, status="error", timings={}, error="github_connection_failed", changed_files_count=0) # zapis do Firestore 
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        review = run_push_code_review_analysis(question="Review the latest push changes.",repo=repo, payload=payload, model_type=model_type, temperature=temperature)
        create_issue(repo, title=f"Code review: push na {payload.get('ref', '').replace('refs/heads/', '')}", body=review)        # tworzy nowy komentarz 
        timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")

        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_push(owner=owner, repo_name=repo_name, status="success", timings=timings, changed_files_count=0) # zapis do Firestore 
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling push: {e}")
        log_push(owner=owner, repo_name=repo_name, status="error", timings=timings, error=str(e), changed_files_count=0) # zapis do Firestore 
        return False