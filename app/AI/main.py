from dotenv import load_dotenv
from langchain.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from app.github_client import get_repo_python_files, filter_relevant_files
from app.handlers.issue_context import get_issue_context as fetch_issue_context

load_dotenv()

def run_issue_analysis(question: str, repo) -> str:

    @tool
    def get_issue_context_tool(dummy: str = "") -> dict:
        """Fetches the context of the most recent open GitHub issue. 
        Returns title, body, author, labels and state of the issue."""
        issues = repo.get_issues(state="open")
        issue = issues[0]
        return fetch_issue_context(issue)

    files = get_repo_python_files(repo)
    files = filter_relevant_files(files, question)
    files_text = "\n\n".join(
        [f"### {path}\n```python\n{content}\n```" for path, content in files.items()]
    ) if files else "Brak plików."

    tools = [get_issue_context_tool]
    tools_map = {"get_issue_context_tool": get_issue_context_tool}
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    llm_with_tools = llm.bind_tools(tools)
    messages = [
        SystemMessage(content=(
            "You are a helpful assistant for GitHub users. "
            "Use the provided tools to fetch issue context. "
            "Based on the issue and the repository files below, suggest a solution in max 5 sentences.\n\n"
            f"Repository files:\n{files_text}"
        )),
        HumanMessage(content=question),
    ]
    while True:
        response = llm_with_tools.invoke(messages)
        messages.append(response)
        if not response.tool_calls:
            break
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            result = tools_map[tool_name].invoke(tool_args)
            messages.append(ToolMessage(
                content=str(result),
                tool_call_id=tool_call["id"]
            ))
    return response.content