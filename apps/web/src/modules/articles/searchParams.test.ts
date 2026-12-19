import { describe, expect, test } from "vitest";

import { buildSearch, parseSearchParams } from "./searchParams";

describe("parseSearchParams", () => {
  test("reads search, topic and page", () => {
    expect(
      parseSearchParams(new URLSearchParams("q=faa+rule&topic=safety&page=3")),
    ).toEqual({
      q: "faa rule",
      topic: "safety",
      page: 3,
    });
  });

  test.each([
    "",
    "page=abc&topic=sport",
    "page=0",
    "page=-2",
    "page=1.5",
    "page=99999999999",
  ])("falls back to page 1 and all topics for %j", (search) => {
    expect(parseSearchParams(new URLSearchParams(search))).toEqual({
      q: "",
      topic: null,
      page: 1,
    });
  });

  test("shortens a search that the API would reject", () => {
    expect(
      parseSearchParams(new URLSearchParams({ q: "a".repeat(300) })).q,
    ).toHaveLength(200);
  });
});

describe("buildSearch", () => {
  test("leaves out default values", () => {
    expect(buildSearch({ q: "", topic: null, page: 1 })).toBe("");
  });

  test("keeps everything else", () => {
    expect(buildSearch({ q: "faa rule", topic: "safety", page: 2 })).toBe(
      "?q=faa+rule&topic=safety&page=2",
    );
  });
});
