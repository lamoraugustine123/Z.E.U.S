import { useEffect, useRef } from "react";

type ReactorState = "idle" | "thinking" | "speaking";

interface ReactorProps {
  state: ReactorState;
  audioLevel?: number;
  compact?: boolean;
}

const STATE_COLORS = {
  idle: "#00ffff",
  thinking: "#ffd700",
  speaking: "#ff4444",
};

const STATE_LABELS = {
  idle: "WAITING",
  thinking: "THINKING",
  speaking: "SPEAKING",
};

export default function Reactor({ state, audioLevel = 0, compact = false }: ReactorProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>();
  const timeRef = useRef(0);
  const particlesRef = useRef<Array<{ x: number; y: number; angle: number; radius: number; speed: number; size: number }>>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;

    function resize() {
      const currentCanvas = canvasRef.current;
      if (!currentCanvas) return;
      const currentCtx = currentCanvas.getContext("2d");
      if (!currentCtx) return;
      const rect = currentCanvas.getBoundingClientRect();
      currentCanvas.width = rect.width * dpr;
      currentCanvas.height = rect.height * dpr;
      currentCtx.scale(dpr, dpr);
      initParticles(rect.width, rect.height);
    }

    function initParticles(width: number, height: number) {
      const count = compact ? 20 : 60;
      particlesRef.current = [];
      for (let i = 0; i < count; i++) {
        const angle = (Math.PI * 2 * i) / count;
        const radius = Math.min(width, height) * 0.35;
        particlesRef.current.push({
          x: width / 2,
          y: height / 2,
          angle,
          radius,
          speed: 0.002 + Math.random() * 0.003,
          size: compact ? 1.5 : 2 + Math.random() * 3,
        });
      }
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
      const baseRadius = Math.min(width, height) * 0.3;

      timeRef.current += 0.016;

      ctx.clearRect(0, 0, width, height);

      const color = STATE_COLORS[state];
      const r = parseInt(color.slice(1, 3), 16);
      const g = parseInt(color.slice(3, 5), 16);
      const b = parseInt(color.slice(5, 7), 16);

      const pulseIntensity = state === "thinking" ? 0.3 + Math.sin(timeRef.current * 3) * 0.2 : 0.1;
      const speakIntensity = state === "speaking" ? audioLevel * 2 : 0;

      const ringRadius = baseRadius * (1 + pulseIntensity + speakIntensity);

      const gradient = ctx.createRadialGradient(
        centerX,
        centerY,
        ringRadius * 0.3,
        centerX,
        centerY,
        ringRadius * 1.5
      );
      gradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.15)`);
      gradient.addColorStop(0.5, `rgba(${r}, ${g}, ${b}, 0.05)`);
      gradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, width, height);

      ctx.save();
      ctx.translate(centerX, centerY);

      if (state === "speaking") {
        for (let i = 0; i < 3; i++) {
          const waveRadius = ringRadius * (1 + Math.sin(timeRef.current * 8 + i * 2) * 0.15 * audioLevel);
          ctx.beginPath();
          ctx.arc(0, 0, waveRadius, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${0.3 - i * 0.08})`;
          ctx.lineWidth = compact ? 1.5 : 2;
          ctx.stroke();
        }
      }

      ctx.beginPath();
      ctx.arc(0, 0, ringRadius, 0, Math.PI * 2);
      const glowGradient = ctx.createLinearGradient(-ringRadius, -ringRadius, ringRadius, ringRadius);
      glowGradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.8)`);
      glowGradient.addColorStop(0.5, `rgba(${r}, ${g}, ${b}, 1)`);
      glowGradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.6)`);
      ctx.strokeStyle = glowGradient;
      ctx.lineWidth = compact ? 2 : 3;
      ctx.shadowColor = color;
      ctx.shadowBlur = compact ? 12 + speakIntensity * 20 : 20 + speakIntensity * 30;
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.translate(centerX, centerY);

      particlesRef.current.forEach((p) => {
        if (state !== "idle") {
          p.angle += p.speed * (state === "thinking" ? 1 : 2);
        }
        p.radius = ringRadius * 0.9 + Math.sin(timeRef.current * 2 + p.angle * 5) * 5;
        p.x = centerX + Math.cos(p.angle) * p.radius;
        p.y = centerY + Math.sin(p.angle) * p.radius;

        const particleAlpha = state === "idle" ? 0.3 : 0.6 + Math.sin(timeRef.current * 4 + p.angle) * 0.2;
        ctx.beginPath();
        ctx.arc(p.x - centerX, p.y - centerY, p.size, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${particleAlpha})`;
        ctx.shadowColor = color;
        ctx.shadowBlur = compact ? 6 : 10;
        ctx.fill();
      });
      ctx.restore();

      if (state === "thinking") {
        const coreRadius = ringRadius * 0.15;
        ctx.beginPath();
        ctx.arc(centerX, centerY, coreRadius, 0, Math.PI * 2);
        const coreGradient = ctx.createRadialGradient(centerX, centerY, 0, centerX, centerY, coreRadius);
        coreGradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, 1)`);
        coreGradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.3)`);
        ctx.fillStyle = coreGradient;
        ctx.shadowColor = color;
        ctx.shadowBlur = compact ? 18 : 30;
        ctx.fill();
      }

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
        <span className="state-indicator" style={{ backgroundColor: STATE_COLORS[state] }} />
      </div>
    </div>
  );
}