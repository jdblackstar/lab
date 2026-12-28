import hashlib
import json
from pathlib import Path

import pytest
from menu_taste.ingest import extract
from menu_taste.ingest.cli import iter_files, main
from menu_taste.schema import load_menus


def _record(menu_id: str) -> dict:
    return {
        "menu_id": menu_id,
        "kind": "event",
        "service": "plated",
        "source": {"sha256": "a" * 64, "media_type": "application/pdf"},
        "sections": [
            {
                "course": "main",
                "items": [{"name": "Halibut", "description": "peas, morels $12"}],
            }
        ],
    }


def _run_twice(tmp_path):
    src = tmp_path / "menus.jsonl"
    src.write_text(json.dumps(_record("m1")) + "\n" + json.dumps(_record("m2")) + "\n")
    out = tmp_path / "out" / "corpus.jsonl"
    for _ in range(2):
        assert main(["run", str(src), "-o", str(out)]) == 0
    return load_menus(out)


def test_canonical_json_records_are_redacted(tmp_path):
    menus = _run_twice(tmp_path)
    assert {m.sections[0].items[0].description for m in menus} == {"peas, morels"}


def test_rerunning_canonical_json_does_not_duplicate_menus(tmp_path):
    menus = _run_twice(tmp_path)
    assert sorted(m.menu_id for m in menus) == ["m1", "m2"]


def test_later_export_replaces_an_earlier_menu_in_input_order(tmp_path):
    first, last = tmp_path / "1.json", tmp_path / "2.json"
    first.write_text(json.dumps([_record("m1"), _record("m2")]))
    correction = _record("m1")
    correction.pop("source")  # The CLI supplies the export's own hash.
    correction["title"] = "Corrected"
    last.write_text(json.dumps(correction))
    out = tmp_path / "private" / "corpus.jsonl"
    for _ in range(2):
        assert main(["run", str(first), str(last), "-o", str(out)]) == 0
        assert [(m.menu_id, m.title) for m in load_menus(out)] == [
            ("m2", None),
            ("m1", "Corrected"),
        ]


def test_relative_walk_skips_private_folders_unless_selected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path("menus")
    for name in ("private", "archive/Private"):
        folder = root / name / "raw"
        folder.mkdir(parents=True)
        (folder / "menu.txt").write_text("Braised leeks")
    (root / "dish.txt").write_text("Halibut")
    assert iter_files(["menus"]) == [root / "dish.txt"]
    assert iter_files(["menus/private/raw"]) == [root / "private/raw/menu.txt"]


def test_interrupted_forced_batch_keeps_finished_and_prior_menus(tmp_path, monkeypatch):
    import anthropic

    first, last = tmp_path / "a.txt", tmp_path / "b.txt"
    first.write_text("Halibut")
    last.write_text("Risotto")
    out = tmp_path / "private" / "corpus.jsonl"
    out.parent.mkdir()
    prior = _record("prior")
    prior["source"]["sha256"] = hashlib.sha256(last.read_bytes()).hexdigest()
    out.write_text(json.dumps(prior) + "\n")

    def interrupted(docs, *, on_results, **kwargs):
        body = _record("new")
        del body["menu_id"], body["source"]
        on_results({docs[0].sha256: extract.ExtractionResult(menus=[body])})
        raise TimeoutError("poll timed out")

    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: None)
    monkeypatch.setattr(extract, "extract_menus_batch", interrupted)
    monkeypatch.setattr(
        extract, "extract_menus", lambda *a, **kw: pytest.fail("streamed")
    )
    args = ["run", str(first), str(last), "-o", str(out), "--batch", "--force"]
    assert main(args) == 1
    sha = hashlib.sha256(first.read_bytes()).hexdigest()
    assert [m.menu_id for m in load_menus(out)] == ["prior", f"{sha[:12]}-0"]
    assert (out.parent / ".extract-cache" / f"{sha}.json").exists()
    review = out.with_suffix(".review.md").read_text()
    assert "b.txt" in review and "poll timed out" in review and "a.txt" not in review


def test_symlinks_inside_a_menus_folder_are_not_loaded(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("private key")
    menus = tmp_path / "menus"
    menus.mkdir()
    (menus / "real.txt").write_text("Halibut, peas")
    (menus / "menu.txt").symlink_to(secret)
    (menus / "linked_dir").symlink_to(tmp_path, target_is_directory=True)
    assert iter_files([str(menus)]) == [menus / "real.txt"]


def test_rerun_keeps_extractor_notes_for_documents_it_skips(tmp_path):
    src = tmp_path / "menu.txt"
    src.write_text("Halibut, peas")
    export = tmp_path / "menu.json"
    export.write_text(json.dumps(_record("export")))
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    out = tmp_path / "out" / "corpus.jsonl"
    record = _record("m1")
    record["source"]["sha256"] = sha
    out.parent.mkdir()
    out.write_text(json.dumps(record) + "\n")
    cache = out.parent / ".extract-cache" / f"{sha}.json"
    cache.parent.mkdir()
    cache.write_text(json.dumps({"menus": [], "document_notes": ["page 2 illegible"]}))

    args = ["run", str(export), str(src), "-o", str(out)]
    assert main(args) == 0
    assert [m.menu_id for m in load_menus(out)] == ["export", "m1"]
    first_run = out.read_bytes()
    assert main(args) == 0
    assert out.read_bytes() == first_run
    assert "page 2 illegible" in out.with_suffix(".review.md").read_text()


def test_an_unreadable_file_is_skipped_not_fatal(tmp_path, monkeypatch):
    from menu_taste.ingest.cli import load_docs

    menus = tmp_path / "menus"
    menus.mkdir()
    (menus / "good.txt").write_text("Halibut, peas")
    (menus / "bad.txt").write_text("Lemon tart")
    read_bytes = Path.read_bytes

    def fail_on_bad(self):
        if self.name == "bad.txt":
            raise PermissionError("Permission denied")
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", fail_on_bad)
    docs = load_docs([str(menus)])
    assert {Path(d.path).name: d.error for d in docs} == {
        "bad.txt": "Permission denied",
        "good.txt": None,
    }
