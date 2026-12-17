# API overview

What the [Zenkit API](https://base.zenkit.com/docs/api/overview/structure) offers beyond the endpoints the integration uses, checked on 2026-11-05 for [#2](https://github.com/despokd/homeassistant-zenkit/issues/2). For which of these the integration will use, see the decisions in #2.

The API docs render client-side: a plain HTTP fetch returns only an HTML shell, so read them in a browser, or list all routes with the script in [API reference map](api-reference.md). Most endpoint pages list only the path and the response codes, without a request body.

Zenkit has no separate calendar, board or timeline resources. Calendar, Kanban and Gantt are views of a list's entries and elements.

## Element categories

`GET /api/v1/elementcategories` returns all element (field) types. **It needs no API key.**

| `id` | `name` | | `id` | `name` |
| --- | --- | --- | --- | --- |
| 1 | Textfield | | 11 | Created_by |
| 2 | Number | | 12 | Updated_by |
| 3 | Link | | 13 | Deprecated_by |
| 4 | Date | | 14 | Persons |
| 5 | Checkbox | | 15 | Files |
| 6 | Categories | | 16 | References |
| 7 | Formula | | 17 | Hierarchy |
| 8 | Created_at | | 18 | Subentries |
| 9 | Updated_at | | 19 | Dependencies |
| 10 | Deprecated_at | | | |

All have `group: "Control"`. An element's `elementcategory` is one of these ids, see [Element roles](zenkit-todo.md#element-roles).

The [Checklist type](https://base.zenkit.com/docs/api/type/checklist) is `{uuid, name, items, shouldCheckedItemsBeHidden}`; checklists are written with `PUT /lists/{listAllId}/entries/{entryAllId}/checklists`.

## Webhooks

- `POST /api/v1/webhooks` creates a webhook, `DELETE /api/v1/webhooks/{webhookId}` removes it. The docs don't show the request body.
- [Webhook](https://base.zenkit.com/docs/api/type/webhook) fields: `triggerType`, `url`, `workspaceId`, `listId`, `listEntryId` (scope), `userId`, `provider`, `locale`.
- `triggerType` ([WebhookTriggerType](https://base.zenkit.com/docs/api/type/webhooktriggertype)): `0` Entry, `1` Activity, `2` Notification, `3` System Message, `4` Comment.
- Zenkit has to reach the webhook URL, so a Home Assistant instance would need a public URL.

## Notifications

[NotificationType](https://base.zenkit.com/docs/api/type/notificationtype): `personAdded`, `listShare`, `workspaceShare`, `subscription`, `reminder`, `mention`. For the endpoints see [Access and notifications](zenkit-account.md#access-and-notifications).

## Activities

- [ActivityType](https://base.zenkit.com/docs/api/type/activitytype): `0` comment, `1` created, `2` updated, `3` deprecated, `4` imported, `5` copied, `6` restored, `7` bulk operation in list, `8` deleted.
- Activities can be searched per user, workspace, list and entry (`GET .../activities?limit&skip&filter`). `POST /lists/{listAllId}/activities/sync` returns list activities after a watermark.

Observed 2026-12-02 with `GET /lists/{shortId}/activities?limit=1000` on a shopping list:

- The response is `{activities, thereAreMoreResults, total, skipped}`, newest first. `total` was `true`, not a count.
- An activity has `type`, `created_at`, `listEntryUUID`, `listEntryId`, `listEntryDisplayString`, `changedDataElementId`, `changedData`, `isBulk`, `bulk_rowcount` and user, list and workspace fields. Not every activity has `listEntryUUID`.
- Types seen besides the documented ones: `29`, `32`–`35` and `40`, the last four for checklist changes (`changedData.checklist`, `checklistItem`, `from`/`to`, `checklistItemsFrom`).
- A status change is `type: 2` with `changedDataElementId` = the status element and `changedData.categories` = `{elementcategoryId, valueFrom, valueTo, valueFromIsDone, valueToIsDone, valueFromAsStrings, valueToAsStrings}`. `valueToIsDone: true` marks the completion.
- An activity's `created_at` equals the entry's `updated_at` from that change. For 342 of 356 completed entries in the window, `updated_at` was exactly the time of their last status-to-done activity; the others were edited again afterwards.

Observed 2026-12-06 on two lists:

- `skip` pages through the activities (`skipped` echoes it). `limit=5000` returned 5,000 activities; no upper limit was hit.
- `filter` is a number from `0` to `6` (`Only following values are allowed: 0, 1, 2, 3, 4, 5, 6`), not a JSON filter. `0`, `1` and `3` returned all activities, `2` and `5` only comments (type `0`), `4` comments and a creation, `6` list-level changes (list renamed, no entry). None selects status changes.
- No other query parameter is accepted (`type`, `since` and `lastActivityId` were rejected with `Property '…' is not allowed`), so activities can't be filtered by type or date on the server. `activities/sync` (see [Watermark sync](#watermark-sync)) can start at a point in time instead.

## Watermark sync

`POST /lists/{listShortId}/entries/sync` and `POST /lists/{listShortId}/activities/sync` return a list's entries or activities in the order they changed, oldest first. Observed 2026-12-06:

- The body takes `watermark`, `limit` and `excludeDeprecatedBefore`; `filter` and other properties are rejected.
- The response is `{listEntries | activities, nextWatermark}`, with `nextWatermark = {id, updated_at}` of the newest item in the batch. Inside a batch `entries/sync` lists the entries newest first (`activities/sync` oldest first), but each call continues after the previous one's watermark.
- Without a watermark the sync starts at the oldest item. A hand-made watermark `{"id": 0, "updated_at": "<ISO time>"}` starts at that time: from `2026-12-05T00:00:00.000Z` `entries/sync` returned the same 7 entries as the [date filter](zenkit-todo.md#date-filters) with that `dateFrom`, and `activities/sync` the 17 activities since then.
- `limit` defaults to 100; `500` returned 500 entries.
- `entries/sync` includes deprecated entries (with `deprecated_at`) and completed ones. `excludeDeprecatedBefore` leaves out the entries deprecated before that time.
- Without changes after the watermark it returns `listEntries: []` and the watermark it was sent as `nextWatermark`, also with `limit: 1`.
- Entries are ordered by `updated_at`, then `id`, and a watermark continues by `id` within the same `updated_at`: 5 entries with the same `updated_at` (to the millisecond) came in pages of 2 without gaps or duplicates.
- No rate-limit headers on `entries/sync` or `filter/list` (both about 70 ms), so whether a sync counts less than a filter request is unknown.

Which changes show up, tried on a throwaway list on 2026-12-06 (the entry comes back with its new `updated_at`, unless noted):

| Change | `entries/sync` | `activities/sync` |
| --- | --- | --- |
| Field value (title, status, …), checklist | yes | type `2`, checklist types `32`–`35`, `40` |
| Reorder (`PUT …/entries/{uuid}/reorder`) | yes, with the new `sortOrder` | probably type `49` (seen in that batch, not otherwise explained) |
| Deprecate (`POST /lists/{id}/entries/delete/filter` or `DELETE /lists/{id}/entries/{entryId}`) | yes, with `deprecated_at` | type `3` |
| Deprecating it again | no, returns `[]`, the entry stays deprecated | — |
| Restore (`PUT /lists/{id}/entries/{entryId}/restore`, empty body) | yes, `deprecated_at: null` | type `6` |
| Comment (`POST /users/me/lists/{id}/entries/{entryId}/activities`, `{"message"}`) | yes, `comment_count` goes up | type `0` |
| Rename a field (`PUT /lists/{id}/elements/{elementId}`, `{"name"}`) | no | type `2` with `changedDataElementId`, no entry, `changedData.name` |
| Rename a categories option (same endpoint, `{"elementData"}` without `resourceRole` in the options) | yes, every live entry with that option, all with the same `updated_at` | type `50`, `categoryNameFrom` / `categoryNameTo` |

`Zenkit.sync_entries` sends `limit: 500` (`SYNC_LIMIT`) and fetches batches until one isn't full or the watermark stops moving. The sync takes no filter, so `is_open_entry` and `is_recently_completed` in `elements.py` sort its entries the way `open_entries_filter` and `recently_completed_filter` would (used after a write, not yet while polling, #109; see [Data flow](../technical/data-flow.md)).

No endpoint deletes an entry permanently (`permanent`, `hardDelete`, `entries/purge/filter` and others don't exist), so deleted entries stay visible to the sync as deprecated. The list's own `updated_at` (`GET /lists/{shortId}`, `workspacesWithLists`) changed for none of the above. A change by another user couldn't be tried with one account.

`activities/sync` with a watermark at "now minus N days" gives the status changes of a whole list since then (`type: 2`, `changedData.categories.valueToIsDone: true`, see [Activities](#activities)) without a request per entry.

## Calendar synchronization

The Calendar Synchronization endpoints connect a list or workspace to an external calendar provider via OAuth (`GET /users/me/oauth/calendars/{provider}`, `POST /lists/{listAllId}/connections/calendar`, `POST /workspaces/{workspaceAllId}/connections/calendar`). The API docs show no ICS feed, so these endpoints are no source for an HA calendar; use the entries' due dates instead.

## Kanban sort

`PUT /lists/{listAllId}/elements/{elementAllId}/kanbanSort` reorders the columns (category options) of a Kanban view. It only writes view order.
