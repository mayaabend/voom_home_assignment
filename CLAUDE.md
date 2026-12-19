# Drone news

The design is in `docs/design.md` and the build plan in `docs/plan.md`.

## Rules the code cannot show

- **Dependencies point one way:** routes → services → repositories and clients. This keeps business rules
  testable without HTTP, and lets the database or a news source change in one place.
  `apps/backend/tests/test_layers.py` enforces it; change the design before changing that test.
- **Run one server worker.** The hourly fetch lives inside the web process, so every extra worker would
  fetch separately and use up the News API daily limit.
- **Put new topic words in `topic_terms.py`, with a test headline.** Single words often mislead: "law"
  matched "son-in-law", and "strikes" matches both war and a drone hitting a plane.
- **Filter on `is_drone_news` in every query whose articles reach a user.** Hidden articles stay in the
  database on purpose, so that the next fetch does not add them again.
- **After changing the classifier instructions or model, run `make evaluate GROUP=test`.** It costs money.
  Do not tune the instructions on the test articles, or the result stops meaning anything.
- **All writes go through `transaction()`.** The app shares one database connection, so half of a failed
  write would otherwise be saved by the next one.
- **Never log search text or the API key.** That is why the access log is off and some library loggers are
  limited to warnings.
- **After changing an API response, run `make api-types`.** The web page's types are generated, and CI
  fails if they are out of date.
