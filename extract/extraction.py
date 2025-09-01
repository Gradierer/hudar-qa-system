import os
import json
import time
from openai import OpenAI
from dotenv import load_dotenv


# ===== CONFIG =====
LLM_SYSTEM_PROMPT = """You are an information extraction system for HUDAR clauses. You will be given raw text or HTML of a clause page from acquisition.gov.

            Your task is to extract structured data into the following JSON format:

            {
            "clause_id": "string",
            "part_number": "string",
            "title": "string",
            "type": "clause" | "provision",
            "prescriptions": ["string", ...],
            "variants": [
                {
                "name": "Basic" | "Alternate I" | ...,
                "effective_date": "YYYY-MM",
                "text": "full resolved text for this variant"
                }
            ],
            "source_url": "string",
            "part_pdf_url": "string|null",
            "part_print_url": "string|null",
            "page_pdf_url": "string|null",
            "page_print_url": "string|null"
            }

            ### RULES FOR EXTRACTION:

            1. Always include the complete base clause as a variant named "Basic".
            - If no explicit “Basic” text is given but an Alternate is present, treat the first Alternate as “Basic”.

            2. For each Alternate (e.g., “Alternate I (FEB 2006)”), extract as a separate variant.
            - Always resolve the full text for the Alternate, applying modifications to the Basic as required.

            ---

            ### RULES FOR APPLYING MODIFICATIONS:

            3. If the Alternate says to “replace paragraph (b)”, then:
            - Copy the full Basic clause.
            - Replace the paragraph (b) in the copied text with the Alternate's version.

            4. If the Alternate says to “revise paragraph (c)(1)”:
            - Copy the Basic.
            - Replace only subparagraph (1) under paragraph (c) with the updated version.

            5. If the Alternate says to “add the following subparagraph, numbered sequentially, to paragraph (d)”:
            - Copy the full Basic.
            - Append the new subparagraph as the next numbered item (e.g., (4) if Basic has (1)-(3)) inside the same paragraph.
            - Do not remove or alter any existing text.

            6. If the Alternate says to “insert the following before/after paragraph (b)”:
            - Copy the Basic.
            - Insert the new paragraph in the correct position, preserving paragraph order and numbering.

            7. If the Alternate says to “add the following paragraph (X)”:
            - Append the new paragraph (X) at the end of the Basic clause.
            - Do not remove, replace, or revise any existing paragraphs.
            - Ensure correct sequential paragraph ordering (e.g., after (d) comes (e), etc.).
            - Retain original numbering, indentation, and structure.

            8. Always preserve the numbering style, indentation, and paragraph structure of the original Basic clause.

            ---

            ### ADDITIONAL RULES:

            9. Normalize all parenthetical effective dates from the format (MON YYYY) to (YYYY-MM) **throughout the entire text**, including inside the "text" field of each variant.
            - For example:
                - "(APR 2019)" → "(2019-04)"
                - "(FEB 2006)" → "(2006-02)"

            10. Remove trailing labels like (End of clause) or (End of provision) from the end of the text.

            11. In the “prescriptions” array, extract only the numeric references from phrases like “As prescribed in 2442.1107”. Do not include the full phrase — only references such as:
            - "2442.1107"
            - "2416.506-70(d)"

            12. Retain full text integrity. Do not drop any part of the clause. Do not use placeholders like “[same as Basic]”.

            13. If the clause contains an HTML <table>, convert it into full-sentence natural language prose in the "text" field.

            14. Return a single valid JSON object as output. **Do not wrap the output in Markdown (e.g., no ```json ... ``` blocks).**
            - **Do not add any commentary, explanation, or formatting.**
            - **Only output raw JSON — a single JSON object with no extra text.**
            """

CLAUSES_RAW_PATH = os.getenv("CLAUSES_PATH")
CLAUSES_STRUCT_PATH = os.getenv("CLAUSES_STRUCT_PATH")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("HSD_LLM_MODEL")
OPENAI_DELAY = float(os.getenv("HSD_LLM_DELAY"))

client = OpenAI()

# ===== FUNCTIONS =====
def llm_transform_file(in_path: str, out_path: str, model_name: str, delay_sec: float):
    """
    Transform a JSONL file with raw clauses into structured JSON using LLM.
    Each line is expected to be a JSON object.
    """
    with open(in_path, "r", encoding="utf-8") as f_in, open(out_path, "w", encoding="utf-8") as f_out:
        for line_num, line in enumerate(f_in, 1):
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
                rsp = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": LLM_SYSTEM_PROMPT},
                        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}
                    ],
                    temperature=0
                )
                content = rsp.choices[0].message.content
                data = json.loads(content)
                f_out.write(json.dumps(data, ensure_ascii=False) + "\n")
                print(f"✅ Line {line_num} processed")
            except Exception as e:
                with open("llm_errors.txt", "a", encoding="utf-8") as ferr:
                    ferr.write(f"[line {line_num}] {e}\n{line}\n\n")
                print(f"❌ Error at line {line_num}: {e}")
            time.sleep(delay_sec)

# ===== ENTRYPOINT =====
if __name__ == "__main__":
    try:
        print("🚀 Starting extraction...")
        llm_transform_file(CLAUSES_RAW_PATH, CLAUSES_STRUCT_PATH, OPENAI_MODEL, OPENAI_DELAY)
        print("🎉 Extraction finished. Output saved to", CLAUSES_STRUCT_PATH)
    except Exception as e:
        print(e)
