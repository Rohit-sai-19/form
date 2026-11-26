from pathlib import Path
from uuid import uuid4

from app.services.application_ai.form_interpreter import (
    interpret_form,
)

from app.services.application_ai.form_knowledge_lookup import (
    lookup_form_knowledge,
)

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.config import settings

from app.models.entities import (
    Profile,
    Company,
    Founder,
    ProfileFact,
    Document,
)

from app.schemas import (
    ProfileCreate,
    ProfileOut,
    CompanyCreate,
    CompanyOut,
    FounderCreate,
    FounderOut,
    FactCreate,
    FactOut,
    DocumentOut,
    DocumentDetail,
    KnowledgeSummary,
    AIGenerateRequest,
    AIGenerateResponse,
    EvidenceCreate,
    EvidenceVerifyRequest,
    EvidenceSupersedeRequest,
    EvidenceOut,
    EvidenceVerificationEventOut,
    FormDetectRequest,
    FormDetectResponse,
    FormDetectResponse,
    FormLookupRequest,
    CandidateApprovalRequest,
    FormAutofillRequest,
)

from app.models.evidence import EvidenceRecord

from app.services.form_autofill import autofill_form

from app.services.form_browser_session import (
    start_browser_session,
    start_local_browser_session,
    close_browser_session,
)

from app.services.form_detection import (
    detect_forms,
    FormDetectionError,
    UnsafeURLError,
)

from app.services.extraction import extract_text, ALLOWED

from app.services.ai_provider import (
    get_ai_provider,
    AIProviderError,
)

from app.services.ai_generation import generate_application_answer

from app.services.evidence_service import (
    create_evidence,
    get_evidence,
    list_evidence,
    verify_evidence,
    supersede_evidence,
    get_evidence_history,
    EvidenceError,
    EvidenceNotFoundError,
    EvidenceValidationError,
    InvalidStatusTransitionError,
)


router = APIRouter()


# ---------------------------------------------------------
# General
# ---------------------------------------------------------

@router.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------
# Profiles
# ---------------------------------------------------------

@router.post("/profiles", response_model=ProfileOut, status_code=201)
def create_profile(payload: ProfileCreate, db: Session = Depends(get_db)):
    data = payload.model_dump()
    data["extra_data"] = str(data.pop("extra_data"))

    item = Profile(**data)
    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@router.get("/profiles", response_model=list[ProfileOut])
def list_profiles(db: Session = Depends(get_db)):
    return db.scalars(
        select(Profile).order_by(Profile.id.desc())
    ).all()


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    item = db.get(Profile, profile_id)

    if not item:
        raise HTTPException(404, "Profile not found")

    return item


# ---------------------------------------------------------
# Companies
# ---------------------------------------------------------

@router.post("/companies", response_model=CompanyOut, status_code=201)
def create_company(payload: CompanyCreate, db: Session = Depends(get_db)):
    item = Company(**payload.model_dump())

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@router.get("/companies", response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)):
    return db.scalars(
        select(Company).order_by(Company.id.desc())
    ).all()


# ---------------------------------------------------------
# Founders
# ---------------------------------------------------------

@router.post("/founders", response_model=FounderOut, status_code=201)
def create_founder(payload: FounderCreate, db: Session = Depends(get_db)):
    if not db.get(Profile, payload.profile_id):
        raise HTTPException(404, "Profile not found")

    item = Founder(**payload.model_dump())

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


# ---------------------------------------------------------
# Profile facts
# ---------------------------------------------------------

@router.post("/profile-facts", response_model=FactOut, status_code=201)
def create_fact(payload: FactCreate, db: Session = Depends(get_db)):
    if (
        payload.source_document_id
        and not db.get(Document, payload.source_document_id)
    ):
        raise HTTPException(404, "Source document not found")

    item = ProfileFact(**payload.model_dump())

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@router.get("/profile-facts", response_model=list[FactOut])
def list_facts(db: Session = Depends(get_db)):
    return db.scalars(
        select(ProfileFact).order_by(ProfileFact.id.desc())
    ).all()


# ---------------------------------------------------------
# Documents
# ---------------------------------------------------------

