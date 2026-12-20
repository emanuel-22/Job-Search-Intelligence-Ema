/**
 * Same-origin proxy: the browser calls `/api/v1/...` on the Next.js server, which forwards the
 * request to the FastAPI backend. Benefits: no CORS, and the backend URL is read at runtime
 * (BACKEND_INTERNAL_URL) instead of being baked into the client bundle at build time.
 * Only the versioned API (`/api/v1/*`) is forwarded: nothing else of the backend is exposed.
 */
import type { NextRequest } from "next/server";

import { backendUrl } from "@/lib/backend-url";

const FORWARDED_REQUEST_HEADERS = ["accept", "content-type"];
// content-disposition: CSV downloads; content-security-policy / nosniff: the HTML report.
const FORWARDED_RESPONSE_HEADERS = [
  "content-type",
  "location",
  "content-disposition",
  "content-security-policy",
  "x-content-type-options",
];

async function forward(request: NextRequest, ctx: RouteContext<"/api/[...path]">) {
  const { path } = await ctx.params;
  const target = backendUrl(path, request.nextUrl.search);
  if (target === null) {
    return Response.json({ detail: "Not found" }, { status: 404 });
  }

  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? await request.text() : undefined,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return Response.json({ detail: "Backend no disponible" }, { status: 502 });
  }

  const responseHeaders = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  const body = upstream.status === 204 ? null : await upstream.arrayBuffer();
  return new Response(body, { status: upstream.status, headers: responseHeaders });
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
