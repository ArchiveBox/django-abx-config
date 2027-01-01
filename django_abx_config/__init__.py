"""### `plugin_config_grid.html`

Pass `form.config_groups(runtime_config)` as `plugin_groups` when including
[the settings grid](django_abx_config/templates/django_abx_config/plugin_config_grid.html).
Keep common settings visible and put less frequent choices under **Advanced**.
Pass `section_template` to render a custom list of fields. Override `links` to add links for the current group.

### `config_field_sections.html`

[The section template](django_abx_config/templates/django_abx_config/config_field_sections.html) groups
consecutive fields by `section_label`. Set `section_header_template` to add content above each group.
Each field can select its own template. The default is `plugins/config_field.html`.
"""
