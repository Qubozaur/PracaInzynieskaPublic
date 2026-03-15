import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

get_pinecone_index()
get_openai_client()

def fetch_issue_context(issue):    
    return {
        "title": issue.title,
        "body": issue.body,
        "author": issue.user.login,
        "labels": [label.name for label in issue.labels],
        "state": issue.state,
    }

SYSTEM_PROMPT = """
You are a helpful assistant for GitHub users.
Based on the issue and the repository files below, suggest a solution.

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
## Context
Issue: {issue_context}

Repository files:
{files_text}
"""


def run_issue_analysis(question, repo, issue, model_type="gpt-4o-mini") -> str:
    repo_name = repo.name
    files = search_relevant_files(question, repo_name)
    files_text = "\n\n".join(
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
    
    issue_context = fetch_issue_context(issue)
    
    system_prompt = SYSTEM_PROMPT.format(
        issue_context=issue_context,
        files_text=files_text,
    )

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions", 
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},  
        json={
            "model": model_type,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question}
            ]
        },
        timeout=60
    )

    response.raise_for_status()
    response_json = response.json()
    return response_json["choices"][0]["message"]["content"]