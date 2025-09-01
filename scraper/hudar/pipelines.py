import os, json

# ====================== CONFIG / ENV ======================
PARTS_PATH = os.getenv("PARTS_PATH")
CLAUSES_RAW_PATH = os.getenv("CLAUSES_PATH")

def ensure_dir_exists(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)

# ====================== SCRAPY PIPELINE ======================
class HudarScraperPipeline:
    def open_spider(self, spider):
        ensure_dir_exists(PARTS_PATH)
        ensure_dir_exists(CLAUSES_RAW_PATH)
        # Open output files for raw data
        self.parts_file = open(PARTS_PATH, "w", encoding="utf-8")
        self.clauses_file = open(CLAUSES_RAW_PATH, "w", encoding="utf-8")

    def process_item(self, item, spider):
        # If it's a Part (has part_number but no clause_id)
        if "part_number" in item and "clause_id" not in item:
            self.parts_file.write(json.dumps(dict(item), ensure_ascii=False) + "\n")
        # If it's a Clause (has clause_id)
        elif "clause_id" in item:
            self.clauses_file.write(json.dumps(dict(item), ensure_ascii=False) + "\n")
        return item

    def close_spider(self, spider):
        # Close output files
        self.parts_file.close()
        self.clauses_file.close()
        print(f"✅ Scraping finished. Parts → {PARTS_PATH}, Clauses → {CLAUSES_RAW_PATH}")
