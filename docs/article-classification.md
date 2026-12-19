# Article classification: design

Status: approved. Extends [design.md](design.md), which will be updated when this is built.

## Problem

The app stores every article News API returns for the word "drone" and shows all of them. Many are not
drone news. In the first 94 stored articles there were three kinds of mistake:

| Kind | Example |
|---|---|
| Another meaning of the word | A music plug-in with "heavy drones" |
| About drones, but not news | "DJI Mini 5 Pro for $566 + free shipping" |
| Drones mentioned in passing | Russia's central bank holding its interest rate |

Word rules cannot separate these. Requiring a drone word in the headline keeps 42 of the 94, including the
DJI deal and an article about "drone metal guitars", and drops a $200 million counter-drone contract.

## Goal

Show only drone news, with a more accurate topic, without making the app depend on Claude.

**Drone news is a news story in which drones are a main subject, or which reports a specific drone
purchase, programme, rule or use as one of its main facts.**

| Counts | Does not count |
|---|---|
| Drone attacks, defence and counter-drone systems | War or oil-price stories that only mention drones |
| Rules, incidents, companies and contracts | Discounts, coupons and gift guides |
| New products, research and notable uses of drones | Software downloads, games and films |
| Drone shows, when the show is the story | Events or police reports where a drone is a detail |
| A police contract that includes buying drones | A list that only names drones among other topics |

**Non-goals:** a page for reviewing hidden articles, re-running Claude on articles it has already judged,
and reading the full article text.

## Approaches

| Approach | Trade-off | Decision |
|---|---|---|
| Require a drone word in the headline | Free and instant, but wrong in both directions | Fallback only |
| More word rules and blocked sites | Fixes known cases; the list never ends | Rejected |
| Claude judges each new article once | Understands meaning; small cost, needs a key | **Chosen** |

## How it works

```
News API ──> store with word rules ──> Claude judges waiting articles ──> update relevance and topic
                                              │
                                              └─ no key or a failure: the word rules stay in effect
```

1. **Store first.** A fetch stores new articles as it does today. Word rules set the first relevance and
   topic, so an article is never lost or delayed because of Claude.
2. **Then classify.** After each fetch, and once at startup, Claude judges articles that still have only a
   rule-based answer, newest first: 25 per request and at most 100 per fetch. This also covers articles
   stored before this change, or before a key was added.
3. **Save the answer.** Claude's relevance and topic replace the rule-based ones. Each article is judged
   once, so page views and searches never call Claude.

Articles judged irrelevant are **hidden, not deleted**. They are left out of lists, searches, totals and an
author's other articles, and their author endpoint returns 404. Keeping them allows mistakes to be checked,
and stops the next fetch from adding them again.

The API response format does not change.

### The request

- Claude receives a number, title, description and publisher for each article, plus the definition above
  and the topic descriptions. No user data is sent.
- It returns `number`, `is_drone_news` and `topic` for each, using structured output with a fixed schema.
- Article text is untrusted, so the instructions tell Claude to treat it only as material to judge. Claude
  has no tools here: the worst a hostile article can do is cause wrong labels within its batch.
- Unknown or repeated numbers are ignored. An article with no valid answer keeps its rule-based one.

### AI topic labels

The same request also chooses the topic, so better labels need no extra call. The five topics stay the same,
but Claude picks by what the story is about, not by which words appear. The word rules label a drone
propeller study as Safety because its description mentions "accidents", and any story containing "war" as
Military. This covers the "AI topic labels" item under Next steps in [design.md](design.md).

### Failures

A classification failure is logged and never marks the news fetch as failed.

| Failure | What happens |
|---|---|
| No key | Word rules only |
| Timeout, rate limit, rejected key or service error | Stop for now and try again after the next fetch |
| Refused, cut off or incomplete answer | Count an attempt for each unanswered article; after three, keep the rules |

The attempt limit stops one problem article from costing money every hour.

### Word-rule fallback

An article counts as drone news if its headline contains a term such as "drone", "UAV", "UAS", "unmanned
aircraft" or "quadcopter". These terms live in `topic_terms.py`. The existing topic rules stay as they are.
Rules are still recalculated at startup, but only for articles Claude has not judged.

**Sample mode** never calls Claude. All its articles are shown, and startup recalculation is skipped, since
some sample headlines do not contain a drone word.

## Data

Three new columns on `articles`:

| Column | Default | Purpose |
|---|---|---|
| `is_drone_news` | true | Whether the article is shown |
| `classified_by` | `rules` | `rules` or `claude` |
| `classification_attempts` | 0 | Unusable answers so far |

`CREATE TABLE IF NOT EXISTS` does not change an existing table, so startup adds any missing column. Stored
news is kept.

## Code changes

| Part | Change |
|---|---|
| `clients/claude.py` | Add the classification request beside the author search |
| `services/classification_service.py` | New: choose waiting articles, call Claude, save answers |
| `services/topic_service.py`, `topic_terms.py` | Add the headline rule; skip articles Claude has judged |
| `services/ingestion_service.py`, `main.py` | Run classification after each fetch and at startup |
| `repositories/article_repository.py` | Hide irrelevant articles; list waiting ones; save answers |
| `common/database.py`, `models/article.py` | New columns and fields |

`ANTHROPIC_API_KEY` will now turn on both author search and classification. `.env.example` and the README
must say so, because anyone who has already set the key will start paying for classification too. They must
also say that a custom `NEWS_QUERY` on another subject would have its articles hidden.

## Choosing the model

Accuracy is measured before a model is chosen:

1. Label the 94 stored articles by hand and use them to write the instructions.
2. Label about 50 other articles that played no part in writing the instructions.
3. Compare the word rules, Claude Haiku 5.5 and Claude Opus 5.5 on the new set. Count wrongly shown and
   wrongly hidden articles separately, along with topic mistakes and actual cost.

Use Haiku if it makes at most two more relevance mistakes than Opus, otherwise use Opus. If neither beats
the word rules, do not ship this. The labelled articles and a `make evaluate` command go in the repository
so the result can be repeated. The command costs money, so it does not run in CI.

### Result

Relevance mistakes on 19 December 2026:

| | Tuning set (94) | Final test (52) | Final test: shown / hidden wrongly | Final test: wrong topics | Cost per 100 articles |
|---|---|---|---|---|---|
| Word rules | 19 | 7 | 3 / 4 | 5 | Free |
| **Claude Haiku 5.5** | 5 | 4 | 3 / 1 | 4 | $0.003 |
| Claude Opus 5.5 | 3 | 3 | 2 / 1 | 3 | $0.12 |

**Haiku 5.5 was chosen.** It made fewer mistakes than the rules, and one more than Opus.

The final test is small, so a difference of one or two mistakes proves little. The tuning set shows the larger
gain, but the instructions were written with it. Labels are a judgement: many of the remaining mistakes are
war stories in which drones play some part. One of Haiku's was a DJI discount, so an occasional advert can
still appear. Answers also vary slightly between runs.

The final-test articles are from 9 and 15 December and the days just before, not from a later fetch. Claude
drafted the labels and the project owner reviewed the borderline cases.

Token counts are logged for every request, but article text is not.

## Testing

Automated tests use mocked Claude responses and cover:

- Relevant, irrelevant, missing, repeated and unknown answers.
- Each failure in the table above, including that the news fetch still succeeds.
- No second request for an article that has been judged, and no more than three failed attempts.
- Hidden articles missing from lists, searches, totals and author details.
- Upgrading an existing database without losing articles.
- The headline rule, using real headlines including the examples above.
- Sample mode showing every article without calling Claude.
