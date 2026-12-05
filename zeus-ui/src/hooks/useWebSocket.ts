export function useWebSocket(onMessage: (data: any) => void) {
  let ws: WebSocket | null = null;

  function connect() {
    ws = new WebSocket("ws://localhost:8765/ws");
    ws.onmessage = (event) => onMessage(JSON.parse(event.data));
    ws.onopen = () => console.log("ZEUS WS connected");
    ws.onclose = () => console.log("ZEUS WS disconnected");
    ws.onerror = (err) => console.error("ZEUS WS error", err);
    return ws;
  }

  function send(payload: any) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }

  function disconnect() {
    if (ws) {
      ws.close();
      ws = null;
    }
  }

  return { connect, send, disconnect };
}
