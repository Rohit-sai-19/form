
import json
import re

from app.services.ai_provider import get_ai_provider, AIProviderError
from app.services.application_ai.question_analyzer import build_answer_prompt


class AIResponseFormatError(ValueError):
    """Raised when the provider response cannot be parsed safely."""

    def __init__(self, message: str, provider: str, model: str):
        super().__init__(message)
        self.provider = provider
        self.model = model


def _extract_json(raw: str) -> dict:
    """
    Extract a valid application-answer JSON object.
    Never return or expose model reasoning.
    """
    text = (raw or "").strip()

    if not text:
        raise ValueError("The model returned an empty response.")

    # Remove complete thinking sections.
    text = re.sub(
        r"<think>.*?</think>",
        "",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # Remove Markdown code-fence markers.
    text = re.sub(
        r"```(?:json)?",
        "",
        text,
        flags=re.IGNORECASE,
    ).replace("```", "")

    decoder = json.JSONDecoder()

    # Search for a JSON object that matches our expected response schema.
    for match in re.finditer(r"\{", text):
        try:
            payload, _ = decoder.raw_decode(text[match.start():])
        except json.JSONDecodeError:
            continue

        if not isinstance(payload, dict):
            continue

        if not all(
            key in payload
            for key in (
                "answer",
                "status",
                "missing_information",
                "used_evidence",
            )
        ):
            continue

        if not isinstance(payload.get("answer"), str):
            continue

        if payload.get("status") not in ("generated", "needs_information"):
            continue

        if not isinstance(payload.get("missing_information"), list):
            continue

        if not isinstance(payload.get("used_evidence"), list):
            continue

        return payload

    raise ValueError(
        "No valid application-answer JSON object was found in the model response."
    )


async def generate_structured_answer(
    question: str,
    evidence: list[dict],
    max_length: int,
) -> tuple[dict, str, str]:

    provider = get_ai_provider()

    provider_name = (
        provider.__class__.__name__
        .replace("Provider", "")
        .lower()
    )
    model_name = getattr(provider, "model", None) or "unknown"

    prompt = build_answer_prompt(question, evidence, max_length)

    try:
        raw = await provider.generate(prompt)
    except AIProviderError:
        raise
    except Exception as exc:
        raise AIProviderError(
            f"AI generation failed: {exc}"
        ) from exc

    try:
        parsed = _extract_json(raw)
    except (ValueError, TypeError) as exc:
        raise AIResponseFormatError(
            str(exc),
            provider_name,
            model_name,
        ) from exc

    return parsed, provider_name, model_name
