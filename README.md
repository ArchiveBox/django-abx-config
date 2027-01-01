# django-abx-config

[![Tests](https://github.com/ArchiveBox/django-abx-config/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ArchiveBox/django-abx-config/actions/workflows/tests.yml)
![Django 5.2+](https://img.shields.io/badge/Django-5.2%2B-0C4B33?logo=django&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-306998?logo=python&logoColor=white)

⚙️ **Manage Django settings through a web interface, configuration files, environment variables or a database.**

- Edit settings with switches, menus and sliders.
- See where each value comes from.
- Save changes to the database or restore defaults.
- Make settings supplied by environment variables read-only.
- Mask passwords and tokens.

![Session lifetime and the source of the saved value](https://raw.githubusercontent.com/ArchiveBox/django-abx-config/main/docs/images/sessions.png)

1. **Install**

   ```sh
   uv add git+https://github.com/ArchiveBox/django-abx-config.git
   ```

2. **Define defaults and load settings**

   ```python
   from pathlib import Path

   from django_abx_config.configset import BaseConfigSet


   class SiteConfig(BaseConfigSet):
       config_path = Path("site.conf")
       LANGUAGE_CODE: str = "en"
       TIME_ZONE: str = "UTC"


   config = SiteConfig.get_config()
   ```

   ```mermaid
   flowchart LR
       A[Defaults] --> B[INI file or database record]
       B --> C[Explicit overrides]
       C --> D[Environment variables]
       D --> E[Validated settings]
   ```

3. **Optional Django forms · `settings.py`**

   ```python
   INSTALLED_APPS += ["django_key_value_editor", "django_abx_config"]
   ```

   [Form, view and template](https://github.com/ArchiveBox/django-abx-config/blob/main/tests/test_forms.py#L51-L101) · [Settings panels](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/templates/django_abx_config/plugin_config_grid.html)

![File upload memory limit and advanced settings](https://raw.githubusercontent.com/ArchiveBox/django-abx-config/main/docs/images/uploads.png)

🔎 [Django settings](https://docs.djangoproject.com/en/5.2/topics/settings/) · [Pydantic Settings](https://pypi.org/project/pydantic-settings/) · [django-key-value-editor](https://github.com/ArchiveBox/django-key-value-editor) · [django-constance](https://pypi.org/project/django-constance/) · [Configuration model](https://github.com/ArchiveBox/ArchiveBox/blob/dev/archivebox/config/schema.py) · [Settings forms](https://github.com/ArchiveBox/ArchiveBox/blob/dev/archivebox/plugins/forms.py)

## API Reference

[`plugin_config_grid.html`](#plugin_config_gridhtml) · [`config_field_sections.html`](#config_field_sectionshtml) · [`CaseConfigParser`](#caseconfigparser) · [`read_ini_config`](#read_ini_config) · [`render_config_file_content`](#render_config_file_content) · [`IniConfigSettingsSource`](#iniconfigsettingssource) · [`decode_config_inputs`](#decode_config_inputs) · [`BaseConfigSet`](#baseconfigset) · [`config_quantity_unit`](#config_quantity_unit) · [`coerce_config_value`](#coerce_config_value) · [`ConfigFormMixin`](#configformmixin)

### `plugin_config_grid.html`

Pass `form.config_groups(runtime_config)` as `plugin_groups` when including
[the settings grid](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/templates/django_abx_config/plugin_config_grid.html).
Keep common settings visible and put less frequent choices under **Advanced**.
Pass `section_template` to render a custom list of fields. Override `links` to add links for the current group.

### `config_field_sections.html`

[The section template](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/templates/django_abx_config/config_field_sections.html) groups
consecutive fields by `section_label`. Set `section_header_template` to add content above each group.
Each field can select its own template. The default is `plugins/config_field.html`.

### `CaseConfigParser`

[`from django_abx_config.configset import CaseConfigParser`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L18)

```python
class CaseConfigParser(ConfigParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None: ...

    def optionxform(self, optionstr: str) -> str: ...
```

### `read_ini_config`

[`from django_abx_config.configset import read_ini_config`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L31)

```python
def read_ini_config(config_path: str | Path) -> dict[str, Any]: ...
```

Read an INI file into a single dictionary of settings, with uppercase keys.

### `render_config_file_content`

[`from django_abx_config.configset import render_config_file_content`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L61)

```python
def render_config_file_content(config: Mapping[str, Any], *, section_for_key: Callable[[str], str], header: str = "") -> str: ...
```

Return INI text ready to save. `section_for_key` receives each uppercase setting name and returns
the section it belongs to. Lists, tuples and dictionaries are encoded as JSON so [`read_ini_config()`](#read_ini_config)
and the settings model can load the values again.

### `IniConfigSettingsSource`

[`from django_abx_config.configset import IniConfigSettingsSource`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L102)

```python
class IniConfigSettingsSource(PydanticBaseSettingsSource):
    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]: ...

    def __call__(self) -> dict[str, Any]: ...
```

### `decode_config_inputs`

[`from django_abx_config.configset import decode_config_inputs`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L134)

```python
def decode_config_inputs(
    settings_cls: type[BaseModel], config: Mapping[str, Any], *, decode_unknown_json: bool = False
) -> dict[str, Any]: ...
```

Decode JSON strings for list and dictionary fields before the settings model validates them.

### `BaseConfigSet`

[`from django_abx_config.configset import BaseConfigSet`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L162)

```python
class BaseConfigSet(BaseModel):
    @classmethod
    def environment_config(cls) -> dict[str, Any]: ...

    @classmethod
    def get_config(
        cls,
        *,
        persisted: Mapping[str, Any] | None = None,
        overrides: Mapping[str, Any] | None = None,
        include_env: bool = True,
        include_file: bool = True,
    ) -> Self: ...

    @classmethod
    def find_config_source(
        cls, key: str, merged_config: Mapping[str, Any] | Self, source_inputs: tuple[tuple[str, Mapping[str, Any]], ...]
    ) -> str: ...

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]: ...

    @classmethod
    def load_from_file(cls, config_path: Path) -> dict[str, Any]: ...

    def __getitem__(self, key: str) -> Any: ...

    def __setitem__(self, key: str, value: Any) -> None: ...

    def update(self, *args, **kwargs) -> None: ...

    def __contains__(self, key: str) -> bool: ...

    def get(self, key: str, default: Any = None) -> Any: ...

    def as_dict(self) -> dict[str, Any]: ...

    def items(self): ...

    def keys(self): ...

    def values(self): ...
```

Declare the allowed values and defaults once. Call [`get_config()`](#baseconfigsetget_config) again to read changes.

- [`load_from_file()`](#baseconfigsetload_from_file) reads INI by default. Override it for [JSON settings](https://github.com/ArchiveBox/django-abx-config/blob/main/tests/test_core_config.py).
- Declare `x-aliases` in `properties` to accept an existing setting name alongside a new one.
- [`find_config_source()`](#baseconfigsetfind_config_source) follows aliases and matching fallback values. Pass the sources in priority order.

```python
sources = (
    ("Environment", SiteConfig.environment_config()),
    ("File", SiteConfig.load_from_file(SiteConfig.config_path)),
)
source = SiteConfig.find_config_source("TIME_ZONE", config, sources)
```

#### `BaseConfigSet.environment_config`

```python
@classmethod
def environment_config(cls) -> dict[str, Any]: ...
```

Return only settings supplied by environment variables, with aliases resolved and JSON values decoded.

#### `BaseConfigSet.get_config`

```python
@classmethod
def get_config(
    cls,
    *,
    persisted: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Any] | None = None,
    include_env: bool = True,
    include_file: bool = True,
) -> Self: ...
```

Pass database values as `persisted` or omit it to read the file.

**Priority** · Environment variables → `overrides` → database or file → defaults

#### `BaseConfigSet.find_config_source`

```python
@classmethod
def find_config_source(
    cls, key: str, merged_config: Mapping[str, Any] | Self, source_inputs: tuple[tuple[str, Mapping[str, Any]], ...]
) -> str: ...
```

Return the label of the first source that supplied a setting. Pass sources in priority order. The lookup follows
aliases and matching fallback values.

#### `BaseConfigSet.load_from_file`

```python
@classmethod
def load_from_file(cls, config_path: Path) -> dict[str, Any]: ...
```

Read an INI file. Override this method to support another file format.

#### `BaseConfigSet.as_dict`

```python
def as_dict(self) -> dict[str, Any]: ...
```

Return settings as a dictionary, including extra values stored on the model.

### `config_quantity_unit`

[`from django_abx_config.forms import config_quantity_unit`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L17)

```python
def config_quantity_unit(config_key: str, description: str) -> str: ...
```

### `coerce_config_value`

[`from django_abx_config.forms import coerce_config_value`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L33)

```python
def coerce_config_value(raw_value: Any, schema: Mapping[str, Any]) -> Any: ...
```

Convert submitted form text to the type in a JSON Schema property and check the declared numeric limits.

### `ConfigFormMixin`

[`from django_abx_config.forms import ConfigFormMixin`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L111)

```python
class ConfigFormMixin(forms.BaseForm):
    def settings_schemas(self) -> Mapping[str, Mapping[str, Any]]: ...

    def resolve_settings(self, config: dict[str, Any]) -> BaseConfigSet: ...

    @cached_property
    def environment_keys(self) -> dict[str, str]: ...

    @staticmethod
    def is_sensitive_config_key(key: str) -> bool: ...

    def config_input_name(self, group: str, key: str) -> str: ...

    def submitted_setting(self, name, schema): ...

    def should_clean_config_key(self, key: str) -> bool: ...

    def merge_overrides(self, merged: dict[str, Any], overrides: dict[str, Any], changed: list[str] | None) -> None: ...

    def merge_settings(self, config, inherited): ...

    def build_config_field(
        self, group: str, config_key: str, prop_schema: Mapping[str, Any], runtime_config: Mapping[str, Any] | BaseConfigSet
    ) -> dict[str, Any]: ...

    def clean_config_overrides(
        self, effective_config: Mapping[str, Any] | BaseConfigSet, *, omit_inherited: bool = True
    ) -> dict[str, Any]: ...

    def config_groups(self, runtime_config: Mapping[str, Any] | BaseConfigSet) -> list[dict[str, Any]]: ...
```

Add a settings editor to a Django form.

- [`settings_schemas()`](#configformmixinsettings_schemas) lists the options for each panel.
- [`resolve_settings()`](#configformmixinresolve_settings) determines which values apply to the record.
- [`config_groups()`](#configformmixinconfig_groups) prepares the panels for display.
- Save the result of [`merge_settings()`](#configformmixinmerge_settings) on the record.

- Map setting names to environment variables with `environment_keys` to show their source and keep them out
  of form updates.
- Set `x-advanced` to move a control into **Advanced** or `writeOnly` to mask a sensitive value.
- Offer a selection of allowed values with `enum`. Numeric bounds, malformed JSON and conflicting edits to
  the same setting produce form errors.

#### `ConfigFormMixin.settings_schemas`

```python
def settings_schemas(self) -> Mapping[str, Mapping[str, Any]]: ...
```

Return the settings schemas that supply field names, labels and input types for this form.

#### `ConfigFormMixin.resolve_settings`

```python
def resolve_settings(self, config: dict[str, Any]) -> BaseConfigSet: ...
```

Return the effective settings for a dictionary of overrides, including any inherited values.

#### `ConfigFormMixin.merge_settings`

```python
def merge_settings(self, config, inherited): ...
```

Resetting an option removes its saved value so future changes to the default apply automatically.

#### `ConfigFormMixin.clean_config_overrides`

```python
def clean_config_overrides(self, effective_config: Mapping[str, Any] | BaseConfigSet, *, omit_inherited: bool = True) -> dict[str, Any]: ...
```

Validate submitted settings and return the overrides to store on the record.

#### `ConfigFormMixin.config_groups`

```python
def config_groups(self, runtime_config: Mapping[str, Any] | BaseConfigSet) -> list[dict[str, Any]]: ...
```

Build groups of controls for a settings panel from the resolved settings.
