import { useState, useEffect, type ReactNode } from "react";
import { useZeusApi } from "../hooks/useZeusApi";
import type { ModelInfo } from "../types";

const SETTINGS_KEY = "zeus-settings";

interface Settings {
  mood: string;
  fontScale: number;
  compactMode: boolean;
  soundEnabled: boolean;
  autoScroll: boolean;
  showModelTags: boolean;
  showTimestamps: boolean;
}

const defaultSettings: Settings = {
  mood: "normal",
  fontScale: 1,
  compactMode: false,
  soundEnabled: true,
  autoScroll: true,
  showModelTags: true,
  showTimestamps: true,
};

function loadSettings(): Settings {
  try {
    const stored = localStorage.getItem(SETTINGS_KEY);
    if (stored) {
      return { ...defaultSettings, ...JSON.parse(stored) };
    }
  } catch (e) {
    console.error("Failed to load settings", e);
  }
  return defaultSettings;
}

function saveSettings(settings: Settings) {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch (e) {
    console.error("Failed to save settings", e);
  }
}

type SectionId = "appearance" | "assistant" | "models" | "images" | "chat" | "permissions" | "about";

const SECTION_ICONS: Record<SectionId, ReactNode> = {
  appearance: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="13.5" cy="6.5" r=".5" fill="currentColor" />
      <circle cx="17.5" cy="10.5" r=".5" fill="currentColor" />
      <circle cx="8.5" cy="7.5" r=".5" fill="currentColor" />
      <circle cx="6.5" cy="12.5" r=".5" fill="currentColor" />
      <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z" />
    </svg>
  ),
  assistant: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 8V4H8" />
      <rect width="16" height="12" x="4" y="8" rx="2" />
      <path d="M2 14h2" />
      <path d="M20 14h2" />
      <path d="M15 13v2" />
      <path d="M9 13v2" />
    </svg>
  ),
  models: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <rect x="9" y="9" width="6" height="6" />
      <path d="M15 2v2" />
      <path d="M15 20v2" />
      <path d="M2 15h2" />
      <path d="M2 9h2" />
      <path d="M20 15h2" />
      <path d="M20 9h2" />
      <path d="M9 2v2" />
      <path d="M9 20v2" />
    </svg>
  ),
  images: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect width="18" height="18" x="3" y="3" rx="2" />
      <circle cx="9" cy="9" r="2" />
      <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
    </svg>
  ),
  chat: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  permissions: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  ),
  about: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <path d="M12 16v-4" />
      <path d="M12 8h.01" />
    </svg>
  ),
};

function SettingRow({ label, hint, children }: { label: ReactNode; hint?: string; children: ReactNode }) {
  return (
    <div className="setting-row">
      <div className="setting-text">
        <span className="setting-label">{label}</span>
        {hint && <span className="setting-hint">{hint}</span>}
      </div>
      <div className="setting-control">{children}</div>
    </div>
  );
}

function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <label className="permission-switch setting-switch">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} aria-label={label} />
      <span className="switch-slider"></span>
    </label>
  );
}

interface PermissionRow {
  capability: string;
  description: string;
  granted: boolean;
  needs_prompt: boolean;
  state?: string;
  high_risk: boolean;
}

