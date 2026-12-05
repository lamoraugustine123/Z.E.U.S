import { useEffect, useRef } from "react";

type ReactorState = "idle" | "thinking" | "speaking";

interface ReactorProps {
  state: ReactorState;
  audioLevel?: number;
  compact?: boolean;
}

const STATE_COLORS = {
  idle: { primary: "#00ffff", secondary: "#00d4d4", tertiary: "#00a8a8", glow: "rgba(0, 255, 255" },
  thinking: { primary: "#ffd700", secondary: "#e6c200", tertiary: "#cc9900", glow: "rgba(255, 215, 0" },
  speaking: { primary: "#ff4444", secondary: "#e03333", tertiary: "#cc2222", glow: "rgba(255, 68, 68" },
};

const STATE_LABELS = {
  idle: "WAITING",
  thinking: "THINKING",
  speaking: "SPEAKING",
};

interface Ring {
  radius: number;
  baseRadius: number;
  rotation: number;
  rotationSpeed: number;
  thickness: number;
  opacity: number;
  glowIntensity: number;
  segments: number;
  segmentOffset: number;
  tiltX: number;
  tiltY: number;
  color: { r: number; g: number; b: number };
  pulsePhase: number;
}

export default function Reactor({ state, audioLevel = 0, compact = false }: ReactorProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>();
  const timeRef = useRef(0);
  const ringsRef = useRef<Ring[]>([]);
  const particlesRef = useRef<Array<{ 
    x: number; y: number; z: number; 
    angle: number; radius: number; 
    speed: number; size: number; 
    ringIndex: number;
    color: { r: number; g: number; b: number };
  }>>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const colors = STATE_COLORS[state];

    function resize() {
      const currentCanvas = canvasRef.current;
      if (!currentCanvas) return;
      const currentCtx = currentCanvas.getContext("2d");
      if (!currentCtx) return;
      const rect = currentCanvas.getBoundingClientRect();
      currentCanvas.width = rect.width * dpr;
      currentCanvas.height = rect.height * dpr;
      currentCtx.scale(dpr, dpr);
      initRings(rect.width, rect.height);
      initParticles(rect.width, rect.height);
    }

    function initRings(width: number, height: number) {
      const baseRadius = Math.min(width, height) * (compact ? 0.38 : 0.35);
      const ringCount = compact ? 5 : 8;
      
      ringsRef.current = [];
      for (let i = 0; i < ringCount; i++) {
        const progress = i / (ringCount - 1);
        const radius = baseRadius * (0.35 + progress * 0.65);
        const isOuter = i === ringCount - 1;
        const isInner = i === 0;
        
        ringsRef.current.push({
          radius,
          baseRadius: radius,
          rotation: Math.random() * Math.PI * 2,
          rotationSpeed: (isOuter ? -1 : 1) * (0.0008 + Math.random() * 0.0012) * (progress + 0.5),
          thickness: compact ? 2 : (isOuter ? 3 : isInner ? 2.5 : 1.5 + progress * 2),
          opacity: isOuter ? 0.9 : isInner ? 0.7 : 0.4 + progress * 0.3,
          glowIntensity: isOuter ? 1.0 : isInner ? 0.8 : 0.3 + progress * 0.4,
          segments: isOuter ? 12 : isInner ? 8 : 6 + Math.floor(progress * 8),
          segmentOffset: Math.random() * Math.PI * 2,
          tiltX: (Math.random() - 0.5) * 0.3,
          tiltY: (Math.random() - 0.5) * 0.3,
          color: colors.primary === "#00ffff" ? { r: 0, g: 255, b: 255 } : 
               colors.primary === "#ffd700" ? { r: 255, g: 215, b: 0 } : { r: 255, g: 68, b: 68 },
          pulsePhase: Math.random() * Math.PI * 2,
        });
      }
    }

    function initParticles(width: number, height: number) {
      const count = compact ? 30 : 80;
      particlesRef.current = [];
      const ringCount = ringsRef.current.length;
      
      for (let i = 0; i < count; i++) {
        const ringIndex = Math.floor(Math.random() * ringCount);
        const ring = ringsRef.current[ringIndex];
        const angle = Math.random() * Math.PI * 2;
        const radius = ring.baseRadius * (0.7 + Math.random() * 0.6);
        
        particlesRef.current.push({
          x: width / 2,
          y: height / 2,
          z: (Math.random() - 0.5) * 20,
          angle,
          radius,
          speed: 0.001 + Math.random() * 0.004,
          size: compact ? 1 : 1.5 + Math.random() * 2.5,
          ringIndex,
          color: ring.color,
        });
      }
    }

    function drawRing(ctx: CanvasRenderingContext2D, ring: Ring, centerX: number, centerY: number, time: number, pulseIntensity: number, speakIntensity: number) {
      const { r, g, b } = ring.color;
      const dynamicRadius = ring.radius * (1 + pulseIntensity * 0.15 + speakIntensity * 0.2);
      const dynamicThickness = ring.thickness * (1 + pulseIntensity * 0.3);
      const dynamicOpacity = ring.opacity * (0.6 + pulseIntensity * 0.4 + speakIntensity * 0.3);
      
      ring.rotation += ring.rotationSpeed * (state === "thinking" ? 1.5 : state === "speaking" ? 2 : 1);
      
      ctx.save();
      ctx.translate(centerX, centerY);
      
      const tiltX = ring.tiltX * Math.sin(time * 0.5 + ring.pulsePhase);
      const tiltY = ring.tiltY * Math.cos(time * 0.7 + ring.pulsePhase);
      
      ctx.transform(1, tiltY * 0.1, tiltX * 0.1, 1, 0, 0);
      
      const segmentAngle = (Math.PI * 2) / ring.segments;
      
      for (let s = 0; s < ring.segments; s++) {
        const segAngle = s * segmentAngle + ring.rotation + ring.segmentOffset;
        const nextAngle = segAngle + segmentAngle * 0.7;
        
        const pulse = Math.sin(time * 3 + s * 0.5 + ring.pulsePhase) * 0.15 + 0.85;
        const segRadius = dynamicRadius * pulse;
        const segThickness = dynamicThickness * pulse;
        const segOpacity = dynamicOpacity * pulse;
        
        const gradient = ctx.createLinearGradient(
          Math.cos(segAngle) * segRadius, Math.sin(segAngle) * segRadius,
          Math.cos(nextAngle) * segRadius, Math.sin(nextAngle) * segRadius
        );
        gradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${segOpacity * 0.5})`);
        gradient.addColorStop(0.5, `rgba(${r}, ${g}, ${b}, ${segOpacity})`);
        gradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${segOpacity * 0.5})`);
        
        ctx.beginPath();
        ctx.arc(0, 0, segRadius, segAngle, nextAngle);
        ctx.lineWidth = segThickness;
        ctx.strokeStyle = gradient;
        ctx.shadowColor = `rgb(${r}, ${g}, ${b})`;
        ctx.shadowBlur = compact ? 8 * ring.glowIntensity : 16 * ring.glowIntensity;
        ctx.stroke();
      }
      
      if (state === "speaking" && speakIntensity > 0) {
        for (let w = 0; w < 2; w++) {
          const waveRadius = dynamicRadius * (1 + Math.sin(time * 10 + w * Math.PI) * 0.08 * speakIntensity);
          ctx.beginPath();
          ctx.arc(0, 0, waveRadius, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${0.2 * speakIntensity * (1 - w * 0.4)})`;
          ctx.lineWidth = compact ? 1 : 1.5;
          ctx.shadowBlur = 0;
          ctx.stroke();
        }
      }
      
      ctx.restore();
    }

    function drawEnergyFlow(ctx: CanvasRenderingContext2D, centerX: number, centerY: number, time: number) {
      const ringCount = ringsRef.current.length;
      if (ringCount < 2) return;
      
      for (let i = 0; i < ringCount - 1; i++) {
        const inner = ringsRef.current[i];
        const outer = ringsRef.current[i + 1];
        
        const flowCount = compact ? 3 : 6;
        for (let f = 0; f < flowCount; f++) {
          const flowAngle = (time * 2 + f * (Math.PI * 2 / flowCount) + i) % (Math.PI * 2);
          const innerR = inner.radius * (1 + Math.sin(time * 3 + i + f) * 0.1);
          const outerR = outer.radius * (1 + Math.sin(time * 3 + i + f + 1) * 0.1);
          
          const { r, g, b } = inner.color;
          
          ctx.beginPath();
          ctx.moveTo(
            centerX + Math.cos(flowAngle) * innerR,
            centerY + Math.sin(flowAngle) * innerR
          );
          ctx.lineTo(
            centerX + Math.cos(flowAngle + 0.1) * outerR,
            centerY + Math.sin(flowAngle + 0.1) * outerR
          );
          
          const flowOpacity = (0.3 + Math.sin(time * 5 + f) * 0.2) * (state === "speaking" ? 1.5 : 1);
          ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${flowOpacity})`;
          ctx.lineWidth = compact ? 1 : 2;
          ctx.shadowColor = `rgb(${r}, ${g}, ${b})`;
          ctx.shadowBlur = 10;
          ctx.stroke();
        }
      }
    }

    function drawCore(ctx: CanvasRenderingContext2D, centerX: number, centerY: number, pulseIntensity: number) {
      const innerRing = ringsRef.current[0];
      const coreRadius = innerRing.radius * 0.25 * (1 + pulseIntensity * 0.5);
      const { r, g, b } = innerRing.color;
      
      const gradient = ctx.createRadialGradient(centerX, centerY, 0, centerX, centerY, coreRadius * 2);
      gradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, 1)`);
      gradient.addColorStop(0.3, `rgba(${r}, ${g}, ${b}, 0.8)`);
      gradient.addColorStop(0.6, `rgba(${r}, ${g}, ${b}, 0.4)`);
      gradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
      
      ctx.beginPath();
      ctx.arc(centerX, centerY, coreRadius * 2, 0, Math.PI * 2);
      ctx.fillStyle = gradient;
      ctx.shadowColor = `rgb(${r}, ${g}, ${b})`;
      ctx.shadowBlur = compact ? 20 : 40;
      ctx.fill();
      
      ctx.beginPath();
      ctx.arc(centerX, centerY, coreRadius, 0, Math.PI * 2);
      const coreGrad = ctx.createRadialGradient(centerX, centerY, 0, centerX, centerY, coreRadius);
      coreGrad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 1)`);
      coreGrad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.6)`);
      ctx.fillStyle = coreGrad;
      ctx.shadowBlur = compact ? 15 : 30;
      ctx.fill();
    }

    function draw() {
      const canvas = canvasRef.current;
      if (!canvas) return;

      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const rect = canvas.getBoundingClientRect();
      const width = rect.width;
      const height = rect.height;
      const centerX = width / 2;
      const centerY = height / 2;

      timeRef.current += 0.016;
      const time = timeRef.current;

      ctx.clearRect(0, 0, width, height);

      const pulseIntensity = state === "thinking" ? 0.4 + Math.sin(time * 2.5) * 0.25 : 0.15;
      const speakIntensity = state === "speaking" ? audioLevel * 1.5 : 0;

      const bgGradient = ctx.createRadialGradient(
        centerX, centerY, 0,
        centerX, centerY, Math.max(width, height) * 0.6
      );
      const { r: br, g: bg, b: bb } = ringsRef.current[0]?.color || { r: 0, g: 255, b: 255 };
      bgGradient.addColorStop(0, `rgba(${br}, ${bg}, ${bb}, 0.08)`);
      bgGradient.addColorStop(0.3, `rgba(${br}, ${bg}, ${bb}, 0.03)`);
      bgGradient.addColorStop(1, `rgba(${br}, ${bg}, ${bb}, 0)`);
      ctx.fillStyle = bgGradient;
      ctx.fillRect(0, 0, width, height);

      drawEnergyFlow(ctx, centerX, centerY, time);

      ringsRef.current.forEach((ring) => {
        drawRing(ctx, ring, centerX, centerY, time, pulseIntensity, speakIntensity);
      });

      drawCore(ctx, centerX, centerY, pulseIntensity);

      particlesRef.current.forEach((p) => {
        const ring = ringsRef.current[p.ringIndex];
        if (!ring) return;
        
        if (state !== "idle") {
          p.angle += p.speed * (state === "thinking" ? 1.2 : 2.5);
        }
        
        const radiusVariation = Math.sin(time * 1.5 + p.angle * 3) * 8;
        p.radius = ring.baseRadius * 0.85 + radiusVariation;
        p.x = centerX + Math.cos(p.angle) * p.radius;
        p.y = centerY + Math.sin(p.angle) * p.radius;
        p.z += Math.sin(time * 0.5 + p.angle) * 0.3;
        
        const particleAlpha = (state === "idle" ? 0.2 : 0.5) + Math.sin(time * 3 + p.angle * 2) * 0.2;
        const particleSize = p.size * (0.7 + Math.sin(time * 2 + p.angle) * 0.3);
        
        ctx.beginPath();
        ctx.arc(p.x, p.y, particleSize, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.color.r}, ${p.color.g}, ${p.color.b}, ${particleAlpha})`;
        ctx.shadowColor = `rgb(${p.color.r}, ${p.color.g}, ${p.color.b})`;
        ctx.shadowBlur = compact ? 6 : 12;
        ctx.fill();
      });

      animationRef.current = requestAnimationFrame(draw);
    }

    resize();
    window.addEventListener("resize", resize);
    draw();

    return () => {
      window.removeEventListener("resize", resize);
      if (animationRef.current) cancelAnimationFrame(animationRef.current);
    };
  }, [state, audioLevel, compact]);

  if (compact) {
    return (
      <canvas ref={canvasRef} className="reactor-canvas" aria-label={`Reactor: ${STATE_LABELS[state]}`} />
    );
  }

  return (
    <div className="reactor">
      <canvas ref={canvasRef} className="reactor-canvas" />
      <div className="reactor-state">
        <span className="state-label">{STATE_LABELS[state]}</span>
        <span className="state-indicator" style={{ backgroundColor: STATE_COLORS[state].primary }} />
      </div>
    </div>
  );
}