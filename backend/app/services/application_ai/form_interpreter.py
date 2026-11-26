
import re


FIELD_RULES = {
        "founder_name": [
        r"\bfounder name\b",
        r"\bname of founder\b",
    ],
    "company_name": [
        r"\byour organization\b",
        r"\byour organisation\b",
        r"\bcompany name\b",
        r"\bbusiness name\b",
        r"\borganization name\b",
        r"\borganisation name\b",
        r"\bstartup name\b",
    ],

    "name": [
        r"\byour name\b",
        r"\bfull name\b",
        r"\bfirst name\b",
        r"\blast name\b",
        r"\bapplicant name\b",
        r"\bcontact name\b",
        r"\bname\b",
    ],

    "email": [
        r"\be.?mail\b",
    ],
    "phone": [
        r"\bphone\b",
        r"\bmobile\b",
        r"\btelephone\b",
        r"\bcontact number\b",
    ],
    "linkedin_url": [
        r"\blinkedin\b",
    ],
    "website_url": [
        r"\bcompany website\b",
        r"\bbusiness website\b",
        r"\bwebsite\b",
        r"\bweb address\b",
        r"\bcompany url\b",
    ],
    "location": [
        r"\blocation\b",
        r"\bcity\b",
        r"\bcountry\b",
        r"\bheadquarters\b",
        r"\baddress\b",
    ],
    "bio": [
        r"\bbiography\b",
        r"\babout yourself\b",
        r"\babout the founder\b",
        r"\bfounder background\b",
        r"\bprofessional background\b",
    ],
    "industry": [
        r"\bindustry\b",
        r"\bsector\b",
        r"\bmarket segment\b",
    ],
    "business_model": [
        r"\bbusiness model\b",
        r"\brevenue model\b",
        r"\bhow do you make money\b",
    ],
    "description": [
        r"\bcompany description\b",
        r"\bbusiness description\b",
        r"\bdescribe your company\b",
        r"\bproduct description\b",
        r"\babout your company\b",
    ],
    "stage": [
        r"\bfunding stage\b",
        r"\bstartup stage\b",
        r"\bcompany stage\b",
        r"\bstage of development\b",
    ],
    "role": [
        r"\brole\b",
        r"\bjob title\b",
        r"\bposition\b",
        r"\bfounder title\b",
    ],
    "experience_years": [
        r"\byears of experience\b",
        r"\bexperience in years\b",
        r"\bprofessional experience\b",
    ],
    "education": [
        r"\beducation\b",
        r"\bacademic background\b",
        r"\bqualification\b",
        r"\bdegree\b",
    ],
}


def normalize_text(value: str | None) -> str:
    if not value:
        return ""

    value = re.sub(r"[_\-]+", " ", str(value))
    value = re.sub(r"\s+", " ", value)

    return value.strip().lower()


def field_text(field: dict) -> str:
    parts = [
        field.get("label"),
        field.get("name"),
        field.get("placeholder"),
        field.get("help_text"),
        field.get("field_id"),
    ]

    options = field.get("options") or []

    for option in options:
        if isinstance(option, dict):
            parts.extend([
                option.get("label"),
                option.get("value"),
            ])

    return normalize_text(" ".join(
        str(part) for part in parts if part
    ))


def detect_scope(text: str, all_form_text: str) -> str | None:
    """
    Identify whether a field refers to the founder or the company.

    Returns None when the context is ambiguous.
    """

    founder_patterns = [
        r"\bfounder\b",
        r"\bapplicant\b",
        r"\byourself\b",
        r"\bpersonal\b",
        r"\bindividual\b",
    ]

    company_patterns = [
        r"\bcompany\b",
        r"\bbusiness\b",
        r"\borganization\b",
        r"\borganisation\b",
        r"\bstartup\b",
        r"\bventure\b",
    ]

    founder_match = any(
        re.search(pattern, text)
        for pattern in founder_patterns
    )

    company_match = any(
        re.search(pattern, text)
        for pattern in company_patterns
    )

    if founder_match and not company_match:
        return "founder"

    if company_match and not founder_match:
        return "company"

    # Use surrounding form context only when it points clearly
    # to one entity type.
    founder_context = any(
        re.search(pattern, all_form_text)
        for pattern in founder_patterns
    )

    company_context = any(
        re.search(pattern, all_form_text)
        for pattern in company_patterns
    )

    if founder_context and not company_context:
        return "founder"

    if company_context and not founder_context:
        return "company"

    return None


