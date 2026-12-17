# API hosts

Which hosts serve the Zenkit API (`/api/v1`), checked on 2026-12-17. The integration uses `https://app.zenkit.com/api/v1` by default (`ZENKIT_URL` in `const.py`). The setup offers the seven cloud hosts below (`ZENKIT_URLS`) and takes any other URL, e.g. for an on-premises Zenkit; Reconfigure changes it later.

## `zenkit.com/api` is deprecated

Until 2026-12-17 the integration called `https://zenkit.com/api/v1`. Since that day every request there, with or without an API key, answers `HTTP 503` with `{"error":"service unavailable"}`, while the same requests on the app subdomains below keep working. All hosts resolve to the same three AWS addresses, so the backend is the same and the 503 is bound to the bare host name. Treat `zenkit.com/api` as deprecated since 2026-12-17. Zenkit announced nothing about it: no news, no status page (`status.zenkit.com` doesn't exist), and third-party status trackers showed Zenkit as working.

`zenkit.com/login` redirects to `app.zenkit.com/login/`, which is why the integration uses `app`. `www.zenkit.com` redirects to `zenkit.com` and so also fails.

## Subdomains

Candidates come from the certificate transparency logs (crt.sh, the certificate covers `*.zenkit.com`), common names and Zenkit's products (Zenforms, Zenchat, Zenkit Suite). Tested with `GET /api/v1/users/me` and `GET /api/v1/auth/currentuser` without a key.

| Host | API | Notes |
| --- | --- | --- |
| `app.zenkit.com` | yes | Target of the login redirect, used by the integration |
| `base.zenkit.com` | yes | Zenkit Base, hosts the [API docs](https://base.zenkit.com/docs/api/overview/structure) |
| `todo.zenkit.com` | yes | Zenkit To Do, also hosts the API docs |
| `projects.zenkit.com` | yes | Zenkit Projects |
| `hypernotes.zenkit.com` | yes | Hypernotes |
| `forms.zenkit.com` | yes | Zenforms |
| `chat.zenkit.com` | yes | Zenchat |
| `public.zenkit.com` | partly | Shared public views, e.g. the [roadmap](README.md#resources). A key logs in, but `workspacesWithLists` returns no workspaces and every list answers 403 (`A5`, access denied), so it's not offered |
| `zenkit.com` | no | 503, see above |
| `www.zenkit.com` | no | Redirects to `zenkit.com` |
| `help`, `blog`, `bpmn`, `logs` | no | Help center, blog, an S3 bucket (`AccessDenied`), no answer |
| `zenforms`, `zenchat`, `suite` | no | No DNS entry; the products use `forms` and `chat` |

The product domains `zenforms.com` and `zenchat.com` run on other servers: `zenforms.com/api/v1` answers 404, `zenchat.com` didn't answer. They weren't tested with a key.

"Yes" means `users/me` answers `401` (`UNAUTHENTICATED`) without a key, and `auth/currentuser` answers `200` with `null`.

## Polling lists

On 2026-12-17 each host was polled like the coordinator does, with the integration's client and the key of one account (11 lists): `GET /users/me/workspacesWithLists`, then per list `GET /lists/{shortId}/elements`, the open entries (`POST /lists/{shortId}/entries/filter/list`, all pages) and the entries completed in the last 30 days.

| Host | Lists | Polled | Open entries | Completed (30 days) |
| --- | --- | --- | --- | --- |
| `app`, `base`, `todo`, `projects`, `hypernotes`, `forms`, `chat` | 11 | 11/11 | 312 | 107 |
| `public` | 0 | 0/11 | | |

All seven API hosts return the same lists and entries. On `public` the fields of every list answer `HTTP 403` with `code: A5` ("access denied, sign in with the matching account"), so the integration can't poll there.

## Organization data per host

Not everything is the same on every host. `GET /users/me/organizations` returns the same organization (id, name, `planId`), but its quota and billing fields depend on the host, compared with `app` on 2026-12-17:

| Host | Differs from `app` |
| --- | --- |
| `base`, `projects` | nothing |
| `todo` | `exceededDays`, `volumeDetails` |
| `hypernotes`, `forms`, `chat` | `quotasExceeded`, `isOverdue`, `escalationLevel`, `subscription_valid_until`, `exceededDays`, `volumeDetails`; `quotasExceeded`, `isOverdue` and `escalationLevel` are `null` |

So on `hypernotes`, `forms` and `chat` the sensor "Organization quotas exceeded" is unavailable; the account was registered for neither of those apps. Zenkit seems to compute quotas per app, for the app the host belongs to. `app` gives the same values as `base`.

The integration was switched through all seven hosts with Reconfigure: each time the entry loaded, all 11 to-do lists had the same 312 open items, and the log had no Zenkit errors.

## Hosts and app registration

A Zenkit account is registered for one or more apps, listed in `appInstances` of the [current user](zenkit-account.md#current-user) (`appType` e.g. `todos`, `base`).

On 2026-12-17 the key of an account registered only for `base` and `todos` worked on all seven API hosts, including `projects`, `hypernotes`, `forms` and `chat`: `GET /users/me` and `GET /users/me/workspacesWithLists` returned the same user and the same 2 workspaces with 11 lists on each host. Requests to the `projects` and `hypernotes` hosts didn't add those apps to `appInstances`. So today the host doesn't depend on the account's apps.

That may change. If Zenkit starts to bind API access to the app subdomains, as it did when it cut off the bare `zenkit.com`, the integration may need the host that matches one of the user's `appInstances`. `app.zenkit.com` belongs to no single app.
