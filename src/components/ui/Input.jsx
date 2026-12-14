import './Input.css';

export function Input({
  label,
  hint,
  error,
  icon: Icon,
  trailing,
  id,
  className = '',
  inputClassName = '',
  ...props
}) {
  const inputClasses = [
    'tc-input',
    Icon ? 'tc-input--with-icon' : '',
    trailing ? 'tc-input--with-trailing' : '',
    error ? 'tc-input--error' : '',
    inputClassName,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={`tc-field ${className}`}>
      {label && (
        <label className="tc-field__label" htmlFor={id}>
          {label}
        </label>
      )}
      <div className="tc-input-wrap">
        {Icon && (
          <span className="tc-input__icon" aria-hidden="true">
            <Icon size={16} strokeWidth={1.75} />
          </span>
        )}
        <input id={id} className={inputClasses} {...props} />
        {trailing && <span className="tc-input__trailing">{trailing}</span>}
      </div>
      {error ? (
        <span className="tc-field__error">{error}</span>
      ) : (
        hint && <span className="tc-field__hint">{hint}</span>
      )}
    </div>
  );
}
