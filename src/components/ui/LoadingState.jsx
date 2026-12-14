import './LoadingState.css';

export function LoadingState({ rows = 3, variant = 'skeleton', label = 'Loading...' }) {
  if (variant === 'spinner') {
    return (
      <div className="tc-spinner-wrap" role="status" aria-live="polite">
        <span className="tc-spinner" aria-hidden="true" />
        <span>{label}</span>
      </div>
    );
  }

  return (
    <div className="tc-loading" role="status" aria-label={label}>
      <div className="tc-skeleton tc-skeleton--title" />
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="tc-skeleton tc-skeleton--line"
          style={{ width: i === rows - 1 ? '68%' : '100%' }}
        />
      ))}
    </div>
  );
}
