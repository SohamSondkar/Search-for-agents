export function ErrorMessage({ error, onDismiss }) {
  if (!error) return null;

  const code = error.code || "internal";
  const message = error.message || "An unexpected error occurred.";

  return (
    <div className="error-banner" role="alert">
      <div className="error-banner__content">
        <span className="error-banner__badge">{code}</span>
        <span className="error-banner__message">{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          className="btn btn--ghost btn--sm"
          onClick={onDismiss}
          aria-label="Dismiss error"
        >
          Dismiss
        </button>
      )}
    </div>
  );
}
