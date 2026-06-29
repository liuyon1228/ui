import { parseWdaXml } from "./lib/xml-parser";

const PORT = parseInt(process.env.UI_SERVER_PORT ?? "3100", 10);
const DEFAULT_WDA_PORT = process.env.WDA_PORT ?? "8100";

async function fetchWdaSource(wdaPort: string): Promise<string> {
  const url = `http://localhost:${wdaPort}/source`;
  const resp = await fetch(url, { signal: AbortSignal.timeout(10_000) });
  if (!resp.ok) {
    throw new Error(`WDA returned ${resp.status}: ${resp.statusText}`);
  }
  const body = (await resp.json()) as { value?: string };
  return body.value ?? "";
}

const server = Bun.serve({
  port: PORT,

  async fetch(req) {
    const url = new URL(req.url);

    if (url.pathname === "/health") {
      return Response.json({ status: "ok", port: PORT });
    }

    if (url.pathname === "/check") {
      const wdaPort = url.searchParams.get("wdaPort") ?? DEFAULT_WDA_PORT;
      try {
        const xml = await fetchWdaSource(wdaPort);
        const result = parseWdaXml(xml);
        return Response.json(result);
      } catch (e: unknown) {
        const msg = e instanceof Error ? e.message : String(e);
        return Response.json(
          { error: msg, page: "unknown", popups: "" },
          { status: 502 }
        );
      }
    }

    if (url.pathname === "/elements") {
      const wdaPort = url.searchParams.get("wdaPort") ?? DEFAULT_WDA_PORT;
      try {
        const xml = await fetchWdaSource(wdaPort);
        const result = parseWdaXml(xml);
        return Response.json({ elements: result.elements, total: result.elements.length });
      } catch (e: unknown) {
        const msg = e instanceof Error ? e.message : String(e);
        return Response.json({ error: msg, elements: [] }, { status: 502 });
      }
    }

    return Response.json({ error: "Not Found" }, { status: 404 });
  },
});

console.log(`✅ UI Server listening on http://localhost:${server.port}`);
