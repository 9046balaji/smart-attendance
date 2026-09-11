import { useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
// Named imports rather than `import * as THREE` — a namespace import defeats
// tree-shaking and drags the whole library in.
import { BufferGeometry, Color, Float32BufferAttribute, Group, Mesh, Vector3 } from 'three';

/**
 * T6.5 — the agent/service topology, as a graph rather than a list of pills.
 *
 * `/api/v1/health` returns the API's status plus the state of everything it
 * depends on: PostgreSQL, Redis, and each edge node. Rendered as rows, that is
 * four independent facts. Rendered as a graph it is one fact — where the break
 * is. A red link from the hub to Redis while the edge nodes are green says
 * "the stream is down, the cameras are fine", which is the first thing an
 * operator wants to know.
 *
 * Deliberately uses NO @react-three/drei, matching FleetScene: native
 * `lineSegments` and a parent-rendered DOM legend do the same job for less.
 *
 * Shares the `three` chunk already extracted for FleetScene and
 * ClassroomScene, so this scene adds ~2KB rather than another 215KB.
 *
 * Default-exported for React.lazy — must never enter the main bundle.
 */

export type NodeHealth = 'ok' | 'degraded' | 'down';

export interface TopologyNode {
  id: string;
  label: string;
  /** `hub` sits at the centre; everything else orbits it. */
  kind: 'hub' | 'store' | 'stream' | 'edge';
  health: NodeHealth;
}

const HEALTH_COLOUR: Record<NodeHealth, string> = {
  ok: '#3FB984',
  degraded: '#D9A441',
  down: '#D9534F',
};

/** Radius by role — the hub is bigger because it is the thing everything joins. */
const RADIUS: Record<TopologyNode['kind'], number> = {
  hub: 0.42,
  store: 0.26,
  stream: 0.26,
  edge: 0.16,
};

interface Placed extends TopologyNode {
  position: Vector3;
}

/**
 * Dependencies (db, redis) are placed on an inner ring and edge nodes on an
 * outer one, so infrastructure and cameras are visually separable even before
 * reading a label.
 */
function layout(nodes: TopologyNode[]): Placed[] {
  const hub = nodes.filter((n) => n.kind === 'hub');
  const inner = nodes.filter((n) => n.kind === 'store' || n.kind === 'stream');
  const outer = nodes.filter((n) => n.kind === 'edge');

  const placed: Placed[] = [];

  for (const n of hub) placed.push({ ...n, position: new Vector3(0, 0, 0) });

  inner.forEach((n, i) => {
    const a = (i / Math.max(1, inner.length)) * Math.PI * 2;
    placed.push({ ...n, position: new Vector3(Math.cos(a) * 1.5, Math.sin(a) * 0.55, Math.sin(a) * 1.5) });
  });

  outer.forEach((n, i) => {
    const a = (i / Math.max(1, outer.length)) * Math.PI * 2 + 0.4;
    placed.push({ ...n, position: new Vector3(Math.cos(a) * 3, Math.sin(a * 2) * 0.7, Math.sin(a) * 3) });
  });

  return placed;
}

function Node({ node }: { node: Placed }): JSX.Element {
  const ref = useRef<Mesh>(null);
  const colour = useMemo(() => new Color(HEALTH_COLOUR[node.health]), [node.health]);

  useFrame(({ clock }) => {
    if (!ref.current) return;
    // Only unhealthy nodes pulse. Animating everything would make the display
    // busy and hide the one thing that needs attention.
    if (node.health === 'ok') {
      ref.current.scale.setScalar(1);
      return;
    }
    const t = clock.getElapsedTime();
    ref.current.scale.setScalar(1 + Math.sin(t * 3) * 0.12);
  });

  return (
    <mesh ref={ref} position={node.position}>
      <sphereGeometry args={[RADIUS[node.kind], 24, 24]} />
      <meshStandardMaterial
        color={colour}
        emissive={colour}
        emissiveIntensity={node.health === 'ok' ? 0.25 : 0.6}
        roughness={0.45}
      />
    </mesh>
  );
}

/** All links in one draw call. A down link is drawn dimmer, not omitted. */
function Links({ nodes }: { nodes: Placed[] }): JSX.Element | null {
  const geometry = useMemo(() => {
    const hub = nodes.find((n) => n.kind === 'hub');
    if (!hub) return null;

    const positions: number[] = [];
    const colours: number[] = [];
    for (const n of nodes) {
      if (n.kind === 'hub') continue;
      positions.push(hub.position.x, hub.position.y, hub.position.z);
      positions.push(n.position.x, n.position.y, n.position.z);
      const c = new Color(HEALTH_COLOUR[n.health]);
      // Fade toward the satellite so direction reads without an arrowhead.
      colours.push(c.r, c.g, c.b, c.r * 0.35, c.g * 0.35, c.b * 0.35);
    }

    const g = new BufferGeometry();
    g.setAttribute('position', new Float32BufferAttribute(positions, 3));
    g.setAttribute('color', new Float32BufferAttribute(colours, 3));
    return g;
  }, [nodes]);

  if (!geometry) return null;

  return (
    <lineSegments geometry={geometry}>
      <lineBasicMaterial vertexColors transparent opacity={0.75} />
    </lineSegments>
  );
}

function Graph({ nodes }: { nodes: TopologyNode[] }): JSX.Element {
  const group = useRef<Group>(null);
  const placed = useMemo(() => layout(nodes), [nodes]);

  useFrame((_, delta) => {
    if (group.current) group.current.rotation.y += delta * 0.12;
  });

  return (
    <group ref={group}>
      <Links nodes={placed} />
      {placed.map((n) => (
        <Node key={n.id} node={n} />
      ))}
    </group>
  );
}

export default function TopologyScene({ nodes }: { nodes: TopologyNode[] }): JSX.Element {
  return (
    <Canvas camera={{ position: [0, 3.2, 6.4], fov: 46 }} dpr={[1, 2]}>
      <ambientLight intensity={0.7} />
      <directionalLight position={[4, 6, 4]} intensity={0.8} />
      <Graph nodes={nodes} />
    </Canvas>
  );
}
