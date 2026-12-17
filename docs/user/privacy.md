# Privacy

The Zenkit integration for Home Assistant is open source software that runs entirely inside your own Home Assistant instance. Its maintainers run no server and receive none of your data.

## What the integration sends

The integration only talks to the Zenkit host chosen in the setup (`https://app.zenkit.com` by default, or the host you entered). It sends:

- your Zenkit API key, to authenticate every request
- requests to read your account, organizations, workspaces, lists and items
- the changes you make from Home Assistant: items you add, edit, complete, reorder or delete, through the to-do entities, the `zenkit.*` actions or Assist

It sends nothing to the maintainers, has no analytics or telemetry, and contacts no other service.

## What stays in Home Assistant

- **Credentials**: the API key and the host are stored in the integration's config entry in your Home Assistant configuration (`.storage/core.config_entries`).
- **Your Zenkit data**: lists, items and account details (for example username, name and email address) are shown as entities. Home Assistant's recorder keeps their states and attributes in its history like those of any other entity; exclude entities in the [recorder settings](https://www.home-assistant.io/integrations/recorder/) if you don't want them recorded.
- **Diagnostics**: a diagnostics download leaves out the API key, names, email addresses and other personal account data, so it can be shared in an issue.

All of this stays on your Home Assistant instance and is removed with the integration's entry, except recorded history, which Home Assistant purges after its retention period.

## Zenkit

Your data in Zenkit is processed by Zenkit under its own [data protection terms](https://zenkit.com/en/trust-center/privacy/). To revoke the integration's access, delete or regenerate the API key in Zenkit's settings.

## Contact

Questions about this page: [open an issue](https://github.com/despokd/homeassistant-zenkit/issues).
