import { useEffect, useRef, useState } from "react";
import {
  loginWithEmail,
  loginWithGoogleAccessToken,
  loginWithPasscode,
  registerWithEmail,
} from "../api.js";

const GOOGLE_GSI_SRC = "https://accounts.google.com/gsi/client";

function loadGoogleIdentityScript() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) {
      resolve(window.google);
      return;
    }

    const existing = document.querySelector(`script[src="${GOOGLE_GSI_SRC}"]`);
    if (existing) {
      existing.addEventListener("load", () => resolve(window.google), { once: true });
      existing.addEventListener(
        "error",
        () => reject(new Error("Could not load Google Sign-In script.")),
        { once: true }
      );
      return;
    }

    const script = document.createElement("script");
    script.src = GOOGLE_GSI_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => resolve(window.google);
    script.onerror = () =>
      reject(
        new Error(
          "Could not load Google Sign-In script. Check your internet connection."
        )
      );
    document.head.appendChild(script);
  });
}

function BrandWaveformIcon() {
  return (
    <svg
      width="26"
      height="26"
      viewBox="0 0 26 26"
      fill="none"
      aria-hidden="true"
      className="auth-brand-icon"
    >
      <rect width="26" height="26" rx="7" fill="url(#avs-grad)" />
      <rect x="6" y="10" width="2.4" height="6" rx="1.2" fill="#04130e" />
      <rect x="10.2" y="6.5" width="2.4" height="13" rx="1.2" fill="#04130e" />
      <rect x="14.4" y="8.5" width="2.4" height="9" rx="1.2" fill="#04130e" />
      <rect x="18.6" y="11" width="2.4" height="4" rx="1.2" fill="#04130e" />
      <defs>
        <linearGradient id="avs-grad" x1="0" y1="0" x2="26" y2="26">
          <stop stopColor="#34d399" />
          <stop offset="1" stopColor="#0ea5e9" />
        </linearGradient>
      </defs>
    </svg>
  );
}

function GoogleLogoIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

const SHOWCASE_FEATURES = [
  {
    title: "Multi-Speaker Dialogue Studio",
    description:
      "Assign distinct AI voices and speeds to every character and export one seamless audio track.",
  },
  {
    title: "41 Voices Across 7 Languages",
    description:
      "English (US & UK), Spanish, French, Hindi, Italian, and Portuguese with instant voice previews.",
  },
  {
    title: "Long Scripts & Private Workspace",
    description:
      "Paste or import .txt scripts up to 25,000 characters with private history tied to your account.",
  },
];

