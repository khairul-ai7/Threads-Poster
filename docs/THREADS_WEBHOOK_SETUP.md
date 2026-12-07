# Threads Webhook (Supabase Edge Function)

This receiver is the first stage of the real-time Threads integration. It verifies Meta's webhook handshake, validates `X-Hub-Signature-256`, and stores incoming events in Supabase. **It does not publish replies yet.** Live replying stays disabled until event payloads, permissions, deduplication, and the shared Gemini budget are verified.

## 1. Apply database schema

Run `dashboard/threads_webhook.sql` in the Supabase SQL Editor.

## 2. Deploy the Edge Function

Deploy `supabase/functions/threads-webhook/index.ts` as a Supabase Edge Function named `threads-webhook`. Keep JWT verification disabled for this function because Meta cannot send a Supabase user JWT; the function performs its own Meta verification.

Set these Edge Function secrets:
- `THREADS_WEBHOOK_VERIFY_TOKEN`: create a long random string; this is not an API key.
- `META_APP_SECRET`: App Secret from the Meta Developer app (never commit it).
- `SUPABASE_URL`: the project's URL.
- `SUPABASE_SERVICE_ROLE_KEY`: the service-role secret (never expose it in browser code).

The callback URL will be:
`https://<PROJECT_REF>.supabase.co/functions/v1/threads-webhook`

## 3. Configure Meta

In the Threads use-case Webhooks settings, enter the callback URL above and the exact same `THREADS_WEBHOOK_VERIFY_TOKEN`. Complete Verify and Save only after the function is deployed and its secrets are set.

Subscribe only to Threads fields that Meta currently exposes for this app and that the app's granted permissions allow. Do not select generic User fields such as birthday/email; those are unrelated to Threads.

## 4. Verify delivery

After Meta verifies the callback and a supported event is subscribed, send a test event / create a test reply. Check the `threads_webhook_events` table in Supabase. Do not share screenshots containing secrets.

## Security notes

- Raw request body is used for HMAC-SHA256 validation.
- Invalid signatures are rejected.
- Events are stored with a unique event key to reduce duplicate delivery.
- Service-role access is server-side only; no public RLS policy is granted.
- This stage stores events only. It does not call Gemini or publish a Threads reply.
