import { Canvas, useFrame } from "@react-three/fiber";
import * as React from "react";
import * as THREE from "three";

const NODES = 104;
const RADIUS = 1.16;
const HEIGHT = 7.5;
const TURNS = 2.7;

type Segment = { mid: THREE.Vector3; quaternion: THREE.Quaternion; length: number };

function buildHelix() {
  const nodes: { position: THREE.Vector3; color: THREE.Color }[] = [];
  const strands: THREE.Vector3[][] = [[], []];
  const up = new THREE.Vector3(0, 1, 0);

  for (let i = 0; i < NODES; i += 1) {
    const t = i / (NODES - 1);
    const angle = t * Math.PI * 2 * TURNS;
    const y = (t - 0.5) * HEIGHT;
    [0, Math.PI].forEach((offset, strand) => {
      const a = angle + offset;
      const position = new THREE.Vector3(Math.cos(a) * RADIUS, y, Math.sin(a) * RADIUS);
      nodes.push({ position, color: new THREE.Color(strand === 0 ? "#cffafe" : "#99f6e4") });
      strands[strand].push(position);
    });
  }

  const toSegment = (a: THREE.Vector3, b: THREE.Vector3): Segment => {
    const dir = new THREE.Vector3().subVectors(b, a);
    const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
    return { mid, quaternion: new THREE.Quaternion().setFromUnitVectors(up, dir.clone().normalize()), length: dir.length() };
  };

  const rungs: Segment[] = [];
  for (let i = 0; i < NODES; i += 2) {
    const a = nodes[i * 2].position;
    const b = nodes[i * 2 + 1].position;
    rungs.push(toSegment(a, b));
  }

  const backbone: Segment[] = [];
  strands.forEach((strand) => {
    for (let i = 0; i < strand.length - 1; i += 1) backbone.push(toSegment(strand[i], strand[i + 1]));
  });

  return { nodes, rungs, backbone };
}

function Helix() {
  const parallax = React.useRef<THREE.Group>(null);
  const spin = React.useRef<THREE.Group>(null);
  const spheres = React.useRef<THREE.InstancedMesh>(null);
  const rungs = React.useRef<THREE.InstancedMesh>(null);
  const backbone = React.useRef<THREE.InstancedMesh>(null);

  const data = React.useMemo(() => buildHelix(), []);
  const sphereGeometry = React.useMemo(() => new THREE.SphereGeometry(0.042, 8, 8), []);
  const segmentGeometry = React.useMemo(() => new THREE.CylinderGeometry(0.006, 0.006, 1, 4), []);
  const backboneGeometry = React.useMemo(() => new THREE.CylinderGeometry(0.009, 0.009, 1, 4), []);

  const nodeMaterial = React.useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: "#ecfeff",
        emissive: "#67e8f9",
        emissiveIntensity: 1.1,
        roughness: 0.2,
        metalness: 0.2,
        toneMapped: false,
      }),
    []
  );
  const rungMaterial = React.useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: "#a5f3fc",
        emissive: "#0891b2",
        emissiveIntensity: 0.4,
        transparent: true,
        opacity: 0.28,
        roughness: 0.4,
        metalness: 0.1,
        toneMapped: false,
      }),
    []
  );
  const backboneMaterial = React.useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: "#67e8f9",
        emissive: "#0891b2",
        emissiveIntensity: 0.55,
        transparent: true,
        opacity: 0.55,
        roughness: 0.3,
        metalness: 0.1,
        toneMapped: false,
      }),
    []
  );

  const fill = React.useCallback((mesh: THREE.InstancedMesh | null, list: Segment[]) => {
    if (!mesh) return;
    const matrix = new THREE.Matrix4();
    const scale = new THREE.Vector3(1, 1, 1);
    list.forEach((segment, index) => {
      scale.set(1, segment.length, 1);
      matrix.compose(segment.mid, segment.quaternion, scale);
      mesh.setMatrixAt(index, matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
  }, []);

  React.useEffect(() => {
    const mesh = spheres.current;
    if (mesh) {
      const matrix = new THREE.Matrix4();
      data.nodes.forEach((node, index) => {
        matrix.makeTranslation(node.position.x, node.position.y, node.position.z);
        mesh.setMatrixAt(index, matrix);
        mesh.setColorAt(index, node.color);
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    fill(rungs.current, data.rungs);
    fill(backbone.current, data.backbone);
  }, [data, fill]);

  React.useEffect(() => {
    return () => {
      sphereGeometry.dispose();
      segmentGeometry.dispose();
      backboneGeometry.dispose();
      nodeMaterial.dispose();
      rungMaterial.dispose();
      backboneMaterial.dispose();
    };
  }, [sphereGeometry, segmentGeometry, backboneGeometry, nodeMaterial, rungMaterial, backboneMaterial]);

  useFrame((state, delta) => {
    if (document.hidden) return;
    if (spin.current) spin.current.rotation.y += delta * 0.13;
    if (parallax.current) {
      const targetY = state.pointer.x * 0.14;
      const targetX = -state.pointer.y * 0.08;
      parallax.current.rotation.y += (targetY - parallax.current.rotation.y) * 0.04;
      parallax.current.rotation.x += (targetX - parallax.current.rotation.x) * 0.04;
    }
  });

  return (
    <group ref={parallax}>
      <group ref={spin} rotation={[0.2, -0.44, 0.05]}>
        <instancedMesh ref={spheres} args={[undefined, undefined, NODES * 2]} geometry={sphereGeometry} material={nodeMaterial} />
        <instancedMesh ref={rungs} args={[undefined, undefined, data.rungs.length]} geometry={segmentGeometry} material={rungMaterial} />
        <instancedMesh ref={backbone} args={[undefined, undefined, data.backbone.length]} geometry={backboneGeometry} material={backboneMaterial} />
      </group>
    </group>
  );
}

export function HeroHelix3D({ className }: { className?: string }) {
  return (
    <div className={className} data-testid="hero-helix">
      <Canvas
        dpr={[1, 1.5]}
        camera={{ position: [0, 0, 9], fov: 40 }}
        gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        style={{ background: "transparent" }}
      >
        <ambientLight intensity={0.45} />
        <directionalLight position={[4, 6, 6]} intensity={1.2} color="#ccfbf1" />
        <pointLight position={[-4, -2, 4]} intensity={18} distance={14} color="#2dd4bf" />
        <pointLight position={[4, 3, 4]} intensity={10} distance={12} color="#38bdf8" />
        <Helix />
      </Canvas>
    </div>
  );
}
