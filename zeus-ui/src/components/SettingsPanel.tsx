import { useState, useEffect } from "react";
import { useZeusApi } from "../hooks/useZeusApi";

export default function SettingsPanel({
  onClose,
}: {
  onClose: () => void;
}) {
  const api = useZeusApi();
  const [mood, setMoodState] = useState<string>("normal");
  const [moods, setMoods] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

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
    loadMood();
  }, []);

  async function handleMoodChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const newMood = e.target.value;
    setSaving(true);
    try {
      const res: any = await api.setMood(newMood);
      setMoodState(res.mood || newMood);
    } catch (err) {
      console.error("Failed to set mood", err);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="settings-panel">
      <h2>Settings</h2>
      <button onClick={onClose}>Close</button>
      <div style={{ marginTop: 20, padding: 12, background: "#1a1a1a", borderRadius: 8 }}>
        <h3 style={{ margin: "0 0 10px 0" }}>Assistant Mood</h3>
        <p style={{ margin: "0 0 10px 0", fontSize: "0.9rem", opacity: 0.8 }}>
          Current mood: <strong>{mood}</strong>
        </p>
        <label style={{ display: "block", marginBottom: 6, fontSize: "0.9rem" }}>
          Switch mood:
        </label>
        <select
          value={mood}
          onChange={handleMoodChange}
          disabled={saving}
          style={{
            padding: "6px 10px",
            borderRadius: 4,
            border: "1px solid #444",
            background: "#2a2a2a",
            color: "#fff",
            cursor: saving ? "not-allowed" : "pointer",
          }}
        >
          {moods.map((m) => (
            <option key={m} value={m}>
              {m.charAt(0).toUpperCase() + m.slice(1)}
            </option>
          ))}
        </select>
        {saving && <span style={{ marginLeft: 8, fontSize: "0.85rem", color: "#4ade80" }}>Saving...</span>}
        <p style={{ marginTop: 10, fontSize: "0.8rem", opacity: 0.7 }}>
          Challenger mode: sharper, faster, more productive thinking and answers.
        </p>
      </div>
    </div>
  );
}
