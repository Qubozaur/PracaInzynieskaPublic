from dotenv import load_dotenv
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI
from app.github_client import get_repo_python_files
from app.handlers.issue_context import get_issue_context as fetch_issue_context
from app.AI.pinecone_client import search_relevant_files

load_dotenv()

def run_issue_analysis(question: str, repo, issue) -> str:
    repo_name = repo.name
    files = search_relevant_files(question, repo_name)
    files_text = "\n\n".join(
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."
    issue_context = fetch_issue_context(issue)
    
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    messages = [
        SystemMessage(content=(
            "You are a helpful assistant for GitHub users. "
            "Based on the issue and the repository files below, suggest a solution in max 5 sentences.\n\n"
            f"Issue context:\n{issue_context}\n\n"
            f"Repository files:\n{files_text}"
        )),
        HumanMessage(content=question),
    ]
    response = llm.invoke(messages)
    return response.content