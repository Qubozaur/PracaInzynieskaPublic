import time
from datetime import datetime, timezone
from app.AI.issue_analysis import run_issue_analysis
from app.github_client import get_github_connection
from app.firestore.main import log_issue, log_issue_comment, set_issue_ignored, is_issue_ignored, log_raport, log_quality_evaluation
from app.utils.code_extraction import extract_code_changes
from app.utils.create_changed_branch import create_branch_with_changes
from app.utils.raport_generator import generate_raport_pdf, generate_raport
from app.AI.requirements_analysis import run_requirements_analysis
from app.AI.push_code_review_analysis import run_push_code_review_analysis
from app.AI.test_analysis import run_test_generation_analysis
from app.evaluation.code_quality import evaluate_code_changes, format_quality_summary


def handle_issue(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    """
    Funkcja obsługująca całą otoczkę generowania odpowiedzi.
    Szuka issue, loguje, liczy czasy, zapisuje do Firestore, tworzy komentarz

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
    start_function = time.perf_counter()       # zaczyna liczyć czas wykonywania się funkcji
    timings = {}                               # słownik, który trzyma wszystkie ważne czasy wywołań 
    if payload.get("action") != "opened":      # jeśli akcja issue jest inna niż otwarta zwraca False i kończy działanie
        return False
    
    if "issue" not in payload:                 # jeśli issue nie ma w payload, zwraca Falase i kończy działanie 
        return False

    labels = [l["name"] for l in payload["issue"].get("labels", [])]
    if "auto-generated" in labels:
        print("[INFO] Skipping issue analysis - auto generated issue.")
        return False

    issue_title = payload["issue"]["title"].strip().lower()
    issue_body = payload["issue"]["body"].strip().lower()
    if issue_title == "raport" and issue_body == "generate":
        return False                           # oddaj do handle_issue_raport

    issue_id = payload["issue"]["id"]          # pobiera id issue z payload
    issue_number = payload["issue"]["number"]  # pobiera numer issue z payload 
    problem = payload["issue"]["body"]         # pobiera dokładny komentarz z danego issue 
    

    print("======HANDLE ISSUE======")          # logowanie w Google Cloud console dla widoczności 

    start = time.perf_counter()                # zaczyna liczyć dla get_github_connection
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name) # zwraca git_connection, ownera i repo_name
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)                   # zapisuje czas w timings w dalszym kodzie nie bede tego komentować 
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")           # logging w Google Cloud console dla widoczności 

    if git_connection is None:                                                                  # jeśli nie ma obiektu git_connection to loguje to w Google Cloud Firestore, kończy działanie 
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False
        
    try:
        start = time.perf_counter()                                                             
        repo = git_connection.get_repo(f"{owner}/{repo_name}")                                  # pobiera bardzo duży response z danymi o repozytorium 
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")
        
        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)                                             # szuka issue z repo a danym numerze, który został pobarny wcześniej 
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")
        
        start = time.perf_counter()
        possible_solution = run_issue_analysis(problem, repo, issue, model_type, temperature)                # zwraca analizę problemu wygenerowaną przez LLM
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM issue analysis: {timings['llm_analysis_ms']} seconds")

        quality_summary = ""                                                                    # markdown summary dopinany pod komentarz bota (pusty jeśli brak plików)
        if possible_solution:
            start = time.perf_counter()
            code_changes = extract_code_changes(possible_solution)                              # wyciąga pliki z propozycji LLM (regex)
            evaluation = evaluate_code_changes(code_changes)                                    # AST + pylint dla każdego pliku
            timings["quality_evaluation_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Quality evaluation: {timings['quality_evaluation_ms']} seconds (avg score {evaluation['aggregate']['average_score']}/10)")
            quality_summary = format_quality_summary(evaluation)                                # markdown do dopięcia pod komentarz
            log_quality_evaluation(issue_id, issue_number, owner, repo_name, model_type, evaluation) # zapis do Firestore (kolekcja quality_logs)

        if possible_solution:                                                                   # jeśli taka analiza została wykonana poprawnie
            start = time.perf_counter()
            issue.create_comment(possible_solution + quality_summary)                           # bot tworzy nowy komentarz w issue (LLM + sekcja Ocena jakości)
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings, message=possible_solution) # zapis do Firestore 
        return True                                                                             # jeśli się wszystko wykona sukces 

    except Exception as e:                                                                      # prosty error handling
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue {e}")
        log_issue(issue_id, issue_number, owner, repo_name, "error", timings, str(e))           # zapis do Firestore 
        return False


def handle_issue_comment(payload, git_integration, owner, repo_name):
    """
    Funkcja ogarniająca odpowiedzi użytkowników do bota.
    Obsługuje podstawowe odpowiedzi jak yes/no/stop/resume
    yes- tworzy nowy branch ze zmianami 
    no - nie robi tego 
    stop - wyłącza działanie bota dla danego issue ( zrobione dla użytkowików QuL improvement, jeśli chciliby podyskutować)
    resume - włącza działanie bota

    Parametry:
        payload - respone od Github API
        git_integration - obiekt integracji z Githubem
        owner - właściciel repozytorium
        repo_name - nazwa repozytorium 

    Zwraca: 
        nic 
    """
    start_function = time.perf_counter()
    timings = {}
    if payload.get("action") != "created":                        # jeśli akcja nie jest created, zwraca False i kończy działanie 
        return False
    
    if "issue" not in payload or "comment" not in payload:        # jeśli nie ma issue w payload albo komentarza, zwraca False i kończy działanie
        return False

    issue_data = payload["issue"]                                 # pobiera z payloada indormację o issue
    issue_number = payload["issue"]["number"]                     # pobiera z payload numer issue
    issue_id = payload["issue"]["id"]                             # analogicznie id 
    comment = payload["comment"]                                  # komentarz 
    comment_body = comment["body"].strip().lower()                # zawartość komentarza usuwa znaki białe, zmiejsza litery do małysz 
    issue_author = issue_data["user"]["login"]                    # pobiera autora issue 
    comment_author = comment["user"]["login"]                     # pobiera autora komentarza issue, tylko on może zakcepotwać propozycje refactoringu issue

    if comment_body == "generate":                 
        return False

    if comment_body not in ("yes", "no", "stop", "resume"):                 # komentarz musi przyjmować wartości yes lub no lub stop w celu zatzrymania generowania brancha. Nie jest to mądre ale później to zmienie na admina czy coś  
        return False

    print("======HANDLE ISSUE COMMENT=======")                    # logowanie w Google Cloud console 

    if issue_author != comment_author:                            # jeśli autorem issue nie jest autor komentarza to nie możę on zaakceptować sugestii refaktoringu, zwraca False i kończy działanie 
        print(f"[INFO] Comment by {comment_author}, but issue opened by {issue_author} — skipping")
        return False

    if is_issue_ignored(issue_id) and comment_body != "resume":
        print(f"[INFO] Issue {issue_number} is ignored skipping")
        return False

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)        # zwraca git_connection, ownera i repo_name
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_issue_comment(issue_id=issue_id, issue_number=issue_number, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed") # logowanie w Firestore
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")                                        # pobiera bardzo duży response z danymi o repozytorium                                   
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        issue = repo.get_issue(number = issue_number)                                                 # szuka issue z repo a danym numerze, który został pobarny wcześniej               
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")

        if comment_body == "stop":                                                                    # jeśli komentarz to stop, ustawia flagę ignorowania obsługi issue przez bota 
            set_issue_ignored(issue_id, ignored=True)                                                 # zmienia fagę w Firestore na ignored = True co stopuje działanie bota
            issue.create_comment(                                                                     # tworzy komentarz potwierdzający zaprzestanie śledzenia przez bota
                "Tracking stopped. I will no longer respond to this issue.\n"
                "Comment 'resume' to re-enable tracking."
            )
            log_issue_comment(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="ignored", timings=timings)    # loguje w Firestore 
            return True

        if comment_body == "resume":                                                                  # jeśli komentarz to resume, odnawia możliwość obsługi przez bota
            set_issue_ignored(issue_id, ignored=False)                                                # zmienia flagę w Firestore na ignored = False, umożliwia działanie bota
            issue.create_comment(                                                                     # tworzy komentarz potweirdzający, że śledzenie przez bota jest aktywne 
                "Tracking resumed. I will respond to this issue again."
            )
            log_issue_comment(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="resumed", timings=timings)    # loguje w Firestore
            return True

        if comment_body == "no":                                                                      # jeśli komentarz to no, nie tworzy nowego brancha ze zmianami
            issue.create_comment(                                                                     # tworzy komentarz 
                "I understand. Issue remains open. Edit, be more specific."
            )
            return True
            
        start = time.perf_counter()
        bot_comment = find_last_bot_comment(issue)                                                    # szuka ostatniego komentarza bota z całym kontekstem problemu
        timings["get_last_bot_comment_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get last bot comment: {timings['get_last_bot_comment_ms']} seconds")

        if not bot_comment:                                                                           # jeśli go nie ma to wtorzy comment, że nie może znaleźć porpozycji refactoringu 
            issue.create_comment(
                    "Can't find refactoring proposition. Try to open issue one more time."
                )
            return False

        start = time.perf_counter()
        code_changes = extract_code_changes(bot_comment.body)                                         # pobiera zmiany w kodzie z komentarza bota, dlatego dla isssue handlera jest specjalny prompt zwracający taki format 
        timings["extract_code_changes_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get last bot comment: {timings['extract_code_changes_ms']} seconds")

        if not code_changes:                                                                          # jeśli nie ma zmian to tworzy comment, że nie ma zmian - masło maślane hehe
            issue.create_comment(
                "Proposition don't have any main code changes, whose I can apply automaticly"
            )
            return False

        start = time.perf_counter()
        issue_title = issue_data["title"].strip().lower()                                             # tytuł issue decyduje o typie brancha (testy vs refaktoring)
        if issue_title == "test":
            branch_name = f"tests/issue-{issue_number}"                                                # propozycja testów -> branch tests/issue-N
        else:
            branch_name = f"fix/issue-{issue_number}"                                                  # propozycja refaktoringu -> branch fix/issue-N
        success = create_branch_with_changes(repo, branch_name, code_changes, issue_number)           # tworzy nowy branch w repo ze zmianami, całkiem fajna sprawa nie powiem i jest to dość szybkie
        timings["create_branch_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Create new changed branch: {timings['create_branch_ms']} seconds")

        start = time.perf_counter()
        if success:                                                                                   # jeśli branch się stworzył to dodaje komentarz z url, który pozwala na szybkie przejście do brancha, z tego jestem dumny
            repo_url = repo.html_url
            issue.create_comment(
                f"I created new branch with proposed changes: "
                f"[{branch_name}]({repo_url}/tree/{branch_name})\n\n"
                f"You can see changes and open a new Pull Request when you'll be ready"
            )
        else:
            issue.create_comment(
                "Problem while creating new branch. Check logs"
            )
        timings["branch_creation_response_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Branch creation response: {timings['branch_creation_response_ms']} seconds")
            
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")
        log_issue_comment(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings)   # logowanie do Firestore
        return success

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue comment {e}")
        log_issue_comment(issue_id, issue_number, owner, repo_name, "error", timings, str(e))   # logowanie do Firestore
        return False


def find_last_bot_comment(issue):
    """
    Funkcja iterująca po komentarzach szukająca komentarzy bota. 

    Parametry: 
        issue - issue, w którym bot ma szukać swojej porzedniej odpowiedzi

    Zwraca:
        bot_comment - ostatnio napisany komentarz bota 
    """
    bot_comment = None                         # ostatni comment
    for comment in issue.get_comments():       # iteruje po wszytskich komentarzach w issue
        if comment.user.type == "Bot":         # sprawdza czy user jest typu "Bot"
            bot_comment = comment              # jeśli jest nadpisuje starszy komentarz nowym aktualnym 
    return bot_comment                         


def handle_issue_comment_raport(payload, git_integration, owner, repo_name):
    start_function = time.perf_counter()       # zaczyna liczyć czas wykonywania się funkcji
    timings = {}                               # słownik, który trzyma wszystkie ważne czasy wywołań 
    if payload.get("action") != "opened":      # jeśli akcja issue jest inna niż otwarta zwraca False i kończy działanie
        return False

    if "issue" not in payload:                 # jeśli issue nie ma w payload, zwraca Falase i kończy działanie 
        return False

    print("======HANDLE RAPORT======")         # logowanie w Google Cloud console dla widoczności 

    issue_id = payload["issue"]["id"]          # pobiera id issue z payload
    issue_number = payload["issue"]["number"]  # pobiera numer issue z payload 

    start = time.perf_counter()                # zaczyna liczyć dla get_github_connection
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name) # zwraca git_connection, ownera i repo_name
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)                   # zapisuje czas w timings w dalszym kodzie nie bede tego komentować 
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")           # logging w Google Cloud console dla widoczności 
    if git_connection is None:
        log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)                                             # szuka issue z repo a danym numerze, który został pobarny wcześniej 
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")

        start = time.perf_counter()
        raport_issues, raport_pulls, raport_push = generate_raport()

        start = time.perf_counter()
        pdf_bytes = generate_raport_pdf(raport_issues, raport_pulls, raport_push)
        timings["pdf_raport_generation_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Raport generation ms: {timings['pdf_raport_generation_ms']} seconds")

        pdf_url = None
        try:
            releases = repo.get_releases()
            release = releases[0]
            date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            asset_name = f"raport_{date_str}.pdf"

            for asset in release.get_assets():
                if asset.name == asset_name:
                    asset.delete_asset()

            release.upload_asset_from_memory(
                pdf_bytes,
                len(pdf_bytes),
                asset_name,
                content_type="application/pdf",
                label=f"Raport {date_str}"
            )

            for asset in release.get_assets():
                if asset.name == asset_name:
                    pdf_url = asset.browser_download_url
                    break
        except Exception as e:
            print(f"[ERROR] PDF upload failed: {e}")

        start = time.perf_counter()
        if pdf_url:
            comment_body = f"[Pobierz raport PDF]({pdf_url})"
            issue.create_comment(comment_body)                                                        # bot tworzy nowy komentarz w issue
        timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")

        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings) # zapis do Firestore 
        return True

    except Exception as e:                                                                      # prosty error handling
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue {e}")
        log_raport(issue_id, issue_number, owner, repo_name, "error", timings, str(e))           # zapis do Firestore 
        return False 


def handle_issue_comment_tests(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    start_function = time.perf_counter()
    timings = {}

    if payload.get("action") != "opened":
        return False

    if "issue" not in payload:
        return False

    print("======HANDLE TESTS======")

    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]
    issue_title = payload["issue"]["title"].strip().lower()
    issue_body = (payload["issue"].get("body") or "").strip().lower()

    if issue_title != "test" or issue_body != "generate":
        return False

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")

        start = time.perf_counter()
        has_tests = False
        try:
            repo.get_contents("tests")                                                  # sprawdza czy folder tests/ już istnieje (informacja dla promptu LLM)
            has_tests = True
        except Exception:
            has_tests = False
        timings["check_tests_folder_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Folder tests/ {'znaleziony' if has_tests else 'nie znaleziony'}: {timings['check_tests_folder_ms']} seconds")

        start = time.perf_counter()
        generated_tests = run_test_generation_analysis(repo, has_tests, model_type, temperature)   # LLM generuje testy jednostkowe + integracyjne (pytest)
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM test generation: {timings['llm_analysis_ms']} seconds")

        if not generated_tests:                                                         # jeśli model nic nie zwrócił to kończy działanie z komentarzem
            issue.create_comment("Could not generate tests. Try to open the issue again.")
            log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="empty_llm_response")
            return False

        start = time.perf_counter()
        test_changes = extract_code_changes(generated_tests)                            # wyciąga pliki testowe z odpowiedzi LLM (ten sam regex co dla refaktoringu)
        evaluation = evaluate_code_changes(test_changes)                               # ocena jakości wygenerowanych testów (AST + pylint)
        timings["quality_evaluation_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Quality evaluation: {timings['quality_evaluation_ms']} seconds (avg score {evaluation['aggregate']['average_score']}/10)")
        quality_summary = format_quality_summary(evaluation)                            # markdown z oceną do dopięcia pod komentarz
        log_quality_evaluation(issue_id, issue_number, owner, repo_name, model_type, evaluation)   # zapis do Firestore z model_type (porównanie modeli LLM)

        if not test_changes:                                                            # jeśli odpowiedź nie zawiera parsowalnych plików testowych — tylko komentarz, bez brancha
            issue.create_comment(generated_tests + quality_summary)
            log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="success", timings=timings, message=generated_tests)
            return True

        start = time.perf_counter()
        branch_name = f"tests/issue-{issue_number}"                                     # branch z propozycją testów (analogicznie do fix/issue-N w refaktoringu)
        success = create_branch_with_changes(repo, branch_name, test_changes, issue_number)   # zakłada branch i commituje pliki testowe
        timings["create_branch_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Create tests branch: {timings['create_branch_ms']} seconds")

        start = time.perf_counter()
        if success:                                                                     # po założeniu brancha publikuje propozycję testów + link do brancha + ocenę jakości
            repo_url = repo.html_url
            branch_info = (
                f"\n\n---\nI created a branch with the proposed tests: "
                f"[{branch_name}]({repo_url}/tree/{branch_name})\n\n"
                f"Review the tests and open a Pull Request when you're ready."
            )
            issue.create_comment(generated_tests + quality_summary + branch_info)
        else:                                                                           # jeśli branch się nie utworzył, publikuje same testy z ostrzeżeniem
            issue.create_comment(
                generated_tests + quality_summary +
                "\n\n---\nProblem while creating the tests branch. Check logs."
            )
        timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")

        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_raport(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="success" if success else "error", timings=timings, message=generated_tests)
        return success

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue {e}")
        log_raport(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False


def handle_issue_requirements(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    """
    Funkcja obsługująca weryfikację wymagań z README po napisaniu issue z title="requirements" i body="verify".
    Szuka README, porównuje wymagania z kodem, tworzy komentarz z wynikiem analizy.
 
    Parametry:
        payload - response od Github API
        git_integration - obiekt
        owner - właściciel repozytorium
        repo_name - nazwa repozytorium
 
    Zwraca:
        True - przy sukcesie
        False - przy porażce
    """
    start_function = time.perf_counter()
    timings = {}
 
    if payload.get("action") != "opened":                                               # jeśli akcja issue jest inna niż otwarta zwraca False i kończy działanie
        return False
 
    if "issue" not in payload:                                                          # jeśli issue nie ma w payload, zwraca False i kończy działanie
        return False
 
    issue_title = payload["issue"]["title"].strip().lower()
    issue_body = (payload["issue"].get("body") or "").strip().lower()
 
    if issue_title != "requirements" or issue_body != "verify":                         # obsługuje tylko issue z dokładnym tytułem i treścią
        return False
 
    print("======HANDLE REQUIREMENTS======")
 
    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]
 
    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")
 
    if git_connection is None:
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False
 
    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")
 
        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")
 
        start = time.perf_counter()
        analysis = run_requirements_analysis(repo, model_type=model_type, temperature=temperature)        # uruchamia analizę wymagań z README vs kod repozytorium
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM requirements analysis: {timings['llm_analysis_ms']} seconds")
 
        if analysis:
            start = time.perf_counter()
            issue.create_comment(analysis)                                                                # bot tworzy komentarz z wynikiem weryfikacji wymagań
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
 
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")
 
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="success", timings=timings, message=analysis)
        return True
 
    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling requirements: {e}")
        log_issue(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False


def handle_issue_code_review(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini", temperature=0):
    start_function = time.perf_counter()
    timings = {}

    if payload.get("action") != "opened":
        return False

    if "issue" not in payload:
        return False

    issue_title = payload["issue"]["title"].strip().lower()
    issue_body = (payload["issue"].get("body") or "").strip().lower()

    if issue_title != "code review" or issue_body != "generate":
        return False

    print("======HANDLE ISSUE CODE REVIEW======")

    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")

        start = time.perf_counter()
        review = run_push_code_review_analysis(question="Review the current state of the repository code.",repo=repo,payload={},model_type=model_type,temperature=temperature)
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM code review analysis: {timings['llm_analysis_ms']} seconds")

        if review:
            start = time.perf_counter()
            issue.create_comment(review)
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")

        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="success", timings=timings, message=review)
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue code review: {e}")
        log_issue(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False