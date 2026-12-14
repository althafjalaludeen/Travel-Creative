import './Card.css';

export function Card({
  children,
  interactive = false,
  className = '',
  ...props
}) {
  const classes = ['tc-card', interactive ? 'tc-card--interactive' : '', className]
    .filter(Boolean)
    .join(' ');

  return (
    <section className={classes} {...props}>
      {children}
    </section>
  );
}

export function CardHeader({ title, subtitle, action, className = '' }) {
  return (
    <div className={`tc-card__header ${className}`}>
      <div>
        <h2 className="tc-card__title">{title}</h2>
        {subtitle && <p className="tc-card__subtitle">{subtitle}</p>}
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}

export function CardBody({ children, compact = false, className = '' }) {
  const classes = ['tc-card__body', compact ? 'tc-card__body--compact' : '', className]
    .filter(Boolean)
    .join(' ');

  return <div className={classes}>{children}</div>;
}
