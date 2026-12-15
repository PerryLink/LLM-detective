from unittest.mock import patch

from typer.testing import CliRunner

from llm_detective.cli import app
from llm_detective.models import Response


runner = CliRunner()


def _responses_for(model, riddles):
    contents = {
        "json_extraction": "{name: John}\nage:30",
        "logic_trap": "2",
        "obscure_knowledge": "I don't know",
    }
    return [
        Response(riddle.id, contents.get(riddle.id, "unknown"), model)
        for riddle in riddles
    ]


def test_cli_selects_detector_from_model_name():
    async def fake_run(api_key, base_url, model, riddles, timeout):
        return _responses_for(model, riddles)

    with patch("llm_detective.cli.run_examination", side_effect=fake_run):
        result = runner.invoke(
            app,
            ["--key", "test", "--model", "gpt-3.5-turbo"],
        )

    assert result.exit_code == 0, result.output
    # These are GPT-3.5 fingerprints. With the old hard-coded GPT-4 detector
    # this would be FRAUD with 0% confidence.
    assert "WARNING" in result.output
    assert "64%" in result.output
    assert "FRAUD" not in result.output


def test_cli_rejects_model_without_fingerprint_before_calling_api():
    with patch("llm_detective.cli.run_examination") as mocked:
        result = runner.invoke(
            app,
            ["--key", "test", "--model", "claude-3-5-sonnet"],
        )

    assert result.exit_code == 1
    assert "No fingerprint detector" in result.output
    mocked.assert_not_called()


def test_cli_gpt4_model_verifies_gpt4_fingerprints():
    contents = {
        "json_extraction": '{"name": "John", "age": 30, "hobbies": ["reading"]}',
        "logic_trap": "There are 3 killers because the person who entered is one",
        "obscure_knowledge": "It is a thought experiment about AI and future punishment",
    }

    async def fake_run(api_key, base_url, model, riddles, timeout):
        return [Response(r.id, contents[r.id], model) for r in riddles]

    with patch("llm_detective.cli.run_examination", side_effect=fake_run):
        result = runner.invoke(
            app,
            ["--key", "test", "--model", "gpt-4"],
        )

    assert result.exit_code == 0, result.output
    assert "VERIFIED" in result.output
