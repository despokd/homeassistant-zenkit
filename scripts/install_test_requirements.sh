#!/usr/bin/env bash
# Install test requirements, constrained to the package versions the resolved
# Home Assistant release ships (its homeassistant/package_constraints.txt).
# Without them pip takes the newest version of each indirect dependency, which
# can break Home Assistant's own test fixtures.
#
# Usage: scripts/install_test_requirements.sh <python> <requirements file>
# e.g.   scripts/install_test_requirements.sh .venv/bin/python requirements_test.txt
set -euo pipefail

python=${1:?python interpreter of the venv}
requirements=${2:?requirements file}

# Resolve without installing, to learn which Home Assistant release the
# requirements pull in
version=$("$python" -m pip install --dry-run --ignore-installed --quiet --report - -r "$requirements" |
    "$python" -c '
import json, sys
print(next(p["metadata"]["version"] for p in json.load(sys.stdin)["install"]
           if p["metadata"]["name"] == "homeassistant"))')

constraints="https://raw.githubusercontent.com/home-assistant/core/$version/homeassistant/package_constraints.txt"
echo "Installing $requirements with the constraints of Home Assistant $version"
"$python" -m pip install -r "$requirements" -c "$constraints"
