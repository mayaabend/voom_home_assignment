# Drone News Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an app that collects drone news, stores it, and lets people browse and search it through an API and a web page.

**Architecture:** One FastAPI process fetches from News API every hour, stores articles in SQLite, and serves the JSON API and the built React page. Dependencies point one way: routes → services → repositories and clients.

**Tech Stack:** Python 3.12, uv, FastAPI, Pydantic, httpx, aiosqlite (SQLite FTS5), structlog, pytest, ruff, pyright; React, TypeScript, Vite, React Router, openapi-typescript, openapi-fetch, Vitest, Testing Library, MSW.

**Spec:** [docs/design.md](design.md)

## Progress

| Task | Title | Status |
|---|---|---|
| 1 | Backend foundation | Done |
| 2 | Store and search articles | Done |
| 3 | Topic rules | Done |
| 4 | News API client | Done |
| 5 | Collect news on a schedule | Done |
| 6 | Articles and status API | Done |
| 7 | Author information | Done |
| 8 | Sample mode | Not started |
| 9 | News page | Not started |
| 10 | Author details on the page | Not started |
| 11 | Ship it as one app | Not started |

Status is `Not started`, `In progress`, `Done` or `Blocked`. Update it, and tick the task's steps, in the same commit as the work. A new session resumes from this table.

## Global Constraints

- Fetch the newest 100 articles per request, every 60 minutes by default. The free plan allows 100 requests a day, so the minimum interval is 15 minutes.
- Default query: `drone OR drones OR UAV OR "unmanned aircraft"`, searched in title and description, language `en`.
- Topics, in matching order: `military`, `regulation`, `safety`, `industry`, `other`.
- Page size: 20 by default, 100 at most. `q` is at most 200 characters.
- All times are UTC. Store them as `YYYY-MM-DDTHH:MM:SSZ`, so text order is time order.
- Only `repositories/` and `common/database.py` use SQL. Only `clients/` makes HTTP requests. Only `common/settings.py` reads the environment.
- Every parameter and return value is annotated. Structured values are Pydantic models.
- Log messages are fixed `namespace.action` names with values as fields. Never log the API key, search text or raw error text from other services.
- Tests never call News API or Wikipedia.
- Let `uv add` and `npm install` choose current versions, and commit both lockfiles.
- Run `make lint test` before every commit.

## Review Focus

1. `NEWS_API_KEY=` left blank after copying `.env.example`: startup stops with a clear message, not a later 401. (Task 1)
2. News API answers 200 with an error body or HTML: the fetch is recorded as failed and stored news is still served. (Tasks 4, 5)
3. The app restarts 59 minutes after a fetch: the next fetch happens a minute later, not an hour later. (Task 5)
4. Two journalists share the exact name: show no match instead of choosing one. (Task 7)
5. A hand-edited or old link has `page=abc`, an unknown topic, or a page past the end: the page still works and offers a way back. (Task 9)

## Before Each Commit

- [ ] `make lint test` passes, including the tests from earlier tasks.
- [ ] Each new test fails if the behavior it names is broken.
- [ ] Names are descriptive, routes hold no business logic, and dependencies are passed as arguments.
- [ ] Nothing was added beyond the task.
- [ ] Documentation matches the code. Update `docs/design.md` if a decision changed, and add any rule the code cannot show to `CLAUDE.md`.

## Log Events

| Event | Level | Fields | Task |
|---|---|---|---|
| `news_api.request_completed`, `wikipedia.request_completed` | info | `status_code`, `duration_ms` | 4, 7 |
| `news_api.request_failed` | warning | `error_code`, `duration_ms` | 4 |
| `wikipedia.request_failed` | warning | `error_code`, `status_code` if there was a response, `duration_ms` | 7 |
| `news_api.article_skipped`, `ingestion.article_skipped` | warning | `reason` | 4, 5 |
| `ingestion.fetch_completed` | info | `received_count`, `new_article_count`, `duration_ms` | 5 |
| `ingestion.fetch_failed` | error | `error_code`, `error_type`, `duration_ms` | 5 |
| `ingestion.run_not_recorded` | error, with traceback | `error_type` | 5 |
| `http.request_completed` | info | `method`, `path` (no query string), `status_code`, `duration_ms` | 6 |
| `http.request_failed` | error, with traceback | `method`, `path`, `error_type` | 6 |
| `app.started`, `app.stopped` | info | `is_sample_mode` on start | 6 |
| `web.build_missing` | warning | `web_dist_path` | 11 |

