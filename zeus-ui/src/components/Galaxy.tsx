import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

interface Note {
  id: string;
  content: string;
  position: [number, number, number];
  embedding?: number[];
}

interface GalaxyProps {
  highlightedNoteId?: string;
  onNoteClick?: (note: Note) => void;
}

const COLORS = {
  normal: 0x4a90d9,
  highlighted: 0xffd700,
  connection: 0x3b82f6,
  background: 0x0f172a,
};

function generateGalaxyNotes(count: number): Note[] {
  const notes: Note[] = [];
  for (let i = 0; i < count; i++) {
    const radius = 2 + Math.random() * 6;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    const x = radius * Math.sin(phi) * Math.cos(theta);
    const y = radius * Math.sin(phi) * Math.sin(theta);
    const z = radius * Math.cos(phi);
    notes.push({
      id: `note-${i}`,
      content: `Note ${i + 1}`,
      position: [x, y, z],
    });
  }
  return notes;
}

export default function Galaxy({ highlightedNoteId, onNoteClick }: GalaxyProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<THREE.Scene>();
  const cameraRef = useRef<THREE.PerspectiveCamera>();
  const rendererRef = useRef<THREE.WebGLRenderer>();
  const notesRef = useRef<Note[]>([]);
  const meshesRef = useRef<THREE.Mesh[]>([]);
  const linesRef = useRef<THREE.Line[]>([]);
  const animationRef = useRef<number>();
  const highlightedMeshRef = useRef<THREE.Mesh | null>(null);
  const [isInitialized, setIsInitialized] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth;
    const height = container.clientHeight;

    const scene = new THREE.Scene();
    sceneRef.current = scene;
    scene.background = new THREE.Color(COLORS.background);

    const camera = new THREE.PerspectiveCamera(60, width / height, 0.1, 100);
    camera.position.set(0, 0, 15);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    rendererRef.current = renderer;
    container.appendChild(renderer.domElement);

    const ambientLight = new THREE.AmbientLight(0x404060, 0.5);
    scene.add(ambientLight);

    const pointLight = new THREE.PointLight(0xffffff, 0.8);
    pointLight.position.set(10, 10, 10);
    scene.add(pointLight);

    const notes = generateGalaxyNotes(150);
    notesRef.current = notes;

    const geometry = new THREE.SphereGeometry(0.04, 8, 8);
    const material = new THREE.MeshPhongMaterial({
      color: COLORS.normal,
      transparent: true,
      opacity: 0.8,
      shininess: 100,
    });

    const highlightMaterial = new THREE.MeshPhongMaterial({
      color: COLORS.highlighted,
      transparent: true,
      opacity: 1,
      shininess: 150,
      emissive: new THREE.Color(COLORS.highlighted),
      emissiveIntensity: 0.3,
    });

    notes.forEach((note) => {
      const mesh = new THREE.Mesh(geometry, material.clone());
      mesh.position.set(...note.position);
      mesh.userData = { noteId: note.id };
      scene.add(mesh);
      meshesRef.current.push(mesh);
    });

    for (let i = 0; i < notes.length; i++) {
      for (let j = i + 1; j < notes.length; j++) {
        const dist = Math.sqrt(
          Math.pow(notes[i].position[0] - notes[j].position[0], 2) +
          Math.pow(notes[i].position[1] - notes[j].position[1], 2) +
          Math.pow(notes[i].position[2] - notes[j].position[2], 2)
        );
        if (dist < 3.5) {
          const lineGeometry = new THREE.BufferGeometry();
          const positions = new Float32Array([
            notes[i].position[0], notes[i].position[1], notes[i].position[2],
            notes[j].position[0], notes[j].position[1], notes[j].position[2],
          ]);
          lineGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
          const lineMaterial = new THREE.LineBasicMaterial({
            color: COLORS.connection,
            transparent: true,
            opacity: 0.15,
          });
          const line = new THREE.Line(lineGeometry, lineMaterial);
          scene.add(line);
          linesRef.current.push(line);
        }
      }
    }

    const starsGeometry = new THREE.BufferGeometry();
    const starsCount = 1000;
    const starsPositions = new Float32Array(starsCount * 3);
    for (let i = 0; i < starsCount * 3; i += 3) {
      const radius = 15 + Math.random() * 10;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      starsPositions[i] = radius * Math.sin(phi) * Math.cos(theta);
      starsPositions[i + 1] = radius * Math.sin(phi) * Math.sin(theta);
      starsPositions[i + 2] = radius * Math.cos(phi);
    }
    starsGeometry.setAttribute("position", new THREE.BufferAttribute(starsPositions, 3));
    const starsMaterial = new THREE.PointsMaterial({
      color: 0x4a5568,
      size: 0.05,
      transparent: true,
      opacity: 0.4,
    });
    const stars = new THREE.Points(starsGeometry, starsMaterial);
    scene.add(stars);

    let time = 0;

    function animate() {
      time += 0.003;
      animationRef.current = requestAnimationFrame(animate);

      const camera = cameraRef.current;
      if (camera) {
        camera.position.x = Math.sin(time * 0.1) * 15;
        camera.position.z = Math.cos(time * 0.1) * 15;
        camera.lookAt(0, 0, 0);
      }

      meshesRef.current.forEach((mesh, i) => {
        const note = notesRef.current[i];
        if (!note) return;
        const floatOffset = Math.sin(time * 2 + i * 0.5) * 0.02;
        mesh.position.y = note.position[1] + floatOffset;
        mesh.rotation.y += 0.002;
      });

      stars.rotation.y += 0.0001;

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

      const intersects = raycaster.intersectObjects(meshesRef.current);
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
      geometry.dispose();
      material.dispose();
      highlightMaterial.dispose();
      starsGeometry.dispose();
      starsMaterial.dispose();
      linesRef.current.forEach((line) => {
        line.geometry.dispose();
        (line.material as THREE.Material).dispose();
      });
    };
  }, [highlightedNoteId, onNoteClick]);

  useEffect(() => {
    if (!isInitialized) return;

    meshesRef.current.forEach((mesh) => {
      const noteId = mesh.userData.noteId;
      if (noteId === highlightedNoteId) {
        mesh.material = new THREE.MeshPhongMaterial({
          color: COLORS.highlighted,
          transparent: true,
          opacity: 1,
          shininess: 150,
          emissive: new THREE.Color(COLORS.highlighted),
          emissiveIntensity: 0.5,
        });
        highlightedMeshRef.current = mesh;
      } else {
        mesh.material = new THREE.MeshPhongMaterial({
          color: COLORS.normal,
          transparent: true,
          opacity: 0.8,
          shininess: 100,
        });
      }
    });
  }, [highlightedNoteId, isInitialized]);

  return (
    <div className="galaxy" ref={containerRef}>
      <div className="galaxy-header">
        <h2>GALAXY</h2>
        <span className="note-count">{notesRef.current.length} notes</span>
      </div>
      <div className="galaxy-legend">
        <span className="legend-item">
          <span className="legend-dot" style={{ background: "#4a90d9" }} />
          Notes
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: "#ffd700" }} />
          Highlighted
        </span>
        <span className="legend-item">
          <span className="legend-dot" style={{ background: "#3b82f6", opacity: 0.5 }} />
          Connections
        </span>
      </div>
    </div>
  );
}