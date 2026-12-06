import { FormEvent, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { ApiError, apiFetch } from "../api";
import type { User } from "../types";

interface AuthPageProps {
  onAuthenticated: (user: User) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [requiresTotp, setRequiresTotp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSignIn(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (requiresTotp) {
        const res = await apiFetch<{ user: User }>("/auth/totp", {
          method: "POST",
          body: JSON.stringify({ code: totpCode }),
        });
        onAuthenticated(res.user);
      } else {
        const res = await apiFetch<{ requires_totp: boolean; user: User }>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        if (res.requires_totp) {
          setRequiresTotp(true);
        } else {
          onAuthenticated(res.user);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in");
    } finally {
      setLoading(false);
    }
  }

  async function handleSignUp() {
    setError(null);
    if (password.length < 12) {
      setError("Password must be at least 12 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ user: User }>("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to create account");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-hero">
        <div className="auth-hero-brand">
          <ShieldCheck size={24} color="#00B8A9" />
          TrustVault
        </div>
        <h1>
          Secure access
          <span>starts here</span>
        </h1>
        <p>
          Access your encrypted documents and collaborate with confidence. Share securely, revoke
          instantly, and prove every action.
        </p>
      </div>

      <div className="auth-card">
        <h2>Welcome to TrustVault</h2>
        <p className="auth-card-sub">
          {requiresTotp ? "Enter your authenticator code to finish admin sign-in" : "Sign in or create your account"}
        </p>

        {error && <div className="alert-error" role="alert">{error}</div>}

        <form onSubmit={handleSignIn}>
          {!requiresTotp ? (
            <>
              <div className="field-group">
                <label className="field-label" htmlFor="auth-email">
                  Email
                </label>
                <input
                  id="auth-email"
                  className="field-input"
                  type="email"
                  autoComplete="email"
                  placeholder="Enter your email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="auth-password">
                  Password
                </label>
                <input
                  id="auth-password"
                  className="field-input"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Enter your password (min 12 characters)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
            </>
          ) : (
            <div className="field-group">
              <label className="field-label" htmlFor="auth-totp">
                Authenticator TOTP Code
              </label>
              <input
                id="auth-totp"
                className="field-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="6-digit verification code"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                required
              />
            </div>
          )}

          <div className="auth-actions">
            <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
              {loading ? "Verifying..." : requiresTotp ? "Verify Code" : "Sign In"}
            </button>
            {!requiresTotp && (
              <button
                type="button"
                className="btn btn-outline-teal btn-full"
                onClick={handleSignUp}
                disabled={loading}
              >
                Sign Up
              </button>
            )}
          </div>
        </form>

        <div className="auth-security-note">
          All documents and actions undergo strict server-side verification to ensure security.
        </div>
      </div>
    </div>
  );
}
