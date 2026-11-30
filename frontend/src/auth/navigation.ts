export function safeInternalRedirect(value: unknown): string {
  if (!value || typeof value !== "object") return "/";
  const target = value as { pathname?: unknown; search?: unknown; hash?: unknown };
  if (typeof target.pathname !== "string") return "/";
  const candidate = `${target.pathname}${typeof target.search === "string" ? target.search : ""}${typeof target.hash === "string" ? target.hash : ""}`;
  if (!candidate.startsWith("/") || candidate.startsWith("//")) return "/";

  try {
    const parsed = new URL(candidate, window.location.origin);
    return parsed.origin === window.location.origin
      ? `${parsed.pathname}${parsed.search}${parsed.hash}`
      : "/";
  } catch {
    return "/";
  }
}
