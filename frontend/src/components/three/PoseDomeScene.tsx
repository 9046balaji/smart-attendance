import { useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Color, Group, Mesh, Vector3 } from 'three';

/**
 * T6.4 — enrolment pose coverage.
 *
 * The plan called this "face-mesh enrolment". It is deliberately NOT a face
 * mesh: nothing in this app does client-side landmark detection, so drawing a
 * tracking mesh over the camera feed would show the user a capability that does
 * not exist. Enrolment sends photos to the server; the browser never sees a
 * landmark.
 *
 * What the wizard genuinely has is a *coverage* problem. It asks for five head
 * orientations — front, left, right, up, down — and the student's real question
 * at every step is "which ones have I done, and where do I turn next?". A flat
 * row of five ticks answers the first half. A head proxy with the five capture
 * directions marked around it answers both, because the marker's position *is*
 * the instruction.
 *
 * Shares the `three` chunk already extracted for FleetScene, ClassroomScene and
 * TopologyScene, so this adds ~1KB rather than another 215KB.
 *
 * Default-exported for React.lazy — must never enter the main bundle.
 */

export type PoseId = 'front' | 'left' | 'right' | 'up' | 'down';

export interface PoseMarker {
  id: PoseId;
  captured: boolean;
}

/** Where each requested orientation sits relative to the head proxy. */
const DIRECTION: Record<PoseId, Vector3> = {
  front: new Vector3(0, 0, 1.5),
  left: new Vector3(-1.5, 0, 0.35),
  right: new Vector3(1.5, 0, 0.35),
  up: new Vector3(0, 1.4, 0.6),
  down: new Vector3(0, -1.4, 0.6),
};

const CAPTURED = new Color('#3FB984');
const PENDING = new Color('#5A6577');
const ACTIVE = new Color('#4F46D6');

function Marker({
  marker,
  isActive,
}: {
  marker: PoseMarker;
  isActive: boolean;
}): JSX.Element {
  const ref = useRef<Mesh>(null);
  const colour = marker.captured ? CAPTURED : isActive ? ACTIVE : PENDING;

  useFrame(({ clock }) => {
    if (!ref.current) return;
    // Only the pose being asked for pulses. If everything moved, nothing would
    // read as "do this one next".
    if (!isActive || marker.captured) {
      ref.current.scale.setScalar(1);
      return;
    }
    ref.current.scale.setScalar(1 + Math.sin(clock.getElapsedTime() * 3.4) * 0.18);
  });

  return (
    <mesh ref={ref} position={DIRECTION[marker.id]}>
      <sphereGeometry args={[0.2, 20, 20]} />
      <meshStandardMaterial
        color={colour}
        emissive={colour}
        emissiveIntensity={marker.captured ? 0.4 : isActive ? 0.7 : 0.12}
        roughness={0.4}
      />
    </mesh>
  );
}

function Head({ markers, active }: { markers: PoseMarker[]; active: PoseId }): JSX.Element {
  const group = useRef<Group>(null);

  useFrame((_, delta) => {
    if (group.current) group.current.rotation.y += delta * 0.25;
  });

  return (
    <group ref={group}>
      {/* A wireframe proxy, not a likeness. It exists to give the markers
          somewhere to sit; pretending to render the user's face would be a
          claim the app cannot back up. */}
      <mesh>
        <sphereGeometry args={[0.95, 20, 16]} />
        <meshStandardMaterial color="#7A869A" wireframe transparent opacity={0.35} />
      </mesh>

      {markers.map((m) => (
        <Marker key={m.id} marker={m} isActive={m.id === active} />
      ))}
    </group>
  );
}

export default function PoseDomeScene({
  markers,
  active,
}: {
  markers: PoseMarker[];
  active: PoseId;
}): JSX.Element {
  const list = useMemo(() => markers, [markers]);
  return (
    <Canvas camera={{ position: [0, 0.6, 4.2], fov: 45 }} dpr={[1, 2]}>
      <ambientLight intensity={0.75} />
      <directionalLight position={[3, 4, 5]} intensity={0.7} />
      <Head markers={list} active={active} />
    </Canvas>
  );
}
