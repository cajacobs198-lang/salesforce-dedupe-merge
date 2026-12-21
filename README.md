# salesforce-dedupe-merge

Review potential duplicate Salesforce accounts in a CSV. Fuzzy matching produces a shortlist, and an optional classifier can evaluate borderline pairs. The merge adapter is a simulation.

## The GTM problem this solves

Duplicate accounts are the silent tax on every Salesforce instance over two years old. Native Salesforce dedupe rules can't handle "Acme, Inc." vs "ACME Inc" vs "Acme Holdings (formerly Acme)" without producing 100 false positives for every real merge. Vendors charge five figures for a tool that does this. The actual algorithm is well-known — normalize, block, score, threshold, escalate the maybes — and this repo implements it cleanly.

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
python -m sfdedupe.cli scan --input data/accounts.csv --auto-threshold 88 --out proposals.csv
# Review proposals.csv, then:
python -m sfdedupe.cli merge --proposals proposals.csv
```

The sample has 17 accounts. With no classifier key, the scan produced 13 proposals. The dry run would merge 12 pairs. Review overlapping pairs before making any changes. Only the mock client implements `merge_accounts`.

## How it works

```mermaid
flowchart LR
    A[Accounts CSV] --> B[Normalize names + domains]
    B --> C[Block by<br/>name prefix or domain root]
    C --> D[Score pairs<br/>rapidfuzz token_set_ratio]
    D --> E{Score >= threshold?}
    E -- yes --> F[Auto-merge proposal]
    E -- maybe --> G[LLM tiebreaker<br/>'are these the same company?']
    G --> F
    E -- no --> H[Discard]
    F --> I[Audit log + CSV]
```

## Design choices

**Blocking is the only thing that makes this scale.** Comparing 100k accounts pairwise is 5 billion pairs. Blocking by `name[:4]` or `root_domain` reduces it to thousands of comparisons per block. The block keys are configurable.

**Scoring is `token_set_ratio` from rapidfuzz.** It handles word reordering, missing punctuation, and common suffixes (`Inc`, `LLC`) better than `ratio` or `partial_ratio` for company-name matching.

**LLM tiebreaker only on the band you can't decide.** Anything above `auto_threshold` is queued for merge. Anything between `escalate_threshold` and `auto_threshold` goes to the LLM with both records' full context. This keeps the bill bounded.

**Audit log.** Mock execution appends the pair of IDs, score, action and simulated response to `audit.jsonl`.

## Layout

```
src/sfdedupe/
  normalize.py    Canonical name + domain normalization
  block.py        Block-key generators
  score.py        Pair scoring with rapidfuzz
  llm.py          Tiebreaker prompt
  sfdc.py         Mock merge client and connection scaffolding
  cli.py          scan, merge
data/
  accounts.csv    17 sample accounts with planted duplicates
```

MIT.
