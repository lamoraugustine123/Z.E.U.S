import { useGalaxyStore, GalaxyNote } from "../stores/galaxyStore";
import RichResponse from "./RichResponse";

interface GalaxyStreamProps {
  onNoteClick?: (note: GalaxyNote) => void;
  onClose?: () => void;
}

export default function GalaxyStream({ onNoteClick, onClose }: GalaxyStreamProps) {
  const notes = useGalaxyStore((s) => s.notes);

  return (
    <div className="galaxy-notes-sidebar galaxy-stream">
      <h4>
        Notes
        <span className="galaxy-stream-actions">
          <span className="galaxy-count">{notes.length}</span>
          {onClose && (
            <button className="galaxy-stream-close" onClick={onClose} aria-label="Close notes" title="Close">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          )}
        </span>
      </h4>
      <div className="notes-list">
        {[...notes].reverse().map((note) => (
          <div
            key={note.id}
            className={`note-item${note.role === 'assistant' ? ' assistant-note' : ' user-note'}`}
            onClick={() => onNoteClick?.(note)}
          >
            <div className="note-meta">
              <span className="note-who">{note.role === 'user' ? 'You' : 'ZEUS'}</span>
              <span className="note-time">
                {new Date(note.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
            </div>
            {note.role === 'assistant' ? (
              <div className="note-rich" onClick={(e) => e.stopPropagation()}>
                <RichResponse content={note.fullContent || note.content} role={note.role} />
              </div>
            ) : (
              <span className="note-preview">{note.content}</span>
            )}
          </div>
        ))}
        {notes.length === 0 && (
          <div className="no-notes">No notes yet — start a conversation</div>
        )}
      </div>
    </div>
  );
}