def identify_field(field: dict, all_form_text: str) -> dict:
    text = field_text(field)
    field_type = (field.get("field_type") or "").lower()
    # Exclude fields that describe an external entity,
    # rather than the user's own founder/company records.
    external_field_patterns = [
        r"\bprofessionalism\b",
        r"\bresponsiveness\b",
        r"\bindustry knowledge\b",
        r"\bvalue added support\b",
        r"\btransparency of terms\b",
        r"\bdue diligence process\b",
        r"\bventure capital firm being evaluated\b",
        r"\bvc firm being evaluated\b",
    ]

    if any(
        re.search(pattern, text)
        for pattern in external_field_patterns
    ):
        return {
            "canonical_field": None,
            "scope": None,
            "matched": False,
        }
    # 1. Detect email before generic name matching.
    # This also handles fields with placeholders such as name@example.com.
    if field_type == "email" or any(
        re.search(pattern, text)
        for pattern in FIELD_RULES["email"]
    ):
        scope = detect_scope(text, all_form_text)

        if re.search(r"\bcompany\b|\bbusiness\b", text):
            scope = "company"
        elif re.search(
            r"\bfounder\b|\bapplicant\b|\bpersonal\b", text
        ):
            scope = "founder"

        return {
            "canonical_field": "email",
            "scope": scope,
            "matched": True,
        }

    # 2. Detect phone before generic matching.
    if field_type in {"tel", "phone"} or any(
        re.search(pattern, text)
        for pattern in FIELD_RULES["phone"]
    ):
        scope = detect_scope(text, all_form_text)

        if re.search(r"\bcompany\b|\bbusiness\b", text):
            scope = "company"
        elif re.search(
            r"\bfounder\b|\bapplicant\b|\bpersonal\b", text
        ):
            scope = "founder"

        return {
            "canonical_field": "phone",
            "scope": scope,
            "matched": True,
        }

    # 3. Process the remaining field rules.
    for canonical_field, patterns in FIELD_RULES.items():

        if canonical_field in {"email", "phone"}:
            continue

        if not any(
            re.search(pattern, text)
            for pattern in patterns
        ):
            continue

        scope = detect_scope(text, all_form_text)

        if canonical_field == "founder_name":
            canonical_field = "name"
            scope = "founder"

        elif canonical_field == "company_name":
            canonical_field = "name"
            scope = "company"

        elif canonical_field in {
            "bio",
            "role",
            "experience_years",
            "education",
            "linkedin_url",
        }:
            scope = "founder"

        elif canonical_field in {
            "industry",
            "business_model",
            "description",
            "stage",
        }:
            scope = "company"

        elif canonical_field == "website_url":
            if re.search(r"\bcompany\b|\bbusiness\b", text):
                scope = "company"

        elif canonical_field == "name":
            scope = detect_scope(text, all_form_text)

        return {
            "canonical_field": canonical_field,
            "scope": scope,
            "matched": True,
        }

    return {
        "canonical_field": None,
        "scope": None,
        "matched": False,
    }


def build_question(field: dict, mapping: dict) -> str:
    label = (
        field.get("label")
        or field.get("placeholder")
        or field.get("name")
        or "Unknown field"
    )

    field_type = field.get("field_type", "text")

    scope = mapping.get("scope")
    canonical_field = mapping.get("canonical_field")

    if field_type in {"radio_group", "checkbox_group"}:
        options = [
            option.get("label") or option.get("value")
            for option in field.get("options", [])
            if isinstance(option, dict)
        ]

        option_text = ", ".join(
            str(option) for option in options if option
        )

        if field_type == "radio_group":
            return (
                f"Which option should be selected for '{label}'?"
                + (f" Available options: {option_text}." if option_text else "")
            )

        return (
            f"Which options apply to '{label}'?"
            + (f" Available options: {option_text}." if option_text else "")
        )

    if not canonical_field:
        return f"What information is required for the form field '{label}'?"

    if canonical_field == "name":
        if scope == "founder":
            return "What is the founder's full name?"

        if scope == "company":
            return "What is the company's name?"

        return f"What name is required for '{label}'? The entity type is unclear."

    question_templates = {
        "email": (
            "What is the founder's email address?"
            if scope == "founder"
            else "What is the company's email address?"
            if scope == "company"
            else "What email address should be entered?"
        ),
        "phone": (
            "What is the founder's phone number?"
            if scope == "founder"
            else "What is the company's phone number?"
            if scope == "company"
            else "What phone number should be entered?"
        ),
        "linkedin_url": "What is the founder's LinkedIn profile URL?",
        "website_url": "What is the company's website URL?",
        "location": "What is the relevant location or address?",
        "bio": "Describe the founder's professional background.",
        "industry": "What industry does the company operate in?",
        "business_model": "Describe the company's business model.",
        "description": "Describe the company and its product or service.",
        "stage": "What stage is the company currently at?",
        "role": "What is the founder's role in the company?",
        "experience_years": "How many years of professional experience does the founder have?",
        "education": "What is the founder's educational background?",
    }

    return question_templates.get(
        canonical_field,
        f"What information is required for '{label}'?",
    )

