// Dates are shown in Toronto time: a posting made late in the evening there is still
// on the same day, not the next one as it would be in UTC.
const postedDateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "America/Toronto",
});

/** "Dec 10, 2026" for an ISO timestamp from the API, or null if there isn't one. */
export function formatPostedDate(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? null : postedDateFormat.format(date);
}
