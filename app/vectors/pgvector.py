from app.vector_store import VectorStore


class PgVectorStore(VectorStore):
    name = "pgvector"
