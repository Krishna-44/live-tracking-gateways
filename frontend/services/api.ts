export const API_URL = "http://localhost:8000";

export async function getJSON(path: string) {
  const res = await fetch(`${API_URL}${path}`);
  return res.json();
}

export async function postJSON(path: string, body?: any) {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

