import { buildDownloadUrl, buildSidecarUrl } from "../api.js";

function formatTimestamp(isoString) {
  if (!isoString) return "";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatSizeKb(bytes) {
  if (!bytes || bytes <= 0) return "0 KB";
  const kb = bytes / 1024;
  return kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${kb.toFixed(0)} KB`;
}

export default function HistoryPanel({
  items,
  activeClipId,
  deletingId,
  isLoading,
  onPlay,
  onReuse,
  onDelete,
  onRefresh,
}) {
  return (
    <section className="card history-card" aria-label="Saved generation history">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            Generation History ({items.length})
          </h2>
          <p className="history-subtitle">
            Replay, reuse, or download your recent voiceovers
          </p>
        </div>
        <button
          type="button"
          className="secondary-btn"
          onClick={onRefresh}
          disabled={isLoading}
        >
          {isLoading ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      {items.length === 0 ? (
        <p className="history-empty">
          No saved generations yet. Generate your first audio clip above and it will appear here automatically.
        </p>
      ) : (
        <ul className="session-list">
          {items.map((item) => {
            const isActive = item.id === activeClipId;
            const isDeleting = item.id === deletingId;
            return (
              <li
                key={item.id}
                className={`session-item history-item ${isActive ? "active" : ""}`}
              >
                <div className="history-content">
                  <div className="session-text" title={item.text}>
                    {item.text}
                  </div>
                  <div className="session-meta">
                    {formatTimestamp(item.created_at)} · {item.voice} · {item.lang} ·{" "}
                    {Number(item.speed).toFixed(2)}x · {Number(item.duration_seconds).toFixed(1)}s ·{" "}
                    {formatSizeKb(item.file_size_bytes)}
                    {item.chunks_count > 1 ? ` · ${item.chunks_count} chunks` : ""}
                    {item.audio_exists === false ? " · Audio file missing" : ""}
                  </div>
                </div>

                <div className="history-actions">
                  <button
                    type="button"
                    className="secondary-btn"
                    onClick={() => onPlay(item)}
                    disabled={item.audio_exists === false || isDeleting}
                  >
                    {isActive ? "Playing" : "Play"}
                  </button>

                  <button
                    type="button"
                    className="secondary-btn"
                    onClick={() => onReuse(item)}
                    disabled={isDeleting}
                    title="Load this text and voice settings back into the editor"
                  >
                    Reuse
                  </button>

                  {item.audio_exists !== false && (
                    <a
                      className="secondary-btn"
                      href={buildDownloadUrl(item.audio_url)}
                      download
                    >
                      WAV
                    </a>
                  )}

                  {item.subtitles_url && (
                    <a
                      className="secondary-btn"
                      href={buildSidecarUrl(item.subtitles_url)}
                      download
                    >
                      SRT
                    </a>
                  )}

                  {item.bundle_url && (
                    <a
                      className="secondary-btn"
                      href={buildSidecarUrl(item.bundle_url)}
                      download
                    >
                      ZIP
                    </a>
                  )}

                  <button
                    type="button"
                    className="danger-btn"
                    onClick={() => onDelete(item.id)}
                    disabled={isDeleting}
                  >
                    {isDeleting ? "Deleting..." : "Delete"}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
