import { env } from "@/config/env";

// Date and time helpers. Every time is SHOWN in Asia/Kolkata, whatever the device's own time zone is.

const zone = env.timezone;
const dayTime = new Intl.DateTimeFormat("en-IN", { timeZone: zone, weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const timeOnly = new Intl.DateTimeFormat("en-IN", { timeZone: zone, hour: "numeric", minute: "2-digit" });
const dayOnly = new Intl.DateTimeFormat("en-IN", { timeZone: zone, weekday: "short", day: "numeric", month: "short" });
const dateKey = new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" });

// "Tue, 23 Dec, 1:00 pm" in Asia/Kolkata.
export function formatDayTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dayTime.format(date);
}

// "1:00 pm" in Asia/Kolkata.
export function formatTime(iso: string): string {
  return timeOnly.format(new Date(iso));
}

// A pickup window such as "Tue, 23 Dec · 1:00 pm – 1:30 pm" (the day is written once when both ends share it).
export function formatWindow(startIso: string, endIso: string): string {
  const start = new Date(startIso);
  const end = new Date(endIso);
  if (dateKey.format(start) === dateKey.format(end)) {
    return `${dayOnly.format(start)} · ${timeOnly.format(start)} – ${timeOnly.format(end)}`;
  }
  return `${dayTime.format(start)} – ${dayTime.format(end)}`;
}

// Turns a <input type="datetime-local"> value (typed as Asia/Kolkata wall time) into an ISO string with +05:30.
// India has no daylight saving, so the offset is always +05:30. Returns null for an empty or invalid value.
export function kolkataLocalInputToIso(localValue: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(localValue)) return null;
  return `${localValue}:00+05:30`;
}

// The current Asia/Kolkata wall time as a datetime-local value ("2026-12-22T15:10"), shifted by `minutesAhead`.
export function kolkataInputValue(minutesAhead: number, from: Date = new Date()): string {
  const shifted = new Date(from.getTime() + minutesAhead * 60_000);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(shifted);
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

// Splits a number of seconds into a short countdown such as "2d 4h", "1h 05m" or "4m 09s".
export function formatCountdown(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const days = Math.floor(seconds / 86_400);
  const hours = Math.floor((seconds % 86_400) / 3_600);
  const minutes = Math.floor((seconds % 3_600) / 60);
  const rest = seconds % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${pad(minutes)}m`;
  return `${minutes}m ${pad(rest)}s`;
}

// "in 2 hours" / "3 minutes ago" style relative text, for review dates.
export function formatRelative(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "";
  const diffSeconds = (new Date(iso).getTime() - now.getTime()) / 1000;
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [["year", 31_536_000], ["month", 2_592_000], ["day", 86_400], ["hour", 3_600], ["minute", 60]];
  for (const [unit, size] of steps) {
    if (Math.abs(diffSeconds) >= size) return rtf.format(Math.round(diffSeconds / size), unit);
  }
  return "just now";
}