@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = Path(file.filename or "upload").name
    suffix = Path(filename).suffix.lower()

    if suffix not in ALLOWED:
        raise HTTPException(
            400,
            "Unsupported file type. Upload PDF, DOCX, or TXT.",
        )

    content = await file.read()

    if not content:
        raise HTTPException(400, "The uploaded file is empty.")

    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            413,
            f"File exceeds {settings.max_upload_mb} MB limit.",
        )

    try:
        extracted = extract_text(filename, content)
    except Exception as exc:
        raise HTTPException(
            400,
            f"Could not extract document text: {exc}",
        ) from exc

    stored = f"{uuid4().hex}{suffix}"

    (settings.upload_path / stored).write_bytes(content)

    item = Document(
        filename=filename,
        stored_filename=stored,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        extracted_text=extracted,
        status="EXTRACTED" if extracted else "UPLOADED_NO_TEXT",
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db)):
    return db.scalars(
        select(Document).order_by(Document.id.desc())
    ).all()


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: int, db: Session = Depends(get_db)):
    item = db.get(Document, document_id)

    if not item:
        raise HTTPException(404, "Document not found")

    return item


@router.delete("/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    item = db.get(Document, document_id)

    if not item:
        raise HTTPException(404, "Document not found")

    path = settings.upload_path / item.stored_filename

    if path.exists():
        path.unlink()

    db.delete(item)
    db.commit()

    return {"deleted": True, "document_id": document_id}


# ---------------------------------------------------------
# Knowledge summary
# ---------------------------------------------------------

@router.get("/knowledge/summary", response_model=KnowledgeSummary)
def knowledge_summary(db: Session = Depends(get_db)):
    return KnowledgeSummary(
        profiles=db.scalar(
            select(func.count()).select_from(Profile)
        ) or 0,
        companies=db.scalar(
            select(func.count()).select_from(Company)
        ) or 0,
        documents=db.scalar(
            select(func.count()).select_from(Document)
        ) or 0,
        facts=db.scalar(
            select(func.count()).select_from(ProfileFact)
        ) or 0,
    )


# ---------------------------------------------------------
# AI
# ---------------------------------------------------------

@router.get("/ai/status")
async def ai_status():
    try:
        provider = get_ai_provider()
        return await provider.check_connection()

    except AIProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


@router.post("/ai/generate", response_model=AIGenerateResponse)
async def generate_ai_answer(
    payload: AIGenerateRequest,
    db: Session = Depends(get_db),
):
    try:
        result = await generate_application_answer(
            question=payload.question,
            db=db,
            max_length=payload.max_length,
        )

        return result

    except AIProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------
# Evidence lifecycle
# ---------------------------------------------------------

@router.post(
    "/evidence",
    response_model=EvidenceOut,
    status_code=201,
)
def create_evidence_endpoint(
    payload: EvidenceCreate,
    db: Session = Depends(get_db),
):
    try:
        return create_evidence(
            db,
            **payload.model_dump(),
        )

    except EvidenceNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc

    except EvidenceValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get(
    "/evidence",
    response_model=list[EvidenceOut],
)
def list_evidence_endpoint(
    entity_type: str | None = None,
    entity_id: int | None = None,
    field_key: str | None = None,
    verification_status: str | None = None,
    db: Session = Depends(get_db),
):
    try:
        return list_evidence(
            db,
            entity_type=entity_type,
            entity_id=entity_id,
            field_key=field_key,
            verification_status=verification_status,
        )

    except EvidenceValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get(
    "/evidence/{evidence_id}",
    response_model=EvidenceOut,
)
def get_evidence_endpoint(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    try:
        return get_evidence(db, evidence_id)

    except EvidenceNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post(
    "/evidence/{evidence_id}/verify",
    response_model=EvidenceOut,
)
def verify_evidence_endpoint(
    evidence_id: int,
    payload: EvidenceVerifyRequest,
    db: Session = Depends(get_db),
):
    try:
        return verify_evidence(
            db,
            evidence_id=evidence_id,
            **payload.model_dump(),
        )

    except EvidenceNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc

    except InvalidStatusTransitionError as exc:
        raise HTTPException(409, str(exc)) from exc

    except EvidenceValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post(
    "/evidence/{evidence_id}/supersede",
    response_model=EvidenceOut,
    status_code=201,
)
def supersede_evidence_endpoint(
    evidence_id: int,
    payload: EvidenceSupersedeRequest,
    db: Session = Depends(get_db),
):
    try:
        return supersede_evidence(
            db,
            evidence_id=evidence_id,
            **payload.model_dump(),
        )

    except EvidenceNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc

    except InvalidStatusTransitionError as exc:
        raise HTTPException(409, str(exc)) from exc

    except EvidenceValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get(
    "/evidence/{evidence_id}/history",
    response_model=list[EvidenceVerificationEventOut],
)
def get_evidence_history_endpoint(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    try:
        return get_evidence_history(db, evidence_id)

    except EvidenceNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc

# ---------------------------------------------------------
# Dynamic Form Detection
# ---------------------------------------------------------
@router.post(
    "/forms/detect",
    response_model=FormDetectResponse,
)
async def detect_application_form(
    payload: FormDetectRequest,
):
    from starlette.concurrency import run_in_threadpool

    try:
        result = await run_in_threadpool(
            detect_forms,
            str(payload.url),
        )
        return result

    except UnsafeURLError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except FormDetectionError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

# ---------------------------------------------------------
# Form Knowledge Lookup
# ---------------------------------------------------------
@router.post("/forms/lookup")
def lookup_application_form(
    payload: FormLookupRequest,
    db: Session = Depends(get_db),
):
    if not payload.forms:
        raise HTTPException(
            status_code=400,
            detail="No forms were provided for knowledge lookup.",
        )

    results = []

    application_entities = None
    application_selection = None

    for detected_form in payload.forms:
        interpreted = interpret_form(
            detected_form.model_dump()
        )

        lookup = lookup_form_knowledge(
            interpreted,
            db,
            selected_founder_id=payload.selected_founder_id,
            selected_company_id=payload.selected_company_id,
        )

        if application_entities is None:
            application_entities = lookup["available_entities"]
            application_selection = lookup["selected_entities"]

        results.append({
            "interpreted_form": interpreted,
            "knowledge_lookup": lookup,
        })

    return {
        "requested_url": payload.requested_url,
        "final_url": payload.final_url,
        "page_title": payload.page_title,
        "form_count": len(results),
        "available_entities": application_entities,
        "selected_entities": application_selection,
        "forms": results,
    }

@router.post("/forms/autofill")
def autofill_application_form(payload: FormAutofillRequest):
    try:
        return autofill_form(
            url=payload.final_url,
            form_index=payload.form_index,
            original_form=payload.detected_form.model_dump(),
            approved_fields=[
                item.model_dump()
                for item in payload.approved_fields
            ],
        )

    except UnsafeURLError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except FormDetectionError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

@router.post("/forms/autofill-session")
def start_application_browser_session(
    payload: FormAutofillRequest,
):
    try:
        return start_browser_session(
            url=payload.final_url,
            form_index=payload.form_index,
            original_form=payload.detected_form.model_dump(),
            approved_fields=[
                item.model_dump()
                for item in payload.approved_fields
            ],
        )

    except UnsafeURLError as exc:
        raise HTTPException(400, str(exc)) from exc

    except FormDetectionError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/forms/local-autofill-session")
def start_local_application_browser_session(
    payload: FormAutofillRequest,
):
    if payload.final_url != "local://startup_funding_application":
        raise HTTPException(
            status_code=400,
            detail="Only the fixed local test fixture is supported.",
        )

    try:
        return start_local_browser_session(
            form_index=payload.form_index,
            approved_fields=[
                item.model_dump()
                for item in payload.approved_fields
            ],
        )

    except FormDetectionError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/forms/autofill-session/{session_id}/close")
def close_application_browser_session(session_id: str):
    try:
        return close_browser_session(session_id)

    except FormDetectionError as exc:
        raise HTTPException(404, str(exc)) from exc

# ---------------------------------------------------------
# Candidate Approval
# ---------------------------------------------------------

@router.post(
    "/forms/approve-candidate",
    response_model=EvidenceOut,
)
def approve_form_candidate(
    payload: CandidateApprovalRequest,
    db: Session = Depends(get_db),
):
    # Supported source fields and their canonical field names.
    source_field_map = {
        "profile": {
            "name": "name",
            "email": "email",
            "phone": "phone",
            "location": "location",
            "bio": "bio",
            "linkedin_url": "linkedin_url",
            "website_url": "website_url",
        },
        "founder": {
            "role": "role",
            "experience_years": "experience_years",
            "education": "education",
        },
        "company": {
            "name": "name",
            "website": "website_url",
            "industry": "industry",
            "business_model": "business_model",
            "description": "description",
            "stage": "stage",
            "location": "location",
        },
    }

    source_models = {
        "profile": Profile,
        "founder": Founder,
        "company": Company,
    }

    # Validate source type and field.
    allowed_fields = source_field_map.get(payload.source_type)

    if not allowed_fields:
        raise HTTPException(400, "Unsupported candidate source.")

    expected_field = allowed_fields.get(payload.source_field)

    if expected_field != payload.canonical_field:
        raise HTTPException(
            400,
            "Source field does not match the canonical field.",
        )

    # Load the original source record.
    source_model = source_models[payload.source_type]
    source_record = db.get(source_model, payload.source_id)

    if not source_record:
        raise HTTPException(404, "Candidate source record not found.")

    # Confirm the source belongs to the selected application entity.
    if payload.application_entity_type == "company":

        if payload.source_type != "company":
            raise HTTPException(
                400,
                "Company candidates must come from company records.",
            )

        if payload.source_id != payload.application_entity_id:
            raise HTTPException(
                400,
                "Candidate does not belong to the selected company.",
            )

        evidence_entity_type = "company"
        evidence_entity_id = payload.application_entity_id

    else:
        if payload.source_type == "profile":

            if payload.source_id != payload.application_entity_id:
                raise HTTPException(
                    400,
                    "Candidate does not belong to the selected founder.",
                )

            evidence_entity_type = "profile"
            evidence_entity_id = payload.source_id

        elif payload.source_type == "founder":

            if source_record.profile_id != payload.application_entity_id:
                raise HTTPException(
                    400,
                    "Founder record does not belong to the selected profile.",
                )

            evidence_entity_type = "founder"
            evidence_entity_id = payload.source_id

        else:
            raise HTTPException(
                400,
                "Founder candidates must come from profile or founder records.",
            )

    # Ensure the source value has not changed since lookup.
    current_value = getattr(
        source_record,
        payload.source_field,
        None,
    )

    if current_value is None:
        raise HTTPException(
            409,
            "The original candidate value no longer exists.",
        )

    if str(current_value).strip() != payload.value.strip():
        raise HTTPException(
            409,
            "Candidate value has changed. Run knowledge lookup again.",
        )

    # Check whether this exact candidate already has evidence.
    statement = (
        select(EvidenceRecord)
        .where(
            EvidenceRecord.entity_type == evidence_entity_type,
            EvidenceRecord.entity_id == evidence_entity_id,
            EvidenceRecord.field_key == payload.canonical_field,
            EvidenceRecord.value == payload.value.strip(),
            EvidenceRecord.source_type == payload.source_type,
            EvidenceRecord.source_id == payload.source_id,
            EvidenceRecord.source_field == payload.source_field,
        )
        .order_by(EvidenceRecord.id.desc())
    )

    existing = db.scalars(statement).first()

    if existing:
        if existing.verification_status == "USER_CONFIRMED":
            return existing

        if existing.verification_status in ("REJECTED", "SUPERSEDED"):
            raise HTTPException(
                409,
                "This candidate was previously rejected or superseded.",
            )

        # An existing unverified candidate can be approved directly.
        try:
            return verify_evidence(
                db,
                evidence_id=existing.id,
                new_status="USER_CONFIRMED",
                actor_type="USER",
                actor_id=payload.actor_id,
                notes="Approved during application form review.",
            )
        except EvidenceError as exc:
            raise HTTPException(400, str(exc)) from exc

    # Create evidence for the approved candidate.
    try:
        evidence = create_evidence(
            db,
            entity_type=evidence_entity_type,
            entity_id=evidence_entity_id,
            field_key=payload.canonical_field,
            value=payload.value.strip(),
            provenance_type="USER_ENTERED",
            source_type=payload.source_type,
            source_id=payload.source_id,
            source_field=payload.source_field,
            actor_type="USER",
            actor_id=payload.actor_id,
            notes="Approved during application form review.",
        )

        # Explicitly mark the new evidence as confirmed.
        return verify_evidence(
            db,
            evidence_id=evidence.id,
            new_status="USER_CONFIRMED",
            actor_type="USER",
            actor_id=payload.actor_id,
            notes="User approved candidate for application use.",
        )

    except EvidenceError as exc:
        raise HTTPException(400, str(exc)) from exc
