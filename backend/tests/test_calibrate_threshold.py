"""The threshold script prints a suggestion without downloading models."""

from pathlib import Path

import pytest

from app.rag.refusal import ThresholdSample
from scripts.calibrate_threshold import load_questions, main


def test_load_questions_rejects_a_row_without_a_bool(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text('{"question": "Rebate?", "answerable": "yes"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="answerable"):
        load_questions(path)


def test_script_prints_a_suggested_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    questions = tmp_path / "questions.jsonl"
    questions.write_text(
        "\n".join(
            [
                '{"question": "What is the solar rebate?", "answerable": true}',
                '{"question": "What is the capital of Australia?", "answerable": false}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    corpus = tmp_path / "handbook.md"
    corpus.write_text(
        "# Rebate\n\nThe city pays a solar rebate of 2400 dollars.\n",
        encoding="utf-8",
    )

    def _scores(
        rows: list[tuple[str, bool]], paths: list[Path]
    ) -> list[ThresholdSample]:
        assert paths == [corpus]
        return [
            ThresholdSample(question, answerable, 0.9 if answerable else 0.1)
            for question, answerable in rows
        ]

    monkeypatch.setattr("scripts.calibrate_threshold.collect_scores", _scores)
    main([str(questions), "--corpus", str(corpus)])
    printed = capsys.readouterr().out
    assert "answerable    n=1 min=0.900" in printed
    assert "unanswerable  n=1 min=0.100" in printed
    assert "suggested_threshold  0.500" in printed
