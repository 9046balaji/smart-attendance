import { lazy } from 'react';
import { Scene3D } from './Scene3D';
import { StatusPill } from '@/components/ui/StatusPill';
import type { TopologyNode, NodeHealth } from './TopologyScene';

/**
 * T6.5 — pairs the topology graph with its non-WebGL fallback.
 *
 * The fallback is the same information as a grouped list, not a placeholder: an
 * operator on a locked-down tablet still sees which dependency is down and how
 * many edge nodes are offline. They lose the shape, not the answer.
 */

const TopologyScene = lazy(() => import('./TopologyScene'));

export type { TopologyNode, NodeHealth };

const PILL: Record<NodeHealth, string> = {
  ok: 'online',
  degraded: 'degraded',
  down: 'offline',
};

function TopologyList({ nodes }: { nodes: TopologyNode[] }): JSX.Element {
  const infra = nodes.filter((n) => n.kind === 'store' || n.kind === 'stream');
  const edges = nodes.filter((n) => n.kind === 'edge');
  const edgeDown = edges.filter((n) => n.health !== 'ok').length;

  return (
    <div className="flex h-full flex-col gap-s3 overflow-y-auto p-s4">
      <ul className="flex flex-col gap-s2">
        {infra.map((n) => (
          <li key={n.id} className="flex items-center justify-between gap-s2">
            <span className="text-sm text-content-2">{n.label}</span>
            <StatusPill status={PILL[n.health]} />
          </li>
        ))}
      </ul>

      <div className="flex items-center justify-between gap-s2 border-t border-line pt-s2">
        <span className="text-sm text-content-2">Edge nodes</span>
        <span className="font-data text-sm tabular-nums text-content-2">
          {edges.length - edgeDown}/{edges.length} reporting
        </span>
      </div>

      <p className="mt-auto font-data text-2xs text-content-3">
        Topology view needs WebGL — showing the dependency list instead.
      </p>
    </div>
  );
}

export function TopologyView({
  nodes,
  height = 320,
}: {
  nodes: TopologyNode[];
  height?: number;
}): JSX.Element {
  const unhealthy = nodes.filter((n) => n.health !== 'ok').length;

  return (
    <Scene3D
      label={`Service topology: ${nodes.length} nodes, ${unhealthy} unhealthy`}
      height={height}
      fallback={<TopologyList nodes={nodes} />}
    >
      <TopologyScene nodes={nodes} />
    </Scene3D>
  );
}

TopologyView.displayName = 'TopologyView';
export default TopologyView;
