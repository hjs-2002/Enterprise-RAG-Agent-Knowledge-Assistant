from app.agent.tools import calculator


def test_calculator_allows_basic_math():
    result = calculator("(2 + 3) * 4 / 2")

    assert result["ok"] is True
    assert result["result"] == 10


def test_calculator_rejects_malicious_expression():
    result = calculator("__import__('os').system('echo bad')")

    assert result["ok"] is False
