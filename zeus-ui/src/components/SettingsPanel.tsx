import { useState, useEffect } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

const SETTINGS_KEY = "zeus-settings";

interface Settings {
  mood: string;
  fontScale: number;
  bgOpacity: number;
  particleDensity: string;
  animationsEnabled: boolean;
  compactMode: boolean;
  soundEnabled: boolean;
  autoScroll: boolean;
  showModelTags: boolean;
  showTimestamps: boolean;
}

const defaultSettings: Settings = {
  mood: "normal",
  fontScale: 1,
  bgOpacity: 0.85,
  particleDensity: "normal",
  animationsEnabled: true,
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

export default function SettingsPanel({
  onClose,
}: {
  onClose: () => void;
}) {
  const api = useZeusApi();
  const [mood, setMoodState] = useState<string>("normal");
  const [moods, setMoods] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<Settings>(defaultSettings);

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
    
    // Apply settings on load
    document.documentElement.style.setProperty('--font-scale', loaded.fontScale.toString());
    document.documentElement.style.setProperty('--bg-overlay-opacity', loaded.bgOpacity.toString());
    
    loadMood();
  }, []);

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
    
    // Apply immediately
    switch (key) {
      case "fontScale":
        document.documentElement.style.setProperty('--font-scale', (value as number).toString());
        break;
      case "bgOpacity":
        document.documentElement.style.setProperty('--bg-overlay-opacity', (value as number).toString());
        break;
    }
  }

  function handleFontScaleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const val = parseFloat(e.target.value);
    updateSetting("fontScale", val);
  }

  function handleBgOpacityChange(e: React.ChangeEvent<HTMLInputElement>) {
    const val = parseFloat(e.target.value);
    updateSetting("bgOpacity", val);
  }

  function handleParticleDensityChange(e: React.ChangeEvent<HTMLSelectElement>) {
    updateSetting("particleDensity", e.target.value);
  }

  function handleToggleChange(key: "animationsEnabled" | "compactMode" | "soundEnabled" | "autoScroll" | "showModelTags" | "showTimestamps", value: boolean) {
    updateSetting(key, value);
  }

  return (
    <div className="settings-panel">
      <h2>
        Settings
        <button className="settings-close" onClick={onClose} aria-label="Close">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </h2>

      {/* Appearance Section */}
      <div className="settings-section">
        <h3>Appearance</h3>
        
        <div className="setting-row">
          <label className="setting-label">Font Size</label>
          <div className="setting-control">
            <input
              type="range"
              min="0.75"
              max="1.5"
              step="0.05"
              value={settings.fontScale}
              onChange={handleFontScaleChange}
              className="setting-slider"
              aria-label="Font size scale"
            />
            <span className="setting-value">{Math.round(settings.fontScale * 100)}%</span>
          </div>
        </div>

        <div className="setting-row">
          <label className="setting-label">Background Opacity</label>
          <div className="setting-control">
            <input
              type="range"
              min="0.3"
              max="1"
              step="0.05"
              value={settings.bgOpacity}
              onChange={handleBgOpacityChange}
              className="setting-slider"
              aria-label="Background overlay opacity"
            />
            <span className="setting-value">{Math.round(settings.bgOpacity * 100)}%</span>
          </div>
        </div>

        <div className="setting-row">
          <label className="setting-label" htmlFor="particle-density">Particle Density</label>
          <div className="setting-control">
            <select
              id="particle-density"
              value={settings.particleDensity}
              onChange={handleParticleDensityChange}
              className="setting-select"
            >
              <option value="low">Low (Performance)</option>
              <option value="normal">Normal</option>
              <option value="high">High (Visual)</option>
            </select>
          </div>
        </div>

        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.animationsEnabled}
              onChange={(e) => handleToggleChange("animationsEnabled", e.target.checked)}
              className="setting-checkbox"
            />
            Animations & Effects
          </label>
        </div>

        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.compactMode}
              onChange={(e) => handleToggleChange("compactMode", e.target.checked)}
              className="setting-checkbox"
            />
            Compact Mode (Smaller Panels)
          </label>
        </div>
      </div>

      {/* Assistant Section */}
      <div className="settings-section">
        <h3>Assistant</h3>
        
        <div className="setting-row">
          <label className="setting-label" htmlFor="mood-select">Assistant Mood</label>
          <div className="setting-control">
            <select
              id="mood-select"
              value={mood}
              onChange={handleMoodChange}
              disabled={saving}
              className="setting-select"
            >
              {moods.map((m) => (
                <option key={m} value={m}>
                  {m.charAt(0).toUpperCase() + m.slice(1)}
                </option>
              ))}
            </select>
            {saving && <span className="saving-indicator">Saving...</span>}
          </div>
        </div>

        <p className="setting-hint">
          Challenger mode: sharper, faster, more productive thinking and answers.
        </p>

        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.soundEnabled}
              onChange={(e) => handleToggleChange("soundEnabled", e.target.checked)}
              className="setting-checkbox"
            />
            Sound Effects
          </label>
        </div>
      </div>

      {/* Chat Section */}
      <div className="settings-section">
        <h3>Chat</h3>
        
        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.autoScroll}
              onChange={(e) => handleToggleChange("autoScroll", e.target.checked)}
              className="setting-checkbox"
            />
            Auto-scroll to New Messages
          </label>
        </div>

        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.showModelTags}
              onChange={(e) => handleToggleChange("showModelTags", e.target.checked)}
              className="setting-checkbox"
            />
            Show Model & Tool Tags
          </label>
        </div>

        <div className="setting-row">
          <label className="setting-label">
            <input
              type="checkbox"
              checked={settings.showTimestamps}
              onChange={(e) => handleToggleChange("showTimestamps", e.target.checked)}
              className="setting-checkbox"
            />
            Show Timestamps
          </label>
        </div>
      </div>

      {/* About Section */}
      <div className="settings-section">
        <h3>About</h3>
        <div className="setting-row">
          <span className="setting-label">Version</span>
          <span className="setting-value">1.0.0-alpha</span>
        </div>
        <div className="setting-row">
          <span className="setting-label">Model</span>
          <span className="setting-value">qwen3:1.7b (Ollama)</span>
        </div>
        <div className="setting-row">
          <span className="setting-label">Backend</span>
          <span className="setting-value">FastAPI + SQLite</span>
        </div>
      </div>

      <button className="settings-close-btn" onClick={onClose}>Close</button>
    </div>
  );
}