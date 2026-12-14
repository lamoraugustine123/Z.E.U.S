import { useMemo, useRef, useState } from "react";
import katex from "katex";
import "katex/dist/katex.min.css";
import {
  Block,
  CardSpec,
  ChartSpec,
  parseBlocks,
  parseInline,
  stripForSpeech,
} from "./richMarkdown";

const PALETTE = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)", "var(--chart-6)", "var(--chart-7)", "var(--chart-8)"];

function MathTex({ tex, display = false }: { tex: string; display?: boolean }) {
  const html = useMemo(() => {
    try {
      return katex.renderToString(tex, { displayMode: display, throwOnError: false, trust: false, strict: false });
    } catch {
      return null;
    }
  }, [tex, display]);
  if (html === null) {
    return display
      ? <div className="rich-math-display rich-math-fallback">{tex}</div>
      : <code className="rich-inline-code">{tex}</code>;
  }
  return display
    ? <div className="rich-math-display" dangerouslySetInnerHTML={{ __html: html }} />
    : <span className="rich-inline-math" dangerouslySetInnerHTML={{ __html: html }} />;
}

function InlineText({ text }: { text: string }) {
  const segments = useMemo(() => parseInline(text), [text]);
  return (
    <>
      {segments.map((s, i) => {
        switch (s.kind) {
          case "code": return <code key={i} className="rich-inline-code">{s.text}</code>;
          case "math": return <MathTex key={i} tex={s.text} />;
          case "bold": return <strong key={i}>{s.text}</strong>;
          case "italic": return <em key={i}>{s.text}</em>;
          case "strike": return <s key={i}>{s.text}</s>;
          case "link":
            return (
              <a key={i} href={s.href} target="_blank" rel="noreferrer noopener">{s.text}</a>
            );
          default: return <span key={i}>{s.text}</span>;
        }
      })}
    </>
  );
}

const TOKEN_RE =
  /(\/\/.*$|#.*$)|("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)|(\b(?:def|return|if|else|elif|for|while|import|from|class|const|let|var|function|await|async|new|type|interface|public|private|static)\b)|(\b\d+(?:\.\d+)?\b)/gm;

function HighlightedCode({ code }: { code: string }) {
  const lines = code.split("\n");
  return (
    <>
      {lines.map((line, li) => {
        const nodes: React.ReactNode[] = [];
        let last = 0;
        let m: RegExpExecArray | null;
        TOKEN_RE.lastIndex = 0;
        while ((m = TOKEN_RE.exec(line)) !== null) {
          if (m.index > last) nodes.push(<span key={`t${last}`}>{line.slice(last, m.index)}</span>);
          const cls = m[1] ? "tok-com" : m[2] ? "tok-str" : m[3] ? "tok-kw" : "tok-num";
          nodes.push(<span key={`t${m.index}`} className={cls}>{m[0]}</span>);
          last = m.index + m[0].length;
          if (m[0].length === 0) TOKEN_RE.lastIndex++;
        }
        if (last < line.length || nodes.length === 0) nodes.push(<span key="rest">{line.slice(last)}</span>);
        return <div key={li} className="code-line">{nodes.length ? nodes : " "}</div>;
      })}
    </>
  );
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { /* clipboard API unavailable in some contexts */ }
  };
  return (
    <div className="rich-code-block">
      <div className="rich-code-header">
        <span>{lang || "code"}</span>
        <button type="button" className="rich-copy-btn" onClick={copy}>{copied ? "Copied ✓" : "Copy"}</button>
      </div>
      <pre className="rich-code"><HighlightedCode code={code} /></pre>
    </div>
  );
}

function isNumericCell(s: string): boolean {
  return /^-?[\d.,]+%?$/.test(s.trim());
}

