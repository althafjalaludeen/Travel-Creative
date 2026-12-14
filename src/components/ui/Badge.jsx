import './Badge.css';

export function Badge({
  children,
  variant = 'neutral',
  dot = false,
  className = '',
}) {
  return (
    <span className={`tc-badge tc-badge--${variant} ${className}`}>
      {dot && <span className="tc-badge__dot" aria-hidden="true" />}
      {children}
    </span>
  );
}
