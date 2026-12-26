export function OutlineItem({ slice, isSelected, disabled, onSelect }) {
  return (
    <button
      type="button"
      className={`outline-item ${isSelected ? "outline-item--selected" : ""}`}
      onClick={() => onSelect(slice)}
      disabled={disabled}
    >
      <div className="outline-item__top">
        <span className="outline-item__title">{slice.title || slice.slice_id}</span>
        <span className={`kind-badge kind-badge--${slice.kind}`}>
          {slice.kind}
        </span>
      </div>
      <div className="outline-item__meta">
        <code className="slice-id">{slice.slice_id}</code>
        <span className="token-count">{slice.tokens} tokens</span>
      </div>
    </button>
  );
}
