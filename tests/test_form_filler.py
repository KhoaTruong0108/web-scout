"""Tests for web_scout.form_filler"""

import pytest
import responses

from web_scout.form_filler import FormFiller, FormFillerError

LOGIN_HTML = """
<!DOCTYPE html>
<html>
<body>
  <form action="/login" method="post">
    <input type="text" name="username" value="" required>
    <input type="password" name="password" value="" required>
    <input type="hidden" name="csrf_token" value="abc123">
    <input type="submit" name="submit" value="Login">
  </form>
</body>
</html>
"""

SEARCH_HTML = """
<!DOCTYPE html>
<html>
<body>
  <form action="/search" method="get">
    <input type="text" name="q" value="">
    <select name="category">
      <option value="all">All</option>
      <option value="jobs" selected>Jobs</option>
      <option value="homes">Homes</option>
    </select>
    <textarea name="notes"></textarea>
    <input type="submit" value="Search">
  </form>
</body>
</html>
"""

CHECKBOX_HTML = """
<!DOCTYPE html>
<html>
<body>
  <form action="/prefs" method="post">
    <input type="checkbox" name="newsletter" value="on">
    <input type="checkbox" name="terms" value="on" checked>
    <input type="submit" value="Save">
  </form>
</body>
</html>
"""


BASE_URL = "https://example.com"


class TestFormParsing:
    def setup_method(self):
        self.filler = FormFiller()
        self.filler.load_html(LOGIN_HTML, BASE_URL)

    def test_finds_one_form(self):
        forms = self.filler.get_forms()
        assert len(forms) == 1

    def test_form_action_is_absolute(self):
        form = self.filler.get_forms()[0]
        assert form.action == "https://example.com/login"

    def test_form_method_is_post(self):
        form = self.filler.get_forms()[0]
        assert form.method == "POST"

    def test_field_names_present(self):
        form = self.filler.get_forms()[0]
        names = form.field_names()
        assert "username" in names
        assert "password" in names
        assert "csrf_token" in names

    def test_required_fields(self):
        form = self.filler.get_forms()[0]
        uname = form.get_field("username")
        assert uname is not None
        assert uname.required is True

    def test_hidden_field_preserved(self):
        form = self.filler.get_forms()[0]
        token = form.get_field("csrf_token")
        assert token is not None
        assert token.value == "abc123"


class TestSelectAndTextarea:
    def setup_method(self):
        self.filler = FormFiller()
        self.filler.load_html(SEARCH_HTML, BASE_URL)

    def test_select_field_default(self):
        form = self.filler.get_forms()[0]
        cat = form.get_field("category")
        assert cat is not None
        assert cat.field_type == "select"
        assert cat.value == "jobs"  # selected option

    def test_select_options(self):
        form = self.filler.get_forms()[0]
        cat = form.get_field("category")
        assert len(cat.options) == 3

    def test_textarea_field(self):
        form = self.filler.get_forms()[0]
        notes = form.get_field("notes")
        assert notes is not None
        assert notes.field_type == "textarea"


class TestFillAndPayload:
    def setup_method(self):
        self.filler = FormFiller()
        self.filler.load_html(LOGIN_HTML, BASE_URL)
        self.form = self.filler.get_forms()[0]

    def test_fill_updates_values(self):
        self.filler.fill(self.form, {"username": "alice", "password": "secret"})
        assert self.form.get_field("username").value == "alice"
        assert self.form.get_field("password").value == "secret"

    def test_build_payload_includes_csrf(self):
        self.filler.fill(self.form, {"username": "alice", "password": "secret"})
        payload = self.filler.build_payload(self.form)
        assert payload["csrf_token"] == "abc123"
        assert payload["username"] == "alice"

    def test_unfilled_field_keeps_default(self):
        payload = self.filler.build_payload(self.form)
        assert payload["username"] == ""


class TestCheckboxPayload:
    def test_unchecked_checkbox_omitted_from_payload(self):
        filler = FormFiller()
        filler.load_html(CHECKBOX_HTML, BASE_URL)
        form = filler.get_forms()[0]
        # "newsletter" has value="" (not a truthy checkbox value), "terms" has value="on"
        payload = filler.build_payload(form)
        # "newsletter" value is "" → not "on"/"true"/"1" → should be omitted
        assert "newsletter" not in payload
        # "terms" value is "on" → should be included
        assert payload.get("terms") == "on"

    def test_checked_checkbox_in_payload(self):
        filler = FormFiller()
        filler.load_html(CHECKBOX_HTML, BASE_URL)
        form = filler.get_forms()[0]
        filler.fill(form, {"newsletter": "on"})
        payload = filler.build_payload(form)
        assert payload.get("newsletter") == "on"


class TestFormFillerErrors:
    def test_no_page_loaded(self):
        filler = FormFiller()
        with pytest.raises(FormFillerError):
            filler.get_forms()

    def test_no_forms_found(self):
        filler = FormFiller()
        filler.load_html("<html><body>No forms here</body></html>", BASE_URL)
        with pytest.raises(FormFillerError):
            filler.fill_and_submit({"q": "test"})

    def test_form_index_out_of_range(self):
        filler = FormFiller()
        filler.load_html(LOGIN_HTML, BASE_URL)
        with pytest.raises(FormFillerError, match="out of range"):
            filler.fill_and_submit({"username": "alice"}, form_index=5)


@responses.activate
def test_post_submission():
    responses.add(responses.GET, "https://example.com/login-page", body=LOGIN_HTML, status=200)
    responses.add(responses.POST, "https://example.com/login", body="<html>OK</html>", status=200)
    filler = FormFiller()
    filler.load("https://example.com/login-page")
    response = filler.fill_and_submit({"username": "alice", "password": "s3cr3t"})
    assert response.status_code == 200


@responses.activate
def test_get_submission():
    responses.add(responses.GET, "https://example.com", body=SEARCH_HTML, status=200)
    responses.add(responses.GET, "https://example.com/search", body="<html>Results</html>", status=200)
    filler = FormFiller()
    filler.load("https://example.com")
    response = filler.fill_and_submit({"q": "python developer"})
    assert response.status_code == 200


@responses.activate
def test_load_http_error():
    responses.add(responses.GET, "https://example.com/missing", status=404)
    filler = FormFiller()
    with pytest.raises(FormFillerError):
        filler.load("https://example.com/missing")
