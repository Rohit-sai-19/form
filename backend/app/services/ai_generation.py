from sqlalchemy.orm import Session

from app.services.application_ai.pipeline import run_application_ai_pipeline

async def generate_application_answer(
    question: str,
    db: Session,
    max_length: int = 1000,
) -> dict:
    """Backward-compatible entry point used by the existing API route."""
    return await run_application_ai_pipeline(
        question=question,
        db=db,
        max_length=max_length,
    )
