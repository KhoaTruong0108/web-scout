"""
web_scout.form_filler – detect, fill, and submit HTML forms.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from .utils import build_default_headers, normalize_url


class FormFillerError(Exception):
    """Raised when a form operation cannot be completed."""


@dataclass
class FormField:
    """Represents a single input field within an HTML form.

    Attributes
    ----------
    name:
        The ``name`` attribute of the field.
    field_type:
        The normalised input type (``"text"``, ``"password"``, ``"email"``,
        ``"checkbox"``, ``"radio"``, ``"select"``, ``"textarea"``, …).
    value:
        Current default value (may be empty).
    options:
        For ``"select"`` and ``"radio"`` fields: list of ``(value, label)``
        pairs that the user may choose from.
    required:
        Whether the field carries the ``required`` attribute.
    """

    name: str
    field_type: str
    value: str = ""
    options: list[tuple[str, str]] = field(default_factory=list)
    required: bool = False


@dataclass
class Form:
    """Represents a parsed HTML ``<form>`` element.

    Attributes
    ----------
    action:
        Absolute submission URL derived from the form's ``action`` attribute.
    method:
        HTTP method (``"GET"`` or ``"POST"``).
    enctype:
        Encoding type (``"application/x-www-form-urlencoded"`` or
        ``"multipart/form-data"``).
    fields:
        Ordered list of :class:`FormField` objects discovered in the form.
    """

    action: str
    method: str = "POST"
    enctype: str = "application/x-www-form-urlencoded"
    fields: list[FormField] = field(default_factory=list)

    def field_names(self) -> list[str]:
        """Return a list of all field names in the form."""
        return [f.name for f in self.fields]

    def get_field(self, name: str) -> FormField | None:
        """Return the :class:`FormField` with the given *name*, or *None*."""
        for f in self.fields:
            if f.name == name:
                return f
        return None


class FormFiller:
    """Detect, fill, and submit HTML forms.

    Parameters
    ----------
    session:
        An existing ``requests.Session`` to reuse.  A new one is created when
        *None*.
    headers:
        Extra headers merged into the default set.
    timeout:
        Default request timeout in seconds.

    Examples
    --------
    >>> filler = FormFiller()
    >>> filler.load("https://example.com/login")
    >>> forms = filler.get_forms()
    >>> filler.fill(forms[0], {"username": "alice", "password": "secret"})
    >>> response = filler.submit(forms[0])
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15.0,
    ) -> None:
        self._session: requests.Session = session or requests.Session()
        self._session.headers.update(build_default_headers(headers))
        self.timeout = timeout
        self._url: str = ""
        self._soup: BeautifulSoup | None = None

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load(self, url: str) -> "FormFiller":
        """Fetch *url* and parse it ready for :meth:`get_forms`.

        Parameters
        ----------
        url:
            URL of the page containing the form(s).

        Returns
        -------
        FormFiller
            *self*.

        Raises
        ------
        FormFillerError
            On HTTP or network errors.
        """
        try:
            response = self._session.get(url, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise FormFillerError(f"Failed to fetch {url!r}: {exc}") from exc
        self._url = response.url
        self._soup = BeautifulSoup(response.text, "lxml")
        return self

    def load_html(self, html: str, base_url: str = "") -> "FormFiller":
        """Parse raw *html* instead of fetching a URL.

        Parameters
        ----------
        html:
            Raw HTML string containing ``<form>`` elements.
        base_url:
            Used to resolve relative ``action`` URLs.

        Returns
        -------
        FormFiller
            *self*.
        """
        self._url = base_url
        self._soup = BeautifulSoup(html, "lxml")
        return self

    # ------------------------------------------------------------------
    # Form discovery
    # ------------------------------------------------------------------

    def get_forms(self) -> list[Form]:
        """Return all ``<form>`` elements found in the loaded page.

        Returns
        -------
        list[Form]
            Parsed :class:`Form` objects, one per ``<form>`` tag.

        Raises
        ------
        FormFillerError
            If no page has been loaded yet.
        """
        if self._soup is None:
            raise FormFillerError("No page loaded. Call load() or load_html() first.")
        forms: list[Form] = []
        for form_tag in self._soup.find_all("form"):
            forms.append(self._parse_form(form_tag))
        return forms

    def _parse_form(self, form_tag: Tag) -> Form:
        """Convert a BeautifulSoup ``<form>`` Tag to a :class:`Form`."""
        raw_action = str(form_tag.get("action", "")).strip() or self._url
        action = normalize_url(raw_action, self._url) or raw_action
        method = str(form_tag.get("method", "post")).upper()
        if method not in ("GET", "POST"):
            method = "POST"
        enctype = str(
            form_tag.get("enctype", "application/x-www-form-urlencoded")
        ).lower()

        fields: list[FormField] = []

        # <input> elements
        for inp in form_tag.find_all("input"):
            inp_type = str(inp.get("type", "text")).lower()
            name = str(inp.get("name", "")).strip()
            if not name:
                continue
            # For checkboxes: only use the value attribute when checked;
            # an unchecked checkbox submits nothing, so default to "".
            if inp_type == "checkbox":
                value = str(inp.get("value", "on")) if inp.has_attr("checked") else ""
            else:
                value = str(inp.get("value", ""))
            required = inp.has_attr("required")
            fields.append(
                FormField(
                    name=name,
                    field_type=inp_type,
                    value=value,
                    required=required,
                )
            )

        # <select> elements
        for sel in form_tag.find_all("select"):
            name = str(sel.get("name", "")).strip()
            if not name:
                continue
            required = sel.has_attr("required")
            options: list[tuple[str, str]] = []
            default_value = ""
            for opt in sel.find_all("option"):
                opt_value = str(opt.get("value", opt.get_text(strip=True)))
                opt_label = opt.get_text(strip=True)
                options.append((opt_value, opt_label))
                if opt.has_attr("selected") and not default_value:
                    default_value = opt_value
            if not default_value and options:
                default_value = options[0][0]
            fields.append(
                FormField(
                    name=name,
                    field_type="select",
                    value=default_value,
                    options=options,
                    required=required,
                )
            )

        # <textarea> elements
        for ta in form_tag.find_all("textarea"):
            name = str(ta.get("name", "")).strip()
            if not name:
                continue
            required = ta.has_attr("required")
            fields.append(
                FormField(
                    name=name,
                    field_type="textarea",
                    value=ta.get_text(),
                    required=required,
                )
            )

        # <button type="submit"> – keep hidden submit values
        for btn in form_tag.find_all("button", type="submit"):
            name = str(btn.get("name", "")).strip()
            if name:
                fields.append(
                    FormField(
                        name=name,
                        field_type="submit",
                        value=str(btn.get("value", "")),
                    )
                )

        return Form(action=action, method=method, enctype=enctype, fields=fields)

    # ------------------------------------------------------------------
    # Filling & submitting
    # ------------------------------------------------------------------

    def fill(self, form: Form, values: dict[str, str]) -> None:
        """Update ``FormField.value`` entries in *form* from *values*.

        Parameters
        ----------
        form:
            A :class:`Form` object (from :meth:`get_forms`).
        values:
            Mapping of ``{field_name: new_value}``.  Fields not present in
            *values* keep their default values.
        """
        for form_field in form.fields:
            if form_field.name in values:
                form_field.value = values[form_field.name]

    def build_payload(self, form: Form) -> dict[str, str]:
        """Build the submission payload from the current field values.

        Hidden, disabled, and submit-type fields are included so that
        server-side CSRF tokens and similar values are preserved.

        Parameters
        ----------
        form:
            The form whose field values should be serialised.

        Returns
        -------
        dict[str, str]
            Ready-to-submit key/value mapping.
        """
        payload: dict[str, str] = {}
        for form_field in form.fields:
            # Unchecked checkboxes are omitted from real browser submissions
            if form_field.field_type == "checkbox" and form_field.value.lower() not in (
                "on",
                "true",
                "1",
            ):
                continue
            payload[form_field.name] = form_field.value
        return payload

    def submit(
        self, form: Form, *, extra_data: dict[str, str] | None = None
    ) -> requests.Response:
        """Submit *form* and return the HTTP response.

        Parameters
        ----------
        form:
            The :class:`Form` to submit.  Call :meth:`fill` beforehand to set
            field values.
        extra_data:
            Extra key/value pairs merged into the payload (e.g. for dynamic
            fields added by JavaScript).

        Returns
        -------
        requests.Response
            The server's response.

        Raises
        ------
        FormFillerError
            On network or HTTP errors.
        """
        payload = self.build_payload(form)
        if extra_data:
            payload.update(extra_data)
        try:
            if form.method == "GET":
                response = self._session.get(
                    form.action, params=payload, timeout=self.timeout
                )
            else:
                if "multipart" in form.enctype:
                    response = self._session.post(
                        form.action, files={k: (None, v) for k, v in payload.items()},
                        timeout=self.timeout,
                    )
                else:
                    response = self._session.post(
                        form.action, data=payload, timeout=self.timeout
                    )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise FormFillerError(f"Form submission to {form.action!r} failed: {exc}") from exc
        return response

    def fill_and_submit(
        self,
        values: dict[str, str],
        *,
        form_index: int = 0,
        extra_data: dict[str, str] | None = None,
    ) -> requests.Response:
        """Convenience method: fill the *form_index*-th form and submit it.

        Parameters
        ----------
        values:
            Field name → value mapping.
        form_index:
            Index of the form to use (default: first form).
        extra_data:
            Extra payload data (see :meth:`submit`).

        Returns
        -------
        requests.Response

        Raises
        ------
        FormFillerError
            When no forms are found, or on network failures.
        """
        forms = self.get_forms()
        if not forms:
            raise FormFillerError("No forms found on the loaded page.")
        if form_index >= len(forms):
            raise FormFillerError(
                f"Form index {form_index} out of range ({len(forms)} form(s) found)."
            )
        form = forms[form_index]
        self.fill(form, values)
        return self.submit(form, extra_data=extra_data)
