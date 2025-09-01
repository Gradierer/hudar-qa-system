# scraper/db/upsert_db.py
import os, json, time, traceback
from datetime import date
from typing import Optional
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# ── SQLAlchemy models
from db.models import Part, Clause, ClauseVariant, ClauseChunk

# ── Cohere
import cohere
import tiktoken
# ── LangChain text splitter
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except Exception:
    from langchain.text_splitter import RecursiveCharacterTextSplitter


# ====================== CONFIG / ENV ======================
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")
DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

COHERE_MODEL = os.getenv("COHERE_MODEL")
COHERE_INPUT_TYPE = os.getenv("COHERE_INPUT_TYPE")
COHERE_SLEEP_SEC = float(os.getenv("COHERE_SLEEP_SEC", "1"))
COHERE_API_KEY = os.getenv("COHERE_API_KEY")
co = cohere.Client(COHERE_API_KEY) if COHERE_API_KEY else None

# JSONL path
PARTS_PATH = os.getenv("PARTS_PATH")
CLAUSES_STRUCT_PATH = os.getenv("CLAUSES_STRUCT_PATH")


# ====================== HELPERS ======================
def parse_effective_date_for_db(s: Optional[str]) -> Optional[date]:
    if not s or len(s) < 7:
        return None
    try:
        y, m = s.split("-")
        return date(int(y), int(m), 1)
    except Exception:
        return None

def build_embedding_text(*,
    title: str,
    variant_name: str,
    chunk_text: str,
) -> str:

    return (
        "Clause Context\n"
        f"Title: {title}\n"
        f"Variant: {variant_name}\n"
        "Text:\n"
        f"{chunk_text.strip()}"
    )

def ensure_list(x):
    return x if isinstance(x, list) else []

def tiktoken_len(text: str) -> int:
    encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(text))

# ====================== UPSERT HELPERS ======================
def upsert_part(session, p: dict):
    pn = p.get("part_number")
    if not pn:
        return None
    obj = session.get(Part, pn)
    if not obj:
        obj = Part(part_number=pn, part_title=p.get("part_title") or "")
        session.add(obj)
    obj.part_title = p.get("part_title") or obj.title
    obj.part_pdf_url = p.get("part_pdf_url")
    obj.part_print_url = p.get("part_print_url")
    obj.part_url = p.get("part_url")
    return obj

def upsert_clause(session, c: dict):
    cid = c.get("clause_id")
    if not cid:
        return None
    title = c.get("title") or ""
    obj = session.get(Clause, cid)
    if not obj:
        obj = Clause(clause_id=cid, title=title)
        session.add(obj)
    obj.title = title or obj.title
    obj.part_number = c.get("part_number") or c.get("part") or None
    obj.source_url = c.get("source_url")
    obj.page_pdf_url = c.get("page_pdf_url")
    obj.page_print_url = c.get("page_print_url")
    session.flush()
    return obj

def upsert_variant(session, clause: Clause, v: dict):
    vname = (v.get("name") or "Basic").strip()
    eff_str = v.get("effective_date")
    eff_date_for_db = parse_effective_date_for_db(eff_str)
    vtext = v.get("text") or ""

    obj = (
        session.query(ClauseVariant)
        .filter(
            ClauseVariant.clause_id == clause.clause_id,
            ClauseVariant.name == vname,
            ClauseVariant.effective_date == eff_date_for_db
        )
        .first()
    )
    if not obj:
        obj = ClauseVariant(
            clause_id=clause.clause_id,
            name=vname,
            effective_date=eff_date_for_db,
            text=vtext,
        )
        session.add(obj)
        session.flush()
    else:
        obj.text = vtext
        session.flush()
    return obj, eff_str


def upsert_chunk(session, variant_id: int, idx: int, ch_text: str, emb: list, *, meta: dict):
    row = (
        session.query(ClauseChunk)
        .filter(
            ClauseChunk.variant_id == variant_id,
            ClauseChunk.chunk_index == idx
        )
        .first()
    )
    if not row:
        row = ClauseChunk(
            variant_id=variant_id,
            chunk_index=idx,
            chunk_text=ch_text,
            embedding=emb,
            model=COHERE_MODEL,
            meta=meta
        )
        session.add(row)
    else:
        row.chunk_text = ch_text
        row.embedding = emb
        row.model = COHERE_MODEL
        row.meta = meta
    return row


# ====================== MAIN ======================
def run_upsert():
    engine = create_engine(DATABASE_URL, future=True)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=600,
        chunk_overlap=100,
        length_function=tiktoken_len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    session = Session()
    try:
        # ---- PARTS ----
        if os.path.exists(PARTS_PATH):
            print("🚀 เริ่ม upsert PARTS ...")
            with open(PARTS_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    upsert_part(session, json.loads(line))
            session.flush()   # ✅ flush แทน commit
            print("✅ Upsert PARTS เสร็จแล้ว")

        # ---- CLAUSES (+ VARIANTS + CHUNKS) ----
        if os.path.exists(CLAUSES_STRUCT_PATH):
            print("🚀 เริ่ม upsert CLAUSES + VARIANTS + CHUNKS ...")
            with open(CLAUSES_STRUCT_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    c = json.loads(line)

                    clause = upsert_clause(session, c)
                    if clause is None:
                        continue

                    clause_id = clause.clause_id
                    part_number = clause.part_number
                    title = clause.title or ""
                    variants = ensure_list(c.get("variants"))
                    if not variants:
                        variants = [{"name": "Basic", "effective_date": None, "text": c.get("text") or ""}]

                    for v in variants:
                        variant, eff_str = upsert_variant(session, clause, v)

                        chunks = splitter.split_text(variant.text or "")
                        if not chunks:
                            chunks = [""]

                        embed_texts = [
                            build_embedding_text(
                                title=title,
                                variant_name=variant.name,
                                chunk_text=ch,
                            )
                            for ch in chunks
                        ]


                        resp = co.embed(
                            model=COHERE_MODEL,
                            texts=embed_texts,
                            input_type=COHERE_INPUT_TYPE,
                        )
                        embeddings = resp.embeddings
                        time.sleep(COHERE_SLEEP_SEC)

                        for idx, (ch, emb) in enumerate(zip(chunks, embeddings)):

                            meta = {
                                "source": os.path.basename(CLAUSES_STRUCT_PATH),
                                "clause_id": clause_id,
                                "title": title,
                                "variant": variant.name,
                                "effective_date": eff_str,
                                "dim": '1536',
                                "part_number": part_number,
                                "page_pdf_url": c.get("page_pdf_url"),
                                "page_print_url": c.get("page_print_url"),
                                "source_url": c.get("source_url"),
                                "prescriptions": ensure_list(c.get("prescriptions")),
                                "model": COHERE_MODEL,
                            }
                            upsert_chunk(session, variant.id, idx, ch, emb, meta=meta)

                        session.flush()   # ✅ flush หลังจบ variant
                        print(f"   ✅ Flush clause {clause_id} / variant {variant.name}")

            session.commit()  # ✅ commit ทีเดียวหลังจบทุก clause
            print("✅ Upsert CLAUSES + VARIANTS + CHUNKS เสร็จแล้ว")

        print("✅ Pipeline complete: DB + Cohere Embed v4 (1536)")

    except Exception as e:
        session.rollback()
        print("❌ เกิด error, rollback transaction แล้ว")
        print("🔎 Exception:", repr(e))
        traceback.print_exc()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    run_upsert()
