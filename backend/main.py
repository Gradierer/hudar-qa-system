from fastapi import FastAPI
from pydantic import BaseModel
from backend.agent import run_agent

# ===== FastAPI app =====
app = FastAPI(title="HUDAR Legal Assistant")

# ===== Request schema =====
class QueryRequest(BaseModel):
    query: str

# ===== Routes =====
@app.post("/query")
async def handle_query(req: QueryRequest):
    try:
        response = run_agent(req.query)
        return {"query": req.query, "answer": response}
    except Exception as e:
        return {"error": str(e)}

@app.get("/health")
async def health_check():
    return {"status": "ok"}
