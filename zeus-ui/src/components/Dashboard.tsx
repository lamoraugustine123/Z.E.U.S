import { useState, useCallback } from "react";
import NeuralCore from "./NeuralCore";
import Reactor from "./Reactor";
import Galaxy from "./Galaxy";

type ReactorState = "idle" | "thinking" | "speaking";

export default function Dashboard() {
  const [reactorState, setReactorState] = useState<ReactorState>("idle");
  const [audioLevel, setAudioLevel] = useState(0);
  const [highlightedNote, setHighlightedNote] = useState<string | undefined>(undefined);

  const cycleState = useCallback(() => {
    const states: ReactorState[] = ["idle", "thinking", "speaking"];
    const currentIndex = states.indexOf(reactorState);
    setReactorState(states[(currentIndex + 1) % states.length]);
  }, [reactorState]);

  const simulateVoice = useCallback(() => {
    setReactorState("speaking");
    const interval = setInterval(() => {
      setAudioLevel(Math.random() * 0.8 + 0.2);
    }, 50);
    setTimeout(() => {
      clearInterval(interval);
      setAudioLevel(0);
      setReactorState("idle");
    }, 3000);
  }, []);

  const handleNoteClick = useCallback((note: { id: string; content: string }) => {
    console.log("Note clicked:", note);
    setHighlightedNote(note.id);
  }, []);

  return (
    <div className="dashboard">
      <div className="dashboard-header">
        <h1>ZEUS DASHBOARD</h1>
        <div className="dashboard-controls">
          <button onClick={cycleState} className="control-btn">
            Cycle State
          </button>
          <button onClick={simulateVoice} className="control-btn primary">
            Simulate Voice
          </button>
        </div>
      </div>

      <div className="dashboard-grid">
        <div className="dashboard-panel neural-core-panel">
          <NeuralCore />
        </div>

        <div className="dashboard-panel reactor-panel">
          <Reactor state={reactorState} audioLevel={audioLevel} />
          <div className="reactor-status">
            <span className="status-label">REACTOR STATE</span>
            <span className="status-value" style={{ color: getStateColor(reactorState) }}>
              {reactorState.toUpperCase()}
            </span>
          </div>
        </div>

        <div className="dashboard-panel galaxy-panel">
          <Galaxy highlightedNoteId={highlightedNote} onNoteClick={handleNoteClick} />
        </div>
      </div>
    </div>
  );
}

function getStateColor(state: ReactorState): string {
  switch (state) {
    case "idle":
      return "#00ffff";
    case "thinking":
      return "#ffd700";
    case "speaking":
      return "#ff4444";
  }
}