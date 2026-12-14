const endpoint = "http://127.0.0.1:3031";
export const designTargets = [
  "Heavy Modular Frame",
  "Modular Frame",
  "Reinforced Iron Plate",
  "Rotor",
  "Stator",
  "Motor",
  "Encased Industrial Beam",
];
export async function requestDesign(source, { target, rate } = {}) {
  const res = await fetch(endpoint + "/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source, target, rate }),
    signal: AbortSignal.timeout(15000),
  });
  const { message } = await res.json();
  if (!res.ok) throw new Error(message);
  return message;
}

export async function designStatus(id) {
  if (!/^[a-f0-9-]{36}$/i.test(id)) return "Enter the design job ID.";
  const res = await fetch(endpoint + "/jobs/" + id + "/status", {
    signal: AbortSignal.timeout(5000),
  });
  return (await res.json()).message;
}
