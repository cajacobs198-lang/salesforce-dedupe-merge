# Salesforce account deduplication

Should Stripe and Stripe Payments Europe Ltd share a Salesforce account? The [sample export](data/accounts.csv) gives them the same domain. Their name match scores 100 because every word in the shorter name appears in the longer one. But one record is in the US and the other is in Ireland. A sales team might assign one rep to both while finance needs to bill each entity separately.

This CLI flags that pair for review before either an automatic rule or a language model can recommend merging it. The merge adapter simulates changes locally.

## Try the sample

Use Python 3.11 or newer. Leave `ANTHROPIC_API_KEY` unset to run offline after installation.

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
python -m sfdedupe.cli scan --input data/accounts.csv --auto-threshold 88 --out proposals.csv
python -m sfdedupe.cli merge --proposals proposals.csv
```

Look for these rows in `proposals.csv`.

| Account IDs | Score | Action | Why |
| --- | ---: | --- | --- |
| 002A and 002B | 100 | `auto_merge` | Stripe and Stripe Inc share a domain and both records say US. |
| 002A and 002C | 100 | `escalate` | US and IE conflict. Check the legal entities before merging. |
| 002B and 002C | 100 | `escalate` | The same conflict applies to the second US record. |

A reviewer can check the billing IDs and contracts. If the records represent different subsidiaries, keep both and link them to a common parent in the CRM. The demo leaves that decision to the reviewer.

## How the scan decides

1. **Find candidates.** Compare records that share the first four characters of a normalized name or a domain label. Compare each pair once.
2. **Score similarity.** RapidFuzz’s `token_set_ratio` scores the names. An exact match on the normalized domain adds ten points, capped at 100. Scores below the review band are omitted.
3. **Check country.** If both countries are present and differ, write `escalate` with a `review_reason` and skip the classifier. Supply consistent country codes. The comparison ignores case and surrounding spaces. A blank country supplies no evidence either way.
4. **Decide the remaining pairs.** At or above `--auto-threshold` (default 90), propose `auto_merge`. From `--escalate-threshold` (default 78) up to that cutoff, the optional classifier can propose `llm_merge`. Without a positive verdict, the pair stays in review. A configured classifier receives both records.

## Before using a new export

Use one row per account ID with `id`, `name`, `website` and, where available, `country`. Review overlapping proposals together. Two records with the same country can still represent different companies. The guard checks each pair separately. Regenerate old proposal files to apply the new rule.

The `merge` command previews only `auto_merge` and `llm_merge` rows. With the default mock client, `--apply` records simulated results in `audit.jsonl`. Live Salesforce merges are unimplemented.

[Proposal tests](tests/test_proposals.py) cover the Stripe example and country conflicts in both score bands. For the data modeling question behind this rule, see [Why a Whale Isn’t a Fish, and What That Means for Your Data Model](https://github.com/cajacobs198-lang/Writing/blob/main/why-a-whale-isnt-a-fish-and-what-that-means-for-your-data-model.md).

[MIT license](LICENSE)
