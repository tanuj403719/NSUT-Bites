import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders } from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router";
import { OtpInput } from "@/components/authentication/OtpInput";
import { ErrorState } from "@/components/feedback/ErrorState";
import { shouldRetry } from "@/config/queryRetry";
import { AuthProvider } from "@/context/AuthContext";
import { RegisterPage } from "@/pages/RegisterPage";
import { apiClient } from "@/services/apiClient";
import { toApiError } from "@/utils/errors";
import { getSwiggyCooldownUntil, noteSwiggyCooldown, resetSwiggyCooldown } from "@/utils/swiggyCooldown";

// Builds an Axios error that looks like a real backend response.
function httpError(status: number, detail: unknown, headers: Record<string, string> = {}) {
  const config = { headers: new AxiosHeaders() } as never;
  return new AxiosError("failed", "ERR", config, {}, { status, statusText: "", data: { detail }, headers, config } as never);
}

const CHALLENGE = { challenge_id: "c".repeat(43), email: "new@example.com", expires_in: 600, resend_available_in: 60, resends_left: 4 };
const USER = {
  id: "u1", campus_id: "c1", full_name: "New Student", email: "new@example.com", role: "student",
  is_email_verified: true, is_campus_verified: false, is_active: true, created_at: "2026-12-22T10:00:00Z", updated_at: "2026-12-22T10:00:00Z",
};

// Renders the registration page inside the real auth provider, with a Home route to land on.
function renderRegister() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={["/register"]}>
          <Routes>
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/" element={<p>HOME PAGE</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

