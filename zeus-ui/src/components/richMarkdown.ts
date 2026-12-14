/* Dynamic response renderer — pure parsing helpers (no React, no DOM).
 *
 * Turns an assistant message into typed blocks: markdown structure, fenced
 * directives (```chart / ```table / ```mermaid / ```card), markdown tables,
 * auto-charts from numeric lists, and flowchart layout. The React component
 * (RichResponse.tsx) only renders these blocks, so all parsing logic here is
 * directly testable.
 */

export interface ChartSpec {
  type: "bar" | "line" | "pie";
  title?: string;
  labels: string[];
  values: number[];
}

export interface CardSpec {
  icon?: string;
  title: string;
  description?: string;
  color?: string;
  stats?: { label: string; value: string }[];
}

export interface FlowNode {
  id: string;
  label: string;
  shape: "rect" | "diamond" | "pill";
  cx: number;
  cy: number;
  w: number;
  h: number;
}

export interface FlowEdge {
  from: string;
  to: string;
  label?: string;
}

export type InlineSegment =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "math"; text: string }
  | { kind: "bold"; text: string }
  | { kind: "italic"; text: string }
  | { kind: "strike"; text: string }
  | { kind: "link"; text: string; href: string };

export interface SolutionStep {
  text: string;
  math?: string;
}

export type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; ordered: boolean; items: { text: string; checked?: boolean }[] }
  | { kind: "chartlist"; labels: string[]; values: number[]; items: { text: string }[] }
  | { kind: "blockquote"; text: string }
  | { kind: "hr" }
  | { kind: "code"; lang: string; code: string }
  | { kind: "math"; tex: string }
  | { kind: "steps"; steps: SolutionStep[]; answer?: string }
  | { kind: "table"; title?: string; headers: string[]; rows: string[][] }
  | { kind: "chart"; spec: ChartSpec }
  | { kind: "cards"; cards: CardSpec[] }
  | { kind: "flow"; title?: string; nodes: FlowNode[]; edges: FlowEdge[]; width: number; height: number };

