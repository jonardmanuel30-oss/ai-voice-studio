function BrandIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 26 26" fill="none" aria-hidden="true">
      <rect width="26" height="26" rx="7" fill="url(#sb-grad)" />
      <rect x="6" y="10" width="2.4" height="6" rx="1.2" fill="#04130e" />
      <rect x="10.2" y="6.5" width="2.4" height="13" rx="1.2" fill="#04130e" />
      <rect x="14.4" y="8.5" width="2.4" height="9" rx="1.2" fill="#04130e" />
      <rect x="18.6" y="11" width="2.4" height="4" rx="1.2" fill="#04130e" />
      <defs>
        <linearGradient id="sb-grad" x1="0" y1="0" x2="26" y2="26">
          <stop stopColor="#34d399" />
          <stop offset="1" stopColor="#0ea5e9" />
        </linearGradient>
      </defs>
    </svg>
  );
}

const STUDIO_ROOMS = [
  {
    id: "creator",
    label: "Creator Studio",
    hint: "Voiceovers & .srt captions",
  },
  {
    id: "language",
    label: "Language Lab",
    hint: "7 languages & learner pace",
  },
  {
    id: "dialogue",
    label: "Dialogue & Game",
    hint: "Multi-speaker & ZIP pack",
  },
];

export default function Sidebar({
  activeRoom,
  onSelectRoom,
  historyCount,
  usage,
  onOpenUpgrade,
  authEnabled,
  currentUser,
  onLogout,
}) {
  const hasLimit = Boolean(usage && usage.daily_limit > 0);
  const percent = hasLimit
    ? Math.min(100, Math.round((usage.used_today / usage.daily_limit) * 100))
    : 0;
  const toneClass =
    percent >= 100 ? "danger" : percent >= 80 ? "warning" : "normal";
  const isPro = usage?.plan === "pro";

  return (
    <aside className="sidebar" aria-label="Studio navigation">
      <div className="sidebar-top">
        <div className="sidebar-brand">
          <BrandIcon />
          <span>AI Voice Studio</span>
        </div>

        <nav className="sidebar-nav">
          <div className="sidebar-section-label">Studio Rooms</div>
          {STUDIO_ROOMS.map((room) => (
            <button
              key={room.id}
              type="button"
              className={`sidebar-item ${activeRoom === room.id ? "active" : ""}`}
              onClick={() => onSelectRoom(room.id)}
            >
              <span className="sidebar-item-title">{room.label}</span>
              <span className="sidebar-item-hint">{room.hint}</span>
            </button>
          ))}

          <div className="sidebar-section-label" style={{ marginTop: "14px" }}>
            Library
          </div>
          <button
            type="button"
            className={`sidebar-item ${activeRoom === "history" ? "active" : ""}`}
            onClick={() => onSelectRoom("history")}
          >
            <span className="sidebar-item-row">
              <span className="sidebar-item-title">History</span>
              <span className="sidebar-count-pill">{historyCount}</span>
            </span>
            <span className="sidebar-item-hint">Replay, WAV, SRT &amp; ZIP</span>
          </button>
        </nav>
      </div>

      <div className="sidebar-bottom">
        {hasLimit && (
          <div className="sidebar-usage-box">
            <div className="sidebar-usage-top">
              <span className={`plan-badge ${isPro ? "pro" : "free"}`}>
                {isPro ? "PRO" : "FREE"}
              </span>
              <span className="sidebar-usage-nums">
                {usage.used_today.toLocaleString()} /{" "}
                {usage.daily_limit.toLocaleString()}
              </span>
            </div>
            <div
              className="usage-track"
              role="progressbar"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className={`usage-fill ${toneClass}`}
                style={{ width: `${percent}%` }}
              />
            </div>
            {!isPro && (
              <button
                type="button"
                className="upgrade-btn"
                style={{ width: "100%", marginTop: "10px" }}
                onClick={onOpenUpgrade}
              >
                Upgrade to Pro
              </button>
            )}
          </div>
        )}

        {authEnabled && (
          <div className="sidebar-account-box">
            {currentUser?.email && (
              <div
                className="sidebar-user-email"
                title={currentUser.name || currentUser.email}
              >
                {currentUser.email}
              </div>
            )}
            <button
              type="button"
              className="secondary-btn"
              style={{ width: "100%" }}
              onClick={onLogout}
            >
              {currentUser?.email ? "Sign out" : "Lock"}
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}
