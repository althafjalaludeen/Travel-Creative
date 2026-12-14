import { Calendar } from 'lucide-react';
import { Badge, Card, CardBody, EmptyState, PageHeader } from '../components/ui';
import './PlaceholderPage.css';

export function CalendarPage() {
  return (
    <div className="tc-page-stack">
      <PageHeader
        title="Calendar"
        subtitle="Departures, check-ins, and advisor consultations across the agency."
        actions={<Badge variant="neutral">Phase 2</Badge>}
      />
      <Card>
        <CardBody>
          <EmptyState
            icon={Calendar}
            title="Agency calendar scheduled for upcoming phase"
            description="Trip timelines, departure milestones, and team availability views will live here."
          />
        </CardBody>
      </Card>
    </div>
  );
}
