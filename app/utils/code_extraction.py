import re 

def extract_code_changes(llm_comment: str) -> list[dict]:
    changes = []
    pattern = re.compile(
        r"`([^`\n]+\.\w+)`\s*\n```(?:\w+)?\n(.*?)```",
        re.DOTALL
    )
    for match in pattern.finditer(llm_comment):
        file_path = match.group(1).strip()
        content = match.group(2)
        changes.append({"path": file_path, "content": content})
    return changes