# Praca Inzynieska

Jakub Stolarczyk, 115640

# Temat:

Moduł GitHub oparty na modelach LLM do automatyzacji weryfikacji kodu i zarządzania jakością oprogramowania 

# Opis:

Zaprojektowanie, implementacja i ewaluacja kompleksowego bota GitHub wykorzystującego modele LLM do automatyzacji procesów zarządzania jakością kodu;
Porównanie skuteczności różnych modeli LLM w kontekście automatyzacji procesów deweloperskich
Walidacja praktyczna rozwiązania na projektach open source

Realizacja modułów: weryfikacji wymagań projektowych, generowania testów (jednostkowych, integracyjnych), code review oraz sugerowania refaktoringu

Opracowanie metodyki oceny jakości generowanego kodu i testów

# Funkcjonalności

Bot reaguje na webhooki GitHuba (`push`, `issues`, `issue_comment`, `pull_request`) i wykonuje analizę w osobnym wątku.
Część zachowań jest sterowana komendami podawanymi jako **tytuł + treść** nowego issue.

## Aktualny stan modułów


| Moduł                                             | Trigger                                             | Status     |
| ------------------------------------------------- | --------------------------------------------------- | ---------- |
| Code review po pushu                              | automatycznie po każdym `push`                      | **Działa** |
| Sugerowanie refaktoringu                          | otwarcie nowego issue z opisem problemu             | **Działa** |
| Weryfikacja wymagań projektowych                  | issue: title = `requirements`, body = `verify`      | **Działa** |
| Generacja raportów PDF (publikacja w release)     | issue: title = `raport`, body = `generate`          | **Działa** |
| Dashboard webowy z metrykami                      | `GET /` lub `/dashboard` (REST: `/api/dashboard/`*) | **Działa** |
| Ocena jakości wygenerowanego kodu (AST + pylint)  | automatycznie po każdej propozycji refaktoringu     | **Działa** |
| Generacja testów (jednostkowych + integracyjnych) | issue: title = `test`, body = `generate`            | **Działa** |


## Opis działających modułów

### Code review po pushu

Po każdym pushu bot:

1. Indeksuje zmienione pliki `.py` w wektorowej bazie Pinecone (embeddingi `text-embedding-3-small`).
2. Pobiera najbardziej powiązane fragmenty kodu (semantic search) i kontekst push eventu (commity, autor, branch, zmienione pliki).
3. Wywołuje LLM (OpenRouter, domyślnie `anthropic/claude-sonnet-4-6`) z promptem egzekwującym zasady **SOLID / DRY / KISS**, error handling, type hinty.
4. Tworzy nowe issue `Code review: push on <branch> branch` z opisem znalezionych problemów (Severity Low/Medium/High) i konkretnymi sugestiami refaktoringu.

### Sugerowanie refaktoringu

Nowe issue (bez etykiety `auto-generated` i nie będące komendą) uruchamia analizę LLM. Bot odpowiada propozycją zmian w formacie:

```
`path/do/pliku.py`
```python
# pełna zawartość poprawionego pliku
```

W komentarzu pod issue użytkownik (autor issue) może odpowiedzieć:

- `yes` → bot tworzy branch `fix/issue-N` z plikami ze zmian (parsowane regexem z odpowiedzi),
- `no` → issue pozostaje otwarte bez zmian,
- `stop` / `resume` → wyłącza / włącza śledzenie tego issue przez bota (flaga w Firestore).

### Weryfikacja wymagań projektowych

Issue z tytułem `requirements` i treścią `verify` powoduje:

1. Pobranie pliku README (`README.md`, `readme.md`, `.rst`, `.txt`, `README`).
2. Wyszukanie najbardziej powiązanych plików kodu w Pinecone.
3. Wywołanie LLM, który zwraca listę wymagań z oznaczeniem **MET / PARTIALLY MET / NOT MET** i krótkim uzasadnieniem odwołującym się do nazw plików/funkcji.
4. Publikację wyniku jako komentarza w tym samym issue.

### Generacja raportów PDF (w release)

Issue z tytułem `raport` i treścią `generate`:

1. Pobiera z Firestore wszystkie logi z dzisiejszego dnia (`issues`, `pull_requests`, `push`) wraz z czasami wykonania (`timings_ms`).
2. Generuje raport PDF (`reportlab`, A4) z podsumowaniem aktywności bota.
3. Uploaduje plik do **najnowszego release** repozytorium jako asset `raport_YYYY-MM-DD.pdf` (z nadpisaniem starego o tej samej nazwie).
4. Publikuje w komentarzu link `browser_download_url` do pobrania raportu.

### Dashboard

Mini-frontend React (`dashboard/`, build w `static/`) serwowany przez Flask pod `/` i `/dashboard`. Endpointy REST:

- `GET /api/dashboard/today` — agregaty z dzisiejszych logów (liczba pushów / issue / PR, statusy success/error, top autorzy, rozkład godzinowy).
- `GET /api/dashboard/repos` — lista repozytoriów obecnych w logach push.

### Ocena jakości wygenerowanego kodu

Każda propozycja refaktoringu zwrócona przez LLM jest automatycznie ewaluowana przed publikacją komentarza w issue:

1. **Składnia (AST)** — `ast.parse()` na każdym wygenerowanym pliku → flaga `valid` + opis błędu jeśli niepoprawny.
2. **Pylint** — kod zapisywany do pliku tymczasowego, pylint uruchamiany jako subprocess (timeout 30s), z disablowanymi `C0114/C0115/C0116` (missing docstring). Wynik: ocena 0.0-10.0, łączna liczba uwag, rozkład po typach (C/R/W/E/F/I).
3. **Agregacja** — średnia ocena, liczba poprawnych plików, łączna liczba uwag.
4. **Publikacja** — krótka tabelka **Ocena jakości wygenerowanego kodu** doklejana do komentarza bota, pełne wyniki zapisywane do kolekcji `quality_logs` w Firestore (z `model_type`, żeby porównywać wyniki różnych modeli LLM).

### Generacja testów (jednostkowych + integracyjnych)

Issue z tytułem `test` i treścią `generate`:

1. Sprawdza, czy w repozytorium istnieje folder `tests/` (informacja przekazywana do promptu LLM).
2. Pobiera najbardziej powiązane pliki kodu z Pinecone (semantic search) jako kontekst.
3. Wywołuje LLM, który generuje testy **jednostkowe** i **integracyjne** w konwencji `pytest` (pełna zawartość każdego pliku w `tests/test_*.py`).
4. Ocenia jakość wygenerowanych testów (AST + pylint) i zapisuje wynik do `quality_logs` z `model_type`.
5. **Automatycznie tworzy branch `tests/issue-N`** z wygenerowanymi plikami testowymi (analogicznie do flow refaktoringu).
6. Publikuje komentarz z propozycją testów, tabelką **Ocena jakości** oraz linkiem do utworzonego brancha.

## Stack techniczny

- **Backend**: Python 3.12, Flask, gunicorn (deploy na Google Cloud Run)
- **LLM**: OpenRouter API (domyślnie `anthropic/claude-sonnet-4-6`, fallback `gpt-4o-mini`)
- **Vector DB**: Pinecone (indeks `github-bot`, embeddingi OpenAI `text-embedding-3-small`)
- **Persystencja**: Google Cloud Firestore (logi per dzień)
- **GitHub**: PyGithub + GitHub App (webhook na `/bot`)
- **Frontend**: React (Create React App)
- **PDF**: reportlab

