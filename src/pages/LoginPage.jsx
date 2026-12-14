import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, Compass, Eye, EyeOff, Lock, Mail, Moon, Sun } from 'lucide-react';
import { Button, Card, Input } from '../components/ui';
import { useAuth } from '../context/useAuth';
import { useTheme } from '../context/useTheme';
import './LoginPage.css';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginPage() {
  const { login } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  function validate() {
    const errors = {};
    const trimmedEmail = email.trim();

    if (!trimmedEmail) {
      errors.email = 'Email address is required.';
    } else if (!EMAIL_REGEX.test(trimmedEmail)) {
      errors.email = 'Enter a valid email address.';
    }

    if (!password) {
      errors.password = 'Password is required.';
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitError('');

    if (!validate()) {
      return;
    }

    setIsSubmitting(true);
    try {
      await login(email, password);
      const destination = location.state?.from?.pathname || '/';
      navigate(destination, { replace: true });
    } catch (err) {
      setSubmitError(err?.message || 'Unable to sign in. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="tc-login-page">
      <div className="tc-login-theme-btn">
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={toggleTheme}
          aria-label={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
          title={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
        >
          {theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
        </Button>
      </div>

      <div className="tc-login-container">
        <div className="tc-login-brand">
          <span className="tc-login-brand__logo" aria-hidden="true">
            <Compass size={22} strokeWidth={2} />
          </span>
          <div>
            <h1 className="tc-login-brand__title">Sign in to TravelCreative</h1>
            <p className="tc-login-brand__subtitle">
              Internal travel agency management workspace
            </p>
          </div>
        </div>

        <Card className="tc-login-card">
          <form className="tc-login-form" onSubmit={handleSubmit} noValidate>
            {submitError && (
              <div className="tc-login-alert" role="alert">
                <AlertCircle size={15} className="tc-login-alert__icon" aria-hidden="true" />
                <span>{submitError}</span>
              </div>
            )}

            <Input
              id="login-email"
              label="Email"
              type="email"
              autoComplete="email"
              placeholder="name@agency.com"
              icon={Mail}
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: '' }));
                }
              }}
              error={fieldErrors.email}
              disabled={isSubmitting}
            />

            <Input
              id="login-password"
              label="Password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              icon={Lock}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: '' }));
                }
              }}
              error={fieldErrors.password}
              disabled={isSubmitting}
              trailing={
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </Button>
              }
            />

            <Button
              type="submit"
              variant="primary"
              size="lg"
              className="tc-login-submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </Button>
          </form>
        </Card>

        <p className="tc-login-footer">
          Authorized agency personnel only. Contact your administrator for account access.
        </p>
      </div>
    </div>
  );
}