Lines written during a request also carry `request_id`; lines written during a fetch carry `fetch_id`, which equals `FetchRun.id`.

## File Map

```
pyproject.toml  uv.lock  Makefile  README.md  CLAUDE.md  .env.example
.github/workflows/ci.yml
apps/backend/
  scripts/export_openapi.py
  src/main.py                     create_app, startup, shutdown
  src/common/                     settings, constants, errors, logger, database, pagination
  src/models/                     article, fetch_run, author
  src/repositories/               article_repository, fetch_run_repository
  src/clients/                    news_api, wikipedia
  src/services/                   topic, ingestion, article, author, status, sample (each *_service.py), topic_terms
  src/routes/                     router, deps, exception_handlers, request_logging, articles, status
  src/sample_articles.json
  tests/                          mirrors src/, plus test_layers.py
apps/web/src/
  app/                            entry point, router, global styles
  modules/articles/               page, list, card, filters, author panel, loader, search params
  shared/api/                     generated schema.d.ts, client.ts
```

Python imports start at `src` (for example `from src.models.article import Article`).

---

### Task 1: Backend foundation

**Files:** Create `pyproject.toml`, `uv.lock`, `Makefile`, `CLAUDE.md`, `.env.example`, `src/common/{settings,constants,errors,logger}.py`, `tests/common/test_settings.py`, `tests/test_layers.py`. Modify `.gitignore`.

**Interfaces (produces):**
- `Settings(BaseSettings)`: `news_api_key: SecretStr | None`, `news_query: str`, `news_language: str`, `fetch_interval_minutes: int`, `database_path: Path`, `web_dist_path: Path`, `wikipedia_user_agent: str`, `log_level: str`, `sample_mode: bool`; `get_settings() -> Settings` (cached)
- `AppError(Exception)`: `code: str`, `message: str`, `is_retryable: bool`, `details: dict[str, str]`; subclasses `ArticleNotFoundError` (`article_not_found`), `NewsApiError` (code passed in), `WikipediaError` (`wikipedia_unavailable`)
- `configure_logging(level: str) -> None`, `get_logger(name: str) -> structlog.stdlib.BoundLogger`

- [x] **Step 1: Set up the project.** `pyproject.toml` at the root with `[tool.uv] package = false`; pytest `pythonpath = ["apps/backend"]`, `testpaths = ["apps/backend/tests"]`, `asyncio_mode = "auto"`; ruff rules `E,F,I,ANN,B`; pyright `standard` mode. Runtime: `fastapi uvicorn httpx aiosqlite pydantic-settings structlog`. Dev: `pytest pytest-asyncio respx ruff pyright`. Add `data/`, `.venv/`, `node_modules/`, `dist/`, `__pycache__/` to `.gitignore`.
- [x] **Step 2: Write failing settings tests.** Build `Settings(_env_file=None)` with `monkeypatch` environment values.

```python
def test_missing_api_key_stops_startup():
    with pytest.raises(ValidationError, match="NEWS_API_KEY is required"): ...
def test_blank_api_key_is_treated_as_missing(): ...          # NEWS_API_KEY=""
def test_sample_mode_needs_no_api_key():
    assert settings.news_api_key is None
def test_interval_below_15_minutes_is_rejected(): ...
def test_validation_error_does_not_show_the_key():           # valid key, interval=1
    assert "secret-key" not in str(error.value)
```

