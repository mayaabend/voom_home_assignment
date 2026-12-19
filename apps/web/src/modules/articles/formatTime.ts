const MINUTE_MS = 60_000;
const MINUTES_PER_HOUR = 60;
const HOURS_PER_DAY = 24;

const dayFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});
const relativeFormat = new Intl.RelativeTimeFormat("en");

export function formatDay(isoTime: string): string {
  return dayFormat.format(new Date(isoTime));
}

export function formatTimeAgo(isoTime: string, now: number): string {
  const minutes = Math.floor((now - new Date(isoTime).getTime()) / MINUTE_MS);
  if (minutes < 1) return "just now";
  if (minutes < MINUTES_PER_HOUR)
    return relativeFormat.format(-minutes, "minute");
  const hours = Math.floor(minutes / MINUTES_PER_HOUR);
  if (hours < HOURS_PER_DAY) return relativeFormat.format(-hours, "hour");
  return relativeFormat.format(-Math.floor(hours / HOURS_PER_DAY), "day");
}
