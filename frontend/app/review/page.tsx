
"use client";

import { useState } from "react";

const API =
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000/api/v1";

type Entity = {
  entity_id: number;
  name: string;
};

type Candidate = {
  source_type: string;
  source_id: number;
  field: string;
  value: string;
  verification_status?: string | null;
  provenance_type?: string | null;
  requires_review?: boolean;
  reason?: string;
};

type FieldResult = {
  field_index: number;
  field_indexes?: number[];
  field_type?: string;
  label: string;
  canonical_field?: string;
  scope?: string;
  required?: boolean;
  status?: string;
  message?: string;
  matched?: Candidate[];
  supplementary?: Candidate[];
  conflict?: boolean;
  options?: Array<{
    label: string;
    value: string;
  }>;
};

type LookupForm = {
  interpreted_form?: {
    interpreted_fields?: FieldResult[];
    [key: string]: unknown;
  };
  knowledge_lookup?: {
    results?: FieldResult[];
    available_entities?: {
      founders?: Entity[];
      companies?: Entity[];
    };
    selected_entities?: {
      founder_id?: number | null;
      company_id?: number | null;
    };
  };
};

type LookupResponse = {
  forms?: LookupForm[];
  available_entities?: {
    founders?: Entity[];
    companies?: Entity[];
  };
  message?: string;
};

type Decision = {
  status: "approved";
  candidate: Candidate;
};

type DetectedFile = {
  requested_url?: string;
  final_url: string;
  page_title?: string;
  forms: Array<{
    index?: number;
    form_id?: string | null;
    name?: string | null;
    action?: string | null;
    method?: string;
    enctype?: string;
    fields: Array<{
      tag?: string;
      field_type?: string;
      name?: string | null;
      field_id?: string | null;
      label?: string;
      placeholder?: string;
      required?: boolean;
      disabled?: boolean;
      readonly?: boolean;
      is_hidden?: boolean;
      value?: string;
      options?: Array<{
        text?: string;
        value?: string;
        disabled?: boolean;
      }>;
    }>;
  }>;
};

type BrowserSessionResponse = {
  success: boolean;
  session_id: string;
  report: {
    filled_count: number;
    skipped_count: number;
    submitted?: boolean;
  };
  browser_open: boolean;
  message: string;
};

