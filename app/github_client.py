import os
from github import Github, GithubIntegration

app_id = os.environ.get('APP_ID')                                       # APP_ID indentyfikatr Github app 
app_key = os.environ.get('GITHUB_APP_KEY')                              # GITHUB_APP_KEY prywatny klucz aplikacji Github 
_git_integration = None                                                 # globalna zmienna przechoująca instancję integracji z github app 

def get_github_integration():
    """
    Tworzy lub zwraca istniejącą instancję z GithubIntegration

    Prosty mechanizm cache
    Obiekt jest tworzony raz, a kolejne wywołania zwracają już istniejącą instancję
    """
    global _git_integration
    if _git_integration is None:                                        # jeśli nie ma instacji to ją tworzy a następnie zwraca
        _git_integration = GithubIntegration(app_id, app_key)
    return _git_integration


def get_github_connection(git_integration, owner, repo_name):
    """
    Tworzy połączenie repozytorium przy użyciu GithubApp

    Parametry:
        git_integration - obiekt GithubIntegration 
        owner - właściciel repozytorium
        repo_name - nazwa repozytorium
    
    Zwraca:
        git_connection, owner, repo_name
    """
    installation = git_integration.get_repo_installation(owner, repo_name) # Pobiera aplikacje dla konkretnego repozytorium
    acces_token = git_integration.get_access_token(installation.id).token  # Generuje tymczasowy access token 
    git_connection = Github(login_or_token= acces_token)                   # Tworzy obiekt połącznia z Github API
    return git_connection, owner, repo_name                                # Zwraca co potrzebne


def get_repo_python_files(repo, max_files: int = 3) -> dict:
    """
    Pobiera pliki .py z repozytorium.

    Parametry:
        repo – obiekt repozytorium 
        max_files – maksymalna liczba plików do pobrania

    Zwraca:
        słownik w formacie:
        {
            "ścieżka/do/pliku.py": "zawartość pliku"
        }
    """
    python_files = {}
    contents = repo.get_contents("")                                                                # pobiera zawarość głownego katalogu repozytorium 
    while contents:                                                                                 # BFS po katalogach 
        if len(python_files) >= max_files:                                                          # zatrzymanie gdy osiągnięto limit plików ( musi być szybkie więc jest górny limit)
            break
        file_content = contents.pop(0)                                                              # pobiera pierwszy element z listy 
        if file_content.type == "dir":                                                              # jeśli element jest katalogiem 
            contents.extend(repo.get_contents(file_content.path))                                   # dodaje jego zawartość do kolejki 
        elif file_content.path.endswith(".py") and not file_content.path.endswith("__init__.py"):   # jeśli plik ma rozszerzenie .py i nie jest __init__.py
            python_files[file_content.path] = file_content.decoded_content.decode("utf-8")          # zapisuje zawartoście pliku w słowniku
    return python_files