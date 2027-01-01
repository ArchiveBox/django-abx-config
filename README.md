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

### `render_config_file_content`

[`from django_abx_config.configset import render_config_file_content`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L61)

Choose a section for each setting and write the resulting INI text to the application’s configuration file.

### `BaseConfigSet`

[`from django_abx_config.configset import BaseConfigSet`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L161)

Declare the allowed values and defaults once. Call [`get_config()`](#baseconfigsetget_config) again to read changes.

- `load_from_file()` reads INI by default. Override it for [JSON settings](https://github.com/ArchiveBox/django-abx-config/blob/main/tests/test_core_config.py#L142).
- Declare `x-aliases` in `properties` to accept an existing setting name alongside a new one.
- `find_config_source()` follows aliases and matching fallback values. Pass the sources in priority order.

```python
sources = (
    ("Environment", SiteConfig.environment_config()),
    ("File", SiteConfig.load_from_file(SiteConfig.config_path)),
)
source = SiteConfig.find_config_source("TIME_ZONE", config, sources)
```

#### `BaseConfigSet.get_config`

Pass database values as `persisted` or omit it to read the file.

**Priority** · Environment variables → `overrides` → database or file → defaults

### `ConfigFormMixin`

[`from django_abx_config.forms import ConfigFormMixin`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L111)

Add a settings editor to a Django form.

- `settings_schemas()` lists the options for each panel.
- `resolve_settings()` determines which values apply to the record.
- `config_groups()` prepares the panels for display.
- Save the result of [`merge_settings()`](#configformmixinmerge_settings) on the record.

- Map setting names to environment variables with `environment_keys` to show their source and keep them out of form updates.
- Set `x-advanced` to move a control into **Advanced** or `writeOnly` to mask a sensitive value.
- Offer a selection of allowed values with `enum`. Numeric bounds, malformed JSON and conflicting edits to the same setting produce form errors.

#### `ConfigFormMixin.merge_settings`

Resetting an option removes its saved value so future changes to the default apply automatically.
