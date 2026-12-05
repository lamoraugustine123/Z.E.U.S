export async function apiRequest(path: string, options?: RequestInit) {
  const base = "http://localhost:8765";
  const res = await fetch(`${base}/api/v1${path}`, options);
  return res.json();
}
