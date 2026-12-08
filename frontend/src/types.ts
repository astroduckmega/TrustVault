export interface User {
  id: string;
  email: string;
}

export interface ShareGrant {
  user_id: string;
  email: string;
  level: "view" | "download";
}

export interface MyDocument {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  page_count: number;
  created_at: string;
  deleted_at: string | null;
  purge_after: string | null;
  last_activity: string;
  shares: ShareGrant[];
}

export interface DashboardStats {
  documents: number;
  active_shares: number;
  revoked_access: number;
}

export interface SharedDocument {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  page_count: number;
  created_at: string;
  level: "view" | "download";
  owner_email: string;
}

export interface AuditEntry {
  seq: number;
  at: string;
  actor_id: string | null;
  actor_email: string | null;
  action: string;
  document_id: string | null;
  document_name: string | null;
  target_user_id: string | null;
  target_email: string | null;
  detail: Record<string, unknown>;
}

export interface ViewSession {
  view_id: string;
  document_id: string;
  filename: string;
  page_count: number;
  level: "owner" | "view" | "download";
  expires_at: string;
}
