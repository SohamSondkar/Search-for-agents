function trustTier(trust) {
  if (typeof trust !== "number") return { label: "N/A", tier: "low" };
  const pct = Math.round(trust * 100);
  if (trust >= 0.75) return { label: `${pct}% trust`, tier: "high" };
  if (trust >= 0.45) return { label: `${pct}% trust`, tier: "medium" };
  return { label: `${pct}% trust`, tier: "low" };
}

export function SearchResultCard({ item, isSelected, disabled, onSelect }) {
  const { label, tier } = trustTier(item.trust);

  return (
    <article
      className={`result-card ${isSelected ? "result-card--selected" : ""}`}
    >
      <button
        type="button"
        className="result-card__trigger"
        onClick={() => onSelect(item)}
        disabled={disabled}
      >
        <div className="result-card__top">
          <h3 className="result-card__title">{item.title || item.url}</h3>
          <span className={`trust-badge trust-badge--${tier}`}>{label}</span>
        </div>

        <div className="result-card__meta">
          <span className="result-card__url">{item.url}</span>
          {item.date && <span className="result-card__date">{item.date}</span>}
        </div>

        {item.why && <p className="result-card__why">{item.why}</p>}
      </button>

      <div className="result-card__actions">
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          className="external-link"
        >
          Open external URL ↗
        </a>
        <span className="result-card__hint">
          {isSelected ? "Inspecting" : "Click card to inspect →"}
        </span>
      </div>
    </article>
  );
}
