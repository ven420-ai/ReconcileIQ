#!/usr/bin/env python3
"""Problem A - record linkage (matcher.py) between register_a.csv and register_b.csv.

Writes matches.csv (NO header, two columns: A id, B id). One A record may match
several B records (and vice-versa) because the registers contain duplicates.

Usage:
    python matcher.py data/register_a.csv data/register_b.csv matches.csv
    python matcher.py data/register_a.csv data/register_b.csv matches.csv --eval   # fast score only
Only the Python standard library is needed.
"""
import argparse
import csv
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

# --------------------------------------------------------------------------
# Tunable parameters
# --------------------------------------------------------------------------
THRESHOLD = 2.0          # final decision threshold on the combined score
MAX_BLOCK = 600          # ignore blocking keys shared by more B records than this

# --------------------------------------------------------------------------
# Name normalisation
# --------------------------------------------------------------------------
WORD_MAP = {
    "intl": "international", "bros": "brothers", "pharma": "pharmaceuticals",
    "tech": "technologies", "engg": "engineering", "infra": "infrastructure",
    "ent": "enterprises", "elec": "electronics", "inds": "industries",
    "natl": "national", "grp": "group", "mfg": "manufacturing",
    "svcs": "services", "chem": "chemicals", "chems": "chemicals",
    "ind": "industries", "dev": "development", "sys": "systems",
    "fin": "finance", "hldgs": "holdings", "mtrs": "motors",
    "expts": "exports", "impts": "imports",
}
# legal-form words (compared separately from the "core" name)
LEGAL = {
    "limited": "ltd", "ltd": "ltd", "pvt": "pvt", "private": "pvt",
    "incorporated": "inc", "inc": "inc", "corporation": "corp", "corp": "corp",
    "kabushiki": "kk", "kaisha": "kk", "kk": "kk",
    "aktiengesellschaft": "ag", "ag": "ag", "gmbh": "gmbh", "sarl": "sarl",
    "sa": "sa", "bv": "bv", "nv": "nv", "plc": "plc", "llc": "llc",
    "fze": "fze", "pte": "pte", "co": "co", "company": "co",
}


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def name_tokens(raw):
    """Return (core_tokens, legal_tokens) for a raw company name."""
    if not raw:
        return [], []
    s = strip_accents(raw).lower()
    s = s.replace("&", " and ").replace("o/s", " overseas ")
    s = s.replace(".", "")                      # P.L.C. -> plc, S.A.R.L. -> sarl
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    toks = [WORD_MAP.get(t, t) for t in s.split()]
    core, legal = [], []
    for t in toks:
        if t in LEGAL:
            legal.append(LEGAL[t])
        else:
            core.append(t)
    return core, legal


def name_forms(raw):
    core, legal = name_tokens(raw)
    joined = "".join(core)                       # robust to stray/missing spaces
    return core, joined, legal


# --------------------------------------------------------------------------
# Jurisdiction / city / date / registry normalisation
# --------------------------------------------------------------------------
def norm_juris(x):
    x = (x or "").strip().upper()
    return x or None


def norm_city(x):
    x = strip_accents((x or "").strip()).lower()
    x = re.sub(r"[^a-z ]", "", x)
    return x or None


def city_compat(a, b):
    """True/False when both known; None when either is missing."""
    if not a or not b:
        return None
    if a == b:
        return True
    # 3-letter codes such as SIN, GLA, HOU
    if len(a) == 3 and " " not in a and b.startswith(a):
        return True
    if len(b) == 3 and " " not in b and a.startswith(b):
        return True
    return False


MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def parse_dates(x):
    """Return (year, set_of_(month,day)) ; year None if unparseable.
    Ambiguous numeric dates (03/04/1990) yield both interpretations."""
    x = (x or "").strip()
    if not x or x == "-":
        return None, set()
    m = re.fullmatch(r"(\d{4})", x)
    if m:
        return int(m.group(1)), set()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", x)
    if m:
        return int(m.group(1)), {(int(m.group(2)), int(m.group(3)))}
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\s+(\d{4})", x)
    if m and m.group(2).lower() in MONTHS:
        return int(m.group(3)), {(MONTHS[m.group(2).lower()], int(m.group(1)))}
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", x)
    if m:
        p, q, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        opts = set()
        if 1 <= q <= 12 and 1 <= p <= 31:
            opts.add((q, p))                     # dd/mm
        if 1 <= p <= 12 and 1 <= q <= 31:
            opts.add((p, q))                     # mm/dd
        return y, opts
    return None, set()


def norm_ref(x):
    x = (x or "").strip().upper()
    return x[1:] if len(x) > 1 else None         # drop the A/B prefix


def norm_addr(x):
    x = strip_accents((x or "").lower())
    x = re.sub(r"[^a-z0-9 ]", " ", x)
    return " ".join(x.split()) or None