export default function SettingsPanel({
  onClose,
  initialSection = "appearance",
}: {
  onClose: () => void;
  initialSection?: SectionId;
}) {
  const api = useZeusApi();
  const [activeSection, setActiveSection] = useState<SectionId>(initialSection);
  const [mood, setMoodState] = useState<string>("normal");
  const [moods, setMoods] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<Settings>(defaultSettings);
  const [provider, setProvider] = useState<string>(localStorage.getItem("zeus-model-provider") || "local");
  const [availableModels, setAvailableModels] = useState<ModelInfo[]>([]);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [permissions, setPermissions] = useState<PermissionRow[]>([]);
  const [loadingPermissions, setLoadingPermissions] = useState(false);
  const [pendingCapability, setPendingCapability] = useState<string | null>(null);
  const [permissionQuery, setPermissionQuery] = useState("");
  const [imageProvider, setImageProvider] = useState<string>(localStorage.getItem("zeus-image-provider") || "auto");
  const [imageStatus, setImageStatus] = useState<any>(null);
  const [siteName, setSiteName] = useState("");
  const [siteUrl, setSiteUrl] = useState("");
  const [sitePermitted, setSitePermitted] = useState(false);
  const [siteMsg, setSiteMsg] = useState<string | null>(null);
  const lastUsedModel = localStorage.getItem("zeus-last-used-model") || "";
  const lastUsedProvider = localStorage.getItem("zeus-last-used-provider") || "";

  useEffect(() => {
    async function loadMood() {
      try {
        const res: any = await api.getMood();
        setMoodState(res.mood || "normal");
        setMoods(res.moods || []);
      } catch (err) {
        console.error("Failed to load mood", err);
      }
    }

    const loaded = loadSettings();
    setSettings(loaded);
    setMoodState(loaded.mood);

    document.documentElement.style.setProperty('--font-scale', loaded.fontScale.toString());

    loadMood();
    loadPermissions();
  }, []);

  useEffect(() => {
    (async () => {
      try {
        setImageStatus(await api.getImageStatus());
      } catch (err) {
        console.error("Failed to load image status", err);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleAddSite() {
    setSiteMsg(null);
    if (!siteName.trim() || !siteUrl.trim()) {
      setSiteMsg("Name and website URL are required.");
      return;
    }
    try {
      const res: any = await api.addImageProvider({
        name: siteName.trim(),
        website: siteUrl.trim(),
        kind: "website",
        automation_permitted: sitePermitted,
      });
      if (res?.error) {
        setSiteMsg(res.error);
      } else {
        setSiteMsg(`Added “${res?.name || siteName}” to the catalogue.`);
        setSiteName("");
        setSiteUrl("");
        setSitePermitted(false);
      }
    } catch (err) {
      console.error("Failed to add image provider", err);
      setSiteMsg("Could not reach the backend to add this provider.");
    }
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function loadPermissions() {
    setLoadingPermissions(true);
    try {
      const perms: any = await api.listPermissions();
      setPermissions(perms || []);
    } catch (err) {
      console.error("Failed to load permissions", err);
    } finally {
      setLoadingPermissions(false);
    }
  }

  async function handlePermissionChange(capability: string, grant: boolean) {
    setPendingCapability(capability);
    try {
      if (grant) {
        await api.grantPermission(capability);
      } else {
        await api.denyPermission(capability);
      }
      await loadPermissions();
    } catch (err) {
      console.error("Failed to update permission", err);
    } finally {
      setPendingCapability(null);
    }
  }

  useEffect(() => {
    async function loadModels() {
      try {
        const models: ModelInfo[] = await api.listModels("all");
        setAvailableModels(models || []);
        setModelsError(null);
      } catch (err) {
        console.error("Failed to load models", err);
        setModelsError("Failed to load available models");
      }
    }
    loadModels();
  }, [api]);

  async function handleMoodChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const newMood = e.target.value;
    setSaving(true);
    try {
      const res: any = await api.setMood(newMood);
      setMoodState(res.mood || newMood);
      updateSetting("mood", res.mood || newMood);
    } catch (err) {
      console.error("Failed to set mood", err);
    } finally {
      setSaving(false);
    }
  }

  function updateSetting<K extends keyof Settings>(key: K, value: Settings[K]) {
    const newSettings = { ...settings, [key]: value };
    setSettings(newSettings);
    saveSettings(newSettings);

    switch (key) {
      case "fontScale":
        document.documentElement.style.setProperty('--font-scale', (value as number).toString());
        break;
    }
  }

  const grantedCount = permissions.filter((p) => p.granted).length;
  const pendingCount = permissions.filter((p) => (p.state ? p.state === "prompt" : p.needs_prompt && !p.granted)).length;
  const deniedCount = permissions.filter((p) => p.state === "denied").length;
  const visiblePermissions = permissions.filter((p) => {
    const q = permissionQuery.trim().toLowerCase();
    if (!q) return true;
    return p.capability.toLowerCase().includes(q) || p.description.toLowerCase().includes(q);
  });

  const sections: { id: SectionId; label: string; badge?: string }[] = [
    { id: "appearance", label: "Appearance" },
    { id: "assistant", label: "Assistant" },
    { id: "models", label: "Models" },
    { id: "images", label: "Images" },
    { id: "chat", label: "Chat" },
    { id: "permissions", label: "Permissions", badge: permissions.length ? `${grantedCount}/${permissions.length}` : undefined },
    { id: "about", label: "About" },
  ];

  return (
    <div className="settings-overlay" onClick={onClose}>
      <div className="settings-panel" role="dialog" aria-modal="true" aria-label="Settings" onClick={(e) => e.stopPropagation()}>
        <header className="settings-header">
          <div>
            <h2>Settings</h2>
            <p>Appearance, assistant, models, chat and permissions.</p>
          </div>
          <button className="settings-close" onClick={onClose} aria-label="Close settings">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </header>

        <div className="settings-body">
          <nav className="settings-nav" aria-label="Settings sections">
            {sections.map((section) => (
              <button
                key={section.id}
                type="button"
                className={`settings-nav-btn${activeSection === section.id ? " active" : ""}`}
                onClick={() => setActiveSection(section.id)}
                aria-current={activeSection === section.id ? "page" : undefined}
              >
                {SECTION_ICONS[section.id]}
                <span>{section.label}</span>
                {section.badge && <span className="settings-nav-badge">{section.badge}</span>}
              </button>
            ))}
            <p className="settings-nav-footer">Changes apply immediately and are saved on this device.</p>
          </nav>

          <div className="settings-content">
            {activeSection === "appearance" && (
              <section className="settings-section">
                <h3>Appearance</h3>
                <p className="settings-section-desc">Fonts and visual effects for the interface.</p>

                <SettingRow label="Font size" hint="Scale text across the whole interface.">
                  <input
                    type="range"
                    min="0.75"
                    max="1.5"
                    step="0.05"
                    value={settings.fontScale}
                    onChange={(e) => updateSetting("fontScale", parseFloat(e.target.value))}
                    className="setting-slider"
                    aria-label="Font size scale"
                  />
                  <span className="setting-value">{Math.round(settings.fontScale * 100)}%</span>
                </SettingRow>

                <SettingRow label="Compact mode" hint="Smaller panels to fit more on screen.">
                  <Toggle checked={settings.compactMode} onChange={(v) => updateSetting("compactMode", v)} label="Compact mode" />
                </SettingRow>
              </section>
            )}

            {activeSection === "assistant" && (
              <section className="settings-section">
                <h3>Assistant</h3>
                <p className="settings-section-desc">How ZEUS presents itself and responds.</p>

                <SettingRow label="Assistant mood" hint="Sets the tone of ZEUS's system prompt.">
                  <select id="mood-select" value={mood} onChange={handleMoodChange} disabled={saving} className="setting-select">
                    {moods.map((m) => (
                      <option key={m} value={m}>
                        {m.charAt(0).toUpperCase() + m.slice(1)}
                      </option>
                    ))}
                  </select>
                  {saving && <span className="saving-indicator">Saving...</span>}
                </SettingRow>

                <SettingRow label="Sound effects" hint="Play interface sounds for events and responses.">
                  <Toggle checked={settings.soundEnabled} onChange={(v) => updateSetting("soundEnabled", v)} label="Sound effects" />
                </SettingRow>
              </section>
            )}

            {activeSection === "models" && (
              <section className="settings-section">
                <h3>Models</h3>
                <p className="settings-section-desc">Which provider ZEUS uses first, and every model it can route to.</p>

                <SettingRow label="Model provider" hint="Local runs on Ollama; cloud providers route by task.">
                  <select
                    id="provider-select"
                    value={provider}
                    onChange={(e) => { setProvider(e.target.value); localStorage.setItem("zeus-model-provider", e.target.value); window.dispatchEvent(new Event("zeus-provider-changed")); }}
                    className="setting-select"
                  >
                    <option value="local">Local (Ollama)</option>
                    <option value="openrouter">OpenRouter (Cloud, task-routed)</option>
                    <option value="groq">Groq (Cloud)</option>
                  </select>
                </SettingRow>

                {modelsError ? (
                  <div className="setting-row"><span className="setting-value">{modelsError}</span></div>
                ) : availableModels.length === 0 ? (
                  <div className="setting-row"><span className="setting-value">Loading models...</span></div>
                ) : (
                  <div className="available-models-list">
                    {availableModels.map((m) => {
                      const name = m.model || m.name;
                      const isLastUsed = name === lastUsedModel;
                      return (
                        <div key={`${m.provider || "ollama"}:${name}`} className={`available-model-row${isLastUsed ? " is-active" : ""}`}>
                          <span className="available-model-name">{name}</span>
                          <span className="model-tag">{m.provider || "ollama"}</span>
                          {m.profile && <span className="model-tag">{m.profile}</span>}
                          {m.cost_tier && <span className="model-tag">{m.cost_tier}</span>}
                          {m.context_window ? <span className="model-tag">{(m.context_window / 1000).toFixed(0)}k ctx</span> : null}
                          {m.is_default && <span className="model-tag">DEFAULT</span>}
                          {isLastUsed && <span className="model-tag">LAST USED</span>}
                        </div>
                      );
                    })}
                  </div>
                )}

                <SettingRow label="Last used">
                  <span className="setting-value">
                    {lastUsedModel ? `${lastUsedModel}${lastUsedProvider ? ` (${lastUsedProvider})` : ""}` : "—"}
                  </span>
                </SettingRow>
              </section>
            )}

            {activeSection === "images" && (
              <section className="settings-section">
                <h3>Images</h3>
                <p className="settings-section-desc">
                  Hybrid image generation: verified free APIs first, then websites you add below, then local ComfyUI.
                  ZEUS never buys credits or subscribes to anything.
                </p>

                <SettingRow label="Preferred provider" hint="Default provider in the Images panel. Auto falls back across providers.">
                  <select
                    value={imageProvider}
                    onChange={(e) => { setImageProvider(e.target.value); localStorage.setItem("zeus-image-provider", e.target.value); window.dispatchEvent(new Event("zeus-image-provider-changed")); }}
                    className="setting-select"
                  >
                    <option value="auto">Auto — free APIs first</option>
                    <option value="pollinations">Pollinations (free API)</option>
                    <option value="huggingface">Hugging Face (needs token)</option>
                    <option value="browser">Website automation</option>
                    <option value="comfyui">ComfyUI (local)</option>
                  </select>
                </SettingRow>

                <SettingRow label="Pollinations free API" hint="Anonymous, no key needed (1 image per 45s).">
                  <span className="setting-value">{imageStatus ? (imageStatus.pollinations_key_configured ? "API key configured" : "Available — no key") : "…"}</span>
                </SettingRow>

                <SettingRow label="Hugging Face" hint="Needs ZEUS_IMAGE_HUGGINGFACE_TOKEN + ZEUS_IMAGE_HUGGINGFACE_MODEL in backend config.">
                  <span className="setting-value">{imageStatus ? (imageStatus.huggingface_configured ? "Configured" : "Not configured") : "…"}</span>
                </SettingRow>

                <SettingRow label="ComfyUI (local)" hint="ZEUS uses a ComfyUI server you already run; it never downloads models.">
                  <span className="setting-value">{imageStatus ? imageStatus.comfyui_url : "…"}</span>
                </SettingRow>

                <SettingRow label="Add a website provider" hint="Only add sites whose terms permit this automation. Login/CAPTCHA/paywall steps stay yours.">
                  <span className="setting-value">{imageStatus?.providers?.find((p: any) => p.id === "browser")?.available ? "Website route available" : "No eligible site yet"}</span>
                </SettingRow>

                <div className="images-site-form">
                  <input
                    type="text"
                    className="settings-search"
                    placeholder="Service name — e.g. MyArtSite"
                    value={siteName}
                    onChange={(e) => setSiteName(e.target.value)}
                    aria-label="Website provider name"
                  />
                  <input
                    type="url"
                    className="settings-search"
                    placeholder="https://example.com/generate"
                    value={siteUrl}
                    onChange={(e) => setSiteUrl(e.target.value)}
                    aria-label="Website provider URL"
                  />
                  <label className="images-approve">
                    <input type="checkbox" checked={sitePermitted} onChange={(e) => setSitePermitted(e.target.checked)} />
                    <span>This site's terms permit ZEUS to automate image generation on its free tier</span>
                  </label>
                  <button type="button" className="images-add-site-btn" onClick={handleAddSite}>Add website provider</button>
                  {siteMsg && <p className="setting-hint">{siteMsg}</p>}
                </div>
              </section>
            )}

            {activeSection === "chat" && (
              <section className="settings-section">
                <h3>Chat</h3>
                <p className="settings-section-desc">How conversations are displayed.</p>

                <SettingRow label="Auto-scroll to new messages" hint="Keep the latest message in view as ZEUS replies.">
                  <Toggle checked={settings.autoScroll} onChange={(v) => updateSetting("autoScroll", v)} label="Auto-scroll to new messages" />
                </SettingRow>

                <SettingRow label="Show model & tool tags" hint="Display which model and tools handled each reply.">
                  <Toggle checked={settings.showModelTags} onChange={(v) => updateSetting("showModelTags", v)} label="Show model and tool tags" />
                </SettingRow>

                <SettingRow label="Show timestamps" hint="Display the time each message was sent.">
                  <Toggle checked={settings.showTimestamps} onChange={(v) => updateSetting("showTimestamps", v)} label="Show timestamps" />
                </SettingRow>
              </section>
            )}

            {activeSection === "permissions" && (
              <section className="settings-section">
                <h3>Permissions</h3>
                <p className="settings-section-desc">
                  Capabilities ZEUS may use on this system. Anything not granted prompts you in chat before it runs.
                </p>

                {permissions.length > 0 && (
                  <div className="settings-summary" aria-label="Permission summary">
                    <span className="summary-chip"><strong>{grantedCount}</strong> granted</span>
                    <span className="summary-chip"><strong>{pendingCount}</strong> awaiting decision</span>
                    {deniedCount > 0 && <span className="summary-chip"><strong>{deniedCount}</strong> denied — re-prompts on ask</span>}
                    <span className="summary-chip"><strong>{permissions.filter((p) => p.high_risk && p.granted).length}</strong> high-risk granted</span>
                  </div>
                )}

                <input
                  type="search"
                  className="settings-search"
                  placeholder="Search capabilities — e.g. filesystem"
                  value={permissionQuery}
                  onChange={(e) => setPermissionQuery(e.target.value)}
                  aria-label="Search permissions"
                />

                {loadingPermissions ? (
                  <div className="setting-row"><span className="setting-value">Loading permissions...</span></div>
                ) : permissions.length === 0 ? (
                  <div className="setting-row"><span className="setting-value">No permissions found</span></div>
                ) : visiblePermissions.length === 0 ? (
                  <div className="setting-row"><span className="setting-value">No capabilities match “{permissionQuery}”.</span></div>
                ) : (
                  <div className="permissions-list">
                    {visiblePermissions.map((p) => (
                      <div key={p.capability} className="permission-row">
                        <div className="permission-info">
                          <code>{p.capability}</code>
                          <span className="permission-desc">{p.description}</span>
                          {p.high_risk && <span className="permission-risk-badge">HIGH RISK</span>}
                        </div>
                        <div className="permission-toggle">
                          <Toggle
                            checked={p.granted}
                            onChange={(v) => handlePermissionChange(p.capability, v)}
                            label={`${p.granted ? "Revoke" : "Grant"} ${p.capability}`}
                            disabled={pendingCapability === p.capability}
                          />
                          <span className={p.granted ? "permission-granted" : p.state === "denied" ? "permission-denied" : "permission-pending"}>
                            {p.granted ? "Granted" : p.state === "denied" ? "Denied" : "Not decided"}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {activeSection === "about" && (
              <section className="settings-section">
                <h3>About</h3>
                <p className="settings-section-desc">ZEUS desktop assistant.</p>

                <SettingRow label="Version">
                  <span className="setting-value">1.0.0-alpha</span>
                </SettingRow>
                <SettingRow label="Model">
                  <span className="setting-value">
                    {lastUsedModel
                      ? `${lastUsedModel}${lastUsedProvider ? ` (${lastUsedProvider})` : ""}`
                      : (() => {
                          const dflt = availableModels.find((m) => m.is_default);
                          return dflt ? `${dflt.model || dflt.name} (${dflt.provider})` : "—";
                        })()}
                  </span>
                </SettingRow>
                <SettingRow label="Backend">
                  <span className="setting-value">FastAPI + SQLite</span>
                </SettingRow>
              </section>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
