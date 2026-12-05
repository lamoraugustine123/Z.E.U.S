export default function SettingsPanel({
  onClose,
}: {
  onClose: () => void;
}) {
  return (
    <div className="settings-panel">
      <h2>Settings</h2>
      <button onClick={onClose}>Close</button>
    </div>
  );
}
