# Drone news: design

## Intent

An app that keeps people interested in drones up to date. It collects worldwide drone news from
News API, stores it, and lets people browse and search it through an HTTP API and a web page.

A search for "drone" also returns adverts, games, music and stories that only mention drones. The app
hides those. What remains mixes war reporting with news that matters to people who fly drones for work,
so it is sorted into topics, and a reader can go straight to regulation, safety or industry news.

## Goals

- Collect drone news continuously and keep it across restarts.
- Serve the latest news over HTTP, filtered by keywords and topic.
- Show only drone news, on one simple, searchable web page.
- Show what can be reliably found about an article's author.
- Run locally with a few commands, and have automated tests.

## Non-goals

- Accounts, saved searches, alerts or email digests.
- Full article text. News API supplies about 200 characters; the page links to the publisher.
- Languages other than English in this version.
- Article location. News API does not provide it.
- AI features other than article classification and the author search (see [Next steps](#next-steps)).
- Public deployment. News API's free plan allows development use only.

## What would make this a failure

- It is hard to start, or shows an empty page with no explanation.
- It shows a biography of the wrong person.
- It stops serving stored news because News API is down.
- It presents delayed news as live.

## Constraints

The News API free plan allows 100 requests a day, delays articles by 24 hours, searches back about one
month and returns at most 100 articles per request.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| FastAPI, SQLite and a small React page | Needs Python and Node, but keeps each part clear | **Chosen** |
| FastAPI, SQLite and one plain HTML page | Fastest to build; page code gets messy with filters, paging and author details | Rejected |
| Separate fetcher and API, PostgreSQL, Docker | Scales further; too much for about 24 fetches a day | Rejected for now |

**Why SQLite:** one process writes about once an hour, and the data is small. SQLite needs no server,
persists in one file and includes full-text search. PostgreSQL becomes the better choice when several
servers must share the data. MongoDB adds a server without much benefit, since every article has the
same fields.

## Architecture

```
News API ──> news client ──> ingestion service ──> repositories ──> SQLite
                                                        ▲
Browser ──> routes ──> article / author services ───────┘
                              └──> Wikipedia and Claude clients

After each fetch: classification service ──> Claude client
                              └──> repositories ──> SQLite
```

One FastAPI process runs the hourly fetch, the API and the built web page. It must run with a single
worker, otherwise each worker would fetch separately.

```
apps/backend/src/
  main.py         app creation, startup and shutdown
  routes/         HTTP only
  services/       ingestion, classification, article search, word rules, author lookup
  repositories/   the only code that uses the database
  clients/        news_api, wikipedia, claude
  models/  common/
apps/backend/tests/
apps/web/         React page
```

Dependencies point one way: routes → services → repositories and clients. A test enforces this.

## Collecting news

1. On startup, fetch if the last successful fetch is older than the interval. This stops repeated
   restarts from using up the daily allowance. Then check again every interval (default: 60 minutes).
2. Request the newest 100 English articles whose title or description matches
   `drone OR drones OR UAV OR "unmanned aircraft"`. Query, language and interval are settings. Pages from
   `pypi.org` are excluded, because News API lists software package releases there as news.
3. Remove broken characters, and skip articles with an unusable date, no title, a title of `[Removed]`, or a URL that is not `http` or `https`. One bad
   article does not fail the batch.
   News API also labels some articles in other languages as English. Skip those whose headline is mostly in
   another alphabet, or whose headline and description are clearly in another language. This check runs
   only when `NEWS_LANGUAGE` is `en`.
4. Label with the word rules and insert. The URL is unique, so an article already stored is left unchanged.
5. Record the finished attempt: time, success or failure, number of new articles, and error code.
6. If `ANTHROPIC_API_KEY` is set, have Claude judge the articles that only have rule labels. A failure here
   does not count as a failed fetch.

The fetch runs in the background, so the API is available immediately. If it fails, the app logs the
error, keeps serving stored articles and tries again at the next interval.

**Accepted limits:** one request per fetch is enough for hourly use. After long downtime during a busy
period, articles beyond the newest 100 can be missed. Articles are kept indefinitely.

## Data

**articles**

| Field | Notes |
|---|---|
| `id` | UUID |
| `url` | Unique |
| `title`, `source_name` | Required |
| `description`, `content_snippet`, `author`, `image_url` | Optional |
| `published_at`, `created_at` | UTC |
| `topic` | One of the topics below |
| `is_drone_news` | Whether the article is shown |
| `classified_by` | `rules` or `claude` |
| `classification_attempts` | Unusable answers from Claude so far |

Indexed by `published_at` and by `topic, published_at`. An SQLite FTS5 index covers title, description
and content snippet, using English word stemming so "drone" also finds "drones".

**fetch_runs** holds one row per finished fetch attempt, as described above.

**author_searches** holds the result of each Claude web search, by author name and publisher: the summary
and source links, or nothing when no reliable profile was found. Each author is searched and paid for once.

Tables and later columns are added on startup if missing. Changes this small do not need a migration tool.

## Relevance and topics

Claude judges each article once, deciding whether it is drone news and which topic fits. Articles that are
not drone news are hidden, not deleted. [article-classification.md](article-classification.md) has the
definition, the failure handling and the measured accuracy.

Until Claude has judged an article, or when there is no key, word rules decide. An article is drone news if
its headline has a drone word. Its topic comes from whole words and phrases in the title and description.
Topic rules are checked in this order and the first match wins:

| Topic | Example terms |
|---|---|
| `military` | war, military, missile, strike, troops, Ukraine |
| `regulation` | FAA, EASA, Part 107, Part 108, BVLOS, Remote ID, regulation, ban |
| `safety` | crash, collision, near miss, injured, airport disruption |
| `industry` | delivery, agriculture, mapping, inspection, startup, funding |
| `other` | nothing matched |

Military comes first so that war reporting stays out of the other topics. One exception: a drone that
"strikes" a plane or helicopter counts as a collision, so it is a safety story unless something else in
the text points to war. The terms live in their own file, apart from the matching logic.
Rule labels are recalculated on startup, so a rule change also applies to stored articles that Claude has
not judged.

Some articles will be mislabelled. A wrong topic still appears in the default view, but an article wrongly
judged not to be drone news is hidden.

## API

All endpoints are public and read-only, and the server listens on localhost by default.

| Endpoint | Returns |
|---|---|
| `GET /api/articles?q=&topic=&page=&page_size=` | Articles, newest first, with the total count |
| `GET /api/articles/{id}/author` | Author information for one article |
| `GET /api/status` | Last successful fetch time, and whether the latest attempt failed |

- **Keywords:** an article must contain every word in `q`. Input is treated as plain words, never as
  search syntax. A blank query, or one with only punctuation, means no keyword filter. Maximum 200
  characters.
- **Combining filters:** `q` and `topic` both apply.
- **Hidden articles:** left out of every result and total. Their author endpoint returns 404.
- **Paging:** 20 per page by default, 100 at most. A page past the end returns an empty list.
- **Errors:** one format with a stable code and a safe message. An unknown article returns 404; invalid
  input returns 422.

## Author information

The `author` field is often an agency, an email address, several names or empty. Most reporters have no
Wikipedia page, and names are shared, so the app prefers no answer to a wrong one.

1. Clean the byline: remove a leading "By", and use the first person if several are listed.
2. Do not look up bylines that are empty, a URL or email address, one word, or the same as the source.
3. Search English Wikipedia. Accept a page only if its title is exactly the author's name (ignoring case
   and any bracketed suffix), it is not a disambiguation page, and its short description names a
   journalism role such as journalist, reporter, correspondent, editor or columnist. Reject people who
   have died, fictional people, and names shared by two matching journalists.

4. If Wikipedia gives no match and `ANTHROPIC_API_KEY` is set, use the saved Claude result for this name
   and publisher, or ask Claude to search the web.

**Claude web search.** In a check of six real bylines, a web search found two authors, and Wikipedia none.
It also returned people with similar names, so these rules apply:

- Claude receives only the author's name and the publisher, and may search at most three times.
- It must answer "no reliable match" unless a source connects that person to that publisher.
- The server drops any source link that was not in the search results. With no link left, there is no match.
- Summaries are 40 words at most. A pen name is described as one, without saying who is behind it.
- The page labels the profile as found by AI and always shows its sources.
- A failed search is not saved, so it can be tried again. Without a key, and in sample mode, where the
  authors are invented, the app uses Wikipedia only.

Claude returns its answer through a tool with a fixed schema. Structured output would be the usual choice,
but it cannot be combined with the citations that web search adds.

The response has the cleaned name, the number of stored articles with the same byline, up to five of the
others, and a profile status:

| Status | Meaning |
|---|---|
| `found` | Includes a short summary, its source links, and whether it came from Wikipedia or a web search |
| `no_match` | Nothing passed the checks |
| `not_a_person` | The byline was not looked up |
| `unavailable` | The last lookup failed or timed out; the rest of the response still works |

Wikipedia refuses apps that do not identify themselves with contact details. The default
`WIKIPEDIA_USER_AGENT` contains this repository's address.

Even a match is presented as a "possible match", since two journalists can share a name. The panel always
offers a link to search the web for the author, so it is useful without a profile.

## Web page

```
┌──────────────────────────────────────────────────────────────┐
│ Drone news   [ Search headlines...   ] [Search]   Updated    │
│                                                   12 min ago │
├──────────────────────────────────────────────────────────────┤
│ All            Friday 18 December 2026                       │
│ Regulation     ───────────────────────────────────────────── │
│ Safety         [image]  Headline      opens the article -> ↗ │
│ Industry                Short description...                 │
│ Military                Regulation  Source                   │
│ Other                   By Jane Smith  <- opens author info  │
│                ───────────────────────────────────────────── │
│ 143 articles · [image]  Headline                           ↗ │
│ 24 hours late           ...                                  │
│                      Previous   Page 1 of 8   Next           │
└──────────────────────────────────────────────────────────────┘
```

- Articles are grouped by the day they were published, in the reader's time zone.
- On phones, the topics move above the articles.
- Search, topic and page are kept in the URL, so results can be shared and the back button works.
  Changing the search or topic returns to page 1.
- Author details open inside the article card and load only when requested.
- Separate states for loading, no news collected yet, no search results, and errors with a retry button.
  A notice appears when the latest fetch failed.
- Works on phones and with a keyboard. A drone icon on a topic color replaces missing or
  broken images.
- Poppins font with a navy palette and a coral accent, checked for readable contrast.

The page uses React, TypeScript, Vite and React Router. API types are generated from the backend's
OpenAPI schema.

## Configuration

Settings are read in one typed module from environment variables or `.env`; `.env.example` lists them.
`NEWS_API_KEY` is required when fetching is enabled, and its absence stops startup with a clear message.
The key is sent in a header and never logged. `ANTHROPIC_API_KEY` is optional and turns on
article classification and the Claude author search.

**Sample mode:** `make demo` runs the app without a key. It turns fetching off and loads a small set of
invented, clearly labelled articles into a separate database file.

## Observability

- **Logs:** structured events with fixed names and separate fields. They are readable in a terminal and
  JSON when the output goes elsewhere.
- **Following one operation:** every request gets a `request_id`, also returned in the `X-Request-ID`
  header. Every fetch gets a `fetch_id`, equal to its `fetch_runs` row. All log lines from that work
  carry the id.
- **Timing:** requests, fetches and calls to other services log their duration. Claude calls also log
  token and search counts, which is what they cost.
- **Health:** `GET /api/status` shows whether collection is working, and `fetch_runs` keeps the history.
- **Privacy:** API keys, search text, author names and raw error text from other services are not logged.

There is no distributed tracing. With one process and three outside services, ids and durations in the
logs answer the same questions. OpenTelemetry becomes useful once the fetcher is a separate process.

## Commands

A Makefile provides `make install`, `make run`, `make demo`, `make test` and `make lint`. The README also
lists the underlying commands.

## Testing

- **Services:** topic order, relevance rules, classification batches and failures, byline cleaning, author matching, skipped articles, failed fetches, and no
  fetch when the last one is recent.
- **Repositories:** real temporary SQLite files, covering duplicates, search, paging and persistence.
- **Clients:** mocked HTTP responses, including errors, timeouts and unexpected data. Tests never call
  the real services.
- **API:** filters, limits, error format and author statuses.
- **Web page:** search, topic filter, paging, author details, and the empty and error states.
- **CI:** formatting, linting, type checks, all tests and the web build.

## Next steps

1. **"Why this matters to operators" summaries** for regulation and safety news.
2. **Alerts** for new articles matching a saved search.
3. **Scaling:** move the fetcher to its own process and the data to PostgreSQL, and add OpenTelemetry
   tracing and metrics.

## Left to the builder

The full keyword lists, exact HTTP timeouts, visual spacing, and the choice of libraries not named here.
