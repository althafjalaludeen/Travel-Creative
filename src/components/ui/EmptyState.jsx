import './EmptyState.css';

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="tc-empty">
      {Icon && (
        <div className="tc-empty__icon" aria-hidden="true">
          <Icon size={20} strokeWidth={1.75} />
        </div>
      )}
      <h3 className="tc-empty__title">{title}</h3>
      {description && <p className="tc-empty__description">{description}</p>}
      {action && <div className="tc-empty__action">{action}</div>}
    </div>
  );
}
