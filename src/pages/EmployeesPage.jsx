import { Users } from 'lucide-react';
import { Badge, Card, CardBody, EmptyState, PageHeader } from '../components/ui';
import './PlaceholderPage.css';

export function EmployeesPage() {
  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Employees"
        subtitle="Travel advisors, operations coordinators, and role assignments."
        actions={<Badge variant="neutral">Phase 2</Badge>}
      />
      <Card>
        <CardBody>
          <EmptyState
            icon={Users}
            title="Team directory & advisor profiles"
            description="Staff rosters, branch assignments, and advisor workload views will be built in a future phase."
          />
        </CardBody>
      </Card>
    </div>
  );
}
