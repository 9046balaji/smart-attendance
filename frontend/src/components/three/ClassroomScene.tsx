import { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Color, Group, Mesh, MeshStandardMaterial } from 'three';

/**
 * T6.3 — classroom occupancy.
 *
 * The signature demo of this product: a room seen isometrically, seats filling
 * as students are recognised. Occupancy is inherently spatial — a roster list
 * tells you 8 are absent, the room shows you the back two rows are empty,
 * which is the thing a lecturer actually acts on.
 *
 * No @react-three/drei (see FleetScene for why). Labels are rendered by the
 * parent in the DOM.
 *
 * Default-exported for React.lazy.
 */

export type SeatState = 'present' | 'late' | 'absent' | 'unrecognised' | 'empty';

export interface Seat {
  id: string;
  row: number;
  column: number;
  state: SeatState;
  student_name?: string;
  roll_no?: string;
  confidence?: number;
}

const SEAT_COLOR: Record<SeatState, string> = {
  present: '#34D89B',
  late: '#F0B44A',
  absent: '#FF8078',
  unrecognised: '#8B85FF',
  empty: '#2B3634',
};

/** Seats rise into place as they resolve, so filling reads as an event. */
const RISE_HEIGHT = 0.55;

function SeatBlock({
  seat,
  onHover,
}: {
  seat: Seat;
  onHover: (payload: { seat: Seat; x: number; y: number } | null) => void;
}) {
  const ref = useRef<Mesh>(null);
  const materialRef = useRef<MeshStandardMaterial>(null);
  const [hovered, setHovered] = useState(false);

  // Staggered by seat index so the room fills front-to-back rather than all at
  // once — matching how recognition actually resolves.
  const delay = useMemo(() => seat.row * 0.12 + seat.column * 0.03, [seat.row, seat.column]);
  const target = seat.state === 'empty' ? 0.02 : 0.34;

  useFrame(({ clock }) => {
    if (!ref.current) return;
    const t = clock.getElapsedTime();
    const progress = Math.min(1, Math.max(0, (t - delay) / 0.5));
    const eased = 1 - (1 - progress) ** 3;

    ref.current.scale.y = Math.max(0.02, target * eased * (hovered ? 1.35 : 1));
    ref.current.position.y = (ref.current.scale.y * RISE_HEIGHT) / 2;

    // Unrecognised faces pulse: they are the ones needing a human decision.
    if (materialRef.current && seat.state === 'unrecognised') {
      materialRef.current.emissiveIntensity = 0.5 + Math.sin(t * 4) * 0.4;
    }
  });

  const colour = SEAT_COLOR[seat.state];

  return (
    <mesh
      ref={ref}
      position={[seat.column * 0.52 - 2.6, 0, seat.row * 0.62 - 1.6]}
      onPointerOver={(event) => {
        event.stopPropagation();
        setHovered(true);
        onHover({ seat, x: (event.pointer.x + 1) / 2, y: (1 - event.pointer.y) / 2 });
      }}
      onPointerOut={() => {
        setHovered(false);
        onHover(null);
      }}
    >
      <boxGeometry args={[0.4, RISE_HEIGHT, 0.4]} />
      <meshStandardMaterial
        ref={materialRef}
        color={colour}
        emissive={colour}
        emissiveIntensity={seat.state === 'empty' ? 0 : 0.45}
        roughness={0.5}
      />
    </mesh>
  );
}

function Room({
  seats,
  onHover,
}: {
  seats: Seat[];
  onHover: (payload: { seat: Seat; x: number; y: number } | null) => void;
}) {
  const group = useRef<Group>(null);

  const columns = useMemo(() => Math.max(...seats.map((s) => s.column), 0) + 1, [seats]);
  const rows = useMemo(() => Math.max(...seats.map((s) => s.row), 0) + 1, [seats]);

  // A very slight sway keeps the scene from reading as a static image without
  // being distracting during a live session.
  useFrame(({ clock }) => {
    if (group.current) group.current.rotation.y = Math.sin(clock.getElapsedTime() * 0.16) * 0.07;
  });

  const floorColor = useMemo(() => new Color('#141B19'), []);

  return (
    <group ref={group}>
      {/* Floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]} receiveShadow>
        <planeGeometry args={[columns * 0.55 + 1.2, rows * 0.66 + 1.4]} />
        <meshStandardMaterial color={floorColor} roughness={0.9} />
      </mesh>

      {/* Board wall — orients the viewer to the front of the room. */}
      <mesh position={[0, 0.42, -(rows * 0.31) - 0.9]}>
        <boxGeometry args={[columns * 0.42, 0.84, 0.06]} />
        <meshStandardMaterial color="#1E293B" emissive="#8B85FF" emissiveIntensity={0.12} />
      </mesh>

      {seats.map((seat) => (
        <SeatBlock key={seat.id} seat={seat} onHover={onHover} />
      ))}
    </group>
  );
}

export default function ClassroomScene({
  seats,
  onHover,
}: {
  seats: Seat[];
  onHover: (payload: { seat: Seat; x: number; y: number } | null) => void;
}): JSX.Element {
  return (
    <Canvas
      // Isometric-ish: high and off-axis so rows read as depth.
      camera={{ position: [3.6, 3.4, 4.4], fov: 42 }}
      dpr={[1, 1.75]}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
    >
      <ambientLight intensity={0.6} />
      <directionalLight position={[4, 7, 4]} intensity={2.2} />
      <pointLight position={[-4, 3, -3]} intensity={12} color="#8B85FF" />
      <Room seats={seats} onHover={onHover} />
    </Canvas>
  );
}
