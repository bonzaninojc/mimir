import { NextRequest, NextResponse } from "next/server";

// Closed route allowlist: never proxy arbitrary hosts or credentials from the browser.
function allowed(path: string, method: string): boolean {
  if (
    method === "GET" &&
    [
      "health/live",
      "health/ready",
      "api/v1/projects",
      "api/v1/audit",
      "api/v1/integrations",
      "api/v1/ollama/models",
      "api/v1/azure/test",
      "api/v1/telegram/chats",
      "api/v1/cards",
      "api/v1/agents",
      "api/v1/pipeline",
      "api/v1/executions",
    ].includes(path)
  )
    return true;
  if (
    method === "POST" &&
    [
      "api/v1/projects",
      "api/v1/cards/sync",
      "api/v1/telegram/test",
      "api/v1/agents",
    ].includes(path)
  )
    return true;
  if (method === "PUT" && path === "api/v1/integrations") return true;
  if (
    ["PUT", "DELETE"].includes(method) &&
    /^api\/v1\/agents\/[0-9a-f-]{36}$/.test(path)
  )
    return true;
  if (
    ["GET", "POST"].includes(method) &&
    /^api\/v1\/projects\/[0-9a-f-]{36}\/repositories$/.test(path)
  )
    return true;
  if (
    (method === "PUT" &&
      /^api\/v1\/repositories\/[0-9a-f-]{36}\/source$/.test(path)) ||
    (method === "POST" &&
      /^api\/v1\/repositories\/[0-9a-f-]{36}\/index$/.test(path)) ||
    (method === "GET" &&
      /^api\/v1\/repositories\/[0-9a-f-]{36}\/memory$/.test(path)) ||
    (method === "POST" &&
      /^api\/v1\/plans\/[0-9a-f-]{36}\/executions$/.test(path)) ||
    (method === "GET" &&
      /^api\/v1\/executions\/[0-9a-f-]{36}(\/(events|gates|live))?$/.test(
        path,
      )) ||
    (method === "POST" &&
      /^api\/v1\/executions\/[0-9a-f-]{36}\/(validate|approve|reject|review\/retry|pause|resume|cancel)$/.test(
        path,
      ))
  )
    return true;
  if (
    method === "GET" &&
    /^api\/v1\/cards\/[0-9a-f-]{36}(\/(comments|related|plans))?$/.test(path)
  )
    return true;
  if (method === "POST" && /^api\/v1\/cards\/[0-9a-f-]{36}\/plans$/.test(path))
    return true;
  if (
    ["GET", "POST"].includes(method) &&
    /^api\/v1\/cards\/[0-9a-f-]{36}\/refinements$/.test(path)
  )
    return true;
  if (method === "PUT" && /^api\/v1\/refinements\/[0-9a-f-]{36}$/.test(path))
    return true;
  if (
    method === "POST" &&
    /^api\/v1\/refinements\/[0-9a-f-]{36}\/(approve|reject)$/.test(path)
  )
    return true;
  if (
    method === "POST" &&
    /^api\/v1\/plans\/[0-9a-f-]{36}\/approve$/.test(path)
  )
    return true;
  return false;
}

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const path = (await context.params).path.join("/");
  if (!allowed(path, request.method))
    return NextResponse.json({ detail: "Rota indisponível" }, { status: 404 });
  // Reject cross-origin mutation, including requests without a verifiable browser origin.
  if (["POST", "PUT", "DELETE"].includes(request.method)) {
    const origin = request.headers.get("origin");
    const trustedOrigins = (
      process.env.MIMIR_WEB_ORIGINS ??
      "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",");
    if (!origin || !trustedOrigins.includes(origin))
      return NextResponse.json({ detail: "Origem inválida" }, { status: 403 });
    if (!request.headers.get("content-type")?.startsWith("application/json"))
      return NextResponse.json({ detail: "Use JSON" }, { status: 415 });
  }
  try {
    const body = ["POST", "PUT"].includes(request.method)
      ? await request.text()
      : undefined;
    if (body && Buffer.byteLength(body) > 32768)
      return NextResponse.json(
        { detail: "Payload muito grande" },
        { status: 413 },
      );
    const response = await fetch(
      `${process.env.MIMIR_API_URL ?? "http://127.0.0.1:8000"}/${path}`,
      {
        method: request.method,
        body,
        cache: "no-store",
        signal: AbortSignal.timeout(
          (path.endsWith("/plans") || path.endsWith("/refinements")) &&
            request.method === "POST"
            ? 310000
            : 30000,
        ),
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${process.env.MIMIR_API_TOKEN ?? ""}`,
        },
      },
    );
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "API indisponível. Verifique a infraestrutura local." },
      { status: 503 },
    );
  }
}
export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
