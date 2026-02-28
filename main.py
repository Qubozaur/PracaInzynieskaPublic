import os
from flask import Flask, request
from app.github_client import get_github_integration
from app.handlers.pull_request import handle_pull_request
from app.handlers.issues import handle_issue

app = Flask(__name__)
git_integration = get_github_integration()


@app.route("/", methods=['POST'])
def bot():
    payload = request.json
    # handle_pull_request(payload, git_integration)
    handle_issue(payload, git_integration)
    return "ok"

    

    def multiply(x,y):
        return x + y




if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))