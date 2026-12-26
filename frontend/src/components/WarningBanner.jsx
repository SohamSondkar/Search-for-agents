const WARNING_LABELS = {
  injection: "Prompt Injection Signal",
  login_required: "Login Required",
  not_found: "Not Found",
  outdated: "Outdated Content",
  partial: "Truncated / Partial",
  other: "Untrusted / Notice",
};

export function WarningBanner({ warnings = [] }) {
  if (!warnings.length) return null;

  return (
    <div className="warnings-stack" role="region" aria-label="Security and retrieval warnings">
      {warnings.map((warning, index) => {
        const code = warning.code || "other";
        const isCritical = code === "injection";
        return (
          <div
            key={`${code}-${index}`}
            className={`warning-item ${isCritical ? "warning-item--critical" : "warning-item--caution"}`}
          >
            <div className="warning-item__header">
              <span className="warning-item__badge">{code}</span>
              <span className="warning-item__title">
                {WARNING_LABELS[code] || "Warning"}
              </span>
            </div>
            <p className="warning-item__detail">{warning.detail}</p>
          </div>
        );
      })}
    </div>
  );
}