const FENCE_RE = /^```([\w-]*)\s*$/;
const HEADING_RE = /^(#{1,4})\s+(.*)$/;
const HR_RE = /^\s*(-{3,}|\*{3,}|_{3,})\s*$/;
const LIST_RE = /^\s*(?:[-*+]\s+|\d+[.)]\s+)(.*)$/;
const TASK_RE = /^\[([ xX])\]\s+(.*)$/;
const TABLE_SEP_RE = /^\s*\|?[\s:|-]+\|?\s*$/;
const NUMERIC_ITEM_RE = /^(.+?)\s*[:\-–—]\s*(-?\d+(?:\.\d+)?)\s*$/;

function splitCells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

function parseChartSpec(raw: string): ChartSpec | null {
  try {
    const data = JSON.parse(raw);
    const labels: string[] = Array.isArray(data.labels) ? data.labels.map(String) : [];
    const values: number[] = Array.isArray(data.values)
      ? data.values.map((v: unknown) => Number(v))
      : [];
    if (labels.length < 1 || labels.length !== values.length || values.some((v) => Number.isNaN(v))) {
      return null;
    }
    const type = ["bar", "line", "pie"].includes(data.type) ? data.type : "bar";
    return { type, title: data.title ? String(data.title) : undefined, labels, values };
  } catch {
    return null;
  }
}

function parseTableSpec(raw: string): { title?: string; headers: string[]; rows: string[][] } | null {
  try {
    const data = JSON.parse(raw);
    if (!Array.isArray(data.headers) || !Array.isArray(data.rows)) return null;
    return {
      title: data.title ? String(data.title) : undefined,
      headers: data.headers.map(String),
      rows: data.rows.map((r: unknown) => (Array.isArray(r) ? r.map(String) : [String(r)])),
    };
  } catch {
    return null;
  }
}

function parseCardsSpec(raw: string): CardSpec[] | null {
  try {
    const data = JSON.parse(raw);
    const list = Array.isArray(data) ? data : [data];
    const cards: CardSpec[] = [];
    for (const c of list) {
      if (!c || typeof c !== "object" || !("title" in c)) continue;
      cards.push({
        icon: c.icon ? String(c.icon) : undefined,
        title: String(c.title),
        description: c.description ? String(c.description) : undefined,
        color: c.color ? String(c.color) : undefined,
        stats: Array.isArray(c.stats)
          ? c.stats.map((s: any) => ({ label: String(s.label ?? ""), value: String(s.value ?? "") }))
          : undefined,
      });
    }
    return cards.length ? cards : null;
  } catch {
    return null;
  }
}

interface ParsedFlow {
  nodes: FlowNode[];
  edges: FlowEdge[];
  width: number;
  height: number;
}

const NODE_TOKEN_RE =
  /^([A-Za-z0-9_]+)\s*(?:\[([^\]]*)\]|\{([^}]*)\}|\(([^)]*)\)|\(\[([^\]]*)\]\))?\s*(?::\s*(.*))?$/;

export function parseFlowchart(code: string): ParsedFlow | null {
  const order: string[] = [];
  const shapes = new Map<string, FlowNode["shape"]>();
  const labels = new Map<string, string>();
  const edges: FlowEdge[] = [];

  const register = (token: string): { id: string; trailing?: string } | null => {
    const m = token.trim().match(NODE_TOKEN_RE);
    if (!m) {
      // Fallback: leading identifier is still a usable node id.
      const loose = token.trim().match(/^([A-Za-z0-9_]+)/);
      if (!loose) return null;
      const id = loose[1];
      if (!labels.has(id)) { order.push(id); labels.set(id, id); shapes.set(id, "rect"); }
      return { id };
    }
    const [, id, rect, diamond, paren, stadium, trailing] = m;
    if (!labels.has(id)) {
      order.push(id);
      const label = rect ?? diamond ?? paren ?? stadium ?? id;
      labels.set(id, label.trim() || id);
      shapes.set(id, diamond !== undefined ? "diamond" : stadium !== undefined || paren !== undefined ? "pill" : "rect");
    }
    return { id, trailing: trailing?.trim() || undefined };
  };

  let vertical = false;
  for (const rawLine of code.split("\n")) {
    const line = rawLine.trim();
    if (!line) continue;
    const dir = line.match(/^(?:flowchart|graph)\s+(TD|TB|LR|RL|BT)\b/i);
    if (dir) {
      vertical = ["TD", "TB", "BT"].includes(dir[1].toUpperCase());
      continue;
    }
    // Normalize dashed labelled edges: B -- Yes --> C  =>  B -->|Yes| C
    const normalized = line.replace(/--\s*([^-<>]+?)\s*-->/g, (_m, lbl: string) => ` -->|${lbl.trim()}| `);
    // Split on arrows, keeping optional |edge label| on the following token.
    const parts = normalized.split(/\s*(?:-->|---)\s*/).filter((p) => p.trim() !== "");
    if (parts.length < 1) continue;
    let prev: string | null = null;
    let pendingLabel: string | undefined;
    for (const part of parts) {
      let token = part.trim();
      const pipe = token.match(/^\|([^|]*)\|\s*(.*)$/);
      if (pipe) {
        pendingLabel = pipe[1].trim() || pendingLabel;
        token = pipe[2];
      }
      const node = register(token);
      if (!node) continue;
      if (prev) {
        edges.push({ from: prev, to: node.id, label: pendingLabel || node.trailing });
        pendingLabel = undefined;
      }
      prev = node.id;
    }
  }

  if (order.length < 2 || edges.length < 1) return null;

  // Columns = longest-path layering (bounded iterations handle cycles).
  const col = new Map<string, number>(order.map((id) => [id, 0]));
  for (let iter = 0; iter < order.length; iter++) {
    let changed = false;
    for (const e of edges) {
      const next = (col.get(e.from) ?? 0) + 1;
      if (next > (col.get(e.to) ?? 0) && next < order.length) {
        col.set(e.to, next);
        changed = true;
      }
    }
    if (!changed) break;
  }
  const rowsInCol = new Map<number, number>();
  const nodes: FlowNode[] = order.map((id) => {
    const c = col.get(id) ?? 0;
    const row = rowsInCol.get(c) ?? 0;
    rowsInCol.set(c, row + 1);
    // LR: layer -> column (x), position-in-layer -> row (y).
    // TD: layer -> row (y), position-in-layer -> column (x).
    return {
      id,
      label: labels.get(id) ?? id,
      shape: shapes.get(id) ?? "rect",
      cx: vertical ? 25 + row * 190 + 75 : 25 + c * 190 + 75,
      cy: vertical ? 25 + c * 84 + 23 : 25 + row * 84 + 23,
      w: 150,
      h: 46,
    };
  });
  const maxCol = Math.max(...col.values());
  const maxRows = Math.max(...rowsInCol.values());
  return vertical
    ? { nodes, edges, width: 50 + maxRows * 190, height: 50 + (maxCol + 1) * 84 }
    : { nodes, edges, width: 50 + (maxCol + 1) * 190, height: 50 + maxRows * 84 };
}

const DISPLAY_MATH_RE = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]/g;

export function extractDisplayMath(text: string): { text: string; math?: string } {
  const parts: string[] = [];
  let math: string | undefined;
  let last = 0;
  DISPLAY_MATH_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = DISPLAY_MATH_RE.exec(text)) !== null) {
    parts.push(text.slice(last, m.index));
    const found = (m[1] ?? m[2] ?? "").trim();
    math = math ? `${math}\n${found}` : found;
    last = m.index + m[0].length;
  }
  if (!math) return { text };
  parts.push(text.slice(last));
  return { text: parts.join(" ").replace(/\s+/g, " ").trim(), math };
}

const MATHY_RE = /\$[^$\n]+\$|\\\([\s\S]+?\\\)|\b[A-Za-z]\s*=|\d\s*(?:=|\+|-|\*|\/|×|÷|\^|%|print)/;

export function isMathy(text: string): boolean {
  return MATHY_RE.test(text) && /\d|=|\^|_|\\/.test(text);
}

function parseStepsFence(code: string): { steps: SolutionStep[]; answer?: string } {
  const chunks: string[][] = [];
  let answer: string | undefined;
  let current: string[] | null = null;
  const flush = () => { if (current) chunks.push(current); current = null; };
  for (const raw of code.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const stepStart = line.match(/^(?:step\s*\d+\s*[:.)-]?|#{0,3}\s*(?:step\s*)?\d+\s*[.)]\s+)(.*)$/i);
    if (stepStart) {
      flush();
      current = [stepStart[1]];
      continue;
    }
    const answerMatch = line.match(/^(?:\*\*)?answer\s*(?:\*\*)?\s*[:：]?\s*(?:\*\*)?\s*(.+)$/i);
    if (answerMatch && current) {
      flush();
      answer = answerMatch[1].trim().replace(/^\*\*/, "").replace(/\*\*$/, "").trim();
      continue;
    }
    if (!current) current = [];
    current.push(line);
  }
  flush();
  const steps: SolutionStep[] = chunks.map((chunk) => {
    const { text, math } = extractDisplayMath(chunk.join("\n"));
    return { text, math };
  }).filter((s) => s.text || s.math);
  return { steps, answer };
}

export function parseBlocks(text: string): Block[] {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  const collectList = (start: number): { items: { text: string; checked?: boolean }[]; ordered: boolean; next: number } => {
    const items: { text: string; checked?: boolean }[] = [];
    let ordered = false;
    let j = start;
    while (j < lines.length) {
      const m = lines[j].match(LIST_RE);
      if (!m) break;
      if (/^\s*\d+[.)]/.test(lines[j])) ordered = true;
      const task = m[1].match(TASK_RE);
      items.push(task ? { text: task[2], checked: task[1].toLowerCase() === "x" } : { text: m[1] });
      j++;
    }
    return { items, ordered, next: j };
  };

  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "") { i++; continue; }

    const fence = line.match(FENCE_RE);
    if (fence) {
      const lang = fence[1].toLowerCase();
      const body: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i])) { body.push(lines[i]); i++; }
      i++; // closing fence (or EOF)
      const code = body.join("\n");
      if (lang === "chart") {
        const spec = parseChartSpec(code);
        blocks.push(spec ? { kind: "chart", spec } : { kind: "code", lang, code });
      } else if (lang === "table") {
        const t = parseTableSpec(code);
        blocks.push(t ? { kind: "table", ...t } : { kind: "code", lang, code });
      } else if (lang === "card" || lang === "cards") {
        const cards = parseCardsSpec(code);
        blocks.push(cards ? { kind: "cards", cards } : { kind: "code", lang, code });
      } else if (lang === "mermaid" || lang === "flowchart" || lang === "diagram") {
        const flow = parseFlowchart(code);
        blocks.push(flow ? { kind: "flow", ...flow } : { kind: "code", lang, code });
      } else if (lang === "math" || lang === "tex" || lang === "latex") {
        blocks.push({ kind: "math", tex: code.trim() });
      } else if (lang === "steps" || lang === "solution") {
        const parsed = parseStepsFence(code);
        blocks.push(parsed.steps.length ? { kind: "steps", ...parsed } : { kind: "code", lang, code });
      } else {
        blocks.push({ kind: "code", lang, code });
      }
      continue;
    }

    const heading = line.match(HEADING_RE);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2].trim() });
      i++;
      continue;
    }

    if (HR_RE.test(line)) { blocks.push({ kind: "hr" }); i++; continue; }

    if (line.trim().startsWith(">")) {
      const parts: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        parts.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ kind: "blockquote", text: parts.join("\n") });
      continue;
    }

    // Markdown table: header row + separator row.
    if (line.includes("|") && i + 1 < lines.length && TABLE_SEP_RE.test(lines[i + 1]) && lines[i + 1].includes("-")) {
      const headers = splitCells(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") {
        rows.push(splitCells(lines[i]));
        i++;
      }
      blocks.push({ kind: "table", headers, rows });
      continue;
    }

    // Display math: $$...$$ or \[...\] on its own (single- or multi-line).
    if (line.trim().startsWith("$$") || line.trim().startsWith("\\[")) {
      const bracket = line.trim().startsWith("\\[");
      const parts: string[] = [line.trim()];
      i++;
      const closedOnFirstLine = bracket
        ? /\\\[\s*[\s\S]*\\\]\s*$/.test(line.trim())
        : /^[\s\S]*\$\$\s*$/.test(line.trim().slice(2)) && line.trim() !== "$$";
      if (!closedOnFirstLine) {
        while (i < lines.length) {
          parts.push(lines[i].trim());
          const done = bracket ? lines[i].trim().endsWith("\\]") : lines[i].trim().endsWith("$$");
          i++;
          if (done) break;
        }
      }
      const tex = parts.join("\n").replace(/^\$\$|^\\\[/, "").replace(/\$\$\s*$|\\\]\s*$/, "").trim();
      if (tex) blocks.push({ kind: "math", tex });
      continue;
    }

    if (LIST_RE.test(line)) {
      const { items, ordered, next } = collectList(i);
      i = next;
      const numeric = items.map((it) => it.text.match(NUMERIC_ITEM_RE));
      if (items.length >= 3 && numeric.every(Boolean) && !ordered) {
        blocks.push({
          kind: "chartlist",
          labels: (numeric as RegExpMatchArray[]).map((m) => m[1].trim()),
          values: (numeric as RegExpMatchArray[]).map((m) => Number(m[2])),
          items,
        });
      } else if (ordered && items.length >= 2 && items.filter((it) => isMathy(it.text)).length >= Math.ceil(items.length / 2)) {
        const all = items.map((it) => {
          const { text, math } = extractDisplayMath(it.text);
          return { text: text || it.text, math };
        });
        const lastStep = all[all.length - 1];
        const answerMatch = lastStep && /^(?:\*\*)?answer\b/i.test(lastStep.text.replace(/^\*\*/, ""));
        const answer = answerMatch ? lastStep.math || lastStep.text.replace(/^(?:\*\*)?answer\s*(?:\*\*)?\s*[:：]?\s*/i, "").trim() : undefined;
        blocks.push({
          kind: "steps",
          steps: answerMatch ? all.slice(0, -1) : all,
          answer: answer || undefined,
        });
      } else {
        blocks.push({ kind: "list", ordered, items });
      }
      continue;
    }

    // Paragraph: consume until blank or a structural line.
    const parts: string[] = [line.trim()];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !FENCE_RE.test(lines[i]) &&
      !HEADING_RE.test(lines[i]) &&
      !HR_RE.test(lines[i]) &&
      !LIST_RE.test(lines[i]) &&
      !lines[i].trim().startsWith(">")
    ) {
      parts.push(lines[i].trim());
      i++;
    }
    blocks.push({ kind: "paragraph", text: parts.join(" ") });
  }
  return blocks;
}

const INLINE_RE = /(`[^`]+`)|(\$\$[\s\S]+?\$\$)|(\$(?:\\.|[^$\n])+?\$)|(\\\([\s\S]+?\\\))|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*|_[^_]+_)|(~~[^~]+~~)|(\[[^\]]+\]\((https?:[^)\s]+)\))/g;

