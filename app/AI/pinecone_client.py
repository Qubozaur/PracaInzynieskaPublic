from concurrent.futures import ThreadPoolExecutor
from pinecone import Pinecone, ServerlessSpec
from openai import OpenAI
import os
import requests

PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY")       # Klucz API do Pinecone pobierany ze zmiennej środowiskowej
INDEX_NAME = "github-bot"                                   # Nazwa indeksu w Pinecone, w którym będą przechowywane embeddingi plików repozytorium
_openai_client = None                                       # Globalne instancje klientów (lazy initialization)
_pinecone_index = None                                      # Globalne instancje klientów (lazy initialization)


def get_openai_client() -> OpenAI:
    """
    Zwraca klienta OpenAI.

    Obiekt tworzony jest tylko raz,
    żeby uniknąć wielokrotnego tworzenia klienta w trakcie działania aplikacji.
    Musi to działać szybko, coś za coś.
    """
    global _openai_client
    if _openai_client is None:
        key = os.environ.get('OPENAI_API_KEY')
        _openai_client = OpenAI(timeout=30.0, max_retries=1)    # Tworzenie klienta OpenAI, timeout 30 sekund i 1 ponowne zapytanie 
    return _openai_client


def get_pinecone_index():
    """
    Zwraca obiekt indeksu Pinecone.

    Jeśli indeks nie istnieje, zostanie automatycznie utworzony.
    """
    global _pinecone_index
    if _pinecone_index is None:
        pc = Pinecone(api_key=PINECONE_API_KEY)                          # Inicjalizacja klienta Pinecone
        if INDEX_NAME not in [i.name for i in pc.list_indexes()]:        # Sprawdzenie czy indeks już istnieje
            pc.create_index(                                             # Tworzenie indeksu wektorowego
                name=INDEX_NAME,
                dimension=1536,                                          # wymiar embeddingu (dla modelu text-embedding-3-small)
                metric="cosine",                                         # metryka podobieństwa wektorów, o takim się uczyłem to taki wezme nw czym się inne róźnią 
                spec=ServerlessSpec( cloud="aws", region="us-east-1" )   # konfiguracja środowiska serverless
            )
        _pinecone_index = pc.Index(INDEX_NAME)                           # Pobranie referencji do indeksu
    return _pinecone_index


def get_embedding(text: str) -> list:
    """
    Generuje embedding dla pojedynczego tekstu
    używając endpointu OpenAI Embeddings API.
    """
    response = requests.post(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY')}"},    # autoryzacja przez Bearer Token
        json={ "input": text[:8000],"model": "text-embedding-3-small"},             # ograniczenie długości tekstu (API ma limity tokenów) i model embeddingów
        timeout=30                                                                  # timeout 30 sekund
    )
    return response.json()["data"][0]["embedding"]                                  # zwrócenie wektora embeddingu


def get_embeddings_batch(texts: list) -> list:
    """
    Generuje embeddingi dla wielu tekstów jednocześnie
    (batch processing jest bardziej wydajne niż pojedyncze zapytania).
    """
    client = get_openai_client()
    response = client.embeddings.create(
        input=[t[:8000] for t in texts],                                            # przycięcie tekstów
        model="text-embedding-3-small"
    )
    return [d.embedding for d in response.data]                                     # zwrócenie listy embeddingów


def index_repo_files(files: dict, repo_name: str):
    """
    Indeksuje pliki repozytorium w Pinecone.

    Parametry:
        files – słownik {path: content}
        repo_name – nazwa repozytorium
    """
    if not files:
        return
    index = get_pinecone_index()
    paths = list(files.keys())                                                  # oddzielenie ścieżek
    contents = list(files.values())                                             # oddzielenie zawartości plików
    embeddings = get_embeddings_batch(contents)                                      # generowanie embeddingów dla zawartości plików
    vectors = [                                                                      # przygotowanie wektorów do zapisania w Pinecone
        {
            "id": f"{repo_name}:{path}",                                             # unikalny identyfikator wektora
            "values": embedding,                                                     # embedding pliku
            "metadata": {                                                            # metadata pomocnicze
                "path": path,
                "content": content[:8000],
                "repo": repo_name
            }
        }
        for path, content, embedding in zip(paths, contents, embeddings)
    ]
    index.upsert(vectors=vectors)                                                    # zapis wektorów do indeksu


def search_relevant_files(query: str, repo_name: str, top_k: int = 3) -> dict:
    """
    Wyszukuje najbardziej podobne pliki w repozytorium
    na podstawie zapytania tekstowego.

    Parametry:
        query – zapytanie użytkownika
        repo_name – repozytorium do przeszukania
        top_k – liczba najbardziej podobnych wyników
    """

    index = get_pinecone_index()
    embedding = get_embedding(query)                    
    results = index.query(              # zapytanie do Pinecone
        vector=embedding,
        top_k=top_k,
        filter={"repo": repo_name},     # filtrowanie tylko po konkretnym repozytorium
        include_metadata=True
    )
    return {                            # zwrócenie dopasowanych plików
        match.metadata["path"]: match.metadata["content"]
        for match in results.matches
    }