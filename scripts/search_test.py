from azure.cosmos import CosmosClient
from openai import AzureOpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

cred = DefaultAzureCredential()
ai = AzureOpenAI(
    azure_endpoint="https://docufoundry.cognitiveservices.azure.com/",
    azure_ad_token_provider=get_bearer_token_provider(cred, "https://cognitiveservices.azure.com/.default"),
    api_version="2024-10-21",
)
container = (
    CosmosClient("https://cosmos-docurag-3000.documents.azure.com:443/", credential=cred)
    .get_database_client("docurag").get_container_client("chunks")
)

domanda = input("Domanda: ")
q = ai.embeddings.create(model="text-embedding-3-small", input=domanda).data[0].embedding
rows = container.query_items(
    query="SELECT TOP 3 c.document, c.chunk_index, c.content, "
          "VectorDistance(c.embedding, @q) AS score "
          "FROM c ORDER BY VectorDistance(c.embedding, @q)",
    parameters=[{"name": "@q", "value": q}],
    enable_cross_partition_query=True,
)
for r in rows:
    print(f"\n[{r['score']:.3f}] {r['document']} #{r['chunk_index']}\n{r['content'][:200]}")