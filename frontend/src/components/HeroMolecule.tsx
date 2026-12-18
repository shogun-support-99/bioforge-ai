import { useEffect, useRef, useState } from "react";
import { Box, Move3D } from "lucide-react";
import { useTheme } from "@/context/ThemeContext";

type ThemePaint = (dark: boolean) => void;

/** Helix constants — 2,284 stipple particles + 130 hairline rung filaments. */
const HELIX_RADIUS = 1.32;
const HELIX_HEIGHT = 7.0;
const HELIX_TURNS = 3.15;
const BACKBONE_PER_STRAND = 820;
const RUNG_COUNT = 26;
const RUNG_PARTICLES = 13;
const POCKET_PARTICLES = 96;
const AMBIENT_PARTICLES = 210;
const PARTICLE_COUNT =
  BACKBONE_PER_STRAND * 2 + RUNG_COUNT * RUNG_PARTICLES + POCKET_PARTICLES + AMBIENT_PARTICLES;
const RUNG_SEGMENTS = 5;
const LINE_SEGMENTS = RUNG_COUNT * RUNG_SEGMENTS;
const TILT_Z = -0.48;

const VERTEX_SHADER = /* glsl */ `
  uniform float uTime;
  uniform float uPulse;
  uniform float uHeight;
  uniform vec3 uColorA;
  uniform vec3 uColorB;
  uniform vec3 uColorPocket;
  attribute float aTint;
  attribute float aScale;
  attribute float aPocket;
  attribute float aSeed;
  attribute float aAlpha;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    float depth = max(0.001, -mvPosition.z);

    float pulse = sin(uTime * 1.65 + aSeed * 6.2831853) * 0.5 + 0.5;
    vec3 base = mix(uColorA, uColorB, clamp(aTint, 0.0, 1.0));
    base = mix(base, uColorPocket, aPocket * 0.9);
    float energy = 1.0 + aPocket * (0.5 + pulse * 0.6 * uPulse);

    vColor = base * energy;
    float depthFade = 1.0 - smoothstep(8.0, 15.0, depth) * 0.55;
    vAlpha = aAlpha * depthFade;

    float pointSize = aScale * (uHeight * 0.5 / depth) * 0.155;
    gl_PointSize = clamp(pointSize, 1.0, 18.0);
    gl_Position = projectionMatrix * mvPosition;
  }
`;

const FRAGMENT_SHADER = /* glsl */ `
  uniform float uOpacity;
  varying vec3 vColor;
  varying float vAlpha;

  void main() {
    vec2 centered = gl_PointCoord - 0.5;
    float radius = length(centered);
    float edge = smoothstep(0.5, 0.43, radius);
    if (edge <= 0.001) discard;
    gl_FragColor = vec4(vColor, vAlpha * edge * uOpacity);
    #include <colorspace_fragment>
  }
`;

