"""Tests for finding the true answer in eval/live.py. No Docker or AI key needed."""
import json
import os

import pytest

from eval import live


@pytest.fixture
def answer_files(tmp_path, monkeypatch):
    files = [tmp_path / "current.json", tmp_path / "answer.json"]
    monkeypatch.setattr(live, "ANSWER_FILES", files)
    return files


def write(path, fault, modified):
    path.write_text(json.dumps({"fault": fault}), encoding="utf-8")
    os.utime(path, (modified, modified))


def test_new_location_comes_first():
    assert live.ANSWER_FILES[0] == live.ROOT / "eval" / "ground_truth" / "current.json"


@pytest.mark.parametrize("index", [0, 1])
def test_works_with_only_one_location(answer_files, index):
    write(answer_files[index], "a", 100)
    assert live.read_answer() == {"fault": "a"}


def test_old_leftover_answer_is_not_used(answer_files):
    write(answer_files[0], "leftover", 100)
    write(answer_files[1], "latest", 200)
    assert live.read_answer() == {"fault": "latest"}


def test_same_age_uses_the_new_location(answer_files):
    write(answer_files[0], "new place", 100)
    write(answer_files[1], "old place", 100)
    assert live.read_answer() == {"fault": "new place"}


def test_missing_answer_gives_a_clear_error(answer_files):
    with pytest.raises(FileNotFoundError, match="no answer file"):
        live.read_answer()
