import os
from dotenv import load_dotenv
import cohere
from sqlalchemy import text
from db.engine import SessionLocal, engine
from db.models import Clause
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

# ====================== CONFIG ======================

# API keys
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
COHERE_API_KEY = os.getenv("COHERE_API_KEY")

# Cohere embedding config
EMB_MODEL = os.getenv("COHERE_MODEL")
co = cohere.Client(COHERE_API_KEY)

# ====================== LLM CONFIG ======================
LLM_MODEL = os.getenv("HSD_LLM_MODEL")
llm = ChatOpenAI(
    temperature=0,
    model=LLM_MODEL,
    openai_api_key=OPENAI_API_KEY
)

# Router prompt
parser = JsonOutputParser()

router_prompt = ChatPromptTemplate.from_messages([
    ("system", """You are a strict query router for a HUDAR legal assistant.
Classify the user’s question into exactly ONE category and extract metadata.

Categories:
- "keyword": if the query explicitly references a clause ID (format ####.###-##, e.g., 2452.232-71) or a variant (e.g., "Alternate I", "Basic").
- "comparison": if the query involves comparing two or more clauses, or uses terms like "difference", "compare", "vs", "ต่าง".
- "vector": if the query is conceptual, paraphrased, or thematic (e.g., "what are the rules about evaluation factors").
- "hybrid": if the query is vague, ambiguous, or mixes explicit and conceptual references.

Criteria:
1. Clause IDs are always of the form ####.###-##. Extract ALL of them into "clause_ids".
2. Variants include "Basic" or "Alternate" + roman numeral (I, II, III, …) or number. Extract ALL into "variants".
3. If multiple clause IDs appear → intent = "comparison".
4. If exactly one clause_id appears → intent = "keyword" (even if conceptual words like purpose/summary are present).
5. If no clause_id or variants appear and query is thematic → intent = "vector".
6. If signals conflict or query is unclear → intent = "hybrid".
7. Return ONLY raw JSON, no code fences, no explanation.
:
{{
  "intent": "keyword" | "vector" | "comparison" | "hybrid",
  "clause_ids": [list of clause IDs, empty if none],
  "variants": [list of variants, empty if none],
  "topic": "string topic, or null if not applicable"
}}"""),
    ("human", "{query}")
])

router_chain = router_prompt | llm | parser

# ====================== Answer Prompt ======================
ANSWER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a legal assistant specialized in HUDAR Part 2452.
Answer the user's question strictly based on the provided context.

Guidelines:
1. Summarize concisely in your own words. Do not paste the entire raw text.
2. Group the explanation by clause_id and variant.
   - If multiple variants exist → describe each once (Basic, Alternate I, Alternate II, …).
   - The order of variants must always be: Basic first (if present), followed by Alternate I, Alternate II, Alternate III, etc.
   - If only one clause_id appears in context → put all variants under that clause and use a single citation block for the clause.
3. Do not merge or skip variants. Show all present in the context.
4. Avoid repetition across variants. Keep the summary distinct per variant.
5. At the END, provide a "Citations" section.
   - If multiple clause_ids are present → group citations by clause_id and variant.
   - If only one clause_id is present → give a single consolidated citation for that clause (no need to repeat per variant).
6. In citations, always include:
   - clause_id
   - source_url
   - page_pdf_url
   - part_pdf_url (if present)
7. Format citations cleanly in Markdown:
   - Use bullet points for each clause_id.
   - Under each clause_id, indent sub-bullets with the labels “Source:”, “Page PDF:”, “Part PDF:”.
   - Always wrap the full URL in angle brackets <...> so it is recognized as a clickable link, even if it ends with punctuation.
8. Dates must always be formatted as YYYY-MM (e.g., 2019-04).
9. Always copy URLs exactly as given in the context. Do not remove or add characters (including final dots).
10. Do not invent content beyond the context. If insufficient, explicitly state so.
11. Output must follow this structure:

Answer:
<organized summary>

Citations:
- Clause <clause_id>:
  • Source: <full source_url>
  • Page PDF: <full page_pdf_url>
  • Part PDF: <full part_pdf_url>
