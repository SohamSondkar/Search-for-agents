export function SearchBar({
  query,
  role,
  maxAgeDays,
  loading,
  hasState,
  onQueryChange,
  onRoleChange,
  onMaxAgeDaysChange,
  onSubmit,
  onReset,
}) {
  const handleSubmit = (event) => {
    event.preventDefault();
    onSubmit();
  };

  return (
    <form className="search-bar" onSubmit={handleSubmit} noValidate>
      <div className="search-bar__primary">
        <label className="sr-only" htmlFor="search-query">
          Search query
        </label>
        <input
          id="search-query"
          type="text"
          className="input input--query"
          placeholder="Search technical docs, standards, or releases (e.g. Python 3.13 asyncio TaskGroup)"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          disabled={loading}
          autoFocus
        />
        <button
          type="submit"
          className="btn btn--primary"
          disabled={loading || !query.trim()}
        >
          {loading ? "Searching..." : "Search"}
        </button>
        {hasState && (
          <button
            type="button"
            className="btn btn--ghost"
            onClick={onReset}
            disabled={loading}
          >
            New Search
          </button>
        )}
      </div>

      <div className="search-bar__filters">
        <div className="field-group">
          <label htmlFor="search-role" className="field-label">
            Role (optional)
          </label>
          <input
            id="search-role"
            type="text"
            className="input input--sm"
            placeholder="e.g. engineer, security, finance"
            value={role}
            onChange={(e) => onRoleChange(e.target.value)}
            disabled={loading}
          />
        </div>

        <div className="field-group">
          <label htmlFor="search-freshness" className="field-label">
            Max age (days, optional)
          </label>
          <input
            id="search-freshness"
            type="number"
            min="1"
            step="1"
            className="input input--sm input--narrow"
            placeholder="e.g. 90"
            value={maxAgeDays}
            onChange={(e) => onMaxAgeDaysChange(e.target.value)}
            disabled={loading}
          />
        </div>
      </div>
    </form>
  );
}