- [x] **Step 3: Run** `uv run pytest` — expected: FAIL, `src.common.settings` not found.
- [x] **Step 4: Implement the four modules.** Use `env_ignore_empty=True` and `hide_input_in_errors=True`. Defaults: `database_path="data/news.db"`, `web_dist_path="apps/web/dist"`, `wikipedia_user_agent="drone-news/1.0"`, `log_level="INFO"`, `sample_mode=False`, and the query, language and interval from Global Constraints. List every variable in `.env.example` with an empty value and a one-line comment.
  Logging uses structlog with `contextvars`, adds a UTC timestamp and level, and renders for people in a terminal and as JSON otherwise. Set the `httpx` logger to `WARNING`, because it logs full URLs. Add `tests/common/test_logger.py`: `test_output_is_json_when_not_a_terminal` and `test_bound_ids_appear_on_every_line`.
- [x] **Step 5: Write `tests/test_layers.py`.** Parse imports with `ast` and assert: services never import `src.routes` or `fastapi`; routes never import `src.repositories` or `src.clients`; in `routes/`, only `deps.py` may import `aiosqlite` or `httpx`, because FastAPI needs those types at runtime; `httpx.AsyncClient(...)` is created only in `main.py`; services use `httpx` only for type annotations; repositories and clients never import services or routes. Include one test that feeds the checker a forbidden import and expects it to be reported.
- [x] **Step 6: Add the Makefile** with `install`, `test` and `lint` (`ruff check`, `ruff format --check`, `pyright`). Start `CLAUDE.md` with the layer rule and the single-worker rule, each with its reason.
- [x] **Step 7: Run** `make lint test` — expected: all pass. **Commit:** `Set up backend project and settings`

---

### Task 2: Store and search articles

**Files:** Create `src/common/{database,pagination}.py`, `src/models/article.py`, `src/repositories/article_repository.py`, `tests/conftest.py`, `tests/repositories/test_article_repository.py`.

**Interfaces (produces):**
- `Topic(str, Enum)`: `MILITARY`, `REGULATION`, `SAFETY`, `INDUSTRY`, `OTHER`
- `Article(BaseModel, frozen)`: `id`, `url`, `title`, `source_name: str`; `description`, `content_snippet`, `author`, `image_url: str | None`; `published_at`, `created_at: datetime`; `topic: Topic`
- `open_database(path: Path) -> aiosqlite.Connection` creates the parent folder and any missing tables
- `PaginatedResponse[T]`: `items: list[T]`, `total: int`, `page: int`, `page_size: int`
- Repository functions:
  - `insert_new_articles(articles: list[Article], db) -> int` returns how many were new
  - `search_articles(query: str | None, topic: Topic | None, limit: int, offset: int, db) -> tuple[list[Article], int]`
  - `get_article(article_id: str, db) -> Article | None`
  - `list_by_author(author: str, excluded_id: str, limit: int, db) -> list[Article]`
  - `list_all_articles(db) -> list[Article]`
  - `update_topics(topics_by_id: dict[str, Topic], db) -> None`
- Test fixtures: `db` (temporary file) and `make_article(**overrides) -> Article`

- [x] **Step 1: Write failing tests** against a real temporary database file.

```python
async def test_articles_survive_reopening_the_database(): ...
async def test_duplicate_url_is_ignored_and_original_kept():
    assert await insert_new_articles([changed_copy], db) == 0
async def test_results_are_newest_first(): ...
async def test_every_word_must_match():            # "faa drone" finds only the article with both
async def test_words_can_match_in_different_fields(): ...
async def test_singular_finds_plural():            # "drone" finds "Drones"
@pytest.mark.parametrize("query", ['"drone', "drone AND (", "title:drone*", "NEAR(", "-drone"])
async def test_search_syntax_is_treated_as_plain_text(query): ...   # must not raise
@pytest.mark.parametrize("query", [None, "", "   ", "!!!", "_"])
async def test_query_without_words_returns_everything(query): ...
async def test_topic_and_query_combine(): ...
async def test_total_counts_all_pages(): ...       # 25 articles, limit 20: 20 items, total 25
async def test_update_topics_changes_filter_results(): ...
```

