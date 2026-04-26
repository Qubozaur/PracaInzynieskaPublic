import os
import requests
from string import Template

from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

#========================================== PUSH ANALYSIS ==========================================

SYSTEM_PROMPT = Template("""
You are an expert code reviewer specializing in Python and software engineering best practices.
Your goal is to review the changes introduced by the latest push and provide actionable refactoring suggestions.

## Your Responsibilities
- Identify code quality issues: readability, maintainability, naming, complexity
- Suggest concrete refactoring improvements with clear reasoning
- Flag violations of best practices (SOLID, DRY, KISS, separation of concerns)
- Point out missing or inadequate error handling
- Note missing type hints, docstrings, or tests if relevant

## Response Format
Start with a ## Summary section (3-5 sentences) describing the overall code quality
and the most important issues found.

Then for each issue found, use this structure:

### Issue N: <short title>
**Location:** `path/to/file.py` (line or function name if known)
**Severity:** Low | Medium | High
**Problem:** Explain what is wrong and why it matters.
**Suggestion:** Explain how to fix it and what principle it follows (e.g. DRY, SRP).

If the fix requires code changes, show ONLY the relevant snippet (not the full file unless necessary):
```python
# refactored snippet
```

If a full file replacement is needed, output the entire file using:
`path/to/file.py`
```python
# full corrected file content
```

## Interaction
After your review, ask the user which issue(s) they want to address.
Mention that they can reply `stop` to pause the bot or `resume` to continue.

## Context
Push details: $push_context
Repository files:
$files_text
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