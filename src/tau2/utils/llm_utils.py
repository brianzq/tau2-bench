import json
import re
from typing import Any, Optional

import litellm
from litellm import completion, completion_cost
from litellm.caching.caching import Cache
from litellm.main import Usage
from litellm.utils import get_llm_provider
from loguru import logger
from openai import OpenAI

from tau2.config import (
    DEFAULT_LLM_CACHE_TYPE,
    DEFAULT_MAX_RETRIES,
    LLM_CACHE_ENABLED,
    REDIS_CACHE_TTL,
    REDIS_CACHE_VERSION,
    REDIS_HOST,
    REDIS_PASSWORD,
    REDIS_PORT,
    REDIS_PREFIX,
    USE_LANGFUSE,
)
from tau2.data_model.message import (
    AssistantMessage,
    Message,
    SystemMessage,
    ToolCall,
    ToolMessage,
    UserMessage,
)
from tau2.environment.tool import Tool

# litellm._turn_on_debug()

if USE_LANGFUSE:
    # set callbacks
    litellm.success_callback = ["langfuse"]
    litellm.failure_callback = ["langfuse"]

litellm.drop_params = True

if LLM_CACHE_ENABLED:
    if DEFAULT_LLM_CACHE_TYPE == "redis":
        logger.info(f"LiteLLM: Using Redis cache at {REDIS_HOST}:{REDIS_PORT}")
        litellm.cache = Cache(
            type=DEFAULT_LLM_CACHE_TYPE,
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            namespace=f"{REDIS_PREFIX}:{REDIS_CACHE_VERSION}:litellm",
            ttl=REDIS_CACHE_TTL,
        )
    elif DEFAULT_LLM_CACHE_TYPE == "local":
        logger.info("LiteLLM: Using local cache")
        litellm.cache = Cache(
            type="local",
            ttl=REDIS_CACHE_TTL,
        )
    else:
        raise ValueError(
            f"Invalid cache type: {DEFAULT_LLM_CACHE_TYPE}. Should be 'redis' or 'local'"
        )
    litellm.enable_cache()
else:
    logger.info("LiteLLM: Cache is disabled")
    litellm.disable_cache()


ALLOW_SONNET_THINKING = False

if not ALLOW_SONNET_THINKING:
    logger.warning("Sonnet thinking is disabled")


def _parse_ft_model_name(model: str) -> str:
    """
    Parse the ft model name from the litellm model name.
    e.g: "ft:gpt-4.1-mini-2025-04-14:sierra::BSQA2TFg" -> "gpt-4.1-mini-2025-04-14"
    """
    pattern = r"ft:(?P<model>[^:]+):(?P<provider>\w+)::(?P<id>\w+)"
    match = re.match(pattern, model)
    if match:
        return match.group("model")
    else:
        return model


def _get_response_field(response: Any, field: str) -> Any:
    if isinstance(response, dict):
        return response.get(field)

    getter = getattr(response, "get", None)
    if callable(getter):
        value = getter(field)
        if value is not None:
            return value

    return getattr(response, field, None)


def get_response_cost(response: Any) -> float:
    """
    Get the cost of the response from the litellm completion.
    """
    model = _get_response_field(response, "model")
    if isinstance(model, str):
        normalized_model = _parse_ft_model_name(model)
        if isinstance(response, dict):
            response = {**response, "model": normalized_model}
        else:
            response.model = normalized_model
    try:
        cost = completion_cost(completion_response=response)
    except Exception as e:
        logger.error(e)
        return 0.0
    return cost


def get_response_usage(response: Any) -> Optional[dict]:
    usage: Optional[Usage] = _get_response_field(response, "usage")
    if usage is None:
        return None
    if isinstance(usage, dict):
        if "completion_tokens" in usage and "prompt_tokens" in usage:
            return {
                "completion_tokens": usage["completion_tokens"],
                "prompt_tokens": usage["prompt_tokens"],
            }
        if "output_tokens" in usage and "input_tokens" in usage:
            return {
                "completion_tokens": usage["output_tokens"],
                "prompt_tokens": usage["input_tokens"],
            }
    if hasattr(usage, "completion_tokens") and hasattr(usage, "prompt_tokens"):
        return {
            "completion_tokens": usage.completion_tokens,
            "prompt_tokens": usage.prompt_tokens,
        }
    if hasattr(usage, "output_tokens") and hasattr(usage, "input_tokens"):
        return {
            "completion_tokens": usage.output_tokens,
            "prompt_tokens": usage.input_tokens,
        }
    return None


