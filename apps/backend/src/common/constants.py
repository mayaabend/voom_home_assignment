DEFAULT_NEWS_QUERY = 'drone OR drones OR UAV OR "unmanned aircraft"'
DEFAULT_NEWS_LANGUAGE = "en"

# News API lists every release of drone-related Python packages as an article.
EXCLUDED_NEWS_DOMAINS = ("pypi.org",)

DEFAULT_FETCH_INTERVAL_MINUTES = 60

# The free News API plan allows 100 requests a day; every 15 minutes uses 96.
MIN_FETCH_INTERVAL_MINUTES = 15

# Wikipedia refuses requests that do not include a way to contact the app's owner.
DEFAULT_WIKIPEDIA_USER_AGENT = "drone-news/1.0 (https://github.com/mayaabend/voom_home_assignment)"

# Chosen by measurement. Run `make evaluate` before changing it or the instructions.
CLASSIFIER_MODEL = "claude-haiku-5-5"

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
# Keeps the row offset well inside SQLite's integer range.
MAX_PAGE = 1_000_000
MAX_QUERY_LENGTH = 200
