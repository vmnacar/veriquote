from typer.testing import CliRunner

from veriquote.cli import app

runner = CliRunner()


def test_version_command():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip()


def test_backends_command_runs():
    result = runner.invoke(app, ["backends", "--ollama-host", "http://127.0.0.1:1"])
    assert result.exit_code == 0
    assert "fuzzy" in result.stdout


def test_check_writes_reports(draft_file, sources_dir, tmp_path):
    out_html = tmp_path / "out" / "report.html"
    out_md = tmp_path / "out" / "report.md"
    out_json = tmp_path / "out" / "report.json"
    result = runner.invoke(
        app,
        [
            "check",
            str(draft_file),
            "-s",
            str(sources_dir),
            "--out",
            str(out_html),
            "--md",
            str(out_md),
            "--json",
            str(out_json),
        ],
    )
    assert result.exit_code == 0, result.output
    assert out_html.is_file() and out_html.read_text(encoding="utf-8")
    assert out_md.is_file()
    assert out_json.is_file()


def test_check_fail_on_red_exit_code(draft_file, sources_dir, tmp_path):
    out_json = tmp_path / "report.json"
    result = runner.invoke(
        app,
        ["check", str(draft_file), "-s", str(sources_dir), "--json", str(out_json), "--fail-on-red"],
    )
    # The fixture draft contains unsupported quotes, so the run signals failure.
    assert result.exit_code == 2


def test_check_missing_draft_errors(sources_dir, tmp_path):
    result = runner.invoke(
        app, ["check", str(tmp_path / "nope.md"), "-s", str(sources_dir)]
    )
    assert result.exit_code != 0


def test_check_stdout_json_when_no_output_file(draft_file, sources_dir):
    result = runner.invoke(app, ["check", str(draft_file), "-s", str(sources_dir)])
    assert result.exit_code == 0
    assert '"summary"' in result.stdout
