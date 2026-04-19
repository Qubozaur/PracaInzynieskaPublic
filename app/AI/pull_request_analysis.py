import os
import requests
from dotenv import load_dotenv
from app.AI.issue_analysis import SYSTEM_PROMPT
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

load_dotenv()
get_pinecone_index()
get_openai_client()


#========================================== PULL REQUEST ANALYSIS ==========================================
SYSTEM_PROMPT = """
You are a helpful assistant for GitHub users.
Based on the pull request and the repository files below, create a 10 sentence code review.

## Rules
1. Be specific and constructive — reference exact file names, function names, or line-level patterns when praising or criticizing code.
2. Be concise but thorough — cover correctness, readability, performance, security, and test coverage where applicable.
3. Use a professional and respectful tone.
4. Highlight both strengths and areas for improvement.
5. At the end, clearly state whether the pull request is READY TO MERGE or NEEDS CHANGES, with a one-sentence justification.
6. Lastly add some funny joke about computer science to make users day better.
## Context
Pull request: {pull_request_context}
Repository files: {files_text}
"""


def fetch_pull_request_context(pull_request): 
    """
    Funkcja zwracająca cały kontekst pull requesta.

    Parametry:
        pull_reuest - pull_request

    Zwraca:
        słownik{
            title, body, author, labels, state
        }
    """  
    return {
        "title": pull_request.title,
        "body": pull_request.body,
        "author": pull_request.user.login,
        "labels": [label.name for label in pull_request.labels],
        "state": pull_request.state,
    }


def run_pull_request_analysis(question: str, repo, pull_request, model_type = "gpt-4o-mini", temperature = 0) -> str:
    repo_name = repo.name                                                               # nazwa repozytorium (potrzebna do wyszukiwania w indeksie wektorowym)
    files = search_relevant_files(question, repo_name)                                  # wyszukiwanie plików najbardziej powiązanych z pytaniem, wykorzystuje wyszukiwanie semantyczne (embedding + Pinecone)
    files_text = "\n\n".join(                                                           # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."

    pull_request_context = fetch_pull_request_context(pull_request)                     # pobranie kontekstu 

    system_prompt = SYSTEM_PROMPT.format(                                               # budowa promptu systemowego dla modelu
        pull_request_context=pull_request_context,                                                    # SYSTEM_PROMPT to template zawierający placeholdery:
        files_text=files_text,                                                          # {issue_context} oraz {files_text}
    )   
    response = requests.post(                                                           # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions", 
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},    # autoryzacja API
        json={                                                                          # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question}                                  # zapytanie użytkownika 
            ]
        },
        timeout=60
    )
    response.raise_for_status()                                                         # jeśli API zwróci błąd HTTP to wyrzuci wyjątejk
    response_json = response.json()                                                     # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]                            # zwrócenie treści odpowiedzi modelu