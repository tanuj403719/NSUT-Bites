import { MapPin } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { AuthLayout } from "@/components/authentication/AuthLayout";
import { PasswordInput } from "@/components/authentication/PasswordInput";
import { Button } from "@/components/ui/Button";
import { FieldShell, TextInput } from "@/components/ui/Field";
import { env } from "@/config/env";
import { useAuth } from "@/context/AuthContext";
import { LIMITS } from "@/types/api";
import { toApiError } from "@/utils/errors";

type RegisterErrors = { fullName?: string; email?: string; password?: string; form?: string };

// The registration screen (always for the configured campus; campus membership is not verified).
export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<RegisterErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const refs = { fullName: useRef<HTMLInputElement>(null), email: useRef<HTMLInputElement>(null), password: useRef<HTMLInputElement>(null) };

  // Checks the fields with the backend's own limits, registers, logs in and opens Home.
  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found: RegisterErrors = {};
    if (!fullName.trim()) found.fullName = "Enter your name.";
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = "Enter a valid e-mail address.";
    if (password.length < LIMITS.passwordMin) found.password = `Use at least ${LIMITS.passwordMin} characters (${password.length} so far).`;
    setErrors(found);
    const firstInvalid = (["fullName", "email", "password"] as const).find((key) => found[key]);
    if (firstInvalid) return refs[firstInvalid].current?.focus();
    setSubmitting(true);
    try {
      await register(fullName, email, password);
      navigate("/", { replace: true });
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.status === 409) setErrors({ email: "This e-mail already has an account. Log in instead." });
      else setErrors({ form: apiError.message });
    } finally {
      setSubmitting(false);
    }
  }

  const remaining = Math.max(0, LIMITS.passwordMin - password.length);
  return (
    <AuthLayout
      title="Create your account"
      subtitle="Join NSUT Bites to share real campus food finds and join Campus Drops."
      footer={<>Already have an account? <Link to="/login" className="font-semibold text-orange-ink underline underline-offset-4">Log in</Link></>}
    >
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <FieldShell label="Full name" error={errors.fullName}>
          {({ inputId, describedBy, invalid }) => (
            <TextInput ref={refs.fullName} id={inputId} name="name" autoComplete="name" maxLength={LIMITS.fullNameMax} value={fullName} onChange={(e) => setFullName(e.target.value)} aria-describedby={describedBy} aria-invalid={invalid} />
          )}
        </FieldShell>
        <FieldShell label="E-mail" error={errors.email}>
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
          <p><span className="font-semibold text-ink">Campus: {env.campusLabel}.</span> NSUT Bites doesn't check student IDs, so your campus is not verified.</p>
        </div>
        {errors.form ? <p role="alert" className="rounded-[var(--radius-control)] bg-red-tint px-4 py-3 text-[0.9375rem] font-medium text-red">{errors.form}</p> : null}
        <Button type="submit" size="lg" loading={submitting} loadingText="Creating account…" className="mt-1 w-full">Create account</Button>
      </form>
    </AuthLayout>
  );
}
