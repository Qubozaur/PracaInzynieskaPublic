import os
import requests
from string import Template

from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

#========================================== PUSH ANALYSIS ==========================================

SYSTEM_PROMPT = Template("""
You are a helpful assistant for GitHub users.
Based on the push and the repository files below, suggest a solution.

## Rules
1. Write a short explanation (max 5 sentences) describing what the problem is and how you plan to fix it.
2. If the fix requires code changes, output EACH changed file using EXACTLY this format:

`path/to/file.py`
```python
# full corrected file content here
```

- The path must match the original file path from the repository.
- Always output the FULL file content, not just the changed lines.
- If multiple files need changes, repeat the block for each file.
- If no code change is needed, skip the code blocks entirely.

Do not add push context to response
At the end ask a question if user want to implement that changes yes/no response
Say that user can stop or resume bot using stop/resume response

## Context
Push: $push_context
Repository files: $files_text
""")


def _get_openrouter_api_key() -> str:
    """
    Zwraca klucz API do OpenRouter.
    Rzuca EnvironmentError jeśli klucz nie istnieje.
    """
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise EnvironmentError("Brak wymaganej zmiennej środowiskowej: 'OPENROUTER_API_KEY'")
    return key


def fetch_push_context(payload: dict) -> dict:
    """
    Funkcja zwracająca cały kontekst push eventu.

    Parametry:
        payload - słownik z danymi push eventu (z webhooka GitHub)

    Zwraca:
        słownik{
            commits_count, author, branch, changed_files, commit_messages
        }
    """
    if not payload:
        return {
            "commits_count": 0,
            "author": "manual trigger via issue",
            "branch": "unknown",
            "changed_files": [],
            "commit_messages": [],
        }

    commits = payload.get("commits", [])

    changed_files = set()                                                       # set zamiast listy — O(1) zamiast O(n) przy sprawdzaniu duplikatów
    commit_messages = []
    for commit in commits:
        commit_messages.append(commit.get("message", ""))
        for file_path in commit.get("added", []) + commit.get("modified", []):
            changed_files.add(file_path)

    return {
        "commits_count": len(commits),
        "author": payload.get("pusher", {}).get("name", "unknown"),
        "branch": payload.get("ref", "").replace("refs/heads/", ""),
        "changed_files": list(changed_files),
        "commit_messages": commit_messages,
    }


def run_push_code_review_analysis(question: str, repo, payload: dict, model_type: str = "gpt-4o-mini", temperature: int = 0) -> str:
    """
    Uruchamia analizę kodu po push evencie.

    Parametry:
        question - pytanie / polecenie dla modelu
        repo - obiekt repozytorium GitHub
        payload - dane webhooka push
        model_type - model LLM
        temperature - kreatywność modelu (0-1)

    Zwraca:
        treść odpowiedzi modelu jako string
    """
    get_pinecone_index()                                                        # lazy initialization — klienty tworzone przy pierwszym użyciu, nie przy imporcie
    get_openai_client()

    repo_name = repo.name                                                       # nazwa repozytorium (potrzebna do wyszukiwania w indeksie wektorowym)
    files = search_relevant_files(question, repo_name)                          # wyszukiwanie plików najbardziej powiązanych z pytaniem, wykorzystuje wyszukiwanie semantyczne (embedding + Pinecone)
    files_text = "\n\n".join(                                                   # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."

    push_context = fetch_push_context(payload)                                  # pobranie kontekstu push eventu

    system_prompt = SYSTEM_PROMPT.substitute(                                   # budowa promptu — string.
        push_context=push_context,
        files_text=files_text,
    )

    response = requests.post(                                                   # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {_get_openrouter_api_key()}"},       # autoryzacja API — błąd przy braku klucza zamiast KeyError
        json={                                                                  # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},                  # prompt systemowy zawierający kontekst repozytorium
                {"role": "user", "content": question}                          # zapytanie użytkownika
            ]
        },
        timeout=300
    )
    response.raise_for_status()                                                 # jeśli API zwróci błąd HTTP to wyrzuci wyjątek
    response_json = response.json()                                             # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]                    # zwrócenie treści odpowiedzi modelu