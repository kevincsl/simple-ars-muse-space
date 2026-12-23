// The space's server side (server/src/actions.ts): both actions pass their payload to the gateway and its answer back.
import { defineAction, z, type ActionsModule } from "@hatch/space-sdk";

const GATEWAY = "http://127.0.0.1:8100";

async function post(path: string, payload: unknown): Promise<Record<string, unknown>> {
  const res = await fetch(`${GATEWAY}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(120_000),
  });
  return (await res.json()) as Record<string, unknown>;
}

const hostedResponse = z.object({ status: z.number(), data: z.unknown() });
const savefileResponse = z.object({ ok: z.boolean(), error: z.string().nullable() });

export const Actions = {
  hosted: defineAction({
    description: "Passes one simple-ars console API call to the local gateway. Status 0: it could not be reached.",
    request: z.object({
      method: z.enum(["GET", "POST"]),
      path: z.string().min(1).max(4000),
      body: z.unknown().optional(),
    }),
    response: hostedResponse,
    async handler(ctx, args): Promise<z.infer<typeof hostedResponse>> {
      try {
        const r = await post("/hosted", args);
        ctx.invalidateQueries();
        return { status: typeof r.status === "number" ? r.status : 0, data: r.data ?? {} };
      } catch {
        return { status: 0, data: {} };
      }
    },
  }),

  savefile: defineAction({
    description: "Hands a file from the console (base64) to the agent, which sends it to the main chat.",
    request: z.object({
      filename: z.string().min(1).max(255),
      mime: z.string().min(1).max(200),
      data: z.string().min(1).max(40_000_000),
    }),
    response: savefileResponse,
    async handler(ctx, args): Promise<z.infer<typeof savefileResponse>> {
      try {
        const r = await post("/save-file", args);
        ctx.invalidateQueries();
        return { ok: r.ok === true, error: typeof r.error === "string" ? r.error : null };
      } catch {
        return { ok: false, error: "gateway_unreachable" };
      }
    },
  }),
} satisfies ActionsModule;
