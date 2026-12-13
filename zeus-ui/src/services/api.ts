export const API_BASE = "http://localhost:8765";

export async function apiRequest(path: string, options?: RequestInit) {
  const res = await fetch(`${API_BASE}/api/v1${path}`, options);
  return res.json();
}

export async function transcribeAudio(blob: Blob): Promise<{ text?: string; error?: string }> {
  const form = new FormData();
  form.append("file", blob, "audio.webm");
  const res = await fetch(`${API_BASE}/api/v1/stt/transcribe`, {
    method: "POST",
    body: form,
  });
  return res.json();
}
