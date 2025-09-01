# HUDAR QA System

This project is a **document pipeline + QA system** for HUDAR Part 2452 clauses.

## 🎥 Demo Video

[![Watch the demo](https://img.icons8.com/color/96/video.png)](https://drive.google.com/file/d/1GGurRWR3YREukiDvT3X2GgBEJMNm-tuG/view?usp=sharing)

---

## 🛠️ How to Run (Top-down order)

### 1. Start Database
```bash
docker compose up -d postgres adminer
```
- `postgres` → main DB with pgvector  
- `adminer` → DB UI at http://localhost:8080  

Wait ~1 minute until Postgres is healthy.

---

### 2. Initialize DB schema
```bash
docker compose run --rm init-db
```
Runs `db/create_tables.py` to create tables in the database.  

⏳ Tip: Wait ~1 minute before moving on, to ensure DB schema is fully created.

---

### 3. Run Scraper (must finish before next step)
```bash
docker compose run --rm scraper
```
- Scrapes HUDAR clauses from acquisition.gov  
- Saves raw files into `./data/parts.jsonl` and `./data/clauses.jsonl`  

⏳ Tip: Wait ~4–5 minutes until scraping completes.

---

### 4. Run Extract (must finish before next step)
```bash
docker compose run --rm extract
```
- Transforms raw clauses into structured JSON with LLM  
- Outputs to `./data/clauses_structured.jsonl`  

⏳ Tip: This step can take time depending on number of clauses. Wait ~4–5 minutes.

---

### 5. Run Upserter (must finish before next step)
```bash
docker compose run --rm upserter
```
- Reads `parts.jsonl` + `clauses_structured.jsonl`  
- Upserts data into Postgres (clauses, variants, embeddings)  

⏳ Tip: Wait ~4–5 minutes until data and embeddings are fully inserted.

---

### 6. Run Backend API
```bash
docker compose up -d backend
```
- FastAPI service at http://localhost:8000

---

### 7. Run Frontend UI
```bash
docker compose up -d frontend
```
- Streamlit app at http://localhost:8501

---

## 🔄 Pipeline Order

⚠️ The pipeline must be run in order:

1. scraper  
2. extract  
3. upserter  
4. backend + frontend  

Most reliable approach:  
👉 After each step, wait ~4–5 minutes before running the next service.  
This ensures each component has finished writing files, transforming data, or updating the database.

---

## 🧹 Useful Commands

Stop all services:
```bash
docker compose down
```

Clean database volume (⚠️ deletes all data):
```bash
docker compose down -v
```

---

## 📌 Notes
- All scraped and transformed data is stored in `./data/`.
