import re 

def extract_code_changes(llm_comment: str) -> list[dict]:
    """
    Funkcja wyciąga zmiany w kodzie z komentarza wygenerowanego przez dany LLM

    Oczekiwany format komentarza to:
    'ścieżka/do/pliku.rozszerzenie'
    '''jezyk
    kod
    '''

    Zwraca listę słowników w formacie
        [
            {"path": "ścieżka/do/pliku.rozszerzenie", "content": "kod"}
        ]
    """
    changes = []                                                # lista słowników, która przchowuje znalezione zmiany
                                                                # pattern wyszukuje nazwe plikow w backtickach i blok kodu w potrójnych backtickach.
    pattern = re.compile(
        r"`([^`\n]+\.\w+)`\s*\n```(?:\w+)?\n(.*?)```",   
        re.DOTALL                                               # forcuje, żeby symbol . reprezentował jakikolwiek znak, nawet znak newline \n można dopasować wieloliniowy blok kodu
    ) 
    for match in pattern.finditer(llm_comment):                 # iteruje po wszytskich dopasowaniach w tekście komentarza 
        file_path = match.group(1).strip()                      # grupa 1 czyli ścieżka do pliku  
        content = match.group(2)                                # grupa 2 czyli kod
        changes.append({"path": file_path, "content": content}) # zapisuje wynik jako słownik i zwraca
    return changes