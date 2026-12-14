import { useEffect, useState } from 'react';
import { Building2, Globe, Mail, MapPin, Phone, RefreshCw } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  LoadingState,
  PageHeader,
} from '../components/ui';
import { useAuth } from '../context/useAuth';
import { organizationService } from '../services/organizationService';
import { getRoleLabel } from '../utils/userDisplay';
import './PlaceholderPage.css';

export function OrganizationPage() {
  const { user, organization: contextOrg } = useAuth();
  const [org, setOrg] = useState(contextOrg);
  const [loading, setLoading] = useState(!contextOrg);
  const [error, setError] = useState('');

  async function handleRefresh() {
    setLoading(true);
    setError('');
    try {
      const data = await organizationService.getOrganization();
      setOrg(data);
    } catch (err) {
      if (err?.status === 404) {
        setOrg(null);
      } else {
        setError(err?.message || 'Unable to load organization details.');
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const data = await organizationService.getOrganization();
        if (active) {
          setOrg(data);
          setError('');
        }
      } catch (err) {
        if (!active) return;
        if (err?.status === 404) {
          setOrg(null);
        } else {
          setError(err?.message || 'Unable to load organization details.');
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    load();
    return () => {
      active = false;
    };
  }, []);

  const locationText = org
    ? [org.city, org.state, org.country].filter(Boolean).join(', ')
    : '';

  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Organization"
        subtitle="Agency profile and workspace details."
        actions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Badge variant={user?.role === 'ADMIN' ? 'info' : 'neutral'}>
              {getRoleLabel(user?.role)}
            </Badge>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRefresh}
              disabled={loading}
            >
              <RefreshCw size={14} />
              <span>Refresh</span>
            </Button>
          </div>
        }
      />

      {loading ? (
        <Card>
          <CardBody>
            <LoadingState rows={4} label="Loading organization..." />
          </CardBody>
        </Card>
      ) : error ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={Building2}
              title="Could not load organization"
              description={error}
              action={
                <Button variant="secondary" size="sm" onClick={handleRefresh}>
                  Try again
                </Button>
              }
            />
          </CardBody>
        </Card>
      ) : !org ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={Building2}
              title="No organization configured"
              description="Your administrator has not completed organization setup yet."
            />
          </CardBody>
        </Card>
      ) : (
        <Card>
          <CardHeader
            title={org.name}
            subtitle={org.owner_email ? `Owner: ${org.owner_email}` : undefined}
            action={<Badge variant="success" dot>Active</Badge>}
          />
          <CardBody>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                gap: 'var(--space-5)',
              }}
            >
              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Mail size={13} />
                  <span>Contact Email</span>
                </div>
                <div style={{ marginTop: '4px', fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                  {org.email || '—'}
                </div>
              </div>

              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Phone size={13} />
                  <span>Phone Number</span>
                </div>
                <div style={{ marginTop: '4px', fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                  {org.phone_number || '—'}
                </div>
              </div>

              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <MapPin size={13} />
                  <span>Address</span>
                </div>
                <div style={{ marginTop: '4px', fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                  {org.address || '—'}
                </div>
              </div>

              <div>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Globe size={13} />
                  <span>Location</span>
                </div>
                <div style={{ marginTop: '4px', fontSize: 'var(--text-sm)', fontWeight: 500 }}>
                  {locationText || '—'}
                </div>
              </div>
            </div>
          </CardBody>
        </Card>
      )}
    </div>
  );
}
