import os
import re
import getpass
import hashlib
import random
from typing import List, Any, Dict
from langgraph.graph.state import CompiledStateGraph
from langchain_ollama import ChatOllama
from langchain_litellm import ChatLiteLLM
from langchain_openai import ChatOpenAI


OPENAI_MODELS = [
    "gpt-5-mini",
    "gpt-5-nano-2025-08-07",
    "gpt-5-mini-2025-08-07",
    "gpt-5",
    "gpt-4o",
    "gpt-5-chat-latest",
]
OPEN_ROUTER_MODELS = [
    "qwen/qwen3.8-27b",
    "deepseek/deepseek-chat",
    "qwen/qwen3-235b-a22b-2507",
    "qwen/qwen3-next-80b-a3b-instruct",
    "google/gemini-2.5-flash",
    "openai/gpt-5-chat",
    "openai/gpt-oss-120b",
]
LITELLM_MODELS = [
    "qwen3.8:27b",
    "qwen3.5:9b",
]
OLLAMA_MODELS = ["llama3.2:latest", "qwq:latest", "qwen3:14b", "qwen3:8b"]

# Per-model OpenRouter-specific request fields,
# merged into the request body via extra_body.
OPEN_ROUTER_EXTRA_BODY = {
    "qwen/qwen3.8-27b": {
        "reasoning": {"enabled": False}, # Keep thinking mode consistent with the local deployment.
    },
}

# Reasoning models called through OpenRouter with the LiteLLM client, so requests and
# structured output take the same path as the LiteLLM models above. Per model, the
# OpenRouter provider routing: served only by the given provider, without fallback to
# other providers, and only if it supports every request parameter (e.g. json_schema).
# DeepSeek's own API does not enforce JSON schemas, so the requests go to a provider that
# applies schema-constrained decoding, as the local serving of the LiteLLM models does.
OPENROUTER_LITELLM_MODELS = {
    "deepseek/deepseek-v4.1-flash-1214": {
        "order": ["deepinfra/fp8"],
        "allow_fallbacks": False,
        "require_parameters": True,
    },
}

