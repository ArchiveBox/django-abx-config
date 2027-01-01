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

[`plugin_config_grid.html`](#plugin_config_gridhtml) · [`config_field_sections.html`](#config_field_sectionshtml) · [`read_ini_config`](#read_ini_config) · [`render_config_file_content`](#render_config_file_content) · [`BaseConfigSet`](#baseconfigset) · [`ConfigFormMixin`](#configformmixin)

### `plugin_config_grid.html`

Pass `form.config_groups(runtime_config)` as `plugin_groups` when including
[the settings grid](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/templates/django_abx_config/plugin_config_grid.html).
Keep common settings visible and put less frequent choices under **Advanced**.
Pass `section_template` to render a custom list of fields. Override `links` to add links for the current group.

### `config_field_sections.html`

[The section template](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/templates/django_abx_config/config_field_sections.html) groups
consecutive fields by `section_label`. Set `section_header_template` to add content above each group.
Each field can select its own template. The default is `plugins/config_field.html`.

### `read_ini_config`

[`from django_abx_config.configset import read_ini_config`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L31)

Read an INI file into a single dictionary of settings, with uppercase keys.

`read_ini_config(config_path: str | Path) -> dict[str, Any]`

### `render_config_file_content`

[`from django_abx_config.configset import render_config_file_content`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L61)

Return INI text ready to save. `section_for_key` receives each uppercase setting name and returns
the section it belongs to. Lists, tuples and dictionaries are encoded as JSON so [`read_ini_config()`](#read_ini_config)
and the settings model can load the values again.

`render_config_file_content(config, *, section_for_key, header='')`

### `BaseConfigSet`

[`from django_abx_config.configset import BaseConfigSet`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L162)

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

Return only settings supplied by environment variables, with aliases resolved and JSON values decoded.

`environment_config() -> dict[str, Any]`

#### `BaseConfigSet.get_config`

Pass database values as `persisted` or omit it to read the file.

**Priority** · Environment variables → `overrides` → database or file → defaults

`get_config(*, persisted=None, overrides=None, include_env=True, include_file=True)`

#### `BaseConfigSet.find_config_source`

Return the label of the first source that supplied a setting. Pass sources in priority order. The lookup follows
aliases and matching fallback values.

`find_config_source(key, merged_config, source_inputs)`

#### `BaseConfigSet.load_from_file`

Read an INI file. Override this method to support another file format.

`load_from_file(config_path: Path) -> dict[str, Any]`

#### `BaseConfigSet.as_dict`

Return settings as a dictionary, including extra values stored on the model.

`as_dict() -> dict[str, Any]`

### `ConfigFormMixin`

[`from django_abx_config.forms import ConfigFormMixin`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L111)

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

Return the settings schemas that supply field names, labels and input types for this form.

`settings_schemas() -> Mapping[str, Mapping[str, Any]]`

#### `ConfigFormMixin.resolve_settings`

Return the effective settings for a dictionary of overrides, including any inherited values.

`resolve_settings(config: dict[str, Any]) -> BaseConfigSet`

#### `ConfigFormMixin.merge_settings`

Resetting an option removes its saved value so future changes to the default apply automatically.

`merge_settings(config, inherited)`

#### `ConfigFormMixin.clean_config_overrides`

Validate submitted settings and return the overrides to store on the record.

`clean_config_overrides(effective_config, *, omit_inherited=True)`

#### `ConfigFormMixin.config_groups`

Build groups of controls for a settings panel from the resolved settings.

`config_groups(runtime_config)`
