import json
import re
from collections.abc import Mapping
from functools import cached_property
from typing import Any, cast

from django import forms
from django.http import QueryDict
from django_key_value_editor.fields import config_field, config_label, schema_enum, schema_types

from .configset import BaseConfigSet

SENSITIVE_CONFIG_VALUE_REDACTED = "********"
_SENSITIVE_CONFIG_KEY_NEEDLES = ("TOKEN", "SECRET", "API_KEY", "APIKEY", "PASSWORD")


def config_quantity_unit(config_key: str, description: str) -> str:
    # Both the settings page and per-record overrides store the same base units.
    if config_key.endswith("_BYTES") or re.search(r"\bbytes\b", description, re.IGNORECASE):
        return "B"
    if "TIMEOUT" in config_key or (
        re.search(r"_(?:DELAY|WAIT|INTERVAL|BUDGET)(?:_|$)", config_key)
        and re.search(r"\b(?:seconds?|milliseconds?|ms)\b", description, re.IGNORECASE)
    ):
        return "ms" if re.search(r"\b(?:milliseconds?|ms)\b", description, re.IGNORECASE) or config_key.endswith("_MS") else "s"
    return ""


def _same_config_value(left: Any, right: Any) -> bool:
    return json.dumps(left, sort_keys=True, default=str) == json.dumps(right, sort_keys=True, default=str)


def coerce_config_value(raw_value: Any, schema: Mapping[str, Any]) -> Any:
    """Convert submitted form text to the type in a JSON Schema property and check the declared numeric limits."""
    types = schema_types(schema)
    if raw_value == "" and "null" in types:
        return None

    if "boolean" in types:
        if isinstance(raw_value, bool):
            return raw_value
        value = str(raw_value).strip().lower()
        if value in {"true", "1", "yes", "on"}:
            return True
        if value in {"false", "0", "no", "off", ""}:
            return False
        raise forms.ValidationError("Must be true or false.")

    if "integer" in types:
        value = int(str(raw_value).strip())
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < int(minimum):
            raise forms.ValidationError(f"Must be at least {minimum}.")
        if maximum is not None and value > int(maximum):
            raise forms.ValidationError(f"Must be at most {maximum}.")
        if schema.get("exclusiveMinimum") is not None and value <= schema["exclusiveMinimum"]:
            raise forms.ValidationError(f"Must be greater than {schema['exclusiveMinimum']}.")
        return value

    if "number" in types:
        value = float(str(raw_value).strip())
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < float(minimum):
            raise forms.ValidationError(f"Must be at least {minimum}.")
        if maximum is not None and value > float(maximum):
            raise forms.ValidationError(f"Must be at most {maximum}.")
        if schema.get("exclusiveMinimum") is not None and value <= schema["exclusiveMinimum"]:
            raise forms.ValidationError(f"Must be greater than {schema['exclusiveMinimum']}.")
        return value

    if "array" in types:
        if isinstance(raw_value, list):
            values = raw_value
        else:
            value = str(raw_value).strip()
            values = (
                json.loads(value)
                if value.startswith("[")
                else [item.strip() for item in value.replace(",", "\n").splitlines() if item.strip()]
            )
        if not isinstance(values, list):
            raise forms.ValidationError("Must be a JSON array.")
        if enum := schema_enum(schema):
            choices = {str(item): item for item in enum}
            if any(str(item) not in choices for item in values):
                raise forms.ValidationError("Choose values from the available options.")
            return [choices[str(item)] for item in values]
        return values

    if "object" in types:
        value = str(raw_value).strip()
        if not value:
            return {}
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise forms.ValidationError("Must be a JSON object.")
        return parsed

    value = str(raw_value)
    pattern = schema.get("pattern")
    if pattern and not re.search(pattern, value):
        raise forms.ValidationError("Does not match the required format.")
    enum = schema.get("enum")
    if isinstance(enum, list) and enum and value not in {str(item) for item in enum}:
        raise forms.ValidationError(f"Must be one of: {', '.join(str(item) for item in enum)}.")
    return value