export default function ReviewPage() {
  const [fileData, setFileData] =
    useState<DetectedFile | null>(null);

  const [fileName, setFileName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");

  const [founders, setFounders] = useState<Entity[]>([]);
  const [companies, setCompanies] = useState<Entity[]>([]);

  const [founderId, setFounderId] = useState("");
  const [companyId, setCompanyId] = useState("");

  const [lookup, setLookup] =
    useState<LookupResponse | null>(null);

  const [decisions, setDecisions] =
    useState<Record<string, Decision>>({});

  const [matrixSelections, setMatrixSelections] =
    useState<Record<string, string>>({});

  const [matrixDecisions, setMatrixDecisions] =
    useState<Record<string, string>>({});

  // Radio-group selection and approval are session-only.
  const [radioGroupSelections, setRadioGroupSelections] =
    useState<Record<string, string>>({});

  const [radioGroupDecisions, setRadioGroupDecisions] =
    useState<Record<string, string>>({});

  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const [browserSessionId, setBrowserSessionId] =
    useState("");

  async function request(
    path: string,
    options?: RequestInit
  ) {
    const response = await fetch(`${API}${path}`, options);

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const detail =
        data?.detail ||
        data?.message ||
        `Request failed (${response.status})`;

      throw new Error(
        typeof detail === "string"
          ? detail
          : JSON.stringify(detail)
      );
    }

    return data;
  }

  function resetApprovals() {
    setDecisions({});
    setMatrixSelections({});
    setMatrixDecisions({});
    setRadioGroupSelections({});
    setRadioGroupDecisions({});
  }

  function loadFile(
    event: React.ChangeEvent<HTMLInputElement>
  ) {
    const file = event.target.files?.[0];

    if (!file) return;

    if (browserSessionId) {
      setMessage("Close the browser session first.");
      event.target.value = "";
      return;
    }

    const reader = new FileReader();

    reader.onload = () => {
      try {
        const parsed = JSON.parse(
          String(reader.result)
        ) as DetectedFile;

        if (
          !parsed ||
          !Array.isArray(parsed.forms) ||
          !parsed.final_url
        ) {
          throw new Error("Invalid detected-form JSON.");
        }

        setFileData(parsed);
        setFileName(file.name);
        setLookup(null);

        resetApprovals();

        setFounders([]);
        setCompanies([]);

        setFounderId("");
        setCompanyId("");

        setMessage(
          `${file.name} loaded successfully.`
        );
      } catch (error) {
        setMessage(
          error instanceof Error
            ? error.message
            : "Could not read the JSON file."
        );
      }
    };

    reader.readAsText(file);
  }

  async function detectWebsite() {
    const url = websiteUrl.trim();

    if (!url) {
      setMessage("Enter a website URL first.");
      return;
    }

    if (!/^https?:\/\//i.test(url)) {
      setMessage(
        "Enter a valid URL starting with http:// or https://"
      );
      return;
    }

    if (browserSessionId) {
      setMessage("Close the browser session first.");
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      const result: DetectedFile = await request(
        "/forms/detect",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ url }),
        }
      );

      if (!Array.isArray(result.forms)) {
        throw new Error(
          "Invalid form detection response."
        );
      }

      setFileData(result);
      setFileName("Website detection");
      setLookup(null);

      resetApprovals();

      setFounders([]);
      setCompanies([]);

      setFounderId("");
      setCompanyId("");

      setMessage(
        `Detection completed. Found ${result.forms.length} form(s).`
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Website form detection failed."
      );
    } finally {
      setBusy(false);
    }
  }

  async function loadEntities() {
    if (!fileData) {
      setMessage("Load a detected form first.");
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      const result = await request(
        "/forms/lookup",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            ...fileData,
            selected_founder_id: null,
            selected_company_id: null,
          }),
        }
      );

      const available = result.available_entities || {};

      const founderList: Entity[] =
        available.founders || [];

      const companyList: Entity[] =
        available.companies || [];

      setFounders(founderList);
      setCompanies(companyList);

      setFounderId(
        founderList.length === 1
          ? String(founderList[0].entity_id)
          : ""
      );

      setCompanyId(
        companyList.length === 1
          ? String(companyList[0].entity_id)
          : ""
      );

      setLookup(null);
      resetApprovals();

      setMessage(
        `${founderList.length} founder(s) and ${companyList.length} compan(ies) available.`
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Could not load entities."
      );
    } finally {
      setBusy(false);
    }
  }

  async function findCandidates() {
    if (!fileData) {
      setMessage("Load a detected form first.");
      return;
    }

    setBusy(true);
    setMessage("");

    setLookup(null);
    resetApprovals();

    try {
      const result: LookupResponse = await request(
        "/forms/lookup",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            ...fileData,
            selected_founder_id: founderId
              ? Number(founderId)
              : null,
            selected_company_id: companyId
              ? Number(companyId)
              : null,
          }),
        }
      );

      setLookup(result);

      setMessage(
        "Lookup completed. Review the matched information below."
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Candidate lookup failed."
      );
    } finally {
      setBusy(false);
    }
  }

  function getFields(form: LookupForm): FieldResult[] {
    const results = form.knowledge_lookup?.results;

    return Array.isArray(results) ? results : [];
  }

  function getForms(): LookupForm[] {
    return Array.isArray(lookup?.forms)
      ? lookup.forms
      : [];
  }

  function setDecision(
    formIndex: number,
    fieldIndex: number,
    candidate: Candidate
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setDecisions((previous) => ({
      ...previous,
      [key]: {
        status: "approved",
        candidate,
      },
    }));

    setMessage(
      `Candidate approved for field ${fieldIndex}.`
    );
  }

  function clearDecision(
    formIndex: number,
    fieldIndex: number
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setDecisions((previous) => {
      const updated = { ...previous };
      delete updated[key];
      return updated;
    });

    setMessage("Approval cleared.");
  }

  function setMatrixSelection(
    formIndex: number,
    fieldIndex: number,
    value: string
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setMatrixSelections((previous) => ({
      ...previous,
      [key]: value,
    }));

    setMatrixDecisions((previous) => {
      const updated = { ...previous };
      delete updated[key];
      return updated;
    });
  }

  function approveMatrixSelection(
    formIndex: number,
    fieldIndex: number
  ) {
    const key = `${formIndex}-${fieldIndex}`;
    const value = matrixSelections[key];

    if (!value) {
      setMessage("Select a matrix rating first.");
      return;
    }

    setMatrixDecisions((previous) => ({
      ...previous,
      [key]: value,
    }));

    setMessage(`Matrix rating approved: ${value}.`);
  }

  function clearMatrixApproval(
    formIndex: number,
    fieldIndex: number
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setMatrixDecisions((previous) => {
      const updated = { ...previous };
      delete updated[key];
      return updated;
    });

    setMessage("Matrix rating approval cleared.");
  }

  // Changing a radio-group selection invalidates its previous approval.
  function setRadioGroupSelection(
    formIndex: number,
    fieldIndex: number,
    value: string
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setRadioGroupSelections((previous) => ({
      ...previous,
      [key]: value,
    }));

    setRadioGroupDecisions((previous) => {
      const updated = { ...previous };
      delete updated[key];
      return updated;
    });
  }

  function approveRadioGroupSelection(
    formIndex: number,
    fieldIndex: number
  ) {
    const key = `${formIndex}-${fieldIndex}`;
    const value = radioGroupSelections[key];

    if (!value) {
      setMessage("Select a radio-group option first.");
      return;
    }

    const detectedField =
      fileData?.forms[formIndex]?.fields[fieldIndex];

    if (
      !detectedField ||
      detectedField.field_type !== "radio_group"
    ) {
      setMessage(
        "Could not verify the original radio-group field."
      );
      return;
    }

    const matchingOptions = (
      detectedField.options || []
    ).filter(
      (option) =>
        option.value === value &&
        !option.disabled
    );

    if (matchingOptions.length !== 1) {
      setMessage(
        "The selected value is not a unique enabled radio-group option."
      );
      return;
    }

    setRadioGroupDecisions((previous) => ({
      ...previous,
      [key]: value,
    }));

    setMessage(`Radio-group option approved: ${value}.`);
  }

  function clearRadioGroupApproval(
    formIndex: number,
    fieldIndex: number
  ) {
    const key = `${formIndex}-${fieldIndex}`;

    setRadioGroupDecisions((previous) => {
      const updated = { ...previous };
      delete updated[key];
      return updated;
    });

    setMessage("Radio-group approval cleared.");
  }

  async function fillApprovedFields(formIndex: number) {
    if (!fileData || !lookup) {
      setMessage(
        "Load a form and retrieve candidates first."
      );
      return;
    }

    if (browserSessionId) {
      setMessage(
        "Close the existing browser session first."
      );
      return;
    }

    const detectedForm = fileData.forms[formIndex];

    if (!detectedForm) {
      setMessage("Detected form was not found.");
      return;
    }

    // Collect explicitly approved candidate fields.
    const candidateApprovedFields = Object.entries(decisions)
      .filter(
        ([key]) =>
          Number(key.split("-")[0]) === formIndex
      )
      .map(([key, decision]) => ({
        field_index: Number(key.split("-")[1]),
        value: decision.candidate.value,
      }));

    const interpretedFields =
      lookup.forms?.[formIndex]?.interpreted_form
        ?.interpreted_fields;

    if (!Array.isArray(interpretedFields)) {
      setMessage(
        "Interpreted form fields were not found."
      );
      return;
    }

    // Convert approved matrix ratings into original radio indexes.
    const matrixApprovedFields: Array<{
      field_index: number;
      value: string;
    }> = [];

    const approvedMatrixEntries = Object.entries(matrixDecisions)
      .filter(
        ([key]) =>
          Number(key.split("-")[0]) === formIndex
      );

    for (const [key, approvedValue] of approvedMatrixEntries) {
      const matrixFieldIndex = Number(key.split("-")[1]);

      const matrixField = interpretedFields.find(
        (field) =>
          field.field_index === matrixFieldIndex &&
          field.field_type === "matrix_row"
      );

      if (
        !matrixField ||
        !matrixField.field_indexes ||
        !matrixField.options
      ) {
        setMessage(
          `Could not identify approved matrix row ${matrixFieldIndex}.`
        );
        return;
      }

      const optionIndex = matrixField.options.findIndex(
        (option) => option.value === approvedValue
      );

      if (optionIndex === -1) {
        setMessage(
          `Approved rating "${approvedValue}" is not a valid option for ${matrixField.label}.`
        );
        return;
      }

      const originalFieldIndex =
        matrixField.field_indexes[optionIndex];

      const originalRadioField =
        detectedForm.fields[originalFieldIndex];

      if (
        !originalRadioField ||
        originalRadioField.field_type !== "radio" ||
        originalRadioField.value !== approvedValue
      ) {
        setMessage(
          `Could not verify the original radio field for ${matrixField.label}.`
        );
        return;
      }

      matrixApprovedFields.push({
        field_index: originalFieldIndex,
        value: approvedValue,
      });
    }

    // Collect explicitly approved radio-group fields.
    const radioGroupApprovedFields: Array<{
      field_index: number;
      value: string;
    }> = [];

    const approvedRadioGroupEntries = Object.entries(
      radioGroupDecisions
    ).filter(
      ([key]) =>
        Number(key.split("-")[0]) === formIndex
    );

    for (const [key, approvedValue] of approvedRadioGroupEntries) {
      const fieldIndex = Number(key.split("-")[1]);

      const interpretedField = interpretedFields.find(
        (field) =>
          field.field_index === fieldIndex &&
          field.field_type === "radio_group"
      );

      const originalField = detectedForm.fields[fieldIndex];

      if (
        !interpretedField ||
        !originalField ||
        originalField.field_type !== "radio_group"
      ) {
        setMessage(
          `Could not verify radio-group field ${fieldIndex}.`
        );
        return;
      }

      const matchingOptions = (
        originalField.options || []
      ).filter(
        (option) =>
          option.value === approvedValue &&
          !option.disabled
      );

      if (matchingOptions.length !== 1) {
        setMessage(
          `Approved option "${approvedValue}" is not a unique enabled option for ${interpretedField.label}.`
        );
        return;
      }

      radioGroupApprovedFields.push({
        field_index: fieldIndex,
        value: approvedValue,
      });
    }

    // Combine all three approval types.
    const approvedFields = [
      ...candidateApprovedFields,
      ...matrixApprovedFields,
      ...radioGroupApprovedFields,
    ];

    if (!approvedFields.length) {
      setMessage(
        "Approve at least one candidate, matrix rating, or radio-group option first."
      );
      return;
    }

    // Prevent duplicate original field indexes.
    const approvedIndexes = approvedFields.map(
      (field) => field.field_index
    );

    if (
      new Set(approvedIndexes).size !==
      approvedIndexes.length
    ) {
      setMessage(
        "Duplicate approved field indexes were detected. Review your approvals."
      );
      return;
    }

    const isLocalFixture =
      fileData.final_url ===
      "local://startup_funding_application";

    const isPublicUrl =
      /^https?:\/\//i.test(fileData.final_url);

    if (!isLocalFixture && !isPublicUrl) {
      setMessage("Unsupported form URL.");
      return;
    }

    const endpoint = isLocalFixture
      ? "/forms/local-autofill-session"
      : "/forms/autofill-session";

    setBusy(true);
    setMessage("");

    try {
      const result: BrowserSessionResponse =
        await request(endpoint, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            final_url: fileData.final_url,
            form_index: formIndex,
            detected_form: detectedForm,
            approved_fields: approvedFields,
          }),
        });

      setBrowserSessionId(result.session_id);

      setMessage(
        `${result.report.filled_count} approved field(s) filled. The application has not been submitted.`
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Browser session failed."
      );
    } finally {
      setBusy(false);
    }
  }

  async function closeBrowserSession() {
    if (!browserSessionId) return;

    setBusy(true);

    try {
      await request(
        `/forms/autofill-session/${browserSessionId}/close`,
        { method: "POST" }
      );

      setBrowserSessionId("");

      setMessage("Browser session closed.");
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Could not close browser session."
      );
    } finally {
      setBusy(false);
    }
  }

  const forms = getForms();

  return (
    <main className="shell">
      <header className="top">
        <div>
          <div className="small muted">
            UNIVERSAL APPLICATION AGENT / PHASE 3
          </div>

          <h1>Application Form Review</h1>

          <p className="muted">
            Detect forms, retrieve matching knowledge,
            approve candidates, and fill approved fields.
          </p>
        </div>

        <div className="row">
          <span className="pill">Local development</span>

          <a
            href="http://127.0.0.1:8000/docs"
            target="_blank"
            rel="noreferrer"
          >
            API docs ↗
          </a>
        </div>
      </header>

      {message && (
        <div className="notice">
          {message}
        </div>
      )}

      {browserSessionId && (
        <section className="card">
          <h2>Browser session active</h2>

          <p className="muted">
            Review the visible browser. The application
            has not been submitted.
          </p>

          <button
            className="btn secondary"
            type="button"
            onClick={closeBrowserSession}
            disabled={busy}
          >
            {busy
              ? "Closing..."
              : "Close browser session"}
          </button>
        </section>
      )}

      <section className="card">
        <h2>1. Detect a website form</h2>

        <p className="muted small">
          Enter a public website URL. The backend will open
          the page and detect its available forms.
        </p>

        <div className="field">
          <label>Website URL</label>

          <input
            type="url"
            placeholder="https://example.com/application"
            value={websiteUrl}
            onChange={(e) =>
              setWebsiteUrl(e.target.value)
            }
            disabled={busy || Boolean(browserSessionId)}
          />
        </div>

        <button
          type="button"
          className="btn"
          onClick={detectWebsite}
          disabled={
            busy ||
            Boolean(browserSessionId) ||
            !websiteUrl.trim()
          }
        >
          {busy ? "Detecting..." : "Detect website form"}
        </button>
      </section>

      <section className="card">
        <h2>2. Load detected form</h2>

        <p className="muted small">
          Select the detected_form.json file generated
          by your form detection workflow.
        </p>

        <div className="field">
          <label>Detected form JSON</label>

          <input
            type="file"
            accept=".json,application/json"
            onChange={loadFile}
            disabled={
              busy || Boolean(browserSessionId)
            }
          />
        </div>

        {fileData && (
          <div className="notice">
            <strong>Loaded:</strong> {fileName}
            <br />

            <strong>URL:</strong> {fileData.final_url}
            <br />

            <strong>Page:</strong>{" "}
            {fileData.page_title || "Not provided"}
            <br />

            <strong>Forms:</strong> {fileData.forms.length}
          </div>
        )}
      </section>

      <section className="card">
        <h2>3. Select application entities</h2>

        <p className="muted small">
          Choose the founder and company whose stored
          information should be used for this application.
        </p>

        <button
          type="button"
          className="btn"
          onClick={loadEntities}
          disabled={
            !fileData ||
            busy ||
            Boolean(browserSessionId)
          }
        >
          {busy
            ? "Loading..."
            : "Load available entities"}
        </button>

        <div className="grid">
          <div className="field">
            <label>Founder</label>

            <select
              value={founderId}
              onChange={(e) =>
                setFounderId(e.target.value)
              }
              disabled={
                busy || Boolean(browserSessionId)
              }
            >
              <option value="">Select founder</option>

              {founders.map((item) => (
                <option
                  key={item.entity_id}
                  value={item.entity_id}
                >
                  {item.name}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Company</label>

            <select
              value={companyId}
              onChange={(e) =>
                setCompanyId(e.target.value)
              }
              disabled={
                busy || Boolean(browserSessionId)
              }
            >
              <option value="">Select company</option>

              {companies.map((item) => (
                <option
                  key={item.entity_id}
                  value={item.entity_id}
                >
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <button
          type="button"
          className="btn"
          onClick={findCandidates}
          disabled={
            !fileData ||
            busy ||
            Boolean(browserSessionId)
          }
        >
          {busy
            ? "Searching..."
            : "Find matching candidates"}
        </button>
      </section>

      {lookup && (
        <section className="card wide">
          <h2>4. Review and approve fields</h2>

          <p className="muted small">
            Approvals apply only to this frontend review
            session. They do not permanently verify
            EvidenceRecords.
          </p>

          {forms.length === 0 && (
            <p className="empty">
              No form results were returned.
            </p>
          )}

          {forms.map((form, position) => {
            const formIndex = position;
            const fields = getFields(form);

            return (
              <div className="card" key={formIndex}>
                <h2>Form {formIndex + 1}</h2>

                {fields.length === 0 && (
                  <p className="empty">
                    No field results were returned for this form.
                  </p>
                )}

                {fields.map((field) => {
                  const key =
                    `${formIndex}-${field.field_index}`;

                  const candidates =
                    Array.isArray(field.matched)
                      ? field.matched
                      : [];

                  const decision = decisions[key];

                  const matrixApproval =
                    matrixDecisions[key];

                  const radioGroupApproval =
                    radioGroupDecisions[key];

                  return (
                    <div className="item" key={key}>
                      <h3>
                        {field.label ||
                          `Field ${field.field_index}`}
                        {field.required ? " *" : ""}
                      </h3>

                      <p className="muted small">
                        Field index: {field.field_index}
                        {" · "}
                        {field.scope || "Unclassified"}
                        {" · "}
                        Status: {field.status || "Unknown"}
                      </p>

                      {field.message && (
                        <p className="notice">
                          {field.message}
                        </p>
                      )}

                      {field.field_type === "matrix_row" ? (
                        <div className="card">
                          <p className="muted small">
                            Select one rating for this matrix
                            question. Your selection must be
                            explicitly approved before autofill.
                          </p>

                          <div className="field">
                            <label>Rating</label>

                            <select
                              value={matrixSelections[key] || ""}
                              onChange={(e) =>
                                setMatrixSelection(
                                  formIndex,
                                  field.field_index,
                                  e.target.value
                                )
                              }
                              disabled={
                                busy ||
                                Boolean(browserSessionId)
                              }
                            >
                              <option value="">
                                Select a rating
                              </option>

                              {(field.options || []).map(
                                (option) => (
                                  <option
                                    key={option.value}
                                    value={option.value}
                                  >
                                    {option.label}
                                  </option>
                                )
                              )}
                            </select>
                          </div>

                          <div className="row">
                            <button
                              type="button"
                              className="btn"
                              onClick={() =>
                                approveMatrixSelection(
                                  formIndex,
                                  field.field_index
                                )
                              }
                              disabled={
                                busy ||
                                Boolean(browserSessionId) ||
                                !matrixSelections[key]
                              }
                            >
                              {matrixApproval
                                ? "Rating approved"
                                : "Approve rating"}
                            </button>

                            {matrixApproval && (
                              <button
                                type="button"
                                className="btn secondary"
                                onClick={() =>
                                  clearMatrixApproval(
                                    formIndex,
                                    field.field_index
                                  )
                                }
                                disabled={
                                  busy ||
                                  Boolean(browserSessionId)
                                }
                              >
                                Clear approval
                              </button>
                            )}
                          </div>

                          {matrixApproval && (
                            <p className="muted small">
                              Approved rating:{" "}
                              <strong>
                                {matrixApproval}
                              </strong>
                            </p>
                          )}
                        </div>
                      ) : field.field_type === "radio_group" ? (
                        <div className="card">
                          <p className="muted small">
                            Select one radio-group option.
                            Only an explicitly approved selection
                            can be filled.
                          </p>

                          <div className="field">
                            <label>Radio-group option</label>

                            <select
                              value={
                                radioGroupSelections[key] || ""
                              }
                              onChange={(e) =>
                                setRadioGroupSelection(
                                  formIndex,
                                  field.field_index,
                                  e.target.value
                                )
                              }
                              disabled={
                                busy ||
                                Boolean(browserSessionId)
                              }
                            >
                              <option value="">
                                Select an option
                              </option>

                              {(field.options || []).map(
                                (option) => (
                                  <option
                                    key={option.value}
                                    value={option.value}
                                  >
                                    {option.label}
                                  </option>
                                )
                              )}
                            </select>
                          </div>

                          <div className="row">
                            <button
                              type="button"
                              className="btn"
                              onClick={() =>
                                approveRadioGroupSelection(
                                  formIndex,
                                  field.field_index
                                )
                              }
                              disabled={
                                busy ||
                                Boolean(browserSessionId) ||
                                !radioGroupSelections[key]
                              }
                            >
                              {radioGroupApproval
                                ? "Option approved"
                                : "Approve selection"}
                            </button>

                            {radioGroupApproval && (
                              <button
                                type="button"
                                className="btn secondary"
                                onClick={() =>
                                  clearRadioGroupApproval(
                                    formIndex,
                                    field.field_index
                                  )
                                }
                                disabled={
                                  busy ||
                                  Boolean(browserSessionId)
                                }
                              >
                                Clear approval
                              </button>
                            )}
                          </div>

                          {radioGroupApproval && (
                            <p className="muted small">
                              Approved option:{" "}
                              <strong>
                                {radioGroupApproval}
                              </strong>
                            </p>
                          )}
                        </div>
                      ) : (
                        <>
                          {candidates.length === 0 && (
                            <p className="empty">
                              No directly matched candidate found.
                            </p>
                          )}

                          {candidates.map(
                            (candidate, index) => {
                              const isApproved =
                                decision?.candidate.source_type ===
                                  candidate.source_type &&
                                decision?.candidate.source_id ===
                                  candidate.source_id &&
                                decision?.candidate.field ===
                                  candidate.field &&
                                decision?.candidate.value ===
                                  candidate.value;

                              return (
                                <div
                                  className="card"
                                  key={`${candidate.source_type}-${candidate.source_id}-${candidate.field}-${index}`}
                                >
                                  <p>
                                    <strong>
                                      Candidate value:
                                    </strong>{" "}
                                    {candidate.value}
                                  </p>

                                  <p className="muted small">
                                    Source: {candidate.source_type}
                                    {" · "}
                                    Source ID: {candidate.source_id}
                                  </p>

                                  <p className="muted small">
                                    Original field: {candidate.field}
                                  </p>

                                  {candidate.verification_status && (
                                    <p className="muted small">
                                      Verification:{" "}
                                      {candidate.verification_status}
                                    </p>
                                  )}

                                  {candidate.provenance_type && (
                                    <p className="muted small">
                                      Provenance:{" "}
                                      {candidate.provenance_type}
                                    </p>
                                  )}

                                  <div className="row">
                                    <button
                                      type="button"
                                      className="btn"
                                      onClick={() =>
                                        setDecision(
                                          formIndex,
                                          field.field_index,
                                          candidate
                                        )
                                      }
                                      disabled={
                                        busy ||
                                        Boolean(browserSessionId)
                                      }
                                    >
                                      {isApproved
                                        ? "Approved"
                                        : "Approve candidate"}
                                    </button>

                                    {isApproved && (
                                      <button
                                        type="button"
                                        className="btn secondary"
                                        onClick={() =>
                                          clearDecision(
                                            formIndex,
                                            field.field_index
                                          )
                                        }
                                        disabled={
                                          busy ||
                                          Boolean(browserSessionId)
                                        }
                                      >
                                        Clear approval
                                      </button>
                                    )}
                                  </div>
                                </div>
                              );
                            }
                          )}

                          {decision && (
                            <p className="muted small">
                              Approved value:{" "}
                              <strong>
                                {decision.candidate.value}
                              </strong>
                            </p>
                          )}
                        </>
                      )}

                      {Array.isArray(field.supplementary) &&
                        field.supplementary.length > 0 && (
                          <p className="muted small">
                            {field.supplementary.length} supplementary
                            record(s) require manual review and are
                            not automatically approved.
                          </p>
                        )}
                    </div>
                  );
                })}

                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    fillApprovedFields(formIndex)
                  }
                  disabled={
                    busy ||
                    Boolean(browserSessionId) ||
                    !fields.some((field) => {
                      const key =
                        `${formIndex}-${field.field_index}`;

                      return (
                        decisions[key]?.status === "approved" ||
                        Boolean(matrixDecisions[key]) ||
                        Boolean(radioGroupDecisions[key])
                      );
                    })
                  }
                >
                  {busy
                    ? "Starting browser..."
                    : "Fill approved fields in browser"}
                </button>
              </div>
            );
          })}
        </section>
      )}

      <section className="card">
        <h2>Important safety information</h2>

        <ul>
          <li>
            Only explicitly approved candidate values are filled.
          </li>
          <li>
            Matrix ratings require separate explicit approval.
          </li>
          <li>
            Radio-group options require separate explicit approval.
          </li>
          <li>
            Approvals are temporary frontend decisions.
          </li>
          <li>
            The local workflow uses the fixed local HTML fixture.
          </li>
          <li>
            Review the visible browser before taking further action.
          </li>
          <li>
            The application is never automatically submitted.
          </li>
        </ul>
      </section>
    </main>
  );
}
