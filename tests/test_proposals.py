import csv
from pathlib import Path
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from sfdedupe import cli
from sfdedupe.score import PairScore


def scan(source, output):
    result = CliRunner().invoke(cli.cli, ["scan", "--input", str(source), "--out", str(output)])
    assert result.exit_code == 0, result.output
    with output.open(newline="") as stream:
        return list(csv.DictReader(stream))


def test_stripe_subsidiary_is_held_for_review(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sample = Path(__file__).resolve().parents[1] / "data" / "accounts.csv"
    rows = scan(sample, tmp_path / "proposals.csv")
    stripe = {(r["a_id"], r["b_id"]): r for r in rows if r["a_id"].startswith("002")}
    assert stripe["002A", "002B"]["action"] == "auto_merge"
    for us_id in ("002A", "002B"):
        pair = stripe[us_id, "002C"]
        assert float(pair["score"]) == 100
        assert pair["action"] == "escalate"
        assert "US vs IE" in pair["review_reason"]
        assert pair["llm_reason"] == ""


@pytest.mark.parametrize("score", [80, 100])
def test_country_conflict_bypasses_classifier_and_merge(tmp_path, monkeypatch, score):
    classifier = Mock(return_value={"same_company": True})
    monkeypatch.setattr(cli, "tiebreak", classifier)
    pair = PairScore("001", "002", score, False, score)
    monkeypatch.setattr(cli, "score_blocks", lambda records, blocks: [pair])
    source = tmp_path / "accounts.csv"
    source.write_text("id,name,country\n001,Example,NA\n002,Example,US\n")
    output = tmp_path / "proposals.csv"
    row, = scan(source, output)
    assert row["action"] == "escalate"
    assert "NA vs US" in row["review_reason"]
    classifier.assert_not_called()
    result = CliRunner().invoke(cli.cli, ["merge", "--proposals", str(output)])
    assert result.exit_code == 0, result.output
    assert "would merge 0 pairs" in result.output


@pytest.mark.parametrize("other", [{"country": " us "}, {"country": ""}, {}])
def test_no_conflict_keeps_borderline_tiebreaker(monkeypatch, other):
    classifier = Mock(return_value={"same_company": True, "reason": "Same office"})
    monkeypatch.setattr(cli, "tiebreak", classifier)
    pair = PairScore("A", "B", 80, False, 80)
    result = cli._proposal(pair, {"country": "US"}, other, auto_threshold=90)
    assert result["action"] == "llm_merge"
    assert result["llm_reason"] == "Same office"
    assert result["review_reason"] == ""
    classifier.assert_called_once()


def test_repeated_id_cannot_hide_conflicting_country(tmp_path):
    source = tmp_path / "accounts.csv"
    source.write_text("id,name,country\nA,Example,IE\nA,Example,US\nB,Example,US\n")
    output = tmp_path / "proposals.csv"
    result = CliRunner().invoke(cli.cli, ["scan", "--input", str(source), "--out", str(output)])
    assert result.exit_code != 0
    assert "one row per account ID" in result.output
    assert not output.exists()


def test_empty_review_queue_still_has_column_headers(tmp_path):
    source = tmp_path / "accounts.csv"
    source.write_text("id,name\n001,Example\n")
    output = tmp_path / "proposals.csv"
    assert scan(source, output) == []
    result = CliRunner().invoke(cli.cli, ["merge", "--proposals", str(output)])
    assert result.exit_code == 0, result.output
    assert "would merge 0 pairs" in result.output
