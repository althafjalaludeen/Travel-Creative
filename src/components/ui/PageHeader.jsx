import './PageHeader.css';

export function PageHeader({ title, subtitle, actions, className = '' }) {
  return (
    <header className={`tc-page-header ${className}`}>
      <div>
        <h1 className="tc-page-header__title">{title}</h1>
        {subtitle && <p className="tc-page-header__subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="tc-page-header__actions">{actions}</div>}
    </header>
  );
}
