import time
import threading
from app.AI.pull_request_analysis import run_pull_request_analysis
from app.github_client import get_github_connection
from app.firestore.main import log_pull


def handle_pull_request(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    """
    Funkcja obsługująca całą otoczkę generowania odpowiedzi.
    Szuka issue, loguje, liczy czasy, zapisuje do Firestore, tworzy comment

    Parametry:
        payload - response od Github API
        git_integration - obiekt
        owner - właściciel repozytorium 
        repo_name - nazwa repozytroium 
        model_type - typ modelu wykorzystwyany do tworzenia odpowiedzi
        temperature - domyślnie 0 (skala 0 - 1), zakres kreatywności odpoweidzi modelu

    Zwraca: 
        True - Wykonanie poprawne
        False - Błąd w działaniu
    """
    start_function = time.perf_counter()                    # zaczyna liczyć czas wykonywania się funkcji
    timings = {}                                            # słownik, który trzyma wszystkie ważne czasy wywołań 
    if payload.get("action") != "opened":                   # jeśli akcja issue jest inna niż otwarta zwraca False i kończy działanie
        return False



    print("======HANDLE PULL REQUEST======")                # logowanie w Google Cloud console dla widoczności 

    pull_request_data = payload.get("pull_request")         # pobiera dane pull requesta z payloada
    pull_request_id = payload["pull_request"]["id"]         # pobiera id pull requesta z payloada
    pull_request_number = pull_request_data.get("number")   # pobiera numer pull requesta z danych pull requesta

    
    if not pull_request_data or not pull_request_id or not pull_request_number: # jeśli nie ma jakiegoś elementu z poprzenidch kończy działanie
        return False

    start = time.perf_counter()                                                                     # zaczyna liczyć dla get_github_connection
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)     # zwraca git_connection, ownera i repo_name
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)                       # zapisuje czas w timings w dalszym kodzie nie bede tego komentować
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")               # logging w Google Cloud console dla widoczności

    if git_connection is None:                                                                      # jeśli nie ma obiektu git_connection to loguje to w Google Cloud Firestore, kończy działanie 
        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")                                      # pobiera bardzo duży response z danymi o repozytorium 
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        pr = repo.get_pull(pull_request_number)                                                     # szuka pull requesta o podanym numerze
        timings["get_pull_request_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get pull number: {timings['get_pull_request_ms']} seconds")
        
        start = time.perf_counter()
        files = pr.get_files()                                                                      # pliki z pull requesta, ci suę zmieniło 
        timings["get_diff_files_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get diff files: {timings['get_diff_files_ms']} seconds")
        
        diff = "\n".join([                                                                          # różnice w pull requeście, co się zmieniło 
            f"### {f.filename}\n{f.patch}" 
            for f in files 
            if f.patch
        ])
        
        if not diff:
            return False
        
        start = time.perf_counter()
        pull_request_comment = run_pull_request_analysis(diff, repo, pr, model_type, temperature)               # analiza pull requesta
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM pull request analysis: {timings['llm_analysis_ms']} seconds")

        if pull_request_comment:
            start = time.perf_counter()
            pr.create_issue_comment(pull_request_comment)                                          # bot tworzy nowy komentarz 
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="success", timings=timings, message=str(pull_request_comment)) # zapis do Firestore 
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling pull request {e}")
        log_pull(pull_request_id=pull_request_id, pull_request_number=pull_request_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error=str(e)) # zapis do Firestore 
        return False