export default function LoginGate({
  emailAuthEnabled,
  googleEnabled,
  googleClientId,
  passwordEnabled,
  onUnlocked,
}) {
  const [authMode, setAuthMode] = useState("signin"); // signin | signup
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [studioPasscode, setStudioPasscode] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isGoogleLoading, setIsGoogleLoading] = useState(false);
  const [isGoogleReady, setIsGoogleReady] = useState(false);
  const [error, setError] = useState("");

  const tokenClientRef = useRef(null);
  const onUnlockedRef = useRef(onUnlocked);
  onUnlockedRef.current = onUnlocked;

  useEffect(() => {
    if (!googleEnabled || !googleClientId) {
      return;
    }

    let cancelled = false;
    setIsGoogleReady(false);

    loadGoogleIdentityScript()
      .then((googleObj) => {
        if (cancelled || !googleObj?.accounts?.oauth2) {
          return;
        }

        tokenClientRef.current = googleObj.accounts.oauth2.initTokenClient({
          client_id: googleClientId,
          scope: "openid email profile",
          callback: async (tokenResponse) => {
            if (tokenResponse?.error) {
              setIsGoogleLoading(false);
              if (tokenResponse.error !== "popup_closed_by_user") {
                setError("Google Sign-In was cancelled or blocked. Please try again.");
              }
              return;
            }
            if (!tokenResponse?.access_token) {
              setIsGoogleLoading(false);
              setError("Google Sign-In did not return an access token.");
              return;
            }

            setError("");
            setIsGoogleLoading(true);
            try {
              await loginWithGoogleAccessToken(tokenResponse.access_token);
              onUnlockedRef.current();
            } catch (err) {
              setError(
                err instanceof Error ? err.message : "Google Sign-In failed."
              );
            } finally {
              setIsGoogleLoading(false);
            }
          },
          error_callback: () => {
            setIsGoogleLoading(false);
            setError(
              "Google Sign-In popup was blocked or closed. Allow popups or sign in with email & password below."
            );
          },
        });
        setIsGoogleReady(true);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Failed to initialize Google Sign-In."
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [googleEnabled, googleClientId]);

  const handleGoogleButtonClick = () => {
    if (!tokenClientRef.current) {
      setError("Google Sign-In is still loading. Please try again in a second.");
      return;
    }
    setError("");
    setIsGoogleLoading(true);
    tokenClientRef.current.requestAccessToken({ prompt: "select_account" });
  };

  const handleEmailSubmit = async (event) => {
    event.preventDefault();
    const cleanedEmail = email.trim();
    if (!cleanedEmail) {
      setError("Please enter your email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }
    if (authMode === "signup" && password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    setError("");
    setIsSubmitting(true);
    try {
      if (authMode === "signup") {
        await registerWithEmail({
          name: name.trim(),
          email: cleanedEmail,
          password,
        });
      } else {
        await loginWithEmail({
          email: cleanedEmail,
          password,
        });
      }
      setPassword("");
      onUnlocked();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : authMode === "signup"
            ? "Could not create account."
            : "Invalid email or password."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handlePasscodeSubmit = async (event) => {
    event.preventDefault();
    if (!studioPasscode.trim()) {
      setError("Please enter the studio passcode.");
      return;
    }

    setError("");
    setIsSubmitting(true);
    try {
      await loginWithPasscode(studioPasscode);
      setStudioPasscode("");
      onUnlocked();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Incorrect passcode.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const isSignUp = authMode === "signup";
  const busy = isSubmitting || isGoogleLoading;

  return (
    <div className="auth-split-shell">
      <main className="auth-left-pane">
        <div className="auth-panel">
          <div className="auth-brand-row">
            <BrandWaveformIcon />
            <span className="auth-brand-name">AI Voice Studio</span>
          </div>

          <h1 className="auth-heading">
            {isSignUp ? "Create an account" : "Welcome back"}
          </h1>
          <p className="auth-subheading">
            {isSignUp
              ? "Start generating studio-quality AI voiceovers in seconds."
              : "Sign in to your AI Voice Studio workspace."}
          </p>

          {error && (
            <div className="alert-banner" role="alert" style={{ marginBottom: "18px" }}>
              <span>{error}</span>
            </div>
          )}

          {googleEnabled && (
            <button
              type="button"
              className="google-custom-btn"
              onClick={handleGoogleButtonClick}
              disabled={busy || !isGoogleReady}
            >
              {isGoogleLoading ? (
                <>
                  <span className="spinner" aria-hidden="true" />
                  Connecting to Google...
                </>
              ) : (
                <>
                  <GoogleLogoIcon />
                  <span>
                    {isSignUp ? "Sign up with Google" : "Continue with Google"}
                  </span>
                </>
              )}
            </button>
          )}

          {googleEnabled && emailAuthEnabled && (
            <div className="auth-divider" role="separator">
              <span>or</span>
            </div>
          )}

          {emailAuthEnabled && (
            <form onSubmit={handleEmailSubmit}>
              {isSignUp && (
                <div className="field-group">
                  <label className="field-label-row" htmlFor="auth-name">
                    <span>Full Name</span>
                  </label>
                  <input
                    id="auth-name"
                    className="field-control"
                    type="text"
                    autoComplete="name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Your name"
                    disabled={busy}
                  />
                </div>
              )}

              <div className="field-group">
                <label className="field-label-row" htmlFor="auth-email">
                  <span>Email</span>
                </label>
                <input
                  id="auth-email"
                  className="field-control"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@gmail.com"
                  disabled={busy}
                  required
                />
              </div>

              <div className="field-group">
                <label className="field-label-row" htmlFor="auth-password">
                  <span>Password</span>
                  <button
                    type="button"
                    className="password-toggle-btn"
                    onClick={() => setShowPassword((prev) => !prev)}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </label>
                <input
                  id="auth-password"
                  className="field-control"
                  type={showPassword ? "text" : "password"}
                  autoComplete={isSignUp ? "new-password" : "current-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={isSignUp ? "At least 8 characters" : "Enter your password"}
                  disabled={busy}
                  required
                />
              </div>

              <button
                type="submit"
                className="primary-btn"
                disabled={busy || !email.trim() || !password}
              >
                {isSubmitting ? (
                  <>
                    <span className="spinner" aria-hidden="true" />
                    {isSignUp ? "Creating account..." : "Signing in..."}
                  </>
                ) : isSignUp ? (
                  "Sign up"
                ) : (
                  "Sign in"
                )}
              </button>
            </form>
          )}

          {passwordEnabled && !emailAuthEnabled && (
            <form onSubmit={handlePasscodeSubmit}>
              <div className="field-group">
                <label className="field-label-row" htmlFor="studio-passcode">
                  <span>Studio Passcode</span>
                </label>
                <input
                  id="studio-passcode"
                  className="field-control"
                  type="password"
                  autoComplete="current-password"
                  value={studioPasscode}
                  onChange={(e) => setStudioPasscode(e.target.value)}
                  placeholder="Enter passcode..."
                  disabled={busy}
                />
              </div>

              <button
                type="submit"
                className="primary-btn"
                disabled={busy || !studioPasscode.trim()}
              >
                {isSubmitting ? "Signing in..." : "Continue"}
              </button>
            </form>
          )}

          {(emailAuthEnabled || googleEnabled) && (
            <div className="auth-switch-row">
              <span>
                {isSignUp ? "Already have an account?" : "Don't have an account?"}
              </span>
              <button
                type="button"
                className="auth-link-btn"
                onClick={() => {
                  setError("");
                  setAuthMode(isSignUp ? "signin" : "signup");
                }}
              >
                {isSignUp ? "Sign in" : "Sign up"}
              </button>
            </div>
          )}

          <p className="auth-legal-note">
            Voice synthesis powered by Kokoro-82M (Apache-2.0). Your scripts and audio
            remain private to your account.
          </p>
        </div>
      </main>

      <aside className="auth-right-pane" aria-label="AI Voice Studio highlights">
        <div className="auth-showcase-inner">
          <span className="auth-showcase-badge">
            41 Voices · 7 Languages · Free to Start
          </span>

          <h2 className="auth-showcase-title">
            Studio-grade AI voices for every script and story.
          </h2>
          <p className="auth-showcase-lead">
            Turn articles, dialogues, and narration scripts into crisp, natural audio
            straight from your browser.
          </p>

          <div className="auth-wave-bars" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>

          <div className="auth-feature-stack">
            {SHOWCASE_FEATURES.map((item) => (
              <div key={item.title} className="auth-feature-card">
                <div className="auth-feature-title">{item.title}</div>
                <div className="auth-feature-desc">{item.description}</div>
              </div>
            ))}
          </div>
        </div>
      </aside>
    </div>
  );
}
