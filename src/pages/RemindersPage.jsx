import { BellRing } from 'lucide-react';
import { Badge, Card, CardBody, EmptyState, PageHeader } from '../components/ui';
import './PlaceholderPage.css';

export function RemindersPage() {
  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Reminders"
        subtitle="Track passport deadlines, payment due dates, and client follow-ups."
        actions={<Badge variant="neutral">Phase 2</Badge>}
      />
      <Card>
        <CardBody>
          <EmptyState
            icon={BellRing}
            title="Reminders & follow-ups coming soon"
            description="Automated and manual advisor tasks will be surfaced here in the next phase."
          />
        </CardBody>
      </Card>
    </div>
  );
}
