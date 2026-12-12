export default function UsageBar({ usage, onOpenUpgrade }) {
  if (!usage || !usage.daily_limit || usage.daily_limit <= 0) {
    return null;
  }

  const percent = Math.min(
    100,
    Math.round((usage.used_today / usage.daily_limit) * 100)
  );
  const toneClass =
    percent >= 100 ? "danger" : percent >= 80 ? "warning" : "normal";
  const isPro = usage.plan === "pro";

  return (
    <div className="usage-bar-card" aria-label="Daily character usage">
      <div className="usage-bar-left">
        <span className={`plan-badge ${isPro ? "pro" : "free"}`}>
          {isPro ? "PRO" : "FREE"}
        </span>
        <div className="usage-meter-wrap">
          <div className="usage-label-row">
            <span>
              <strong>{usage.used_today.toLocaleString()}</strong> /{" "}
              {usage.daily_limit.toLocaleString()} characters today
            </span>
            <span className="usage-remaining">
              {(usage.remaining_today ?? 0).toLocaleString()} left
            </span>
          </div>
          <div className="usage-track" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
            <div
              className={`usage-fill ${toneClass}`}
              style={{ width: `${percent}%` }}
            />
          </div>
        </div>
      </div>

      {!isPro && (
        <button
          type="button"
          className="upgrade-btn"
          onClick={onOpenUpgrade}
        >
          Upgrade to Pro
        </button>
      )}
    </div>
  );
}
