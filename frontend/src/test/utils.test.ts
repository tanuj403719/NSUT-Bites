import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";
import { toApiError } from "@/utils/errors";
import { formatPaise, formatProviderValue, rupeesInputToPaise } from "@/utils/money";
import { formatCountdown, formatWindow, kolkataInputValue, kolkataLocalInputToIso } from "@/utils/time";

// Builds an Axios error that looks like a real backend response.
function httpError(status: number, detail: unknown, headers: Record<string, string> = {}) {
  const config = { headers: new AxiosHeaders() } as never;
  return new AxiosError("failed", "ERR", config, {}, { status, statusText: "", data: { detail }, headers, config } as never);
}

describe("money", () => {
  it("formats integer paise as rupees", () => {
    expect(formatPaise(8900)).toBe("₹89");
    expect(formatPaise(8950)).toBe("₹89.50");
    expect(formatPaise(123456)).toBe("₹1,234.56");
    expect(formatPaise(null)).toBe("—");
  });
  it("turns typed rupees into exact paise without float errors", () => {
    expect(rupeesInputToPaise("89")).toBe(8900);
    expect(rupeesInputToPaise("89.5")).toBe(8950);
    expect(rupeesInputToPaise("0.29")).toBe(29);
    expect(rupeesInputToPaise("1.234")).toBeNull();
    expect(rupeesInputToPaise("-5")).toBeNull();
    expect(rupeesInputToPaise("abc")).toBeNull();
  });
  it("never converts Swiggy values with an unconfirmed unit", () => {
    expect(formatProviderValue(24900)).toBe("24,900");
    expect(formatProviderValue("₹249")).toBe("₹249");
  });
});

describe("time (always Asia/Kolkata)", () => {
  it("sends datetime-local values as +05:30", () => {
    expect(kolkataLocalInputToIso("2026-12-22T15:10")).toBe("2026-12-22T15:10:00+05:30");
    expect(kolkataLocalInputToIso("")).toBeNull();
  });
  it("shows UTC times in India time", () => {
    // 07:30 UTC = 1:00 pm IST; 08:00 UTC = 1:30 pm IST.
    expect(formatWindow("2026-12-23T07:30:00Z", "2026-12-23T08:00:00Z")).toMatch(/1:00\s?pm – 1:30\s?pm/i);
  });
  it("builds datetime-local defaults in India time", () => {
    expect(kolkataInputValue(0, new Date("2026-12-22T09:40:00Z"))).toBe("2026-12-22T15:10");
  });
  it("formats countdowns", () => {
    expect(formatCountdown(249)).toBe("4m 09s");
    expect(formatCountdown(3900)).toBe("1h 05m");
    expect(formatCountdown(2 * 86400 + 3600)).toBe("2d 1h");
    expect(formatCountdown(-5)).toBe("0m 00s");
  });
});

describe("error mapping", () => {
  it("maps an expired session", () => {
    expect(toApiError(httpError(401, "Could not validate credentials")).kind).toBe("expired-session");
  });
  it("maps a missing Swiggy connection to a friendly message", () => {
    const error = toApiError(httpError(403, { code: "SWIGGY_CONNECTION_REQUIRED", message: "call POST /api/v1/swiggy/connect" }));
    expect(error.kind).toBe("swiggy-not-connected");
    expect(error.message).not.toContain("POST");
  });
  it("reads the verification cooldown from Retry-After", () => {
    const error = toApiError(httpError(429, { code: "VERIFICATION_COOLDOWN", message: "Please wait." }, { "retry-after": "90" }));
    expect(error.kind).toBe("cooldown");
    expect(error.retryAfterSeconds).toBe(90);
  });
  it("maps booking conflicts and validation lists", () => {
    expect(toApiError(httpError(409, { code: "CAMPUS_DROP_FULL", message: "x" })).message).toBe("This Campus Drop is full.");
    const validation = toApiError(httpError(422, [{ loc: ["body", "quantity"], msg: "Input should be less than or equal to 10" }]));
    expect(validation.kind).toBe("validation");
    expect(validation.message).toContain("quantity");
  });
  it("maps network failures and provider timeouts", () => {
    expect(toApiError(new AxiosError("Network Error", "ERR_NETWORK")).kind).toBe("network");
    expect(toApiError(httpError(504, "Swiggy did not respond in time")).kind).toBe("provider-timeout");
  });
});
