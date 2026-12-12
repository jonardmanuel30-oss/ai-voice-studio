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
      reject(new Error("Could not load Google Sign-In script. Check your internet connection."));
    document.head.appendChild(script);
  });
}

export default function LoginGate({
  googleEnabled,
  googleClientId,
  passwordEnabled,
  onUnlocked,
}) {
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
          text: "signin_with",
          shape: "rectangular",
          width: 320,
        });
        setIsGoogleReady(true);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Failed to initialize Google Sign-In."
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [googleEnabled, googleClientId]);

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

  return (
    <div className="login-shell">
      <div className="card login-card">
        <h1 className="brand-title">AI Voice Studio</h1>
        <p className="brand-subtitle" style={{ marginBottom: "20px" }}>
          {googleEnabled
            ? "Sign in with your authorized Gmail account to continue."
            : "This studio is protected by a passcode. Enter your passcode to continue."}
        </p>

        {error && (
          <div className="alert-banner" role="alert" style={{ marginBottom: "16px" }}>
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
                Verifying Google account...
              </p>
            )}
            {isEmbeddedIframe && (
              <p className="iframe-tip">
                Running inside an embedded frame? If the Google popup is blocked,{" "}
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
            <span>or</span>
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
                  Unlocking...
                </>
              ) : (
                "Unlock Studio"
              )}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
