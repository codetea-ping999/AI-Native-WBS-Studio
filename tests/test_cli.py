from pathlib import Path

from planlint.cli import main


def test_cli_success_paths(capsys, tmp_path: Path, sample_wbs: str) -> None:
    source = tmp_path / "wbs.md"
    source.write_text(sample_wbs, encoding="utf-8")

    assert main(["lint", str(source)]) == 0
    assert "PASS" in capsys.readouterr().out

    assert main(["summary", str(source), "--json"]) == 0
    assert '"task_count": 9' in capsys.readouterr().out

    assert main(["review", str(source), "--json"]) == 0
    assert '"provider": "mock"' in capsys.readouterr().out

    output = tmp_path / "wbs.csv"
    assert main(["export", str(source), "--format", "csv", "--output", str(output)]) == 0
    assert output.read_text(encoding="utf-8").startswith("id,feature,phase,task")


def test_cli_returns_expected_error_codes(capsys, tmp_path: Path, sample_wbs: str) -> None:
    source = tmp_path / "invalid.md"
    source.write_text(sample_wbs.replace("| T-002 |", "| T-001 |", 1), encoding="utf-8")

    assert main(["lint", str(source)]) == 1
    assert "FAIL" in capsys.readouterr().out

    assert main(["summary", str(source)]) == 1
    assert "Cannot summarize invalid WBS" in capsys.readouterr().err

    assert main(["lint", str(tmp_path / "missing.md")]) == 2
    assert "planlint:" in capsys.readouterr().err
