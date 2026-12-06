import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { useGalaxyStore, messageToNote, GalaxyNote } from "../stores/galaxyStore";
import { useChatStore } from "../stores/chatStore";

interface GalaxyProps {
  onNoteClick?: (note: GalaxyNote) => void;
}

const COLORS = {
  user: 0x00ffff,
  assistant: 0xa855f7,
  connection: 0x3b82f6,
  background: 0x000000,
  core: 0xff0066,
  ring1: 0x00ffff,
  ring2: 0xff0066,
  ring3: 0xa855f7,
};

export default function Galaxy({ onNoteClick }: GalaxyProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<THREE.Scene>();
  const cameraRef = useRef<THREE.PerspectiveCamera>();
  const rendererRef = useRef<THREE.WebGLRenderer>();
  const notesRef = useRef<GalaxyNote[]>([]);
  const meshesRef = useRef<THREE.Mesh[]>([]);
  const linesRef = useRef<THREE.Line[]>([]);
  const ringRefs = useRef<THREE.Mesh[]>([]);
  const particleRefs = useRef<THREE.Points[]>([]);
  const coreRef = useRef<THREE.Mesh>();
  const animationRef = useRef<number>();
  const [isInitialized, setIsInitialized] = useState(false);
  const [dimensions, setDimensions] = useState({ width: 0, height: 0 });
  const galaxyNotes = useGalaxyStore((s) => s.notes);
  const messages = useChatStore((s) => s.messages);

  // Sync new messages from chat to galaxy store
  useEffect(() => {
    const chatNotes = messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .map((m, i) => messageToNote(m, i));
    
    // Add any new notes that aren't already in galaxy store
    const existingIds = new Set(galaxyNotes.map((n) => n.id));
    const newNotes = chatNotes.filter((n) => !existingIds.has(n.id));
    if (newNotes.length > 0) {
      newNotes.forEach((note) => useGalaxyStore.getState().addNote(note));
    }
  }, [messages, galaxyNotes]);

  // Use galaxy store notes for rendering
  const memoizedNotes = galaxyNotes;

  // Track container dimensions
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const updateDimensions = () => {
      const width = container.clientWidth;
      const height = container.clientHeight;
      if (width > 0 && height > 0) {
        setDimensions({ width, height });
      }
    };

    updateDimensions();
    const resizeObserver = new ResizeObserver(updateDimensions);
    resizeObserver.observe(container);

    return () => {
      resizeObserver.disconnect();
    };
  }, []);

  useEffect(() => {
    const { width, height } = dimensions;
    const container = containerRef.current;
    if (!container || width === 0 || height === 0) return;

    const scene = new THREE.Scene();
    sceneRef.current = scene;
    scene.background = new THREE.Color(COLORS.background);
    scene.fog = new THREE.FogExp2(COLORS.background, 0.02);

    const camera = new THREE.PerspectiveCamera(60, width / height, 0.1, 200);
    camera.position.set(0, 0, 25);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    rendererRef.current = renderer;
    container.appendChild(renderer.domElement);

    const ambientLight = new THREE.AmbientLight(0x111122, 0.5);
    scene.add(ambientLight);

    const coreLight = new THREE.PointLight(0xff0066, 2, 30);
    coreLight.position.set(0, 0, 0);
    scene.add(coreLight);

    const cyanLight = new THREE.PointLight(0x00ffff, 1, 25);
    cyanLight.position.set(15, 10, 15);
    scene.add(cyanLight);

    const purpleLight = new THREE.PointLight(0xa855f7, 1, 25);
    purpleLight.position.set(-15, -10, -15);
    scene.add(purpleLight);

    const currentNotes = memoizedNotes;
    notesRef.current = currentNotes;

    const noteGeometry = new THREE.SphereGeometry(0.05, 16, 16);

    currentNotes.forEach((note) => {
      const color = note.role === "user" ? COLORS.user : COLORS.assistant;
      const material = new THREE.MeshPhongMaterial({
        color,
        transparent: true,
        opacity: 0.95,
        shininess: 150,
        specular: 0x333344,
        emissive: color,
        emissiveIntensity: 0.3,
      });
      const mesh = new THREE.Mesh(noteGeometry, material);
      mesh.position.set(...note.position);
      mesh.userData = { noteId: note.id, baseScale: 1 };
      scene.add(mesh);
      meshesRef.current.push(mesh);

      const glowGeometry = new THREE.SphereGeometry(0.08, 8, 8);
      const glowMaterial = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.15,
        side: THREE.BackSide,
      });
      const glowMesh = new THREE.Mesh(glowGeometry, glowMaterial);
      glowMesh.position.copy(mesh.position);
      glowMesh.userData = { noteId: note.id, isGlow: true };
      scene.add(glowMesh);
      meshesRef.current.push(glowMesh);
    });

    for (let i = 0; i < currentNotes.length; i++) {
      for (let j = i + 1; j < currentNotes.length; j++) {
        const dist = Math.sqrt(
          Math.pow(currentNotes[i].position[0] - currentNotes[j].position[0], 2) +
          Math.pow(currentNotes[i].position[1] - currentNotes[j].position[1], 2) +
          Math.pow(currentNotes[i].position[2] - currentNotes[j].position[2], 2)
        );
        if (dist < 4.5) {
          const lineGeometry = new THREE.BufferGeometry();
          const positions = new Float32Array([
            currentNotes[i].position[0], currentNotes[i].position[1], currentNotes[i].position[2],
            currentNotes[j].position[0], currentNotes[j].position[1], currentNotes[j].position[2],
          ]);
          lineGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
          const lineMaterial = new THREE.LineBasicMaterial({
            color: COLORS.connection,
            transparent: true,
            opacity: 0.2,
          });
          const line = new THREE.Line(lineGeometry, lineMaterial);
          scene.add(line);
          linesRef.current.push(line);
        }
      }
    }

    const createRing = (radius: number, color: number, opacity: number, segments: number) => {
      const ringGeometry = new THREE.RingGeometry(radius - 0.05, radius + 0.05, segments);
      const ringMaterial = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      const ring = new THREE.Mesh(ringGeometry, ringMaterial);
      ring.rotation.x = -Math.PI / 2;
      ring.userData = { baseRadius: radius, baseOpacity: opacity, color };
      scene.add(ring);
      ringRefs.current.push(ring);
      return ring;
    };

    createRing(3, COLORS.ring1, 0.08, 128);
    createRing(5.5, COLORS.ring2, 0.06, 128);
    createRing(8.5, COLORS.ring3, 0.05, 128);

    const coreGeometry = new THREE.SphereGeometry(0.5, 32, 32);
    const coreMaterial = new THREE.MeshBasicMaterial({
      color: COLORS.core,
      transparent: true,
      opacity: 0.9,
    });
    const coreGlowGeometry = new THREE.SphereGeometry(0.8, 32, 32);
    const coreGlowMaterial = new THREE.MeshBasicMaterial({
      color: COLORS.core,
      transparent: true,
      opacity: 0.15,
      side: THREE.BackSide,
    });
    const core = new THREE.Mesh(coreGeometry, coreMaterial);
    const coreGlow = new THREE.Mesh(coreGlowGeometry, coreGlowMaterial);
    core.add(coreGlow);
    coreRef.current = core;
    scene.add(core);

    const nebulaCount = 3;
    for (let n = 0; n < nebulaCount; n++) {
      const nebulaGeometry = new THREE.BufferGeometry();
      const nebulaParticles = 2000;
      const nebulaPositions = new Float32Array(nebulaParticles * 3);
      const nebulaColors = new Float32Array(nebulaParticles * 3);
      const nebulaSizes = new Float32Array(nebulaParticles);
      
      for (let i = 0; i < nebulaParticles * 3; i += 3) {
        const r = 5 + Math.random() * 15;
        const t = Math.random() * Math.PI * 2;
        const p = Math.acos(2 * Math.random() - 1);
        nebulaPositions[i] = r * Math.sin(p) * Math.cos(t);
        nebulaPositions[i + 1] = r * Math.sin(p) * Math.sin(t) + (Math.random() - 0.5) * 2;
        nebulaPositions[i + 2] = r * Math.cos(p);
        
        const c = n === 0 ? [0.0, 1.0, 1.0] : n === 1 ? [1.0, 0.0, 0.4] : [0.65, 0.35, 1.0];
        nebulaColors[i] = c[0];
        nebulaColors[i + 1] = c[1];
        nebulaColors[i + 2] = c[2];
        nebulaSizes[i / 3] = 0.1 + Math.random() * 0.3;
      }
      
      nebulaGeometry.setAttribute("position", new THREE.BufferAttribute(nebulaPositions, 3));
      nebulaGeometry.setAttribute("color", new THREE.BufferAttribute(nebulaColors, 3));
      nebulaGeometry.setAttribute("size", new THREE.BufferAttribute(nebulaSizes, 1));
      
      const nebulaMaterial = new THREE.PointsMaterial({
        size: 0.15,
        transparent: true,
        opacity: 0.3,
        vertexColors: true,
        sizeAttenuation: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const nebula = new THREE.Points(nebulaGeometry, nebulaMaterial);
      nebula.userData = { isNebula: true, index: n };
      scene.add(nebula);
      particleRefs.current.push(nebula);
    }

    const starGeometry = new THREE.BufferGeometry();
    const starCount = 2000;
    const starPositions = new Float32Array(starCount * 3);
    const starColors = new Float32Array(starCount * 3);
    const starSizes = new Float32Array(starCount);
    
    for (let i = 0; i < starCount * 3; i += 3) {
      const r = 25 + Math.random() * 30;
      const t = Math.random() * Math.PI * 2;
      const p = Math.acos(2 * Math.random() - 1);
      starPositions[i] = r * Math.sin(p) * Math.cos(t);
      starPositions[i + 1] = r * Math.sin(p) * Math.sin(t);
      starPositions[i + 2] = r * Math.cos(p);
      
      const colorChoice = Math.random();
      if (colorChoice < 0.35) {
        starColors[i] = 0.0; starColors[i + 1] = 1.0; starColors[i + 2] = 1.0;
      } else if (colorChoice < 0.65) {
        starColors[i] = 1.0; starColors[i + 1] = 0.85; starColors[i + 2] = 0.0;
      } else {
        starColors[i] = 0.65; starColors[i + 1] = 0.35; starColors[i + 2] = 1.0;
      }
      starSizes[i / 3] = 0.05 + Math.random() * 0.1;
    }
    
    starGeometry.setAttribute("position", new THREE.BufferAttribute(starPositions, 3));
    starGeometry.setAttribute("color", new THREE.BufferAttribute(starColors, 3));
    starGeometry.setAttribute("size", new THREE.BufferAttribute(starSizes, 1));
    
    const starMaterial = new THREE.PointsMaterial({
      size: 0.08,
      transparent: true,
      opacity: 0.7,
      vertexColors: true,
      sizeAttenuation: true,
      depthWrite: false,
    });
    const stars = new THREE.Points(starGeometry, starMaterial);
    scene.add(stars);

    const particleGeometry = new THREE.BufferGeometry();
    const particleCount = 500;
    const particlePositions = new Float32Array(particleCount * 3);
    const particleVelocities: THREE.Vector3[] = [];
    const particleLifetimes: number[] = [];
    const particleMaxLifetimes: number[] = [];
    
    for (let i = 0; i < particleCount * 3; i += 3) {
      const r = Math.random() * 10;
      const t = Math.random() * Math.PI * 2;
      const p = Math.acos(2 * Math.random() - 1);
      particlePositions[i] = r * Math.sin(p) * Math.cos(t);
      particlePositions[i + 1] = r * Math.sin(p) * Math.sin(t);
      particlePositions[i + 2] = r * Math.cos(p);
      
      particleVelocities.push(new THREE.Vector3(
        (Math.random() - 0.5) * 0.02,
        (Math.random() - 0.5) * 0.02,
        (Math.random() - 0.5) * 0.02
      ));
      particleLifetimes.push(0);
      particleMaxLifetimes.push(50 + Math.random() * 100);
    }
    
    particleGeometry.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
    
    const particleMaterial = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.04,
      transparent: true,
      opacity: 0.6,
      sizeAttenuation: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const particles = new THREE.Points(particleGeometry, particleMaterial);
    scene.add(particles);

    let time = 0;

    function animate() {
      time += 0.003;
      animationRef.current = requestAnimationFrame(animate);

      const camera = cameraRef.current;
      if (camera) {
        const orbitRadius = 22 + Math.sin(time * 0.05) * 3;
        camera.position.x = Math.sin(time * 0.04) * orbitRadius;
        camera.position.z = Math.cos(time * 0.04) * orbitRadius;
        camera.position.y = Math.sin(time * 0.03) * 4 + Math.sin(time * 0.07) * 2;
        camera.lookAt(0, 0, 0);
      }

      if (coreRef.current) {
        const pulse = 1 + Math.sin(time * 3) * 0.15;
        coreRef.current.scale.setScalar(pulse);
        const coreGlow = coreRef.current.children[0] as THREE.Mesh;
        if (coreGlow) {
          coreGlow.scale.setScalar(pulse * 1.2);
          (coreGlow.material as THREE.MeshBasicMaterial).opacity = 0.1 + Math.sin(time * 4) * 0.05;
        }
        coreRef.current.rotation.y += 0.002;
        coreRef.current.rotation.x += 0.001;
      }

      ringRefs.current.forEach((ring, i) => {
        const rotationSpeed = (i === 0 ? 0.001 : i === 1 ? -0.0007 : 0.0005) * (1 + Math.sin(time * 0.5) * 0.3);
        ring.rotation.z += rotationSpeed;
        const pulse = 1 + Math.sin(time * 2 + i) * 0.05;
        ring.scale.setScalar(pulse);
        (ring.material as THREE.MeshBasicMaterial).opacity = ring.userData.baseOpacity * (0.5 + Math.sin(time * 3 + i * 2) * 0.3);
      });

      meshesRef.current.forEach((mesh, i) => {
        const note = notesRef.current[i];
        if (!note) return;
        if (mesh.userData.isGlow) {
          mesh.position.copy(meshesRef.current[i * 2]?.position || mesh.position);
          mesh.scale.setScalar(1 + Math.sin(time * 2 + i) * 0.2);
        } else {
          const floatOffset = Math.sin(time * 2 + i * 0.5) * 0.03;
          mesh.position.y = note.position[1] + floatOffset;
          mesh.rotation.y += 0.003;
          mesh.rotation.x += 0.001;
          const pulse = 1 + Math.sin(time * 3 + i * 0.3) * 0.1;
          mesh.scale.setScalar(pulse);
        }
      });

      particleRefs.current.forEach((nebula, i) => {
        nebula.rotation.y += 0.00003 * (i + 1);
        nebula.rotation.x += 0.00002 * (i + 1);
        nebula.rotation.z += 0.00001 * (i + 1);
      });

      stars.rotation.y += 0.00002;
      stars.rotation.x += 0.00001;

      const particlePositions = particleGeometry.attributes.position.array as Float32Array;
      for (let i = 0; i < particleCount; i++) {
        particleLifetimes[i] += 1;
        if (particleLifetimes[i] >= particleMaxLifetimes[i]) {
          particleLifetimes[i] = 0;
          const r = Math.random() * 2;
          const t = Math.random() * Math.PI * 2;
          const p = Math.acos(2 * Math.random() - 1);
          particlePositions[i * 3] = r * Math.sin(p) * Math.cos(t);
          particlePositions[i * 3 + 1] = r * Math.sin(p) * Math.sin(t);
          particlePositions[i * 3 + 2] = r * Math.cos(p);
          particleVelocities[i] = new THREE.Vector3(
            (Math.random() - 0.5) * 0.02,
            (Math.random() - 0.5) * 0.02,
            (Math.random() - 0.5) * 0.02
          );
        } else {
          const v = particleVelocities[i];
          particlePositions[i * 3] += v.x;
          particlePositions[i * 3 + 1] += v.y;
          particlePositions[i * 3 + 2] += v.z;
          
          const dist = Math.sqrt(
            particlePositions[i * 3] ** 2 + 
            particlePositions[i * 3 + 1] ** 2 + 
            particlePositions[i * 3 + 2] ** 2
          );
          if (dist > 12) {
            const force = 0.0005 / (dist * dist);
            v.x -= particlePositions[i * 3] * force;
            v.y -= particlePositions[i * 3 + 1] * force;
            v.z -= particlePositions[i * 3 + 2] * force;
          }
        }
      }
      particleGeometry.attributes.position.needsUpdate = true;

      const renderer = rendererRef.current;
      const scene = sceneRef.current;
      const cam = cameraRef.current;
      if (renderer && scene && cam) {
        renderer.render(scene, cam);
      }
    }

    animate();
    setIsInitialized(true);

    function handleClick(event: MouseEvent) {
      if (!rendererRef.current || !cameraRef.current || !sceneRef.current) return;

      const rect = rendererRef.current.domElement.getBoundingClientRect();
      const mouse = new THREE.Vector2(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1
      );

      const raycaster = new THREE.Raycaster();
      raycaster.setFromCamera(mouse, cameraRef.current);

      const clickableMeshes = meshesRef.current.filter(m => !m.userData.isGlow);
      const intersects = raycaster.intersectObjects(clickableMeshes);
      if (intersects.length > 0) {
        const noteId = intersects[0].object.userData.noteId;
        const note = notesRef.current.find((n) => n.id === noteId);
        if (note && onNoteClick) {
          onNoteClick(note);
        }
      }
    }

    renderer.domElement.addEventListener("click", handleClick);
    window.addEventListener("resize", handleResize);

    function handleResize() {
      const container = containerRef.current;
      if (!container) return;
      const width = container.clientWidth;
      const height = container.clientHeight;
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      renderer.setSize(width, height);
    }

    return () => {
      if (animationRef.current) cancelAnimationFrame(animationRef.current);
      renderer.domElement.removeEventListener("click", handleClick);
      window.removeEventListener("resize", handleResize);
      if (container && renderer.domElement) {
        container.removeChild(renderer.domElement);
      }
      renderer.dispose();
      noteGeometry.dispose();
      meshesRef.current.forEach((m) => {
        if (Array.isArray(m.material)) {
          m.material.forEach(mat => mat.dispose());
        } else {
          m.material.dispose();
        }
      });
      ringRefs.current.forEach((r) => {
        r.geometry.dispose();
        if (Array.isArray(r.material)) {
          r.material.forEach(mat => mat.dispose());
        } else {
          r.material.dispose();
        }
      });
      if (coreRef.current) {
        coreRef.current.geometry.dispose();
        if (Array.isArray(coreRef.current.material)) {
          coreRef.current.material.forEach(mat => mat.dispose());
        } else {
          coreRef.current.material.dispose();
        }
        if (coreRef.current.children[0]) {
          const child = coreRef.current.children[0] as THREE.Mesh;
          child.geometry.dispose();
          if (Array.isArray(child.material)) {
            child.material.forEach((mat: THREE.Material) => mat.dispose());
          } else {
            child.material.dispose();
          }
        }
      }
      particleRefs.current.forEach((p) => {
        p.geometry.dispose();
        if (Array.isArray(p.material)) {
          p.material.forEach(mat => mat.dispose());
        } else {
          p.material.dispose();
        }
      });
      stars.geometry.dispose();
      if (Array.isArray(stars.material)) {
        stars.material.forEach(mat => mat.dispose());
      } else {
        stars.material.dispose();
      }
      particles.geometry.dispose();
      if (Array.isArray(particles.material)) {
        particles.material.forEach(mat => mat.dispose());
      } else {
        particles.material.dispose();
      }
      linesRef.current.forEach((line) => {
        line.geometry.dispose();
        if (Array.isArray(line.material)) {
          line.material.forEach(mat => mat.dispose());
        } else {
          line.material.dispose();
        }
      });
    };
  }, [dimensions, onNoteClick, memoizedNotes]);

  // Add new notes to existing scene without full re-render
  useEffect(() => {
    if (!isInitialized || !sceneRef.current) return;
    
    const scene = sceneRef.current;
    const existingNoteIds = new Set(notesRef.current.map((n) => n.id));
    const newNotes = memoizedNotes.filter((n) => !existingNoteIds.has(n.id));
    
    if (newNotes.length === 0) return;
    
    const noteGeometry = new THREE.SphereGeometry(0.05, 16, 16);
    
    newNotes.forEach((note) => {
      const color = note.role === "user" ? COLORS.user : COLORS.assistant;
      const material = new THREE.MeshPhongMaterial({
        color,
        transparent: true,
        opacity: 0.95,
        shininess: 150,
        specular: 0x333344,
        emissive: color,
        emissiveIntensity: 0.3,
      });
      const mesh = new THREE.Mesh(noteGeometry, material);
      mesh.position.set(...note.position);
      mesh.userData = { noteId: note.id, baseScale: 1 };
      scene.add(mesh);
      meshesRef.current.push(mesh);

      const glowGeometry = new THREE.SphereGeometry(0.08, 8, 8);
      const glowMaterial = new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: 0.15,
        side: THREE.BackSide,
      });
      const glowMesh = new THREE.Mesh(glowGeometry, glowMaterial);
      glowMesh.position.copy(mesh.position);
      glowMesh.userData = { noteId: note.id, isGlow: true };
      scene.add(glowMesh);
      meshesRef.current.push(glowMesh);
    });
    
    // Add connection lines between new notes and existing notes
    const allNotes = [...notesRef.current, ...newNotes];
    const lineMaterial = new THREE.LineBasicMaterial({ 
      color: COLORS.connection, 
      transparent: true, 
      opacity: 0.15 
    });
    
    for (let i = 0; i < allNotes.length; i++) {
      for (let j = i + 1; j < allNotes.length; j++) {
        const dist = Math.sqrt(
          Math.pow(allNotes[i].position[0] - allNotes[j].position[0], 2) +
          Math.pow(allNotes[i].position[1] - allNotes[j].position[1], 2) +
          Math.pow(allNotes[i].position[2] - allNotes[j].position[2], 2)
        );
        if (dist < 4.5) {
          const lineGeometry = new THREE.BufferGeometry();
          const positions = new Float32Array([
            allNotes[i].position[0], allNotes[i].position[1], allNotes[i].position[2],
            allNotes[j].position[0], allNotes[j].position[1], allNotes[j].position[2]
          ]);
          lineGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
          const line = new THREE.Line(lineGeometry, lineMaterial);
          scene.add(line);
          linesRef.current.push(line);
        }
      }
    }
    
    notesRef.current = allNotes;
  }, [memoizedNotes, isInitialized]);

  useEffect(() => {
    if (!isInitialized) return;

    meshesRef.current.forEach((mesh) => {
      const noteId = mesh.userData.noteId;
      const note = notesRef.current.find((n) => n.id === noteId);
      if (mesh.userData.isGlow) return;
      
      const baseColor = note?.role === "user" ? COLORS.user : COLORS.assistant;
      const oldMaterial = mesh.material;
      mesh.material = new THREE.MeshPhongMaterial({
        color: baseColor,
        transparent: true,
        opacity: 0.95,
        shininess: 150,
        specular: 0x333344,
        emissive: baseColor,
        emissiveIntensity: 0.3,
      });
      if (Array.isArray(oldMaterial)) {
        oldMaterial.forEach(mat => mat.dispose());
      } else {
        oldMaterial.dispose();
      }
    });
  }, [isInitialized]);

  return (
    <div className="galaxy-panel-content">
      <div className="galaxy-canvas" ref={containerRef} style={{ width: '100%', height: '100%' }} />
      <div className="galaxy-notes-sidebar">
        <h4>NOTES ({memoizedNotes.length})</h4>
        <div className="notes-list">
          {memoizedNotes.map((note) => (
            <div
              key={note.id}
              className="note-item"
              onClick={() => onNoteClick?.(note)}
            >
              <span className="note-role" style={{ color: note.role === 'user' ? '#00ffff' : '#a855f7' }}>
                {note.role === 'user' ? '◈' : '◆'}
              </span>
              <span className="note-preview">{note.content}</span>
            </div>
          ))}
          {memoizedNotes.length === 0 && (
            <div className="no-notes">Start a conversation to see notes here</div>
          )}
        </div>
      </div>
    </div>
  );
}