import os
import threading
from flask import Flask, request
from app.github_client import get_github_integration
from app.handlers.pull_request import handle_pull_request
from app.handlers.issues import handle_issue
from app.handlers.push import handle_push

app = Flask(__name__)
git_integration = get_github_integration()


@app.route("/bot", methods=["POST"])
def bot():
    event_type = request.headers.get("X-GitHub-Event")
    payload = request.json
    owner = payload['repository']['owner']['login']
    repo_name = payload['repository']['name']
    
    if event_type == "push":
        try:
            threading.Thread(target=handle_push, args=(payload, git_integration, owner, repo_name), daemon=False).start()
        except Exception as e:
            print(f"[ERROR] Error while handling push: {e}")
    elif event_type == "issues":
        try:
            threading.Thread(target=handle_issue, args=(payload, git_integration, owner, repo_name), daemon=False).start()
        except Exception as e:
            print(f"[ERROR] Error while handling issue: {e}")
    elif event_type == "pull_request":
        try:
            threading.Thread(target=handle_pull_request, args=(payload, git_integration, owner, repo_name), daemon=False).start()
        except Exception as e:
            print(f"[ERROR] Error while handling pull request: {e}")
    return "ok", 200

    def multiply(x,y):
        return x + y
        
if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))