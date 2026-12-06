import { Canvas, useFrame } from "@react-three/fiber";
import * as React from "react";
import * as THREE from "three";

const NODES = 56;
const RUNGS = 28;
const HEIGHT = 6.2;
const RADIUS = 1.35;
const TURNS = 2.35;

type HelixData = {
  nodes: { position: THREE.Vector3; color: THREE.Color }[];
  rungs: { mid: THREE.Vector3; quaternion: THREE.Quaternion; length: number }[];
};

function buildHelix(): HelixData {
  const nodes: HelixData["nodes"] = [];
  const rungs: HelixData["rungs"] = [];
  const up = new THREE.Vector3(0, 1, 0);

  for (let i = 0; i < NODES; i += 1) {
    const t = i / (NODES - 1);
    const angle = t * Math.PI * 2 * TURNS;
    const y = (t - 0.5) * HEIGHT;
    for (const strand of [0, Math.PI]) {
      const a = angle + strand;
      nodes.push({
        position: new THREE.Vector3(Math.cos(a) * RADIUS, y, Math.sin(a) * RADIUS),
        color: new THREE.Color(strand === 0 ? "#38bdf8" : "#a5f3fc"),
      });
    }
  }

  for (let i = 0; i < RUNGS; i += 1) {
    const index = i * 2;
    const a = nodes[index].position;
    const b = nodes[index + 1].position;
    const dir = new THREE.Vector3().subVectors(b, a);
    const length = dir.length();
    const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
    const quaternion = new THREE.Quaternion().setFromUnitVectors(up, dir.clone().normalize());
    rungs.push({ mid, quaternion, length });
  }

  return { nodes, rungs };
}

function Helix() {
  const parallax = React.useRef<THREE.Group>(null);
  const spin = React.useRef<THREE.Group>(null);
  const spheres = React.useRef<THREE.InstancedMesh>(null);
  const rungs = React.useRef<THREE.InstancedMesh>(null);

  const data = React.useMemo(() => buildHelix(), []);
  const sphereGeometry = React.useMemo(() => new THREE.SphereGeometry(0.085, 10, 10), []);
  const rungGeometry = React.useMemo(() => new THREE.CylinderGeometry(0.012, 0.012, 1, 5), []);
  const nodeMaterial = React.useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: "#38bdf8",
        emissive: "#0ea5e9",
        emissiveIntensity: 0.32,
        roughness: 0.3,
        metalness: 0.15,
      }),
    []
  );
  const rungMaterial = React.useMemo(
    () => new THREE.MeshStandardMaterial({ color: "#52525b", roughness: 0.6, metalness: 0.2 }),
    []
  );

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
    const rungMesh = rungs.current;
    if (rungMesh) {
      const matrix = new THREE.Matrix4();
      const scale = new THREE.Vector3(1, 1, 1);
      data.rungs.forEach((rung, index) => {
        scale.set(1, rung.length, 1);
        matrix.compose(rung.mid, rung.quaternion, scale);
        rungMesh.setMatrixAt(index, matrix);
      });
      rungMesh.instanceMatrix.needsUpdate = true;
    }
  }, [data]);

  React.useEffect(() => {
    return () => {
      sphereGeometry.dispose();
      rungGeometry.dispose();
      nodeMaterial.dispose();
      rungMaterial.dispose();
    };
  }, [sphereGeometry, rungGeometry, nodeMaterial, rungMaterial]);

  useFrame((state, delta) => {
    if (document.hidden) return;
    if (spin.current) spin.current.rotation.y += delta * 0.16;
    if (parallax.current) {
      const targetY = state.pointer.x * 0.2;
      const targetX = -state.pointer.y * 0.12;
      parallax.current.rotation.y += (targetY - parallax.current.rotation.y) * 0.045;
      parallax.current.rotation.x += (targetX - parallax.current.rotation.x) * 0.045;
    }
  });

  return (
    <group ref={parallax}>
      <group ref={spin} rotation={[0.24, -0.4, 0.08]}>
        <instancedMesh ref={spheres} args={[undefined, undefined, NODES * 2]} geometry={sphereGeometry} material={nodeMaterial} />
        <instancedMesh ref={rungs} args={[undefined, undefined, RUNGS]} geometry={rungGeometry} material={rungMaterial} />
      </group>
    </group>
  );
}

export function HeroHelix3D({ className }: { className?: string }) {
  return (
    <div className={className} data-testid="hero-helix">
      <Canvas
        dpr={[1, 1.5]}
        camera={{ position: [0, 0, 9], fov: 42 }}
        gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        style={{ background: "transparent" }}
      >
        <ambientLight intensity={0.65} />
        <directionalLight position={[4, 6, 6]} intensity={1.8} color="#e0f2fe" />
        <pointLight position={[-4, -2, 4]} intensity={16} distance={12} color="#38bdf8" />
        <Helix />
      </Canvas>
    </div>
  );
}
