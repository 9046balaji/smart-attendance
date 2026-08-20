import Badge from '@/components/ui/Badge';

interface EligibilityBadgeProps {
  percentage: number;
}

export function EligibilityBadge({ percentage }: EligibilityBadgeProps) {
  if (percentage >= 75) {
    return <Badge variant="eligible" label="Eligible" />;
  }
  if (percentage >= 65) {
    return <Badge variant="conditional" label="Conditional" />;
  }
  return <Badge variant="barred" label="Barred" />;
}