// Fills step 1 and asks for a code.
async function fillDetails(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Full name"), "New Student");
  await user.type(screen.getByLabelText("E-mail"), "new@example.com");
  await user.type(screen.getByLabelText("Password"), "a long enough password");
  await user.click(screen.getByRole("button", { name: "Send verification code" }));
}

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  resetSwiggyCooldown();
});
afterEach(() => {
  cleanup(); // this project runs Vitest without globals, so the screen is cleared here
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("OtpInput", () => {
  it("is one numeric one-time-code field that accepts pasted codes with spaces or dashes", async () => {
    const changes: string[] = [];
    const complete = vi.fn();
    const user = userEvent.setup();
    function Harness() {
      return <OtpInput id="otp" value={changes.at(-1) ?? ""} onChange={(value) => changes.push(value)} onComplete={complete} />;
    }
    render(<Harness />);
    const input = screen.getByRole("textbox");
    expect(input).toHaveAttribute("autocomplete", "one-time-code");
    expect(input).toHaveAttribute("inputmode", "numeric");
    await user.click(input);
    await user.paste("12 34-56");
    expect(changes.at(-1)).toBe("123456");
    expect(complete).toHaveBeenCalledWith("123456");
  });
});

describe("error mapping for sign-up and Swiggy rate limits", () => {
  it("keeps the Swiggy rate limit (429) apart from other cooldowns, with its wait", () => {
    const error = toApiError(httpError(429, { code: "SWIGGY_RATE_LIMITED", message: "Swiggy is limiting requests.", retry_after_seconds: 120 }, { "retry-after": "118" }));
    expect(error.kind).toBe("provider-rate-limited");
    expect(error.retryAfterSeconds).toBe(118);
    const noHeader = toApiError(httpError(429, { code: "SWIGGY_RATE_LIMITED", message: "x", retry_after_seconds: 45 }));
    expect(noHeader.retryAfterSeconds).toBe(45);
  });
  it("never shows email problems (503) as 'reconnect Swiggy'", () => {
    const error = toApiError(httpError(503, { code: "EMAIL_DELIVERY_FAILED", message: "We couldn't send the verification email." }));
    expect(error.kind).toBe("email-unavailable");
    expect(error.message).toContain("verification email");
    expect(toApiError(httpError(503, "Swiggy access is not authorized")).kind).toBe("swiggy-reconnect");
  });
  it("shows how many tries are left for a wrong code", () => {
    const error = toApiError(httpError(400, { code: "OTP_INCORRECT", message: "That code isn't right. 3 tries left.", attempts_left: 3 }));
    expect(error.message).toBe("That code isn't right. 3 tries left.");
  });
  it("never retries a rate-limited request automatically", () => {
    expect(shouldRetry(0, httpError(429, { code: "SWIGGY_RATE_LIMITED", message: "x" }))).toBe(false);
  });
});

describe("Swiggy cooldown", () => {
  it("is only ever extended, never shortened, and can be reset", () => {
    noteSwiggyCooldown(300);
    const first = getSwiggyCooldownUntil();
    noteSwiggyCooldown(10);
    expect(getSwiggyCooldownUntil()).toBe(first);
    resetSwiggyCooldown();
    expect(getSwiggyCooldownUntil()).toBe(0);
  });
  it("disables 'Try again' while the pause runs and shows the wait", () => {
    noteSwiggyCooldown(90);
    const retry = vi.fn();
    render(<ErrorState error={toApiError(httpError(429, { code: "SWIGGY_RATE_LIMITED", message: "x", retry_after_seconds: 90 }))} onRetry={retry} />);
    expect(screen.getByText("Swiggy asked us to slow down")).toBeInTheDocument();
    expect(screen.getByText(/You can try again in/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Waiting/ })).toBeDisabled();
    expect(screen.getByText(/doesn't say exactly when its limit resets/)).toBeInTheDocument();
  });
});

describe("two-step registration", () => {
  it("sends a code, verifies it, logs in and goes Home without storing the password or code", async () => {
    const post = vi.spyOn(apiClient, "post").mockImplementation(async (url: string) => {
      if (url === "/auth/register/start") return { data: CHALLENGE };
      if (url === "/auth/register/verify") return { data: { access_token: "jwt-token", token_type: "bearer", expires_in: 1800, user: USER } };
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup();
    renderRegister();
    await fillDetails(user);
    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText("new@example.com")).toBeInTheDocument();
    expect(screen.getByText(/Code expires in/)).toBeInTheDocument();
    expect(screen.getByText(/send a new code in/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Verification code")).toHaveFocus());

    await user.paste("482913");
    expect(await screen.findByText("HOME PAGE")).toBeInTheDocument();
    expect(post).toHaveBeenCalledWith("/auth/register/verify", { challenge_id: CHALLENGE.challenge_id, otp: "482913" });
    const stored = JSON.stringify({ ...sessionStorage }) + JSON.stringify({ ...localStorage });
    expect(stored).toContain("jwt-token");
    expect(stored).not.toContain("a long enough password");
    expect(stored).not.toContain("482913");
  });

  it("shows a wrong code with tries left, clears the boxes and stays on the code step", async () => {
    vi.spyOn(apiClient, "post").mockImplementation(async (url: string) => {
      if (url === "/auth/register/start") return { data: CHALLENGE };
      throw httpError(400, { code: "OTP_INCORRECT", message: "That code isn't right. 4 tries left.", attempts_left: 4 });
    });
    const user = userEvent.setup();
    renderRegister();
    await fillDetails(user);
    await screen.findByRole("heading", { name: "Check your email" });
    await user.click(screen.getByLabelText("Verification code"));
    await user.paste("111111");
    expect(await screen.findByText("That code isn't right. 4 tries left.")).toBeInTheDocument();
    expect(screen.getByLabelText("Verification code")).toHaveValue("");
    expect(screen.queryByText("HOME PAGE")).not.toBeInTheDocument();
  });

  it("offers Start again after too many wrong codes, and Change email returns to step 1", async () => {
    vi.spyOn(apiClient, "post").mockImplementation(async (url: string) => {
      if (url === "/auth/register/start") return { data: CHALLENGE };
      throw httpError(429, { code: "OTP_TOO_MANY_ATTEMPTS", message: "Too many wrong codes for this sign-up. Please start again." });
    });
    const user = userEvent.setup();
    renderRegister();
    await fillDetails(user);
    await screen.findByRole("heading", { name: "Check your email" });
    await user.click(screen.getByLabelText("Verification code"));
    await user.paste("999999");
    await user.click(await screen.findByRole("button", { name: "Start again" }));
    expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    expect(screen.getByLabelText("E-mail")).toHaveValue("new@example.com"); // details kept in memory only
  });

  it("explains a failed email delivery on step 1 and creates no session", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValue(httpError(503, { code: "EMAIL_DELIVERY_FAILED", message: "We couldn't send the verification email. Check the address and try again in a minute." }));
    const user = userEvent.setup();
    renderRegister();
    await fillDetails(user);
    expect(await screen.findByText(/couldn't send the verification email/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    expect(sessionStorage.length).toBe(0);
  });

  it("enables 'send a new code' after the resend countdown and restarts it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const post = vi.spyOn(apiClient, "post").mockImplementation(async (url: string) => {
      if (url === "/auth/register/start") return { data: { ...CHALLENGE, resend_available_in: 2 } };
      if (url === "/auth/register/resend") return { data: { ...CHALLENGE, resends_left: 3 } };
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderRegister();
    await fillDetails(user);
    await screen.findByRole("heading", { name: "Check your email" });
    await act(async () => { vi.advanceTimersByTime(3000); });
    await user.click(await screen.findByRole("button", { name: "send a new code" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/register/resend", { challenge_id: CHALLENGE.challenge_id }));
    expect(await screen.findByText(/send a new code in/)).toBeInTheDocument();
    vi.useRealTimers();
  });
});
