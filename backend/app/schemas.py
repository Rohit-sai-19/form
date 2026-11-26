from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict

class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    location: str | None = None
    bio: str | None = None
    linkedin_url: str | None = None
    website_url: str | None = None
    extra_data: dict = Field(default_factory=dict)

class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str | None
    phone: str | None
    location: str | None
    bio: str | None
    linkedin_url: str | None
    website_url: str | None
    created_at: datetime

class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website: str | None = None
    industry: str | None = None
    business_model: str | None = None
    description: str | None = None
    stage: str | None = None
    location: str | None = None

class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    website: str | None
    industry: str | None
    business_model: str | None
    description: str | None
    stage: str | None
    location: str | None
    created_at: datetime

class FounderCreate(BaseModel):
    profile_id: int
    role: str | None = None
    experience_years: float | None = None
    education: str | None = None

class FounderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    profile_id: int
    role: str | None
    experience_years: float | None
    education: str | None

class FactCreate(BaseModel):
    key: str
    value: str
    source: str = "USER_ENTERED"
    source_document_id: int | None = None
    confidence: float = Field(default=1.0, ge=0, le=1)
    notes: str | None = None

class FactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    key: str
    value: str
    source: str
    source_document_id: int | None
    confidence: float
    notes: str | None
    created_at: datetime

class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    content_type: str
    size_bytes: int
    status: str
    created_at: datetime

class DocumentDetail(DocumentOut):
    extracted_text: str | None

class KnowledgeSummary(BaseModel):
    profiles: int
    companies: int
    documents: int
    facts: int


class AIGenerateRequest(BaseModel):
    question: str = Field(min_length=3, max_length=5000)
    max_length: int = Field(default=1000, ge=50, le=5000)


class AIEvidence(BaseModel):
    source_type: str
    source_id: int
    field: str


class AIGenerateResponse(BaseModel):
    question: str
    answer: str
    status: str
    confidence: str
    evidence: list[AIEvidence]
    missing_information: list[str]
    provider: str | None
    model: str | None


# ---------------------------------------------------------
# Evidence Lifecycle Schemas
# ---------------------------------------------------------

from typing import Literal


EvidenceEntityType = Literal["profile", "company", "founder"]
EvidenceProvenanceType = Literal[
    "USER_ENTERED",
    "DOCUMENT_EXTRACTED",
    "AI_EXTRACTED",
    "IMPORTED",
    "UNKNOWN",
]
EvidenceSourceType = Literal[
    "profile",
    "company",
    "founder",
    "profile_fact",
    "document",
]
EvidenceActorType = Literal["USER", "SYSTEM", "AI", "IMPORT"]
EvidenceVerificationStatus = Literal[
    "UNVERIFIED",
    "PENDING_REVIEW",
    "USER_CONFIRMED",
    "REJECTED",
    "SUPERSEDED",
]


class EvidenceCreate(BaseModel):
    entity_type: EvidenceEntityType
    entity_id: int = Field(gt=0)
    field_key: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1)
    provenance_type: EvidenceProvenanceType = "UNKNOWN"
    source_type: EvidenceSourceType | None = None
    source_id: int | None = Field(default=None, gt=0)
    source_field: str | None = Field(default=None, max_length=200)
    actor_type: EvidenceActorType = "USER"
    actor_id: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class EvidenceVerifyRequest(BaseModel):
    new_status: Literal[
        "UNVERIFIED",
        "PENDING_REVIEW",
        "USER_CONFIRMED",
        "REJECTED",
    ]
    actor_type: EvidenceActorType = "USER"
    actor_id: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class EvidenceSupersedeRequest(BaseModel):
    new_value: str = Field(min_length=1)
    provenance_type: EvidenceProvenanceType | None = None
    source_type: EvidenceSourceType | None = None
    source_id: int | None = Field(default=None, gt=0)
    source_field: str | None = Field(default=None, max_length=200)
    actor_type: EvidenceActorType = "USER"
    actor_id: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    entity_id: int
    field_key: str
    value: str
    provenance_type: str
    source_type: str | None
    source_id: int | None
    source_field: str | None
    verification_status: str
    superseded_by_id: int | None
    created_at: datetime
    updated_at: datetime


class EvidenceVerificationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    evidence_record_id: int
    previous_status: str | None
    new_status: str
    actor_type: str
    actor_id: str | None
    notes: str | None
    created_at: datetime


# ---------------------------------------------------------
# Dynamic Form Detection Schemas
# ---------------------------------------------------------

from pydantic import HttpUrl


class FormDetectRequest(BaseModel):
    url: HttpUrl


class DetectedOption(BaseModel):
    label: str
    value: str
    selected: bool = False
    disabled: bool = False


class DetectedField(BaseModel):
    tag: str
    field_type: str
    name: str | None = None
    field_id: str | None = None
    label: str | None = None
    placeholder: str | None = None
    required: bool = False
    disabled: bool = False
    readonly: bool = False
    is_hidden: bool = False
    value: str | None = None
    options: list[DetectedOption] = Field(default_factory=list)
    min_value: str | None = None
    max_value: str | None = None
    min_length: int | None = None
    max_length: int | None = None
    pattern: str | None = None
    help_text: str | None = None


class DetectedForm(BaseModel):
    index: int
    form_id: str | None = None
    name: str | None = None
    action: str
    method: str
    enctype: str
    fields: list[DetectedField] = Field(default_factory=list)
    submit_buttons: list[str] = Field(default_factory=list)


class FormDetectResponse(BaseModel):
    requested_url: str
    final_url: str
    page_title: str
    form_count: int
    forms: list[DetectedForm]
    warnings: list[str] = Field(default_factory=list)

class FormLookupRequest(FormDetectResponse):
    """
    Form detection result plus application-level entity selections.

    selected_founder_id refers to Profile.id, not Founder.id.
    selected_company_id refers to Company.id.
    """

    selected_founder_id: int | None = Field(default=None, ge=1)
    selected_company_id: int | None = Field(default=None, ge=1)

class CandidateApprovalRequest(BaseModel):
    application_entity_type: Literal["founder", "company"]
    application_entity_id: int = Field(gt=0)

    canonical_field: str = Field(min_length=1, max_length=200)

    source_type: Literal["profile", "founder", "company"]
    source_id: int = Field(gt=0)
    source_field: str = Field(min_length=1, max_length=200)

    value: str = Field(min_length=1)

    actor_id: str | None = None

class ApprovedFormField(BaseModel):
    field_index: int = Field(ge=0)
    value: str


class FormAutofillRequest(BaseModel):
    final_url: str
    form_index: int = Field(ge=0)
    detected_form: DetectedForm
    approved_fields: list[ApprovedFormField] = Field(default_factory=list)