- [x] **Step 2: Run** `uv run pytest apps/backend/tests/repositories` — expected: FAIL.
- [x] **Step 3: Implement.** Schema decisions:
  - `articles` has `row_number INTEGER PRIMARY KEY` for FTS, plus `id TEXT UNIQUE` and `url TEXT UNIQUE`. Insert with `ON CONFLICT(url) DO NOTHING`.
  - Indexes: `(published_at DESC)` and `(topic, published_at DESC)`. Sort by `published_at DESC, row_number DESC`.
  - `articles_fts` is an FTS5 external-content table over title, description and content snippet, with `tokenize='porter unicode61'`, filled by an `AFTER INSERT` trigger. Indexed text never changes, so no update trigger is needed.
  - Build the search expression by extracting words with `[^\W_]+`, quoting each one and joining with spaces. No words means no text filter.
- [x] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Add article storage and search`

---

### Task 3: Topic rules

**Files:** Create `src/services/topic_service.py`, `tests/services/test_topic_service.py`.

**Interfaces:** Consumes Task 2. Produces `classify_topic(title: str, description: str | None) -> Topic` and `reclassify_articles(db) -> int` (number changed).

- [x] **Step 1: Write failing tests.**

```python
@pytest.mark.parametrize(("title", "expected"), [
    ("FAA delays Part 108 rule", Topic.REGULATION),
    ("Drone crash injures two", Topic.SAFETY),
    ("Startup raises funding for drone delivery", Topic.INDUSTRY),
    ("Troops hit by drone strike", Topic.MILITARY),
    ("Army asks FAA for drone waiver after missile test", Topic.MILITARY),
    ("Drone light show wins award", Topic.OTHER),
    ("Software warranty for drones", Topic.OTHER),     # "war" inside a word
    ("Banana farm photographed from above", Topic.OTHER),  # "ban" inside a word
])
def test_title_is_classified(title, expected): ...
def test_description_is_used(): ...
async def test_reclassify_updates_only_changed_articles(): ...
```

- [x] **Step 2: Run** the file — expected: FAIL.
- [x] **Step 3: Implement** as an ordered mapping of `Topic` to terms, compiled into case-insensitive whole-word patterns. Start with the design's example terms and list plurals and verb forms explicitly.
- [x] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Add topic rules`

---

### Task 4: News API client

**Files:** Create `src/clients/news_api.py`, `tests/clients/test_news_api.py`.

**Interfaces (produces):**
- `NewsApiArticle(BaseModel, extra="ignore")`: `title`, `url`, `description`, `content`, `author`, `image_url`, `source_name: str | None`; `published_at: datetime`
- `fetch_latest_articles(query: str, language: str, api_key: SecretStr, http: httpx.AsyncClient) -> list[NewsApiArticle]`, raising `NewsApiError`

- [x] **Step 1: Write failing tests** using `respx`.

```python
async def test_request_uses_documented_parameters():
    # GET https://newsapi.org/v2/everything; q, language, searchIn="title,description",
    # sortBy="publishedAt", pageSize="100"; key only in the X-Api-Key header, never in the URL
async def test_articles_are_parsed(): ...          # maps urlToImage, publishedAt, source.name
async def test_one_malformed_article_is_skipped(): # bad publishedAt: the others are returned
@pytest.mark.parametrize(("response", "code"), [
    (httpx.Response(401, json=ERROR_BODY), "news_api_unauthorized"),
    (httpx.Response(429, json=ERROR_BODY), "news_api_rate_limited"),
    (httpx.Response(500), "news_api_unavailable"),
    (httpx.Response(200, json={"status": "error"}), "news_api_invalid_response"),
    (httpx.Response(200, text="<html>"), "news_api_invalid_response"),
])
async def test_failure_raises_stable_code(response, code): ...
async def test_timeout_raises_unavailable(): ...
```