def get_llm(
    name: str = "qwq:latest",
    temperature: float = 0.1,
    top_p: float = 0.95,
    min_p: float = 0.0,
    top_k: int = 40,
    seed: int = 42,
    reasoning_effort: str | None = None,
):
    if name in OPENAI_MODELS:
        if not os.environ.get("OPENAI_API_KEY"):
            os.environ["OPENAI_API_KEY"] = getpass.getpass(
                "Enter your OpenAI API key: "
            )
        return ChatOpenAI(
            model=name,
            temperature=temperature,  # Set temperature
            # seed=seed,  # Set seed
            output_version="responses/v1",
            reasoning={"effort": "minimal"},
            max_completion_tokens=300,
        )
    elif name in OLLAMA_MODELS:
        return ChatOllama(
            model=name,
            base_url="http://localhost:11434",
            temperature=temperature,  # Set temperature
            top_p=top_p,  # Set TopP
            min_p=min_p,  # Set MinP
            top_k=top_k,  # Set TopK
            seed=seed,  # Set seed
        )  # No repetition penalty)
    elif name in LITELLM_MODELS:
        api_key = os.getenv("LITELLM_API_KEY")
        if not api_key:
            raise ValueError(
                "Missing LITELLM_API_KEY. "
                "Set it in KG_Agent/.env or your environment."
            )
        return ChatLiteLLM(
            model=f"openai/{name}",
            api_base=os.getenv(
                "LITELLM_API_BASE",
                "http://agiprobot.ifl.kit.edu:4000",
            ),
            api_key=api_key,
            temperature=temperature,  # Set temperature
            model_kwargs={
                "top_p": top_p, # Set TopP
                "seed": seed, # Set seed
                # Disable the OpenAI client's internal retries inside litellm (default 2).
                "max_retries": 0,
            },
            max_tokens=2000,
            # Fail a hanging request instead of waiting for the LiteLLM default.
            request_timeout=90,
            max_retries=1,
        )
    elif name in OPENROUTER_LITELLM_MODELS:
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError(
                "Missing OPENROUTER_API_KEY. "
                "Set it in KG_Agent/.env or your environment."
            )
        if reasoning_effort is None:
            raise ValueError(
                f"Model '{name}' needs an explicit reasoning_effort "
                "(e.g. none, low, high or max)."
            )
        return ChatLiteLLM(
            model=f"openrouter/{name}",
            api_base=os.getenv("OPENROUTER_API_BASE", "https://openrouter.ai/api/v1"),
            api_key=api_key,
            temperature=temperature,  # Set temperature
            model_kwargs={
                "top_p": top_p,  # Set TopP
                "seed": seed,  # Set seed
                # Disable the OpenAI client's internal retries inside litellm (default 2).
                "max_retries": 0,
                # Reasoning effort and provider routing go into the request body directly,
                # because LiteLLM may drop reasoning_effort for models missing from its model list.
                "extra_body": {
                    "reasoning": {"effort": reasoning_effort},
                    "provider": OPENROUTER_LITELLM_MODELS[name],
                },
            },
            max_tokens=2000,
            # Fail a hanging request instead of waiting for the LiteLLM default.
            request_timeout=90,
            max_retries=1,
        )
    elif name in OPEN_ROUTER_MODELS:
        if not os.environ.get("OPENROUTER_API_KEY"):
            os.environ["OPENROUTER_API_KEY"] = getpass.getpass(
                "Enter your OpenRouter API key: "
            )
        return ChatOpenAI(
            model=name,
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            api_key=os.getenv("OPENROUTER_API_KEY"),
            temperature=temperature,  # Set temperature
            model_kwargs={
                "top_p": top_p,  # Set TopP
            },
            seed=seed,
            max_tokens=2000,
            # Fail a hanging request after 90 s instead of the client default (600 s),
            timeout=90,
            max_retries=0,
            # route only to providers that support all request params
            # (e.g. json_schema), plus per-model extras.
            extra_body={
                "provider": {"require_parameters": True},
                **OPEN_ROUTER_EXTRA_BODY.get(name, {}),
            },
        )
    else:
        raise ValueError(
            f"Model '{name}' is not supported. "
            f"Supported models are: {LITELLM_MODELS + list(OPENROUTER_LITELLM_MODELS) + OPEN_ROUTER_MODELS}"
        )


def filter_think_tags(output: str) -> str:
    """
    Removes the content inside <think>...</think> tags from the output.

    Args:
        output (str): The reasoning model's output.

    Returns:
        str: The filtered output without <think>...</think> content.
    """
    # Use a regex to remove <think>...</think> and the tags themselves
    filtered_output = re.sub(r"<think>.*?</think>", "", output, flags=re.DOTALL)
    return filtered_output.strip()


def get_small_llm():
    return ChatOllama(
        model="llama3.2:latest",
        base_url="http://localhost:11434",
    )


def get_knowledge_graph_llm():
    return get_llm(name="sebdg/valuechainhackers:latest")


def set_api_key(var: str):
    if not os.environ.get(var):
        os.environ[var] = getpass.getpass(f"Please provide your {var}")


def pretty_print(output):
    pass


def list_merge(list1: List[Any], list2: List[Any]) -> List[Any]:
    """Merge two lists for concurrent state updates.

    Args:
        list1: First list
        list2: Second list

    Returns:
        List[Any]: Combined list
    """
    if not list1:
        return list2
    if not list2:
        return list1
    return list1 + list2


def dict_merge(dict1: Dict[str, Any], dict2: Dict[str, Any]) -> Dict[str, Any]:
    return {**dict1, **dict2}


def draw_graph(graph: CompiledStateGraph, path="test.png"):
    dot = graph.get_graph()
    dot.draw_png(path)


def generate_4_digit_hash(input_string: str) -> str:
    # Define a custom character set including numbers, letters, and symbols
    custom_charset = (
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#@$%&*"
    )

    # Generate a hash using SHA256
    hash_object = hashlib.sha256(input_string.encode())
    full_hash = hash_object.hexdigest()

    # Convert the hash to an integer and map it to the custom character set
    # Use an isolated generator without changing global random state.
    local_rng = random.Random(int(full_hash, 16)) # Seed the random generator with the hash
    return "".join(local_rng.choices(custom_charset, k=4)) # Generate a 4-character hash
