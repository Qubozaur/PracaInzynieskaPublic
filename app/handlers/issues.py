import threading
import time
from tokenize import Comment
from app.AI.issue_analysis import run_issue_analysis
from app.github_client import get_github_connection
from app.firestore.main import log_issue, log_issue_comment
from app.utils.code_extraction import extract_code_changes
from app.utils.create_changed_branch import create_branch_with_changes


def handle_issue(payload, git_integration, owner, repo_name, model_type="gpt-4o-mini"):
    start_function = time.perf_counter()
    timings = {}
    if payload.get("action") != "opened":
        return False
    
    if "issue" not in payload:
        return False
    
    print("======HANDLE ISSUE======")

    issue_id = payload["issue"]["id"]
    issue_number = payload["issue"]["number"]
    problem = payload["issue"]["body"]

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False
        
    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")
        
        start = time.perf_counter()
        issue = repo.get_issue(number=issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")
        
        start = time.perf_counter()
        possible_solution = run_issue_analysis(problem, repo, issue, model_type)
        timings["llm_analysis_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] LLM issue analysis: {timings['llm_analysis_ms']} seconds")
        if possible_solution:
            start = time.perf_counter()
            issue.create_comment(possible_solution)
            timings["create_comment_ms"] = round((time.perf_counter() - start), 2)
            print(f"[INFO] Issue create comment: {timings['create_comment_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")

        log_issue(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings, message=possible_solution)
        return True

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue {e}")
        log_issue(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False


def handle_issue_comment(payload, git_integration, owner, repo_name):
    start_function = time.perf_counter()
    timings = {}
    if payload.get("action") != "created":
        return False
    
    if "issue" not in payload or "comment" not in payload:
        return False

    print("======HANDLE ISSUE COMMENT=======")

    issue_data = payload["issue"]
    issue_number = payload["issue"]["number"]
    issue_id = payload["issue"]["id"]
    comment = payload["comment"]
    comment_body = comment["body"].strip().lower()
    issue_author = issue_data["user"]["login"]
    comment_author = comment["user"]["login"]

    if comment_body not in ("yes", "no"):
        return False

    if issue_author != comment_author:
        print(f"[INFO] Comment by {comment_author}, but issue opened by {issue_author} — skipping")
        return False

    start = time.perf_counter()
    git_connection, owner, repo_name = get_github_connection(git_integration, owner, repo_name)
    timings["github_connection_ms"] = round((time.perf_counter() - start), 2)
    print(f"[INFO] Get github connection: {timings['github_connection_ms']} seconds")

    if git_connection is None:
        log_issue_comment(issue_id=issue_id, issue_number=issue_number, repo_name=repo_name, status="error", timings=timings, error="github_connection_failed")
        return False

    try:
        start = time.perf_counter()
        repo = git_connection.get_repo(f"{owner}/{repo_name}")
        timings["get_repo_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get repo: {timings['get_repo_ms']} seconds")

        start = time.perf_counter()
        issue = repo.get_issue(number = issue_number)
        timings["get_issue_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get issue number: {timings['get_issue_ms']} seconds")

        if comment_body == "no":
            issue.create_comment(
                "I understand. Issue remains open. Edit, be more specific. Try to open issue one more time."
            )
            return True
        
        start = time.perf_counter()
        bot_comment = find_last_bot_comment(repo, issue)
        timings["get_last_bot_comment_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get last bot comment: {timings['get_last_bot_comment_ms']} seconds")

        if not bot_comment:
            issue.create_comment(
                "Can't find refactoring proposition. Try to open issue one more time."
            )
            return False

        start = time.perf_counter()
        code_changes = extract_code_changes(bot_comment.body)
        timings["extract_code_changes_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Get last bot comment: {timings['extract_code_changes_ms']} seconds")

        if not code_changes:
            issue.create_comment(
                "Proposition don't have any main code changes, whose I can apply automaticly"
            )
            return False

        start = time.perf_counter()
        branch_name = f"fix/issue-{issue_number}"
        success = create_branch_with_changes(repo, branch_name, code_changes, issue_number)
        timings["create_branch_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Create new changed branch: {timings['create_branch_ms']} seconds")

        start = time.perf_counter()
        if success:
            repo_url = repo.html_url
            issue.create_comment(
                f"I created new branch with proposed changes: "
                f"[{branch_name}]({repo_url}/tree/{branch_name})\n\n"
                f"You can see changes and open a new Pull Request when you'll be ready"
            )
        else:
            issue.create_comment(
                "Problem while creating new branch. Check logs"
            )
        timings["branch_creation_response_ms"] = round((time.perf_counter() - start), 2)
        print(f"[INFO] Branch creation response: {timings['branch_creation_response_ms']} seconds")
        
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[INFO] Function runtime: {timings['total_ms']} seconds")
        log_issue_comment(issue_id=issue_id, issue_number=issue_number, owner=owner, repo_name=repo_name, status="succes", timings=timings)
        return success

    except Exception as e:
        timings["total_ms"] = round((time.perf_counter() - start_function), 2)
        print(f"[ERROR] Error while handling issue comment {e}")
        log_issue_comment(issue_id, issue_number, owner, repo_name, "error", timings, str(e))
        return False



def find_last_bot_comment(repo, issue):
    bot_comment = None
    for comment in issue.get_comments():
        if comment.user.type == "Bot":
            bot_comment = comment
    return bot_comment