# --------------------------------------------------------------------------
# Record preparation
# --------------------------------------------------------------------------
def load(path):
    recs = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            core, joined, legal = name_forms(r["name"])
            y, md = parse_dates(r["incorporated"])
            recs.append({
                "id": r["record_id"],
                "core": core,
                "joined": joined,
                "sorted": " ".join(sorted(core)),
                "legal": legal,
                "juris": norm_juris(r["jurisdiction"]),
                "city": norm_city(r["city"]),
                "addr": norm_addr(r["address_line"]),
                "year": y,
                "md": md,
                "ref": norm_ref(r["registry_ref"]),
            })
    return recs


def name_variants(j):
    """The name plus every single-character deletion (symmetric-delete index).
    Two names within one typo of each other always share at least one variant."""
    out = {j}
    for i in range(len(j)):
        out.add(j[:i] + j[i + 1:])
    return out


def name_hashes(rec):
    j = rec["joined"]
    if len(j) < 4:
        return ()
    return {hash(v) for v in name_variants(j)}


# --------------------------------------------------------------------------
# Pair scoring
# --------------------------------------------------------------------------
def within_one(a, b):
    """True if a and b differ by exactly one insertion, deletion, substitution or
    adjacent swap (linear time; replaces the slow edit-distance table)."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    i = 0
    n = min(la, lb)
    while i < n and a[i] == b[i]:
        i += 1
    if i == n:                       # one is a prefix of the other
        return la != lb
    if la == lb:
        return a[i + 1:] == b[i + 1:] or (
            i + 1 < la and a[i] == b[i + 1] and a[i + 1] == b[i] and a[i + 2:] == b[i + 2:])
    if la > lb:
        return a[i + 1:] == b[i:]
    return a[i:] == b[i + 1:]


TRUNC_MIN = 6      # shortest truncated name still trusted ("loresh" from "Loresh Textiles")


def name_component(a, b):
    """Evidence from the names alone (positive = same company)."""
    ja, jb = a["joined"], b["joined"]
    if not ja or not jb:
        return 0.0, "missing"
    if ja == jb:
        return W_NAME_EXACT, "exact"
    if within_one(ja, jb):
        return W_NAME_D1, "d1"
    short, long_ = (ja, jb) if len(ja) <= len(jb) else (jb, ja)
    if len(short) >= TRUNC_MIN and long_.startswith(short):      # truncated name
        return W_NAME_TRUNC, "trunc"
    return W_NAME_DIFF, "diff"


# weights (tuned on sample_key.csv)
W_NAME_EXACT = 4.0
W_NAME_D1 = 3.4
W_NAME_TRUNC = 2.2
W_NAME_DIFF = -2.5
W_JURIS_EQ, W_JURIS_NE = 0.6, -3.0
W_CITY_EQ, W_CITY_NE = 0.8, -2.0
W_ADDR_EQ, W_ADDR_NE = 1.5, -1.0
W_DATE_FULL, W_DATE_YEAR, W_DATE_NE = 4.0, 1.0, -3.5
W_LEGAL_NE = -0.5
W_RENAME_ADDR = 3.0


def score_pair(a, b):
    """Return (score, label). score > THRESHOLD means 'same company'."""
    # registry numbers are decisive when both are present
    if a["ref"] and b["ref"]:
        return (10.0, "ref") if a["ref"] == b["ref"] else (-10.0, "ref-conflict")

    # hard vetoes: in the sample key, true pairs never conflict on these
    if a["juris"] and b["juris"] and a["juris"] != b["juris"]:
        return -10.0, "juris-conflict"
    if a["year"] and b["year"]:
        if a["year"] != b["year"]:
            return -10.0, "year-conflict"
        if a["md"] and b["md"] and not (a["md"] & b["md"]):
            return -10.0, "date-conflict"

    sc, why = name_component(a, b)

    # Names look unrelated (or one is missing): only a re-branded company that kept
    # its street address can still be linked.
    if why in ("diff", "missing", "loose"):
        if a["addr"] and b["addr"] and a["addr"] == b["addr"] \
                and city_compat(a["city"], b["city"]) is not False \
                and a["year"] and b["year"]:   # vetoes above already ensured the dates agree
            return W_RENAME_ADDR, "rename-addr"
        return -5.0, why

    if a["juris"] and b["juris"]:
        sc += W_JURIS_EQ

    cc = city_compat(a["city"], b["city"])
    if cc is True:
        sc += W_CITY_EQ
    elif cc is False:
        sc += W_CITY_NE

    if a["addr"] and b["addr"]:
        sc += W_ADDR_EQ if a["addr"] == b["addr"] else W_ADDR_NE

    if a["year"] and b["year"]:
        if a["md"] and b["md"]:
            sc += W_DATE_FULL
        else:
            sc += W_DATE_YEAR

    la, lb = set(a["legal"]), set(b["legal"])
    if la and lb and not (la & lb):
        sc += W_LEGAL_NE

    return sc, why


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------
_G = {}   # shared (read-only) state for worker processes


def build_indexes(B):
    var_idx = defaultdict(list)      # typo-tolerant name index
    pre_idx = defaultdict(list)      # first 5 letters (truncated names)
    ref_idx = defaultdict(list)      # registry number
    addr_idx = defaultdict(list)     # street address (renamed companies)
    for i, b in enumerate(B):
        for h in name_hashes(b):
            var_idx[h].append(i)
        if len(b["joined"]) >= TRUNC_MIN:
            pre_idx[b["joined"][:TRUNC_MIN]].append(i)
        if b["ref"]:
            ref_idx[b["ref"]].append(i)
        if b["addr"]:
            addr_idx[b["addr"]].append(i)
    return var_idx, pre_idx, ref_idx, addr_idx


def candidates_for(a, idx):
    var_idx, pre_idx, ref_idx, addr_idx = idx
    cands = set()
    for h in name_hashes(a):
        lst = var_idx.get(h)
        if lst and len(lst) < MAX_BLOCK:
            cands.update(lst)
    if len(a["joined"]) >= TRUNC_MIN:
        lst = pre_idx.get(a["joined"][:TRUNC_MIN])
        if lst and len(lst) < MAX_BLOCK:
            cands.update(lst)
    if a["ref"]:
        cands.update(ref_idx.get(a["ref"], ()))
    if a["addr"]:
        lst = addr_idx.get(a["addr"])
        if lst and len(lst) < MAX_BLOCK:
            cands.update(lst)
    return cands


def match_chunk(bounds):
    lo, hi = bounds
    A, B = _G["A"], _G["B"]
    idx = _G["idx"]
    only = _G["only"]
    out = []
    for n in range(lo, hi):
        a = A[n]
        if only is not None and a["id"] not in only:
            continue
        for i in candidates_for(a, idx):
            sc, _ = score_pair(a, B[i])
            if sc > THRESHOLD:
                out.append((a["id"], B[i]["id"], sc))
    return out


def run_matching(A, B, only_a_ids=None, workers=1, verbose=True):
    print("Building indexes...")
    _G.update(A=A, B=B, idx=build_indexes(B), only=only_a_ids)
    step = 500
    chunks = [(i, min(i + step, len(A))) for i in range(0, len(A), step)]
    out = []
    next_report = 10000

    def report(done):
        nonlocal next_report
        processed = min(done * step, len(A))
        while verbose and processed >= next_report and next_report <= len(A):
            print(f"Processed {next_report}/{len(A)} A records")
            next_report += 10000

    if workers > 1:
        import multiprocessing as mp
        try:
            ctx = mp.get_context("fork")        # Linux / macOS: share data cheaply
        except ValueError:
            ctx = None                          # Windows: fall back to one process
        if ctx is not None:
            with ctx.Pool(workers) as pool:
                for done, res in enumerate(pool.imap(match_chunk, chunks), 1):
                    out.extend(res)
                    report(done)
            return out
    for done, ch in enumerate(chunks, 1):
        out.extend(match_chunk(ch))
        report(done)
    return out


def evaluate(pred, key_path):
    truth = defaultdict(set)
    with open(key_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            truth[r["a_record_id"]]
            if r["b_record_id"].strip():
                truth[r["a_record_id"]].add(r["b_record_id"].strip())
    predset = defaultdict(set)
    for a, b, _ in pred:
        if a in truth:
            predset[a].add(b)
    n_pred = sum(len(v) for v in predset.values())
    known = sum(len(v) for v in truth.values())
    correct = sum(len(predset[a] & truth[a]) for a in predset)
    prec = correct / n_pred if n_pred else 0.0
    rec = correct / known if known else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    print(f"Labeled A records: {len(truth)}")
    print(f"Predictions on labeled A records: {n_pred}")
    print(f"Known matching pairs: {known}")
    print(f"Correct pairs: {correct}")
    print(f"Precision: {prec * 100:.2f}%")
    print(f"Recall: {rec * 100:.2f}%")
    print(f"F1 Score: {f1 * 100:.2f}%")


def main():
    ap = argparse.ArgumentParser(
        description="Link register_a.csv to register_b.csv and write matches.csv (no header).")
    ap.add_argument("register_a", nargs="?", default="data/register_a.csv")
    ap.add_argument("register_b", nargs="?", default="data/register_b.csv")
    ap.add_argument("output", nargs="?", default="matches.csv")
    ap.add_argument("--key", default=None, help="sample_key.csv (default: next to register_a)")
    ap.add_argument("--workers", type=int, default=0, help="processes (default: all CPUs)")
    args = ap.parse_args()

    import os
    t0 = time.perf_counter()
    workers = args.workers or (os.cpu_count() or 1)

    print("Loading datasets...")
    A = load(Path(args.register_a))
    B = load(Path(args.register_b))
    print("Preparing normalized records...")
    print("Generating and scoring candidates...")
    pred = run_matching(A, B, workers=workers)
    pred.sort()
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for a, b, _ in pred:
            w.writerow([a, b])
    runtime = time.perf_counter() - t0

    print()
    print(f"Matching complete: {len(pred)} pairs")
    print(f"Output: {args.output}")
    print(f"Runtime: {runtime:.2f} seconds")

    key = Path(args.key) if args.key else Path(args.register_a).with_name("sample_key.csv")
    if key.exists():
        print()
        evaluate(pred, key)


if __name__ == "__main__":
    main()