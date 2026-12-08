import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  FileText,
  FolderOpen,
  LayoutDashboard,
  Lock,
  LogOut,
  Shield,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { ApiError, apiFetch, fileTypeLabel, formatRelativeTime } from "./api";
import { AuthPage } from "./components/AuthPage";
import { RevokeDialog, ShareDialog, UploadDialog } from "./components/Modals";
import { SecureViewer } from "./components/SecureViewer";
import type {
  AuditEntry,
  DashboardStats,
  MyDocument,
  SharedDocument,
  User,
  ViewSession,
} from "./types";

type Tab = "dashboard" | "mine" | "shared" | "audit";

function initials(email: string): string {
  const local = email.split("@")[0] || email;
  return local.slice(0, 2).toUpperCase();
}

function actionPillClass(action: string): string {
  if (action === "upload") return "pill pill-teal";
  if (action === "share" || action === "download") return "pill pill-blue";
  if (action === "revoke" || action === "access_denied" || action === "delete") {
    return "pill pill-red";
  }
  return "pill pill-slate";
}

function formatAuditDetail(e: AuditEntry): string {
  const d = e.detail || {};
  if (e.action === "upload") return "New document uploaded";
  if (e.action === "share") return `Shared with ${d.target_email ?? e.target_email ?? "colleague"} (${d.new_level ?? ""})`;
  if (e.action === "revoke") return `Access revoked from ${d.target_email ?? e.target_email ?? "colleague"}`;
  if (e.action === "view") return "Viewed document";
  if (e.action === "download") return "Downloaded document";
  if (e.action === "login") return "Successful login";
  if (e.action === "login_failed") return "Failed login attempt";
  if (e.action === "access_denied") return "Access attempt refused";
  if (e.action === "delete") return "Document moved to trash";
  if (e.action === "restore") return "Document restored";
  return e.action;
}

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [tab, setTab] = useState<Tab>("dashboard");

  const [myDocs, setMyDocs] = useState<MyDocument[]>([]);
  const [showTrash, setShowTrash] = useState(false);
  const [stats, setStats] = useState<DashboardStats>({ documents: 0, active_shares: 0, revoked_access: 0 });
  const [sharedDocs, setSharedDocs] = useState<SharedDocument[]>([]);
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([]);
  const [auditDocFilter, setAuditDocFilter] = useState<string | null>(null);

  const [uploadOpen, setUploadOpen] = useState(false);
  const [shareDoc, setShareDoc] = useState<MyDocument | null>(null);
  const [revokeDoc, setRevokeDoc] = useState<MyDocument | null>(null);
  const [viewSession, setViewSession] = useState<ViewSession | null>(null);
  const [bannerError, setBannerError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<User>("/auth/me")
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setAuthChecked(true));
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    if (!user) return;
    setBannerError(null);
    try {
      const [mineRes, sharedRes] = await Promise.all([
        apiFetch<{ documents: MyDocument[]; stats: DashboardStats }>(
          `/documents/mine?include_deleted=${showTrash ? "true" : "false"}`
        ),
        apiFetch<{ documents: SharedDocument[] }>("/documents/shared"),
      ]);
      setMyDocs(mineRes.documents);
      setStats(mineRes.stats);
      setSharedDocs(sharedRes.documents);

      if (auditDocFilter) {
        const a = await apiFetch<{ entries: AuditEntry[] }>(`/documents/${auditDocFilter}/audit`);
        setAuditEntries(a.entries);
      } else {
        const a = await apiFetch<{ entries: AuditEntry[] }>("/audit/mine");
        setAuditEntries(a.entries);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
      } else if (err instanceof ApiError) {
        setBannerError(err.message);
      }
    }
  }, [user, showTrash, auditDocFilter]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  async function handleLogout() {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
      setViewSession(null);
    }
  }

  async function openViewer(docId: string) {
    setBannerError(null);
    try {
      const vs = await apiFetch<ViewSession>(`/documents/${docId}/views`, { method: "POST" });
      setViewSession(vs);
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.message : "Unable to open document");
    }
  }

  async function handleDeleteDoc(doc: MyDocument) {
    setBannerError(null);
    try {
      await apiFetch(`/documents/${doc.id}`, { method: "DELETE" });
      loadWorkspaceData();
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  async function handleRestoreDoc(docId: string) {
    setBannerError(null);
    try {
      await apiFetch(`/documents/${docId}/restore`, { method: "POST" });
      loadWorkspaceData();
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.message : "Restore failed");
    }
  }

  if (!authChecked) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        Loading TrustVault...
      </div>
    );
  }

  if (!user) {
    return (
      <AuthPage
        onAuthenticated={(u) => {
          setUser(u);
          setTab("dashboard");
        }}
      />
    );
  }

  const visibleDocs = myDocs.filter((d) => (showTrash ? d.deleted_at !== null : d.deleted_at === null));

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <ShieldCheck size={24} color="#00B8A9" />
          TrustVault
        </div>

        <nav className="sidebar-nav" aria-label="Primary navigation">
          <button
            type="button"
            className={`nav-item ${tab === "dashboard" && !viewSession ? "active" : ""}`}
            onClick={() => {
              setViewSession(null);
              setAuditDocFilter(null);
              setTab("dashboard");
            }}
          >
            <LayoutDashboard size={18} />
            Dashboard
          </button>

          <button
            type="button"
            className={`nav-item ${tab === "mine" && !viewSession ? "active" : ""}`}
            onClick={() => {
              setViewSession(null);
              setAuditDocFilter(null);
              setTab("mine");
            }}
          >
            <FolderOpen size={18} />
            My Documents
          </button>

          <button
            type="button"
            className={`nav-item ${tab === "shared" && !viewSession ? "active" : ""}`}
            onClick={() => {
              setViewSession(null);
              setAuditDocFilter(null);
              setTab("shared");
            }}
          >
            <FileText size={18} />
            Shared With Me
          </button>

          <button
            type="button"
            className={`nav-item ${tab === "audit" && !viewSession ? "active" : ""}`}
            onClick={() => {
              setViewSession(null);
              setAuditDocFilter(null);
              setTab("audit");
            }}
          >
            <Activity size={18} />
            Audit Trail
          </button>
        </nav>

        <div className="sidebar-verified">
          <div className="sidebar-verified-title">
            <Shield size={15} />
            Chain verified
          </div>
          <div className="sidebar-verified-sub">
            All records cryptographically signed and append-only.
          </div>
        </div>

        <div className="sidebar-user">
          <div className="sidebar-user-email" title={user.email}>
            {user.email}
          </div>
          <button type="button" className="sidebar-logout" onClick={handleLogout}>
            <LogOut size={14} /> Sign Out
          </button>
        </div>
      </aside>

      <main className="main-content">
        {bannerError && (
          <div className="alert-error" role="alert">
            {bannerError}
          </div>
        )}

        {viewSession ? (
          <SecureViewer
            session={viewSession}
            onBack={() => {
              setViewSession(null);
              loadWorkspaceData();
            }}
          />
        ) : (
          <>
            {tab === "dashboard" && (
              <>
                <div className="page-header">
                  <div>
                    <h1 className="page-title">Dashboard</h1>
                    <p className="page-subtitle">Overview of your secure documents</p>
                  </div>
                  <button type="button" className="btn btn-primary" onClick={() => setUploadOpen(true)}>
                    <Upload size={16} /> Upload
                  </button>
                </div>

                <div className="stat-grid">
                  <div className="card stat-card">
                    <div className="stat-label">Active shares</div>
                    <div className="stat-value">{stats.active_shares}</div>
                    <button type="button" className="stat-link" onClick={() => setTab("mine")}>
                      View details
                    </button>
                  </div>
                  <div className="card stat-card">
                    <div className="stat-label">Documents</div>
                    <div className="stat-value">{stats.documents}</div>
                    <button type="button" className="stat-link" onClick={() => setTab("mine")}>
                      View details
                    </button>
                  </div>
                  <div className="card stat-card">
                    <div className="stat-label">Revoked access</div>
                    <div className="stat-value">{stats.revoked_access}</div>
                    <button type="button" className="stat-link" onClick={() => setTab("audit")}>
                      View details
                    </button>
                  </div>
                </div>

                <div className="card" style={{ padding: "22px 24px" }}>
                  <h2 style={{ margin: "0 0 16px", fontSize: 18, color: "var(--navy-900)" }}>
                    Recent activity
                  </h2>
                  {auditEntries.length === 0 ? (
                    <p className="page-subtitle">No document activity recorded yet.</p>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      {auditEntries.slice(0, 6).map((entry) => (
                        <div
                          key={entry.seq}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            paddingBottom: 12,
                            borderBottom: "1px solid var(--slate-100)",
                          }}
                        >
                          <div>
                            <div style={{ fontWeight: 600, fontSize: 14.5 }}>
                              {entry.document_name || "Account event"}
                            </div>
                            <div style={{ fontSize: 13, color: "var(--slate-500)" }}>
                              {formatAuditDetail(entry)}
                            </div>
                          </div>
                          <span style={{ fontSize: 12.5, color: "var(--slate-400)" }}>
                            {formatRelativeTime(entry.at)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}

            {tab === "mine" && (
              <>
                <div className="page-header">
                  <div>
                    <h1 className="page-title">My Documents Dashboard</h1>
                    <p className="page-subtitle">Manage and protect your important files.</p>
                  </div>
                  <div style={{ display: "flex", gap: 10 }}>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => setShowTrash((v) => !v)}
                    >
                      <Trash2 size={16} />
                      {showTrash ? "Active Files" : "Trash"}
                    </button>
                    <button type="button" className="btn btn-primary" onClick={() => setUploadOpen(true)}>
                      <Upload size={16} /> Upload
                    </button>
                  </div>
                </div>

                <div className="card table-card">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Shared with</th>
                        <th>Last activity</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleDocs.length === 0 ? (
                        <tr>
                          <td colSpan={4} style={{ color: "var(--slate-500)", textAlign: "center", padding: 32 }}>
                            {showTrash ? "Trash is empty." : "No documents uploaded yet."}
                          </td>
                        </tr>
                      ) : (
                        visibleDocs.map((doc) => {
                          const badge = fileTypeLabel(doc.content_type);
                          return (
                            <tr key={doc.id}>
                              <td>
                                <div className="file-cell">
                                  <span className={`file-badge ${badge.cls}`}>{badge.label}</span>
                                  {doc.deleted_at ? (
                                    <span style={{ fontWeight: 600 }}>{doc.filename}</span>
                                  ) : (
                                    <button
                                      type="button"
                                      className="file-name-btn"
                                      onClick={() => openViewer(doc.id)}
                                    >
                                      {doc.filename}
                                    </button>
                                  )}
                                </div>
                              </td>
                              <td>
                                {doc.shares.length === 0 ? (
                                  <span style={{ color: "var(--slate-400)", fontSize: 13 }}>Private</span>
                                ) : (
                                  <div className="avatar-stack">
                                    {doc.shares.slice(0, 4).map((s) => (
                                      <span
                                        key={s.user_id}
                                        className="avatar-circle"
                                        title={`${s.email} (${s.level})`}
                                      >
                                        {initials(s.email)}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </td>
                              <td style={{ color: "var(--slate-500)" }}>
                                {formatRelativeTime(doc.last_activity)}
                              </td>
                              <td>
                                <div className="row-actions">
                                  {!doc.deleted_at ? (
                                    <>
                                      <button
                                        type="button"
                                        className="link-teal"
                                        onClick={() => setShareDoc(doc)}
                                      >
                                        Share
                                      </button>
                                      <button
                                        type="button"
                                        className="link-red"
                                        onClick={() => setRevokeDoc(doc)}
                                      >
                                        Revoke
                                      </button>
                                      <button
                                        type="button"
                                        className="link-red"
                                        onClick={() => handleDeleteDoc(doc)}
                                      >
                                        Delete
                                      </button>
                                      <button
                                        type="button"
                                        className="link-slate"
                                        onClick={() => {
                                          setAuditDocFilter(doc.id);
                                          setTab("audit");
                                        }}
                                      >
                                        Audit
                                      </button>
                                    </>
                                  ) : (
                                    <button
                                      type="button"
                                      className="btn btn-outline-teal"
                                      style={{ padding: "6px 12px", fontSize: 13 }}
                                      onClick={() => handleRestoreDoc(doc.id)}
                                    >
                                      Restore
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {tab === "shared" && (
              <>
                <div className="page-header">
                  <div>
                    <h1 className="page-title">Shared With Me</h1>
                    <p className="page-subtitle">Files people have shared with you.</p>
                  </div>
                </div>

                {sharedDocs.length === 0 ? (
                  <div className="card" style={{ padding: 36, textAlign: "center", color: "var(--slate-500)" }}>
                    No documents have been shared with you yet.
                  </div>
                ) : (
                  <div className="shared-grid">
                    {sharedDocs.map((doc) => {
                      const badge = fileTypeLabel(doc.content_type);
                      const canDownload = doc.level === "download";
                      return (
                        <div key={doc.id} className="card shared-card">
                          <div className="shared-card-top">
                            <span className={`file-badge ${badge.cls}`}>{badge.label}</span>
                            <span className={canDownload ? "pill pill-teal" : "pill pill-amber"}>
                              {canDownload ? "Can download" : "View only"}
                            </span>
                          </div>

                          <div>
                            <h3 className="shared-card-title">{doc.filename}</h3>
                            <div className="shared-card-from">From {doc.owner_email}</div>
                          </div>

                          <div className="shared-card-actions">
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ flex: 1 }}
                              onClick={() => openViewer(doc.id)}
                            >
                              View
                            </button>
                            {canDownload ? (
                              <a
                                href={`/api/documents/${doc.id}/download`}
                                className="btn btn-outline-teal"
                                style={{ flex: 1, textDecoration: "none" }}
                              >
                                Download
                              </a>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-ghost"
                                style={{ flex: 1 }}
                                disabled
                                title="Your access is view only"
                              >
                                Download
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            )}

            {tab === "audit" && (
              <>
                <div className="page-header">
                  <div>
                    <h1 className="page-title">Audit Trail</h1>
                    <p className="page-subtitle">
                      {auditDocFilter
                        ? "Immutable record for the selected document."
                        : "Immutable record of your document activity."}
                    </p>
                  </div>
                  <div className="append-only-badge">
                    <Lock size={16} />
                    <div>
                      <strong>Append-only.</strong> Entries cannot be edited or deleted.
                    </div>
                  </div>
                </div>

                {auditDocFilter && (
                  <div style={{ marginBottom: 14 }}>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => setAuditDocFilter(null)}
                    >
                      Show all entries
                    </button>
                  </div>
                )}

                <div className="card table-card">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Time</th>
                        <th>Actor</th>
                        <th>Action</th>
                        <th>Document</th>
                        <th>Detail</th>
                      </tr>
                    </thead>
                    <tbody>
                      {auditEntries.length === 0 ? (
                        <tr>
                          <td colSpan={5} style={{ textAlign: "center", padding: 32, color: "var(--slate-500)" }}>
                            No audit entries found.
                          </td>
                        </tr>
                      ) : (
                        auditEntries.map((entry) => (
                          <tr key={entry.seq}>
                            <td style={{ fontVariantNumeric: "tabular-nums", color: "var(--slate-700)" }}>
                              {new Date(entry.at).toLocaleString()}
                            </td>
                            <td>{entry.actor_email ?? "System"}</td>
                            <td>
                              <span className={actionPillClass(entry.action)}>{entry.action}</span>
                            </td>
                            <td>{entry.document_name ?? "—"}</td>
                            <td>{formatAuditDetail(entry)}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </main>

      <UploadDialog
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={loadWorkspaceData}
      />
      <ShareDialog
        doc={shareDoc}
        onClose={() => setShareDoc(null)}
        onShared={loadWorkspaceData}
      />
      <RevokeDialog
        doc={revokeDoc}
        onClose={() => setRevokeDoc(null)}
        onRevoked={loadWorkspaceData}
      />
    </div>
  );
}
