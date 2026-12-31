import os
from pathlib import Path
from typing import Literal

import pytest
from django import forms
from django.conf import settings
from django.contrib.sessions.models import Session
from django.http import HttpResponse, HttpResponseRedirect
from django.template import RequestContext, Template
from django.urls import path
from playwright.sync_api import expect, sync_playwright
from pydantic import Field

from django_abx_config.configset import BaseConfigSet
from django_abx_config.forms import ConfigFormMixin


class SessionConfig(BaseConfigSet):
    SESSION_COOKIE_NAME: str = Field(settings.SESSION_COOKIE_NAME, title="Cookie name", description="Name sent to the browser.")
    SESSION_COOKIE_AGE: int = Field(
        settings.SESSION_COOKIE_AGE,
        ge=0,
        le=2592000,
        title="Session lifetime",
        description="How long the browser keeps the session cookie.",
        json_schema_extra={"unit": "s"},
    )
    SESSION_COOKIE_SAMESITE: Literal["Strict", "Lax", "None"] = Field(
        settings.SESSION_COOKIE_SAMESITE,
        title="SameSite policy",
        description="Controls when the browser sends the cookie with requests from other sites.",
    )
    SESSION_COOKIE_SECURE: bool = Field(
        settings.SESSION_COOKIE_SECURE, title="Secure cookie", description="Send the cookie over HTTPS only."
    )
    SESSION_EXPIRE_AT_BROWSER_CLOSE: bool = Field(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE, title="Sign out when the browser closes")
    SESSION_SAVE_EVERY_REQUEST: bool = Field(
        settings.SESSION_SAVE_EVERY_REQUEST,
        title="Save on every request",
        description="Refresh the session expiry even when the session data stays the same.",
    )


class UploadConfig(BaseConfigSet):
    FILE_UPLOAD_MAX_MEMORY_SIZE: int = Field(
        settings.FILE_UPLOAD_MAX_MEMORY_SIZE,
        title="Memory limit",
        description="Maximum file size in bytes before uploads are streamed to disk.",
        ge=0,
    )
    FILE_UPLOAD_TEMP_DIR: str = Field("", title="Temporary directory", description="Directory used while files are being uploaded.")


class SiteConfig(SessionConfig, UploadConfig):
    pass


class SettingsForm(ConfigFormMixin, forms.Form):
    config = forms.JSONField(required=False)

    def resolve_settings(self, config):
        return SiteConfig.get_config(persisted=config)

    def settings_schemas(self):
        return {
            "sessions": {**SessionConfig.model_json_schema(), "title": "Sessions"},
            "uploads": {**UploadConfig.model_json_schema(), "title": "File uploads"},
        }

    def clean_config(self):
        return self.merge_settings(self.initial["config"], SiteConfig.get_config())


def panels(request):
    saved = request.session.get("config", {})
    form = SettingsForm(request.POST or None, initial={"config": saved})
    if form.is_valid():
        request.session["config"] = form.cleaned_data["config"]
        return HttpResponseRedirect(request.path)
    runtime = SiteConfig.get_config(persisted=saved)
    form.settings_sources = {key: SiteConfig.find_config_source(key, runtime, (("Database", saved),)) for key in SiteConfig.model_fields}
    template = Template("""
        <!doctype html>
        {% load static %}
        <title>Django settings</title>
        <style>body { margin: 20px; } button[type=submit] { background: #417690; color: white; border: 0; border-radius: 4px; padding: 8px 18px; font: 14px system-ui; }</style>
        <link rel="stylesheet" href="{% static 'django_key_value_editor/config.css' %}">
        <link rel="stylesheet" href="{% static 'plugins/config-quantity.css' %}">
        <script defer src="{% static 'plugins/config-quantity.js' %}"></script>
        <script defer src="{% static 'plugins/config.js' %}"></script>
        <form method="post">{% csrf_token %}{{ form.errors }}
            {% include "django_abx_config/plugin_config_grid.html" %}
            <p><button type="submit">Save</button></p>
        </form>
    """)
    return HttpResponse(template.render(RequestContext(request, {"form": form, "plugin_groups": form.config_groups(runtime)})))


urlpatterns = [path("settings/", panels)]


def test_settings_panels(live_server):
    images = Path(os.getenv("SCREENSHOT_DIR", "screenshots"))
    images.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1240, "height": 800})
        page.goto(live_server.url + "/settings/")
        page.get_by_role("tab", name="Sessions").click()
        secure = page.get_by_role("checkbox", name="Secure cookie")
        secure.check()
        age = page.locator(".config-quantity-value:visible")
        age.fill("7")
        page.get_by_role("button", name="Save").click()
        expect(secure).to_be_checked()
        expect(age).to_have_value("7")
        page.locator(".plugin-config-meta summary").nth(1).click()
        expect(page.get_by_text("Source: Database").first).to_be_visible()
        page.screenshot(path=images / "sessions.png", full_page=True, animations="disabled")
        page.get_by_role("tab", name="File uploads").click()
        page.locator("details.plugin-advanced > summary").click()
        page.screenshot(path=images / "uploads.png", full_page=True, animations="disabled")
        browser.close()
    assert Session.objects.get().get_decoded()["config"] == {"SESSION_COOKIE_AGE": 604800, "SESSION_COOKIE_SECURE": True}


@pytest.mark.django_db
def test_overrides_preserve_unedited_values_and_drop_restored_defaults(client):
    session = client.session
    session["config"] = {"SESSION_COOKIE_AGE": 604800, "SESSION_COOKIE_SECURE": True}
    session.save()
    response = client.post(
        "/settings/",
        {
            "settings_editor": "1",
            "settings_changed": ["SESSION_COOKIE_AGE"],
            "plugin_config__sessions__SESSION_COOKIE_AGE": str(settings.SESSION_COOKIE_AGE),
            "plugin_config__sessions__SESSION_COOKIE_SECURE": "false",
        },
    )
    assert response.status_code == 302
    assert client.session["config"] == {"SESSION_COOKIE_SECURE": True}


@pytest.mark.django_db
def test_out_of_range_settings_keep_saved_values(client):
    session = client.session
    session["config"] = {"SESSION_COOKIE_AGE": 604800}
    session.save()
    response = client.post("/settings/", {"plugin_config__sessions__SESSION_COOKIE_AGE": "-1"})
    assert response.status_code == 200
    assert "Must be at least 0." in response.content.decode()
    assert client.session["config"] == {"SESSION_COOKIE_AGE": 604800}


def test_form_keeps_saved_settings_owned_by_another_form():
    from django.http import QueryDict

    class UploadSettingsForm(SettingsForm):
        def should_clean_config_key(self, key):
            return key.startswith("FILE_UPLOAD_")

    data = QueryDict(mutable=True)
    data.update(
        settings_editor="1",
        plugin_config__sessions__SESSION_COOKIE_SECURE="false",
        plugin_config__uploads__FILE_UPLOAD_MAX_MEMORY_SIZE="5242880",
    )
    data.setlist("settings_changed", ["SESSION_COOKIE_SECURE", "FILE_UPLOAD_MAX_MEMORY_SIZE"])
    form = UploadSettingsForm(data, initial={"config": {"SESSION_COOKIE_SECURE": True}})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["config"] == {"SESSION_COOKIE_SECURE": True, "FILE_UPLOAD_MAX_MEMORY_SIZE": 5242880}
