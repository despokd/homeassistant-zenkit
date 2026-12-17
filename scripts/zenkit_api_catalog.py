"""Print a snapshot of the routes and data types in Zenkit's API docs.

The docs at https://base.zenkit.com/docs/api render client-side from data in a
JavaScript chunk of the Zenkit web app (`zenkit-api-documentation-*.js`). This
script downloads that chunk and prints one line per route and per data type, so
a diff against docs/zenkit/api-catalog.txt shows what Zenkit changed:

    python3 scripts/zenkit_api_catalog.py > docs/zenkit/api-catalog.txt
    git diff docs/zenkit/api-catalog.txt

Standard library only. See docs/zenkit/api-reference.md.
"""

from __future__ import annotations

import re
import sys
import urllib.request

BASE = "https://base.zenkit.com"
DOCS_PAGE = f"{BASE}/docs/api/overview/structure"
HEADERS = {"User-Agent": "zenkit-api-catalog"}


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def find_docs_chunk() -> str:
    """Return the source of the API documentation chunk."""
    shell = fetch(DOCS_PAGE)
    entry = re.search(r'src="(/assets/index-[^"]+\.js)"', shell)
    if not entry:
        sys.exit("No app bundle found in the docs page")
    bundle = fetch(BASE + entry.group(1))
    chunk = re.search(r"zenkit-api-documentation-[A-Za-z0-9_-]+\.js", bundle)
    if not chunk:
        sys.exit("No API documentation chunk found in the app bundle")
    return fetch(f"{BASE}/assets/{chunk.group(0)}")


def strip_templates(source: str) -> str:
    """Blank out template literals (descriptions, examples) so braces and
    quotes in their text don't confuse the regexes below."""
    return re.sub(r"`(?:\\.|[^`\\])*`", "``", source)


def routes(data: str) -> list[str]:
    lines = []
    groups = re.split(r'\],description:[^,]*,title:"([^"]*)",id:"[^"]*"\}', data)
    # re.split alternates: routes of a group, then that group's title
    for body, group in zip(groups[0::2], groups[1::2]):
        for route in body.split('{href:"')[1:]:
            href = route.split('"', 1)[0]
            method = re.search(r'request:\{method:"(\w+)"', route)
            title = re.findall(r'title:"([^"]*)"', route)
            route_id = re.findall(r'id:"((?:get|post|put|patch|delete)-[^"]*)"', route)
            params = re.findall(
                r'\{name:"([^"]*)",value:[^,]*,description:(?:"(?:\\.|[^"\\])*"|``|void 0),type:"([^"]*)",required:(!0|!1)',
                route,
            )
            request = route.split("request:", 1)[1] if "request:" in route else ""
            body_keys = sorted(set(re.findall(r'key:"([^"]*)"', request)))
            param_text = ",".join(
                f"{n}{'' if r == '!0' else '?'}:{t}" for n, t, r in params
            )
            lines.append(
                f"{method.group(1) if method else '?'} {href} | {group} | "
                f"{title[-1] if title else ''} | {route_id[-1] if route_id else ''} | "
                f"params {param_text or '-'} | body {','.join(body_keys) or '-'}"
            )
    return lines


def types(data: str) -> list[str]:
    section = data.split("types:[", 1)[1].split("typeLookup:", 1)[0]
    lines = []
    for match in re.finditer(r'\{type:"(\w+)",title:"([^"]*)",id:"[^"]*"', section):
        kind, title = match.groups()
        rest = section[match.end() :]
        nxt = re.search(r'\{type:"\w+",title:"[^"]*",id:"[^"]*"', rest)
        body = rest[: nxt.start()] if nxt else rest
        if kind == "object":
            members = re.findall(r'\{key:"([^"]*)"', body)
        elif kind == "enum":
            members = re.findall(r'value:("[^"]*"|-?\d+)', body)
        else:
            members = []
        lines.append(f"type {title} <{kind}> {','.join(members) or '-'}")
    return lines


def main() -> None:
    data = strip_templates(find_docs_chunk())
    if "apiDocumentationData" not in data:
        sys.exit("apiDocumentationData not found, the docs format changed")
    data = data.split("apiDocumentationData", 1)[1]
    route_lines = routes(data.split("types:[", 1)[0])
    type_lines = types(data)
    print(f"# Zenkit API docs: {len(route_lines)} routes, {len(type_lines)} types")
    print("\n".join(route_lines))
    print("\n".join(type_lines))


if __name__ == "__main__":
    main()
