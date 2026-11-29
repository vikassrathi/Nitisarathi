"""
AI text generation for the agents (Azure AI Foundry chat model).

Without the Azure AI keys every call raises at once, so each agent falls back
to its rule-based / templated path. Eligibility never depends on this module.
"""
import json
import logging
import re
from typing import Optional

from utils import azure_ai

logger = logging.getLogger(__name__)


def llm_available() -> bool:
    return azure_ai.llm_configured()


def invoke_llm(
    prompt: str,
    max_tokens: int = 2048,
    temperature: float = 0.3,
    system_prompt: Optional[str] = None,
    _json_mode: bool = False,
) -> str:
    """Send one prompt to the chat model and return its text."""
    if not azure_ai.llm_configured():
        raise RuntimeError("AI key not set")
    return azure_ai.chat(prompt, system_prompt=system_prompt, max_tokens=max_tokens,
                         temperature=temperature, json_mode=_json_mode)


def invoke_with_json_output(
    prompt: str,
    max_tokens: int = 2048,
    temperature: float = 0.3,
    system_prompt: Optional[str] = None,
) -> dict:
    """Ask the chat model for JSON and parse it (tolerates code fences or extra text)."""
    json_system_prompt = ("You must respond with ONLY valid JSON. Do not include any explanatory text, "
                          "code blocks, or markdown formatting. Return raw JSON only.")
    if system_prompt:
        json_system_prompt = f"{system_prompt}\n\n{json_system_prompt}"

    response = invoke_llm(prompt=prompt, max_tokens=max_tokens, temperature=temperature,
                          system_prompt=json_system_prompt, _json_mode=True).strip()

    candidates = [response, re.sub(r"^```(?:json)?\s*|\s*```$", "", response)]
    start, end = response.find("{"), response.rfind("}") + 1
    if start != -1 and end > start:
        candidates.append(response[start:end])
    for text in candidates:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            continue
    logger.error("Could not parse JSON from the model response")
    raise ValueError("Invalid JSON in model response")
