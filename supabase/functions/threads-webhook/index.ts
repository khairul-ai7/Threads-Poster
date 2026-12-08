// Supabase Edge Function: Threads webhook receiver.
// Required secrets: THREADS_WEBHOOK_VERIFY_TOKEN, META_APP_SECRET,
// SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
// This first stage verifies and stores events only; it does not publish replies.

const encoder = new TextEncoder();

function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function hmacSha256(secret: string, body: string): Promise<string> {
  const key = await crypto.subtle.importKey(
    "raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"],
  );
  return hex(new Uint8Array(await crypto.subtle.sign("HMAC", key, encoder.encode(body))));
}

async function sha256(value: string): Promise<string> {
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value))));
}

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

Deno.serve(async (req: Request) => {
  const verifyToken = Deno.env.get("THREADS_WEBHOOK_VERIFY_TOKEN") ?? "";
  const appSecret = Deno.env.get("META_APP_SECRET") ?? "";
  const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";

  if (!verifyToken || !appSecret || !supabaseUrl || !serviceKey) {
    return json({ error: "Webhook server configuration incomplete" }, 500);
  }

  const url = new URL(req.url);

  if (req.method === "GET") {
    const mode = url.searchParams.get("hub.mode") ?? "";
    const token = url.searchParams.get("hub.verify_token") ?? "";
    const challenge = url.searchParams.get("hub.challenge") ?? "";
    if (mode !== "subscribe" || !safeEqual(token, verifyToken) || !challenge) {
      return new Response("Forbidden", { status: 403 });
    }
    return new Response(challenge, { status: 200, headers: { "content-type": "text/plain" } });
  }

  if (req.method !== "POST") return new Response("Method not allowed", { status: 405 });

  const rawBody = await req.text();
  const signature = req.headers.get("x-hub-signature-256") ?? "";
  const expected = "sha256=" + await hmacSha256(appSecret, rawBody);
  if (!signature.startsWith("sha256=") || !safeEqual(signature, expected)) {
    return new Response("Invalid signature", { status: 401 });
  }

  let payload: Record<string, unknown>;
  try {
    payload = JSON.parse(rawBody);
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("Invalid object");
  } catch {
    return new Response("Invalid JSON", { status: 400 });
  }

  const values = (payload.values && typeof payload.values === "object")
    ? payload.values as Record<string, unknown> : {};
  const value = (values.value && typeof values.value === "object")
    ? values.value as Record<string, unknown> : {};
  const topic = String(values.field ?? payload.topic ?? "unknown").slice(0, 100);
  const targetId = String(payload.target_id ?? value.id ?? "").slice(0, 200) || null;
  const eventTime = String(payload.time ?? value.timestamp ?? "");
  const identity = [topic, targetId ?? "", String(value.id ?? ""), eventTime].join("|");
  const eventKey = await sha256(identity === "||||" ? rawBody : identity);

  const endpoint = supabaseUrl.replace(/\/$/, "") +
    "/rest/v1/threads_webhook_events?on_conflict=event_key";
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      "apikey": serviceKey,
      "authorization": "Bearer " + serviceKey,
      "content-type": "application/json",
      "prefer": "resolution=ignore-duplicates,return=minimal",
    },
    body: JSON.stringify({
      event_key: eventKey,
      topic,
      target_id: targetId,
      payload,
    }),
  });

  // Meta may retry the same webhook event. A duplicate event is already
  // safely stored and must be acknowledged rather than returned as 503.
  if (response.status === 409) {
    console.log("Duplicate webhook event acknowledged", eventKey);
    return new Response("EVENT_ALREADY_RECEIVED", {
      status: 200,
      headers: { "content-type": "text/plain" },
    });
  }

  if (!response.ok) {
    const detail = (await response.text()).slice(0, 500);
    console.error("Supabase insert failed", response.status, detail);
    return json({ error: "Could not store webhook event" }, 503);
  }

  return new Response("EVENT_RECEIVED", { status: 200, headers: { "content-type": "text/plain" } });
});
