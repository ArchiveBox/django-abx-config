import os
from typing import ClassVar

from pydantic import Field
from pydantic_settings import BaseSettings

from django_abx_config.configset import BaseConfigSet, decode_config_inputs


class EmailConfig(BaseConfigSet):
    EMAIL_PORT: int = Field(default=25, alias="SMTP_PORT")
    EMAIL_TIMEOUT: int = 60
    ADMINS: list[list[str]] = Field(default_factory=list)
    LOGGING: dict = Field(default_factory=dict)


def test_string_config_values_are_decoded_at_one_boundary():
    decoded = decode_config_inputs(EmailConfig, {"LOGGING": '{"version": 1}', "CACHES": '{"default": {}}'}, decode_unknown_json=True)
    assert decoded["LOGGING"] == {"version": 1}
    assert decoded["CACHES"] == {"default": {}}


def test_repeated_config_loads_see_every_env_and_config_file_edit(tmp_path):
    class Settings(EmailConfig):
        config_path = tmp_path / "email.conf"

    class SourceSettings(Settings, BaseSettings):
        pass

    config_file = Settings.config_path

    def assert_loaded(timeout: int, level: str):
        loaded = Settings.get_config()
        assert loaded.model_dump() == SourceSettings().model_dump()
        assert (loaded.EMAIL_TIMEOUT, loaded["LOGGING"]) == (timeout, {"level": level})
        loaded["LOGGING"]["level"] = "DEBUG"
        assert Settings.get_config().LOGGING == {"level": level}

    config_file.write_text('[EMAIL]\nEMAIL_TIMEOUT = 11\nLOGGING = {"level": "ERROR"}\n')
    assert_loaded(11, "ERROR")
    original_stat = config_file.stat()
    config_file.write_text('[EMAIL]\nEMAIL_TIMEOUT = 22\nLOGGING = {"level": "DEBUG"}\n')
    os.utime(config_file, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    assert config_file.stat().st_size == original_stat.st_size
    assert_loaded(22, "DEBUG")
    env = {"EMAIL_TIMEOUT": "33", "LOGGING": '{"level": "INFO"}'}
    previous = {key: os.environ.get(key) for key in env}
    try:
        os.environ.update(env)
        assert_loaded(33, "INFO")
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    assert_loaded(22, "DEBUG")
    config_file.unlink()
    assert Settings.get_config().EMAIL_TIMEOUT == 60


def test_environment_wins_over_constructor_file_and_aliases(tmp_path):
    class Settings(EmailConfig):
        config_path = tmp_path / "email.conf"

    class SourceSettings(Settings, BaseSettings):
        pass

    Settings.config_path.write_text("[EMAIL]\nSMTP_PORT = 465\n")
    assert Settings.get_config().EMAIL_PORT == 465
    assert Settings.get_config(persisted={}).EMAIL_PORT == 25
    assert Settings.get_config(persisted={"SMTP_PORT": 25}, overrides={"EMAIL_PORT": 587}).EMAIL_PORT == 587
    prev = os.environ.get("EMAIL_PORT")
    try:
        os.environ["EMAIL_PORT"] = "587"
        assert SourceSettings(SMTP_PORT=25).EMAIL_PORT == 587
        assert Settings.get_config(overrides={"SMTP_PORT": 25}).EMAIL_PORT == 587
    finally:
        if prev is None:
            del os.environ["EMAIL_PORT"]
        else:
            os.environ["EMAIL_PORT"] = prev


def test_unchanged_config_file_reuses_recent_read(tmp_path):
    import sys
    import time

    from django_abx_config.configset import read_ini_config

    path = tmp_path / "server.conf"
    path.write_text("[EMAIL]\nEMAIL_TIMEOUT = 71\n")
    assert read_ini_config(path) == {"EMAIL_TIMEOUT": "71"}
    opens = []

    def profile(_frame, event, function):
        if event == "c_call" and function is open:
            opens.append(function)

    previous = sys.getprofile()
    try:
        sys.setprofile(profile)
        first = read_ini_config(path)
        first["EMAIL_TIMEOUT"] = "mutated"
        assert read_ini_config(path) == {"EMAIL_TIMEOUT": "71"}
        assert not opens
        time.sleep(1.05)
        assert read_ini_config(path) == {"EMAIL_TIMEOUT": "71"}
        assert len(opens) == 1
    finally:
        sys.setprofile(previous)


def test_persisted_aliases_and_source_labels():
    class Settings(EmailConfig):
        properties: ClassVar = {"EMAIL_TIMEOUT": {"x-aliases": ["SMTP_TIMEOUT"]}}

    saved = {"SMTP_TIMEOUT": "35"}
    current = Settings.get_config(persisted=saved)
    assert current.EMAIL_TIMEOUT == 35
    assert Settings.find_config_source("EMAIL_TIMEOUT", current, (("Database", saved),)) == "Database"
    assert Settings.get_config(persisted=saved, overrides={"EMAIL_TIMEOUT": 90}).EMAIL_TIMEOUT == 90
    assert saved == {"SMTP_TIMEOUT": "35"}


def test_render_config_file_content(tmp_path):
    from django_abx_config.configset import render_config_file_content

    class Settings(EmailConfig):
        config_path = tmp_path / "mail.conf"

    saved = {"LOGGING": {"format": "%(levelname)s: %(message)s"}, "EMAIL_PORT": 587}
    Settings.config_path.write_text(
        render_config_file_content(saved, section_for_key=lambda key: "LOGGING" if key == "LOGGING" else "EMAIL")
    )
    assert Settings.config_path.read_text().startswith("[EMAIL]\nEMAIL_PORT = 587")
    settings = Settings.get_config()
    assert settings.EMAIL_PORT == 587
    assert settings.LOGGING == saved["LOGGING"]


def test_json_configuration_file(tmp_path):
    import json

    class Settings(EmailConfig):
        config_path = tmp_path / "settings.json"

        @classmethod
        def load_from_file(cls, config_path):
            return json.loads(config_path.read_text())

    Settings.config_path.write_text('{"EMAIL_PORT": 587, "LOGGING": {"version": 1}}')
    assert Settings.get_config().LOGGING == {"version": 1}
    assert Settings.get_config().EMAIL_PORT == 587
