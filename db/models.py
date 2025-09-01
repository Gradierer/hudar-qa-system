from sqlalchemy import Column, Integer, Text, Date, DateTime, ForeignKey, JSON, func
from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector

Base = declarative_base()

# HUDAR Part (e.g. Part 2452)
class Part(Base):
    __tablename__ = "parts"

    part_number = Column(Text, primary_key=True)
    part_title = Column(Text, nullable=False)
    part_pdf_url = Column(Text)
    part_print_url = Column(Text)
    part_url = Column(Text)

    clauses = relationship("Clause", back_populates="part", cascade="all, delete-orphan")


# Clause inside a Part (e.g. 2452.215-70)
class Clause(Base):
    __tablename__ = "clauses"

    clause_id = Column(Text, primary_key=True)
    title = Column(Text, nullable=False)
    part_number = Column(Text, ForeignKey("parts.part_number", ondelete="CASCADE"))
    source_url = Column(Text)
    page_pdf_url = Column(Text)
    page_print_url = Column(Text)

    part = relationship("Part", back_populates="clauses")
    variants = relationship("ClauseVariant", back_populates="clause", cascade="all, delete-orphan")


# Clause variant (Basic, Alternate I, etc.)
class ClauseVariant(Base):
    __tablename__ = "clause_variants"

    id = Column(Integer, primary_key=True)
    clause_id = Column(Text, ForeignKey("clauses.clause_id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)               # e.g., Basic, Alternate I
    effective_date = Column(Date)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    clause = relationship("Clause", back_populates="variants")
    chunks = relationship("ClauseChunk", back_populates="variant", cascade="all, delete-orphan")


# Chunked text of a ClauseVariant with embeddings
class ClauseChunk(Base):
    __tablename__ = "clause_chunks"

    id = Column(Integer, primary_key=True)
    variant_id = Column(Integer, ForeignKey("clause_variants.id", ondelete="CASCADE"))
    chunk_index = Column(Integer, nullable=False)
    chunk_text = Column(Text, nullable=False)
    embedding = Column(Vector(1536))   # embedding vector (dim=1536)
    model = Column(Text, nullable=False)
    meta = Column("metadata", JSON)    # DB column = metadata, Python attr = meta
    created_at = Column(DateTime, default=func.now())

    variant = relationship("ClauseVariant", back_populates="chunks")
