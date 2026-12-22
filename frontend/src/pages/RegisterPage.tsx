import { MailCheck, MapPin } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import { AuthLayout } from "@/components/authentication/AuthLayout";
import { OTP_LENGTH, OtpInput } from "@/components/authentication/OtpInput";
import { PasswordInput } from "@/components/authentication/PasswordInput";
import { Button } from "@/components/ui/Button";
import { FieldShell, TextInput } from "@/components/ui/Field";
import { env } from "@/config/env";
import { useAuth } from "@/context/AuthContext";
import { useCountdown } from "@/hooks/useCountdown";
import { LIMITS, type RegisterChallengeResponse } from "@/types/api";
import { toApiError } from "@/utils/errors";
import { formatCountdown } from "@/utils/time";

type DetailErrors = { fullName?: string; email?: string; password?: string; form?: string };

// What the code step knows about the current sign-up. Times are absolute (epoch ms) so countdowns stay right.
interface Challenge {
  id: string;
  email: string;
  expiresAt: number;
  resendAt: number;
  resendsLeft: number;
}

// Reason codes after which this sign-up can't continue: the student has to start again.
const DEAD_END_CODES = new Set(["OTP_TOO_MANY_ATTEMPTS", "OTP_CHALLENGE_INVALID", "EMAIL_ALREADY_REGISTERED"]);

// Turns a challenge answer from the backend into absolute times.
function toChallenge(answer: RegisterChallengeResponse): Challenge {
  const now = Date.now();
  return {
    id: answer.challenge_id,
    email: answer.email,
    expiresAt: now + answer.expires_in * 1000,
    resendAt: now + answer.resend_available_in * 1000,
    resendsLeft: answer.resends_left,
  };
}

// Two-step sign-up: (1) name, email, password, campus -> a code is emailed; (2) the six-digit code.
// The account exists only after step 2. The password and the code live only in this page's memory:
// never in localStorage or sessionStorage.
export function RegisterPage() {
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  return challenge ? (
    <CodeStep challenge={challenge} onChallenge={setChallenge} onChangeEmail={() => setChallenge(null)} />
  ) : (
    <DetailsStep
      fullName={fullName} setFullName={setFullName}
      email={email} setEmail={setEmail}
      password={password} setPassword={setPassword}
      onStarted={(answer) => setChallenge(toChallenge(answer))}
    />
  );
}

interface DetailsStepProps {
  fullName: string; setFullName: (value: string) => void;
  email: string; setEmail: (value: string) => void;
  password: string; setPassword: (value: string) => void;
  onStarted: (answer: RegisterChallengeResponse) => void;
}

