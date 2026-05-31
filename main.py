import os
from dotenv import load_dotenv
load_dotenv()

import threading
from flask import Flask, request
from app.github_client import get_github_integration
from app.handlers.pull_request import handle_pull_request
from app.handlers.issues import handle_issue, handle_issue_comment, handle_issue_comment_raport, handle_issue_comment_tests, handle_issue_requirements, handle_issue_code_review
from app.handlers.push import handle_push_sequential
from app.handlers.dashboard import dashboard_bp

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.register_blueprint(dashboard_bp)
git_integration = get_github_integration()             # zwraca obiekt typu GithubIntegration
ACTIVE_MODEL = "anthropic/claude-sonnet-4-6"           # domyslny model do analizy

@app.route("/bot", methods=["POST"])                    # glowny endpoint webhooka GitHuba
def bot():
    event_type = request.headers.get("X-GitHub-Event") # typ eventu z nagłówka GitHub 
    payload = request.json                             # payload JSON z danego eventa
    owner = payload['repository']['owner']['login']    # login wlasciciela repozytorium
    repo_name = payload['repository']['name']          # nazwa repozytorium  
    
    if event_type == "push":
        threading.Thread(target=handle_push_sequential, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
    elif event_type == "issues":
        issue_title = payload["issue"]["title"].strip().lower()
        issue_body = (payload["issue"].get("body") or "").strip().lower()
        if issue_title == "test" and issue_body == "generate":
            threading.Thread(target=handle_issue_comment_tests, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
        elif issue_title == "raport" and issue_body == "generate":
            threading.Thread(target=handle_issue_comment_raport, args=(payload, git_integration, owner, repo_name), daemon=False).start()
        elif issue_title == "requirements" and issue_body == "verify":
            threading.Thread(target=handle_issue_requirements, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
        elif issue_title == "code review" and issue_body == "generate":
            threading.Thread(target=handle_issue_code_review, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
        else:
            threading.Thread(target=handle_issue, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
    elif event_type == "pull_request":
        threading.Thread(target=handle_pull_request, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL, 0), daemon=False).start()
    elif event_type == "issue_comment":
        comment_body = payload.get("comment", {}).get("body", "").strip().lower()
        if comment_body == "generate":
            threading.Thread(target=handle_issue_comment_raport, args=(payload, git_integration, owner, repo_name), daemon=False).start()
        else:
            threading.Thread(target=handle_issue_comment, args=(payload, git_integration, owner, repo_name), daemon=False).start()
    return "ok", 200

@app.route("/")
@app.route("/dashboard")
def serve_dashboard():
    return app.send_static_file("index.html")

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))