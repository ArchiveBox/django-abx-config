"""Pydantic settings with explicit file, database and environment sources."""

import copy
import io
import json
import os
import time
from collections.abc import Callable, Mapping
from configparser import ConfigParser
from functools import cache
from pathlib import Path
from typing import Any, ClassVar, Self, cast

from pydantic import BaseModel
from pydantic_settings import BaseSettings, EnvSettingsSource, PydanticBaseSettingsSource, SettingsConfigDict, SettingsError


class CaseConfigParser(ConfigParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Values are literal: "%" is common in format strings, LDAP filters and URL escapes.
        kwargs["interpolation"] = None
        super().__init__(*args, **kwargs)

    def optionxform(self, optionstr: str) -> str:
        return optionstr


_PARSED_INI_CONFIG: tuple[Path, str, dict[str, Any], tuple[int, ...], float] | None = None


def read_ini_config(config_path: str | Path) -> dict[str, Any]:
    """Read an INI file into a single dictionary of settings, with uppercase keys."""
    global _PARSED_INI_CONFIG
    config_path = Path(config_path)
    parsed = _PARSED_INI_CONFIG
    now = time.monotonic()
    try:
        stat = config_path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        # A request often loads the same file several times. Avoid reopening it
        # while its identity and timestamps agree; ctime catches edits that
        # preserve size/mtime. Re-read at least once a second as well, so coarse
        # filesystem timestamps cannot leave manual edits cached indefinitely.
        if parsed is not None and parsed[0] == config_path and parsed[3] == identity and now - parsed[4] < 1:
            return dict(parsed[2])
        # Same text decoding as ConfigParser.read(), which also treats unreadable files as absent.
        config_text = config_path.read_text()
    except OSError:
        return {}
    # Only changed content needs parsing, including rapid same-sized edits.
    if parsed is None or parsed[0] != config_path or parsed[1] != config_text:
        parser = CaseConfigParser()
        parser.read_string(config_text, source=str(config_path))
        flattened = {key.upper(): value for section in parser.sections() for key, value in parser.items(section)}
    else:
        flattened = parsed[2]
    parsed = _PARSED_INI_CONFIG = (config_path, config_text, flattened, identity, now)
    return dict(parsed[2])


def render_config_file_content(config: Mapping[str, Any], *, section_for_key: Callable[[str], str], header: str = "") -> str:
    """Return INI text ready to save. `section_for_key` receives each uppercase setting name and returns
    the section it belongs to. Lists, tuples and dictionaries are encoded as JSON so `read_ini_config()`
    and the settings model can load the values again.
    """
    parser = CaseConfigParser()
    for name, value in sorted(config.items()):
        key = name.upper()
        section = section_for_key(key)
        if section not in parser:
            parser[section] = {}
        # INI round-trips strings. Python's repr for collections cannot be
        # decoded by Pydantic's JSON reader when restoring typed fields.
        if isinstance(value, (dict, list, tuple)):
            value = json.dumps(value, default=str)
        parser[section][key] = "" if value is None else str(value)
    buf = io.StringIO()
    buf.write(header)
    parser.write(buf)
    return buf.getvalue()


def _read_env_values(source: EnvSettingsSource) -> dict[str, Any]:
    # Use flat case-insensitive keys. Keep Pydantic's alias
    # precedence and value decoding, but skip inspecting annotations for
    # hundreds of absent settings on each read.
    values = {}
    for name, field in source.settings_cls.model_fields.items():
        alias = field.validation_alias
        if name.lower() not in source.env_vars and (alias is None or (isinstance(alias, str) and alias.lower() not in source.env_vars)):
            continue
        raw, key, complex_value = source.get_field_value(field, name)
        if raw is None:
            continue
        try:
            values[key] = source.prepare_field_value(name, field, raw, complex_value)
        except ValueError as error:
            raise SettingsError(f'error parsing value for field "{name}" from source "EnvSettingsSource"') from error
    return values


class IniConfigSettingsSource(PydanticBaseSettingsSource):
    # Flatten all INI sections into a single namespace.

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        config_vals = self._load_config_file()
        field_value = config_vals.get(field_name.upper())
        # Mark complex-typed fields (``dict``/``list``) so the parent
        # ``prepare_field_value`` JSON-decodes the INI string before validation.
        value_is_complex = bool(field_value is not None and self.field_is_complex(field))
        return field_value, field_name, value_is_complex

    def __call__(self) -> dict[str, Any]:
        return decode_config_inputs(self.settings_cls, self.settings_cls._source_values(self._load_config_file()))

    def _load_config_file(self) -> dict[str, Any]:
        path = self.settings_cls.config_path
        return self.settings_cls.load_from_file(path) if path is not None else {}


@cache
def _config_decoder(settings_cls: type[BaseModel]) -> tuple[IniConfigSettingsSource, frozenset[str]]:
    # Return a JSON decoder and the dict/list-typed field names for a config model.
    #
    # Both depend only on the class's fields, which are fixed once the model is built,
    # yet building the source and classifying every annotation cost more than the
    # decoding itself on each get_config() call.
    # Decoding uses only BaseModel.model_fields/model_config, not source loading.
    decoder = IniConfigSettingsSource(cast(type[BaseSettings], settings_cls))
    complex_fields = frozenset(name for name, field in settings_cls.model_fields.items() if decoder.field_is_complex(field))
    return decoder, complex_fields


def decode_config_inputs(
    settings_cls: type[BaseModel],
    config: Mapping[str, Any],
    *,
    decode_unknown_json: bool = False,
) -> dict[str, Any]:
    """Decode JSON strings for list and dictionary fields before the settings model validates them."""
    decoder, complex_fields = _config_decoder(settings_cls)
    decoded: dict[str, Any] = dict(config)
    for source_key, raw in list(decoded.items()):
        if not isinstance(raw, str) or not raw:
            continue
        field_name = source_key if source_key in settings_cls.model_fields else source_key.upper()
        field = settings_cls.model_fields.get(field_name)
        if field is None:
            if decode_unknown_json and raw[:1] in ("{", "["):
                try:
                    decoded[source_key] = json.loads(raw)
                except (TypeError, ValueError):
                    pass
            continue
        if field_name in complex_fields:
            decoded[field_name] = decoder.prepare_field_value(field_name, field, raw, True)
            if source_key != field_name:
                decoded.pop(source_key, None)
    return decoded


class BaseConfigSet(BaseModel):
    """Declare the allowed values and defaults once. Call `get_config()` again to read changes.

    - `load_from_file()` reads INI by default. Override it for [JSON settings](tests/test_core_config.py).
    - Declare `x-aliases` in `properties` to accept an existing setting name alongside a new one.
    - `find_config_source()` follows aliases and matching fallback values. Pass the sources in priority order.

    ```python
    sources = (
        ("Environment", SiteConfig.environment_config()),
        ("File", SiteConfig.load_from_file(SiteConfig.config_path)),
    )
    source = SiteConfig.find_config_source("TIME_ZONE", config, sources)
    ```
    """

    model_config = SettingsConfigDict(
        # Most sections only supply fields to the merged model. Compile a
        # section's validator only when someone actually instantiates it;
        # the merged model still validates every field and default normally.
        defer_build=True,
        env_prefix="",
        extra="ignore",
        validate_default=True,
        populate_by_name=True,
    )
    computed_config_keys: ClassVar[tuple[str, ...]] = ()

    config_path: ClassVar[Path | None] = None
    runtime_reporting_config_keys: ClassVar[frozenset[str]] = frozenset()
    properties: ClassVar[Mapping[str, Mapping[str, Any]]] = {}

    _env_source_values: ClassVar[tuple[Mapping[str, str | None], dict[str, Any]] | None] = None

    @classmethod
    def _source_values(cls, inputs: Mapping[str, Any]) -> dict[str, Any]:
        # Canonicalize each layer before merging. Otherwise a saved alias
        # would outrank its canonical environment name during validation.
        current = dict(inputs)
        for key, field in cls.model_fields.items():
            if field.alias and field.alias in current:
                current[key] = current.pop(field.alias)
        for key, prop in cls.properties.items():
            for alias in prop.get("x-aliases", ()):
                if alias in current:
                    current.setdefault(key, current.pop(alias))
        for key in cls.runtime_reporting_config_keys:
            current.pop(key, None)
        return current

    @classmethod
    def environment_config(cls) -> dict[str, Any]:
        """Return only settings supplied by environment variables, with aliases resolved and JSON values decoded."""
        source = EnvSettingsSource(cast(type[BaseSettings], cls))
        # Each merged model can declare different aliases. Never inherit a
        # parent model's cache, or share nested values with the caller.
        cached = cls.__dict__.get("_env_source_values")
        if cached is not None and cached[0] == source.env_vars:
            return copy.deepcopy(cached[1])
        values = _read_env_values(source)
        raw = {key.upper(): value for key, value in os.environ.items()}
        for key, prop in cls.properties.items():
            if key not in values:
                for alias in (key, *prop.get("x-aliases", ())):
                    if alias in raw:
                        values[key] = raw[alias]
                        break
        for key, field in cls.model_fields.items():
            if field.alias and field.alias in values:
                values[key] = values.pop(field.alias)
        # Aliases bypass EnvSettingsSource's JSON decoding.
        decoded = decode_config_inputs(cls, values)
        cls._env_source_values = (source.env_vars, decoded)
        return copy.deepcopy(decoded)

    @classmethod
    def get_config(
        cls,
        *,
        persisted: Mapping[str, Any] | None = None,
        overrides: Mapping[str, Any] | None = None,
        include_env: bool = True,
        include_file: bool = True,
    ) -> Self:
        """Pass database values as `persisted` or omit it to read the file.

        **Priority** · Environment variables → `overrides` → database or file → defaults
        """
        # Even an empty row is authoritative. The file can be a stale mirror.
        if persisted is None and include_file and cls.config_path is not None:
            persisted = cls.load_from_file(cls.config_path)
        values = {}
        for layer in (persisted, overrides):
            if layer is not None:
                values.update(cls._source_values(layer))
        if include_env:
            values.update(cls.environment_config())
        return cls.model_validate(decode_config_inputs(cls, values))

    @classmethod
    def find_config_source(
        cls, key: str, merged_config: Mapping[str, Any] | Self, source_inputs: tuple[tuple[str, Mapping[str, Any]], ...]
    ) -> str:
        """Return the label of the first source that supplied a setting. Pass sources in priority order. The lookup follows
        aliases and matching fallback values.
        """
        if key in cls.runtime_reporting_config_keys:
            return "Environment" if any(source == "Environment" and key in inputs for source, inputs in source_inputs) else "Derived"
        candidate = key
        visited: set[str] = set()
        while candidate not in visited:
            visited.add(candidate)
            prop = cls.properties.get(candidate) or {}
            input_names = [candidate, *prop.get("x-aliases", [])]
            field = cls.model_fields.get(candidate)
            if field is not None and field.alias:
                input_names.append(field.alias)
            for source, inputs in source_inputs:
                if any(name in inputs for name in input_names):
                    return source
            fallback = prop.get("x-fallback")
            if not fallback or fallback not in merged_config or merged_config.get(candidate) != merged_config[fallback]:
                break
            candidate = str(fallback)
        return "Derived" if key in cls.computed_config_keys else "Default"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Define the order of settings sources (first = highest priority).
        from pydantic_settings import InitSettingsSource

        # Use the same decoded environment as get_config. InitSettingsSource
        # maps canonical names to the same aliases used by constructor kwargs,
        # so Pydantic cannot prefer a saved alias over an explicit env value.
        return (
            InitSettingsSource(settings_cls, init_kwargs=cls.environment_config()),
            init_settings,
            IniConfigSettingsSource(settings_cls),
        )

    @classmethod
    def load_from_file(cls, config_path: Path) -> dict[str, Any]:
        """Read an INI file. Override this method to support another file format."""
        return read_ini_config(config_path)

    def __getitem__(self, key: str) -> Any:
        if key in type(self).model_fields:
            return getattr(self, key)
        if self.__pydantic_extra__ and key in self.__pydantic_extra__:
            return self.__pydantic_extra__[key]
        if key in self.computed_config_keys:
            return getattr(self, key)
        raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        if key in type(self).model_fields:
            object.__setattr__(self, key, value)
            return
        if key in self.computed_config_keys:
            raise KeyError(f"{key} is computed and cannot be set")
        if self.model_config.get("extra") != "allow":
            raise KeyError(f"Unknown config key: {key}")
        extra = self.__pydantic_extra__
        if extra is None:
            extra = {}
            object.__setattr__(self, "__pydantic_extra__", extra)
        extra[key] = value

    def update(self, *args, **kwargs) -> None:
        values = dict(*args, **kwargs)
        for key, value in values.items():
            if key in self.computed_config_keys:
                continue
            self[key] = value

    def __contains__(self, key: str) -> bool:
        return (
            key in type(self).model_fields
            or bool(self.__pydantic_extra__ and key in self.__pydantic_extra__)
            or key in self.computed_config_keys
        )

    def get(self, key: str, default: Any = None) -> Any:
        if key in self:
            return self[key]
        return default

    def as_dict(self) -> dict[str, Any]:
        """Return settings as a dictionary, including extra values stored on the model."""
        data = self.model_dump()
        for key in self.computed_config_keys:
            data[key] = getattr(self, key)
        return data

    def items(self):
        return self.as_dict().items()

    def keys(self):
        return self.as_dict().keys()

    def values(self):
        return self.as_dict().values()