// Step 1: the account details. Checks them with the backend's own limits, then asks for a code by email.
function DetailsStep({ fullName, setFullName, email, setEmail, password, setPassword, onStarted }: DetailsStepProps) {
  const { startRegistration } = useAuth();
  const [errors, setErrors] = useState<DetailErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const refs = { fullName: useRef<HTMLInputElement>(null), email: useRef<HTMLInputElement>(null), password: useRef<HTMLInputElement>(null) };

  // Validates the fields, then starts the sign-up (no account is created yet).
  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found: DetailErrors = {};
    if (!fullName.trim()) found.fullName = "Enter your name.";
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = "Enter a valid e-mail address.";
    if (password.length < LIMITS.passwordMin) found.password = `Use at least ${LIMITS.passwordMin} characters (${password.length} so far).`;
    setErrors(found);
    const firstInvalid = (["fullName", "email", "password"] as const).find((key) => found[key]);
    if (firstInvalid) return refs[firstInvalid].current?.focus();
    setSubmitting(true);
    try {
      onStarted(await startRegistration(fullName, email, password));
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.kind === "validation" && /email/i.test(apiError.message)) {
        setErrors({ email: "Enter a valid e-mail address." });
        refs.email.current?.focus();
      } else {
        setErrors({ form: apiError.message });
      }
    } finally {
      setSubmitting(false);
    }
  }

  const remaining = Math.max(0, LIMITS.passwordMin - password.length);
  return (
    <AuthLayout
      title="Create your account"
      subtitle="Find dishes classmates actually re-order, and split delivery on Campus Drops."
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-orange-ink underline underline-offset-4">Log in</Link></>}
    >
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <FieldShell label="Full name" error={errors.fullName}>
          {({ inputId, describedBy, invalid }) => (
            <TextInput ref={refs.fullName} id={inputId} name="name" autoComplete="name" maxLength={LIMITS.fullNameMax} value={fullName} onChange={(e) => setFullName(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} />
          )}
        </FieldShell>
        <FieldShell label="E-mail" error={errors.email} hint="We'll send a 6-digit code here to confirm it's yours.">
          {({ inputId, describedBy, invalid }) => (
            <TextInput ref={refs.email} id={inputId} type="email" name="email" autoComplete="email" inputMode="email" spellCheck={false} autoCapitalize="none" value={email} onChange={(e) => setEmail(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} placeholder="you@example.com" />
          )}
        </FieldShell>
        <FieldShell label="Password" error={errors.password} hint={remaining > 0 ? `At least ${LIMITS.passwordMin} characters — a short sentence works well. ${remaining} to go.` : "Good length."}>
          {({ inputId, describedBy, invalid }) => (
            <PasswordInput ref={refs.password} id={inputId} name="new-password" autoComplete="new-password" maxLength={LIMITS.passwordMax} value={password} onChange={(e) => setPassword(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} />
          )}
        </FieldShell>
        <div className="flex items-start gap-3 rounded-[var(--radius-control)] bg-kraft px-4 py-3 text-sm text-ink-2">
          <MapPin className="mt-0.5 size-4 shrink-0 text-ink" aria-hidden />
          <p><span className="font-semibold text-ink">Campus: {env.campusLabel}.</span> Your email gets verified; your campus doesn't (NSUT Bites doesn't check student IDs).</p>
        </div>
        {errors.form ? <p role="alert" className="rounded-[var(--radius-control)] bg-red-tint px-4 py-3 text-[0.9375rem] font-medium text-red">{errors.form}</p> : null}
        <Button type="submit" size="lg" loading={submitting} loadingText="Sending code…" className="mt-1 w-full">Send verification code</Button>
      </form>
    </AuthLayout>
  );
}

// Step 2: the emailed code, with expiry and resend countdowns, and a way back to change the email.
function CodeStep({ challenge, onChallenge, onChangeEmail }: { challenge: Challenge; onChallenge: (next: Challenge) => void; onChangeEmail: () => void }) {
  const { completeRegistration, resendRegistrationCode } = useAuth();
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [deadEnd, setDeadEnd] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const expiresIn = useCountdown(new Date(challenge.expiresAt).toISOString()) ?? 0;
  const resendIn = useCountdown(new Date(challenge.resendAt).toISOString()) ?? 0;
  const expired = expiresIn <= 0;

  // Sends the code. On success the account exists and the student is logged in: go to Home.
  async function verify(value: string) {
    if (verifying || deadEnd || value.length !== OTP_LENGTH) return;
    setVerifying(true);
    setError(null);
    try {
      await completeRegistration(challenge.id, value);
      toast.success("Email verified. Welcome to NSUT Bites!");
      navigate("/", { replace: true });
    } catch (caught) {
      const apiError = toApiError(caught);
      setError(apiError.message);
      if (apiError.code && DEAD_END_CODES.has(apiError.code)) setDeadEnd(true);
      setCode("");
      setVerifying(false);
      inputRef.current?.focus();
    }
  }

  // Asks for a new code (the old one stops working) and restarts both countdowns.
  async function resend() {
    setResending(true);
    setError(null);
    try {
      onChallenge(toChallenge(await resendRegistrationCode(challenge.id)));
      setCode("");
      toast.success(`New code sent to ${challenge.email}.`);
      inputRef.current?.focus();
    } catch (caught) {
      const apiError = toApiError(caught);
      setError(apiError.message);
      if (apiError.code === "OTP_RESEND_COOLDOWN" && apiError.retryAfterSeconds) {
        onChallenge({ ...challenge, resendAt: Date.now() + apiError.retryAfterSeconds * 1000 });
      }
      if (apiError.code && DEAD_END_CODES.has(apiError.code)) setDeadEnd(true);
    } finally {
      setResending(false);
    }
  }

  // Submits the form (Enter key or the button).
  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (code.length !== OTP_LENGTH) {
      setError(`Enter all ${OTP_LENGTH} digits from the email.`);
      inputRef.current?.focus();
      return;
    }
    void verify(code);
  }

  const canResend = !deadEnd && challenge.resendsLeft > 0 && resendIn <= 0;
  return (
    <AuthLayout
      title="Check your email"
      subtitle={<>We sent a 6-digit code to <span className="font-semibold text-ink">{challenge.email}</span>. <Button type="button" variant="link" onClick={onChangeEmail}>Change email</Button></>}
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-orange-ink underline underline-offset-4">Log in</Link></>}
    >
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-5">
        <FieldShell label="Verification code" error={error} hint={deadEnd ? undefined : expired ? undefined : <span className="tabular-nums">Code expires in {formatCountdown(expiresIn)}.</span>}>
          {({ inputId, describedBy, invalid }) => (
            <OtpInput ref={inputRef} id={inputId} value={code} onChange={setCode} onComplete={(value) => void verify(value)} describedBy={describedBy} invalid={invalid} disabled={verifying || deadEnd} autoFocus />
          )}
        </FieldShell>

        {expired && !deadEnd ? (
          <p role="status" className="rounded-[var(--radius-control)] bg-amber-tint px-4 py-3 text-[0.9375rem] font-medium text-amber">This code has expired. Send a new code to continue.</p>
        ) : null}

        {deadEnd ? (
          <Button type="button" size="lg" className="w-full" onClick={onChangeEmail}>Start again</Button>
        ) : (
          <Button type="submit" size="lg" loading={verifying} loadingText="Verifying…" disabled={expired} className="w-full">Verify and create account</Button>
        )}

        {!deadEnd ? (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.9375rem] text-ink-2">
            <MailCheck className="size-4 shrink-0 text-ink-2" aria-hidden />
            <span>Didn't get it? Check spam, or</span>
            {challenge.resendsLeft <= 0 ? (
              <span className="font-medium">no more codes for this sign-up. <Button type="button" variant="link" onClick={onChangeEmail}>Start again</Button></span>
            ) : canResend ? (
              <Button type="button" variant="link" loading={resending} loadingText="Sending…" onClick={() => void resend()}>send a new code</Button>
            ) : (
              <span className="tabular-nums" aria-live="off">send a new code in {formatCountdown(resendIn)}</span>
            )}
          </div>
        ) : null}
      </form>
    </AuthLayout>
  );
}
