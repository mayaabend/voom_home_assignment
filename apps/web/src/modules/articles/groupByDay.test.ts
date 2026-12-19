import { expect, test } from "vitest";

import { buildArticle } from "../../test/server";
import { formatDay } from "./formatTime";
import { groupByDay } from "./groupByDay";

test("keeps the order of days and of articles within a day", () => {
  const late = buildArticle({ published_at: "2026-12-18T22:00:00Z" });
  const early = buildArticle({ published_at: "2026-12-18T01:00:00Z" });
  const dayBefore = buildArticle({ published_at: "2026-12-17T22:00:00Z" });
  expect(groupByDay([late, early, dayBefore])).toEqual([
    { day: formatDay("2026-12-18T12:00:00Z"), articles: [late, early] },
    { day: formatDay("2026-12-17T12:00:00Z"), articles: [dayBefore] },
  ]);
});

test("no articles give no days", () => {
  expect(groupByDay([])).toEqual([]);
});
