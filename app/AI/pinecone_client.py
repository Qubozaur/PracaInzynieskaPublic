from pinecone import Pinecone, ServerlessSpec
from openai import OpenAI
import os

PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY")
INDEX_NAME = "github-bot"

def get_pinecone_index():
    pc = Pinecone(api_key=PINECONE_API_KEY)
    if INDEX_NAME not in [i.name for i in pc.list_indexes()]:
        pc.create_index(
            name=INDEX_NAME,
            dimension=1536,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1")
        )
    return pc.Index(INDEX_NAME)

def get_embedding(text: str) -> list:
    client = OpenAI()
    response = client.embeddings.create(
        input=text[:8000],
        model="text-embedding-3-small"
    )
    return response.data[0].embedding

def index_repo_files(files: dict, repo_name: str):
    index = get_pinecone_index()
    vectors = []
    for path, content in files.items():
        embedding = get_embedding(content[:8000])
        vectors.append({
            "id": f"{repo_name}:{path}",
            "values": embedding,
            "metadata": {"path": path, "content": content[:8000], "repo": repo_name}
        })
    if vectors:
        index.upsert(vectors=vectors)

def search_relevant_files(query: str, repo_name: str, top_k: int = 3) -> dict:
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