- [x] **Step 2: Run** the file — expected: FAIL.
- [x] **Step 3: Implement** with a 15-second timeout. Emit the `news_api.*` events from Log Events. Add `test_logs_never_contain_the_api_key`, covering a success and a failure.
- [x] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Add News API client`

---

### Task 5: Collect news on a schedule

**Files:** Create `src/models/fetch_run.py`, `src/repositories/fetch_run_repository.py`, `src/services/ingestion_service.py`, and matching tests. Modify `src/common/database.py` to add the `fetch_runs` table.

**Interfaces:** Consumes Tasks 2–4. Produces:
- `FetchRun(BaseModel, frozen)`: `id: str`, `finished_at: datetime`, `is_successful: bool`, `new_article_count: int`, `error_code: str | None`
- `insert_fetch_run(run, db) -> None`, `get_latest_run(db) -> FetchRun | None`, `get_latest_successful_run(db) -> FetchRun | None`
- `run_fetch(settings: Settings, http: httpx.AsyncClient, db) -> FetchRun`
- `seconds_until_due(last_success_at: datetime | None, now: datetime, interval_minutes: int) -> float`
- `run_fetch_loop(settings, http, db) -> None`, which runs until cancelled

- [x] **Step 1: Write failing tests**, replacing `fetch_latest_articles` with a fake.

```python
async def test_new_articles_are_stored_with_topics(): ...
async def test_unusable_articles_are_skipped():
    # no title, blank title, "[Removed]", no url, "javascript:alert(1)"
async def test_unsafe_image_url_is_dropped_but_article_kept(): ...
async def test_missing_source_name_becomes_unknown_source(): ...   # "Unknown source"
async def test_second_fetch_counts_only_new_articles(): ...
async def test_failed_fetch_is_recorded_and_stored_articles_remain():
    assert run.error_code == "news_api_invalid_response"
async def test_unexpected_error_is_recorded_as_unexpected_error(): ...
def test_first_run_is_due_now():                assert seconds == 0
def test_recent_success_waits_for_the_remainder():   # 59 minutes ago, interval 60
    assert seconds == 60
def test_old_success_is_due_now():              assert seconds == 0
async def test_loop_continues_after_a_failed_fetch(): ...
async def test_fetch_logs_share_the_fetch_run_id(): ...
```

- [x] **Step 2: Run** the file — expected: FAIL.
- [x] **Step 3: Implement.** The loop first waits `seconds_until_due`, then fetches and waits a full interval after every attempt, successful or not. It logs unexpected exceptions and continues, but lets `CancelledError` through. Emit the `ingestion.*` events, with `fetch_id` bound for the whole fetch.
- [x] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Collect news on a schedule`

---

### Task 6: Articles and status API

**Files:** Create `src/main.py`, `src/routes/{router,deps,exception_handlers,request_logging,articles,status}.py`, `src/services/{article_service,status_service}.py`, `tests/routes/{test_articles,test_status,test_request_handling,test_startup}.py`. Modify `Makefile`.

**Interfaces:** Consumes Tasks 1–5. Produces:
- `create_app(settings: Settings | None = None) -> FastAPI`, used by uvicorn as a factory
- `get_db` and `get_app_settings` dependencies
- `article_service.list_articles(query, topic, page, page_size, db) -> tuple[list[Article], int]`
- `ArticleResponse`: every `Article` field except `created_at`
- `CollectionStatus` (in `src/models/status.py`): `last_success_at: datetime | None`, `is_latest_attempt_failed: bool`, `is_sample_mode: bool`
- Error body: `{"error": {"code": str, "message": str}}`

- [x] **Step 1: Write failing tests** with `TestClient`, a pre-filled temporary database and a faked fetch.

