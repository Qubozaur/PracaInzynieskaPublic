import os
import threading
from flask import Flask, request
from app.github_client import get_github_integration
from app.handlers.pull_request import handle_pull_request
from app.handlers.issues import handle_issue
from app.handlers.push import handle_push

app = Flask(__name__)
git_integration = get_github_integration()


ACTIVE_MODEL = os.environ.get("MODEL_TYPE", "anthropic/claude-sonnet-4-6")

@app.route("/bot", methods=["POST"])
def bot():
    event_type = request.headers.get("X-GitHub-Event")
    payload = request.json
    owner = payload['repository']['owner']['login']
    repo_name = payload['repository']['name']
    
    if event_type == "push":
        threading.Thread(target=handle_push, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL), daemon=False).start()
    elif event_type == "issues":
        threading.Thread(target=handle_issue, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL), daemon=False).start()
    elif event_type == "pull_request":
        threading.Thread(target=handle_pull_request, args=(payload, git_integration, owner, repo_name, ACTIVE_MODEL), daemon=False).start()
    
    return "ok", 200

    


    def multiply(x,y):
        return x + y




 


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))