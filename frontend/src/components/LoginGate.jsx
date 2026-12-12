import { useEffect, useRef, useState } from "react";
import { loginWithGoogleCredential, loginWithPasscode } from "../api.js";

const GOOGLE_GSI_SRC = "https://accounts.google.com/gsi/client";

function loadGoogleIdentityScript() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) {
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
  googleEnabled,
  googleClientId,
  passwordEnabled,
  onUnlocked,
}) {
  const [authMode, setAuthMode] = useState("signin"); // signin | signup
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isGoogleReady, setIsGoogleReady] = useState(false);
  const [error, setError] = useState("");
  const googleButtonRef = useRef(null);
  const onUnlockedRef = useRef(onUnlocked);
  onUnlockedRef.current = onUnlocked;

  const isEmbeddedIframe =
    typeof window !== "undefined" && window.self !== window.top;

  useEffect(() => {
    if (!googleEnabled || !googleClientId) {
      return;
    }

    let cancelled = false;
    setIsGoogleReady(false);

    loadGoogleIdentityScript()
      .then((googleObj) => {
        if (cancelled || !googleObj?.accounts?.id || !googleButtonRef.current) {
          return;
        }

        googleObj.accounts.id.initialize({
          client_id: googleClientId,
          ux_mode: "popup",
          callback: async (response) => {
            if (!response?.credential) {
              setError("Google Sign-In did not return a credential.");
              return;
            }
            setError("");
            setIsSubmitting(true);
            try {
              await loginWithGoogleCredential(response.credential);
              onUnlockedRef.current();
            } catch (err) {
              setError(
                err instanceof Error ? err.message : "Google Sign-In failed."
              );
            } finally {
              setIsSubmitting(false);
            }
          },
        });

        googleButtonRef.current.innerHTML = "";
        googleObj.accounts.id.renderButton(googleButtonRef.current, {
          type: "standard",
          theme: "filled_black",
          size: "large",
          text: authMode === "signup" ? "signup_with" : "signin_with",
          shape: "rectangular",
          width: 340,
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
  }, [googleEnabled, googleClientId, authMode]);

  const handlePasscodeSubmit = async (event) => {
    event.preventDefault();
    if (!password.trim()) {
      setError("Please enter the studio passcode.");
      return;
    }

    setError("");
    setIsSubmitting(true);
    try {
      await loginWithPasscode(password);
      setPassword("");
      onUnlocked();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Incorrect passcode.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const isSignUp = authMode === "signup";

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
            {googleEnabled
              ? isSignUp
                ? "Sign up with your Google account to start creating AI voiceovers."
                : "Sign in with Google to open your AI Voice Studio workspace."
              : "Enter your studio passcode to continue."}
          </p>

          {error && (
            <div className="alert-banner" role="alert" style={{ marginBottom: "18px" }}>
              <span>{error}</span>
            </div>
          )}

          {googleEnabled && (
            <div className="google-signin-section">
              <div ref={googleButtonRef} className="google-btn-container" />
              {!isGoogleReady && !error && (
                <p className="preview-note" style={{ textAlign: "center" }}>
                  Loading Google Sign-In...
                </p>
              )}
              {isSubmitting && (
                <p className="preview-note" style={{ textAlign: "center" }}>
                  Signing you in...
                </p>
              )}
              <p className="auth-trust-note">
                Fast, one-click authentication with Gmail — no passwords to remember.
              </p>
              {isEmbeddedIframe && (
                <p className="iframe-tip">
                  If the Google popup is blocked inside an embedded frame,{" "}
                  <a
                    href={window.location.href}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    open the direct studio URL in a new tab
                  </a>
                  .
                </p>
              )}
            </div>
          )}

          {googleEnabled && passwordEnabled && (
            <div className="auth-divider" role="separator">
              <span>or continue with passcode</span>
            </div>
          )}

          {passwordEnabled && (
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
                  autoFocus={!googleEnabled}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter passcode..."
                  disabled={isSubmitting}
                />
              </div>

              <button
                type="submit"
                className="primary-btn"
                disabled={isSubmitting || !password.trim()}
              >
                {isSubmitting ? (
                  <>
                    <span className="spinner" aria-hidden="true" />
                    Signing in...
                  </>
                ) : (
                  "Continue"
                )}
              </button>
            </form>
          )}

          {googleEnabled && (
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
            remain private to your signed-in account.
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
