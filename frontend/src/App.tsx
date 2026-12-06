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
  Terminal,
  Trash2,
  Upload,
} from "lucide-react";
import { ApiError, apiFetch, fileTypeLabel, formatRelativeTime } from "./api";
import { AuthPage } from "./components/AuthPage";
import { RevokeDialog, ShareDialog, UploadDialog } from "./components/Modals";
import { SecureViewer } from "./components/SecureViewer";
import type {
  AdminSummary,
  AuditEntry,
  DashboardStats,
  MyDocument,
  Notice,
  SharedDocument,
  User,
  ViewSession,
} from "./types";

type Tab = "dashboard" | "mine" | "shared" | "audit" | "admin";

function initials(email: string): string {
  const local = email.split("@")[0] || email;
  return local.slice(0, 2).toUpperCase();
}

function actionPillClass(action: string): string {
  if (action === "upload") return "pill pill-teal";
  if (action === "share" || action === "download") return "pill pill-blue";
  if (action === "revoke" || action === "access_denied" || action === "delete" || action === "admin_rate_limited") {
    return "pill pill-red";
  }
  return "pill pill-slate";
}

function formatAuditDetail(e: AuditEntry): string {
  const d = e.detail || {};
  if (typeof d.reason === "string" && d.reason) return `Reason: ${d.reason}`;
  if (e.action === "upload") return "New document uploaded";
  if (e.action === "share") return `Shared with ${d.target_email ?? e.target_email ?? "colleague"} (${d.new_level ?? ""})`;
  if (e.action === "revoke") return `Access revoked from ${d.target_email ?? e.target_email ?? "colleague"}`;
  if (e.action === "view") return "Viewed document";
  if (e.action === "download") return "Downloaded document";
  if (e.action === "login") return "Successful login";
  if (e.action === "login_failed") return "Failed login attempt";
  if (e.action === "access_denied") return "Access attempt refused";
  if (e.action === "audit_read") return "Audit log viewed";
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
  const [notices, setNotices] = useState<Notice[]>([]);
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([]);
  const [auditDocFilter, setAuditDocFilter] = useState<string | null>(null);
  const [adminSummary, setAdminSummary] = useState<AdminSummary | null>(null);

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
      const [mineRes, sharedRes, noticesRes] = await Promise.all([
        apiFetch<{ documents: MyDocument[]; stats: DashboardStats }>(
          `/documents/mine?include_deleted=${showTrash ? "true" : "false"}`
        ),
        apiFetch<{ documents: SharedDocument[] }>("/documents/shared"),
        apiFetch<{ notices: Notice[] }>("/notices"),
      ]);
      setMyDocs(mineRes.documents);
      setStats(mineRes.stats);
      setSharedDocs(sharedRes.documents);
      setNotices(noticesRes.notices);

      if (auditDocFilter) {
        const a = await apiFetch<{ entries: AuditEntry[] }>(`/documents/${auditDocFilter}/audit`);
        setAuditEntries(a.entries);
      } else if (user.is_admin && tab === "audit") {
        const a = await apiFetch<{ entries: AuditEntry[] }>("/admin/audit");
        setAuditEntries(a.entries);
      } else {
        const a = await apiFetch<{ entries: AuditEntry[] }>("/audit/mine");
        setAuditEntries(a.entries);
      }

      if (user.is_admin) {
        const sum = await apiFetch<AdminSummary>("/admin/summary");
        setAdminSummary(sum);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
      } else if (err instanceof ApiError) {
        setBannerError(err.message);
      }
    }
  }, [user, showTrash, auditDocFilter, tab]);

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

  async function handleRestoreDoc(docId: string, promptReason: boolean) {
    setBannerError(null);
    let reason: string | undefined;
    if (promptReason) {
      const input = window.prompt("Enter reason for restoring this document (min 10 characters):");
      if (!input) return;
      reason = input;
    }
    try {
      await apiFetch(`/documents/${docId}/restore`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      });
      loadWorkspaceData();
    } catch (err) {
      setBannerError(err instanceof ApiError ? err.message : "Restore failed");
    }
  }

  async function dismissNotice(id: string) {
    await apiFetch(`/notices/${id}/seen`, { method: "POST" });
    setNotices((prev) => prev.map((n) => (n.id === id ? { ...n, seen_at: new Date().toISOString() } : n)));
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

  const unseenNotices = notices.filter((n) => !n.seen_at);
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

          {user.is_admin && (
            <>
              <div className="nav-divider" />
              <button
                type="button"
                className={`nav-item ${tab === "admin" && !viewSession ? "active" : ""}`}
                onClick={() => {
                  setViewSession(null);
                  setAuditDocFilter(null);
                  setTab("admin");
                }}
              >
                <Terminal size={18} />
                Admin Console
              </button>
            </>
          )}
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
            {user.email} {user.is_admin ? "(Admin)" : ""}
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

                {unseenNotices.map((n) => (
                  <div key={n.id} className="notice-banner" role="status">
                    <div className="notice-text">
                      <div>
                        Admin <strong>{n.actor_email ?? "Admin"}</strong> performed{" "}
                        <strong>{n.action}</strong> on{" "}
                        <strong>{n.document_name ?? "your document"}</strong>
                        {n.target_email ? ` (${n.target_email})` : ""}.
                      </div>
                      {n.reason && <div className="notice-reason">Reason: {n.reason}</div>}
                    </div>
                    <div style={{ display: "flex", gap: 12 }}>
                      {n.document_id && (
                        <button
                          type="button"
                          className="notice-action"
                          onClick={() => {
                            setAuditDocFilter(n.document_id);
                            setTab("audit");
                          }}
                        >
                          View details
                        </button>
                      )}
                      <button
                        type="button"
                        className="link-slate"
                        onClick={() => dismissNotice(n.id)}
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                ))}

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
                                      onClick={() => handleRestoreDoc(doc.id, false)}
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
                        : "Immutable record of system and document activity."}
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
                        <th>Detail / Reason</th>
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

            {tab === "admin" && user.is_admin && (
              <>
                <div className="page-header">
                  <div>
                    <h1 className="page-title">Admin Console</h1>
                    <p className="page-subtitle">Monitor activity and manage your TrustVault environment.</p>
                  </div>
                </div>

                <div className="admin-top-grid">
                  <div className="card" style={{ padding: "24px 26px" }}>
                    <h2 style={{ margin: "0 0 8px", fontSize: 22, color: "var(--navy-900)" }}>
                      Audit summary
                    </h2>
                    <div style={{ fontSize: 15, color: "var(--slate-500)" }}>
                      Admin actions this hour:{" "}
                      <strong style={{ fontSize: 28, color: "var(--teal-500)", marginLeft: 8 }}>
                        {adminSummary?.actions_this_hour ?? 0}
                      </strong>{" "}
                      <span style={{ fontSize: 18, color: "var(--navy-900)", fontWeight: 600 }}>
                        of {adminSummary?.hourly_limit ?? 20}
                      </span>
                    </div>
                    <div className="progress-track">
                      <div
                        className="progress-fill"
                        style={{
                          width: `${Math.min(
                            100,
                            ((adminSummary?.actions_this_hour ?? 0) /
                              (adminSummary?.hourly_limit || 20)) *
                              100
                          )}%`,
                        }}
                      />
                    </div>
                  </div>

                  <div className="admin-callout">
                    Admin actions require a reason and notify the owner.
                  </div>
                </div>

                <div className="card table-card">
                  <div style={{ padding: "18px 20px 8px", fontWeight: 700, fontSize: 16 }}>
                    Deleted files
                  </div>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>File name</th>
                        <th>Owner</th>
                        <th>Deleted</th>
                        <th>Expires in</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {!adminSummary || adminSummary.deleted_documents.length === 0 ? (
                        <tr>
                          <td colSpan={5} style={{ textAlign: "center", padding: 32, color: "var(--slate-500)" }}>
                            No deleted files in the 30-day restore window.
                          </td>
                        </tr>
                      ) : (
                        adminSummary.deleted_documents.map((d) => (
                          <tr key={d.id}>
                            <td style={{ fontWeight: 600 }}>{d.filename}</td>
                            <td style={{ color: "var(--slate-500)" }}>{d.owner_email}</td>
                            <td style={{ color: "var(--slate-500)" }}>
                              {formatRelativeTime(d.deleted_at)}
                            </td>
                            <td>{d.days_remaining} days</td>
                            <td style={{ textAlign: "right" }}>
                              <button
                                type="button"
                                className="btn btn-outline-teal"
                                style={{ padding: "6px 14px", fontSize: 13 }}
                                onClick={() => handleRestoreDoc(d.id, d.owner_email !== user.email)}
                              >
                                Restore
                              </button>
                            </td>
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
        isAdmin={user.is_admin && shareDoc !== null}
        onClose={() => setShareDoc(null)}
        onShared={loadWorkspaceData}
      />
      <RevokeDialog
        doc={revokeDoc}
        isAdmin={user.is_admin && revokeDoc !== null}
        onClose={() => setRevokeDoc(null)}
        onRevoked={loadWorkspaceData}
      />
    </div>
  );
}