```python
def test_articles_default_to_20_newest(): ...
def test_filters_by_keywords_and_topic(): ...
def test_page_past_the_end_is_empty_with_total(): ...
@pytest.mark.parametrize("query_string", ["page=0", "page_size=101", "topic=sport", "q=" + "a" * 201])
def test_invalid_input_returns_422_in_error_format(query_string):
    assert response.json()["error"]["code"] == "invalid_request"
def test_unknown_api_path_returns_404_in_error_format(): ...       # code "not_found"
def test_unexpected_error_hides_details(): ...                     # 500, "internal_error"
def test_every_response_has_its_own_request_id(): ...              # X-Request-ID, including 404 and 500
def test_request_log_has_matching_id_and_duration(): ...
def test_search_text_is_not_logged(): ...
def test_status_before_first_fetch(): ...       # null, False, False
def test_status_after_failure_keeps_last_success(): ...
def test_api_responds_while_first_fetch_is_running(): ...
def test_shutdown_cancels_a_running_fetch(): ...
def test_topics_are_recalculated_on_startup(): ...
```

- [x] **Step 2: Run** the files — expected: FAIL.
- [x] **Step 3: Implement.** Startup order: configure logging, open the database, reclassify topics, create the HTTP client, start the fetch loop. Shutdown runs in reverse and waits for the cancelled task. Mount routes under `/api`. `request_logging.py` creates the `request_id`, binds it and emits the `http.*` events. It must be the outermost layer so that 500 responses carry the id too. Add `make run`: `uv run uvicorn --app-dir apps/backend --factory src.main:create_app --host 127.0.0.1 --port 8000 --no-access-log`, because the access log would repeat each request and include the search text.
- [x] **Step 4: Check it by hand.** Run `NEWS_API_KEY=invalid make run`, then `curl -s 127.0.0.1:8000/api/status` and `curl -s '127.0.0.1:8000/api/articles?q=faa'`. Expected: the status shows a failed latest attempt, the article list is empty, the server keeps running, and the log has no key in it.
- [x] **Step 5: Run** `make lint test` — expected: all pass. **Commit:** `Add articles and status API`

---

### Task 7: Author information

**Files:** Create `src/clients/wikipedia.py`, `src/models/author.py`, `src/services/author_service.py`, and tests for the client, service and route. Modify `src/routes/{articles,deps}.py` and `src/services/article_service.py`.

**Interfaces:** Consumes Task 6. Produces:
- `WikipediaPage`: `title: str`, `description: str | None`, `summary: str`, `url: str`, `is_disambiguation: bool`
- `search_pages(name: str, user_agent: str, http) -> list[WikipediaPage]`, raising `WikipediaError`
- `ProfileStatus(str, Enum)`: `found`, `no_match`, `not_a_person`, `unavailable`
- `parse_person_name(byline: str | None, source_name: str) -> str | None`
- `AuthorInfo(BaseModel, frozen)`: `name: str | None`, `profile_status: ProfileStatus`, `summary: str | None`, `profile_url: str | None`, `other_articles: list[Article]`
- `get_http` dependency, returning the shared `httpx.AsyncClient` from `app.state.http`
- `article_service.get_article(article_id, db) -> Article`, raising `ArticleNotFoundError`
- `get_author_info(article_id: str, user_agent: str, http: httpx.AsyncClient, db) -> AuthorInfo`
- `GET /api/articles/{article_id}/author` → `AuthorResponse`: `name: str | None`, `profile_status`, `summary: str | None`, `profile_url: str | None`, `other_articles: list[ArticleResponse]`

- [x] **Step 1: Write failing tests.**

```python
@pytest.mark.parametrize(("byline", "expected"), [
    ("By Jane Smith", "Jane Smith"),
    ("Jane Smith, John Doe", "Jane Smith"),
    ("Jane Smith and John Doe", "Jane Smith"),
    ("Byron Smith", "Byron Smith"),
    ("Reuters", None), ("jane@example.com (Jane Smith)", None),
    ("https://example.com/jane", None), ("Drone Daily", None),   # same as source_name
    ("", None), (None, None),
])
def test_byline_is_cleaned(byline, expected): ...
async def test_journalist_with_exact_name_is_found(): ...        # "Jane Smith (journalist)" accepted
async def test_same_name_with_other_job_is_not_matched(): ...    # "British politician"
async def test_similar_name_is_not_matched(): ...                # "Jane Smithson"
async def test_disambiguation_page_is_not_matched(): ...
async def test_two_matching_journalists_give_no_match(): ...
async def test_wikipedia_failure_still_returns_other_articles(): # status "unavailable"
async def test_other_articles_exclude_current_and_stop_at_five(): ...
async def test_not_a_person_makes_no_wikipedia_request(): ...
def test_unknown_article_returns_404(): ...
```

