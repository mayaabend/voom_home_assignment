import { expect, test } from "vitest";

import { formatDay, formatTimeAgo } from "./formatTime";

const NOW = new Date("2026-12-19T12:00:00Z").getTime();

test.each([
  ["2026-12-19T12:00:30Z", "just now"],
  ["2026-12-19T11:59:30Z", "just now"],
  ["2026-12-19T11:59:00Z", "1 minute ago"],
  ["2026-12-19T10:30:00Z", "1 hour ago"],
  ["2026-12-16T12:00:00Z", "3 days ago"],
])("%s is %s", (isoTime, expected) => {
  expect(formatTimeAgo(isoTime, NOW)).toBe(expected);
});

test("days name the weekday and the year", () => {
  expect(formatDay("2026-12-18T10:00:00Z")).toMatch(
    // Newer browsers add the comma.
    /^Friday,? 18 December 2026$/,
  );
});
