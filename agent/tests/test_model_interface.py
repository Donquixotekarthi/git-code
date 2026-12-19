import pytest

from agent.interfaces.model_interface import MockModel, ModelInterface


def test_mock_model_implements_interface():
    assert isinstance(MockModel(), ModelInterface)


def test_model_generates_response():
    response = MockModel().generate("Explain Python functions.")
    assert response.success is True
    assert response.model_name == "git-code-mock-v0.1"
    assert "Python functions" in response.content


def test_empty_prompt_is_rejected():
    with pytest.raises(ValueError):
        MockModel().generate("")


def test_whitespace_prompt_is_rejected():
    with pytest.raises(ValueError):
        MockModel().generate("   ")
