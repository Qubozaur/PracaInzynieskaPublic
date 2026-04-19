import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

load_dotenv()
get_pinecone_index()
get_openai_client()

#========================================== PUSH ANALYSIS ==========================================
SYSTEM_PROMPT =SYSTEM_PROMPT = """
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

At the and ask a question if user want to implement that changes yes/no response
Say that user can stop or resume bot using stop/resume response

## Context
Push: {push_context}
Repository files: {files_text}
"""


def fetch_push_context(payload):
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

    changed_files = []
    commit_messages = []
    for commit in commits:
        commit_messages.append(commit.get("message", ""))
        for file_path in commit.get("added", []) + commit.get("modified", []):
            if file_path not in changed_files:
                changed_files.append(file_path)

    return {
        "commits_count": len(commits),
        "author": payload.get("pusher", {}).get("name", "unknown"),
        "branch": payload.get("ref", "").replace("refs/heads/", ""),
        "changed_files": changed_files,
        "commit_messages": commit_messages,
    }


def run_push_code_review_analysis(question: str, repo, payload, model_type="gpt-4o-mini", temperature=0) -> str:
    repo_name = repo.name                                                               # nazwa repozytorium (potrzebna do wyszukiwania w indeksie wektorowym)
    files = search_relevant_files(question, repo_name)                                  # wyszukiwanie plików najbardziej powiązanych z pytaniem, wykorzystuje wyszukiwanie semantyczne (embedding + Pinecone)
    files_text = "\n\n".join(                                                           # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
    push_context = fetch_push_context(payload)                                          # pobranie kontekstu push eventu
    system_prompt = SYSTEM_PROMPT.format(                                               # budowa promptu systemowego dla modelu
        push_context=push_context,                                                      # SYSTEM_PROMPT to template zawierający placeholdery:
        files_text=files_text,                                                          # {push_context} oraz {files_text}
    )
    response = requests.post(                                                           # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},   # autoryzacja API
        json={                                                                          # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question}                                  # zapytanie użytkownika
            ]
        },
        timeout=300
    )
    response.raise_for_status()                                                         # jeśli API zwróci błąd HTTP to wyrzuci wyjątek
    response_json = response.json()                                                     # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]                            # zwrócenie treści odpowiedzi modelu