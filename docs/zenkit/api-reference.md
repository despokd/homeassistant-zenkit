# API reference map

Every route and data type in the [Zenkit API docs](https://base.zenkit.com/docs/api/overview/structure), checked on 2026-12-18 (73 routes in 14 groups, 45 types), with what the integration uses and what Home Assistant could do with the rest. Observed behavior and quirks stay in the topic pages linked from the tables.

## Keeping this up to date

The docs render client-side from data in a chunk of the web app (`zenkit-api-documentation-*.js`). [`scripts/zenkit_api_catalog.py`](../../scripts/zenkit_api_catalog.py) downloads that chunk and prints one line per route (method, path, group, title, docs id, parameters, body keys) and per type (members). The output is committed as [api-catalog.txt](api-catalog.txt), so a diff shows what Zenkit changed:

```bash
python3 scripts/zenkit_api_catalog.py > docs/zenkit/api-catalog.txt && git diff docs/zenkit/api-catalog.txt
```

When it changes, update the tables below and check the routes marked **used**. The script exits with an error if the docs format itself changed. A route's docs page is `https://base.zenkit.com/docs/api/<group id>/<docs id>`, the types are at `https://base.zenkit.com/docs/api/type/<type>`. The [Zenkit roadmap](https://public.zenkit.com/c/QIO2f7nkc/zenkit-roadmap?v=_ttSxhv0BVa) announces changes before they land.

The docs only cover part of what the web app calls: several endpoints the integration relies on are undocumented, see [Undocumented endpoints](#undocumented-endpoints).

## General rules

From the overview pages of the docs:

- **Authentication**: an API key in the `Zenkit-API-Key` header (personal scripts and apps, used by the integration), or OAuth 2.0 with an app registered in the developer portal (see [Authentication](#authentication) and [hosts and app registration](hosts.md#hosts-and-app-registration)).
- **Ids**: `ID` is a positive integer, `ShortID` a 7–14 character case-sensitive string, `UUID` a v4 UUID. A parameter typed `AllId` takes any of the three; routes typed `ID` or `ShortID` are documented for that form only.
- **Rate limits**: 200 requests per minute per user (also for apps acting for a user) and 500 per minute per IP address; some routes have stricter limits. Responses may carry `x-ratelimit-limit`, `x-ratelimit-remaining` and `x-ratelimit-reset` (Unix time). Over the limit Zenkit answers with error `D2`; the docs show status `400`, the integration has seen `429` (see [Reading entries](zenkit-todo.md#reading-entries)). The headers weren't seen on the routes tried so far ([Watermark sync](api-overview.md#watermark-sync)).
- **Errors** are `{"error": {name, code, statusCode, message, description}}` (`StrucdError`). Codes relevant here: `A6` invalid API key, `A5`/`A7` no access, `C2` not found, `C10` collection deleted, `C11` maintenance, `C12` collection being migrated, `C17` static field can't be updated, `D1` plan limit, `D2` rate limit, `S7` timeout, `REM1` reminder in the past. The full list is in [api-catalog.txt](api-catalog.txt) (`type ErrorCode`).

## Routes

**Used** names the integration code that calls the route; *candidate* marks routes worth a feature, explained in [Feature candidates](#feature-candidates).

### Authentication

| Route | Title | Integration |
| --- | --- | --- |
| `POST /oauth/clients` | Register OAuth client (`clientName`, `clientUrl`, `redirectUri`) | — |
| `GET /oauth/authorize` | User authorization (Authorization Code Grant) | — |
| `POST /oauth/token` | Exchange a code or refresh token for an access token | — |

The integration uses an API key; OAuth (#1) would need an app registered per host.

### Access

| Route | Title | Integration |
| --- | --- | --- |
| `GET /users/me/accesses` | The user's accesses (`Access`: `roleId`, `accessType`, workspace/list/organization) | — |
| `GET /users/me/matching-accesses/{userAllId}` | Lists and workspaces both users can access | — |

See [Access and notifications](zenkit-account.md#access-and-notifications) for what `accesses` returns.

### Activity

| Route | Title | Integration |
| --- | --- | --- |
| `GET /users/me/activites{?limit,skip,filter}` | The user's activities (path spelled `activites`) | — |
| `GET /workspaces/{workspaceAllId}/activities{?limit,skip,filter}` | Workspace activities | — |
| `POST /users/me/workspaces/{workspaceAllId}/activities` | Comment on a workspace | — |
| `PUT /workspaces/{workspaceAllId}/activities/{activityAllId}` | Update a workspace activity | — |
| `DELETE /workspaces/{workspaceAllId}/activities/{activityAllId}` | Remove a workspace activity | — |
| `GET /lists/{listAllId}/activities{?limit,skip,filter}` | List activities | — |
| `POST /lists/{listAllId}/activities/sync` | List activities from a watermark (`watermark`, `limit`, `excludeDeprecatedBefore`) | *candidate* |
| `POST /users/me/lists/{listAllId}/activities` | Comment on a list | — |
| `PUT /lists/{listAllId}/activities/{activityAllId}` | Update a list or entry activity | — |
| `DELETE /lists/{listAllId}/activities/{activityAllId}` | Remove a list or entry activity | — |
| `GET /lists/{listAllId}/entries/{listEntryAllId}/activities{?limit,skip,filter}` | Entry activities | — |
| `POST /users/me/lists/{listAllId}/entries/{listEntryAllId}/activities` | Comment on an entry (`{"message"}`) | *candidate* |

`ActivityFilter` is documented as `0` all, `1` system messages (unused), `2` comments, `3` deleted; the API accepts `0`–`6`. Types, observed payloads and the sync: [Activities](api-overview.md#activities), [Watermark sync](api-overview.md#watermark-sync).

### Background

| Route | Title | Integration |
| --- | --- | --- |
| `GET /backgrounds` | System backgrounds | — |
| `GET /backgrounds/default` | Default background | — |
| `GET /backgrounds/{backgroundId}` | A background (also documented with `userId` for a user's backgrounds) | — |
| `PUT /backgrounds/{backgroundId}` | Update a background; with `workspaceId`, `userId` or `listId` it sets that one's background | — |
| `DELETE /backgrounds/{backgroundId}` | Remove a background | — |

See [Background](lists.md#background).

### Calendar Synchronization

| Route | Title | Integration |
| --- | --- | --- |
| `GET /users/me/oauth/calendars/{provider}{?scope}` | Connect an OAuth calendar provider | — |
| `GET /users/me/oauth/calendars/{provider}/callback{?scope,state,code}` | OAuth callback | — |
| `GET /connections/{provider}/calendars{?refreshToken}` | The provider's calendars | — |
| `POST /workspaces/{workspaceAllId}/connections/calendar` | Create a synchronized calendar list in a workspace | — |
| `POST /lists/{listAllId}/connections/calendar` | Connect a list to a calendar (`titleElementId`, `dateElementId`, `descriptionElementId`, …); also documented as the sync callback | — |
| `DELETE /lists/{listAllId}/connections/calendar` | Remove the connection | — |

Zenkit's own sync with external calendars, no source for HA, see [Calendar synchronization](api-overview.md#calendar-synchronization).

### Elementcategories

| Route | Title | Integration |
| --- | --- | --- |
| `GET /elementcategories` | All field types; needs no API key | — |

See [Element categories](api-overview.md#element-categories). The integration hardcodes the ids it needs (`elements.py`).

### Elements

| Route | Title | Integration |
| --- | --- | --- |
| `POST /lists/{listId}/elements` | Add a field to a list | — |
| `GET /lists/{listAllId}/elements` | A list's fields | **used**: `get_list_elements` |
| `PUT /lists/{listAllId}/elements/{elementAllId}/kanbanSort` | Reorder Kanban columns | — |
| `PUT /lists/{listId}/elements/{elementId}` | Update a field (name, `elementData` with the options) | — |

See [Element roles](zenkit-todo.md#element-roles). Creating options via the element routes isn't possible ([Writing entries](zenkit-todo.md#writing-entries)).

### Entries

| Route | Title | Integration |
| --- | --- | --- |
| `GET /lists/{listAllId}/entries/{listEntryAllId}` | One entry | **used**: `get_list_entry` |
| `POST /lists/{listId}/entries` | Create an entry (`uuid`, `sortOrder`, `checklists`, field values) | **used**: `create_entry` |
| `POST /lists/{listId}/entries/delete/filter` | Deprecate entries (`listEntryIds`, `filter`, `shouldDeleteAll`) | **used**: `deprecate_entries` |
| `DELETE /lists/{listAllId}/deprecated-entries/{entryAllId}` | Delete a deprecated entry | — |
| `PUT /lists/{listAllId}/entries/{entryAllId}/checklists` | Replace an entry's checklists | *candidate* |
| `GET /entries/search{?query,limit,preferredListIds,excludeListEntryUUIDs,searchInArchive,includeRelated…}` | Search entries in all lists | *candidate* |
| `POST /lists/{listShortId}/entries/filter/list` | Filtered/grouped entries for the list view (`filter`, `groupByElementId`, `limit`, `skip`, `exclude`, `allowDeprecated`, `taskStyle`) | **used**: `get_list_entries`, `get_completed_entries` |
| `POST /lists/{listShortId}/entries/filter` | Entries by filter and sort (`filter`, `limit`, `skip`, `allowDeprecated`, `orderBy`) | — |
| `PUT /lists/{listAllId}/entries/{listEntryId}/reorder` | Move an entry (`beforeAnchorId`) | **used**: `reorder_entry` |
| `POST /lists/{listAllId}/entries/{listEntryAllId}/restore` | Restore a deprecated entry | — |
| `PUT /lists/{listId}/entries/{listEntryId}` | Update an entry (field values, `updateAction`: `replace`, `append`, `remove`) | **used**: `update_entry` |
| `PUT /lists/{listId}/entries/{listEntryId}/elements/{elementId}` | Update one field | — |
| `POST /lists/{listShortId}/entries/sync` | Entries changed after a watermark | **used**: `sync_entries`, on polls and after writes (#109) |

Notes:

- `DELETE /lists/{id}/deprecated-entries/{entryId}` is documented as deleting a deprecated entry, while [Watermark sync](api-overview.md#watermark-sync) found no way to delete one permanently; not tried yet.
- Restore was observed as `PUT /lists/{id}/entries/{entryId}/restore`; the docs say `POST`.
- `updateAction` (`append`, `remove`) would add or remove single labels or assignees without sending the whole list; the integration replaces.

Reading, filters and order: [Zenkit Todo](zenkit-todo.md).

### Files

| Route | Title | Integration |
| --- | --- | --- |
| `POST /lists/{listAllId}/elements/{elementAllId}/files` | Upload a file to a Files field | *candidate* |

Reading files is undocumented (`GET /files/{id}`, see [Undocumented endpoints](#undocumented-endpoints)). The `File` type has `fileName`, `size`, `mimetype`, `isImage` and `fileUrl`.

### Lists

| Route | Title | Integration |
| --- | --- | --- |
| `GET /lists/{listShortId}` | One list | — |
| `GET /lists/{listAllId}/updated-at` | The newest `updated_at` per resource of a list | *candidate* (#109) |
| `GET /lists/{listAllId}/users` | Users with access to the list | **used**: `get_list_users` |
| `GET /users/me/lists-without-workspace-access` | Lists shared with the user without their workspace | *candidate* |
| `POST /users/{userAllId}/recently-used/lists/{listAllId}` | Mark a list as recently used | — |
| `PUT /lists/{listAllId}` | Edit list properties | — |
| `DELETE /lists/{listAllId}` | Deprecate a list | — |

The `List` type also documents `frozen_at` and `scheduled_for_deletion_at`. See [Lists](lists.md).

### Notifications

| Route | Title | Integration |
| --- | --- | --- |
| `GET /users/me/new-notifications-in-minimal-format` | All new notifications, ids only (`MinNotification`), at most 1000 | — |
| `GET /users/me/notifications` | Notifications (`limit`, `skip`, `notificationType`, `updatedOrCreatedSince`, `direction`) | **used**: `get_unread_notifications_count` |
| `PUT /users/me/notifications` | Update notifications (`update`: `isRead`, `isNew`; `where`: `notificationId`, `listId`, `listEntryId`, `workspaceId`, `reminderId`) | *candidate* |

`NotificationType`: `personAdded`, `listShare`, `workspaceShare`, `subscription`, `reminder`, `mention`. See [Access and notifications](zenkit-account.md#access-and-notifications).

### Users

| Route | Title | Integration |
| --- | --- | --- |
| `GET /users/me` | The current user | — (the integration calls `/auth/currentuser`, same payload) |
| `POST /users/me/devices` | Register a push device (`deviceToken`, `operatingSystem`: `Android`, `iOS`) | — |
| `DELETE /users/me/devices/{operatingSystem}/{deviceToken}` | Remove a push device | — |

See [Current user](zenkit-account.md#current-user).

### Workspaces

| Route | Title | Integration |
| --- | --- | --- |
| `GET /workspaces/{workspaceAllId}` | One workspace | — |
| `GET /workspaces/{workspaceId}/users` | Users with access to the workspace | — |
| `GET /users/me/workspacesWithLists` | All workspaces with their lists | **used**: `get_lists` |
| `POST /workspaces` | Create a workspace | — |
| `PUT /workspaces/{workspaceAllId}` | Rename or describe a workspace | — |
| `DELETE /workspaces/{workspaceAllId}` | Deprecate a workspace | — |

See [Workspaces and folders](workspaces.md).

### Webhooks

| Route | Title | Integration |
| --- | --- | --- |
| `POST /webhooks` | Create a webhook (`triggerType`, `url`, `workspaceId`, `listId`, `listEntryId`, `locale`) | *candidate* |
| `DELETE /webhooks/{webhookId}` | Delete a webhook | *candidate* |

`WebhookTriggerType`: `0` entry, `1` activity, `2` notification, `3` system message, `4` comment. No route lists existing webhooks. See [Webhooks](api-overview.md#webhooks).

## Undocumented endpoints

Called by the integration or observed in these docs, but missing from the API docs:

| Route | Use | Integration |
| --- | --- | --- |
| `GET /auth/currentuser` | Same payload as `GET /users/me` | **used**: `login` |
| `GET /users/me/organizations` | The user's organizations with plan and quota | **used**: `get_organization` |
| `GET /organizations/{id}/users` | Organization members | **used**: `get_organization_members_count` |
| `GET /files/{fileId}/convert?w=&h=` | Scaled image of a file (profile and list images) | **used**: `user_image_url` |
| `GET /files/{fileId}`, `/lists/{listId}/files/{fileId}` | A file | — |
| `GET /workspaces/{id}/lists` | A workspace's lists | — |
| `DELETE /lists/{id}/entries/{entryId}` | Deprecate one entry | — |
| `PUT /lists/{id}/entries/{entryId}/restore` | Restore an entry (documented as `POST`) | — |

Details: [Zenkit Account](zenkit-account.md), [Lists](lists.md), [Workspaces and folders](workspaces.md), [Watermark sync](api-overview.md#watermark-sync).

## Feature candidates

Routes that could back a Home Assistant feature, from the tables above. Open features are tracked as GitHub issues; add one before starting.

| Feature | Routes | Notes |
| --- | --- | --- |
| Poll only changed lists (#109) | `GET /lists/{id}/updated-at`, `POST /lists/{id}/entries/sync` | Done with `entries/sync`: one request per list and poll, see [Syncing changes](../technical/data-flow.md#syncing-changes). `updated-at` (not tried) might tell whether anything changed, but would not save that request. The list's own `updated_at` doesn't change with its entries ([Watermark sync](api-overview.md#watermark-sync)). |
| Push updates instead of polling | `POST /webhooks`, `DELETE /webhooks/{id}` | Needs a public HA URL (HA's webhook component with cloud or external URL), and the webhook id must be kept to remove it, since webhooks can't be listed. |
| Completed-at and history | `POST /lists/{id}/activities/sync` | When each item was completed, per list in one request ([Activities](api-overview.md#activities)). |
| Comment on an item (action) | `POST /users/me/lists/{id}/entries/{entryId}/activities` | e.g. log from an automation; `comment_count` is already on each entry. |
| Edit checklists after creation | `PUT /lists/{id}/entries/{entryId}/checklists` | `zenkit.create_entry` sets them on create only; the PUT replaces all checklists. |
| Add or remove one label or assignee | `PUT /lists/{id}/entries/{entryId}` with `updateAction` | Avoids overwriting concurrent changes (#70). |
| Search action | `GET /entries/search` | A response action that finds items across all lists, for Assist or scripts. |
| Restore a removed item | `POST /lists/{id}/entries/{entryId}/restore` | An action to undo a removal from HA. |
| Mark notifications read | `PUT /users/me/notifications` | Pairs with the unread notifications sensor; `notificationType` could split it into mentions and reminders. |
| Shared lists outside a workspace | `GET /users/me/lists-without-workspace-access` | Check whether `workspacesWithLists` already returns them. |
| Attach a file (e.g. a camera snapshot) | `POST /lists/{id}/elements/{elementId}/files` | Request body undocumented. |