function mulberry32(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

export function HeroMolecule() {
  const hostRef = useRef<HTMLDivElement>(null);
  const paintThemeRef = useRef<ThemePaint | null>(null);
  const renderOnceRef = useRef<(() => void) | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { theme } = useTheme();
  const dark = theme === "carbon";
  const darkRef = useRef(dark);
  darkRef.current = dark;

  useEffect(() => {
    paintThemeRef.current?.(dark);
    renderOnceRef.current?.();
  }, [dark]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let cancelled = false;
    let renderer: import("three").WebGLRenderer | null = null;
    let frame = 0;
    let running = false;
    let visible = true;
    let intersection: IntersectionObserver | null = null;
    let resize: ResizeObserver | null = null;
    let removeListeners = () => undefined;

    void import("three")
      .then((THREE) => {
        if (cancelled || !hostRef.current) return;
        const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const hoverCapable = window.matchMedia("(hover: hover)").matches;

        const scene = new THREE.Scene();
        const background = new THREE.Color("#09090B");
        scene.background = background;

        const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 60);
        camera.position.set(0, 0, 12.5);
        camera.lookAt(0, 0, 0);

        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "low-power" });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
        renderer.outputColorSpace = THREE.SRGBColorSpace;
        renderer.toneMapping = THREE.NoToneMapping;
        renderer.shadowMap.enabled = false;

        const canvas = renderer.domElement;
        canvas.dataset.testid = "hero-3d-canvas";
        canvas.dataset.frames = "0";
        canvas.dataset.disposed = "false";
        canvas.dataset.particles = String(PARTICLE_COUNT);
        canvas.setAttribute("role", "img");
        canvas.setAttribute(
          "aria-label",
          "Cinematic point-cloud DNA double helix built from " +
            PARTICLE_COUNT.toLocaleString("en-US") +
            " stipple particles, with a pulsing ATP-site binding pocket."
        );
        canvas.style.display = "block";
        canvas.style.width = "100%";
        canvas.style.height = "100%";
        canvas.style.pointerEvents = "auto";
        hostRef.current.appendChild(canvas);

        // ---- Deterministic stipple cloud -------------------------------------
        const random = mulberry32(0x8f3a21);
        const positions = new Float32Array(PARTICLE_COUNT * 3);
        const tints = new Float32Array(PARTICLE_COUNT);
        const scales = new Float32Array(PARTICLE_COUNT);
        const pocketFlags = new Float32Array(PARTICLE_COUNT);
        const seeds = new Float32Array(PARTICLE_COUNT);
        const baseAlphas = new Float32Array(PARTICLE_COUNT);
        let cursor = 0;

        const pushParticle = (
          x: number,
          y: number,
          z: number,
          tint: number,
          scale: number,
          pocket: number,
          alpha: number
        ) => {
          const i3 = cursor * 3;
          positions[i3] = x;
          positions[i3 + 1] = y;
          positions[i3 + 2] = z;
          tints[cursor] = Math.max(0, Math.min(1, tint));
          scales[cursor] = scale;
          pocketFlags[cursor] = pocket;
          seeds[cursor] = random();
          baseAlphas[cursor] = alpha;
          cursor += 1;
        };

        // Two twisting backbone clouds with occasional nucleotide satellites.
        for (let strand = 0; strand < 2; strand += 1) {
          for (let i = 0; i < BACKBONE_PER_STRAND; i += 1) {
            const t = (i + random() * 0.85) / BACKBONE_PER_STRAND;
            const angle = strand * Math.PI + t * Math.PI * 2 * HELIX_TURNS + (random() - 0.5) * 0.09;
            const satellite = random() < 0.16;
            const radial =
              HELIX_RADIUS +
              (random() - 0.5) * 0.12 +
              (satellite ? (random() < 0.5 ? -1 : 1) * (0.1 + random() * 0.28) : 0);
            const x = Math.cos(angle) * radial;
            const z = Math.sin(angle) * radial + (random() - 0.5) * 0.05;
            const y = (t - 0.5) * HELIX_HEIGHT + (random() - 0.5) * 0.07;
            const tint = strand + (random() - 0.5) * 0.3;
            const node = !satellite && random() < 0.08 ? 0.75 : 0;
            const scale = (satellite ? 0.42 : 0.68) + random() * (satellite ? 0.4 : 0.85) + node;
            pushParticle(x, y, z, tint, scale, 0, 0.9 + random() * 0.1);
          }
        }

        // Base-pair stipple rungs spanning the two backbones.
        for (let rung = 0; rung < RUNG_COUNT; rung += 1) {
          const t = (rung + 0.5) / RUNG_COUNT;
          const angle = t * Math.PI * 2 * HELIX_TURNS;
          const ax = Math.cos(angle) * HELIX_RADIUS;
          const az = Math.sin(angle) * HELIX_RADIUS;
          const y = (t - 0.5) * HELIX_HEIGHT;
          for (let s = 0; s < RUNG_PARTICLES; s += 1) {
            const u = (s + random() * 0.8) / RUNG_PARTICLES;
            pushParticle(
              ax + (-2 * ax) * u + (random() - 0.5) * 0.045,
              y + (random() - 0.5) * 0.045,
              az + (-2 * az) * u + (random() - 0.5) * 0.045,
              0.3 + random() * 0.4,
              0.48 + random() * 0.45,
              0,
              0.72 + random() * 0.18
            );
          }
        }

        // Focal ATP-site cluster tucked into the front groove of the helix.
        const pocketT = 0.664;
        const pocketAngle = pocketT * Math.PI * 2 * HELIX_TURNS + 0.42;
        const pocketX = Math.cos(pocketAngle) * 1.18;
        const pocketY = (pocketT - 0.5) * HELIX_HEIGHT + 0.12;
        const pocketZ = Math.sin(pocketAngle) * 1.18 + 0.18;
        for (let i = 0; i < POCKET_PARTICLES; i += 1) {
          let dx = 0;
          let dy = 0;
          let dz = 0;
          let length = 0;
          do {
            dx = random() * 2 - 1;
            dy = random() * 2 - 1;
            dz = random() * 2 - 1;
            length = Math.hypot(dx, dy, dz);
          } while (length > 1 || length < 0.0001);
          const spread = 0.72 + random() * 0.5;
          pushParticle(
            pocketX + dx * 0.34 * spread,
            pocketY + dy * 0.46 * spread,
            pocketZ + dz * 0.34 * spread,
            random() * 0.3,
            1.05 + random() * 1.25,
            1,
            1
          );
        }

        // Sparse ambient lattice for depth without extra draw calls.
        for (let i = 0; i < AMBIENT_PARTICLES; i += 1) {
          const t = random();
          const angle = random() * Math.PI * 2;
          const radial = HELIX_RADIUS + 0.55 + random() * 1.05;
          pushParticle(
            Math.cos(angle) * radial,
            (t - 0.5) * (HELIX_HEIGHT + 1.1),
            Math.sin(angle) * radial,
            random(),
            0.34 + random() * 0.4,
            0,
            0.26 + random() * 0.24
          );
        }

        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
        geometry.setAttribute("aTint", new THREE.BufferAttribute(tints, 1));
        geometry.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
        geometry.setAttribute("aPocket", new THREE.BufferAttribute(pocketFlags, 1));
        geometry.setAttribute("aSeed", new THREE.BufferAttribute(seeds, 1));
        geometry.setAttribute("aAlpha", new THREE.BufferAttribute(baseAlphas, 1));
        geometry.computeBoundingSphere();

        const uniforms = {
          uTime: { value: 0 },
          uPulse: { value: reduced ? 0 : 1 },
          uHeight: { value: 700 },
          uColorA: { value: new THREE.Color("#6D28D9") },
          uColorB: { value: new THREE.Color("#0D9488") },
          uColorPocket: { value: new THREE.Color("#4C1D95") },
          uOpacity: { value: 0.96 },
        };
        const pointsMaterial = new THREE.ShaderMaterial({
          uniforms,
          vertexShader: VERTEX_SHADER,
          fragmentShader: FRAGMENT_SHADER,
          transparent: true,
          depthWrite: false,
          blending: THREE.NormalBlending,
        });
        const points = new THREE.Points(geometry, pointsMaterial);
        points.frustumCulled = false;

        // ---- Hairline base-pair filaments ------------------------------------
        const linePositions = new Float32Array(LINE_SEGMENTS * 6);
        const lineTints = new Float32Array(LINE_SEGMENTS * 2);
        const lineColors = new Float32Array(LINE_SEGMENTS * 6);
        let lineCursor = 0;
        let tintCursor = 0;
        for (let rung = 0; rung < RUNG_COUNT; rung += 1) {
          const t = (rung + 0.5) / RUNG_COUNT;
          const angle = t * Math.PI * 2 * HELIX_TURNS;
          const ax = Math.cos(angle) * HELIX_RADIUS;
          const az = Math.sin(angle) * HELIX_RADIUS;
          const y = (t - 0.5) * HELIX_HEIGHT;
          for (let segment = 0; segment < RUNG_SEGMENTS; segment += 1) {
            const u0 = segment / RUNG_SEGMENTS;
            const u1 = (segment + 1) / RUNG_SEGMENTS;
            linePositions[lineCursor] = ax + (-2 * ax) * u0;
            linePositions[lineCursor + 1] = y;
            linePositions[lineCursor + 2] = az + (-2 * az) * u0 + Math.sin(u0 * Math.PI) * 0.04;
            linePositions[lineCursor + 3] = ax + (-2 * ax) * u1;
            linePositions[lineCursor + 4] = y;
            linePositions[lineCursor + 5] = az + (-2 * az) * u1 + Math.sin(u1 * Math.PI) * 0.04;
            lineCursor += 6;
            lineTints[tintCursor] = u0;
            lineTints[tintCursor + 1] = u1;
            tintCursor += 2;
          }
        }
        const lineGeometry = new THREE.BufferGeometry();
        lineGeometry.setAttribute("position", new THREE.BufferAttribute(linePositions, 3));
        const lineColorAttribute = new THREE.BufferAttribute(lineColors, 3);
        lineColorAttribute.setUsage(THREE.DynamicDrawUsage);
        lineGeometry.setAttribute("color", lineColorAttribute);
        const lineMaterial = new THREE.LineBasicMaterial({
          vertexColors: true,
          transparent: true,
          opacity: 0.24,
          depthWrite: false,
        });
        const rungs = new THREE.LineSegments(lineGeometry, lineMaterial);
        rungs.frustumCulled = false;

        const helix = new THREE.Group();
        helix.add(points);
        helix.add(rungs);
        const rig = new THREE.Group();
        rig.rotation.set(0.06, -0.18, TILT_Z);
        rig.add(helix);
        scene.add(rig);

        // Soft halo, procedural texture only — no post-processing passes.
        const glowCanvas = document.createElement("canvas");
        glowCanvas.width = 256;
        glowCanvas.height = 256;
        const glowContext = glowCanvas.getContext("2d");
        if (glowContext) {
          const gradient = glowContext.createRadialGradient(128, 128, 10, 128, 128, 128);
          gradient.addColorStop(0, "rgba(255,255,255,0.62)");
          gradient.addColorStop(0.42, "rgba(255,255,255,0.2)");
          gradient.addColorStop(1, "rgba(255,255,255,0)");
          glowContext.fillStyle = gradient;
          glowContext.fillRect(0, 0, 256, 256);
        }
        const glowTexture = new THREE.CanvasTexture(glowCanvas);
        glowTexture.colorSpace = THREE.SRGBColorSpace;
        const glowMaterial = new THREE.SpriteMaterial({
          map: glowTexture,
          transparent: true,
          depthWrite: false,
          opacity: 0.34,
        });
        const glow = new THREE.Sprite(glowMaterial);
        glow.position.set(0.25, 0.4, -3.4);
        glow.scale.set(10, 7.6, 1);
        scene.add(glow);

        // ---- Theme without recreating the WebGL context ----------------------
        const themePalette = (isDark: boolean) =>
          isDark
            ? {
                bg: "#09090B",
                colorA: "#818CF8",
                colorB: "#22D3EE",
                colorPocket: "#A5F3FC",
                opacity: 0.8,
                blending: THREE.AdditiveBlending,
                lineA: "#818CF8",
                lineB: "#22D3EE",
                lineOpacity: 0.22,
                glow: "#312E81",
                glowOpacity: 0.4,
              }
            : {
                bg: "#F8FAFC",
                colorA: "#6D28D9",
                colorB: "#0D9488",
                colorPocket: "#4C1D95",
                opacity: 0.96,
                blending: THREE.NormalBlending,
                lineA: "#5B21B6",
                lineB: "#0F766E",
                lineOpacity: 0.26,
                glow: "#C7D2FE",
                glowOpacity: 0.12,
              };

        const applyTheme = (isDark: boolean) => {
          const palette = themePalette(isDark);
          background.set(palette.bg);
          uniforms.uColorA.value.set(palette.colorA);
          uniforms.uColorB.value.set(palette.colorB);
          uniforms.uColorPocket.value.set(palette.colorPocket);
          uniforms.uOpacity.value = palette.opacity;
          pointsMaterial.blending = palette.blending;
          pointsMaterial.needsUpdate = true;
          lineMaterial.blending = palette.blending;
          lineMaterial.opacity = palette.lineOpacity;
          lineMaterial.needsUpdate = true;
          glowMaterial.color.set(palette.glow);
          glowMaterial.opacity = palette.glowOpacity;
          glowMaterial.blending = palette.blending;
          glowMaterial.needsUpdate = true;

          const colorA = new THREE.Color(palette.lineA);
          const colorB = new THREE.Color(palette.lineB);
          const vertex = new THREE.Color();
          for (let i = 0; i < lineTints.length; i += 1) {
            vertex.copy(colorA).lerp(colorB, lineTints[i]);
            lineColors[i * 3] = vertex.r;
            lineColors[i * 3 + 1] = vertex.g;
            lineColors[i * 3 + 2] = vertex.b;
          }
          lineColorAttribute.needsUpdate = true;
        };
        applyTheme(darkRef.current);
        paintThemeRef.current = applyTheme;

        let frameCount = 0;
        let previousTime = performance.now();
        let spin = 0;
        let parallaxTargetX = 0;
        let parallaxTargetY = 0;
        let parallaxX = 0;
        let parallaxY = 0;

        const render = () => renderer?.render(scene, camera);
        renderOnceRef.current = render;

        const drawingSize = new THREE.Vector2();
        const resizeCanvas = () => {
          if (!renderer || !hostRef.current) return;
          const width = Math.max(1, hostRef.current.clientWidth);
          const height = Math.max(1, hostRef.current.clientHeight);
          const aspect = width / height;
          camera.aspect = aspect;
          camera.updateProjectionMatrix();
          rig.scale.setScalar(Math.min(1.02, Math.max(0.78, 0.7 + aspect * 0.2)));
          renderer.setSize(width, height, false);
          renderer.getDrawingBufferSize(drawingSize);
          uniforms.uHeight.value = drawingSize.y;
          render();
        };
        resize = new ResizeObserver(resizeCanvas);
        resize.observe(host);
        resizeCanvas();

        const tick = (now: number) => {
          frame = 0;
          if (!running || cancelled || !renderer) return;
          const delta = Math.min(0.05, (now - previousTime) / 1000);
          previousTime = now;

          spin += delta * 1.5;
          helix.rotation.y = spin;
          const ease = 1 - Math.pow(0.001, delta);
          parallaxX += (parallaxTargetX - parallaxX) * ease;
          parallaxY += (parallaxTargetY - parallaxY) * ease;
          rig.rotation.x = 0.06 + parallaxX * 0.1;
          rig.rotation.y = -0.18 + parallaxY * 0.16;
          uniforms.uTime.value = now * 0.001;
          render();

          frameCount += 1;
          if (frameCount % 10 === 0) canvas.dataset.frames = String(frameCount);
          frame = window.requestAnimationFrame(tick);
        };

        const syncAnimation = () => {
          const shouldRun = visible && !document.hidden;
          running = shouldRun;
          if (shouldRun && !frame) {
            previousTime = performance.now();
            frame = window.requestAnimationFrame(tick);
          } else if (!shouldRun && frame) {
            window.cancelAnimationFrame(frame);
            frame = 0;
          }
        };
        intersection = new IntersectionObserver(
          ([entry]) => {
            visible = entry.isIntersecting;
            syncAnimation();
          },
          { threshold: 0.04 }
        );
        intersection.observe(host);
        document.addEventListener("visibilitychange", syncAnimation);

        const pointerMove = (event: PointerEvent) => {
          const rect = host.getBoundingClientRect();
          if (rect.width < 1 || rect.height < 1) return;
          parallaxTargetY = Math.max(-1, Math.min(1, ((event.clientX - rect.left) / rect.width) * 2 - 1));
          parallaxTargetX = Math.max(-1, Math.min(1, ((event.clientY - rect.top) / rect.height) * 2 - 1));
        };
        const pointerLeave = () => {
          parallaxTargetX = 0;
          parallaxTargetY = 0;
        };
        if (hoverCapable && !reduced) {
          host.addEventListener("pointermove", pointerMove);
          host.addEventListener("pointerleave", pointerLeave);
        }
        removeListeners = () => {
          document.removeEventListener("visibilitychange", syncAnimation);
          host.removeEventListener("pointermove", pointerMove);
          host.removeEventListener("pointerleave", pointerLeave);
        };

        syncAnimation();
        render();
        canvas.dataset.frames = reduced ? "1" : "0";
        setReady(true);

        (host as HTMLDivElement & { __bfDispose?: () => void }).__bfDispose = () => {
          scene.traverse((object) => {
            const node = object as unknown as {
              geometry?: { dispose: () => void };
              material?:
                | { dispose: () => void; map?: { dispose: () => void } }
                | Array<{ dispose: () => void; map?: { dispose: () => void } }>;
            };
            node.geometry?.dispose();
            const materials = Array.isArray(node.material) ? node.material : node.material ? [node.material] : [];
            materials.forEach((material) => {
              material.map?.dispose();
              material.dispose();
            });
          });
        };
      })
      .catch(() => {
        if (!cancelled) setError("Interactive 3D is unavailable in this browser.");
      });

    return () => {
      cancelled = true;
      running = false;
      window.cancelAnimationFrame(frame);
      intersection?.disconnect();
      resize?.disconnect();
      removeListeners();
      (host as HTMLDivElement & { __bfDispose?: () => void }).__bfDispose?.();
      if (renderer) {
        const canvas = renderer.domElement;
        renderer.dispose();
        renderer.forceContextLoss();
        canvas.dataset.disposed = "true";
        canvas.remove();
      }
      paintThemeRef.current = null;
      renderOnceRef.current = null;
    };
  }, []);

  return (
    <section
      data-testid="hero-molecule"
      aria-label="Cinematic 3D particle-cloud helix showcase"
      className="bf-hero-tilt relative overflow-hidden rounded-xl border border-hairline bg-canvas shadow-panel"
    >
      <div className="pointer-events-none absolute inset-x-0 top-0 z-20 flex items-start justify-between gap-2 p-4">
        <div className="min-w-0 flex-1 pr-1">
          <div className="eyebrow flex items-center gap-1.5">
            <Box className="h-3.5 w-3.5 text-accent-strong" /> Cinematic particle helix
          </div>
          <div className="mt-1 text-[10px] text-muted">2,284-point stipple · ATP-site pocket</div>
        </div>
        <span
          aria-label="Hover to tilt the helix"
          title="Hover to tilt the helix"
          className="glass hidden shrink-0 items-center gap-1 rounded-full px-2 py-1 text-[9px] font-medium text-muted [@media(hover:hover)]:inline-flex"
        >
          <Move3D className="h-3 w-3" /> Hover to tilt
        </span>
      </div>

      <div ref={hostRef} className="h-[310px] w-full sm:h-[350px]" />

      <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-24 bg-gradient-to-b from-canvas via-canvas/85 to-transparent" />
      <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-16 bg-gradient-to-t from-canvas/90 to-transparent" />

      {!ready && !error && (
        <div className="absolute inset-0 grid place-items-center text-[10px] font-medium uppercase tracking-[0.12em] text-muted">
          Preparing particle helix
        </div>
      )}
      {error && <div className="absolute inset-0 grid place-items-center px-6 text-center text-xs text-muted">{error}</div>}

      <div className="pointer-events-none absolute inset-0 z-10">
        <div className="bf-float glass absolute left-3 top-[82px] rounded-full px-2.5 py-1.5 shadow-panel" style={{ "--bf-delay": "200ms" } as React.CSSProperties}>
          <span className="mono-num text-[9px] font-semibold text-ink">EGFR WT · -7.78 kcal/mol</span>
        </div>
        <div className="bf-float glass absolute bottom-4 left-3 rounded-full px-2.5 py-1.5 shadow-panel" style={{ "--bf-delay": "900ms" } as React.CSSProperties}>
          <span className="mono-num text-[9px] font-semibold text-ink">Tox21 AUC · 0.818</span>
        </div>
        <div className="bf-float glass absolute bottom-4 right-3 rounded-full px-2.5 py-1.5 shadow-panel" style={{ "--bf-delay": "1500ms" } as React.CSSProperties}>
          <span className="mono-num text-[9px] font-semibold text-ink">hERG AUC · 0.868</span>
        </div>
      </div>
    </section>
  );
}
