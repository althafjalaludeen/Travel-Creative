import { useEffect, useRef, useState } from 'react';
import './Dropdown.css';

export function Dropdown({
  trigger,
  children,
  align = 'right',
  menuClassName = '',
}) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  useEffect(() => {
    if (!open) return;

    function handleClickOutside(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    }

    function handleEscape(event) {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [open]);

  return (
    <div className="tc-dropdown" ref={containerRef}>
      {trigger({ open, toggle: () => setOpen((prev) => !prev), close: () => setOpen(false) })}
      {open && (
        <div
          className={`tc-dropdown__menu tc-dropdown__menu--${align} ${menuClassName}`}
          role="menu"
        >
          {typeof children === 'function' ? children({ close: () => setOpen(false) }) : children}
        </div>
      )}
    </div>
  );
}
