import { useState } from "react";
import { loginWithPasscode } from "../api.js";

export default function LoginGate({ onUnlocked }) {
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (event) => {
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
      <form className="card login-card" onSubmit={handleSubmit}>
        <h1 className="brand-title">AI Voice Studio</h1>
        <p className="brand-subtitle" style={{ marginBottom: "20px" }}>
          This studio is protected by a passcode. Enter your passcode to continue.
        </p>

        {error && (
          <div className="alert-banner" role="alert" style={{ marginBottom: "16px" }}>
            <span>{error}</span>
          </div>
        )}

        <div className="field-group">
          <label className="field-label-row" htmlFor="studio-passcode">
            <span>Studio Passcode</span>
          </label>
          <input
            id="studio-passcode"
            className="field-control"
            type="password"
            autoComplete="current-password"
            autoFocus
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
    </div>
  );
}
