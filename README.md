**django-abx-config**

[![Tests](https://github.com/ArchiveBox/django-abx-config/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ArchiveBox/django-abx-config/actions/workflows/tests.yml)
![Django 5.2+](https://img.shields.io/badge/Django-5.2%2B-0C4B33?logo=django&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-306998?logo=python&logoColor=white)

⚙️ **Give administrators a settings page while keeping deployment settings under your control.** Define types, defaults and limits once. Use them to validate values from a file, a database record or environment variables and to build Django forms.

- **Trace a value** to its source. Show whether a timeout comes from the environment, a saved override or a default.
- **Save only edits.** Restoring the inherited value removes the override, so a future change to the default takes effect.
- **Group settings into panels.** Use switches and dropdowns for common choices, sliders for time and file sizes, and **Advanced** for less frequent edits.
- **Keep sensitive fields private.** Mask passwords and tokens, preserve unchanged secrets and protect settings controlled by the environment.

![Session lifetime and the source of the saved value](https://raw.githubusercontent.com/ArchiveBox/django-abx-config/main/docs/images/sessions.png)

1. **Install**

   ```sh
   uv add git+https://github.com/ArchiveBox/django-abx-config.git
   ```

2. **Load settings**

   ```python
   from pathlib import Path
   from django_abx_config.configset import BaseConfigSet


   class EmailConfig(BaseConfigSet):
       config_path = Path("email.conf")
       EMAIL_PORT: int = 25
       EMAIL_TIMEOUT: int = 60


   config = EmailConfig.get_config()
   print(config.EMAIL_TIMEOUT)

   # Preview the saved mail settings with a longer timeout.
   saved = {"EMAIL_PORT": "587"}
   preview = EmailConfig.get_config(persisted=saved, overrides={"EMAIL_TIMEOUT": 90})
   ```

   ```mermaid
   flowchart LR
       A[Defaults] --> B[INI file or saved values]
       B --> C[Overrides]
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
The grid shows primary settings first. The user expands **Advanced** to edit the remaining fields.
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

Call before saving settings to disk. The supplied function picks a section for each key. Write the returned INI
text to the file your application loads.

### `BaseConfigSet`

[`from django_abx_config.configset import BaseConfigSet`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/configset.py#L161)

Define a subclass with typed fields and defaults. Call [`get_config()`](#baseconfigsetget_config) at startup or when settings change. Each
call builds a new validated object, so code holding an earlier object keeps its previous values.

- `load_from_file()` reads INI by default. Override it for [JSON settings](https://github.com/ArchiveBox/django-abx-config/blob/main/tests/test_core_config.py#L142).
- Declare `x-aliases` in `properties` to accept an existing setting name alongside a new one.
- `find_config_source()` follows aliases and matching fallback values. Pass the sources in priority order.

```python
sources = (("Environment", EmailConfig.environment_config()), ("Database", saved))
current = EmailConfig.get_config(persisted=saved)
source = EmailConfig.find_config_source("EMAIL_PORT", current, sources)
```

#### `BaseConfigSet.get_config`

Start with `persisted` values or read the configured file if that argument is omitted. Apply overrides, then
environment variables. Even an empty persisted dictionary takes precedence over the file.

### `ConfigFormMixin`

[`from django_abx_config.forms import ConfigFormMixin`](https://github.com/ArchiveBox/django-abx-config/blob/main/django_abx_config/forms.py#L111)

Mix this into a Django form to edit settings for one record. Supply field definitions in `settings_schemas()`
and inherited values in `resolve_settings()`. On display, `config_groups()` builds the controls. On submission,
save the dictionary returned by [`merge_settings()`](#configformmixinmerge_settings).

- Map setting names to environment variables with `environment_keys` to show their source and keep them out of form updates.
- Set `x-advanced` to move a control into **Advanced** or `writeOnly` to mask a sensitive value.
- Offer a selection of allowed values with `enum`. Numeric bounds, malformed JSON and conflicting edits to the same setting produce form errors.

#### `ConfigFormMixin.merge_settings`

Apply submitted edits to a copy of the saved overrides. Unchanged settings continue to follow inherited defaults
when those defaults change.
