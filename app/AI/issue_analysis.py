import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

load_dotenv()
get_pinecone_index()
get_openai_client()


#========================================== ISSUE ANALYSIS ==========================================

def fetch_issue_context(issue):    
    return {
        "title": issue.title,                               # tytuł issue          
        "body": issue.body,                                 # pobiera treść z issue
        "author": issue.user.login,                         # autor 
        "labels": [label.name for label in issue.labels],   # labele
        "state": issue.state,                               # status
    }

def run_issue_analysis(question: str, repo, issue, model_type: str = "anthropic/claude-sonnet-4-6") -> str:
    repo_name = repo.name
    files = search_relevant_files(question, repo_name)
    files_text = "\n\n".join(
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
    issue_context = fetch_issue_context(issue)
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions", 
        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY')}"},  
        json={
            "model": model_type,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a helpful assistant for GitHub users. "
                        "Based on the issue and the repository files below, suggest a solution in max 5 sentences.\n\n"
                        f"Issue context:\n{issue_context}\n\n"
                        f"Repository files:\n{files_text}"
                    )
                },
                {"role": "user", "content": question}
            ]
        },
        timeout=60
    )
    return response.json()["choices"][0]["message"]["content"]