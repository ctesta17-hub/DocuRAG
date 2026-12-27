import hashlib
import os
import re
from pathlib import Path

from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.storage.blob import BlobServiceClient
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from openai import AzureOpenAI
from pydantic import BaseModel

AI_ENDPOINT = os.getenv("AI_ENDPOINT", "https://docufoundry.cognitiveservices.azure.com/")
COSMOS_URL = os.getenv("COSMOS_URL", "https://cosmos-docurag-3000.documents.azure.com:443/")
STORAGE_URL = os.getenv("STORAGE_URL", "https://stdocuragdev3000.blob.core.windows.net")
EMBEDDING = "text-embedding-3-small"
CHAT = "gpt-4.1-mini"
MAX_UPLOAD = 20 * 1024 * 1024
ALLOWED = (".txt", ".pdf")

cred = DefaultAzureCredential()
ai = AzureOpenAI(
    azure_endpoint=AI_ENDPOINT,
    azure_ad_token_provider=get_bearer_token_provider(cred, "https://cognitiveservices.azure.com/.default"),
    api_version="2024-10-21",
)
container = (
    CosmosClient(COSMOS_URL, credential=cred)
    .get_database_client("docurag")
    .get_container_client("chunks")
)
cache = (
    CosmosClient(COSMOS_URL, credential=cred)
    .get_database_client("docurag")
    .get_container_client("cache")
)
CACHE_THRESHOLD = float(os.getenv("CACHE_THRESHOLD", "0.90"))
blobs = BlobServiceClient(STORAGE_URL, credential=cred).get_container_client("documenti")

app = FastAPI(title="DocuRAG API")
STATIC = Path(__file__).parent / "static"


class Question(BaseModel):
    question: str
    top_k: int = 4


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/documents")
def documents():
    rows = container.query_items(
        query="SELECT DISTINCT VALUE c.document FROM c",
        enable_cross_partition_query=True,
    )
    return {"documents": sorted(d.split("/")[-1] for d in rows)}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", file.filename or "documento")
    if not name.lower().endswith(ALLOWED):
        raise HTTPException(400, "Formato non supportato: carica un file .txt o .pdf.")
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File troppo grande: il limite è 20 MB.")
    blobs.upload_blob(name, data, overwrite=True)
    return {"filename": name, "status": "in elaborazione"}


@app.post("/ask")
def ask(body: Question):
    q = ai.embeddings.create(model=EMBEDDING, input=body.question).data[0].embedding

    # Cache semantica: se esiste una domanda molto simile, riusa la risposta
    try:
        hit = list(cache.query_items(
            query="SELECT TOP 1 c.question, c.answer, c.sources, "
                  "VectorDistance(c.embedding, @q) AS score "
                  "FROM c ORDER BY VectorDistance(c.embedding, @q)",
            parameters=[{"name": "@q", "value": q}],
            enable_cross_partition_query=True,
        ))
        if hit and hit[0]["score"] >= CACHE_THRESHOLD:
            return {"answer": hit[0]["answer"], "sources": hit[0]["sources"],
                    "cached": True, "cache_score": round(hit[0]["score"], 3)}
    except Exception:
        pass  # se la cache non risponde, si procede senza

    rows = list(container.query_items(
        query="SELECT TOP @k c.document, c.chunk_index, c.content, "
              "VectorDistance(c.embedding, @q) AS score "
              "FROM c ORDER BY VectorDistance(c.embedding, @q)",
        parameters=[{"name": "@k", "value": body.top_k}, {"name": "@q", "value": q}],
        enable_cross_partition_query=True,
    ))
    if not rows:
        return {"answer": "Non ci sono ancora documenti indicizzati. Carica un file per iniziare.", "sources": []}

    context = "\n\n".join(
        f"[{i+1}] ({r['document'].split('/')[-1]}) {r['content']}" for i, r in enumerate(rows)
    )
    res = ai.chat.completions.create(
        model=CHAT,
        temperature=0.1,
        messages=[
            {"role": "system", "content":
                "Rispondi in italiano usando SOLO il contesto fornito. "
                "Cita le fonti con [1], [2]... dopo ogni affermazione. "
                "Se il contesto non contiene la risposta, di' che non lo sai."},
            {"role": "user", "content": f"Contesto:\n{context}\n\nDomanda: {body.question}"},
        ],
    )
    answer = res.choices[0].message.content
    sources = [
        {
            "ref": i + 1,
            "document": r["document"].split("/")[-1],
            "chunk": r["chunk_index"],
            "score": round(r["score"], 3),
            "snippet": r["content"][:300],
        }
        for i, r in enumerate(rows)
    ]
    try:
        cache.upsert_item({
            "id": hashlib.sha1(body.question.strip().lower().encode()).hexdigest()[:20],
            "question": body.question,
            "answer": answer,
            "sources": sources,
            "embedding": q,
        })
    except Exception:
        pass
    return {"answer": answer, "sources": sources, "cached": False}