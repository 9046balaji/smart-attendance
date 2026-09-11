import { lazy, useState } from 'react';
import { Scene3D } from './Scene3D';
import { StatusPill } from '@/components/ui/StatusPill';
import type { FleetNode, FleetHover } from './FleetScene';

/**
 * Pairs the WebGL fleet cluster with its non-WebGL fallback.
 *
 * The fallback is a real view of the same data, not a placeholder: a compact
 * status grid where each cell is a node, coloured by health. A tablet user
 * loses the depth and the sync links, not the ability to spot that five nodes
 * are down.
 */

const FleetScene = lazy(() => import('./FleetScene'));

export type { FleetNode };

const CELL_TONE: Record<FleetNode['status'], string> = {
  online: 'bg-ok',
  degraded: 'bg-attention',
  offline: 'bg-critical',
};

function FleetGrid({ nodes }: { nodes: FleetNode[] }): JSX.Element {
  const online = nodes.filter((n) => n.status === 'online').length;
  const degraded = nodes.filter((n) => n.status === 'degraded').length;
  const offline = nodes.filter((n) => n.status === 'offline').length;

  return (
    <div className="flex h-full flex-col gap-s3 p-s4">
      <div className="flex flex-wrap items-center gap-s2">
        <StatusPill status="online" label={`${online} online`} />
        <StatusPill status="degraded" label={`${degraded} degraded`} />
        <StatusPill status="offline" label={`${offline} offline`} />
      </div>

      <div className="flex flex-1 flex-wrap content-start gap-1">
        {nodes.map((node) => (
          <span
            key={node.id}
            title={`${node.name} — ${node.status}, ${node.uptime_pct}% uptime`}
            className={`h-4 w-4 rounded-sm ${CELL_TONE[node.status]}`}
          />
        ))}
      </div>

      <p className="font-data text-2xs text-content-3">
        Cluster view needs WebGL — showing the status grid instead.
      </p>
    </div>
  );
}

export function FleetView({
  nodes,
  height = 340,
}: {
  nodes: FleetNode[];
  height?: number;
}): JSX.Element {
  const offline = nodes.filter((n) => n.status === 'offline').length;
  // Tooltip lives in the DOM, not inside the canvas — drei's <Html> would have
  // pulled its whole helper stack into the lazy chunk.
  const [hover, setHover] = useState<FleetHover | null>(null);

  return (
    <div className="relative">
      <Scene3D
        label={`Edge fleet: ${nodes.length} vision nodes, ${offline} offline`}
        height={height}
        fallback={<FleetGrid nodes={nodes} />}
      >
        <FleetScene nodes={nodes} onHover={setHover} hovered={hover !== null} />
      </Scene3D>

      {hover && (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-control border border-line bg-surface px-s3 py-s2 shadow-e3"
          style={{ left: `${hover.x * 100}%`, top: `${hover.y * 100}%` }}
        >
          <p className="font-display text-xs font-semibold text-content">{hover.node.name}</p>
          <p className="font-data text-2xs text-content-3">
            {hover.node.id} · {hover.node.campus_name}
          </p>
          <p className="font-data text-2xs text-content-2">
            {hover.node.uptime_pct}% uptime · queue {hover.node.queue_depth}
          </p>
        </div>
      )}
    </div>
  );
}

FleetView.displayName = 'FleetView';
export default FleetView;
