import { expect, test } from "vitest";

import { formatDate, formatTimeAgo } from "./formatTime";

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

test("dates are short and unambiguous", () => {
  expect(formatDate("2026-12-18T10:00:00Z")).toBe("18 Dec 2026");
});