def build_matrix_rows(fields: list) -> dict:
    """
    Group individual radio controls belonging to matrix rows.

    Example:
    q7_q7_matrix5[0][0]
    q7_q7_matrix5[0][1]

    These become one logical row with the original field indexes.
    """

    groups = {}

    pattern = re.compile(
        r"^(?P<base>.+?)\[(?P<row>\d+)\]\[(?P<column>\d+)\]$"
    )

    for index, field in enumerate(fields):
        if field.get("field_type") != "radio":
            continue

        name = field.get("name") or ""
        match = pattern.match(name)

        if not match:
            continue

        key = (
            match.group("base"),
            int(match.group("row")),
        )

        groups.setdefault(key, []).append({
            "field_index": index,
            "column_index": int(match.group("column")),
            "field": field,
        })

    matrix_rows = {}
    consumed_indexes = set()

    for (base, row_index), members in groups.items():
        # A single radio control is not enough to identify a matrix row.
        if len(members) < 2:
            continue

        members.sort(key=lambda item: item["column_index"])

        first_index = members[0]["field_index"]
        first_field = members[0]["field"]

        options = []
        field_indexes = []

        for member in members:
            field = member["field"]
            field_indexes.append(member["field_index"])

            value = field.get("value")

            if value and value not in options:
                options.append(value)

        label = first_field.get("label") or ""

        # Remove the rating suffix from the first cell's label.
        first_value = first_field.get("value")

        if first_value and label.lower().endswith(first_value.lower()):
            label = label[:-len(first_value)].strip()

        matrix_rows[first_index] = {
            "field_index": first_index,
            "field_indexes": field_indexes,
            "label": label or f"Matrix row {row_index + 1}",
            "field_name": base,
            "field_type": "matrix_row",
            "required": any(
                member["field"].get("required", False)
                for member in members
            ),
            "is_hidden": False,
            "canonical_field": None,
            "scope": None,
            "interpreted_question": (
                f"Which rating should be selected for "
                f"'{label or f'Matrix row {row_index + 1}'}'?"
            ),
            "options": [
                {"label": option, "value": option}
                for option in options
            ],
            "review_status": "needs_selection_review",
        }

        consumed_indexes.update(field_indexes)

    return {
        "matrix_rows": matrix_rows,
        "consumed_indexes": consumed_indexes,
    }
def interpret_form(detected_form: dict) -> dict:
    """
    Convert one detected form into structured, interpretable fields.

    This function does not generate answers or select form options.
    """

    fields = detected_form.get("fields", [])

    all_form_text = normalize_text(" ".join(
        field_text(field) for field in fields
    ))

    matrix_data = build_matrix_rows(fields)
    matrix_rows = matrix_data["matrix_rows"]
    consumed_indexes = matrix_data["consumed_indexes"]

    interpreted_fields = []

    for index, field in enumerate(fields):

        # Add a matrix row once, at the position of its first control.
        if index in matrix_rows:
            interpreted_fields.append(matrix_rows[index])
            continue

        # The remaining controls in this matrix row are already grouped.
        if index in consumed_indexes:
            continue

        is_hidden = (
            field.get("is_hidden", False)
            or (field.get("field_type") or "").lower() == "hidden"
        )

        if is_hidden:
            mapping = {
                "matched": False,
                "canonical_field": None,
                "scope": None,
            }
            question = None
        else:
            mapping = identify_field(field, all_form_text)
            question = build_question(field, mapping)

        is_choice_group = field.get("field_type") in {
            "radio_group",
            "checkbox_group",
        }

        if is_hidden:
            review_status = "ignored_hidden_field"

        elif is_choice_group or (
            field.get("field_type") == "select"
            and field.get("options")
        ):
            review_status = "needs_selection_review"

        elif not mapping["matched"]:
            review_status = "manual_review"

        elif (
            mapping["canonical_field"] == "name"
            and not mapping["scope"]
        ):
            review_status = "manual_review"

        else:
            review_status = "ready_for_knowledge_lookup"

        interpreted_fields.append({
            "field_index": index,
            "label": field.get("label"),
            "field_name": field.get("name"),
            "field_type": field.get("field_type"),
            "required": field.get("required", False),
            "is_hidden": is_hidden,
            "canonical_field": mapping["canonical_field"],
            "scope": mapping["scope"],
            "interpreted_question": question,
            "options": field.get("options", []),
            "review_status": review_status,
        })

    return {
        "form_id": detected_form.get("form_id"),
        "form_name": detected_form.get("name"),
        "action": detected_form.get("action"),
        "method": detected_form.get("method"),
        "field_count": len(fields),
        "interpreted_fields": interpreted_fields,
    }