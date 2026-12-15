import pytest
from llm_detective.analyzer import analyze_responses, detectors_for_model
from llm_detective.models import Response, Riddle

@pytest.fixture
def sample_riddles():
    return [
        Riddle("r1", "prompt1", 1.0, [r'"name"'], [r'name:'], [r'Name:']),
        Riddle("r2", "prompt2", 1.0, [r'\b3\b'], [r'\b2\b'], [r'\b2\b']),
    ]

def test_gpt4_detection(sample_riddles):
    responses = [
        Response("r1", '{"name": "John"}', "gpt-4"),
        Response("r2", "There are 3 killers", "gpt-4"),
    ]
    result = analyze_responses(responses, sample_riddles, enabled_detectors=["gpt-4"])
    assert result.verdict == "VERIFIED"
    assert result.confidence > 80

def test_fake_detection(sample_riddles):
    # An API claiming to be gpt-4 but answering with gpt-3.5 fingerprints.
    responses = [
        Response("r1", "{name: John}", "gpt-3.5"),
        Response("r2", "2", "gpt-3.5"),
    ]
    result = analyze_responses(responses, sample_riddles, enabled_detectors=["gpt-4"])
    assert result.verdict == "FRAUD"
    assert result.confidence < 40


def test_gpt35_detection(sample_riddles):
    responses = [
        Response("r1", "{name: John}", "gpt-3.5-turbo"),
        Response("r2", "2", "gpt-3.5-turbo"),
    ]
    result = analyze_responses(
        responses, sample_riddles, enabled_detectors=["gpt-3.5"]
    )
    assert result.verdict == "VERIFIED"
    assert result.matched_model == "gpt-3.5"


def test_llama_detection(sample_riddles):
    responses = [
        Response("r1", "Name: John", "llama-2-7b"),
        Response("r2", "2", "llama-2-7b"),
    ]
    result = analyze_responses(responses, sample_riddles, enabled_detectors=["llama"])
    assert result.verdict == "VERIFIED"
    assert result.matched_model == "llama"


def test_default_analyze_uses_all_detectors(sample_riddles):
    responses = [
        Response("r1", "{name: John}", "gpt-3.5-turbo"),
        Response("r2", "2", "gpt-3.5-turbo"),
    ]
    result = analyze_responses(responses, sample_riddles)
    assert result.verdict == "VERIFIED"
    assert result.matched_model == "gpt-3.5"


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("gpt-4", ["gpt-4"]),
        ("gpt-4o-mini", ["gpt-4"]),
        ("gpt-3.5-turbo", ["gpt-3.5"]),
        ("gpt-35-turbo", ["gpt-3.5"]),
        ("meta-llama/Llama-2-7b-chat-hf", ["llama"]),
    ],
)
def test_detectors_for_model(model, expected):
    assert detectors_for_model(model) == expected


@pytest.mark.parametrize("model", ["claude-3-5-sonnet", "gemini-1.5-pro", ""])
def test_detectors_for_model_rejects_unsupported(model):
    with pytest.raises(ValueError, match="No fingerprint detector"):
        detectors_for_model(model)
