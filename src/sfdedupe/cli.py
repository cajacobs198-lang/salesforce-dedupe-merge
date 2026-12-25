import json
import pandas as pd
import click
from .block import build_blocks
from .score import PairScore, score_blocks
from .llm import tiebreak
from .sfdc import get_client


@click.group()
def cli():
    pass


def _proposal(pair: PairScore, a: dict, b: dict, auto_threshold: int) -> dict:
    """Keep possible subsidiaries out of both automatic and classifier-based merges."""
    left = (a.get("country") or "").strip().upper()
    right = (b.get("country") or "").strip().upper()
    result = {**vars(pair), "action": "escalate", "llm_reason": "", "review_reason": ""}
    if left and right and left != right:
        result["review_reason"] = f"Country conflict ({left} vs {right}). Check legal entities."
    elif pair.score >= auto_threshold:
        result["action"] = "auto_merge"
    else:
        verdict = tiebreak(a, b)
        if verdict and verdict.get("same_company") is True:
            result["action"] = "llm_merge"
        result["llm_reason"] = (verdict or {}).get("reason", "no LLM")
    return result


@cli.command()
@click.option("--input", "input_path", required=True, type=click.Path(exists=True))
@click.option("--auto-threshold", default=90, show_default=True)
@click.option("--escalate-threshold", default=78, show_default=True)
@click.option("--out", "out_path", default="proposals.csv", show_default=True)
def scan(input_path: str, auto_threshold: int, escalate_threshold: int, out_path: str):
    """Find duplicate proposals; write CSV. Does not modify Salesforce."""
    # Preserve leading zeroes and country codes such as NA (Namibia).
    df = pd.read_csv(input_path, dtype={"id": str, "country": str}, keep_default_na=False)
    records = df.to_dict(orient="records")
    by_id = {record["id"]: record for record in records}
    if len(by_id) != len(records):
        raise click.ClickException("Expected one row per account ID.")
    blocks = build_blocks(records)
    pairs = score_blocks(records, blocks)
    proposals = [
        _proposal(p, by_id[p.a_id], by_id[p.b_id], auto_threshold)
        for p in pairs if p.score >= min(auto_threshold, escalate_threshold)
    ]
    columns = [*PairScore.__annotations__, "action", "llm_reason", "review_reason"]
    pd.DataFrame(proposals, columns=columns).to_csv(out_path, index=False)
    click.echo(f"wrote {len(proposals)} proposals to {out_path}")


@cli.command()
@click.option("--proposals", "proposals_path", required=True, type=click.Path(exists=True))
@click.option("--apply", is_flag=True, help="Run the merge adapter (mock by default)")
def merge(proposals_path: str, apply: bool):
    df = pd.read_csv(proposals_path, dtype={"a_id": str, "b_id": str}, keep_default_na=False)
    auto = df[df["action"].isin(["auto_merge", "llm_merge"])]
    if not apply:
        click.echo(f"would merge {len(auto)} pairs (dry run; pass --apply to execute)")
        return
    client = get_client()
    audit = []
    for _, row in auto.iterrows():
        result = client.merge_accounts(master_id=row["a_id"], duplicate_ids=[row["b_id"]])
        audit.append({"pair": [row["a_id"], row["b_id"]], "score": int(row["score"]),
                      "action": row["action"], "sfdc": result})
    with open("audit.jsonl", "a") as f:
        for a in audit:
            f.write(json.dumps(a) + "\n")
    click.echo(f"merged {len(audit)} pairs; audit log appended to audit.jsonl")


if __name__ == "__main__":
    cli()
