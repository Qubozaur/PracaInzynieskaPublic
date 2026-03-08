import os
import requests
from dotenv import load_dotenv
from app.AI.pinecone_client import search_relevant_files, get_pinecone_index, get_openai_client

load_dotenv()
get_pinecone_index()
get_openai_client()


#========================================== PULL REQUEST ANALYSIS ==========================================

def fetch_pull_request_context(pull_request):    
    return {
        "title": pull_request.title,
        "body": pull_request.body,
        "author": pull_request.user.login,
        "labels": [label.name for label in pull_request.labels],
        "state": pull_request.state,
    }

def run_pull_request_analysis(question: str, repo, pull_request, model_type: str = "gpt-4o-mini") -> str:
    
    repo_name = repo.name
    files = search_relevant_files(question, repo_name)
    files_text = "\n\n".join(
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."

    pull_request_context = fetch_pull_request_context(pull_request)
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
                        "Based on the pull request and the repository files below, write code review and suggest possible imporvements in max 10 sentences."
                        "At the end write if it is ready to merge or not.\n\n"
                        f"Pull request context:\n{pull_request_context}\n\n"
                        f"Repository files:\n{files_text}"
                    )
                },
                {"role": "user", "content": question}
            ]
        },
        timeout=60
    )
    return response.json()["choices"][0]["message"]["content"]