class ConfigFormMixin(forms.BaseForm):
    """Add a settings editor to a Django form.

    - `settings_schemas()` lists the options for each panel.
    - `resolve_settings()` determines which values apply to the record.
    - `config_groups()` prepares the panels for display.
    - Save the result of `merge_settings()` on the record.

    - Map setting names to environment variables with `environment_keys` to show their source and keep them out
      of form updates.
    - Set `x-advanced` to move a control into **Advanced** or `writeOnly` to mask a sensitive value.
    - Offer a selection of allowed values with `enum`. Numeric bounds, malformed JSON and conflicting edits to
      the same setting produce form errors.
    """

    settings_sources: Mapping[str, str] = {}
    input_prefix = "plugin_config__"

    def settings_schemas(self) -> Mapping[str, Mapping[str, Any]]:
        """Return the settings schemas that supply field names, labels and input types for this form."""
        raise NotImplementedError

    def resolve_settings(self, config: dict[str, Any]) -> BaseConfigSet:
        """Return the effective settings for a dictionary of overrides, including any inherited values."""
        raise NotImplementedError

    @cached_property
    def environment_keys(self) -> dict[str, str]:
        return {}

    @staticmethod
    def is_sensitive_config_key(key: str) -> bool:
        return any(needle in key.upper() for needle in _SENSITIVE_CONFIG_KEY_NEEDLES)

    def config_input_name(self, group: str, key: str) -> str:
        return f"{self.input_prefix}{group}__{key}"

    def submitted_setting(self, name, schema):
        if "array" in schema_types(schema) and schema_enum(schema):
            return [value for value in cast(QueryDict, self.data).getlist(name) if value != ""]
        return self.data.get(name)

    def should_clean_config_key(self, key: str) -> bool:
        # A host can display a setting here but let a different form own edits.
        return True

    def merge_overrides(self, merged: dict[str, Any], overrides: dict[str, Any], changed: list[str] | None) -> None:
        # Apply related selections before resolving inherited values. A selection
        # can change which defaults the resolver would otherwise remove below.
        merged.update(overrides)

    def merge_settings(self, config, inherited):
        """Resetting an option removes its saved value so future changes to the default apply automatically."""
        merged = dict(config or {})
        changed = cast(QueryDict, self.data).getlist("settings_changed") if "settings_editor" in self.data else None
        overrides = self.clean_config_overrides(inherited, omit_inherited=False)
        for group, schema in self.settings_schemas().items():
            for key, prop in schema.get("properties", {}).items():
                name = self.config_input_name(group, key)
                if key in self.environment_keys or name not in self.data or (changed is not None and key not in changed):
                    continue

                # Ignore the same keys in both passes. A submitted but excluded
                # key would otherwise erase its saved value below.
                if not self.should_clean_config_key(key):
                    continue
                if (prop.get("x-sensitive") or prop.get("writeOnly") or self.is_sensitive_config_key(key)) and self.data.get(name) in (
                    "",
                    SENSITIVE_CONFIG_VALUE_REDACTED,
                ):
                    continue
                if changed is None and key in merged:
                    try:
                        if _same_config_value(coerce_config_value(self.submitted_setting(name, prop), prop), merged[key]):
                            overrides.pop(key, None)
                            continue
                    except (TypeError, ValueError, forms.ValidationError):
                        pass  # The field cleaner reports this error.
                merged.pop(key, None)
        self.merge_overrides(merged, overrides, changed)
        from pydantic import ValidationError

        try:
            for key, value in overrides.items():
                without_key = {name: item for name, item in merged.items() if name != key}
                baseline = self.resolve_settings(without_key)
                if _same_config_value(value, baseline.get(key)) or (value == "" and baseline.get(key) is None):
                    merged.pop(key, None)
            self.resolve_settings(merged)
        except ValidationError as err:
            for error in err.errors(include_url=False, include_input=False):
                self.add_error("config", f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}")
        return merged

    def build_config_field(
        self,
        group: str,
        config_key: str,
        prop_schema: Mapping[str, Any],
        runtime_config: Mapping[str, Any] | BaseConfigSet,
    ) -> dict[str, Any]:
        if "anyOf" in prop_schema:
            prop_schema = {**next((part for part in prop_schema["anyOf"] if part.get("type") != "null"), {}), **prop_schema}
        input_name = self.config_input_name(group, config_key)
        current_value = runtime_config.get(config_key, prop_schema.get("default", ""))
        if self.is_bound and input_name in self.data and config_key not in self.environment_keys:
            try:
                current_value = coerce_config_value(self.submitted_setting(input_name, prop_schema), prop_schema)
            except (TypeError, ValueError, json.JSONDecodeError, forms.ValidationError):
                current_value = self.data.get(input_name)

        label = prop_schema.get("title") or config_label(config_key.removeprefix(f"{group.upper()}_"))
        unit = prop_schema.get("unit") or config_quantity_unit(config_key, str(prop_schema.get("description") or ""))
        field = config_field(
            config_key,
            {**prop_schema, "unit": unit},
            current_value,
            input_name=input_name,
            label=label,
            is_sensitive=bool(prop_schema.get("x-sensitive") or prop_schema.get("writeOnly")) or self.is_sensitive_config_key(config_key),
        )
        if field["kind"] == "text" and prop_schema.get("pattern") == r"^\d+[kmgKMG]?$":
            field.update(quantity_kind="bytes", unit="B", quantity_format="size-suffix")
        return {
            **field,
            "is_timeout": field["kind"] == "number" and "TIMEOUT" in config_key,
            "environment": self.environment_keys.get(config_key),
            "source": "Environment" if config_key in self.environment_keys else getattr(self, "settings_sources", {}).get(config_key, ""),
            "advanced": bool(prop_schema.get("x-advanced"))
            or bool(re.search(r"(?:_BINARY(?:_ARGS)?|_ARGS|_DIR|_PATH|_PORT|_ENDPOINT)$", config_key)),
        }

    def clean_config_overrides(
        self,
        effective_config: Mapping[str, Any] | BaseConfigSet,
        *,
        omit_inherited: bool = True,
    ) -> dict[str, Any]:
        """Validate submitted settings and return the overrides to store on the record."""
        if not self.is_bound:
            return {}

        overrides: dict[str, Any] = {}
        sources: dict[str, str] = {}

        changed = cast(QueryDict, self.data).getlist("settings_changed") if "settings_editor" in self.data else None
        for group, schema in self.settings_schemas().items():
            for config_key, prop_schema in (schema.get("properties") or {}).items():
                if not isinstance(prop_schema, dict):
                    continue

                input_name = self.config_input_name(group, config_key)
                if input_name not in self.data or config_key in self.environment_keys:
                    continue
                if changed is not None and config_key not in changed:
                    continue
                if not self.should_clean_config_key(config_key):
                    continue
                raw_value: Any = self.submitted_setting(input_name, prop_schema)

                if (
                    prop_schema.get("x-sensitive") or prop_schema.get("writeOnly") or self.is_sensitive_config_key(config_key)
                ) and raw_value in (
                    "",
                    SENSITIVE_CONFIG_VALUE_REDACTED,
                ):
                    if raw_value == "" and changed is not None and config_key in changed:
                        self.add_error("config", forms.ValidationError(f"{config_key}: enter the value again."))
                    continue

                try:
                    coerced_value = coerce_config_value(raw_value, prop_schema)
                except (TypeError, ValueError, json.JSONDecodeError) as err:
                    self.add_error("config", forms.ValidationError(f"{config_key}: {err}"))
                    continue
                except forms.ValidationError as err:
                    self.add_error("config", forms.ValidationError(f"{config_key}: {err.messages[0]}"))
                    continue

                base_value = effective_config.get(config_key, prop_schema.get("default", ""))
                if omit_inherited and base_value is None and coerced_value == "":
                    continue
                if omit_inherited and _same_config_value(coerced_value, base_value):
                    continue

                existing_value = overrides.get(config_key)
                if config_key in overrides and not _same_config_value(existing_value, coerced_value):
                    self.add_error(
                        "config",
                        forms.ValidationError(
                            f"{config_key} was set differently under {sources[config_key]} and {group}.",
                        ),
                    )
                    continue

                overrides[config_key] = coerced_value
                sources[config_key] = group

        return overrides

    def config_groups(self, runtime_config: Mapping[str, Any] | BaseConfigSet) -> list[dict[str, Any]]:
        """Build groups of controls for a settings panel from the resolved settings."""
        panels = []
        for name, schema in self.settings_schemas().items():
            fields = [self.build_config_field(name, key, prop, runtime_config) for key, prop in schema.get("properties", {}).items()]
            panels.append(
                {
                    "name": name,
                    "label": schema.get("title") or config_label(name),
                    "description": schema.get("description", ""),
                    "selected": not panels,
                    "config_fields": fields,
                    "primary_fields": [field for field in fields if not field["advanced"]],
                    "advanced_fields": [field for field in fields if field["advanced"]],
                }
            )
        return [{"field_name": "settings", "plugins": panels}]
