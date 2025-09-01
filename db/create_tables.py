import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# ====== ENV ======
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")

DATABASE_URL = (
    f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

# ====== MODELS ======
from models import Base

def main():
    engine = create_engine(DATABASE_URL, future=True)

    # 1) Enable pgvector (requires pgvector image)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()

    # 2) Create tables from SQLAlchemy models (skips if already exist)
    Base.metadata.create_all(engine)

    # 3) Create indexes for performance (idempotent)
    with engine.connect() as conn:
        # faster lookup
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_clauses_part_number ON clauses(part_number)"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_variants_clause_id ON clause_variants(clause_id)"
        ))
        # vector index: IVFFlat (L2 distance; can change to vector_cosine_ops for cosine)
        conn.execute(text("""
            DO $$
            BEGIN
              -- only create index if embedding column exists
              IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'clause_chunks' AND column_name = 'embedding'
              ) THEN
                EXECUTE 'CREATE INDEX IF NOT EXISTS idx_chunks_embedding_ivfflat
                         ON clause_chunks USING ivfflat (embedding vector_l2_ops)';
              END IF;
            END$$;
        """))
        conn.commit()

    print("✅ Schema & indexes are ready.")

if __name__ == "__main__":
    main()