def to_tau2_messages(
    messages: list[dict], ignore_roles: set[str] = set()
) -> list[Message]:
    """
    Convert a list of messages from a dictionary to a list of Tau2 messages.
    """
    tau2_messages = []
    for message in messages:
        role = message["role"]
        if role in ignore_roles:
            continue
        if role == "user":
            tau2_messages.append(UserMessage(**message))
        elif role == "assistant":
            tau2_messages.append(AssistantMessage(**message))
        elif role == "tool":
            tau2_messages.append(ToolMessage(**message))
        elif role == "system":
            tau2_messages.append(SystemMessage(**message))
        else:
            raise ValueError(f"Unknown message type: {role}")
    return tau2_messages


def to_litellm_messages(messages: list[Message]) -> list[dict]:
    """
    Convert a list of Tau2 messages to a list of litellm messages.
    """
    litellm_messages = []
    for message in messages:
        if isinstance(message, UserMessage):
            litellm_messages.append({"role": "user", "content": message.content})
        elif isinstance(message, AssistantMessage):
            tool_calls = None
            if message.is_tool_call():
                tool_calls = [
                    {
                        "id": tc.id,
                        "name": tc.name,
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                        "type": "function",
                    }
                    for tc in message.tool_calls
                ]
            litellm_messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": tool_calls,
                }
            )
        elif isinstance(message, ToolMessage):
            litellm_messages.append(
                {
                    "role": "tool",
                    "content": message.content,
                    "tool_call_id": message.id,
                }
            )
        elif isinstance(message, SystemMessage):
            litellm_messages.append({"role": "system", "content": message.content})
    return litellm_messages


def _normalize_completion_model(model: str, **kwargs: Any) -> str:
    """
    Route OpenAI chat-completion calls through LiteLLM's Responses bridge.
    """
    try:
        resolved_model, provider, _, _ = get_llm_provider(
            model=model,
            custom_llm_provider=kwargs.get("custom_llm_provider"),
            api_base=kwargs.get("base_url") or kwargs.get("api_base"),
            api_key=kwargs.get("api_key"),
        )
    except Exception:
        return model

    if provider != "openai":
        return model

    if resolved_model.startswith("responses/"):
        return model

    # Keep GPT-4.1 on chat completions by default to match peaval tau2 user simulation.
    if resolved_model.startswith("gpt-4.1") and kwargs.get("reasoning_effort") is None:
        return model

    return f"openai/responses/{resolved_model}"


def _normalize_tools_for_completion(
    tools: Optional[list[dict]], model: str
) -> Optional[list[dict]]:
    """
    Convert chat-completions function tools to Responses API function tools.
    """
    if tools is None or not model.startswith("openai/responses/"):
        return tools

    normalized_tools: list[dict] = []
    for tool in tools:
        function = tool.get("function")
        if tool.get("type") != "function" or not isinstance(function, dict):
            normalized_tools.append(tool)
            continue

        normalized_tool = {
            "type": "function",
            "name": function["name"],
            "parameters": function.get("parameters"),
            "strict": function.get("strict", False),
        }
        if function.get("description") is not None:
            normalized_tool["description"] = function["description"]
        normalized_tools.append(normalized_tool)

    return normalized_tools


def _to_openai_responses_input(messages: list[Message]) -> tuple[list[dict], Optional[str]]:
    input_items: list[dict] = []
    system_instructions: list[str] = []

    for message in messages:
        if isinstance(message, SystemMessage):
            if message.content:
                system_instructions.append(message.content)
        elif isinstance(message, UserMessage):
            input_items.append(
                {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": message.content}],
                }
            )
        elif isinstance(message, AssistantMessage):
            if message.is_tool_call():
                for tool_call in message.tool_calls or []:
                    input_items.append(
                        {
                            "type": "function_call",
                            "call_id": tool_call.id,
                            "name": tool_call.name,
                            "arguments": json.dumps(tool_call.arguments),
                        }
                    )
            elif message.content is not None:
                input_items.append(
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": message.content}],
                    }
                )
        elif isinstance(message, ToolMessage):
            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": message.id,
                    "output": message.content,
                }
            )

    instructions = "\n\n".join(system_instructions) or None
    return input_items, instructions


