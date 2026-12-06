import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

export default function RotatingBackground() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [settings, setSettings] = useState({
    starDensity: 1,
    nebulaOpacity: 1,
    showPlanets: true,
    animationSpeed: 1,
  });

  useEffect(() => {
    if (!containerRef.current) return;

    const container = containerRef.current;
    const width = window.innerWidth;
    const height = window.innerHeight;

    // Scene
    const scene = new THREE.Scene();

    // Camera
    const camera = new THREE.PerspectiveCamera(60, width / height, 0.1, 10000);
    camera.position.z = 100;

    // Renderer
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: false });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    container.appendChild(renderer.domElement);

    // ========== STAR FIELD ==========
    const starGeometry = new THREE.BufferGeometry();
    const starCount = 8000 * settings.starDensity;
    const starPositions = new Float32Array(starCount * 3);
    const starColors = new Float32Array(starCount * 3);
    const starSizes = new Float32Array(starCount);
    const starPhases = new Float32Array(starCount);
    const starSpeeds = new Float32Array(starCount);

    for (let i = 0; i < starCount; i++) {
      const radius = 200 + Math.random() * 800;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);

      starPositions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
      starPositions[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta);
      starPositions[i * 3 + 2] = radius * Math.cos(phi);

      const colorChoice = Math.random();
      if (colorChoice < 0.4) {
        starColors[i * 3] = 1.0; starColors[i * 3 + 1] = 1.0; starColors[i * 3 + 2] = 1.0;
      } else if (colorChoice < 0.65) {
        starColors[i * 3] = 1.0; starColors[i * 3 + 1] = 0.95; starColors[i * 3 + 2] = 0.8;
      } else if (colorChoice < 0.85) {
        starColors[i * 3] = 0.8; starColors[i * 3 + 1] = 0.9; starColors[i * 3 + 2] = 1.0;
      } else {
        starColors[i * 3] = 1.0; starColors[i * 3 + 1] = 0.6; starColors[i * 3 + 2] = 0.4;
      }

      starSizes[i] = Math.random() * 2.5 + 0.5;
      starPhases[i] = Math.random() * Math.PI * 2;
      starSpeeds[i] = 0.3 + Math.random() * 1.2;
    }

    starGeometry.setAttribute("position", new THREE.BufferAttribute(starPositions, 3));
    starGeometry.setAttribute("color", new THREE.BufferAttribute(starColors, 3));
    starGeometry.setAttribute("size", new THREE.BufferAttribute(starSizes, 1));
    starGeometry.setAttribute("phase", new THREE.BufferAttribute(starPhases, 1));
    starGeometry.setAttribute("speed", new THREE.BufferAttribute(starSpeeds, 1));

    const starMaterial = new THREE.PointsMaterial({
      size: 1.5,
      vertexColors: true,
      transparent: true,
      opacity: 0.85,
      sizeAttenuation: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    const stars = new THREE.Points(starGeometry, starMaterial);
    scene.add(stars);

    // ========== NEBULA CLOUDS ==========
    const nebulaCount = 6;
    const nebulae: THREE.Mesh[] = [];

    for (let i = 0; i < nebulaCount; i++) {
      const nebulaGeometry = new THREE.SphereGeometry(180 + Math.random() * 120, 32, 32);
      const nebulaMaterial = new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0.08 * settings.nebulaOpacity,
        depthWrite: false,
        side: THREE.BackSide,
        blending: THREE.AdditiveBlending,
      });

      const colors = [
        new THREE.Color(0x003366), // Deep blue
        new THREE.Color(0x330066), // Deep purple
        new THREE.Color(0x660033), // Deep magenta
        new THREE.Color(0x004444), // Teal
        new THREE.Color(0x442200), // Amber
        new THREE.Color(0x220044), // Indigo
      ];

      nebulaMaterial.color = colors[i % colors.length];
      nebulaMaterial.onBeforeCompile = (shader) => {
        shader.uniforms.time = { value: 0 };
        shader.vertexShader = shader.vertexShader.replace(
          "#include <common>",
          `#include <common>
          uniform float time;
          varying vec3 vNormal;
          varying vec3 vPosition;`
        );
        shader.vertexShader = shader.vertexShader.replace(
          "#include <begin_vertex>",
          `#include <begin_vertex>
          vNormal = normalMatrix * normal;
          vPosition = position;`
        );
        shader.fragmentShader = shader.fragmentShader.replace(
          "#include <common>",
          `#include <common>
          uniform float time;
          varying vec3 vNormal;
          varying vec3 vPosition;`
        );
        shader.fragmentShader = shader.fragmentShader.replace(
          "gl_FragColor = vec4( outgoingLight, diffuseColor.a );",
          `
          float noise = sin(vPosition.x * 0.01 + time * 0.05) * 0.5 + 
                       sin(vPosition.y * 0.01 + time * 0.03) * 0.3 + 
                       sin(vPosition.z * 0.01 + time * 0.04) * 0.2;
          float rim = 1.0 - abs(dot(vNormal, vec3(0.0, 0.0, 1.0)));
          float alpha = (0.15 + noise * 0.15) * (0.3 + rim * 0.7);
          gl_FragColor = vec4(outgoingLight.rgb, alpha * diffuseColor.a);
          `
        );
      };

      const nebula = new THREE.Mesh(nebulaGeometry, nebulaMaterial);
      nebula.position.set(
        (Math.random() - 0.5) * 400,
        (Math.random() - 0.5) * 300,
        -300 - Math.random() * 400
      );
      nebula.rotation.set(Math.random(), Math.random(), Math.random());
      nebula.scale.setScalar(0.5 + Math.random() * 1.5);
      scene.add(nebula);
      nebulae.push(nebula);
    }

    // ========== PLANETS ==========
    const planets: { mesh: THREE.Mesh; orbitRadius: number; orbitSpeed: number; orbitAngle: number; tilt: THREE.Vector3; }[] = [];

    if (settings.showPlanets) {
      const planetData = [
        { size: 28, color: 0x886644, emissive: 0x442200, distance: 350, speed: 0.00015, rings: true, ringColor: 0xaaa8a0 },
        { size: 22, color: 0x6688aa, emissive: 0x224466, distance: 480, speed: 0.0001, rings: false },
        { size: 18, color: 0xaa4444, emissive: 0x662222, distance: 600, speed: 0.00007, rings: false },
        { size: 35, color: 0x8888aa, emissive: 0x444466, distance: 750, speed: 0.00005, rings: true, ringColor: 0x8888aa },
        { size: 15, color: 0x66aa66, emissive: 0x335533, distance: 900, speed: 0.00003, rings: false },
      ];

      planetData.forEach((p) => {
        const geometry = new THREE.SphereGeometry(p.size, 48, 48);
        const material = new THREE.MeshStandardMaterial({
          color: p.color,
          emissive: p.emissive,
          emissiveIntensity: 0.15,
          roughness: 0.7,
          metalness: 0.1,
        });

        const planet = new THREE.Mesh(geometry, material);
        
        // Add rings for some planets
        let rings: THREE.Mesh | null = null;
        if (p.rings) {
          const ringGeometry = new THREE.RingGeometry(p.size * 1.4, p.size * 2.2, 64);
          const ringMaterial = new THREE.MeshBasicMaterial({
            color: p.ringColor || 0xaaaaaa,
            transparent: true,
            opacity: 0.3,
            side: THREE.DoubleSide,
            depthWrite: false,
          });
          rings = new THREE.Mesh(ringGeometry, ringMaterial);
          rings.rotation.x = -Math.PI / 2.5;
          planet.add(rings);
        }

        const orbitRadius = p.distance;
        const orbitSpeed = p.speed;
        const orbitAngle = Math.random() * Math.PI * 2;
        const tilt = new THREE.Vector3(
          (Math.random() - 0.5) * 0.5,
          0,
          (Math.random() - 0.5) * 0.3
        );

        planets.push({ mesh: planet, orbitRadius, orbitSpeed, orbitAngle, tilt });
        scene.add(planet);
      });
    }

    // ========== DISTANT GALAXIES ==========
    const galaxyCount = 8;
    const galaxies: THREE.Points[] = [];

    for (let i = 0; i < galaxyCount; i++) {
      const gGeometry = new THREE.BufferGeometry();
      const gParticles = 800;
      const gPositions = new Float32Array(gParticles * 3);
      const gColors = new Float32Array(gParticles * 3);
      const gSizes = new Float32Array(gParticles);

      const centerX = (Math.random() - 0.5) * 2000;
      const centerY = (Math.random() - 0.5) * 1500;
      const centerZ = -500 - Math.random() * 2000;

      for (let j = 0; j < gParticles; j++) {
        const arm = Math.floor(j / (gParticles / 3));
        const armAngle = (arm / 3) * Math.PI * 2;
        const t = j / gParticles;
        const radius = (0.5 + t * 2.5) * (15 + Math.random() * 10);
        const angle = armAngle + t * Math.PI * 4 + Math.random() * 0.5;

        gPositions[j * 3] = centerX + Math.cos(angle) * radius;
        gPositions[j * 3 + 1] = centerY + Math.sin(angle) * radius * 0.3;
        gPositions[j * 3 + 2] = centerZ + (Math.random() - 0.5) * 20;

        const c = new THREE.Color().setHSL(0.6 + Math.random() * 0.15, 0.5, 0.5 + Math.random() * 0.3);
        gColors[j * 3] = c.r;
        gColors[j * 3 + 1] = c.g;
        gColors[j * 3 + 2] = c.b;
        gSizes[j] = Math.random() * 1.5 + 0.5;
      }

      gGeometry.setAttribute("position", new THREE.BufferAttribute(gPositions, 3));
      gGeometry.setAttribute("color", new THREE.BufferAttribute(gColors, 3));
      gGeometry.setAttribute("size", new THREE.BufferAttribute(gSizes, 1));

      const gMaterial = new THREE.PointsMaterial({
        size: 2,
        vertexColors: true,
        transparent: true,
        opacity: 0.4,
        sizeAttenuation: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });

      const galaxy = new THREE.Points(gGeometry, gMaterial);
      galaxies.push(galaxy);
      scene.add(galaxy);
    }

    // ========== COSMIC DUST ==========
    const dustGeometry = new THREE.BufferGeometry();
    const dustCount = 2000;
    const dustPositions = new Float32Array(dustCount * 3);
    const dustSizes = new Float32Array(dustCount);
    const dustPhases = new Float32Array(dustCount);

    for (let i = 0; i < dustCount; i++) {
      dustPositions[i * 3] = (Math.random() - 0.5) * 2000;
      dustPositions[i * 3 + 1] = (Math.random() - 0.5) * 1500;
      dustPositions[i * 3 + 2] = -100 - Math.random() * 1000;
      dustSizes[i] = Math.random() * 3 + 1;
      dustPhases[i] = Math.random() * Math.PI * 2;
    }

    dustGeometry.setAttribute("position", new THREE.BufferAttribute(dustPositions, 3));
    dustGeometry.setAttribute("size", new THREE.BufferAttribute(dustSizes, 1));
    dustGeometry.setAttribute("phase", new THREE.BufferAttribute(dustPhases, 1));

    const dustMaterial = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 2,
      transparent: true,
      opacity: 0.15,
      sizeAttenuation: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    const dust = new THREE.Points(dustGeometry, dustMaterial);
    scene.add(dust);

    // ========== LIGHTS ==========
    const ambientLight = new THREE.AmbientLight(0x222233, 0.5);
    scene.add(ambientLight);

    const sunLight = new THREE.DirectionalLight(0xffffee, 0.8);
    sunLight.position.set(500, 300, 200);
    scene.add(sunLight);

    const rimLight1 = new THREE.DirectionalLight(0x0088ff, 0.3);
    rimLight1.position.set(-400, -200, -300);
    scene.add(rimLight1);

    const rimLight2 = new THREE.DirectionalLight(0xff4488, 0.2);
    rimLight2.position.set(400, 200, -300);
    scene.add(rimLight2);

    // ========== ANIMATION ==========
    let animationId: number;
    let time = 0;

    const animate = () => {
      animationId = requestAnimationFrame(animate);
      time += 0.01 * settings.animationSpeed;

      // Stars twinkle
      const starSizesAttr = starGeometry.getAttribute("size") as THREE.BufferAttribute;
      const starPhasesAttr = starGeometry.getAttribute("phase") as THREE.BufferAttribute;
      const starSpeedsAttr = starGeometry.getAttribute("speed") as THREE.BufferAttribute;
      const starArray = starSizesAttr.array as Float32Array;
      const phaseArray = starPhasesAttr.array as Float32Array;
      const speedArray = starSpeedsAttr.array as Float32Array;

      for (let i = 0; i < starCount; i++) {
        starArray[i] = (Math.sin(time * speedArray[i] + phaseArray[i]) * 0.5 + 1.0) * (starSizesAttr.array[i] * 0.5);
      }
      starSizesAttr.needsUpdate = true;

      // Slow star field rotation
      stars.rotation.y += 0.000005 * settings.animationSpeed;
      stars.rotation.x += 0.000002 * settings.animationSpeed;

      // Nebula pulse
      nebulae.forEach((nebula, i) => {
        nebula.rotation.y += 0.00002 * settings.animationSpeed;
        nebula.rotation.x += 0.00001 * settings.animationSpeed;
        const scale = 1 + Math.sin(time * 0.3 + i) * 0.02;
        nebula.scale.setScalar((0.5 + (nebula.scale.x - 0.5)) * scale);
        
        if (nebula.material && "uniforms" in nebula.material) {
          (nebula.material as any).uniforms.time.value = time;
        }
      });

      // Planet orbits
      planets.forEach((p) => {
        p.orbitAngle += p.orbitSpeed * settings.animationSpeed;
        p.mesh.position.x = Math.cos(p.orbitAngle) * p.orbitRadius;
        p.mesh.position.z = Math.sin(p.orbitAngle) * p.orbitRadius;
        p.mesh.position.y = Math.sin(p.orbitAngle * 0.5) * p.orbitRadius * 0.1;
        p.mesh.rotation.y += 0.0005;
        p.mesh.rotation.x = p.tilt.x;
        p.mesh.rotation.z = p.tilt.z;
      });

      // Galaxies slow rotation
      galaxies.forEach((g, i) => {
        g.rotation.y += 0.000003 * settings.animationSpeed;
        g.rotation.z = Math.sin(time * 0.05 + i) * 0.05;
      });

      // Cosmic dust drift
      dust.rotation.y += 0.000008 * settings.animationSpeed;
      dust.rotation.x += 0.000003 * settings.animationSpeed;

      // Camera subtle drift
      camera.position.x = Math.sin(time * 0.07) * 3;
      camera.position.y = Math.cos(time * 0.05) * 2;
      camera.lookAt(0, 0, -500);

      renderer.render(scene, camera);
    };

    animate();

    // Resize handler
    const handleResize = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    // Load settings from localStorage
    const saved = localStorage.getItem("zeus-bg-settings");
    if (saved) {
      try {
        setSettings(JSON.parse(saved));
      } catch {}
    }

    return () => {
      cancelAnimationFrame(animationId);
      window.removeEventListener("resize", handleResize);
      renderer.dispose();
      starGeometry.dispose();
      starMaterial.dispose();
      nebulae.forEach(n => { n.geometry.dispose(); (n.material as THREE.Material).dispose(); });
      planets.forEach(p => { p.mesh.geometry.dispose(); (p.mesh.material as THREE.Material).dispose(); });
      galaxies.forEach(g => { g.geometry.dispose(); (g.material as THREE.Material).dispose(); });
      dustGeometry.dispose();
      dustMaterial.dispose();
      container.removeChild(renderer.domElement);
    };
  }, []);

  return (
    <div
      ref={containerRef}
      className="rotating-bg"
      style={{ width: "100%", height: "100%", position: "fixed", top: 0, left: 0, zIndex: -1 }}
      aria-hidden="true"
    />
  );
}