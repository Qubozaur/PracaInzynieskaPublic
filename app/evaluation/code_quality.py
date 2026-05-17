import ast
import os
import re
import subprocess
import sys
import tempfile

#========================================== CODE QUALITY EVALUATION ==========================================


def check_syntax(code: str, file_path: str = "<generated>") -> dict:
    """
    Sprawdza czy kod Pythona jest poprawny składniowo używając AST.

    Parametry:
        code - zawartość pliku do sprawdzenia
        file_path - ścieżka (tylko do raportowania błędu)

    Zwraca:
        słownik{
            "valid": bool,
            "error": str | None
        }
    """
    try:
        ast.parse(code, filename=file_path)                                        # próbuje sparsować kod do drzewa AST
        return {"valid": True, "error": None}
    except SyntaxError as e:                                                       # jeśli składnia jest niepoprawna
        return {"valid": False, "error": f"SyntaxError at line {e.lineno}: {e.msg}"}
    except Exception as e:                                                         # inne błędy parsowania (np. encoding)
        return {"valid": False, "error": f"ParseError: {e}"}


def run_pylint_check(code: str, file_path: str = "generated.py") -> dict:
    """
    Uruchamia pylint na kodzie zapisanym do pliku tymczasowego i parsuje wynik.
    Disablowane są C0114/C0115/C0116 (missing docstring) bo LLM często ich nie dodaje.

    Parametry:
        code - zawartość pliku do sprawdzenia
        file_path - ścieżka (do określenia rozszerzenia)

    Zwraca:
        słownik{
            "score": float,            # ocena 0.0-10.0 (10 = idealny)
            "issues_count": int,       # łączna liczba uwag pylint
            "severities": dict,        # rozkład po typach: C,R,W,E,F,I
            "error": str | None
        }
    """
    empty_result = {"score": 0.0, "issues_count": 0, "severities": {}, "error": None}
    ext = os.path.splitext(file_path)[1] or ".py"                                  # pylint sprawdza tylko Pythona
    if ext != ".py":
        return {**empty_result, "error": "not_python"}

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as tmp:
            tmp.write(code)                                                        # zapis do pliku tymczasowego (pylint nie czyta ze stdin domyślnie)
            tmp_path = tmp.name

        result = subprocess.run(                                                   # uruchomienie pylinta jako subprocess (timeout zabezpiecza przed zawieszeniem)
            [
                sys.executable, "-m", "pylint",                                    # wywołanie przez -m gwarantuje że użyjemy pylinta z tego samego venv
                "--score=y",                                                       # włącz wyświetlanie oceny
                "--reports=n",                                                     # wyłącz długi raport końcowy
                "--output-format=text",
                "--disable=C0114,C0115,C0116",                                     # missing module/class/function docstring
                tmp_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )

        score = 0.0
        severities = {"C": 0, "R": 0, "W": 0, "E": 0, "F": 0, "I": 0}              # convention, refactor, warning, error, fatal, info
        for line in result.stdout.splitlines():
            if "rated at" in line:                                                 # "Your code has been rated at 8.50/10"
                try:
                    score = float(line.split("rated at")[1].split("/")[0].strip())
                except (ValueError, IndexError):
                    pass
            match = re.search(r":\d+:\d+: ([CRWEFI])\d+", line)                    # match: "tmp.py:12:0: C0301: ..."
            if match:
                severities[match.group(1)] += 1

        return {
            "score": score,
            "issues_count": sum(severities.values()),
            "severities": severities,
            "error": None,
        }

    except subprocess.TimeoutExpired:
        return {**empty_result, "error": "pylint_timeout"}
    except FileNotFoundError:                                                      # pylint nie zainstalowany w środowisku
        return {**empty_result, "error": "pylint_not_installed"}
    except Exception as e:
        return {**empty_result, "error": str(e)}
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)                                                # sprzątanie pliku tymczasowego
            except OSError:
                pass


def evaluate_code_changes(code_changes: list) -> dict:
    """
    Ocenia jakość każdego pliku z propozycji LLM — najpierw składnia (AST), potem pylint.
    Jeśli składnia jest błędna, pylint jest pomijany (i tak by nie zadziałał).

    Parametry:
        code_changes - lista słowników [{"path": str, "content": str}, ...] (format z extract_code_changes)

    Zwraca:
        słownik{
            "files": list[dict],          # wynik per plik (path, syntax, pylint)
            "aggregate": dict             # zbiorcze metryki: files_count, syntax_valid_count, average_score, total_issues
        }
    """
    empty_aggregate = {"files_count": 0, "syntax_valid_count": 0, "average_score": 0.0, "total_issues": 0}
    if not code_changes:
        return {"files": [], "aggregate": empty_aggregate}

    per_file = []
    for change in code_changes:                                                    # iteruje po wszystkich plikach z propozycji LLM
        path = change.get("path", "unknown")
        content = change.get("content", "")
        syntax = check_syntax(content, path)
        if syntax["valid"]:                                                        # pylint tylko jeśli składnia OK
            pylint_result = run_pylint_check(content, path)
        else:
            pylint_result = {"score": 0.0, "issues_count": 0, "severities": {}, "error": "syntax_invalid"}
        per_file.append({"path": path, "syntax": syntax, "pylint": pylint_result})

    valid_count = sum(1 for f in per_file if f["syntax"]["valid"])
    scores = [f["pylint"]["score"] for f in per_file if f["syntax"]["valid"] and f["pylint"]["error"] is None]
    average_score = round(sum(scores) / len(scores), 2) if scores else 0.0
    total_issues = sum(f["pylint"]["issues_count"] for f in per_file)

    return {
        "files": per_file,
        "aggregate": {
            "files_count": len(per_file),
            "syntax_valid_count": valid_count,
            "average_score": average_score,
            "total_issues": total_issues,
        },
    }


def format_quality_summary(evaluation: dict) -> str:
    """
    Tworzy ładny markdown summary z wyniku ewaluacji do dopięcia pod komentarz bota.
    Jeśli nie ma plików do oceny, zwraca pusty string (nic nie dopisze).

    Parametry:
        evaluation - wynik z evaluate_code_changes

    Zwraca:
        sformatowany markdown (pusty string jeśli brak plików)
    """
    aggregate = evaluation.get("aggregate", {})
    if aggregate.get("files_count", 0) == 0:                                       # brak plików do oceny — nic nie dopisuje
        return ""

    lines = [
        "",
        "---",
        "### Ocena jakości wygenerowanego kodu",
        f"- Pliki ocenione: **{aggregate['files_count']}**",
        f"- Poprawne składniowo: **{aggregate['syntax_valid_count']}/{aggregate['files_count']}**",
        f"- Średni wynik pylint: **{aggregate['average_score']}/10**",
        f"- Łączna liczba uwag pylint: **{aggregate['total_issues']}**",
        "",
        "| Plik | Składnia | Pylint | Uwagi |",
        "|---|---|---|---|",
    ]
    for file_result in evaluation.get("files", []):
        syntax = file_result["syntax"]
        pylint_result = file_result["pylint"]
        syntax_cell = "OK" if syntax["valid"] else f"BŁĄD: {syntax['error']}"
        if pylint_result["error"] is None:
            pylint_cell = f"{pylint_result['score']}/10"
        else:
            pylint_cell = f"BŁĄD: {pylint_result['error']}"
        lines.append(f"| `{file_result['path']}` | {syntax_cell} | {pylint_cell} | {pylint_result['issues_count']} |")
    return "\n".join(lines)
