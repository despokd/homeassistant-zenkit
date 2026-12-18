"""Constants for the Zenkit integration."""

DOMAIN = "zenkit"
# The bare zenkit.com host stopped serving the API, see docs/zenkit/hosts.md
ZENKIT_URL = "https://app.zenkit.com"
# Hosts of Zenkit's cloud that serve the API, the setup also takes any other URL
ZENKIT_URLS = [
    ZENKIT_URL,
    "https://base.zenkit.com",
    "https://todo.zenkit.com",
    "https://projects.zenkit.com",
    "https://hypernotes.zenkit.com",
    "https://forms.zenkit.com",
    "https://chat.zenkit.com",
]
UPDATE_INTERVAL = 60
# Seconds between fetches of the account data, it rarely changes
USER_UPDATE_INTERVAL = 3600
ENTRIES_LIMIT = 100
# Entries per entries/sync request, 500 worked, see docs/zenkit/api-overview.md
SYNC_LIMIT = 500
# Seconds a list's sync starts before the newest entry of its last fetch, so a
# change that commits late isn't missed, see docs/technical/data-flow.md
SYNC_OVERLAP = 10
# Seconds between full fetches of a list (fields, entries and completed entries)
# while polls only sync its changes, see docs/technical/data-flow.md
FULL_FETCH_INTERVAL = 3600
# Seconds between fetches of the recently completed entries of lists fetched
# whole on every poll (synced lists get them from the sync), also after a write
COMPLETED_UPDATE_INTERVAL = 300
# Seconds to wait before retrying a failed page of entries
RETRY_DELAYS = (1, 3)
# Seconds a request may take in total, so a stalled server fails it
REQUEST_TIMEOUT = 30
DUE_DATE_FORMAT = "%Y-%m-%d"
# Due date with time, stored in UTC
DUE_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S.000Z"
# Color of Zenkit's default "done" status, used when a list has no element roles
COMPLETED_COLOR = "#3ba744"
# Option: uuid of the list that gets Assist's shopping list sentences
CONF_SHOPPING_LIST = "shopping_list"
# Option: which of these list types (resourceType) are synced, all if unset.
# Other types, also unknown ones, are always synced
CONF_LIST_TYPES = "list_types"
OPTIONAL_LIST_TYPES = ["project", "database"]
# Option: days completed entries are shown for, 0 shows none.
# At most ENTRIES_LIMIT per list, see docs/user/configuration.md
CONF_COMPLETED_DAYS = "completed_days"
DEFAULT_COMPLETED_DAYS = 7
