---
name: todo-gaps
description: Update the gap list issue that compares this integration with Home Assistant to-do features and developer changes, from new home-assistant/core pull requests and Home Assistant contributors blog posts.
disable-model-invocation: true
---

# Update the to-do gap list

The **gap list** is the GitHub issue "Gaps against Home Assistant to-do features" in `despokd/homeassistant-zenkit` (#73 when written). Its "Findings" table maps home-assistant/core pull requests about to-do features to what this integration does today, its "Contributors blog" table does the same for posts on the [Home Assistant contributors blog](https://contributors.home-assistant.io/blog/), and its sub-issues track the gaps worth implementing. The intro line ends with `Searched <first run>, updated <date>, blog read up to <date>`: `updated` is the last pull request search, `blog read up to` the date of the newest blog post read.

## Steps

### 1. Read the gap list

Find the issue by title, read its body, the dates in the intro line and its sub-issues. Done when you hold the rows of both tables, both dates and the sub-issue numbers.

### 2. Find the labels

The to-do labels are `integration: todo` plus the label of every integration with a to-do platform. Start from the list in the intro line, then look for new ones: count the `integration: *` labels on to-do pull requests updated since the date, and keep the labels of integrations that have a to-do platform.

```bash
for q in 'todo in:title' 'to-do in:title' 'TodoListEntityFeature'; do
  gh api -X GET search/issues -f q="repo:home-assistant/core is:pr updated:>=DATE $q" \
    -f per_page=100 --paginate --jq '.items[] | .labels[].name'; sleep 4
done | grep '^integration:' | sort | uniq -c | sort -rn
```

Done when every label is either in the list or ruled out.

### 3. Search the pull requests

For each label, search pull requests updated since the date, open and closed. Search results carry each pull request's title, state, `merged_at` and body.

```bash
gh api -X GET search/issues -f q='repo:home-assistant/core is:pr label:"integration: todo" updated:>=DATE' \
  -f per_page=100 --paginate --jq '.items[] | "\(.number)\t\(.state)\t\(.pull_request.merged_at // "-")\t\(.title)"'
```

For an integration label, add `todo` to the query. Done when every label was searched.

### 4. Judge each pull request

Relevant are pull requests that add or change what a to-do entity can hold or do (item fields, `TodoListEntityFeature`, actions, intents, LLM tools) and integration-level patterns this integration could copy. Version bumps, refactors and test-only changes are noise.

For each relevant one, check this integration against it: `custom_components/zenkit/todo.py` (`_attr_supported_features`, `TodoItem` fields), `services.yaml`, `docs/technical/todoitem-mapping.md` and `docs/zenkit/`. Done when every relevant pull request is a new row, an update to a row (state changed, e.g. merged or closed), or listed under "Already in line with other integrations".

### 5. Read the contributors blog

Read the posts newer than the `blog read up to` date. The feed lists them with date, title and summary:

```bash
curl -s https://contributors.home-assistant.io/blog/rss.xml \
  | python3 -c 'import sys, xml.etree.ElementTree as E; [print(i.findtext("pubDate"), i.findtext("link"), i.findtext("title"), sep="\t") for i in E.parse(sys.stdin).iter("item")]'
```

Relevant are posts about to-do, calendar, Assist or LLM tools, and changes a custom integration must or can adopt: deprecations and removals in APIs this integration uses (config entries and flows, `DeviceInfo` and the device registry, `DataUpdateCoordinator`, entity services, translations, repairs) and Marketplace or HACS requirements (manifest keys, brand images, README). Posts about other platforms (climate, MQTT, serial, frontend components) are noise. Read each relevant post in full; the feed holds only a summary.

For each relevant post, check this integration against it with `grep` in `custom_components/zenkit/`, `README.md` and `hacs.json`. Note the removal version, and whether the fix waits for the minimum HA version in `hacs.json`. Done when every relevant post is a row in "Contributors blog", an update to a row, or listed under its "Already in line".

### 6. Update the gap list

Rewrite the issue body: both tables, both "Already in line" lists and the intro line dates (`updated <today>`, `blog read up to <newest post read>`).

- Write core references as `home-assistant/core#123`; a bare `#123` links to this repository.
- The "Issue" column holds this repository's issue number, or `—`.

### 7. Propose issues

For each new gap that works with what HA offers today, each blog change with a removal version or a fix this integration can make now, or a bug in this integration, propose an issue to the user. On their yes: create it with the label `bug` for a bug in this integration or `enhancement` for a feature, link core pull requests as in step 6, add it as a sub-issue of the gap list (by the issue's `id`, not its number) and put its number in the table.

### 8. Report

List the new and changed rows of both tables, the issues created and the ones proposed but not created.
