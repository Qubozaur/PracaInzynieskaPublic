import os
import requests
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

get_pinecone_index()
get_openai_client()

#========================================== TEST GENERATION ANALYSIS ==========================================
SYSTEM_PROMPT = """
You are a senior Python test engineer working on a GitHub repository.
Based on the repository files below, generate automated tests.

## Rules
1. Write a short explanation (max 5 sentences) describing what you decided to test and why.
2. Generate BOTH:
   - **unit tests** — isolated tests of single functions/classes (mock external dependencies),
   - **integration tests** — tests of how modules cooperate together.
3. Use the **pytest** convention (plain `def test_*` functions, `assert`, fixtures when useful). Do not use `unittest.TestCase`.
4. Place every test file inside the `tests/` directory and name files `tests/test_<module>.py`.
5. Output EACH generated test file using EXACTLY this format:

`tests/test_example.py`
```python
# full test file content here
```

- Always output the FULL file content, not just fragments.
- Repeat the block for each test file.
- Only test code that actually exists in the repository files provided — do not invent functions.
6. Do NOT ask any yes/no question — the generated test files will be committed automatically
   to a dedicated branch, so just present the tests.

## Context
Repository already has a tests/ folder: {has_tests}
Repository files:
{files_text}
"""


def run_test_generation_analysis(repo, has_tests: bool, model_type="gpt-4o-mini", temperature=0) -> str:
    """
    Funkcja generująca testy jednostkowe i integracyjne dla repozytorium.
    Wykorzystuje wyszukiwanie semantyczne (Pinecone) do pobrania najważniejszych
    plików kodu i prosi LLM o testy w konwencji pytest.

    Parametry:
        repo - obiekt repozytorium (PyGithub)
        has_tests - czy w repo istnieje już folder tests/ (informacja dla modelu)
        model_type - typ modelu LLM wykorzystywany do generacji testów
        temperature - zakres kreatywności odpowiedzi modelu (domyślnie 0)

    Zwraca:
        treść odpowiedzi modelu (markdown z blokami kodu testów)
    """
    repo_name = repo.name                                                               # nazwa repozytorium potrzebna do filtrowania w indeksie wektorowym
    query = "core application modules, functions and classes worth covering with unit and integration tests"
    files = search_relevant_files(query, repo_name, top_k=5)                            # pobranie plików najbardziej powiązanych z testowaniem (semantic search)
    files_text = "\n\n".join(                                                           # konwersja znalezionych plików do formatu tekstowego do promptu
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."

    system_prompt = SYSTEM_PROMPT.format(                                               # budowa promptu systemowego dla modelu
        has_tests="yes" if has_tests else "no",
        files_text=files_text,
    )

    response = requests.post(                                                           # wysłanie zapytania do API OpenRouter (pośrednik dla modeli LLM)
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},    # autoryzacja API
        json={                                                                          # dane zapytania
            "model": model_type,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},                           # prompt systemowy zawierający kontekst repozytorium
                {"role": "user", "content": "Generate unit and integration tests for this repository."}
            ]
        },
        timeout=60
    )

    response.raise_for_status()                                                         # jeśli API zwróci błąd HTTP to wyrzuci wyjątek
    response_json = response.json()                                                     # parsowanie odpowiedzi JSON
    return response_json["choices"][0]["message"]["content"]                            # zwrócenie treści odpowiedzi modelu
