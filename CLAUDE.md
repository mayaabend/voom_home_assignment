# Drone news

The design is in `docs/design.md` and the build plan in `docs/plan.md`.

## Rules the code cannot show

- **Dependencies point one way:** routes → services → repositories and clients. This keeps business rules
  testable without HTTP, and lets the database or a news source change in one place.
  `apps/backend/tests/test_layers.py` enforces it; change the design before changing that test.
- **Run one server worker.** The hourly fetch lives inside the web process, so every extra worker would
  fetch separately and use up the News API daily limit.
