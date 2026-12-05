# ReconcileIQ

### Intelligent Company Record Matching & Data Reconciliation

ReconcileIQ is a Python-based entity resolution engine designed to identify and match duplicate company records across large datasets, even when company names and other attributes contain inconsistencies.

It combines data normalization, candidate generation, and similarity scoring to identify likely matches efficiently.

## Features

- **Company Name Normalization** – Handles variations in company names and legal entity suffixes.
- **Candidate Generation** – Reduces unnecessary comparisons by identifying potential matching records.
- **Similarity Scoring** – Evaluates records using multiple attributes.
- **Jurisdiction & Date Validation** – Uses available company information to improve matching decisions.
- **Duplicate Record Detection** – Identifies matching company records across two datasets.
- **Efficient Processing** – Designed to process large datasets with a single-process matching workflow.

## Technology Stack

- Python
- Pandas
- RapidFuzz
- Python Dateutil
- Unidecode

## How It Works

1. Load two company register datasets.
2. Normalize company names and relevant attributes.
3. Generate candidate record pairs.
4. Calculate similarity scores using available attributes.
5. Apply matching rules to identify likely matches.
6. Export matched record IDs to a CSV file.

## Project Structure

```text
ReconcileIQ/
│
├── src/
│   ├── matcher.py
│   └── normalizer.py
│
├── matches.csv
├── run.sh
├── requirements.txt
├── claims.json
├── SETUP.md
└── README.md
```

## Installation

Clone the repository:

```bash
git clone https://github.com/ven420-ai/ReconcileIQ.git
cd ReconcileIQ
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the matching engine:

```bash
./run.sh register_a.csv register_b.csv matches.csv
```

The command accepts:

- `register_a.csv` – First company dataset.
- `register_b.csv` – Second company dataset.
- `matches.csv` – Output file containing matched record pairs.

On Windows, you can also execute the Python script directly:

```powershell
python src/matcher.py register_a.csv register_b.csv matches.csv
```

## Evaluation Results

Measured against the provided sample evaluation dataset:

| Metric | Result |
|---|---:|
| Precision | 97.06% |
| Recall | 94.12% |
| F1 Score | **95.57%** |
| Full dataset runtime | 7.56 seconds |

*These are development evaluation results, not guaranteed performance on unseen datasets. Runtime was measured on the development machine.*

## Output Format

The generated `matches.csv` contains two columns per row:

```text
a_record_id,b_record_id
```

The output has no header row.

## Author

**Venkat Pavan**

GitHub: [@ven420-ai](https://github.com/ven420-ai)

---

*ReconcileIQ – Making company data matching smarter and more efficient.*