export function dateKey(value: Date) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
}

export function parseDate(value: string) {
  return new Date(`${value}T00:00:00`);
}

export function firstOfMonth(value: Date, offset = 0) {
  return new Date(value.getFullYear(), value.getMonth() + offset, 1);
}

export function monthDates(value: Date) {
  const first = firstOfMonth(value);
  const shift = (first.getDay() + 6) % 7;
  return Array.from({ length: 42 }, (_, index) => new Date(first.getFullYear(), first.getMonth(), index - shift + 1));
}

export const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const shortDate = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });
export const fullDate = new Intl.DateTimeFormat("en", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
export const monthLabel = new Intl.DateTimeFormat("en", { month: "long", year: "numeric" });
export const timeLabel = new Intl.DateTimeFormat("en", { hour: "numeric", minute: "2-digit" });
