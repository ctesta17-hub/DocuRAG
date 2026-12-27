import os
from azure.cosmos import CosmosClient, PartitionKey

client = CosmosClient(
    "https://cosmos-docurag-3000.documents.azure.com:443/",
    credential=os.environ["COSMOS_KEY"],
)
db = client.create_database_if_not_exists("docurag")

vector_policy = {"vectorEmbeddings": [{
    "path": "/embedding", "dataType": "float32",
    "distanceFunction": "cosine", "dimensions": 1536,
}]}
indexing_policy = {
    "indexingMode": "consistent",
    "includedPaths": [{"path": "/*"}],
    "excludedPaths": [{"path": "/\"_etag\"/?"}, {"path": "/embedding/*"}],
    "vectorIndexes": [{"path": "/embedding", "type": "quantizedFlat"}],
}
db.create_container_if_not_exists(
    id="chunks",
    partition_key=PartitionKey(path="/document"),
    indexing_policy=indexing_policy,
    vector_embedding_policy=vector_policy,
    offer_throughput=400,
)
print("Container pronto")