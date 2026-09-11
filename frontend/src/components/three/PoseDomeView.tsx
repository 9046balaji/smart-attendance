import { lazy } from 'react';
import { Check } from 'lucide-react';
import { Scene3D } from './Scene3D';
import { cn } from '@/utils/cn';
import type { PoseId, PoseMarker } from './PoseDomeScene';

/**
 * T6.4 — pairs the pose-coverage dome with its non-WebGL fallback.
 *
 * The fallback is the same answer without the geometry: which poses are done,
 * which one is next. A student on a low-end phone — exactly the device most
 * likely to be enrolling from a hostel room — still completes enrolment.
 */

const PoseDomeScene = lazy(() => import('./PoseDomeScene'));

export type { PoseId, PoseMarker };

const LABEL: Record<PoseId, string> = {
  front: 'Front',
  left: 'Left',
  right: 'Right',
  up: 'Up',
  down: 'Down',
};

function PoseList({ markers, active }: { markers: PoseMarker[]; active: PoseId }): JSX.Element {
  return (
    <div className="flex h-full flex-col justify-center gap-s2 p-s4">
      {markers.map((m) => (
        <div
          key={m.id}
          className={cn(
            'flex items-center justify-between rounded-control border px-s3 py-s2 text-sm',
            m.captured
              ? 'border-ok-line bg-ok-soft text-content'
              : m.id === active
                ? 'border-accent-line bg-accent-soft text-content'
                : 'border-line text-content-3',
          )}
        >
          <span>{LABEL[m.id]}</span>
          {m.captured ? (
            <Check aria-hidden="true" className="size-icon-control text-ok" />
          ) : m.id === active ? (
            <span className="font-data text-2xs uppercase tracking-wide text-accent">Turn here</span>
          ) : null}
        </div>
      ))}
    </div>
  );
}

export function PoseDomeView({
  markers,
  active,
  height = 260,
}: {
  markers: PoseMarker[];
  active: PoseId;
  height?: number;
}): JSX.Element {
  const done = markers.filter((m) => m.captured).length;

  return (
    <Scene3D
      label={`Enrolment coverage: ${done} of ${markers.length} angles captured, next is ${LABEL[active]}`}
      height={height}
      fallback={<PoseList markers={markers} active={active} />}
    >
      <PoseDomeScene markers={markers} active={active} />
    </Scene3D>
  );
}

PoseDomeView.displayName = 'PoseDomeView';
export default PoseDomeView;
