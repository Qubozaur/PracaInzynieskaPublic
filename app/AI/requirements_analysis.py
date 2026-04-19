import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client
 
load_dotenv()
get_pinecone_index()
get_openai_client()
 
#========================================== REQUIREMENTS ANALYSIS ==========================================
SYSTEM_PROMPT = """
You are a helpful assistant for GitHub users.
Based on the README requirements and the repository files below, verify whether the current code meets the described requirements.
## Rules
1. List each requirement found in the README as a separate point.
2. For each requirement, clearly state: MET, PARTIALLY MET, or NOT MET — with a one-sentence justification referencing specific file names or function names.
3. If a requirement is NOT MET or PARTIALLY MET, briefly describe what is missing or incorrect.
4. At the end, write a short summary (max 3 sentences) with an overall assessment.
5. Use a professional and constructive tone throughout.
6. Lastly add some funny joke about computer science to make users day better.
## Context
README content: {readme_content}
Repository files: {files_text}
"""
 
 
def fetch_readme_content(repo):
    """
    Funkcja pobierająca zawartość pliku README z repozytorium.
 
    Parametry:
        repo - obiekt repozytorium
 
    Zwraca:
        str - zawartość README
        None - jeśli plik nie istnieje
    """
    for readme_name in ["README.md", "readme.md", "README.rst", "README.txt", "README"]:
        try:
            content = repo.get_contents(readme_name).decoded_content.decode("utf-8")
            print(f"[INFO] Found README: {readme_name}")
            return content
        except Exception:
            continue
    print("[WARNING] README not found in repository.")
    return None
 
 
def run_requirements_analysis(repo, model_type="gpt-4o-mini", temperature=0) -> str:
    repo_name = repo.name                                                                # nazwa repozytorium (potrzebna do wyszukiwania w indeksie wektorowym)
 
    readme_content = fetch_readme_content(repo)                                         # pobranie zawartości README
    if not readme_content:
        return "Could not find a README file in this repository. Unable to verify requirements."
 
    files = search_relevant_files(readme_content, repo_name)                            # wyszukiwanie plików najbardziej powiązanych z treścią README, wykorzystuje wyszukiwanie semantyczne (embedding + Pinecone)
    files_text = "\n\n".join(                                                           # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
 
    system_prompt = SYSTEM_PROMPT.format(                                               # budowa promptu systemowego dla modelu
        readme_content=readme_content,                                                  # SYSTEM_PROMPT to template zawierający placeholdery:
        files_text=files_text,                                                          # {readme_content} oraz {files_text}
    )
    response = requests.post(                                                           # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},   # autoryzacja API
        json={                                                                          # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},                          # prompt systemowy zawierający kontekst repozytorium
                {"role": "user", "content": "Verify whether the current code meets the requirements described in the README."}
            ]
        },
        timeout=300
    )
    response.raise_for_status()                                                         # jeśli API zwróci błąd HTTP to wyrzuci wyjątek
    response_json = response.json()                                                     # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]