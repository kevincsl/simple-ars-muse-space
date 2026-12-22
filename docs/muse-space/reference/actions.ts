// Hosted-mode transport for the simple-ars console page (issue #6).
//
// The page is the console's own static bundle; it talks to the console
// only through window.SIMPLE_ARS_CONSOLE_HOST (client/host.js), which
// calls these two actions. Both forward to the local Simple-ARS shim
// on 127.0.0.1:8100: /hosted allowlists /api/ paths and adds the
// X-Console header to the console on 8300; /save-file writes an export
// and notifies main-chat delivery. No console logic is reimplemented
// here, and payloads pass through verbatim (pictures, exports and
// report/zip files travel as base64 inside JSON, up to 20 MB).

import { defineAction, z, type ActionsModule } from "@hatch/space-sdk";

const SHIM = "http://127.0.0.1:8100";
// 20 MB of file bytes is ~28 MB of base64; allow headroom, never truncate.
const MAX_BASE64_CHARS = 40_000_000;

type Json = Record<string, unknown>;

async function shimPost(path: string, payload: unknown): Promise<{ status: number; body: Json }> {
  const res = await fetch(`${SHIM}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload ?? {}),
    signal: AbortSignal.timeout(120_000),
  });
  const text = await res.text();
  let body: Json = {};
  try {
    const parsed: unknown = JSON.parse(text);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      body = parsed as Json;
    }
  } catch {
    body = text ? { error: "non_json", detail: text.slice(0, 500) } : {};
  }
  return { status: res.status, body };
}

const hostedResponse = z.object({
  status: z.number(),
  data: z.unknown(),
});

const savefileResponse = z.object({
  ok: z.boolean(),
  filename: z.string().nullable(),
  error: z.string().nullable(),
});

export const Actions = {
  hosted: defineAction({
    description:
      "Forwards one simple-ars console API call (GET or POST /api/...) through the local shim and returns the console's {status, data} verbatim; status 0 means the local service could not be reached.",
    request: z.object({
      method: z.enum(["GET", "POST"]),
      path: z.string().min(1).max(4000),
      body: z.unknown().optional(),
    }),
    response: hostedResponse,
    async handler(ctx, args): Promise<z.infer<typeof hostedResponse>> {
      try {
        const r = await shimPost("/hosted", {
          method: args.method,
          path: args.path,
          body: args.body ?? null,
        });
        ctx.invalidateQueries();
        // The shim answers {status, data}; pass both through untouched.
        const status = typeof r.body.status === "number" ? r.body.status : r.status;
        return { status, data: "data" in r.body ? r.body.data : r.body };
      } catch {
        // Shim unreachable: status 0 is the hosted-mode offline signal
        // the console page already knows how to show.
        return { status: 0, data: {} };
      }
    },
  }),

  savefile: defineAction({
    description:
      "Delivers a console export file (base64) to the main chat via the local shim, which writes it and notifies delivery.",
    request: z.object({
      filename: z.string().min(1).max(255),
      mime: z.string().min(1).max(200),
      data: z.string().min(1).max(MAX_BASE64_CHARS),
    }),
    response: savefileResponse,
    async handler(ctx, args): Promise<z.infer<typeof savefileResponse>> {
      try {
        const r = await shimPost("/save-file", args);
        ctx.invalidateQueries();
        const ok = r.status >= 200 && r.status < 300 && r.body.ok !== false;
        return {
          ok,
          filename: typeof r.body.filename === "string" ? r.body.filename : null,
          error: ok
            ? null
            : typeof r.body.error === "string"
              ? r.body.error
              : `http_${r.status}`,
        };
      } catch {
        return { ok: false, filename: null, error: "shim_unreachable" };
      }
    },
  }),
} satisfies ActionsModule;