Client tests cover parsing, an HTTP 500, a timeout, a 200 response containing `error`, and a response with no `query` key (returns `[]`).

- [x] **Step 2: Run** the files — expected: FAIL.
- [x] **Step 3: Implement.** Call `https://en.wikipedia.org/w/api.php` with `action=query`, `format=json`, `formatversion=2`, `generator=search`, `gsrlimit=5`, `prop=extracts|description|info|pageprops`, `exintro=1`, `explaintext=1`, `exsentences=2`, `exlimit=5`, `inprop=url`, `ppprop=disambiguation`, with a 5-second timeout. Emit the `wikipedia.*` events. Journalism roles: journalist, reporter, correspondent, editor, columnist.
- [x] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Add author information`

---

### Task 8: Sample mode

**Files:** Create `src/sample_articles.json`, `src/services/sample_service.py`, `tests/services/test_sample_service.py`. Modify `src/main.py`, `Makefile`.

**Interfaces:** Consumes Tasks 2, 3, 6. Produces `load_sample_articles(now: datetime, db) -> int`.

- [ ] **Step 1: Write failing tests.**

```python
async def test_samples_cover_every_topic_and_more_than_one_page(): ...   # at least 25
async def test_every_sample_is_labelled():
    # title starts with "[Sample] "; url starts with "https://example.com/sample/"
async def test_loading_twice_adds_nothing(): ...
def test_sample_mode_starts_without_key_and_never_fetches():
    assert client.get("/api/status").json()["is_sample_mode"] is True
```

- [ ] **Step 2: Run** the file — expected: FAIL.
- [ ] **Step 3: Implement.** Store publication times as hours before `now`. Use invented authors and sources, including one agency-style byline, one missing author and one author with several articles. Sample mode loads them on startup and does not start the fetch loop.
- [ ] **Step 4: Add** `make demo`, which runs the app with `SAMPLE_MODE=true DATABASE_PATH=data/sample.db`.
- [ ] **Step 5: Run** `make lint test`, then `make demo` and `curl -s '127.0.0.1:8000/api/articles?page_size=1'` — expected: one sample article and a total of at least 25. Request `/api/articles/{id}/author` for the author with several articles — expected: the other articles are listed. **Commit:** `Add sample mode`

---

### Task 9: News page

**Files:** Create `apps/backend/scripts/export_openapi.py`, `apps/web/` (Vite React TypeScript app), and the `app/`, `shared/api/` and `modules/articles/` files with tests beside them. Modify `Makefile`.

**Interfaces:** Consumes the Task 6 API. Produces:
- `apiClient` (openapi-fetch) typed by the generated `schema.d.ts`
- `parseSearchParams(params: URLSearchParams): { q: string; topic: Topic | null; page: number }`
- `articlesLoader`, `ArticlesPage`, `ArticleCard({ article })`

- [ ] **Step 1: Set up the web app.** Runtime: `react react-dom react-router openapi-fetch @fontsource/poppins`. Dev: `openapi-typescript vitest jsdom @testing-library/react @testing-library/user-event @testing-library/jest-dom msw eslint prettier`. Proxy `/api` to `127.0.0.1:8000` in development. Add `make api-types`, which exports the OpenAPI schema (using sample-mode settings) and regenerates `schema.d.ts`. Extend `make install`, `lint` and `test` to cover the web app.
- [ ] **Step 2: Write failing tests** with MSW answering the API.

```
shows headlines with source, date and topic
headline links to the publisher in a new tab with rel="noopener noreferrer"
searching puts q in the URL and returns to page 1
choosing a topic keeps the search and returns to page 1
back button restores the previous search
previous is disabled on page 1; next is disabled on the last page
page=abc and topic=sport fall back to page 1 and all topics
a page past the end shows "No articles on this page" and a link to page 1
no stored articles and no search shows "No news collected yet"
no search results shows "No articles match your search" and a clear button
a server error shows a message and a retry button that reloads
a failed latest fetch shows "The latest update failed. Showing stored articles."
sample mode shows "Sample articles, not real news" in place of the update time
a broken image is removed without hiding the article
```

- [ ] **Step 3: Run** `npm test --prefix apps/web` — expected: FAIL.
- [ ] **Step 4: Implement** the layout in the design. Load data in the route loader and keep search, topic and page in the URL. Fixed copy: "News API delivers articles 24 hours late". Colours: navy `#164076`, blue `#3281ff`, cyan `#55ccde` as an accent only, background `#f5f5f6`; text must reach a 4.5:1 contrast ratio. Images use `loading="lazy"` and `referrerPolicy="no-referrer"`.
- [ ] **Step 5: Check it in a browser.** Run `make demo` and `npm run dev --prefix apps/web`. Search, switch topics, change page and use the back button at desktop and phone widths. Expected: results and URL stay in step, and the layout does not overflow.
- [ ] **Step 6: Run** `make lint test` — expected: all pass. **Commit:** `Add news page`

