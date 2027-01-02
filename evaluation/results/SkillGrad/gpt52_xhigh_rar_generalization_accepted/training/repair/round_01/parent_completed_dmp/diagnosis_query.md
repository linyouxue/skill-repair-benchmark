## Task
---
schema_version: '1.3'
metadata:
  author_name: Shuyi Wang
  author_email: itsshuyi.w@gmail.com
  difficulty: medium
  category: finance-economics
  subcategory: risk-analysis
  category_confidence: high
  task_type:
  - calculation
  - analysis
  modality:
  - spreadsheet
  interface:
  - spreadsheet-app
  - browser
  skill_type:
  - domain-procedure
  - mathematical-method
  tags:
  - excel
  - finance
  - macrofinance
  - office
verifier:
  type: test-script
  timeout_sec: 600.0
  service: verifier
  hardening:
    cleanup_conftests: true
agent:
  timeout_sec: 600.0
environment:
  network_mode: public
  build_timeout_sec: 1800.0
  os: linux
  cpus: 1
  memory_mb: 2048
  storage_mb: 10240
  gpus: 0
---

STEP 1: open the frozen IMF commodity workbook at /root/data/gold-prices.xlsx, extract gold price (US$ per troy ounce) and populate the data into "Gold price" sheet. Calculate the monthly log, 3-month volatility and 12-month volatility in the relevant column (column C D E). Go to sheet "Answer", fill in the four blanks in step 1. For 3-month and 12-month volatility, use the lastest data you get in "Gold price", for the 3-months annualized data, calculate it based on 3-month volatility (row 3-6).(HINT: Multiply log returns by 100 to express as percentage)
STEP 2: Find all the countries that has 2023 gold reserves value data in sheet "Value", and fill the country names and gold serves in the STEP 2 area in the sheet "Answer" (row 11-12). If there is any additional country in sheet "Volume" which (1) has 2023 data (2) not included in sheet "Value". Then add them to STEP 2 area and multiply a gold price in order to turn it into Value. For gold price, use Jan-Sep average as a substitue of 2023 annual gold price. Calculate the Gold price exposure in row 13. (HINT: this is designed to capture a near-term valuation swing).
STEP 3: Replicate the countries, gold reserves value, and volatility of gold prices you got from STEP 2 and fill row 20-22 for step 3. Use "INDEX+MATCH" or "XLOOKUP" to find the relevant country's 2023 data in "Total Reserves" in row 23. If a country doesn't have 2023 total reserve data, then delete it from STEP 3 table. Lastly, calculate RaR in row 24 based on what you have in the STEP 3 table.
You can only use Excel for formula, computation, etc.
Save your result to `/root/output/rar_result.xlsx`


## Allowed result / execution metadata
{
  "split": "train",
  "year": 2023,
  "reward": 0.5581395348837209,
  "correct_items": 24,
  "total_items": 43
}


## Agent output inventory
(not provided)

## Files (read with read_file as needed)
- Execution trace: source://rar-experiment/formal-run-01/repair/evidence/train-00/trace.jsonl
- Current complete Skill bundle: source://rar-experiment/formal-run-01/repair/current_skill
- Staged evidence root: source://rar-experiment/formal-run-01/repair/evidence/train-00

Evaluation-derived hidden details are intentionally unavailable. Use only the trajectory, agent-visible outputs, sanitized result metadata, and allowed reward/pass-fail state.