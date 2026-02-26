import os
import requests
from flask import Flask, request
from github import Github, GithubIntegration
from google.cloud import secretmanager
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

def get_secret(secret_id):
    client = secretmanager.SecretManagerServiceClient()
    project_id = os.environ.get('GOOGLE_CLOUD_PROJECT', 'githubbot-488610')
    name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")

app_id = os.environ.get('APP_ID')
try:
    app_key = get_secret('github-app-key')
    print("Secret loaded successfully")
except Exception as e:
    print(f"Error loading secret: {e}")
    app_key = None

git_integration = GithubIntegration(
    app_id,
    app_key,
)

@app.route("/", methods=['POST'])
def bot():
    payload = request.json
    if not all(k in payload.keys() for k in ['action', 'pull_request']) and \
            payload['action'] == 'opened':
        return "ok"
    owner = payload['repository']['owner']['login']
    repo_name = payload['repository']['name']
    git_connection = Github(
        login_or_token=git_integration.get_access_token(
            git_integration.get_repo_installation(owner, repo_name).id
        ).token
    )
    repo = git_connection.get_repo(f"{owner}/{repo_name}")
    issue = repo.get_issue(number=payload['pull_request']['number'])
    response = requests.get(url='https://meme-api.com/gimme')
    if response.status_code != 200:
        return 'ok'
    meme_url = response.json()['preview'][-1]
    issue.create_comment(f"![Alt Text]({meme_url})")
    return "ok"

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get('PORT', 5000)))
    # siemanko
    # no witam
    # kolejny test