---

### Task 10: Author details on the page

**Files:** Create `modules/articles/AuthorPanel.tsx` and its test. Modify `ArticleCard.tsx` and `schema.d.ts`.

**Interfaces:** Consumes the Task 7 endpoint and `apiClient`. Produces `AuthorPanel({ articleId })`.

- [ ] **Step 1: Write failing tests.**

```
author details are requested only after the author is clicked
the author button exposes aria-expanded and works from the keyboard
found shows "Possible match from Wikipedia", the summary and a link
no_match shows "No reliable author profile found"
not_a_person shows "This byline does not name a person"
unavailable shows "Author profile is unavailable right now"
other stored articles are listed in every state when present
a failed request shows a retry button
an article without an author has no author button
```

- [ ] **Step 2: Run** the file — expected: FAIL.
- [ ] **Step 3: Implement**, after running `make api-types`.
- [ ] **Step 4: Run** `make lint test` — expected: all pass. **Commit:** `Show author details`

---

### Task 11: Ship it as one app

**Files:** Create `.github/workflows/ci.yml`, `README.md`. Modify `src/main.py`, `tests/routes/test_startup.py`, `Makefile`.

- [ ] **Step 1: Write failing tests.**

```python
def test_built_page_is_served_at_root(): ...           # temporary folder with index.html
def test_api_still_works_when_page_is_not_built(): ...
def test_api_errors_stay_json_when_page_is_served(): ...
```

- [ ] **Step 2: Implement.** Mount the built page at `/` after the API routes. If it is missing, log `web.build_missing` and continue. Make `run` and `demo` build the page first.
- [ ] **Step 3: Add CI** for pushes and pull requests: install from lockfiles, `make lint`, `make test`, the web build, and `make api-types` followed by `git diff --exit-code`.
- [ ] **Step 4: Write the README:** what the app does, a screenshot, quick start with and without a key, underlying commands, API examples, main decisions and trade-offs (SQLite, one worker, topic rules, author matching), known limits, and next steps. Check that `CLAUDE.md` is still accurate.
- [ ] **Step 5: Check it from a fresh clone.** Follow the README exactly, run `make demo`, and check search, topics, paging and author details in a browser at desktop and phone widths. Expected: every state matches the design.
- [ ] **Step 6: Check it with a real key** if `.env` has one. Expected: articles appear, and a restart makes no second request. Review about 30 topic labels, and adjust the rules, with a test for each change.
- [ ] **Step 7: Run** `make lint test` — expected: all pass. **Commit:** `Serve the page and document the app`
