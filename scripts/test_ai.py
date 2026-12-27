from openai import AzureOpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

ENDPOINT = "https://docufoundry.cognitiveservices.azure.com/"
CHAT = "gpt-4.1-mini"
EMBEDDING = "text-embedding-3-small"

token_provider = get_bearer_token_provider(
    DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
)

client = AzureOpenAI(
    azure_endpoint=ENDPOINT,
    azure_ad_token_provider=token_provider,
    api_version="2024-10-21",
)

r = client.chat.completions.create(
    model=CHAT,
    messages=[{"role": "user", "content": "Rispondi solo: funziona"}],
)
print("CHAT:", r.choices[0].message.content)

e = client.embeddings.create(model=EMBEDDING, input="prova")
print("EMBEDDING: dimensione vettore =", len(e.data[0].embedding))