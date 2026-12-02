"""
Make every school /10 score on the site equal the score printed on that
school's parent report-card PDF (public/data/cards/<UDISE>.pdf).

Source of truth: scripts/pdf_scores.csv (udise, pdf_score_out_of_10), read off
the PDFs by scripts/read_pdf_scores.py and matched to schools by UDISE.
Schools with no PDF get no score (null), never 0.

Writes, in place:
  src/data/schools.json                  overall.score10  (int, or null)
  public/data/search-index.json          s10              (int, or null)
  public/data/downloads/schools_overall.csv  score_out_of_10 ("Score not available" when no PDF)

overall.score (the % from the dashboard) is left untouched; it still feeds the
% views and the block/cluster/district averages.

Idempotent. Called at the end of build_data.py so a fresh `npm run data` keeps
the PDF scores; can also be run standalone:  python scripts/apply_pdf_scores.py
"""

import csv
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
NOT_AVAILABLE = "Score not available"


def load_pdf_scores():
    with open(os.path.join(HERE, "pdf_scores.csv"), encoding="utf-8", newline="") as f:
        return {r["udise"].strip(): int(r["pdf_score_out_of_10"]) for r in csv.DictReader(f)}


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def apply():
    pdf = load_pdf_scores()

    p = os.path.join(ROOT, "src", "data", "schools.json")
    schools = json.load(open(p, encoding="utf-8"))
    for u, s in schools.items():
        s["overall"]["score10"] = pdf.get(u)
    dump(p, schools)

    p = os.path.join(ROOT, "public", "data", "search-index.json")
    index = json.load(open(p, encoding="utf-8"))
    for it in index:
        if "s10" in it:
            it["s10"] = pdf.get(it["u"])
    dump(p, index)

    p = os.path.join(ROOT, "public", "data", "downloads", "schools_overall.csv")
    with open(p, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    col = rows[0].index("score_out_of_10")
    for r in rows[1:]:
        v = pdf.get(r[0].strip())
        r[col] = v if v is not None else NOT_AVAILABLE
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        f.write(buf.getvalue())

    missing = sorted(u for u in schools if u not in pdf)
    print(f"  PDF scores applied: {len(schools) - len(missing)} schools; no PDF (score withheld): {missing}")


if __name__ == "__main__":
    apply()
