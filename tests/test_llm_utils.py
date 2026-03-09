import pytest

from tau2.data_model.message import (
    AssistantMessage,
    Message,
    SystemMessage,
    ToolMessage,
    UserMessage,
)
from tau2.environment.tool import Tool, as_tool
from tau2.utils import llm_utils
from tau2.utils.llm_utils import generate


@pytest.fixture
def model() -> str:
    return "gpt-4o-mini"


@pytest.fixture
def messages() -> list[Message]:
    messages = [
        SystemMessage(role="system", content="You are a helpful assistant."),
        UserMessage(role="user", content="What is the capital of the moon?"),
    ]
    return messages


@pytest.fixture
def tool() -> Tool:
    def calculate_square(x: int) -> int:
        """Calculate the square of a number.
            Args:
            x (int): The number to calculate the square of.
        Returns:
            int: The square of the number.
        """
        return x * x

    return as_tool(calculate_square)


@pytest.fixture
def tool_call_messages() -> list[Message]:
    messages = [
        SystemMessage(role="system", content="You are a helpful assistant."),
        UserMessage(
            role="user",
            content="What is the square of 5? Just give me the number, no explanation.",
        ),
    ]
    return messages


def test_generate_no_tool_call(model: str, messages: list[Message]):
    response = generate(model, messages)
    assert isinstance(response, AssistantMessage)
    assert response.content is not None


def test_generate_tool_call(model: str, tool_call_messages: list[Message], tool: Tool):
    response = generate(model, tool_call_messages, tools=[tool])
    assert isinstance(response, AssistantMessage)
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "calculate_square"
    assert response.tool_calls[0].arguments == {"x": 5}
    follow_up_messages = [
        response,
        ToolMessage(role="tool", id=response.tool_calls[0].id, content="25"),
    ]
    response = generate(
        model,
        tool_call_messages + follow_up_messages,
        tools=[tool],
    )
    assert isinstance(response, AssistantMessage)
    assert response.tool_calls is None
    assert response.content == "25"


class _FakeUsage:
    completion_tokens = 3
    prompt_tokens = 5


class _FakeCompletionMessage:
    def __init__(self, content: str):
        self.role = "assistant"
        self.content = content
        self.tool_calls = []


class _FakeChoice:
    def __init__(self, content: str):
        self.finish_reason = "stop"
        self.message = _FakeCompletionMessage(content)

    def to_dict(self) -> dict:
        return {
            "finish_reason": self.finish_reason,
            "message": {
                "role": self.message.role,
                "content": self.message.content,
                "tool_calls": self.message.tool_calls,
            },
        }


class _FakeResponse:
    def __init__(self, model: str, content: str = "ok"):
        self.model = model
        self.usage = _FakeUsage()
        self.choices = [_FakeChoice(content)]

    def get(self, key: str):
        return getattr(self, key, None)


def test_generate_routes_openai_models_to_responses(
    messages: list[Message], monkeypatch: pytest.MonkeyPatch
):
    captured: dict = {}

    def fake_openai_response(*, model: str, **kwargs: dict) -> AssistantMessage:
        captured["model"] = model
        captured["kwargs"] = kwargs
        return AssistantMessage(role="assistant", content="ok")

    monkeypatch.setattr(
        llm_utils, "_generate_openai_responses_message", fake_openai_response
    )

    response = generate("openai/gpt-5.4", messages, reasoning_effort="medium")

    assert isinstance(response, AssistantMessage)
    assert captured["model"] == "openai/responses/gpt-5.4"


def test_generate_keeps_non_openai_provider_models_unmodified(
    messages: list[Message], monkeypatch: pytest.MonkeyPatch
):
    captured: dict = {}

    def fake_completion(*, model: str, **_: dict) -> _FakeResponse:
        captured["model"] = model
        return _FakeResponse(model=model)

    monkeypatch.setattr(llm_utils, "completion", fake_completion)
    monkeypatch.setattr(llm_utils, "completion_cost", lambda completion_response: 0.1)

    response = generate(
        "gpt-4.1",
        messages,
        custom_llm_provider="litellm_proxy",
    )

    assert isinstance(response, AssistantMessage)
    assert captured["model"] == "gpt-4.1"


def test_generate_converts_openai_tools_to_responses_format(
    messages: list[Message],
    tool: Tool,
    monkeypatch: pytest.MonkeyPatch,
):
    captured: dict = {}

    def fake_openai_response(
        *, model: str, tools: list[dict] | None = None, **_: dict
    ) -> AssistantMessage:
        captured["model"] = model
        captured["tools"] = tools
        return AssistantMessage(role="assistant", content="ok")

    monkeypatch.setattr(
        llm_utils, "_generate_openai_responses_message", fake_openai_response
    )

    response = generate("openai/gpt-5.4", messages, tools=[tool])

    assert isinstance(response, AssistantMessage)
    assert captured["model"] == "openai/responses/gpt-5.4"
    assert captured["tools"] == [
        {
            "type": "function",
            "name": "calculate_square",
            "description": tool.openai_schema["function"]["description"],
            "parameters": tool.openai_schema["function"]["parameters"],
            "strict": False,
        }
    ]
