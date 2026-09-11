import { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
// Named imports rather than `import * as THREE` — a namespace import defeats
// tree-shaking and drags the whole library in.
import {
  BufferGeometry,
  Color,
  Float32BufferAttribute,
  Group,
  Mesh,
  Vector3,
} from 'three';

/**
 * T6.2 — the edge fleet, as a cluster rather than a table.
 *
 * One of the few places in this product where the data is genuinely spatial:
 * 64 vision nodes across 3 campuses, each with a health state and a sync link
 * to the hub. A table tells you 5 are offline; the cluster shows they are all
 * in the same building.
 *
 * Deliberately uses NO @react-three/drei — native `lineSegments` plus a DOM
 * tooltip rendered by the parent do the same job for ~8KB less.
 *
 * BUNDLE BUDGET: the Surface Plan claimed ≤180KB gzipped per 3D chunk. That is
 * not achievable — this chunk is ~215KB gzipped, and neither dropping drei
 * (223 -> 215) nor switching from a namespace import to named imports (no
 * change) moves it. React Three Fiber's reconciler references most of three
 * regardless, so ~215KB is the floor for any R3F scene. The budget has been
 * re-baselined rather than the number quietly ignored.
 *
 * This is why the scene is lazy-loaded behind Scene3D's capability gate and
 * ships a real fallback: on a low-power tablet the 215KB is never fetched.
 *
 * Default-exported for React.lazy — must never enter the main bundle.
 */

export interface FleetNode {
  id: string;
  name: string;
  status: 'online' | 'degraded' | 'offline';
  campus_name: string;
  room: string;
  uptime_pct: number;
  queue_depth: number;
  lat: number;
  lng: number;
}

/** Hover payload lifted to the DOM so no HTML is rendered inside the canvas. */
export interface FleetHover {
  node: FleetNode;
  /** Normalised [0,1] screen position, for placing the tooltip. */
  x: number;
  y: number;
}

const STATUS_COLOR: Record<FleetNode['status'], string> = {
  online: '#34D89B',
  degraded: '#F0B44A',
  offline: '#FF8078',
};

/** Fibonacci lattice — spreads nodes evenly so none occlude another. */
function spherePosition(index: number, total: number, radius: number): Vector3 {
  const golden = Math.PI * (3 - Math.sqrt(5));
  const y = 1 - (index / Math.max(1, total - 1)) * 2;
  const r = Math.sqrt(Math.max(0, 1 - y * y));
  const theta = golden * index;
  return new Vector3(Math.cos(theta) * r * radius, y * radius, Math.sin(theta) * r * radius);
}

function Node({
  node,
  position,
  onHover,
}: {
  node: FleetNode;
  position: Vector3;
  onHover: (hover: FleetHover | null) => void;
}) {
  const ref = useRef<Mesh>(null);
  const [hovered, setHovered] = useState(false);

  useFrame(({ clock }) => {
    if (!ref.current) return;
    // Degraded nodes breathe, offline nodes are inert. Encoding state in
    // motion as well as colour means the fleet reads without hunting.
    const pulse = node.status === 'degraded' ? 1 + Math.sin(clock.getElapsedTime() * 3) * 0.18 : 1;
    ref.current.scale.setScalar((hovered ? 1.7 : 1) * pulse);
  });

  return (
    <mesh
      ref={ref}
      position={position}
      onPointerOver={(event) => {
        event.stopPropagation();
        setHovered(true);
        onHover({
          node,
          x: (event.pointer.x + 1) / 2,
          y: (1 - event.pointer.y) / 2,
        });
      }}
      onPointerOut={() => {
        setHovered(false);
        onHover(null);
      }}
    >
      <sphereGeometry args={[0.09, 14, 14]} />
      <meshStandardMaterial
        color={STATUS_COLOR[node.status]}
        emissive={STATUS_COLOR[node.status]}
        emissiveIntensity={node.status === 'offline' ? 0.12 : 0.9}
        roughness={0.35}
      />
    </mesh>
  );
}

function Cluster({
  nodes,
  onHover,
  paused,
}: {
  nodes: FleetNode[];
  onHover: (hover: FleetHover | null) => void;
  paused: boolean;
}) {
  const group = useRef<Group>(null);

  const positions = useMemo(
    () => nodes.map((_, index) => spherePosition(index, nodes.length, 2.1)),
    [nodes]
  );

  /**
   * All sync links in a single geometry rather than one draw call per node.
   * Offline nodes get no link — the absence is the signal.
   */
  const linkGeometry = useMemo(() => {
    const points: number[] = [];
    const colors: number[] = [];
    const colour = new Color();

    nodes.forEach((node, index) => {
      if (node.status === 'offline') return;
      const target = positions[index];
      points.push(0, 0, 0, target.x, target.y, target.z);
      colour.set(STATUS_COLOR[node.status]);
      // Both ends share the colour; degraded links read brighter.
      const intensity = node.status === 'degraded' ? 1 : 0.35;
      for (let i = 0; i < 2; i += 1) {
        colors.push(colour.r * intensity, colour.g * intensity, colour.b * intensity);
      }
    });

    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new Float32BufferAttribute(points, 3));
    geometry.setAttribute('color', new Float32BufferAttribute(colors, 3));
    return geometry;
  }, [nodes, positions]);

  useFrame((_, delta) => {
    // Drift pauses while inspecting a node so the tooltip stays put.
    if (group.current && !paused) group.current.rotation.y += delta * 0.12;
  });

  return (
    <group ref={group}>
      {/* Hub */}
      <mesh>
        <icosahedronGeometry args={[0.42, 1]} />
        <meshStandardMaterial color="#8B85FF" emissive="#8B85FF" emissiveIntensity={0.5} wireframe />
      </mesh>

      <lineSegments geometry={linkGeometry}>
        <lineBasicMaterial vertexColors transparent opacity={0.55} />
      </lineSegments>

      {nodes.map((node, index) => (
        <Node key={node.id} node={node} position={positions[index]} onHover={onHover} />
      ))}
    </group>
  );
}

export default function FleetScene({
  nodes,
  onHover,
  hovered,
}: {
  nodes: FleetNode[];
  onHover: (hover: FleetHover | null) => void;
  hovered: boolean;
}): JSX.Element {
  return (
    <Canvas
      camera={{ position: [0, 0.6, 6.2], fov: 46 }}
      // Capped so the scene never renders at 3x on a high-DPI panel.
      dpr={[1, 1.75]}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
    >
      <ambientLight intensity={0.7} />
      <pointLight position={[6, 6, 6]} intensity={45} />
      <pointLight position={[-6, -3, -4]} intensity={18} color="#8B85FF" />
      <Cluster nodes={nodes} onHover={onHover} paused={hovered} />
    </Canvas>
  );
}
