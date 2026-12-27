import { useState, useEffect } from "react";
import { LoadingState } from "./LoadingState.jsx";
import { ErrorMessage } from "./ErrorMessage.jsx";
import { WarningBanner } from "./WarningBanner.jsx";
import { OutlineItem } from "./OutlineItem.jsx";

export function InspectPanel({
  inspectedUrl,
  outline,
  warnings,
  hasInspected,
  loading,
  error,
  selectedSliceId,
  openLoading,
  onInspectManualUrl,
  onSelectSlice,
  onBackToResults,
  onDismissError,
}) {
  const [manualUrl, setManualUrl] = useState(inspectedUrl || "");

  useEffect(() => {
    setManualUrl(inspectedUrl || "");
  }, [inspectedUrl]);

  const handleManualSubmit = (event) => {
    event.preventDefault();
    if (!manualUrl.trim()) return;
    onInspectManualUrl(manualUrl.trim());
  };

  return (
    <section className="panel panel--inspect" aria-label="Page outline">
      <div className="panel__header">
        <div>
          <div className="panel__title-row">
            {onBackToResults && (
              <button
                type="button"
                className="btn btn--ghost btn--sm mobile-only"
                onClick={onBackToResults}
              >
                ← Sources
              </button>
            )}
            <h2 className="panel__title">2. Inspect Outline</h2>
          </div>
          <p className="panel__subtitle">
            {hasInspected
              ? `${outline.length} ${outline.length === 1 ? "slice" : "slices"} indexed`
              : "Select a search result or enter a URL"}
          </p>
        </div>
      </div>

      <form className="manual-inspect" onSubmit={handleManualSubmit}>
        <label className="sr-only" htmlFor="manual-inspect-url">
          Manual URL to inspect
        </label>
        <input
          id="manual-inspect-url"
          type="url"
          className="input input--sm"
          placeholder="https://... (manual URL inspect)"
          value={manualUrl}
          onChange={(e) => setManualUrl(e.target.value)}
          disabled={loading}
        />
        <button
          type="submit"
          className="btn btn--secondary btn--sm"
          disabled={loading || !manualUrl.trim()}
        >
          Inspect
        </button>
      </form>

      {inspectedUrl && (
        <div className="active-url" title={inspectedUrl}>
          <span className="active-url__label">Target:</span>
          <code className="active-url__value">{inspectedUrl}</code>
        </div>
      )}

      <ErrorMessage error={error} onDismiss={onDismissError} />
      <WarningBanner warnings={warnings} />

      {loading && <LoadingState label="Fetching and indexing page..." />}

      {!loading && !hasInspected && !error && (
        <div className="empty-state">
          <p className="empty-state__title">No page inspected</p>
          <p className="empty-state__text">
            Click any search result on the left or paste a public HTTP(S) URL above.
          </p>
        </div>
      )}

      {!loading && hasInspected && !error && outline.length === 0 && (
        <div className="empty-state">
          <p className="empty-state__title">Empty outline</p>
          <p className="empty-state__text">
            No readable slices were extracted from this page. Check warnings above for details.
          </p>
        </div>
      )}

      {!loading && outline.length > 0 && (
        <div className="outline-list">
          {outline.map((slice) => (
            <OutlineItem
              key={slice.slice_id}
              slice={slice}
              isSelected={selectedSliceId === slice.slice_id}
              disabled={openLoading}
              onSelect={onSelectSlice}
            />
          ))}
        </div>
      )}
    </section>
  );
}