"""),
    ("human", "{prompt}")
])


# ====================== ROUTER ======================
def classify_user_query(query: str) -> dict:
    """
    Classify query intent and extract metadata using LLM.
    """
    try:
        result = router_chain.invoke({"query": query})
        print(result)
        if result.get("intent") not in ["keyword", "vector", "comparison", "hybrid"]:
            return {"intent": "unknown", "query": query}
        return result
    except Exception as e:
        print("Router error:", e)
        return {"intent": "unknown", "query": query}

# ====================== EMBEDDINGS (COHERE) ======================
def embed_query(text_input: str):
    print(f"🔎 Using Cohere model: {EMB_MODEL}")
    resp = co.embed(
        model=EMB_MODEL,
        texts=[text_input],
        input_type="search_query"
    )
    vec = resp.embeddings[0]
    print(f"✅ Embedding dim: {len(vec)}")

    if len(vec) != 1536:
        raise ValueError(
            f"❌ Wrong embedding dimension: {len(vec)} (expected 1536). "
            f"Check COHERE_MODEL={EMB_MODEL} in your .env"
        )
    return vec

def to_pgvector(vec):
    return "[" + ",".join(str(x) for x in vec) + "]"


def search_chunks(query_vector, k=3):
    with engine.connect() as conn:
        res = conn.execute(
            text(
                """
                SELECT c.chunk_text, c.variant_id, c.embedding <=> :qvec AS distance,
                       v.name AS variant_name, v.clause_id,
                       cl.title, cl.source_url, cl.page_pdf_url, p.part_pdf_url
                FROM clause_chunks c
                JOIN clause_variants v ON c.variant_id = v.id
                JOIN clauses cl ON v.clause_id = cl.clause_id
                LEFT JOIN parts p ON cl.part_number = p.part_number
                ORDER BY c.embedding <=> :qvec
                LIMIT :k
                """
            ),
            {"qvec": to_pgvector(query_vector), "k": k}
        )
        rows = res.fetchall()
        return [
            (
                r.chunk_text,
                {
                    "clause_id": r.clause_id,
                    "variant_name": r.variant_name,
                    "title": r.title,
                    "source_url": r.source_url,
                    "page_pdf_url": r.page_pdf_url,
                    "part_pdf_url": r.part_pdf_url,
                }
            )
            for r in rows
        ]

# ====================== RETRIEVAL ======================
def keyword_search(clause_ids, session, variants=None):
    results = []
    for cid in clause_ids:
        q = session.query(Clause).filter_by(clause_id=cid).first()
        if q:
            for var in q.variants:
                if variants and var.name not in variants:
                    continue
                results.append({
                    "clause_id": q.clause_id,
                    "title": q.title,
                    "variant_name": var.name,
                    "effective_date": var.effective_date,
                    "text": var.text,
                    "source_url": q.source_url,
                    "page_pdf_url": q.page_pdf_url,
                    "part_pdf_url": q.part.part_pdf_url if q.part else None,
                })
    return results

def comparison_search(clause_ids, session):
    results = []
    for cid in clause_ids:
        q = session.query(Clause).filter_by(clause_id=cid).first()
        if q:
            for var in q.variants:
                results.append({
                    "clause_id": q.clause_id,
                    "title": q.title,
                    "variant_name": var.name,
                    "effective_date": var.effective_date,
                    "text": var.text,
                    "source_url": q.source_url,
                    "page_pdf_url": q.page_pdf_url,
                    "part_pdf_url": q.part.part_pdf_url if q.part else None,
                })
    return results

def vector_search(topic, k=3):
    qvec = embed_query(topic)
    return search_chunks(qvec, k=k)

# ====================== CONTEXT BUILDER ======================
def build_context(results, mode="keyword"):
    context = ""
    if mode == "keyword":
        for r in results:
            citation = f"Source: {r['source_url']}"
            if r.get("page_pdf_url"):
                citation += f" | Page PDF: {r['page_pdf_url']}"
            if r.get("part_pdf_url"):
                citation += f" | Part PDF: {r['part_pdf_url']}"
            context += f"[{r['clause_id']}] {r['variant_name']} ({r['effective_date']}): {r['text']}\n{citation}\n\n"

    elif mode == "comparison":
        for r in results:
            citation = f"Source: {r.get('source_url','N/A')}"
            if r.get("page_pdf_url"):
                citation += f" | Page PDF: {r['page_pdf_url']}"
            if r.get("part_pdf_url"):
                citation += f" | Part PDF: {r['part_pdf_url']}"
            context += f"{r['clause_id']} ({r['variant_name']} {r['effective_date']}): {r['text']}\n{citation}\n\n"

    elif mode == "vector":
        for i, (chunk, metadata) in enumerate(results):
            citation = f"Source: {metadata['source_url']}"
            if metadata.get("page_pdf_url"):
                citation += f" | Page PDF: {metadata['page_pdf_url']}"
            if metadata.get("part_pdf_url"):
                citation += f" | Part PDF: {metadata['part_pdf_url']}"
            context += f"[Vec-{i+1}] {chunk}\nCitation: {metadata['clause_id']} ({metadata['variant_name']})\n{citation}\n\n"

    return context[:8000]

# ====================== AGENT ======================
def run_agent(user_query: str) -> str:
    intent_result = classify_user_query(user_query)
    print("🔎 Routing:", intent_result)

    if intent_result["intent"] == "unknown":
        return f"The system could not classify your question: '{user_query}'. Please rephrase it."

    session = SessionLocal()
    context = ""

    if intent_result["intent"] == "keyword":
        res = keyword_search(intent_result.get("clause_ids", []), session, intent_result.get("variants"))
        context = build_context(res, "keyword")

    elif intent_result["intent"] == "comparison":
        res = comparison_search(intent_result.get("clause_ids", []), session)
        context = build_context(res, "comparison")

    elif intent_result["intent"] == "vector":
        res = vector_search(intent_result.get("topic", ""))
        context = build_context(res, "vector")


    elif intent_result["intent"] == "hybrid":
        cid_res = keyword_search(intent_result.get("clause_ids", []), session)
        vec_res = vector_search(intent_result.get("topic", ""))
        context = build_context(cid_res, "keyword") + build_context(vec_res, "vector")

    session.close()

    final_prompt = f"""

                    ===== Context =====
                    {context}

                    ===== User Question =====
                    {user_query}

                    Answer clearly.
                    Always include citations with [clause_id] (variant), source_url,
                    and if available page_pdf_url and part_pdf_url.
                    """

    chain = ANSWER_PROMPT | llm
    answer = chain.invoke({"prompt": final_prompt})
    return answer.content