function TableView({ title, headers, rows }: { title?: string; headers: string[]; rows: string[][] }) {
  return (
    <div className="rich-table-wrap">
      {title && <div className="rich-table-title">{title}</div>}
      <table className="rich-table">
        <thead>
          <tr>{headers.map((h, i) => <th key={i}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, ri) => (
            <tr key={ri}>
              {row.map((cell, ci) => (
                <td key={ci} className={isNumericCell(cell) ? "num" : undefined}>
                  <InlineText text={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type ChartType = "bar" | "line" | "pie";

function ChartView({ spec }: { spec: ChartSpec }) {
  const [type, setType] = useState<ChartType>(spec.type);
  const [hovered, setHovered] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const { labels, values } = spec;
  const hasNegative = values.some((v) => v < 0);
  const effectiveType: ChartType = type === "pie" && hasNegative ? "bar" : type;

  const W = 560;
  const H = 240;
  const PAD = { top: 16, right: 12, bottom: 28, left: 12 };
  const minV = Math.min(0, ...values);
  const maxV = Math.max(0, ...values);
  const range = maxV - minV || 1;
  const y = (v: number) => PAD.top + ((maxV - v) / range) * (H - PAD.top - PAD.bottom);
  const zeroY = y(0);
  const slot = (W - PAD.left - PAD.right) / Math.max(labels.length, 1);
  const total = values.reduce((a, b) => a + b, 0);

  let angle = -Math.PI / 2;
  const pieSlices = values.map((v, i) => {
    const frac = total > 0 && v > 0 ? v / total : 0;
    const start = angle;
    angle += frac * Math.PI * 2;
    const cx = W / 2;
    const cy = H / 2;
    const r = Math.min(W, H) / 2 - 14;
    const x1 = cx + r * Math.cos(start);
    const y1 = cy + r * Math.sin(start);
    const x2 = cx + r * Math.cos(angle);
    const y2 = cy + r * Math.sin(angle);
    const large = frac > 0.5 ? 1 : 0;
    return { i, d: `M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} Z`, frac };
  });

  return (
    <div className="rich-chart">
      <div className="rich-chart-head">
        <span className="rich-chart-title">
          {spec.title || (hovered !== null ? `${labels[hovered]}: ${values[hovered]}` : "Chart")}
        </span>
        <span className="rich-chart-controls">
          {(["bar", "line", "pie"] as ChartType[]).map((t) => (
            <button
              key={t}
              type="button"
              disabled={t === "pie" && hasNegative}
              className={`rich-chart-btn${effectiveType === t ? " active" : ""}`}
              onClick={() => setType(t)}
            >
              {t}
            </button>
          ))}
          <button type="button" className={`rich-chart-btn${showTable ? " active" : ""}`} onClick={() => setShowTable((s) => !s)}>
            table
          </button>
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="rich-chart-svg" role="img" aria-label={spec.title || "chart"}>
        {effectiveType === "pie" &&
          pieSlices.map((s) => (
            <path
              key={s.i}
              d={s.d}
              style={{ fill: PALETTE[s.i % PALETTE.length] }}
              opacity={hovered === null || hovered === s.i ? 1 : 0.35}
              onMouseEnter={() => setHovered(s.i)}
              onMouseLeave={() => setHovered(null)}
            >
              <title>{`${labels[s.i]}: ${values[s.i]}`}</title>
            </path>
          ))}
        {effectiveType === "pie" && (
          <text x={W / 2} y={H / 2} textAnchor="middle" className="rich-chart-total">
            {total}
          </text>
        )}
        {effectiveType !== "pie" && (
          <>
            {[0, 0.25, 0.5, 0.75, 1].map((f) => {
              const gy = PAD.top + f * (H - PAD.top - PAD.bottom);
              return <line key={f} x1={PAD.left} x2={W - PAD.right} y1={gy} y2={gy} className="rich-chart-grid" />;
            })}
            <line x1={PAD.left} x2={W - PAD.right} y1={zeroY} y2={zeroY} className="rich-chart-axis" />
            {effectiveType === "bar" &&
              values.map((v, i) => (
                <rect
                  key={i}
                  x={PAD.left + i * slot + slot * 0.18}
                  y={Math.min(y(v), zeroY)}
                  width={slot * 0.64}
                  height={Math.max(Math.abs(zeroY - y(v)), 1)}
                  rx={3}
                  style={{ fill: PALETTE[i % PALETTE.length] }}
                  opacity={hovered === null || hovered === i ? 1 : 0.35}
                  onMouseEnter={() => setHovered(i)}
                  onMouseLeave={() => setHovered(null)}
                >
                  <title>{`${labels[i]}: ${v}`}</title>
                </rect>
              ))}
            {effectiveType === "line" && (
              <>
                <polyline
                  points={values.map((v, i) => `${PAD.left + i * slot + slot / 2},${y(v)}`).join(" ")}
                  fill="none"
                  style={{ stroke: "var(--accent-cyan)" }}
                  strokeWidth={2.5}
                />
                {values.map((v, i) => (
                  <circle
                    key={i}
                    cx={PAD.left + i * slot + slot / 2}
                    cy={y(v)}
                    r={hovered === i ? 6 : 4}
                    style={{ fill: PALETTE[i % PALETTE.length] }}
                    onMouseEnter={() => setHovered(i)}
                    onMouseLeave={() => setHovered(null)}
                  >
                    <title>{`${labels[i]}: ${v}`}</title>
                  </circle>
                ))}
              </>
            )}
            {labels.map((label, i) => (
              <text
                key={i}
                x={PAD.left + i * slot + slot / 2}
                y={H - 8}
                textAnchor="middle"
                className="rich-chart-label"
                opacity={hovered === null || hovered === i ? 1 : 0.4}
                onMouseEnter={() => setHovered(i)}
                onMouseLeave={() => setHovered(null)}
              >
                {label}
              </text>
            ))}
          </>
        )}
      </svg>
      <div className="rich-chart-legend">
        {labels.map((label, i) => (
          <button
            key={i}
            type="button"
            className={`rich-chart-chip${hovered === i ? " active" : ""}`}
            onMouseEnter={() => setHovered(i)}
            onMouseLeave={() => setHovered(null)}
            onClick={() => setHovered(i)}
          >
            <span className="rich-chart-dot" style={{ background: PALETTE[i % PALETTE.length] }} />
            {label}: {values[i]}
          </button>
        ))}
      </div>
      {showTable && (
        <TableView
          headers={["Label", "Value"]}
          rows={labels.map((l, i) => [l, String(values[i])])}
        />
      )}
    </div>
  );
}

function FlowView({ block }: { block: Extract<Block, { kind: "flow" }> }) {
  const byId = new Map(block.nodes.map((n) => [n.id, n]));
  const edgeGeom = block.edges.map((e) => {
    const a = byId.get(e.from);
    const b = byId.get(e.to);
    if (!a || !b) return null;
    const dx = b.cx - a.cx;
    const dy = b.cy - a.cy;
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len;
    const uy = dy / len;
    return {
      e,
      x1: a.cx + ux * 82,
      y1: a.cy + uy * 30,
      x2: b.cx - ux * 82,
      y2: b.cy - uy * 30,
      mx: (a.cx + b.cx) / 2,
      my: (a.cy + b.cy) / 2,
    };
  });
  const wrap = (label: string, maxChars: number): string[] => {
    const words = label.split(/\s+/).filter(Boolean);
    const lines: string[] = [];
    let cur = "";
    for (const w of words) {
      if ((cur + " " + w).trim().length > maxChars && cur) { lines.push(cur); cur = w; }
      else cur = (cur + " " + w).trim();
      if (lines.length === 2) break;
    }
    if (cur && lines.length < 3) lines.push(cur);
    return lines.slice(0, 3);
  };

  return (
    <div className="rich-flow">
      <svg viewBox={`0 0 ${block.width} ${block.height}`} className="rich-flow-svg" role="img" aria-label="flowchart">
        <defs>
          <marker id="rich-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
            <path d="M0,0 L8,3 L0,6 Z" style={{ fill: "var(--accent-cyan)" }} />
          </marker>
        </defs>
        {edgeGeom.filter(Boolean).map((g, i) => (
          <g key={i}>
            <line x1={g!.x1} y1={g!.y1} x2={g!.x2} y2={g!.y2} style={{ stroke: "var(--accent-cyan)" }} strokeWidth={1.8} markerEnd="url(#rich-arrow)" />
            {g!.e.label && (
              <text x={g!.mx} y={g!.my - 6} textAnchor="middle" className="rich-flow-edge-label">
                {g!.e.label}
              </text>
            )}
          </g>
        ))}
        {block.nodes.map((n) => (
          <g key={n.id}>
            {n.shape === "diamond" ? (
              <polygon
                points={`${n.cx},${n.cy - n.h / 2} ${n.cx + n.w / 2},${n.cy} ${n.cx},${n.cy + n.h / 2} ${n.cx - n.w / 2},${n.cy}`}
                className="rich-flow-node diamond"
              />
            ) : (
              <rect
                x={n.cx - n.w / 2}
                y={n.cy - n.h / 2}
                width={n.w}
                height={n.h}
                rx={n.shape === "pill" ? n.h / 2 : 10}
                className="rich-flow-node"
              />
            )}
            {wrap(n.label, 18).map((line, li, arr) => (
              <text
                key={li}
                x={n.cx}
                y={n.cy + (li - (arr.length - 1) / 2) * 14 + 4}
                textAnchor="middle"
                className="rich-flow-label"
              >
                {line}
              </text>
            ))}
          </g>
        ))}
      </svg>
    </div>
  );
}

function CardsView({ cards }: { cards: CardSpec[] }) {
  return (
    <div className="rich-cards">
      {cards.map((c, i) => {
        const color = c.color && /^[a-zA-Z#][a-zA-Z0-9#]*$/.test(c.color) ? c.color : "var(--accent-cyan)";
        return (
          <div key={i} className="rich-card" style={{ borderTopColor: color }}>
            <div className="rich-card-head">
              {c.icon && <span className="rich-card-icon" style={{ color }}>{c.icon}</span>}
              <span className="rich-card-title">{c.title}</span>
            </div>
            {c.description && <p className="rich-card-desc">{c.description}</p>}
            {c.stats && c.stats.length > 0 && (
              <div className="rich-card-stats">
                {c.stats.map((s, si) => (
                  <span key={si} className="rich-card-stat">
                    <span className="rich-card-stat-label">{s.label}</span>
                    <span className="rich-card-stat-value">{s.value}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function SolutionStepsView({ block }: { block: Extract<Block, { kind: "steps" }> }) {
  const answerIsBareTex = !!block.answer && !block.answer.includes("$") && /[=^_\\]/.test(block.answer);
  return (
    <div className="rich-steps-wrap">
      <ol className="rich-steps">
        {block.steps.map((step, i) => (
          <li key={i} className="rich-step">
            <span className="rich-step-badge" aria-hidden="true">{i + 1}</span>
            <div className="rich-step-body">
              {step.text && <div className="rich-step-text"><InlineText text={step.text} /></div>}
              {step.math?.split("\n").map((line, mi) => (
                <MathTex key={mi} tex={line} display />
              ))}
            </div>
          </li>
        ))}
      </ol>
      {block.answer && (
        <div className="rich-answer">
          <span className="rich-answer-label">✓ Answer</span>
          {answerIsBareTex
            ? <MathTex tex={block.answer as string} display />
            : <span className="rich-answer-value"><InlineText text={block.answer} /></span>}
        </div>
      )}
    </div>
  );
}

function VoiceButton({ content }: { content: string }) {
  const [state, setState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  const ctxRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<AudioBufferSourceNode | null>(null);

  const stop = () => {
    try { sourceRef.current?.stop(); } catch { /* already stopped */ }
    sourceRef.current = null;
    setState("idle");
  };

  const speak = async () => {
    if (state === "playing" || state === "loading") { stop(); return; }
    const plain = stripForSpeech(content).slice(0, 1200);
    if (!plain) return;
    setState("loading");
    try {
      const res = await fetch(
        `http://127.0.0.1:8765/api/v1/tts/synthesize?text=${encodeURIComponent(plain)}`,
        { method: "POST" }
      );
      if (!res.ok || (res.headers.get("content-type") || "").includes("application/json")) {
        throw new Error("voice unavailable");
      }
      const buf = await res.arrayBuffer();
      const Ctx = window.AudioContext || (window as any).webkitAudioContext;
      if (!ctxRef.current) ctxRef.current = new Ctx();
      const ctx = ctxRef.current;
      if (ctx.state === "suspended") await ctx.resume();
      const audio = await ctx.decodeAudioData(buf.slice(0));
      try { sourceRef.current?.stop(); } catch { /* already stopped */ }
      const src = ctx.createBufferSource();
      src.buffer = audio;
      src.connect(ctx.destination);
      src.onended = () => setState("idle");
      sourceRef.current = src;
      setState("playing");
      src.start();
    } catch {
      setState("error");
      setTimeout(() => setState("idle"), 3000);
    }
  };

  return (
    <div className="rich-voice-row">
      <button
        type="button"
        className={`rich-listen-btn${state === "playing" ? " playing" : ""}`}
        onClick={speak}
        aria-label="Listen to this answer"
      >
        {state === "playing" ? "■ Stop" : state === "loading" ? "…" : "🔊 Listen"}
      </button>
      {state === "error" && <span className="rich-voice-error">Voice unavailable right now</span>}
      {state === "playing" && <span className="rich-voice-pulse" aria-hidden="true">♪ playing…</span>}
    </div>
  );
}

export default function RichResponse({
  content,
  role,
}: {
  content: string;
  role?: string;
}) {
  const blocks = useMemo(() => parseBlocks(content || ""), [content]);

  return (
    <div className="rich-response">
      {blocks.map((block, i) => {
        switch (block.kind) {
          case "heading": {
            const Tag = (`h${Math.min(block.level + 2, 6)}`) as "h3" | "h4" | "h5" | "h6";
            return <Tag key={i} className={`rich-h rich-h${block.level}`}><InlineText text={block.text} /></Tag>;
          }
          case "paragraph":
            return <p key={i} className="rich-p"><InlineText text={block.text} /></p>;
          case "blockquote":
            return (
              <blockquote key={i} className="rich-quote">
                {block.text.split("\n").map((l, li) => (
                  <p key={li}><InlineText text={l} /></p>
                ))}
              </blockquote>
            );
          case "hr":
            return <hr key={i} className="rich-hr" />;
          case "list":
            return block.ordered ? (
              <ol key={i} className="rich-list">
                {block.items.map((it, li) => <li key={li}><InlineText text={it.text} /></li>)}
              </ol>
            ) : (
              <ul key={i} className="rich-list">
                {block.items.map((it, li) => (
                  <li key={li}>
                    {it.checked !== undefined && (
                      <span className="rich-task-box" aria-hidden="true">{it.checked ? "☑" : "☐"}</span>
                    )}
                    <InlineText text={it.text} />
                  </li>
                ))}
              </ul>
            );
          case "chartlist":
            return (
              <div key={i}>
                <ChartView spec={{ type: "bar", labels: block.labels, values: block.values }} />
                <ul className="rich-list">
                  {block.items.map((it, li) => <li key={li}><InlineText text={it.text} /></li>)}
                </ul>
              </div>
            );
          case "code":
            return <CodeBlock key={i} lang={block.lang} code={block.code} />;
          case "math":
            return <MathTex key={i} tex={block.tex} display />;
          case "steps":
            return <SolutionStepsView key={i} block={block} />;
          case "table":
            return <TableView key={i} title={block.title} headers={block.headers} rows={block.rows} />;
          case "chart":
            return <ChartView key={i} spec={block.spec} />;
          case "cards":
            return <CardsView key={i} cards={block.cards} />;
          case "flow":
            return <FlowView key={i} block={block} />;
          default:
            return null;
        }
      })}
      {role === "assistant" && content && <VoiceButton content={content} />}
    </div>
  );
}
