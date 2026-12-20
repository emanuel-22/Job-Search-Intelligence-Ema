/**
 * Maps a proxied path (`/api/v1/...` -> ["v1", ...]) to the backend URL, or null when the path
 * is not part of the versioned API. Kept apart from the route file so it can be unit-tested.
 */
export function backendUrl(path: string[], search: string): URL | null {
  if (path[0] !== "v1" || path.some((part) => part === ".." || part === "")) {
    return null;
  }
  const base = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
  const url = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, base);
  url.search = search;
  return url;
}
