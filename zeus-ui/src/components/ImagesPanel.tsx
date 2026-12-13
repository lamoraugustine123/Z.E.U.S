import { useEffect, useState } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

const ASPECTS: Record<string, { label: string; width: number; height: number }> = {
  "1:1": { label: "Square 1:1", width: 1024, height: 1024 },
  "16:9": { label: "Wide 16:9", width: 1280, height: 720 },
  "9:16": { label: "Tall 9:16", width: 720, height: 1280 },
  "4:3": { label: "Classic 4:3", width: 1152, height: 864 },
  "3:4": { label: "Portrait 3:4", width: 864, height: 1152 },
};

interface JobState {
  id: string;
  status: string;
  progress: number;
  error?: string;
}

export default function ImagesPanel() {
  const api = useZeusApi();
  const [prompt, setPrompt] = useState("");
  const [provider, setProvider] = useState<string>(() => localStorage.getItem("zeus-image-provider") || "auto");
  const [aspect, setAspect] = useState("1:1");
  const [count, setCount] = useState(1);
  const [sourceId, setSourceId] = useState("");
  const [approveUpload, setApproveUpload] = useState(false);
  const [providers, setProviders] = useState<any[]>([]);
  const [library, setLibrary] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [job, setJob] = useState<JobState | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [needsApproval, setNeedsApproval] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [loading, setLoading] = useState(true);

  const selected = library.find((i) => i.id === selectedId) || null;
  const running = job && job.status !== "completed" && job.status !== "failed" && job.status !== "cancelled";

  async function refreshLibrary() {
    try {
      const items: any = await api.listImageLibrary(60);
      setLibrary(Array.isArray(items) ? items : []);
    } catch (err) {
      console.error("Failed to load image library", err);
    }
  }

  async function refreshProviders() {
    try {
      const items: any = await api.listImageProviders();
      setProviders(Array.isArray(items) ? items : []);
    } catch (err) {
      console.error("Failed to load image providers", err);
    }
  }

  useEffect(() => {
    (async () => {
      await Promise.all([refreshLibrary(), refreshProviders()]);
      setLoading(false);
    })();
    const onProviderChange = () => setProvider(localStorage.getItem("zeus-image-provider") || "auto");
    window.addEventListener("zeus-image-provider-changed", onProviderChange);
    return () => window.removeEventListener("zeus-image-provider-changed", onProviderChange);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!job || !running) return;
    const timer = setInterval(async () => {
      try {
        const fresh: any = await api.getImageJob(job.id);
        if (!fresh || fresh.error) return;
        setJob({ id: fresh.id, status: fresh.status, progress: fresh.progress ?? 0, error: fresh.error });
        if (fresh.status === "completed") {
          await refreshLibrary();
          const images = fresh.results?.images || [];
          if (images.length > 0) setSelectedId(images[0].id);
        } else if (fresh.status === "failed") {
          setJobError(fresh.error || "Generation failed");
        }
      } catch (err) {
        console.error("Failed to poll image job", err);
      }
    }, 2500);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id, running]);

  async function handleGenerate() {
    if (!prompt.trim() || running) return;
    setJobError(null);
    setNeedsApproval(false);
    const dims = ASPECTS[aspect];
    try {
      const res: any = await api.generateImage({
        prompt: prompt.trim(),
        provider: provider === "auto" ? undefined : provider,
        width: dims.width,
        height: dims.height,
        count,
        source_image_id: sourceId || undefined,
        approve_external_upload: approveUpload ? true : undefined,
      });
      if (res?.needs_approval) {
        setNeedsApproval(true);
        setJobError(res.error || "This provider needs your approval to upload the reference image.");
        return;
      }
      if (res?.error) {
        setJobError(res.error);
        return;
      }
      if (res?.job_id) {
        setJob({ id: res.job_id, status: res.status || "queued", progress: 0 });
      }
    } catch (err) {
      console.error("Image generation failed to start", err);
      setJobError("Could not reach the backend to start generation.");
    }
  }

  async function handleCancel() {
    if (!job) return;
    try {
      await api.cancelImageJob(job.id);
      setJob({ ...job, status: "cancelled" });
    } catch (err) {
      console.error("Failed to cancel image job", err);
    }
  }

  async function handleDelete() {
    if (!selected) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    setDeleting(true);
    try {
      await api.deleteImageLibraryItem(selected.id);
      setLibrary((prev) => prev.filter((i) => i.id !== selected.id));
      setSelectedId(null);
      setConfirmDelete(false);
    } catch (err) {
      console.error("Failed to delete image", err);
    } finally {
      setDeleting(false);
    }
  }

  function handleVariation() {
    if (!selected) return;
    setPrompt(selected.enhanced_prompt || selected.prompt || "");
    setSourceId(selected.id);
    setApproveUpload(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const providerOptions = [
    { value: "auto", label: "Auto — free APIs first, then local" },
    ...providers
      .filter((p) => ["pollinations", "huggingface", "comfyui", "browser"].includes(p.id))
      .map((p) => ({
        value: p.id,
        label: `${p.name}${p.available ? "" : " (unavailable)"}`,
      })),
  ];

  return (
    <div className="images-panel">
      <section className="images-generate">
        <h3 className="images-section-title">Create image</h3>
        <label className="images-field">
          <span>Prompt</span>
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe the image… e.g. a lighthouse at dusk, watercolor"
            rows={3}
          />
        </label>

        <div className="images-row">
          <label className="images-field">
            <span>Provider</span>
            <select value={provider} onChange={(e) => setProvider(e.target.value)} className="images-select">
              {providerOptions.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </label>
          <label className="images-field">
            <span>Aspect</span>
            <select value={aspect} onChange={(e) => setAspect(e.target.value)} className="images-select">
              {Object.entries(ASPECTS).map(([key, v]) => (
                <option key={key} value={key}>{v.label}</option>
              ))}
            </select>
          </label>
          <label className="images-field images-field-narrow">
            <span>Count</span>
            <select value={count} onChange={(e) => setCount(parseInt(e.target.value, 10))} className="images-select">
              {[1, 2, 3, 4].map((n) => (
                <option key={n} value={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>

        <label className="images-field">
          <span>Reference image (image-to-image)</span>
          <select value={sourceId} onChange={(e) => setSourceId(e.target.value)} className="images-select">
            <option value="">None — text-to-image</option>
            {library.map((i) => (
              <option key={i.id} value={i.id}>{(i.prompt || "image").slice(0, 48)}</option>
            ))}
          </select>
        </label>

        {sourceId && provider !== "comfyui" && (
          <label className="images-approve">
            <input type="checkbox" checked={approveUpload} onChange={(e) => setApproveUpload(e.target.checked)} />
            <span>I approve uploading the reference image to the selected provider</span>
          </label>
        )}
        {needsApproval && (
          <p className="images-warning">ZEUS needs approval before uploading your reference image to an external provider. Tick the approval box above, or choose the local ComfyUI provider.</p>
        )}
        {provider === "pollinations" && (
          <p className="images-hint">Pollinations free tier caps size to ~768px and images carry a small logo. One image per 45s.</p>
        )}

        <div className="images-actions">
          <button className="images-generate-btn" onClick={handleGenerate} disabled={!prompt.trim() || !!running}>
            {running ? "Generating…" : "Generate"}
          </button>
          <button className="images-refresh-btn" onClick={() => { refreshLibrary(); refreshProviders(); }} type="button">
            Refresh
          </button>
        </div>

        {job && (
          <div className="images-job" role="status">
            <div className="images-job-head">
              <span>{running ? "Generating…" : job.status}</span>
              {running && (
                <button className="images-cancel-btn" onClick={handleCancel} type="button">Cancel</button>
              )}
            </div>
            <div className="images-progress">
              <div className="images-progress-fill" style={{ width: `${job.progress || 0}%` }} />
            </div>
            {job.status === "completed" && <p className="images-job-done">Done — saved to your library.</p>}
            {job.status === "cancelled" && <p className="images-job-done">Cancelled.</p>}
          </div>
        )}
        {jobError && <p className="images-error" role="alert">{jobError}</p>}
      </section>

      <div className="images-library-row">
      <section className="images-library">
        <h4>Image Library{library.length > 0 && <span className="images-count">{library.length}</span>}</h4>
        {loading ? (
          <p className="images-hint">Loading library…</p>
        ) : library.length === 0 ? (
          <p className="images-hint">No images yet. Generate your first one above — it will be saved here.</p>
        ) : (
          <div className="images-grid">
            {library.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`images-thumb${selectedId === item.id ? " active" : ""}`}
                onClick={() => { setSelectedId(item.id); setConfirmDelete(false); }}
                title={item.prompt}
              >
                <img src={api.imageFileUrl(item.id)} alt={item.prompt || "Generated image"} loading="lazy" />
                <span className="images-thumb-provider">{item.provider || "?"}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      {selected && (
        <section className="images-detail">
          <img src={api.imageFileUrl(selected.id)} alt={selected.prompt || "Generated image"} className="images-detail-img" />
          <p className="images-detail-prompt">{selected.prompt}</p>
          {selected.enhanced_prompt && selected.enhanced_prompt !== selected.prompt && (
            <p className="images-detail-prompt muted">Enhanced: {selected.enhanced_prompt}</p>
          )}
          <dl className="images-meta">
            <div><dt>Provider</dt><dd>{selected.provider || "—"}</dd></div>
            <div><dt>Model</dt><dd>{selected.model || "—"}</dd></div>
            <div><dt>Size</dt><dd>{selected.width}×{selected.height}</dd></div>
            <div><dt>Created</dt><dd>{selected.created_at ? new Date(selected.created_at).toLocaleString() : "—"}</dd></div>
          </dl>
          <div className="images-detail-actions">
            <button type="button" onClick={() => setPrompt(selected.enhanced_prompt || selected.prompt || "")}>Reuse prompt</button>
            <button type="button" className="primary" onClick={handleVariation}>Variation from this</button>
            <button
              type="button"
              className={confirmDelete ? "danger" : ""}
              onClick={handleDelete}
              disabled={deleting}
              onBlur={() => setConfirmDelete(false)}
            >
              {deleting ? "Deleting…" : confirmDelete ? "Click again to confirm delete" : "Delete"}
            </button>
          </div>
        </section>
      )}
      </div>
    </div>
  );
}
