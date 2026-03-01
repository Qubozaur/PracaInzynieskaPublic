from concurrent.futures import ThreadPoolExecutor
from pinecone import Pinecone, ServerlessSpec
from openai import OpenAI
import os
import requests

PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY")
INDEX_NAME = "github-bot"

_openai_client = None
_pinecone_index = None

def get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        key = os.environ.get('OPENAI_API_KEY')
        _openai_client = OpenAI(timeout=30.0, max_retries=1)
    return _openai_client

def get_pinecone_index():
    global _pinecone_index
    if _pinecone_index is None:
        pc = Pinecone(api_key=PINECONE_API_KEY)
        if INDEX_NAME not in [i.name for i in pc.list_indexes()]:
            pc.create_index(
                name=INDEX_NAME,
                dimension=1536,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )
        _pinecone_index = pc.Index(INDEX_NAME)
    return _pinecone_index

def get_embedding(text: str) -> list:
    response = requests.post(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY')}"},
        json={"input": text[:8000], "model": "text-embedding-3-small"},
        timeout=30
    )
    return response.json()["data"][0]["embedding"]

def get_embeddings_batch(texts: list) -> list:
    client = get_openai_client()
    response = client.embeddings.create(
        input=[t[:8000] for t in texts],
        model="text-embedding-3-small"
    )
    return [d.embedding for d in response.data]

def index_repo_files(files: dict, repo_name: str):
    if not files:
        return
    index = get_pinecone_index()
    paths = list(files.keys())
    contents = list(files.values())
    embeddings = get_embeddings_batch(contents)
    vectors = [
        {
            "id": f"{repo_name}:{path}",
            "values": embedding,
            "metadata": {"path": path, "content": content[:8000], "repo": repo_name}
        }
        for path, content, embedding in zip(paths, contents, embeddings)
    ]
    index.upsert(vectors=vectors)

def search_relevant_files(query: str, repo_name: str, top_k: int = 2) -> dict:
    index = get_pinecone_index()
    embedding = get_embedding(query)
    results = index.query(
        vector=embedding,
        top_k=top_k,
        filter={"repo": repo_name},
        include_metadata=True
    )
    return {
        match.metadata["path"]: match.metadata["content"]
        for match in results.matches
    }