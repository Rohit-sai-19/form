
import logging
import ipaddress
import socket
from urllib.parse import urlparse

from playwright.sync_api import (
    sync_playwright,
    Error as PlaywrightError,
)

logger = logging.getLogger(__name__)


class FormDetectionError(Exception):
    pass


class UnsafeURLError(FormDetectionError):
    pass


def validate_public_url(url: str) -> None:
    """Allow HTTP/HTTPS URLs resolving only to public IP addresses."""

    try:
        parsed = urlparse(url)

        if parsed.scheme not in {"http", "https"}:
            raise UnsafeURLError("Only HTTP and HTTPS URLs are allowed.")

        if not parsed.hostname:
            raise UnsafeURLError("The URL must contain a hostname.")

        if parsed.username or parsed.password:
            raise UnsafeURLError("URLs containing credentials are not allowed.")

        if parsed.port and parsed.port not in {80, 443}:
            raise UnsafeURLError("Only ports 80 and 443 are allowed.")

        hostname = parsed.hostname

        try:
            addresses = [ipaddress.ip_address(hostname)]
        except ValueError:
            results = socket.getaddrinfo(
                hostname,
                parsed.port or (443 if parsed.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
            addresses = [
                ipaddress.ip_address(result[4][0])
                for result in results
            ]

        if not addresses:
            raise UnsafeURLError("Hostname did not resolve.")

        if any(not address.is_global for address in addresses):
            raise UnsafeURLError(
                "The URL resolves to a non-public IP address."
            )

    except UnsafeURLError:
        raise
    except (ValueError, socket.gaierror, OSError) as exc:
        raise UnsafeURLError(
            "The URL hostname could not be validated."
        ) from exc



EXTRACTION_SCRIPT = r"""
() => {
    const clean = (value) => {
        if (!value) return null;
        const result = String(value).replace(/\s+/g, " ").trim();
        return result || null;
    };

    function getLabel(element, includeGroupLabel = true) {
    // Jotform matrix controls have meaningful aria-label values,
    // while their associated labels may contain only numbers.
    if (element.closest(".form-matrix-table")) {
        const matrixLabel = clean(
            element.getAttribute("aria-label")
        );
        if (matrixLabel) return matrixLabel;
    }

    if (element.labels && element.labels.length) {
        const text = [...element.labels]
            .map(label => clean(label.innerText || label.textContent))
            .filter(Boolean)
            .join(" ");

        if (text) return text;
    }

    const ariaLabel = clean(element.getAttribute("aria-label"));
    if (ariaLabel) return ariaLabel;

    const labelledBy = element.getAttribute("aria-labelledby");

    if (labelledBy) {
        const text = labelledBy
            .split(/\s+/)
            .map(id => document.getElementById(id))
            .filter(Boolean)
            .map(node => clean(node.innerText || node.textContent))
            .filter(Boolean)
            .join(" ");

        if (text) return text;
    }

    if (includeGroupLabel) {
        const fieldset = element.closest("fieldset");

        if (fieldset) {
            const legend = fieldset.querySelector("legend");
            if (legend) {
                const text = clean(
                    legend.innerText || legend.textContent
                );
                if (text) return text;
            }
        }
    }

    return null;
}


    function getGroupLabel(elements) {
    const first = elements[0];

    const fieldset = first.closest("fieldset");

    if (fieldset) {
        const legend = fieldset.querySelector("legend");
        if (legend) {
            const text = clean(
                legend.innerText || legend.textContent
            );
            if (text) return text;
        }
    }

    const group = first.closest(
        "[role='radiogroup'], [role='group']"
    );

    if (group) {
        const labelledBy = group.getAttribute("aria-labelledby");

        if (labelledBy) {
            const text = labelledBy
                .split(/\s+/)
                .map(id => document.getElementById(id))
                .filter(Boolean)
                .map(node => clean(node.innerText || node.textContent))
                .filter(Boolean)
                .join(" ");

            if (text) return text;
        }

        const ariaLabel = clean(
            group.getAttribute("aria-label")
        );

        if (ariaLabel) return ariaLabel;
    }

    return null;
}

    function getHelpText(element) {
        const describedBy = element.getAttribute("aria-describedby");

        if (describedBy) {
            const text = describedBy
                .split(/\s+/)
                .map(id => document.getElementById(id))
                .filter(Boolean)
                .map(node => clean(node.innerText || node.textContent))
                .filter(Boolean)
                .join(" ");

            if (text) return text;
        }

        const parent = element.parentElement;

        if (parent) {
            const help = parent.querySelector(
                "small, .help-text, .hint, [role='note']"
            );

            if (help) {
                return clean(help.innerText || help.textContent);
            }
        }

        return null;
    }

    function getOptions(element) {
        if (element.tagName === "SELECT") {
            return [...element.options].map(option => ({
                label: clean(option.label || option.textContent) || "",
                value: option.value,
                selected: option.selected,
                disabled: option.disabled
            }));
        }

        if (
            element.type === "radio" ||
            element.type === "checkbox"
        ) {
            return [{
                label: getLabel(element, false) || element.value || "",
                value: element.value,
                selected: element.checked,
                disabled: element.disabled
            }];
        }

        return [];
    }

    function getField(element) {
        const tag = element.tagName.toLowerCase();

        const fieldType = tag === "input"
            ? (element.type || "text").toLowerCase()
            : tag;
        

        const isHidden =
            fieldType === "hidden" ||
            (() => {
                let current = element;

                while (current) {
                    const style = window.getComputedStyle(current);

                    if (
                        style.display === "none" ||
                        style.visibility === "hidden" ||
                        style.visibility === "collapse"
                    ) {
                        return true;
                    }

                    current = current.parentElement;
                }

                return element.getClientRects().length === 0;
            })();

        return {
            tag,
            field_type: fieldType,
            name: element.name || null,
            field_id: element.id || null,
            label: getLabel(element),
            placeholder: element.getAttribute("placeholder"),
            required: Boolean(element.required),
            disabled: Boolean(element.disabled),
            readonly: Boolean(element.readOnly),
            is_hidden: isHidden,
            value: (
                fieldType === "password" ||
                fieldType === "file"
            ) ? null : (element.value ?? null),
            options: getOptions(element),
            min_value: element.getAttribute("min"),
            max_value: element.getAttribute("max"),
            min_length: element.minLength >= 0
                ? element.minLength : null,
            max_length: element.maxLength >= 0
                ? element.maxLength : null,
            pattern: element.getAttribute("pattern"),
            help_text: getHelpText(element)
        };
    }

    function groupFields(elements) {
        const fields = elements.map(getField);
        const grouped = [];
        const processed = new Set();

        for (let i = 0; i < elements.length; i++) {
            if (processed.has(i)) continue;

            const element = elements[i];
            const field = fields[i];

            const isGroupable = (
                element.type === "radio" ||
                element.type === "checkbox"
            );

            const name = element.name;

            if (!isGroupable || !name) {
                grouped.push(field);
                processed.add(i);
                continue;
            }

            const groupElements = [];
            const groupFieldsList = [];

            const container = element.closest(
                "fieldset, [role='radiogroup'], [role='group']"
            );

            for (let j = i; j < elements.length; j++) {
                const candidate = elements[j];

                if (
                    !processed.has(j) &&
                    candidate.type === element.type &&
                    candidate.name === name &&
                    candidate.closest(
                        "fieldset, [role='radiogroup'], [role='group']"
                    ) === container
                ) {
                    groupElements.push(candidate);
                    groupFieldsList.push(fields[j]);
                    processed.add(j);
                }
            }

            // Keep single controls as ordinary fields.
            if (groupElements.length < 2) {
                grouped.push(field);
                continue;
            }

            const firstField = groupFieldsList[0];

            grouped.push({
                tag: "input",
                field_type: element.type + "_group",
                name: name,
                field_id: firstField.field_id,
                label: getGroupLabel(groupElements),
                placeholder: null,
                required: groupElements.some(el => el.required),
                disabled: groupElements.every(el => el.disabled),
                readonly: groupElements.every(el => el.readOnly),
                value: null,
                options: groupFieldsList.flatMap(f => f.options),
                min_value: null,
                max_value: null,
                min_length: null,
                max_length: null,
                pattern: null,
                help_text: groupFieldsList.find(
                    f => f.help_text
                )?.help_text || null
            });
        }

        return grouped;
    }

    return [...document.forms].slice(0, 20).map((form, index) => {
        const elements = [
            ...form.querySelectorAll("input, select, textarea")
        ].slice(0, 100);

        const buttons = [
            ...form.querySelectorAll(
                "button, input[type='submit'], input[type='image']"
            )
        ].map(button => clean(
            button.innerText ||
            button.value ||
            button.getAttribute("aria-label")
        )).filter(Boolean);

        return {
            index,
            form_id: form.id || null,
            name: form.getAttribute("name"),
            action: form.action || window.location.href,
            method: (form.method || "get").toLowerCase(),
            enctype: form.enctype || "",
            fields: groupFields(elements),
            submit_buttons: buttons
        };
    });
}
"""



def detect_forms(url: str) -> dict:
    validate_public_url(url)

    warnings = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                context = browser.new_context(
                    accept_downloads=False
                )

                try:
                    page = context.new_page()
                    page.set_default_navigation_timeout(20000)
                    page.set_default_timeout(10000)

                    def protect_request(route):
                        try:
                            validate_public_url(route.request.url)
                            route.continue_()
                        except Exception:
                            route.abort()

                    page.route("**/*", protect_request)

                    response = page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=20000,
                    )

                    if response and response.status >= 400:
                        raise FormDetectionError(
                            f"Webpage returned HTTP {response.status}."
                        )

                    page.wait_for_timeout(1000)

                    page_title = page.title()
                    final_url = page.url

                    validate_public_url(final_url)

                    forms = page.evaluate(EXTRACTION_SCRIPT)

                    if len(forms) >= 20:
                        warnings.append(
                            "Form count limited to the first 20 forms."
                        )

                    if not forms:
                        warnings.append(
                            "No HTML forms detected. "
                            "The page may use a custom JavaScript interface."
                        )

                    for form in forms:
                        if len(form["fields"]) >= 100:
                            warnings.append(
                                f"Form {form['index']} was limited "
                                "to its first 100 fields."
                            )

                    return {
                        "requested_url": url,
                        "final_url": final_url,
                        "page_title": page_title,
                        "form_count": len(forms),
                        "forms": forms,
                        "warnings": warnings,
                    }

                finally:
                    context.close()

            finally:
                browser.close()

    except (FormDetectionError, UnsafeURLError):
        raise

    except PlaywrightError as exc:
        logger.exception("Playwright form detection error")
        raise FormDetectionError(
            f"Playwright error: {type(exc).__name__}: {str(exc)[:300]}"
        ) from exc

    except Exception as exc:
        logger.exception(
            "Unexpected form detection error: %s",
            type(exc).__name__,
        )
        raise FormDetectionError(
            f"Form detection failed: {type(exc).__name__}: {repr(exc)[:300]}"
        ) from exc
