import { Moon, Sun } from 'lucide-react';
import { Card, CardBody, CardHeader, PageHeader } from '../components/ui';
import { useTheme } from '../context/useTheme';
import './PlaceholderPage.css';

export function SettingsPage() {
  const { theme, setTheme } = useTheme();

  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Settings"
        subtitle="Personalize your TravelCreative workspace preferences."
      />

      <Card>
        <CardHeader
          title="Appearance"
          subtitle="Choose between Light and Dark theme. Your preference is saved locally."
        />
        <CardBody>
          <div className="tc-settings-row">
            <div>
              <div className="tc-settings-row__title">Interface Theme</div>
              <div className="tc-settings-row__desc">
                Currently using {theme === 'light' ? 'Light' : 'Dark'} mode.
              </div>
            </div>

            <div className="tc-theme-segmented" role="group" aria-label="Theme selection">
              <button
                type="button"
                className={`tc-theme-segmented__btn ${
                  theme === 'light' ? 'tc-theme-segmented__btn--active' : ''
                }`}
                onClick={() => setTheme('light')}
              >
                <Sun size={14} />
                <span>Light</span>
              </button>
              <button
                type="button"
                className={`tc-theme-segmented__btn ${
                  theme === 'dark' ? 'tc-theme-segmented__btn--active' : ''
                }`}
                onClick={() => setTheme('dark')}
              >
                <Moon size={14} />
                <span>Dark</span>
              </button>
            </div>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
