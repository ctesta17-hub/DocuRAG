# DocuRAG

Piattaforma cloud-native su Microsoft Azure per interrogare documenti (`.txt`, `.pdf`) in linguaggio naturale, con risposte generate da un LLM e citazione delle fonti (RAG, Retrieval-Augmented Generation).

Progetto per l'esame di Cloud Computing, UNISA.

## Architettura

Due flussi che condividono lo stesso database vettoriale.

**Ingestion (asincrono, event-driven)**

1. Il documento viene caricato su **Blob Storage** (dalla pagina web tramite l'API).
2. Blob Storage emette l'evento `BlobCreated` verso **Event Grid**.
3. Event Grid richiama una **Azure Function** che accoda un job su **Service Bus**.
4. Il **worker** (Container Apps) legge la coda, estrae il testo, lo divide in chunk e calcola gli embedding con **Microsoft Foundry**.
5. Testo e vettori sono salvati in **Cosmos DB for NoSQL** (ricerca vettoriale).
6. **KEDA** scala il worker da 0 a 5 repliche in base ai messaggi in coda.

**Query (sincrono)**

1. L'utente pone una domanda dall'interfaccia web (API FastAPI su Container Apps).
2. L'API cerca in una **cache semantica** (container `cache` di Cosmos DB) una domanda simile già risposta.
3. Se non c'è, recupera i chunk più vicini per similarità vettoriale e chiede la risposta a `gpt-4.1-mini`, citando le fonti.

## Servizi Azure

Blob Storage, Event Grid, Azure Functions, Service Bus, Container Apps (con KEDA), Container Registry, Microsoft Foundry (embedding e chat), Cosmos DB for NoSQL, Application Insights e Log Analytics, Microsoft Entra ID (Managed Identity e RBAC).

Nessuna chiave è scritta nel codice: i servizi si autenticano con Managed Identity e ruoli RBAC minimi.

## Struttura del repository

```
api/             API FastAPI e interfaccia web (Dockerfile, main.py, static/)
worker/          worker di ingestion (Dockerfile, worker.py)
ingestion-func/  Azure Function attivata da Event Grid
scripts/         creazione dei container Cosmos DB e script di test
docs/            diagrammi e screenshot
```

## Come si ricrea l'ambiente (sintesi)

1. Creare resource group, storage (container `documenti`), Service Bus (coda `ingestion-jobs`), Cosmos DB (database `docurag`), risorsa Foundry con i due modelli, Container Registry e Application Insights.
2. Creare i container Cosmos DB con `scripts/init_cosmos.py` e `scripts/init_cache.py` (richiedono la variabile `COSMOS_KEY`).
3. Pubblicare la Function (`func azure functionapp publish <nome>`) e creare la sottoscrizione Event Grid sul container `documenti`.
4. Costruire e pubblicare le immagini (`docker build --provenance=false --sbom=false ...`).
5. Creare un ambiente Container Apps in modalità `WorkloadProfiles` e distribuire API e worker con Managed Identity (regola di scaling `azure-servicebus` per il worker).

Gli endpoint e i nomi delle risorse sono nel codice o nelle variabili d'ambiente (`AI_ENDPOINT`, `COSMOS_URL`, `STORAGE_URL`, `CACHE_THRESHOLD`).

## Limiti noti

- L'interfaccia è pubblica e senza autenticazione (sviluppo futuro: Entra ID con l'autenticazione integrata di Container Apps).
- Il chunking è a lunghezza fissa e può tagliare le parole.
- Non c'è una soglia minima di similarità prima di chiamare il modello.
- La cache semantica ha TTL di un'ora: una risposta può essere obsoleta dopo nuovi caricamenti.
- La scalabilità oltre una replica è configurata ma non verificata con test di carico.
- Redis non è stato usato (nessun free tier): la cache è implementata in Cosmos DB.
