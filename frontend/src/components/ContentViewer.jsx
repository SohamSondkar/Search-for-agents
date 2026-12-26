import { LoadingState } from "./LoadingState.jsx";
import { ErrorMessage } from "./ErrorMessage.jsx";
import { WarningBanner } from "./WarningBanner.jsx";

export function ContentViewer({
  inspectedUrl,
  slice,
  loading,
  error,
  onBackToOutline,
  onDismissError,
}) {
  return (
    <section className="panel panel--viewer" aria-label="Slice content viewer">
      <div className="panel__header">
        <div>
          <div className="panel__title-row">
            {onBackToOutline && (
              <button
                type="button"
                className="btn btn--ghost btn--sm mobile-only"
                onClick={onBackToOutline}
              >
                ← Outline
              </button>
            )}
            <h2 className="panel__title">3. Slice Content</h2>
          </div>
          <p className="panel__subtitle">
            {slice
              ? "Retrieved page text rendered safely as untrusted plain text"
              : "Select an outline slice to read its content"}
          </p>
        </div>
      </div>

      <ErrorMessage error={error} onDismiss={onDismissError} />

      {loading && <LoadingState label="Opening slice..." />}

      {!loading && !slice && !error && (
        <div className="empty-state">
          <p className="empty-state__title">No slice opened</p>
          <p className="empty-state__text">
            Choose a slice from the Inspect Outline to view its extracted text and security warnings.
          </p>
        </div>
      )}

      {!loading && slice && (
        <div className="viewer-body">
          <div className="viewer-meta">
            <div className="viewer-meta__badges">
              <code className="slice-id">{slice.slice_id}</code>
              <span className={`kind-badge kind-badge--${slice.kind}`}>
                {slice.kind}
              </span>
              {slice.date && (
                <span className="date-badge">Updated: {slice.date}</span>
              )}
            </div>
            {inspectedUrl && (
              <a
                href={inspectedUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="external-link"
              >
                Source URL ↗
              </a>
            )}
          </div>

          <WarningBanner warnings={slice.warnings} />

          <div className="untrusted-notice">
            Untrusted external text — HTML and scripts are never executed.
          </div>

          <pre className="content-text">
            {slice.content || "(Empty slice content)"}
          </pre>
        </div>
      )}
    </section>
  );
}