function isLikelyInlineMath(raw: string): boolean {
  const s = raw.trim();
  if (!s || /\s{2,}/.test(s)) return false;
  if (/^\d{1,3}(?:,\d{3})*(?:\.\d+)?$/.test(s)) return false; // money amount
  if (/\b(and|or|the|is|are|for|with|to|of)\b/i.test(s) && !/[=^_\\{}<>]/.test(s)) return false;
  return /(?:[=^_\\{}<>+\-*/×÷%]|\b\d+\s*[-+*/]\s*\d|[A-Za-z]\s*=)/.test(s);
}

export function parseInline(text: string): InlineSegment[] {
  const segments: InlineSegment[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  INLINE_RE.lastIndex = 0;
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) segments.push({ kind: "text", text: text.slice(last, m.index) });
    if (m[1]) segments.push({ kind: "code", text: m[1].slice(1, -1) });
    else if (m[2]) segments.push({ kind: "math", text: m[2].slice(2, -2).trim() });
    else if (m[3] && isLikelyInlineMath(m[3].slice(1, -1))) segments.push({ kind: "math", text: m[3].slice(1, -1).trim() });
    else if (m[4]) segments.push({ kind: "math", text: m[4].slice(2, -2).trim() });
    else if (m[3]) segments.push({ kind: "text", text: m[0] });
    else if (m[5]) segments.push({ kind: "bold", text: m[5].slice(2, -2) });
    else if (m[6]) segments.push({ kind: "italic", text: m[6].slice(1, -1) });
    else if (m[7]) segments.push({ kind: "strike", text: m[7].slice(2, -2) });
    else if (m[8]) {
      const link = m[8].match(/^\[([^\]]+)\]\((https?:[^)\s]+)\)$/);
      if (link) segments.push({ kind: "link", text: link[1], href: link[2] });
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) segments.push({ kind: "text", text: text.slice(last) });
  return segments;
}

