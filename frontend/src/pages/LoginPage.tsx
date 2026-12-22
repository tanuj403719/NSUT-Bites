import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { AuthLayout } from "@/components/authentication/AuthLayout";
import { PasswordInput } from "@/components/authentication/PasswordInput";
import { Button } from "@/components/ui/Button";
import { FieldShell, TextInput } from "@/components/ui/Field";
import { useAuth } from "@/context/AuthContext";
import { toApiError } from "@/utils/errors";

// Returns a safe in-app path from ?next= (never an external URL).
function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

// The login screen.
export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ email?: string; password?: string; form?: string }>({});
  const [submitting, setSubmitting] = useState(false);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const reason = params.get("reason");

  // Checks the fields, logs in, and goes to where the student was heading.
  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found: typeof errors = {};
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = "Enter the e-mail you registered with.";
    if (!password) found.password = "Enter your password.";
    setErrors(found);
    if (found.email) return emailRef.current?.focus();
    if (found.password) return passwordRef.current?.focus();
    setSubmitting(true);
    try {
      await login(email, password);
      navigate(safeNext(params.get("next")), { replace: true });
    } catch (error) {
      const apiError = toApiError(error);
      setErrors({ form: apiError.status === 401 ? "That e-mail and password don't match an account." : apiError.message });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Log in to see what's worth ordering on campus."
      footer={<>New to NSUT Bites? <Link to={`/register${params.toString() ? `?${params}` : ""}`} className="font-semibold text-orange-ink underline underline-offset-4">Create an account</Link></>}
    >
      {reason === "expired" ? (
        <p role="status" className="mb-5 rounded-[var(--radius-control)] bg-amber-tint px-4 py-3 text-[0.9375rem] font-medium text-amber">Your session ended, so you were logged out. Please log in again.</p>
      ) : null}
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <FieldShell label="E-mail" error={errors.email}>
          {({ inputId, describedBy, invalid }) => (
            <TextInput ref={emailRef} id={inputId} type="email" name="email" autoComplete="email" inputMode="email" spellCheck={false} autoCapitalize="none" value={email} onChange={(e) => setEmail(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} placeholder="you@example.com" />
          )}
        </FieldShell>
        <FieldShell label="Password" error={errors.password}>
          {({ inputId, describedBy, invalid }) => (
            <PasswordInput ref={passwordRef} id={inputId} name="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} />
          )}
        </FieldShell>
        {errors.form ? <p role="alert" className="rounded-[var(--radius-control)] bg-red-tint px-4 py-3 text-[0.9375rem] font-medium text-red">{errors.form}</p> : null}
        <Button type="submit" size="lg" loading={submitting} loadingText="Logging in…" className="mt-1 w-full">Log in</Button>
      </form>
    </AuthLayout>
  );
}