def _get_openai_response_id(message: Message) -> Optional[str]:
    raw_data = getattr(message, "raw_data", None)
    if not isinstance(raw_data, dict):
        return None

    response_id = raw_data.get("id")
    if not isinstance(response_id, str) or not response_id.startswith("resp_"):
        return None

    response_object = raw_data.get("object")
    if response_object is not None and response_object != "response":
        return None

    return response_id


def _find_previous_openai_response(
    messages: list[Message],
) -> tuple[Optional[str], Optional[int]]:
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if not isinstance(message, AssistantMessage):
            continue
        response_id = _get_openai_response_id(message)
        if response_id is not None:
            return response_id, index
    return None, None


def _map_reasoning_effort_to_responses(
    reasoning_effort: Optional[str],
) -> Optional[dict]:
    if reasoning_effort is None:
        return None

    return {
        "effort": reasoning_effort,
        "summary": "auto" if reasoning_effort != "high" else "detailed",
    }


def _response_has_length_finish(raw_response: dict) -> bool:
    incomplete_details = raw_response.get("incomplete_details")
    if not isinstance(incomplete_details, dict):
        return False
    return incomplete_details.get("reason") == "max_output_tokens"


def _parse_openai_responses_message(raw_response: dict) -> AssistantMessage:
    if _response_has_length_finish(raw_response):
        logger.warning("Output might be incomplete due to token limit!")

    content_parts: list[str] = []
    tool_calls: list[ToolCall] = []
    for item in raw_response.get("output", []):
        if item.get("type") == "message" and item.get("role") == "assistant":
            text = "".join(
                part.get("text", "")
                for part in item.get("content", [])
                if part.get("type") == "output_text"
            )
            if text:
                content_parts.append(text)
        elif item.get("type") == "function_call":
            tool_calls.append(
                ToolCall(
                    id=item.get("call_id") or item["id"],
                    name=item["name"],
                    arguments=json.loads(item["arguments"]),
                )
            )

    return AssistantMessage(
        role="assistant",
        content="".join(content_parts) or None,
        tool_calls=tool_calls or None,
        cost=get_response_cost(raw_response),
        usage=get_response_usage(raw_response),
        raw_data=raw_response,
    )


def _generate_openai_responses_message(
    model: str,
    messages: list[Message],
    tools: Optional[list[dict]] = None,
    tool_choice: Optional[str] = None,
    **kwargs: Any,
) -> AssistantMessage:
    client_kwargs: dict[str, Any] = {}
    if kwargs.get("api_key") is not None:
        client_kwargs["api_key"] = kwargs["api_key"]
    if kwargs.get("base_url") or kwargs.get("api_base"):
        client_kwargs["base_url"] = kwargs.get("base_url") or kwargs.get("api_base")
    if kwargs.get("num_retries") is not None:
        client_kwargs["max_retries"] = kwargs["num_retries"]

    client = OpenAI(**client_kwargs)
    request_messages = messages
    previous_response_id = kwargs.get("previous_response_id")
    if previous_response_id is None:
        previous_response_id, previous_response_index = _find_previous_openai_response(
            messages
        )
        if previous_response_index is not None and previous_response_index < len(
            messages
        ) - 1:
            request_messages = messages[previous_response_index + 1 :]

    input_items, _ = _to_openai_responses_input(request_messages)
    _, instructions = _to_openai_responses_input(messages)
    store = kwargs.get("store")
    request_kwargs: dict[str, Any] = {
        "model": model.removeprefix("openai/responses/"),
        "input": input_items,
        "store": True if store is None else store,
    }

    if instructions is not None:
        request_kwargs["instructions"] = instructions
    if tools is not None:
        request_kwargs["tools"] = tools
    if tool_choice is not None:
        request_kwargs["tool_choice"] = tool_choice

    optional_params = {
        "temperature": kwargs.get("temperature"),
        "top_p": kwargs.get("top_p"),
        "user": kwargs.get("user"),
        "parallel_tool_calls": kwargs.get("parallel_tool_calls"),
        "metadata": kwargs.get("metadata"),
        "previous_response_id": previous_response_id,
        "extra_headers": kwargs.get("extra_headers"),
        "timeout": kwargs.get("timeout"),
    }
    for key, value in optional_params.items():
        if value is not None:
            request_kwargs[key] = value

    max_output_tokens = kwargs.get("max_completion_tokens") or kwargs.get("max_tokens")
    if max_output_tokens is not None:
        request_kwargs["max_output_tokens"] = max_output_tokens

    reasoning = _map_reasoning_effort_to_responses(kwargs.get("reasoning_effort"))
    if reasoning is not None:
        request_kwargs["reasoning"] = reasoning

    raw_response = (
        client.responses.with_raw_response.create(**request_kwargs).http_response.json()
    )
    return _parse_openai_responses_message(raw_response)


