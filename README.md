# Drone news

Collects worldwide drone news from [News API](https://newsapi.org), stores it, and lets you browse and
search it on a web page or through an HTTP API.

A search for "drone" also returns adverts, games and stories that only mention drones, so the app hides
those. It sorts the rest into topics, so you can go straight to regulation, safety or industry.

![The news page, showing search, topic filters and a list of articles](docs/screenshot.png)

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 24 and `make`.

```bash
make install
make demo      # invented sample articles, no API key needed
```

Open http://127.0.0.1:8000.

For real news, get a [free News API key](https://newsapi.org/register), then:

```bash
cp .env.example .env    # and set NEWS_API_KEY
make run
```

`NEWS_API_KEY` is the only setting you need. The first fetch starts immediately and takes a few seconds.

For better results, also set `ANTHROPIC_API_KEY`. This is optional and paid, and turns on two features:

- **Article classification:** Claude judges each new article once, deciding whether it is drone news and
  which topic fits. This costs about $0.003 per 100 articles. Without a key, word rules decide.
- **Author search:** Claude searches the web the first time you open an author who is not on Wikipedia, and
  the answer is saved. Four test searches cost about $0.10 each and took 3 to 7 seconds.

Every other setting has a default that works. `.env.example` lists them.

<details>
<summary>Without make</summary>

```bash
uv sync
npm ci --prefix apps/web
npm run build --prefix apps/web
uv run uvicorn --app-dir apps/backend --factory src.main:create_app --port 8000 --no-access-log
```

Set `SAMPLE_MODE=true` and `DATABASE_PATH=data/sample.db` for the sample articles.

</details>

## API

Interactive documentation is at http://127.0.0.1:8000/docs.

| Endpoint | Returns |
|---|---|
| `GET /api/articles?q=faa+rule&topic=regulation&page=1` | Newest articles containing every word, with the total |
| `GET /api/articles/{id}/author` | The author's profile with its sources, if there is a reliable match, and their other stored articles |
| `GET /api/status` | When news was last collected, and whether the latest attempt failed |

## How it works

```
News API ──> news client ──> ingestion service ──> repositories ──> SQLite
                                                        ▲
Browser ──> routes ──> article / author services ───────┘
                              └──> Wikipedia and Claude clients
```

One process fetches the newest articles every hour, serves the API and serves the React page. Routes call
services, and services call repositories (our database) and clients (other people's APIs). A test fails if
the code breaks that order.

## Decisions and trade-offs

- **SQLite.** One process writes about once an hour, so a single file with built-in full-text search is
  enough, and you can run the app without installing a database. Several servers would need PostgreSQL.
- **Claude decides what counts as drone news, with word rules as the fallback.** On 52
  articles that were not used to write its instructions, Claude Haiku 5.5 made 4 relevance mistakes and the
  rules 7. Claude drafted the correct answers, and a person reviewed the borderline ones. Opus 5.5 made 3 but costs about 40 times more. Hidden articles stay in the database, so mistakes
  can be checked. [docs/article-classification.md](docs/article-classification.md) explains the choice.
- **No author profile is better than the wrong one.** A Wikipedia page is shown only if the name matches
  exactly and the page describes a journalist. Most reporters have no such page, so Claude can search the
  web next. It must find a source that connects the person to the publisher, and the server drops any link
  that was not in the search results. The page says the profile was found by AI and shows its sources.
  [docs/author-search-evaluation.md](docs/author-search-evaluation.md) explains the choice of model.
- **A failed fetch never takes the app down.** Stored articles stay available, the page says the update
  failed, and the next fetch runs an hour later.

[docs/design.md](docs/design.md) has the full design, and [docs/plan.md](docs/plan.md) the steps it was
built in.

## Known limits

- The free News API plan delivers articles 24 hours late, allows 100 requests a day, and is for development
  use only.
- News API supplies only the first 200 characters of an article, so search covers the title, description
  and that snippet.
- Some articles are misjudged, so an occasional advert is shown and an occasional real story is hidden.
  Without `ANTHROPIC_API_KEY` this is more common: the word rules hid 4 of the 26 real stories in that test.
- Only drone news is shown. If you change `NEWS_QUERY` to another subject, its articles will be hidden.
- Article classification sends titles, descriptions and publisher names to Anthropic.
- The author search sends the author's name and publisher to Anthropic. Reporters with no
  public profile are not found, and some sources, such as LinkedIn, need a login to check.
- Wikipedia requires apps to send contact details. This one sends the repository's address; if you run
  your own copy, put your own in `WIKIPEDIA_USER_AGENT`.

## Tests

```bash
make test    # backend and web page
make lint    # formatting, lint and types
make evaluate GROUP=test    # compare the word rules with Claude; needs a key and costs about $0.07
make evaluate-authors    # compare Claude Opus and Sonnet on the author search; costs about $2.60
```

`make test` uses real SQLite files and never calls News API, Wikipedia or Claude.

## Next steps

1. Summarize why a regulation or safety story matters to drone operators.
2. Send alerts for new articles that match a saved search.
3. Move fetching to its own process, use PostgreSQL, and add OpenTelemetry tracing.

## Credits

The drone icon is from [Font-GIS](https://github.com/Viglino/font-gis) by Jean-Marc Viglino, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), cropped and recolored.
