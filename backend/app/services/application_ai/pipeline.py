
import logging
import time

from sqlalchemy.orm import Session

from app.services.ai_provider import AIProviderError, get_ai_provider

from app.services.application_ai.knowledge_retriever import (
    collect_knowledge,
    retrieve_relevant_evidence,
    public_evidence,
)

from app.services.application_ai.conflict_detector import (
    detect_conflicts,
    describe_conflicts,
)

from app.services.application_ai.answer_generator import (
    generate_structured_answer,
    AIResponseFormatError,
)

from app.services.application_ai.answer_validator import (
    validate_model_answer,
)


logger = logging.getLogger(__name__)


async def run_application_ai_pipeline(
    question: str,
    db: Session,
    max_length: int = 1000,
) -> dict:

    started = time.perf_counter()

    provider_name = None
    model_name = None

    # Step 1: Collect all available knowledge.
    all_records = collect_knowledge(db)

    if not all_records:
        return {
            "question": question,
            "answer": "",
            "status": "needs_information",
            "confidence": "low",
            "evidence": [],
            "missing_information": [
                "No profile, founder, company, profile facts, or uploaded document information has been added yet."
            ],
            "provider": None,
            "model": None,
        }

    # Step 2: Detect conflicting information before AI generation.
    conflicts = detect_conflicts(all_records, question)

    if conflicts:
        conflict_evidence = []
        seen_evidence = set()

        for conflict in conflicts:
            for item in conflict["values"]:
                evidence_key = (
                    item["source_type"],
                    item["source_id"],
                    item["field"],
                )

                if evidence_key in seen_evidence:
                    continue

                seen_evidence.add(evidence_key)

                conflict_evidence.append({
                    "source_type": item["source_type"],
                    "source_id": item["source_id"],
                    "field": item["field"],
                })

        missing = describe_conflicts(conflicts)

        elapsed = time.perf_counter() - started

        logger.warning(
            "Application AI stopped due to conflicting information. "
            "Conflicts=%d; elapsed=%.2fs",
            len(conflicts),
            elapsed,
        )

        return {
            "question": question,
            "answer": "",
            "status": "needs_information",
            "confidence": "low",
            "evidence": conflict_evidence,
            "missing_information": missing,
            "provider": None,
            "model": None,
        }

    # Step 3: Retrieve relevant knowledge.
    relevant = retrieve_relevant_evidence(question, all_records)

    if not relevant:
        return {
            "question": question,
            "answer": "",
            "status": "needs_information",
            "confidence": "low",
            "evidence": [],
            "missing_information": [
                "The stored knowledge does not contain sufficiently relevant information to answer this question."
            ],
            "provider": None,
            "model": None,
        }

    # Step 4: Generate and validate the answer.
    try:
        provider = get_ai_provider()

        provider_name = (
            provider.__class__.__name__
            .replace("Provider", "")
            .lower()
        )

        model_name = getattr(provider, "model", None) or "unknown"

        payload, provider_name, model_name = await generate_structured_answer(
            question,
            relevant,
            max_length,
        )

        answer, status, missing, used_records = validate_model_answer(
            payload,
            relevant,
            max_length,
        )

    except AIResponseFormatError as exc:
        provider_name = exc.provider
        model_name = exc.model

        logger.warning(
            "AI response format validation failed. "
            "Provider=%s Model=%s Error=%s",
            provider_name,
            model_name,
            str(exc),
        )

        answer = ""
        status = "needs_information"

        missing = [
            "The AI model did not return a valid structured answer. Please retry or review the model response format."
        ]

        used_records = []

    except (ValueError, TypeError) as exc:
        logger.warning(
            "Application AI validation failed: %s",
            str(exc),
        )

        answer = ""
        status = "needs_information"

        missing = [
            "The AI response could not be validated. Please retry or review the model configuration."
        ]

        used_records = []

    except AIProviderError:
        raise

    # Step 5: Log the result.
    elapsed = time.perf_counter() - started

    logger.info(
        "Application AI completed in %.2fs; "
        "records=%d; retrieved=%d; status=%s; provider=%s; model=%s",
        elapsed,
        len(all_records),
        len(relevant),
        status,
        provider_name,
        model_name,
    )

    confidence = "medium" if status == "generated" else "low"

    return {
        "question": question,
        "answer": answer,
        "status": status,
        "confidence": confidence,
        "evidence": public_evidence(used_records),
        "missing_information": missing,
        "provider": provider_name,
        "model": model_name,
    }
