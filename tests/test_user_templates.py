"""User templates should work across commands without changing the defaults."""

import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from lumpy_log import cli, core
from lumpy_log.utils import _get_templates_dir


@pytest.fixture
def run_cli(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def run(*args, expected=0):
        monkeypatch.setattr(sys, "argv", ["lumpy-log", *args])
        with pytest.raises(SystemExit) as result:
            cli.main()
        assert (result.value.code or 0) == expected

    return run


def test_init_templates_preserves_edits(run_cli):
    folder = Path("my templates")
    run_cli("init-templates", str(folder))
    for source in Path(_get_templates_dir()).glob("*.md"):
        assert (folder / source.name).read_bytes() == source.read_bytes()

    journal = folder / "journal-entry.md"
    journal.write_text("# My journal", encoding="utf-8")
    run_cli("init-templates", str(folder))
    assert journal.read_text(encoding="utf-8") == "# My journal"


def test_partial_override_and_default_on_next_invocation(run_cli):
    folder = Path("templates")
    folder.mkdir()
    (folder / "journal-entry.md").write_text("# Notes on {{ title }}", encoding="utf-8")
    run_cli("journal", "--templates-dir", "templates", "-t", "Design", "-f", "one.md")
    journal = Path("devlog/journal")
    assert (journal / "one.md").read_text(encoding="utf-8").strip() == "# Notes on Design"
    assert "journal/one.md" in Path("devlog/index.md").read_text(encoding="utf-8")

    run_cli("journal", "-t", "Design", "-f", "two.md")
    assert (journal / "two.md").read_text(encoding="utf-8").startswith("## Design")


def test_custom_test_report_and_index(run_cli):
    folder = Path("templates")
    folder.mkdir()
    (folder / "test_results.md").write_text("Passed {{ tests_passed }}", encoding="utf-8")
    (folder / "obsidian_index.md").write_text("Reports {{ total_tests }}", encoding="utf-8")
    Path("results.tap").write_text("1..1\nok 1 - sample\n", encoding="utf-8")
    run_cli("test", "--input", "results.tap", "--templates-dir", "templates")
    report, = Path("devlog/test_results").glob("*.md")
    assert report.read_text(encoding="utf-8").strip() == "Passed 1"
    index = Path("devlog/index.md")
    assert index.read_text(encoding="utf-8").strip() == "Reports 1"

    (folder / "obsidian_index.md").write_text("Items {{ total_items }}", encoding="utf-8")
    run_cli("rebuild", "--templates-dir", "templates")
    assert index.read_text(encoding="utf-8").strip() == "Items 1"


def test_changes_uses_custom_commit_and_file_templates(run_cli, monkeypatch):
    folder = Path("templates")
    folder.mkdir()
    (folder / "commit_entry.md").write_text("Message {{ msg }}", encoding="utf-8")
    (folder / "modified_files.md").write_text("File {{ filename }}", encoding="utf-8")
    change = SimpleNamespace(
        filename="demo.py", change_type=SimpleNamespace(name="ADD"), source_code="print(1)"
    )
    commit = SimpleNamespace(
        in_main_branch=True, msg="First", hash="abcdef0",
        author=SimpleNamespace(name="Tester"), author_date=datetime.now(),
        modified_files=[change],
    )
    repository = SimpleNamespace(traverse_commits=lambda: [commit])
    monkeypatch.setattr(core, "Repository", lambda repo: repository)
    run_cli("--templates-dir", "templates")
    log, = Path("devlog/change_logs").glob("*.md")
    assert log.read_text(encoding="utf-8").strip() == "Message First\n\nFile demo.py"


def test_missing_directory_is_reported_before_writing(run_cli, capsys):
    run_cli("journal", "--templates-dir", "missing", expected=2)
    assert "not a directory" in capsys.readouterr().err
    assert not Path("devlog").exists()


def test_bad_index_is_checked_before_writing_only_when_needed(run_cli, capsys):
    folder = Path("templates")
    folder.mkdir()
    (folder / "obsidian_index.md").write_text("{{ broken", encoding="utf-8")
    args = ["journal", "--templates-dir", "templates", "-f", "notes.md"]
    run_cli(*args, expected=2)
    journal = Path("devlog/journal/notes.md")
    assert not journal.exists()
    assert "obsidian_index.md" in capsys.readouterr().err

    run_cli(*args, "--output-format", "devlog")
    assert journal.exists()


def test_invalid_template_encoding_has_no_traceback(run_cli, capsys):
    folder = Path("templates")
    folder.mkdir()
    (folder / "journal-entry.md").write_bytes(b"\xff")
    run_cli("journal", "--templates-dir", "templates", expected=2)
    assert "utf-8" in capsys.readouterr().err