def generate(
    model: str,
    messages: list[Message],
    tools: Optional[list[Tool]] = None,
    tool_choice: Optional[str] = None,
    **kwargs: Any,
) -> UserMessage | AssistantMessage:
    """
    Generate a response from the model.

    Args:
        model: The model to use.
        messages: The messages to send to the model.
        tools: The tools to use.
        tool_choice: The tool choice to use.
        **kwargs: Additional arguments to pass to the model.

    Returns: A tuple containing the message and the cost.
    """
    if kwargs.get("num_retries") is None:
        kwargs["num_retries"] = DEFAULT_MAX_RETRIES

    if model.startswith("claude") and not ALLOW_SONNET_THINKING:
        kwargs["thinking"] = {"type": "disabled"}
    normalized_model = _normalize_completion_model(model, **kwargs)
    tools = [tool.openai_schema for tool in tools] if tools else None
    tools = _normalize_tools_for_completion(tools, normalized_model)
    if tools and tool_choice is None:
        tool_choice = "auto"
    if normalized_model.startswith("openai/responses/"):
        try:
            return _generate_openai_responses_message(
                model=normalized_model,
                messages=messages,
                tools=tools,
                tool_choice=tool_choice,
                **kwargs,
            )
        except Exception as e:
            logger.error(e)
            raise e
    litellm_messages = to_litellm_messages(messages)
    try:
        response = completion(
            model=normalized_model,
            messages=litellm_messages,
            tools=tools,
            tool_choice=tool_choice,
            **kwargs,
        )
    except Exception as e:
        logger.error(e)
        raise e
    cost = get_response_cost(response)
    usage = get_response_usage(response)
    response = response.choices[0]
    try:
        finish_reason = response.finish_reason
        if finish_reason == "length":
            logger.warning("Output might be incomplete due to token limit!")
    except Exception as e:
        logger.error(e)
        raise e
    assert response.message.role == "assistant", (
        "The response should be an assistant message"
    )
    content = response.message.content
    tool_calls = response.message.tool_calls or []
    tool_calls = [
        ToolCall(
            id=tool_call.id,
            name=tool_call.function.name,
            arguments=json.loads(tool_call.function.arguments),
        )
        for tool_call in tool_calls
    ]
    tool_calls = tool_calls or None

    message = AssistantMessage(
        role="assistant",
        content=content,
        tool_calls=tool_calls,
        cost=cost,
        usage=usage,
        raw_data=response.to_dict(),
    )
    return message


def get_cost(messages: list[Message]) -> tuple[float, float] | None:
    """
    Get the cost of the interaction between the agent and the user.
    Returns None if any message has no cost.
    """
    agent_cost = 0
    user_cost = 0
    for message in messages:
        if isinstance(message, ToolMessage):
            continue
        if message.cost is not None:
            if isinstance(message, AssistantMessage):
                agent_cost += message.cost
            elif isinstance(message, UserMessage):
                user_cost += message.cost
        else:
            logger.warning(f"Message {message.role}: {message.content} has no cost")
            return None
    return agent_cost, user_cost


def get_token_usage(messages: list[Message]) -> dict:
    """
    Get the token usage of the interaction between the agent and the user.
    """
    usage = {"completion_tokens": 0, "prompt_tokens": 0}
    for message in messages:
        if isinstance(message, ToolMessage):
            continue
        if message.usage is None:
            logger.warning(f"Message {message.role}: {message.content} has no usage")
            continue
        usage["completion_tokens"] += message.usage["completion_tokens"]
        usage["prompt_tokens"] += message.usage["prompt_tokens"]
    return usage
