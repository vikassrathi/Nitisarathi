"""
LLM client: Azure AI when configured, else an Amazon Bedrock model (legacy AWS path).
"""

import json
import logging
import os
import re
from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from config.local_mode import is_local_mode
from utils import azure_ai
from config.settings import settings

logger = logging.getLogger(__name__)

# Initialize Bedrock client with extended timeout
bedrock_runtime = boto3.client(
    "bedrock-runtime",
    region_name=settings.aws.region,
    config=Config(read_timeout=300)
)

# Bedrock model id for the legacy AWS path (set BEDROCK_MODEL_ID)
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "")


def invoke_llm(
    prompt: str,
    max_tokens: int = 2048,
    temperature: float = 0.3,
    system_prompt: Optional[str] = None,
    _json_mode: bool = False,
) -> str:
    """
    Invoke the configured AI model.

    Args:
        prompt: The prompt to send to the model
        max_tokens: Maximum tokens in response (default: 2048)
        temperature: Sampling temperature (default: 0.3)
        system_prompt: Optional system prompt for agent behavior

    Returns:
        Model response text

    Raises:
        Exception: If model invocation fails
    """
    # Azure AI (Foundry) when configured; it works in local mode too
    if azure_ai.llm_configured():
        return azure_ai.chat(prompt, system_prompt=system_prompt, max_tokens=max_tokens,
                             temperature=temperature, json_mode=_json_mode)

    if is_local_mode():
        # No keys in local mode: fail fast so callers use their templated fallback
        raise RuntimeError("LLM key not set (local mode)")

    messages = [{"role": "user", "content": [{"text": prompt}]}]

    inference_config = {
        "maxTokens": max_tokens,
        "temperature": temperature,
    }

    try:
        kwargs = {
            "modelId": BEDROCK_MODEL_ID,
            "messages": messages,
            "inferenceConfig": inference_config,
        }

        if system_prompt:
            kwargs["system"] = [{"text": system_prompt}]

        response = bedrock_runtime.converse(**kwargs)

        # Extract text from response content
        # The model may return reasoning + text, we want the actual text
        content_items = response.get("output", {}).get("message", {}).get("content", [])

        if not content_items:
            logger.warning("Empty response from the model")
            return ""

        # Get the text response (skip reasoning content)
        for item in content_items:
            if "text" in item:
                return item["text"]

        # Fallback if no text found
        logger.warning("No text content in the model response")
        return ""

    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "Unknown")
        error_message = e.response.get("Error", {}).get("Message", str(e))

        if error_code == "ThrottlingException":
            logger.warning(f"Bedrock API throttled: {error_message}")
            raise Exception("Rate limit exceeded. Please retry later.")

        logger.error(f"Model invocation failed: {error_code} - {error_message}")
        raise Exception(f"Model invocation failed: {error_message}")

    except Exception as e:
        logger.error(f"Unexpected error invoking the model: {str(e)}")
        raise


def invoke_with_json_output(
    prompt: str,
    max_tokens: int = 2048,
    temperature: float = 0.3,
    system_prompt: Optional[str] = None
) -> dict:
    """
    Invoke the model and parse JSON from response.

    Args:
        prompt: Prompt requesting JSON output
        max_tokens: Maximum response tokens
        temperature: Sampling temperature
        system_prompt: Optional system prompt for agent behavior

    Returns:
        Parsed JSON as dict

    Raises:
        Exception: If invocation or JSON parsing fails
    """
    # Add system prompt to enforce JSON-only output
    json_system_prompt = "You must respond with ONLY valid JSON. Do not include any explanatory text, code blocks, or markdown formatting. Return raw JSON only."

    if system_prompt:
        json_system_prompt = f"{system_prompt}\n\n{json_system_prompt}"

    response = invoke_llm(
        prompt=prompt,
        max_tokens=max_tokens,
        temperature=temperature,
        system_prompt=json_system_prompt,
        _json_mode=True,
    )

    # Try multiple extraction strategies
    # Strategy 1: Try parsing entire response
    try:
        return json.loads(response.strip())
    except json.JSONDecodeError:
        pass

    # Strategy 2: Remove markdown code blocks
    try:
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r'^```(?:json)?\n', '', cleaned)
            cleaned = re.sub(r'\n```$', '', cleaned)
        return json.loads(cleaned.strip())
    except json.JSONDecodeError:
        pass

    # Strategy 3: Find JSON object
    try:
        start_idx = response.find("{")
        end_idx = response.rfind("}") + 1
        if start_idx != -1 and end_idx > start_idx:
            json_str = response[start_idx:end_idx]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass

    # All strategies failed
    logger.error(f"Failed to parse JSON from response after trying all strategies")
    logger.debug(f"Response was: {response[:200]}...")
    raise Exception(f"Invalid JSON in model response")


def get_embeddings(text: str) -> list[float]:
    """
    Generate text embeddings with the configured Bedrock embedding model.

    Args:
        text: Text to embed

    Returns:
        List of embedding floats

    Raises:
        Exception: If embedding generation fails
    """
    body = {
        "inputText": text
    }

    try:
        response = bedrock_runtime.invoke_model(
            modelId=settings.aws.embedding_model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json"
        )

        response_body = json.loads(response["body"].read())
        return response_body.get("embedding", [])

    except ClientError as e:
        error_message = e.response.get("Error", {}).get("Message", str(e))
        logger.error(f"Embedding generation failed: {error_message}")
        raise Exception(f"Embedding generation failed: {error_message}")

    except Exception as e:
        logger.error(f"Unexpected error generating embeddings: {str(e)}")
        raise
