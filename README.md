**django-abxconfig**

[![Tests](https://github.com/ArchiveBox/django-abxconfig/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ArchiveBox/django-abxconfig/actions/workflows/tests.yml)
![Django 5.2+](https://img.shields.io/badge/Django-5.2%2B-0C4B33?logo=django&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-306998?logo=python&logoColor=white)

⚙️ **Load settings from an INI file, a database record and environment variables.** Define defaults and types once. The same definitions validate values and generate editable Django forms.

- Show which settings come from the environment so administrators know where to change them.
- Save only the settings a user edits. Other settings keep following the defaults.
- Turn time limits, file sizes and choices into sliders, switches and dropdowns.

![Session lifetime and the source of the saved value](https://raw.githubusercontent.com/ArchiveBox/django-abxconfig/main/docs/images/sessions.png)

1. **Install**

   ```sh
   uv add git+https://github.com/ArchiveBox/django-abxconfig.git
   ```

2. **Load settings**

   ```python
   from pathlib import Path
   from django_abxconfig.configset import BaseConfigSet


   class EmailConfig(BaseConfigSet):
       config_path = Path("email.conf")
       EMAIL_PORT: int = 25
       EMAIL_TIMEOUT: int = 60


   config = EmailConfig.get_config()
   print(config.EMAIL_TIMEOUT)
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
   INSTALLED_APPS += ["django_key_value_editor", "django_abxconfig"]
   ```

   [Form, view and template](https://github.com/ArchiveBox/django-abxconfig/blob/main/tests/test_forms.py#L51-L101) · [Settings panels](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/templates/django_abxconfig/plugin_config_grid.html)

![File upload memory limit and advanced settings](https://raw.githubusercontent.com/ArchiveBox/django-abxconfig/main/docs/images/uploads.png)

🔎 [Django settings](https://docs.djangoproject.com/en/5.2/topics/settings/) · [Pydantic Settings](https://pypi.org/project/pydantic-settings/) · [django-key-value-editor](https://github.com/ArchiveBox/django-key-value-editor) · [django-constance](https://pypi.org/project/django-constance/) · [Configuration model](https://github.com/ArchiveBox/ArchiveBox/blob/dev/archivebox/config/schema.py) · [Settings forms](https://github.com/ArchiveBox/ArchiveBox/blob/dev/archivebox/plugins/forms.py)

## API Reference

[`plugin_config_grid.html`](#plugin_config_gridhtml) · [`config_field_sections.html`](#config_field_sectionshtml) · [`read_ini_config`](#read_ini_config) · [`render_config_file_content`](#render_config_file_content) · [`BaseConfigSet`](#baseconfigset) · [`ConfigFormMixin`](#configformmixin)

### `plugin_config_grid.html`

Pass `form.config_groups(runtime_config)` as `plugin_groups` when including
[the settings grid](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/templates/django_abxconfig/plugin_config_grid.html).
The grid shows primary settings first. The user expands **Advanced** to edit the remaining fields.
Pass `section_template` to render a custom list of fields. Override `links` to add links for the current group.

### `config_field_sections.html`

[The section template](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/templates/django_abxconfig/config_field_sections.html) groups
consecutive fields by `section_label`. Set `section_header_template` to add content above each group.
Each field can select its own template. The default is `plugins/config_field.html`.

### `read_ini_config`

[`from django_abxconfig.configset import read_ini_config`](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/configset.py#L31)

Read an INI file into a single dictionary of settings, with uppercase keys.

`read_ini_config(config_path: str | Path) -> dict[str, Any]`

### `render_config_file_content`

[`from django_abxconfig.configset import render_config_file_content`](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/configset.py#L61)

Call before saving settings to disk. The supplied function picks a section for each key. Write the returned INI
text to the file your application loads.

`render_config_file_content(config, *, section_for_key, header='')`

### `BaseConfigSet`

[`from django_abxconfig.configset import BaseConfigSet`](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/configset.py#L161)

Define a subclass with typed fields and defaults. Call [`get_config()`](#baseconfigsetget_config) at startup or when settings change. Each
call builds a new validated object, so code holding an earlier object keeps its previous values.

#### `BaseConfigSet.get_config`

Start with `persisted` values or read the configured file if that argument is omitted. Apply overrides, then
environment variables. Even an empty persisted dictionary takes precedence over the file.

`get_config(*, persisted=None, overrides=None, include_env=True, include_file=True)`

### `ConfigFormMixin`

[`from django_abxconfig.forms import ConfigFormMixin`](https://github.com/ArchiveBox/django-abxconfig/blob/main/django_abxconfig/forms.py#L111)

Mix this into a Django form to edit settings for one record. Supply field definitions in `settings_schemas()`
and inherited values in `resolve_settings()`. On display, `config_groups()` builds the controls. On submission,
save the dictionary returned by [`merge_settings()`](#configformmixinmerge_settings).

#### `ConfigFormMixin.merge_settings`

Apply submitted edits to a copy of the saved overrides. Unchanged settings continue to follow inherited defaults
when those defaults change.

`merge_settings(config, inherited)`
