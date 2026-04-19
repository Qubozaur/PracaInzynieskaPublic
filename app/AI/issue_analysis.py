import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

get_pinecone_index()
get_openai_client()

#========================================== ISSUE ANALYSIS ==========================================
SYSTEM_PROMPT = os.environ['issue']


def fetch_issue_context(issue):
    """
    Funkcja zwracająca cały kontekst issue.

    Parametry:
        issue - issue

    Zwraca:
        słownik{
            title, body, author, labels, state
        }
    """
    return {
        "title": issue.title,
        "body": issue.body,
        "author": issue.user.login,
        "labels": [label.name for label in issue.labels],
        "state": issue.state,
    }


def run_issue_analysis(question, repo, issue, model_type="gpt-4o-mini", temperature = 0) -> str:
    repo_name = repo.name                                                               # nazwa repozytorium (potrzebna do wyszukiwania w indeksie wektorowym)
    files = search_relevant_files(question, repo_name)                                  # wyszukiwanie plików najbardziej powiązanych z pytaniem, wykorzystuje wyszukiwanie semantyczne (embedding + Pinecone)
    files_text = "\n\n".join(                                                           # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
    
    issue_context = fetch_issue_context(issue)                                          # pobranie kontekstu 
    
    system_prompt = SYSTEM_PROMPT.format(                                               # budowa promptu systemowego dla modelu
        issue_context=issue_context,                                                    # SYSTEM_PROMPT to template zawierający placeholdery:
        files_text=files_text,                                                          # {issue_context} oraz {files_text}
    )   

    response = requests.post(                                                           # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions", 
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},    # autoryzacja API
        json={                                                                          # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},                           # prompt systemowy zawierający kontekst repozytorium
                {"role": "user", "content": question}                                   # zapytanie użytkownika 
            ]
        },
        timeout=60
    )

    response.raise_for_status()                                                         # jeśli API zwróci błąd HTTP to wyrzuci wyjątejk
    response_json = response.json()                                                     # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]                            # zwrócenie treści odpowiedzi modelu