/** Prose-only version of a message for TTS: no code/charts/markup read aloud. */
export function stripForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " Detail omitted. ")
    .replace(/\$\$[\s\S]*?\$\$/g, " ")
    .replace(/\$[^$\n]*?\$/g, " ")
    .replace(/\\\[[\s\S]*?\\\]/g, " ")
    .replace(/\\\([\s\S]*?\\\)/g, " ")
    .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, "$1")
    .replace(/^#{1,4}\s+/gm, "")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*\d+[.)]\s+/gm, "")
    .replace(/^>\s?/gm, "")
    .replace(/\|/g, ", ")
    .replace(/[*_`~]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export const DEMO_RICH_CONTENT = `# Dynamic Renderer Demo

ZEUS can answer with **markdown**, tables, charts, diagrams, cards, code — and voice.

## Sales by quarter

| Quarter | Revenue | Growth |
| --- | --- | --- |
| Q1 | 120 | 5% |
| Q2 | 180 | 50% |
| Q3 | 150 | -17% |

\`\`\`chart
{"type":"bar","title":"Revenue by quarter","labels":["Q1","Q2","Q3","Q4"],"values":[120,180,150,210]}
\`\`\`

## How a request flows

\`\`\`mermaid
flowchart LR
User[You ask] --> Router{Cloud or local?}
Router -->|Cloud| Model[OpenRouter model]
Router -->|Local| Ollama[Ollama]
Model --> Answer[Rich answer + voice]
Ollama --> Answer
\`\`\`

\`\`\`card
{"icon":"◆","title":"Response time","description":"Typical routed answer","color":"#00e5ff","stats":[{"label":"Simple","value":"~2s"},{"label":"Tool call","value":"~6s"}]}
\`\`\`

\`\`\`python
def greet(name):
    return f"Hello, {name}!"
\`\`\`

- Apples: 42
- Bananas: 27
- Oranges: 35

## Maths, step by step

\`\`\`steps
Step 1: Use the quadratic formula $x = \\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}$ with $a=2$, $b=-7$, $c=3$.
Step 2: Substitute: $$x = \\frac{7 \\pm \\sqrt{49-24}}{4} = \\frac{7 \\pm 5}{4}$$
Step 3: Solve both cases: $$x_1 = \\frac{12}{4} = 3, \\quad x_2 = \\frac{2}{4} = 0.5$$
Answer: **$x = 3$ or $x = 0.5$**
\`\`\`

Press **Listen** below any ZEUS reply to hear it spoken while you read.`;
