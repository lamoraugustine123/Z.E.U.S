import { useEffect, useRef, useState, useMemo } from "react";
import * as THREE from "three";

type ReactorState = "idle" | "thinking" | "speaking";

interface ReactorProps {
  state: ReactorState;
  audioLevel?: number;
  compact?: boolean;
}

const STATE_COLORS = {
  idle: { primary: 0x007777, secondary: 0x005555, glow: 0x00aaaa, emissive: 0x004444 },
  thinking: { primary: 0x770000, secondary: 0x550000, glow: 0x990000, emissive: 0x440000 },
  speaking: { primary: 0xaa8800, secondary: 0x886600, glow: 0xccaa00, emissive: 0x664400 },
};

const STATE_LABELS = {
  idle: "WAITING",
  thinking: "THINKING",
  speaking: "SPEAKING",
};

interface RingData {
  mesh: THREE.Mesh;
  tickMeshes: THREE.Mesh[];
  baseRadius: number;
  rotationSpeed: THREE.Vector3;
  tilt: THREE.Vector3;
  pulsePhase: number;
  color: THREE.Color;
  thickness: number;
  material: THREE.MeshBasicMaterial;
  tickPhase: number;
  scanAngle: number;
}

interface ParticleData {
  position: THREE.Vector3;
  velocity: THREE.Vector3;
  ringIndex: number;
  size: number;
  baseAngle: number;
  color: THREE.Color;
  phase: number;
  life: number;
  maxLife: number;
}

interface TechElement {
  mesh: THREE.Mesh | THREE.Line | THREE.LineSegments;
  type: 'scan' | 'hud' | 'arc' | 'rod' | 'field';
  phase: number;
  speed: number;
}

