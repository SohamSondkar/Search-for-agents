import { LoadingState } from "./LoadingState.jsx";
import { ErrorMessage } from "./ErrorMessage.jsx";
import { SearchResultCard } from "./SearchResultCard.jsx";

export function ResultsList({
  results,
  hasSearched,
  loading,
  error,
  selectedUrl,
  inspectLoading,
  onSelectResult,
  onDismissError,
}) {
  return (
    <section className="panel panel--results" aria-label="Search results">
      <div className="panel__header">
        <div>
          <h2 className="panel__title">1. Sources</h2>
          <p className="panel__subtitle">
            {hasSearched
              ? `${results.length} ${results.length === 1 ? "source" : "sources"} returned by /find`
              : "Run a search to discover ranked sources"}
          </p>
        </div>
      </div>

      <ErrorMessage error={error} onDismiss={onDismissError} />

      {loading && <LoadingState label="Searching sources..." />}

      {!loading && !hasSearched && !error && (
        <div className="empty-state">
          <p className="empty-state__title">Ready to search</p>
          <p className="empty-state__text">
            Enter a technical query above, or inspect a known URL directly in the Inspect panel.
          </p>
        </div>
      )}

      {!loading && hasSearched && !error && results.length === 0 && (
        <div className="empty-state">
          <p className="empty-state__title">No sources matched</p>
          <p className="empty-state__text">
            Try broadening your query or removing the role/freshness filter.
          </p>
        </div>
      )}

      {!loading && results.length > 0 && (
        <div className="results-list">
          {results.map((item) => (
            <SearchResultCard
              key={item.url}
              item={item}
              isSelected={selectedUrl === item.url}
              disabled={inspectLoading}
              onSelect={onSelectResult}
            />
          ))}
        </div>
      )}
    </section>
  );
}
