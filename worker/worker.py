import json
import hashlib
from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient
from azure.storage.blob import BlobClient
from openai import AzureOpenAI
from azure.identity import get_bearer_token_provider
from pypdf import PdfReader
import io
import time

SB_NAMESPACE = "sb-docurag-3000.servicebus.windows.net"
QUEUE = "ingestion-jobs"
AI_ENDPOINT = "https://docufoundry.cognitiveservices.azure.com/"
EMBEDDING = "text-embedding-3-small"

cred = DefaultAzureCredential()
ai = AzureOpenAI(
    azure_endpoint=AI_ENDPOINT,
    azure_ad_token_provider=get_bearer_token_provider(
        cred, "https://cognitiveservices.azure.com/.default"
    ),
    api_version="2024-10-21",
)


container = (
    CosmosClient("https://cosmos-docurag-3000.documents.azure.com:443/", credential=cred)
    .get_database_client("docurag")
    .get_container_client("chunks")
)


def extract_text(blob_url: str) -> str:
    data = BlobClient.from_blob_url(blob_url, credential=cred).download_blob().readall()
    if blob_url.lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return data.decode("utf-8", errors="ignore")

def chunk_text(text: str, size: int = 800, overlap: int = 100):
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start:start + size])
        start += size - overlap
    return [c for c in chunks if c.strip()]

def process(job: dict):
    url = job["blob_url"]
    chunks = chunk_text(extract_text(url))
    print(f"{url}: {len(chunks)} chunk")
    if not chunks:
        return
    res = ai.embeddings.create(model=EMBEDDING, input=chunks)
    doc_id = hashlib.sha1(url.encode()).hexdigest()[:16]
    for i, (chunk, item) in enumerate(zip(chunks, res.data)):
        container.upsert_item({
            "id": f"{doc_id}-{i}",
            "document": url,
            "chunk_index": i,
            "content": chunk,
            "embedding": item.embedding,
        })
    print(f"Salvati {len(chunks)} chunk")

while True:
    with ServiceBusClient(SB_NAMESPACE, cred) as client:
        with client.get_queue_receiver(QUEUE, max_wait_time=30) as receiver:
            for msg in receiver:
                try:
                    process(json.loads(str(msg)))
                    receiver.complete_message(msg)
                except Exception as e:
                    print("Errore:", e, flush=True)
                    receiver.abandon_message(msg)
    time.sleep(1)