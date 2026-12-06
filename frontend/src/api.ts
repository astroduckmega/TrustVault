const API_BASE = "/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") msg = data.detail;
    } catch {
      // ignore non-json
    }
    throw new ApiError(res.status, msg);
  }

  return res.json() as Promise<T>;
}

export async function fetchPageBlobUrl(viewId: string, pageNum: number): Promise<string> {
  const res = await fetch(`${API_BASE}/views/${viewId}/pages/${pageNum}`, {
    credentials: "include",
    cache: "no-store",
  });
  if (!res.ok) {
    throw new ApiError(res.status, res.status === 404 ? "Access revoked" : "Unable to load page");
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export function fileTypeLabel(contentType: string): { label: string; cls: string } {
  if (contentType === "application/pdf") return { label: "PDF", cls: "file-badge-pdf" };
  if (contentType === "image/png") return { label: "PNG", cls: "file-badge-png" };
  if (contentType === "image/jpeg") return { label: "JPG", cls: "file-badge-jpeg" };
  return { label: "TXT", cls: "file-badge-txt" };
}

export function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} min ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return date.toLocaleString();
}
