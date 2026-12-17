# Zenkit Todo

## Element roles

`GET /api/v1/lists/{listAllId}/elements` returns a list's elements (fields). Each element has an undocumented `resourceRole` that says what it means, independent of its user-visible (localized) name:

| `resourceRole` | `elementcategory` | Example name | Entry key |
| --- | --- | --- | --- |
| `title` | 1 (text) | Titel | `<uuid>_text` |
| `stage` | 6 (categories) | Phase | `<uuid>_categories`, `<uuid>_categories_sort` |
| `notes` | 1 (text) | Notizen | `<uuid>_text` |
| `dueDate` | 4 (date) | Fälligkeitsdatum | `<uuid>_date` |
| `assignments` | 14 (persons) | Zugewiesen an | `<uuid>_persons`, `<uuid>_persons_sort` |
| `files` | 15 | Anhänge | |
| `tags` | 6 (categories) | Tags | `<uuid>_categories`, `<uuid>_categories_sort` |
| `subtasks` | 18 (subentries) | Subitems | `<uuid>_references`, `_parents`, `_path`, … (see [Sub-items](#sub-items-dependencies-and-checklists)) |
| `dependencies` | 19 (dependencies) | Abhängigkeiten | `<uuid>_references`, `_tags`, `_milestone` |

- Lists of type `database` (e.g. created empty) only have `title`; elements without a role return `resourceRole: null`.
- `isPrimary: true` marks the title element on every list, including `database` lists.
- `GET /api/v1/lists/{listAllId}` has `resourceType` (`taskList`, `project`, `database`) and `appType` (`todos`, `base`).

## Status

- Status is the element with `resourceRole: "stage"` (single-select categories, `elementData.multiple: false`).
- Its options are `elementData.predefinedCategories`. Each has an `id`, a `uuid` and a `resourceRole`:
  - `todo`: open (e.g. "Zu bearbeiten", `#0089d1`)
  - `done`: completed (e.g. "Erledigt", `#3ba744`)
  - user-added options (e.g. "In Bearbeitung") have `resourceRole: null`
- Option names are localized and user-editable, so match on `resourceRole`, not on `name` or `colorHex`.
- `businessData.categories` on the element holds the default option ids for new entries (may be `[]`).
- An entry stores the status twice: `<uuid>_categories` is a list of option ids, `<uuid>_categories_sort` is a list of option objects (`id`, `uuid`, `name`, `colorHex`).

## Writing entries

Verified against a `taskList` (2026-10-25):

- Set status: `PUT /lists/{listAllId}/entries/{entryAllId}` with `{"<uuid>_categories": [optionId]}`. `_categories_sort` is updated by Zenkit.
- Writing `_categories_sort` returns `200` but is **silently ignored**.
- `{"<uuid>_categories": []}` clears the status.
- One PUT can set several fields, e.g. `{"<titleUuid>_text": "...", "<stageUuid>_categories": [optionId]}`.
- `POST /lists/{listAllId}/entries` accepts field values next to `uuid`, so an entry can be created with title, notes, due date and status in one request.
- `POST /lists/{listId}/entries/delete/filter` with `{"listEntryIds": [id]}` deprecates entries: a GET by uuid still returns them with `deprecated_at` set, but the filter endpoint with `allowDeprecated: false` no longer lists them.

Labels and assignees, verified against a `taskList` and a `project` (2026-11-05):

- Labels (`tags`, `elementData.multiple: true`) are written like the status: `{"<uuid>_categories": [optionId, ...]}`. Options are `elementData.predefinedCategories` with `resourceRole: null`.
- New options can't be created through the API: `POST /lists/{listAllId}/elements/{elementAllId}/categories` (and variants with numeric ids or `predefinedcategories`) return `404`. Labels have to be added in Zenkit first.
- `taskList`s have no `tags` element, `project`s have one.
- Assignees (`assignments`, category 14): `{"<uuid>_persons": [userId, ...]}` with numeric user ids. Zenkit returns `<uuid>_persons_sort` with `id`, `displayname`, `username`, `initials` and the image fields.
- The members of a list come from `GET /lists/{listAllId}/users` ("Get users for list" in the docs, without a response): users with `id`, `displayname`, `fullname`, `username` and `roleId` (e.g. `listOwner`), but no email.

Checklists, verified against a `taskList` (2026-11-05):

- `POST /lists/{listAllId}/entries` accepts `"checklists": [{"uuid", "name", "items": [{"text", "checked"}], "shouldCheckedItemsBeHidden"}]` next to the fields, so a new entry gets its checklists in one request. Each checklist needs a `uuid` (`400` `C21` without), items are only `text` and `checked`.
- `PUT /lists/{listAllId}/entries/{entryAllId}/checklists` takes `{"checklists": [...]}` (a bare array is rejected with `400`) and replaces all checklists of the entry.

Text and date fields, verified against a `taskList` (2026-10-25):

- Text (`notes`): `{"<uuid>_text": "..."}`. Stored as plain text (`<uuid>_textType: "plain"`), line breaks and Markdown characters are kept as is. Zenkit also returns `<uuid>_searchText`.
- Clear a text with `null`; it is then returned as `""`.
- Date (`dueDate`): an entry has `<uuid>_date`, `<uuid>_hasTime`, `<uuid>_endDate` and `<uuid>_duration`.
  - Date only: `{"<uuid>_date": "2026-11-03", "<uuid>_hasTime": false}`.
  - With time: `{"<uuid>_date": "2026-11-03T14:30:00.000Z", "<uuid>_hasTime": true}`, stored and returned in UTC.
  - The integration always writes `_hasTime` together with `_date`.
  - Clear with `{"<uuid>_date": null}`; `""` is rejected with `400` (`C21`, "not a valid ISO date string").


### Write-once databases (announced)

Noted on 2026-12-17: Zenkit is bringing write-once databases. Entries of `database` lists can then be created but not edited. It's not live yet, and how the API answers an edit (status code, error) isn't known. Check the [roadmap](README.md#resources) for when it ships.

What it would mean for the integration: creating items keeps working (to-do entity and `zenkit.create_entry`). Ticking, renaming, changing the description, due date or order of an item in a database list would fail, and maybe deleting too. Once it's live, verify the error and decide whether database lists should become read-only in the to-do entity (no update features) instead of failing on each edit.

## Reading entries

`POST /lists/{shortId}/entries/filter/list` returns at most `limit` entries (the integration uses 100) plus `countData.filteredTotal`; page with `skip`. An empty list returns `listEntries: null`.

Every entry has top-level `created_at`, `updated_at` and `deprecated_at` (ISO 8601 in UTC with milliseconds, e.g. `"2026-11-27T17:19:09.477Z"`), `created_by` / `updated_by` (user ids) and `created_by_displayname` / `updated_by_displayname`. Any change to the entry sets `updated_at`, checklist edits included (observed 2026-12-02).

The body is validated strictly: unknown properties are rejected with `400` (`C21`, `Property '…' is not allowed`). There is no sort option (`orderBy`, `sortBy`, `sort`, `order`, `sortDirection` and `sortElementId` were all rejected, at the top level and inside `filter`, 2026-12-02), entries always come in [entry order](#entry-order).

Observed 2026-10-25 on a list with 1383 entries (14 pages): 42 pages fetched back to back all returned 200 in 0.12–0.25 s, with no rate-limit or `Retry-After` headers. A page occasionally fails with a body that isn't JSON (seen once in HA, not reproducible), so error bodies must not be parsed as JSON. The docs give 200 requests per minute per user and 500 per IP address, see [General rules](api-reference.md#general-rules). If Zenkit answers `429` and sends a `Retry-After` header (seconds or an HTTP date), the integration waits that long before its next poll; without the header it polls at the normal interval (#96). Whether Zenkit sends it on a `429` hasn't been observed yet. On 2026-12-06 about 100 filter requests sent back to back (plus the local HA instance polling with the same key) got `429` with error code `D2` ("You exceeded the maximum number of requ…"); a few minutes later requests went through again.

### Filtering entries

The `filter` body of the same endpoint takes `{"AND": {"TERMS": [term, ...]}}` (or `OR`). Not in readable docs, found from the validation errors (`400`, `C21`) on 2026-11-05:

- A term needs `elementId` (numeric, `elementUuid` is not accepted) and `modus`: `isEmpty`, `contains`, `equals`, `startsWith`, `endsWith`, `inRange`, `greaterOrEqual`, `lessOrEqual`, `containsCurrentUser` or `null`. `type`, `NOT` and a list under `AND` are rejected.
- The value key is the element category's `filterKeys` from `GET /elementcategories`; for categories (6) it is `filterCategories` with option ids.
- `"negated": true` inverts a term.
- `countData.total` stays the unfiltered count, `filteredTotal` is the filtered one.

The integration leaves out completed entries with:

```json
{"AND": {"TERMS": [{"elementId": <stage id>, "modus": "contains", "filterCategories": [<done option id>], "negated": true}]}}
```

This keeps entries with an empty status. Checked on 16 lists (2,102 entries, 360 open, 34 with an empty status): the filtered entries matched the integration's own completion check on every list. A shopping list went from 1,407 entries (15 pages) to 7 (1 page). `contains` without `negated` and the done option returned the 1,400 completed ones; `modus: isEmpty` on the status element returned 0, even with entries without a status.

#### Date filters

Created_at (category 8), Updated_at (9) and Date (4) have the filter keys `dateType` (a number), `dateFrom` and `dateTo`. Every list has its own Created_at and Last Updated elements, so the term uses that element's `id`.

`dateType` alone picks the range: `greaterOrEqual`, `lessOrEqual` and `equals` gave identical counts for every `dateType` from 0 to 25 (2026-12-06). Relative ranges follow Europe/Berlin, not UTC (the account's time zone or Zenkit's server time, not distinguishable with one account): entries updated between 00:00 Berlin and 00:00 UTC counted as "today".

Derived from counts on Last Updated, compared with the `updated_at` of all entries, on a list with 156 entries updated over the past month (2026-12-06, a Sunday) and on a shopping list with 1,477 (2026-12-02 and 2026-12-06):

| `dateType` | Meaning | Uses `dateFrom` / `dateTo` |
| --- | --- | --- |
| `0`, `15`, `18` | no restriction | no |
| `1` | this year | no |
| `2`, `3` | this week, this month or the last 7 days (identical counts on every list, December started on a Tuesday) | no |
| `4` | yesterday | no |
| `5` | today | no |
| `10` | absolute range | yes, see below |
| `11` | last week (2026-11-23 to 11-29: 15 entries; last 7 days: 1) | no |
| `12` | last month (8 entries; last 30 days: 13) | no |
| `13` | last year | no |
| `16` | before today (all but the 4 entries of today) | no |
| `6`–`9`, `14`, `17`, `19`–`25` | nothing matched; probably future ranges (tomorrow, next week, …), untested because no list has future dates | no |

With `dateType: 10`:

- `dateFrom` only: from that time on; `dateTo` only: up to that time; both: the range in between. Neither: nothing matches.
- Compared at second precision: milliseconds are dropped on both sides (`dateFrom` `…18:24:20.087Z` still matched an entry updated at `…18:24:20.086Z`, `…12:40:09.000Z` left out one at `…12:40:08.468Z`).
- A date without time (`"2026-12-06"`) means midnight UTC.

Done filter plus `dateType: 10` with `dateFrom` = now minus 7, 10, 14 and 30 days on the shopping list returned 0, 8, 14 and 67 entries, the same as counting the 1,473 completed entries locally. Completed entries changed since a point in time, as the integration fetches the recently completed ones (`recently_completed_filter` in `elements.py`):

```json
{"AND": {"TERMS": [
  {"elementId": <stage id>, "modus": "contains", "filterCategories": [<done option id>]},
  {"elementId": <Last Updated id>, "modus": "greaterOrEqual", "dateType": 10, "dateFrom": "2026-11-25T00:00:00.000Z"}
]}}
```

[`entries/sync`](api-overview.md#watermark-sync) with a watermark also returns the entries changed since a point in time, but takes no filter, so it would return open and completed entries alike.

## Entry order

Every entry has a top-level `sortOrder`, also on lists without a Subitems element. It is unrelated to the Subitems `<uuid>_sortOrder` ([Sub-items](#sub-items-dependencies-and-checklists)).

Observed 2026-11-12 on three `taskList`s (1418, 135 and 20 entries):

- A decimal number, returned as a string by `entries/filter/list` (`"-7633.0040410005695"`) and as a number by create and reorder. Never `null`, unique per list.
- `entries/filter/list` returns entries sorted ascending by it; the request can't sort by anything else ([Reading entries](#reading-entries)).
- A new entry gets a value below the lowest one (top of the list; seen −2 to −4), matching the account setting `defaultSortOrderForNewEntries: lowest` ([Current user](zenkit-account.md#current-user)).

Reorder with `PUT /api/v1/lists/{listAllId}/entries/{listEntryAllId}/reorder` (in the docs as "Reorder an entry"), body `{"beforeAnchorId": <id>}`, tested with throwaway entries in a `taskList`:

| `beforeAnchorId` | Result |
| --- | --- |
| id of an entry | Moved right after it: `sortOrder` becomes the midpoint of the anchor and its next entry (`-203` and `-201` → `-202`) |
| id of the last entry | Moved to the bottom: last `sortOrder` + `0.000001` |
| `null`, or `{}` | Moved to the top: lowest `sortOrder` − `0.000001` |
| a uuid | `400` (`C21`, "not of type Number") |
| unknown id | `404` (`C2`, "the anchor item was not found") |

- Only the moved entry's `sortOrder` changes, others are not renumbered.
- The entry in the path may be the numeric id or the uuid; the anchor must be the numeric `id`.
- The response is the moved entry.
- Not checked: sub-items, and what happens once midpoints run out of float precision.

## Sub-items, dependencies and checklists

Observed 2026-11-05 on a `project` list ("testproj") with a Subitems and a Dependencies element, by setting and then clearing relations, and read-only on 15 `taskList`s. The keys are also listed in `GET /api/v1/elementcategories` (public, `businessDataDefinition`).

Subentries (category 18, `resourceRole: "subtasks"`, `singleton: true`), per entry:

| Key | Example | Meaning |
| --- | --- | --- |
| `<uuid>_references` | `["<child uuid>"]` | uuids of the direct sub-items (children) |
| `<uuid>_references_sort` | `[{"uuid", "displayString", …}]` | the children as entry objects |
| `<uuid>_parents` | `["<root uuid>", "<parent uuid>"]` | all ancestors from the root, the last is the direct parent |
| `<uuid>_path` | `"00000001.00000001"` | ltree path, one segment per level |
| `<uuid>_sortOrder` | `3` | position among siblings, `null` for a sub-item |
| `<uuid>_connected` | `true` | element `businessData.connected` is `true` too |

- Set sub-items on the parent: `PUT` `{"<uuid>_references": [childUuid]}`. Zenkit then sets the child's `_parents` and `_path`; `[]` clears it.
- Changing the tree renumbers the top-level `_path` segments of other entries (their `_sortOrder` stays), so clearing relations again does not restore the previous path order.

Dependencies (category 19, `resourceRole: "dependencies"`, `singleton: true`), per entry: `<uuid>_references` (uuids of the linked entries), `<uuid>_references_sort` (as entry objects), `<uuid>_tags` (`{}`) and `<uuid>_milestone` (`false`). A dependency is only stored on the entry it was written to, not mirrored on the referenced entry. Which side the Zenkit UI shows as the predecessor was not checked.

Hierarchy (category 17) was on none of the lists. Its category definition has a single text value (`businessDataDefinition.value`, `sortKey: "value"`, filter key `level`), so the entry key is assumed to be `<uuid>_value`.

Checklists are not an element: every entry has a top-level `checklists` array (also `[]` on lists without any):

```json
"checklists": [
  {
    "name": "Checklist",
    "uuid": "0341d82b-…",
    "items": [{"text": "…", "checked": false}],
    "shouldCheckedItemsBeHidden": false
  }
]
```

Checklist items have no uuid. Writing checklists is untested.
