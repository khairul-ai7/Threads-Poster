# Optional AI image posting

Image posting is deliberately fail-safe: if no usable image is available, the autopilot publishes the original text-only post.

## GitHub configuration

The Control Center passes these values to `post.py`:

- `IMAGE_POSTING_ENABLED=true` (already enabled on the feature branch)
- `GEMINI_IMAGE_MODEL` repository variable (default: `gemini-3.1-flash-image`)
- `PEXELS_API_KEY` repository secret (optional; enables licensed stock-image discovery for community posts)
- `SUPABASE_URL` repository variable and `SUPABASE_SERVICE_ROLE_KEY` secret
- `IMAGE_STORAGE_BUCKET` repository variable (default: `threads-media`)

Create a Supabase Storage bucket named `threads-media` (or your configured bucket) and make it public so Meta can fetch generated image URLs. Keep the service-role key only in GitHub Secrets; never expose it to client-side code.

Gemini image generation requires a model/API key with image-generation access. If that provider or Storage is unavailable, the post safely falls back to text.

## Image selection rules

- Community posts: use Pexels search when `PEXELS_API_KEY` is configured; otherwise try Gemini image generation and upload to Supabase Storage.
- Affiliate posts: use only an explicit product-specific HTTPS image URL from an optional `Image URL` column in `products.csv`. Generic stock/AI images are never passed off as a photo of the promoted item. Existing catalogue rows without an image URL remain text-only.
- No web scraping or browser automation is used.
- Pexels results include photographer/source metadata in the selection result; add attribution in post copy when required by the applicable provider terms.
- AI-generated images are marked as illustrative in alt text and must not be represented as documentary evidence or an exact product photo.

## Threads publishing

The integration creates an IMAGE media container using a publicly reachable HTTPS `image_url`, waits briefly for processing, then publishes the container. The official Threads API requires Meta to be able to fetch the image URL.

## Rollout

This change is on `feature/ai-image-posting`, not `main`. Run the feature CI, configure Storage/provider credentials, then review and merge the pull request before scheduled autopilot can use it.