export default function Reactor({ state, audioLevel = 0, compact = false }: ReactorProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>();
  const timeRef = useRef(0);
  const ringsRef = useRef<RingData[]>([]);
  const particlesRef = useRef<ParticleData[]>([]);
  const techElementsRef = useRef<TechElement[]>([]);
  const sceneRef = useRef<THREE.Scene>();
  const cameraRef = useRef<THREE.OrthographicCamera>();
  const rendererRef = useRef<THREE.WebGLRenderer>();
  const coreMeshRef = useRef<THREE.Mesh>();
  const coreGlowRef = useRef<THREE.Mesh>();
  const coreInnerGlowRef = useRef<THREE.Mesh>();
  const coreHeartbeatRef = useRef<THREE.Mesh>();
  const energyLinesRef = useRef<THREE.Line[]>([]);
  const particleSystemRef = useRef<THREE.Points>();
  const [, setSize] = useState({ width: 0, height: 0 });
  const mouseRef = useRef({ x: 0, y: 0 });
  const prevStateRef = useRef(state);
  const startupPhaseRef = useRef(1);
  const colorTransitionRef = useRef<{
    active: boolean;
    progress: number;
    fromColors: { primary: number; glow: number }[];
    toColors: { primary: number; glow: number };
  }>({ active: false, progress: 0, fromColors: [], toColors: { primary: 0, glow: 0 } });

  const colors = useMemo(() => STATE_COLORS[state], [state]);

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const rect = container.getBoundingClientRect();
    const width = rect.width;
    const height = rect.height;
    setSize({ width, height });

    // Scene
    const scene = new THREE.Scene();
    sceneRef.current = scene;

    // Camera - perfectly centered orthographic
    const frustumSize = Math.min(width, height) * 0.7;
    const camera = new THREE.OrthographicCamera(
      -frustumSize / 2,
      frustumSize / 2,
      frustumSize / 2,
      -frustumSize / 2,
      -1000,
      1000
    );
    camera.position.set(0, 0, 100);
    camera.lookAt(0, 0, 0);
    cameraRef.current = camera;

    // Renderer
    const renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      premultipliedAlpha: true,
    });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.autoClear = true;
    rendererRef.current = renderer;

    // Initialize all systems
    initRings(width, height);
    initParticles();
    initCore();
    initEnergyLines();
    initTechElements();

    // Mouse parallax
    const handleMouseMove = (e: MouseEvent) => {
      const rect = container.getBoundingClientRect();
      mouseRef.current.x = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      mouseRef.current.y = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    };
    container.addEventListener("mousemove", handleMouseMove);

    // Animation loop
    function animate() {
      timeRef.current += 0.016;
      const time = timeRef.current;
      const ct = colorTransitionRef.current;

      // Startup sequence
      if (startupPhaseRef.current > 0) {
        startupPhaseRef.current = Math.max(0, startupPhaseRef.current - 0.008);
      }

      // State change trigger
      if (state !== prevStateRef.current) {
        startupPhaseRef.current = 1;
        // Start color transition (3 seconds)
        colorTransitionRef.current = {
          active: true,
          progress: 0,
          fromColors: ringsRef.current.map(r => ({
            primary: r.color.getHex(),
            glow: r.material.color.getHex(),
          })),
          toColors: {
            primary: colors.primary,
            glow: colors.glow,
          },
        };
        prevStateRef.current = state;
      }

      // Update color transition progress
      if (colorTransitionRef.current.active) {
        colorTransitionRef.current.progress = Math.min(1, colorTransitionRef.current.progress + 0.0055); // ~3 seconds at 60fps
        if (colorTransitionRef.current.progress >= 1) {
          colorTransitionRef.current.active = false;
        }
      }

      // Update rings
      ringsRef.current.forEach((ring, i) => {
        const progress = i / Math.max(ringsRef.current.length - 1, 1);
        const isOuter = i === ringsRef.current.length - 1;
        const isInner = i === 0;
        
        // Each ring responds differently to state - unique personality - AMPED UP
        const ringPersonality = 0.7 + (i * 0.12) + Math.sin(i * 2.3) * 0.08; // 0.7-1.2 range
        const stateMultiplier = state === "thinking" 
          ? 4.0 + progress * 2.0 + ringPersonality * 1.0    // inner rings think faster - CRAZY
          : state === "speaking" 
            ? 6.0 + (1 - progress) * 3.0 + ringPersonality * 1.5  // outer rings speak louder - INSANE
            : 1;
        
        ring.mesh.rotation.x += ring.rotationSpeed.x * stateMultiplier;
        ring.mesh.rotation.y += ring.rotationSpeed.y * stateMultiplier;
        ring.mesh.rotation.z += ring.rotationSpeed.z * stateMultiplier;

        // Micro-vibration (classic liveness)
        const microJitter = (Math.sin(time * 37 + i * 7) * 0.0008 + Math.sin(time * 53 + i * 11) * 0.0005);
        ring.mesh.rotation.x += microJitter;
        ring.mesh.rotation.y += microJitter * 0.7;

        // Subtle tilt oscillation
        ring.mesh.rotation.x += Math.sin(time * 0.4 + ring.pulsePhase) * ring.tilt.x * 0.03;
        ring.mesh.rotation.y += Math.cos(time * 0.6 + ring.pulsePhase) * ring.tilt.y * 0.03;

        // Pulse scale with breathing
        const breathCycle = Math.sin(time * 0.8) * 0.02 + Math.sin(time * 1.3) * 0.01;
        const pulseIntensity = state === "thinking" ? 0.35 + Math.sin(time * 2) * 0.2 : 0.12;
        const speakIntensity = state === "speaking" ? audioLevel * 1.5 : 0;
        const scale = 1 + breathCycle + pulseIntensity * 0.18 + speakIntensity * 0.15;
        ring.mesh.scale.setScalar(scale);

        // Opacity pulse with power fluctuation
        const powerFlux = 1 + Math.sin(time * 7.3 + i * 2) * 0.03 + Math.sin(time * 11.7 + i * 3) * 0.02;
        const baseOpacity = isOuter ? 0.45 : isInner ? 0.28 : 0.22 + progress * 0.15;
        ring.material.opacity = baseOpacity * (0.7 + pulseIntensity * 0.4 + speakIntensity * 0.3) * powerFlux;
        
        // Color transition (3s smooth flow)
        if (ct.active) {
          const from = ct.fromColors[i] || { primary: ring.color.getHex(), glow: ring.material.color.getHex() };
          const toPrimary = new THREE.Color(ct.toColors.primary);
          const toGlow = new THREE.Color(ct.toColors.glow);
          // Smoothstep for natural easing
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          ring.material.color.lerpColors(
            new THREE.Color(from.glow),
            state === "speaking" && speakIntensity > 0.3 ? toGlow : toPrimary,
            eased
          );
        } else {
          // Normal state color behavior
          if (state === "speaking" && speakIntensity > 0.3) {
            ring.material.color.lerp(new THREE.Color(colors.glow), speakIntensity * 0.3);
          } else {
            ring.material.color.lerp(ring.color, 0.05); // Slower return for stability
          }
        }

        // Animate tick marks (tech)
        ring.tickMeshes.forEach((tick, ti) => {
          tick.rotation.z = ring.mesh.rotation.z + (ti / ring.tickMeshes.length) * Math.PI * 2;
          const tickAlpha = 0.15 + Math.sin(time * 3 + ring.tickPhase + ti * 0.5) * 0.1;
          (tick.material as THREE.MeshBasicMaterial).opacity = tickAlpha * (0.5 + progress * 0.5);
        });

        // Scan beam - FASTER
        ring.scanAngle += 0.025 * (state === "thinking" ? 3 : state === "speaking" ? 5 : 2);
        if (ring.scanAngle > Math.PI * 2) ring.scanAngle -= Math.PI * 2;
      });

      // Core pulse - HEARTBEAT double-tap rhythm - OVERDRIVEN
      if (coreMeshRef.current) {
        const heartbeat = Math.sin(time * 4) * 0.5 + Math.sin(time * 8) * 0.3; // double tap
        const breath = Math.sin(time * 0.7) * 0.15;
        const pulseIntensity = state === "thinking" ? 0.6 + Math.sin(time * 2) * 0.35 : 0.25;
        const speakIntensity = state === "speaking" ? audioLevel * 2.0 : 0;
        
        const scale = 1 + breath + heartbeat * 0.15 + pulseIntensity * 0.5 + speakIntensity * 0.35;
        coreMeshRef.current.scale.setScalar(scale);
        
        const coreMaterial = coreMeshRef.current.material as THREE.MeshBasicMaterial;
        coreMaterial.opacity = 0.7 + heartbeat * 0.15 + pulseIntensity * 0.35 + speakIntensity * 0.3;
        
        // Core color transition
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          coreMaterial.color.lerpColors(
            new THREE.Color(colors.primary),
            state === "speaking" && speakIntensity > 0.3 ? new THREE.Color(colors.glow) : new THREE.Color(ct.toColors.primary),
            eased
          );
        } else {
          if (state === "speaking" && speakIntensity > 0.3) {
            coreMaterial.color.lerp(new THREE.Color(colors.glow), speakIntensity * 0.4);
          } else {
            coreMaterial.color.lerp(new THREE.Color(colors.primary), 0.05);
          }
        }

        // Animate center core (white-hot fusion point) - BLINDING
        const centerCore = (coreMeshRef.current as any).centerCore;
        if (centerCore) {
          const centerScale = 1 + heartbeat * 0.25 + speakIntensity * 0.2 + pulseIntensity * 0.1;
          centerCore.scale.setScalar(centerScale);
          centerCore.material.opacity = 0.95 + heartbeat * 0.05 + speakIntensity * 0.05;
        }
      }

      // Core heartbeat mesh (separate pulsing ring) - VIOLENT PULSE
      if (coreHeartbeatRef.current) {
        const hb = Math.sin(time * 4) * 0.5 + Math.sin(time * 8) * 0.3;
        const scale = 1 + hb * 0.5;
        coreHeartbeatRef.current.scale.setScalar(scale);
        const mat = coreHeartbeatRef.current.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.4 + Math.abs(hb) * 0.6;
      }

      // Speak intensity for core glow layers
      const speakIntensity = state === "speaking" ? audioLevel * 2.0 : 0;
      const speakPulse = speakIntensity * 2.0;

      // Core glow layers - ALL coronae pulse together - INSANE INTENSITY
      const pulseIntensity = state === "thinking" ? 0.8 + Math.sin(time * 2) * 0.4 : 0.3;
      const globalPulse = 1 + Math.sin(time * 1.7) * 0.15 + Math.sin(time * 3.3) * 0.08;

      // Inner corona (bright, tight) - BLAZING
      const innerCorona = (coreMeshRef.current as any).innerCorona;
      if (innerCorona) {
        const scale = 1 + pulseIntensity * 0.8 + speakPulse * 0.6;
        innerCorona.scale.setScalar(scale * globalPulse);
        const mat = innerCorona.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.85 + pulseIntensity * 0.3 + speakPulse * 0.2 + Math.sin(time * 2.1) * 0.08;
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          mat.color.lerpColors(new THREE.Color(colors.primary), new THREE.Color(ct.toColors.glow), eased);
        }
      }

      // Core inner glow - INTENSE
      if (coreInnerGlowRef.current) {
        const scale = 1 + pulseIntensity * 1.0 + speakPulse * 0.5;
        coreInnerGlowRef.current.scale.setScalar(scale * globalPulse);
        const mat = coreInnerGlowRef.current.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.75 + pulseIntensity * 0.3 + speakPulse * 0.2 + Math.sin(time * 2.9) * 0.1;
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          mat.color.lerpColors(new THREE.Color(colors.primary), new THREE.Color(ct.toColors.glow), eased);
        }
      }

      // Mid corona - BURNING
      const midCorona = (coreMeshRef.current as any).midCorona;
      if (midCorona) {
        const scale = 1 + pulseIntensity * 1.2 + speakPulse * 0.7;
        midCorona.scale.setScalar(scale * globalPulse);
        const mat = midCorona.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.55 + pulseIntensity * 0.25 + speakPulse * 0.18 + Math.sin(time * 2.5) * 0.06;
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          mat.color.lerpColors(new THREE.Color(colors.primary), new THREE.Color(ct.toColors.glow), eased);
        }
      }

      // Core outer glow - EXPLOSIVE
      if (coreGlowRef.current) {
        const scale = 1 + pulseIntensity * 1.5 + speakPulse * 0.8;
        coreGlowRef.current.scale.setScalar(scale * globalPulse);
        const mat = coreGlowRef.current.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.4 + pulseIntensity * 0.25 + speakPulse * 0.15 + Math.sin(time * 3.1) * 0.08;
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          mat.color.lerpColors(new THREE.Color(colors.primary), new THREE.Color(ct.toColors.glow), eased);
        }
      }

      // Outer corona (far reach) - RADIATING
      const outerCorona = (coreMeshRef.current as any).outerCorona;
      if (outerCorona) {
        const scale = 1 + pulseIntensity * 1.0 + speakPulse * 0.6;
        outerCorona.scale.setScalar(scale * globalPulse);
        const mat = outerCorona.material as THREE.MeshBasicMaterial;
        mat.opacity = 0.25 + pulseIntensity * 0.15 + speakPulse * 0.1 + Math.sin(time * 1.3) * 0.05;
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          mat.color.lerpColors(new THREE.Color(colors.primary), new THREE.Color(ct.toColors.glow), eased);
        }
      }

      // Thinking state - extra ring rotation
      if (state === "thinking") {
        ringsRef.current.forEach((ring, i) => {
          if (i % 2 === 0) return;
          ring.mesh.rotation.z += 0.003;
        });
      }

      // Update particles with physics
      particlesRef.current.forEach((p) => {
        if (state !== "idle") {
          p.baseAngle += p.velocity.z * (state === "thinking" ? 1 : 1.8);
        }

        const ring = ringsRef.current[p.ringIndex];
        if (!ring) return;

        // Orbital mechanics with perturbation
        const radius = ring.baseRadius * 0.72 + Math.sin(time * 1.3 + p.baseAngle * 2) * 5;
        p.position.x = Math.cos(p.baseAngle) * radius;
        p.position.y = Math.sin(p.baseAngle) * radius;
        p.position.z = Math.sin(time * 0.5 + p.baseAngle) * 12;
        
        // Drift
        p.position.x += Math.sin(time * 0.7 + p.phase) * 0.5;
        p.position.y += Math.cos(time * 0.9 + p.phase) * 0.5;
        
        p.phase += 0.02;
        p.life += 0.016;
        
        // Respawn
        if (p.life > p.maxLife) {
          p.life = 0;
          p.maxLife = 10 + Math.random() * 20;
          p.baseAngle = Math.random() * Math.PI * 2;
          p.ringIndex = Math.floor(Math.random() * ringsRef.current.length);
        }
      });

      // Update particle system geometry
      if (particleSystemRef.current) {
        const positions = particleSystemRef.current.geometry.attributes.position.array as Float32Array;
        const sizes = particleSystemRef.current.geometry.attributes.size.array as Float32Array;
        const alphas = particleSystemRef.current.geometry.attributes.alpha.array as Float32Array;
        const colors3 = particleSystemRef.current.geometry.attributes.color.array as Float32Array;
        
        particlesRef.current.forEach((p, i) => {
          positions[i * 3] = p.position.x;
          positions[i * 3 + 1] = p.position.y;
          positions[i * 3 + 2] = p.position.z;
          
          const lifeAlpha = 1 - p.life / p.maxLife;
          const particleAlpha = ((state === "idle" ? 0.15 : 0.35) + Math.sin(time * 2 + p.phase) * 0.15) * lifeAlpha;
          alphas[i] = particleAlpha;
          sizes[i] = p.size * (0.6 + Math.sin(time * 1.8 + p.phase) * 0.4) * lifeAlpha;
          
          // Particle color transition
          if (ct.active) {
            const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
            const fromColor = new THREE.Color(p.color.getHex());
            const toColor = new THREE.Color(ct.toColors.glow);
            const lerped = fromColor.clone().lerp(toColor, eased * 0.8);
            colors3[i * 3] = lerped.r;
            colors3[i * 3 + 1] = lerped.g;
            colors3[i * 3 + 2] = lerped.b;
          } else {
            colors3[i * 3] = p.color.r;
            colors3[i * 3 + 1] = p.color.g;
            colors3[i * 3 + 2] = p.color.b;
          }
        });
        
        particleSystemRef.current.geometry.attributes.position.needsUpdate = true;
        particleSystemRef.current.geometry.attributes.size.needsUpdate = true;
        particleSystemRef.current.geometry.attributes.alpha.needsUpdate = true;
        particleSystemRef.current.geometry.attributes.color.needsUpdate = true;
      }

      // Camera parallax with micro-drift
      if (cameraRef.current) {
        const driftX = Math.sin(time * 0.15) * 2;
        const driftY = Math.cos(time * 0.13) * 1.5;
        cameraRef.current.position.x = mouseRef.current.x * 15 + driftX;
        cameraRef.current.position.y = -mouseRef.current.y * 15 + driftY;
        cameraRef.current.lookAt(0, 0, 0);
      }

      // Energy lines flow - animated with tech feel
      energyLinesRef.current.forEach((line, i) => {
        const material = line.material as THREE.LineBasicMaterial;
        const baseOp = 0.15 + Math.sin(time * 3 + i * 1.5) * 0.08;
        material.opacity = baseOp * (state === "speaking" ? 1.6 : 1);
        
        // Color transition for energy lines
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          material.color.lerpColors(
            new THREE.Color(colors.primary),
            new THREE.Color(ct.toColors.glow),
            eased * 0.7
          );
        }
        
        // Rotate energy lines slowly
        line.rotation.z += 0.0005 * (state === "speaking" ? 2 : 1);
        
        // Wave animation
        const positions = line.geometry.attributes.position.array as Float32Array;
        for (let v = 0; v < positions.length; v += 3) {
          const t = v / positions.length;
          positions[v + 2] = Math.sin(t * Math.PI * 2 + time * 2 + i) * 4;
        }
        line.geometry.attributes.position.needsUpdate = true;
      });

      // Tech elements animation
      techElementsRef.current.forEach((tech) => {
        tech.phase += tech.speed * (state === "speaking" ? 2 : state === "thinking" ? 1.5 : 1);
        
        // Color transition for tech elements
        if (ct.active) {
          const eased = ct.progress * ct.progress * (3 - 2 * ct.progress);
          const mat = tech.mesh.material as THREE.MeshBasicMaterial | THREE.LineBasicMaterial;
          if (mat.color) {
            mat.color.lerpColors(
              new THREE.Color(colors.primary),
              new THREE.Color(ct.toColors.glow),
              eased * 0.8 // Slightly slower for tech
            );
          }
        }
        
        switch (tech.type) {
          case 'scan':
            tech.mesh.rotation.z = tech.phase;
            const scanMat = tech.mesh.material as THREE.MeshBasicMaterial;
            scanMat.opacity = 0.1 + Math.sin(tech.phase * 4) * 0.08;
            break;
          case 'hud':
            // HUD elements pulse
            const hudMat = tech.mesh.material as THREE.LineBasicMaterial;
            hudMat.opacity = 0.08 + Math.sin(tech.phase * 2) * 0.04;
            tech.mesh.rotation.z = Math.sin(tech.phase * 0.5) * 0.1;
            break;
          case 'arc':
            // Energy arcs between rings
            const arcMat = tech.mesh.material as THREE.LineBasicMaterial;
            arcMat.opacity = 0.12 + Math.sin(tech.phase * 5) * 0.1;
            break;
          case 'rod':
            // Cooling rods pulse
            const rodMat = tech.mesh.material as THREE.MeshBasicMaterial;
            rodMat.opacity = 0.2 + Math.sin(tech.phase * 3) * 0.1;
            tech.mesh.scale.y = 0.8 + Math.sin(tech.phase * 2) * 0.2;
            break;
          case 'field':
            // Containment field
            const fieldMat = tech.mesh.material as THREE.LineBasicMaterial;
            fieldMat.opacity = 0.05 + Math.sin(tech.phase) * 0.03;
            tech.mesh.rotation.y += 0.001;
            tech.mesh.rotation.x += 0.0005;
            break;
        }
      });

      // Ambient rotation of entire scene for depth
      scene.rotation.y += 0.0001;
      scene.rotation.x += 0.00005;

      renderer.render(scene, camera);
      animationRef.current = requestAnimationFrame(animate);
    }

    animate();

    // Resize handler
    const handleResize = () => {
      const rect = container.getBoundingClientRect();
      const width = rect.width;
      const height = rect.height;
      setSize({ width, height });

      if (cameraRef.current && rendererRef.current) {
        const frustumSize = Math.min(width, height) * 0.7;
        cameraRef.current.left = -frustumSize / 2;
        cameraRef.current.right = frustumSize / 2;
        cameraRef.current.top = frustumSize / 2;
        cameraRef.current.bottom = -frustumSize / 2;
        cameraRef.current.updateProjectionMatrix();
        rendererRef.current.setSize(width, height);
      }
    };

    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      container.removeEventListener("mousemove", handleMouseMove);
      if (animationRef.current) cancelAnimationFrame(animationRef.current);
      
      // Cleanup
      ringsRef.current.forEach(r => {
        r.mesh.geometry.dispose();
        r.material.dispose();
        r.tickMeshes.forEach(t => { t.geometry.dispose(); (t.material as THREE.Material).dispose(); });
      });
      if (particleSystemRef.current) {
        particleSystemRef.current.geometry.dispose();
        (particleSystemRef.current.material as THREE.Material).dispose();
      }
      if (coreMeshRef.current) {
        coreMeshRef.current.geometry.dispose();
        (coreMeshRef.current.material as THREE.Material).dispose();
      }
      if (coreGlowRef.current) {
        coreGlowRef.current.geometry.dispose();
        (coreGlowRef.current.material as THREE.Material).dispose();
      }
      if (coreInnerGlowRef.current) {
        coreInnerGlowRef.current.geometry.dispose();
        (coreInnerGlowRef.current.material as THREE.Material).dispose();
      }
      if (coreHeartbeatRef.current) {
        coreHeartbeatRef.current.geometry.dispose();
        (coreHeartbeatRef.current.material as THREE.Material).dispose();
      }
      energyLinesRef.current.forEach(l => {
        l.geometry.dispose();
        (l.material as THREE.Material).dispose();
      });
      techElementsRef.current.forEach(t => {
        t.mesh.geometry.dispose();
        (t.mesh.material as THREE.Material).dispose();
      });
      rendererRef.current?.dispose();
    };
  }, [state, audioLevel, compact]);

  function initRings(width: number, height: number) {
    const ringCount = compact ? 5 : 7;
    const baseRadius = Math.min(width, height) * (compact ? 0.32 : 0.28);
    
    for (let i = 0; i < ringCount; i++) {
      const progress = i / Math.max(ringCount - 1, 1);
      const radius = baseRadius * (0.28 + progress * 0.72);
      const isOuter = i === ringCount - 1;
      const isInner = i === 0;

      // Ring geometry
      const tubeRadius = (compact ? 1.8 : 2.2) * (isOuter ? 1.5 : isInner ? 1 : 1.2);
      const geometry = new THREE.TorusGeometry(radius, tubeRadius, 24, 96);
      
      const color = new THREE.Color(colors.primary);
      const material = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: isOuter ? 0.45 : isInner ? 0.28 : 0.22 + progress * 0.15,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });

      const mesh = new THREE.Mesh(geometry, material);
      mesh.rotation.x = Math.random() * Math.PI * 2;
      mesh.rotation.y = Math.random() * Math.PI * 2;
      mesh.rotation.z = Math.random() * Math.PI * 2;

      // Dramatically different speeds per ring - each has unique personality
      // Prime numbers for non-syncing periods - INCREASED 10x for crazy spin
      const primeSpeeds = [0.007, 0.011, 0.013, 0.017, 0.019, 0.023, 0.029];
      const baseSpeed = primeSpeeds[i % primeSpeeds.length] * (0.7 + Math.random() * 0.6);
      
      // Alternate directions: inner clockwise, outer counter, etc.
      const direction = (i % 2 === 0) ? 1 : -1;
      // But make outer rings go opposite to create shear
      const shearDirection = isOuter ? -direction : direction;
      
      // Each axis gets unique multiplier for complex tumbling
      const rotationSpeed = new THREE.Vector3(
        baseSpeed * shearDirection * (0.4 + progress * 0.8),      // X: slow tilt
        baseSpeed * direction * (0.9 + progress * 0.6),           // Y: primary spin axis
        baseSpeed * shearDirection * (0.6 + progress * 0.4)       // Z: wobble
      );

      const tilt = new THREE.Vector3(
        (Math.random() - 0.5) * 0.2,
        (Math.random() - 0.5) * 0.2,
        0
      );

      // Tick marks (tech detail)
      const tickMeshes: THREE.Mesh[] = [];
      const tickCount = isOuter ? 24 : isInner ? 8 : 12 + Math.floor(progress * 12);
      const tickGeometry = new THREE.RingGeometry(radius - tubeRadius * 1.2, radius - tubeRadius * 0.5, tickCount, 1);
      const tickMaterial = new THREE.MeshBasicMaterial({
        color: new THREE.Color(colors.glow),
        transparent: true,
        opacity: 0.1,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      
      for (let t = 0; t < tickCount; t++) {
        const tickMesh = new THREE.Mesh(tickGeometry, tickMaterial);
        tickMesh.rotation.z = (t / tickCount) * Math.PI * 2;
        mesh.add(tickMesh);
        tickMeshes.push(tickMesh);
      }

      sceneRef.current?.add(mesh);
      ringsRef.current.push({
        mesh,
        tickMeshes,
        baseRadius: radius,
        rotationSpeed,
        tilt,
        pulsePhase: Math.random() * Math.PI * 2,
        color,
        thickness: tubeRadius,
        material,
        tickPhase: Math.random() * Math.PI * 2,
        scanAngle: Math.random() * Math.PI * 2,
      });
    }
  }

  function initParticles() {
    const count = compact ? 40 : 100;
    const ringCount = ringsRef.current.length;
    
    const positions = new Float32Array(count * 3);
    const colors3 = new Float32Array(count * 3);
    const sizes = new Float32Array(count);
    const alphas = new Float32Array(count);
    
    for (let i = 0; i < count; i++) {
      const ringIndex = Math.floor(Math.random() * ringCount);
      const ring = ringsRef.current[ringIndex];
      const angle = Math.random() * Math.PI * 2;
      const radius = ring.baseRadius * (0.65 + Math.random() * 0.4);
      
      particlesRef.current.push({
        position: new THREE.Vector3(
          Math.cos(angle) * radius,
          Math.sin(angle) * radius,
          (Math.random() - 0.5) * 15
        ),
        velocity: new THREE.Vector3(0, 0, 0.0015 + Math.random() * 0.003),
        ringIndex,
        size: compact ? 2 : 2.5 + Math.random() * 3,
        baseAngle: angle,
        color: ring.color.clone(),
        phase: Math.random() * Math.PI * 2,
        life: Math.random() * 5,
        maxLife: 10 + Math.random() * 20,
      });
      
      positions[i * 3] = Math.cos(angle) * radius;
      positions[i * 3 + 1] = Math.sin(angle) * radius;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 15;
      colors3[i * 3] = ring.color.r;
      colors3[i * 3 + 1] = ring.color.g;
      colors3[i * 3 + 2] = ring.color.b;
      sizes[i] = compact ? 2 : 2.5 + Math.random() * 3;
      alphas[i] = 0.2 + Math.random() * 0.3;
    }
    
    const particleGeometry = new THREE.BufferGeometry();
    particleGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    particleGeometry.setAttribute('color', new THREE.BufferAttribute(colors3, 3));
    particleGeometry.setAttribute('size', new THREE.BufferAttribute(sizes, 1));
    particleGeometry.setAttribute('alpha', new THREE.BufferAttribute(alphas, 1));
    
    const particleMaterial = new THREE.PointsMaterial({
      size: 1,
      vertexColors: true,
      transparent: true,
      opacity: 1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    
    particleMaterial.onBeforeCompile = (shader) => {
      shader.uniforms.uTime = { value: 0 };
      shader.vertexShader = shader.vertexShader.replace(
        'void main() {',
        `attribute float alpha;
        varying float vAlpha;
        void main() {
          vAlpha = alpha;`
      );
      shader.fragmentShader = shader.fragmentShader.replace(
        'void main() {',
        'varying float vAlpha;\nvoid main() {'
      );
      shader.fragmentShader = shader.fragmentShader.replace(
        'gl_FragColor = vec4( outgoingLight, diffuseColor.a );',
        'gl_FragColor = vec4( outgoingLight, diffuseColor.a * vAlpha );'
      );
    };
    
    const particleSystem = new THREE.Points(particleGeometry, particleMaterial);
    sceneRef.current?.add(particleSystem);
    particleSystemRef.current = particleSystem;
  }

  function initCore() {
    const innerRing = ringsRef.current[0];
    if (!innerRing) return;
    
    const coreRadius = innerRing.baseRadius * 0.22;
    
    // Core sphere - main body (dense plasma)
    const coreGeometry = new THREE.SphereGeometry(coreRadius, 32, 32);
    const coreMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.85,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const coreMesh = new THREE.Mesh(coreGeometry, coreMaterial);
    sceneRef.current?.add(coreMesh);
    coreMeshRef.current = coreMesh;

    // Ultra-bright center point (fusion core)
    const centerGeometry = new THREE.SphereGeometry(coreRadius * 0.35, 16, 16);
    const centerMaterial = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 1.0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const centerMesh = new THREE.Mesh(centerGeometry, centerMaterial);
    coreMesh.add(centerMesh);
    (coreMesh as any).centerCore = centerMesh;

    // Heartbeat ring (tech)
    const hbGeometry = new THREE.RingGeometry(coreRadius * 1.1, coreRadius * 1.15, 64);
    const hbMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.35,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const hbMesh = new THREE.Mesh(hbGeometry, hbMaterial);
    hbMesh.rotation.x = -Math.PI / 2;
    coreMesh.add(hbMesh);
    coreHeartbeatRef.current = hbMesh;

    // Inner corona (bright)
    const innerCoronaGeometry = new THREE.SphereGeometry(coreRadius * 1.5, 24, 24);
    const innerCoronaMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    });
    const innerCoronaMesh = new THREE.Mesh(innerCoronaGeometry, innerCoronaMaterial);
    sceneRef.current?.add(innerCoronaMesh);
    (coreMesh as any).innerCorona = innerCoronaMesh;

    // Core inner glow
    const innerGlowGeometry = new THREE.SphereGeometry(coreRadius * 2.2, 24, 24);
    const innerGlowMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.45,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    });
    const innerGlowMesh = new THREE.Mesh(innerGlowGeometry, innerGlowMaterial);
    sceneRef.current?.add(innerGlowMesh);
    coreInnerGlowRef.current = innerGlowMesh;

    // Mid corona
    const midCoronaGeometry = new THREE.SphereGeometry(coreRadius * 3.0, 20, 20);
    const midCoronaMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.3,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    });
    const midCoronaMesh = new THREE.Mesh(midCoronaGeometry, midCoronaMaterial);
    sceneRef.current?.add(midCoronaMesh);
    (coreMesh as any).midCorona = midCoronaMesh;

    // Core outer glow
    const glowGeometry = new THREE.SphereGeometry(coreRadius * 4.2, 16, 16);
    const glowMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.22,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    });
    const glowMesh = new THREE.Mesh(glowGeometry, glowMaterial);
    sceneRef.current?.add(glowMesh);
    coreGlowRef.current = glowMesh;

    // Outer corona (far reach)
    const outerCoronaGeometry = new THREE.SphereGeometry(coreRadius * 5.5, 12, 12);
    const outerCoronaMaterial = new THREE.MeshBasicMaterial({
      color: innerRing.color,
      transparent: true,
      opacity: 0.12,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    });
    const outerCoronaMesh = new THREE.Mesh(outerCoronaGeometry, outerCoronaMaterial);
    sceneRef.current?.add(outerCoronaMesh);
    (coreMesh as any).outerCorona = outerCoronaMesh;
  }

  function initEnergyLines() {
    const ringCount = ringsRef.current.length;
    if (ringCount < 2) return;
    
    for (let i = 0; i < ringCount - 1; i++) {
      const inner = ringsRef.current[i];
      const outer = ringsRef.current[i + 1];
      const flowCount = compact ? 3 : 4;
      
      for (let f = 0; f < flowCount; f++) {
        const points: THREE.Vector3[] = [];
        const segments = 24;
        
        for (let s = 0; s <= segments; s++) {
          const t = s / segments;
          const angle = f * (Math.PI * 2 / flowCount) + i * 0.5;
          const radius = inner.baseRadius + (outer.baseRadius - inner.baseRadius) * t;
          const wave = Math.sin(t * Math.PI * 4) * 3;
          points.push(
            new THREE.Vector3(
              Math.cos(angle) * (radius + wave),
              Math.sin(angle) * (radius + wave),
              Math.sin(t * Math.PI * 2) * 4
            )
          );
        }
        
        const geometry = new THREE.BufferGeometry().setFromPoints(points);
        const material = new THREE.LineBasicMaterial({
          color: inner.color,
          transparent: true,
          opacity: 0.15,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        });
        
        const line = new THREE.Line(geometry, material);
        sceneRef.current?.add(line);
        energyLinesRef.current.push(line);
      }
    }
  }

  function initTechElements() {
    const innerRing = ringsRef.current[0];
    if (!innerRing) return;
    
    const maxRadius = ringsRef.current[ringsRef.current.length - 1].baseRadius;
    
    // Scan beams (2-3 rotating)
    for (let s = 0; s < (compact ? 1 : 2); s++) {
      const scanGeometry = new THREE.PlaneGeometry(maxRadius * 2.2, 2);
      const scanMaterial = new THREE.MeshBasicMaterial({
        color: new THREE.Color(colors.glow),
        transparent: true,
        opacity: 0.08,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const scanMesh = new THREE.Mesh(scanGeometry, scanMaterial);
      scanMesh.position.z = 1;
      sceneRef.current?.add(scanMesh);
      techElementsRef.current.push({
        mesh: scanMesh,
        type: 'scan',
        phase: s * Math.PI,
        speed: 0.02 + s * 0.005,
      });
    }

    // HUD brackets (tech corners)
    for (let h = 0; h < 4; h++) {
      const hudGeometry = new THREE.BufferGeometry();
      const hudSize = maxRadius * 0.8;
      const vertices = new Float32Array([
        -hudSize, -hudSize, 0,
        -hudSize * 0.7, -hudSize, 0,
        -hudSize, -hudSize * 0.7, 0,
        hudSize, -hudSize, 0,
        hudSize * 0.7, -hudSize, 0,
        hudSize, -hudSize * 0.7, 0,
        -hudSize, hudSize, 0,
        -hudSize * 0.7, hudSize, 0,
        -hudSize, hudSize * 0.7, 0,
        hudSize, hudSize, 0,
        hudSize * 0.7, hudSize, 0,
        hudSize, hudSize * 0.7, 0,
      ]);
      hudGeometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3));
      const hudMaterial = new THREE.LineBasicMaterial({
        color: new THREE.Color(colors.glow),
        transparent: true,
        opacity: 0.06,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const hudMesh = new THREE.LineSegments(hudGeometry, hudMaterial);
      hudMesh.rotation.z = (h / 4) * Math.PI * 2;
      sceneRef.current?.add(hudMesh);
      techElementsRef.current.push({
        mesh: hudMesh,
        type: 'hud',
        phase: h * 1.5,
        speed: 0.005,
      });
    }

    // Energy arcs (connecting rings)
    for (let a = 0; a < (compact ? 4 : 6); a++) {
      const arcGeometry = new THREE.BufferGeometry();
      const segments = 16;
      const arcPositions = new Float32Array(segments * 3 * 3);
      const angle = (a / (compact ? 4 : 6)) * Math.PI * 2;
      const r1 = innerRing.baseRadius * 1.2;
      const r2 = maxRadius * 0.9;
      
      for (let s = 0; s < segments; s++) {
        const t = s / (segments - 1);
        const r = r1 + (r2 - r1) * t;
        const z = Math.sin(t * Math.PI) * 15;
        const x = Math.cos(angle) * r;
        const y = Math.sin(angle) * r;
        arcPositions[s * 3] = x;
        arcPositions[s * 3 + 1] = y;
        arcPositions[s * 3 + 2] = z;
      }
      
      arcGeometry.setAttribute('position', new THREE.BufferAttribute(arcPositions, 3));
      const arcMaterial = new THREE.LineBasicMaterial({
        color: new THREE.Color(colors.glow),
        transparent: true,
        opacity: 0.1,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const arcMesh = new THREE.Line(arcGeometry, arcMaterial);
      sceneRef.current?.add(arcMesh);
      techElementsRef.current.push({
        mesh: arcMesh,
        type: 'arc',
        phase: a * 1.2,
        speed: 0.015,
      });
    }

    // Cooling rods (vertical elements)
    for (let r = 0; r < (compact ? 3 : 5); r++) {
      const rodGeometry = new THREE.CylinderGeometry(1.5, 1.5, maxRadius * 1.8, 6);
      const rodMaterial = new THREE.MeshBasicMaterial({
        color: new THREE.Color(colors.secondary),
        transparent: true,
        opacity: 0.15,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const rodMesh = new THREE.Mesh(rodGeometry, rodMaterial);
      const angle = (r / (compact ? 3 : 5)) * Math.PI * 2;
      rodMesh.position.set(Math.cos(angle) * maxRadius * 1.1, Math.sin(angle) * maxRadius * 1.1, 0);
      rodMesh.rotation.z = angle;
      sceneRef.current?.add(rodMesh);
      techElementsRef.current.push({
        mesh: rodMesh,
        type: 'rod',
        phase: r * 2,
        speed: 0.01,
      });
    }

    // Containment field (large sphere with wireframe)
    const fieldGeometry = new THREE.SphereGeometry(maxRadius * 1.35, 16, 12);
    const fieldEdges = new THREE.EdgesGeometry(fieldGeometry);
    const fieldMaterial = new THREE.LineBasicMaterial({
      color: new THREE.Color(colors.glow),
      transparent: true,
      opacity: 0.04,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const fieldMesh = new THREE.LineSegments(fieldEdges, fieldMaterial);
    sceneRef.current?.add(fieldMesh);
    techElementsRef.current.push({
      mesh: fieldMesh,
      type: 'field',
      phase: 0,
      speed: 0.002,
    });
  }

  if (compact) {
    return (
      <div 
        ref={containerRef} 
        className="reactor-3d"
        style={{ width: 56, height: 56, minHeight: 56, borderRadius: '50%' }}
        aria-label={`Reactor: ${STATE_LABELS[state]}`}
      >
        <canvas ref={canvasRef} />
        <div className="reactor-state">
          <span className="state-label" style={{ fontSize: '0.5rem' }}>{STATE_LABELS[state]}</span>
          <span className="state-indicator" style={{ 
            backgroundColor: `#${colors.primary.toString(16).padStart(6, '0')}`,
            width: 7, height: 7 
          }} />
        </div>
      </div>
    );
  }

  return (
    <div 
      ref={containerRef} 
      className="reactor-3d"
      aria-label={`Reactor: ${STATE_LABELS[state]}`}
    >
      <canvas ref={canvasRef} />
      <div className="reactor-state">
        <span className="state-label">{STATE_LABELS[state]}</span>
        <span className="state-indicator" style={{ 
          backgroundColor: `#${colors.primary.toString(16).padStart(6, '0')}` 
        }} />
      </div>
    </div>
  );
}