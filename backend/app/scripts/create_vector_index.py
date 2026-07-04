"""
One-time setup script: creates the Atlas Vector Search index on the `chunks`
collection's `embedding` field, plus a filter on `chat_id` so retrieval can
be scoped per chat efficiently.

Run once after your Atlas M0 cluster + MONGODB_URI is set up:
    python -m app.scripts.create_vector_index

Requires pymongo>=4.7 (search_index management API) against an Atlas cluster
(Vector Search indexes are not supported on local mongod / on-prem).
"""
import asyncio
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel
import sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from app.config import settings  # noqa: E402
from app.vector_store import VECTOR_INDEX_NAME  # noqa: E402


def main():
    client = MongoClient(settings.mongodb_uri)
    db = client[settings.mongodb_db_name]
    coll = db["chunks"]

    index_def = {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": settings.embedding_dim,
                "similarity": "cosine",
            },
            {
                "type": "filter",
                "path": "chat_id",
            },
        ]
    }

    model = SearchIndexModel(definition=index_def, name=VECTOR_INDEX_NAME, type="vectorSearch")

    try:
        coll.create_search_index(model=model)
        print(f"✅ Vector search index '{VECTOR_INDEX_NAME}' creation requested. "
              "It may take a minute to build — check the Atlas UI (Search tab).")
    except Exception as e:
        print(f"⚠️ Could not create index automatically ({e}). "
              "Create it manually in Atlas UI > Database > Search > Create Search Index, "
              f"JSON editor, using this definition on the `chunks` collection:\n{index_def}")


if __name__ == "__main__":
    main()
