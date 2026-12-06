import { FormEvent, useEffect, useRef, useState } from "react";
import { Lock, Upload } from "lucide-react";
import { ApiError, apiFetch } from "../api";
import type { MyDocument } from "../types";

interface ShareDialogProps {
  doc: MyDocument | null;
  isAdmin: boolean;
  onClose: () => void;
  onShared: () => void;
}

export function ShareDialog({ doc, isAdmin, onClose, onShared }: ShareDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [email, setEmail] = useState("");
  const [level, setLevel] = useState<"view" | "download">("view");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (doc && !el.open) {
      setEmail("");
      setLevel("view");
      setReason("");
      setError(null);
      el.showModal();
    } else if (!doc && el.open) {
      el.close();
    }
  }, [doc]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!doc) return;
    setError(null);
    setSubmitting(true);
    try {
      await apiFetch(`/documents/${doc.id}/shares`, {
        method: "PUT",
        body: JSON.stringify({ email, level, reason: reason.trim() || undefined }),
      });
      onShared();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Share failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <dialog ref={dialogRef} className="tv-dialog" onCancel={onClose}>
      <form className="dialog-body" onSubmit={handleSubmit}>
        <h2 className="dialog-title">Share Dialog</h2>
        <p className="dialog-sub">
          Invite a colleague to access <strong>{doc?.filename}</strong>
        </p>

        {error && <div className="alert-error">{error}</div>}

        <div className="field-group">
          <label className="field-label" htmlFor="share-email">
            Colleague email
          </label>
          <input
            id="share-email"
            className="field-input"
            type="email"
            placeholder="Enter email address"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>

        <div className="field-group">
          <span className="field-label">Permission</span>
          <div className="segmented" role="group" aria-label="Permission level">
            <button
              type="button"
              className={level === "view" ? "active" : ""}
              onClick={() => setLevel("view")}
            >
              View
            </button>
            <button
              type="button"
              className={level === "download" ? "active" : ""}
              onClick={() => setLevel("download")}
            >
              Download
            </button>
          </div>
          <div className="dialog-hint">
            {level === "view"
              ? "View allows access without download capability."
              : "Download allows viewing and downloading the original file."}
          </div>
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="share-reason">
            Reason {isAdmin ? "(required for admins, min 10 chars)" : "(optional)"}
          </label>
          <textarea
            id="share-reason"
            className="field-textarea"
            rows={3}
            placeholder="Enter reason for sharing"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required={isAdmin}
          />
        </div>

        <div className="dialog-lock-note">
          <Lock size={16} color="#00B8A9" />
          <span>Anyone with revoked access is refused immediately.</span>
        </div>

        <div className="dialog-footer">
          <button type="button" className="btn btn-outline-teal" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Sharing..." : "Share"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

interface RevokeDialogProps {
  doc: MyDocument | null;
  isAdmin: boolean;
  onClose: () => void;
  onRevoked: () => void;
}

export function RevokeDialog({ doc, isAdmin, onClose, onRevoked }: RevokeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (doc && !el.open) {
      setReason("");
      setError(null);
      el.showModal();
    } else if (!doc && el.open) {
      el.close();
    }
  }, [doc]);

  async function handleRevoke(userId: string) {
    if (!doc) return;
    setError(null);
    setBusyId(userId);
    try {
      await apiFetch(`/documents/${doc.id}/shares/${userId}`, {
        method: "DELETE",
        body: JSON.stringify({ reason: reason.trim() || undefined }),
      });
      onRevoked();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Revoke failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <dialog ref={dialogRef} className="tv-dialog" onCancel={onClose}>
      <div className="dialog-body">
        <h2 className="dialog-title">Revoke Access</h2>
        <p className="dialog-sub">
          Remove colleague access for <strong>{doc?.filename}</strong>
        </p>

        {error && <div className="alert-error">{error}</div>}

        {isAdmin && (
          <div className="field-group">
            <label className="field-label" htmlFor="revoke-reason">
              Reason (required for admins, min 10 chars)
            </label>
            <input
              id="revoke-reason"
              className="field-input"
              placeholder="Enter reason for revoking access"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
        )}

        {doc && doc.shares.length === 0 ? (
          <p className="page-subtitle">This document has no active shares.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {doc?.shares.map((s) => (
              <div
                key={s.user_id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "10px 14px",
                  border: "1px solid var(--slate-200)",
                  borderRadius: 8,
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{s.email}</div>
                  <div style={{ fontSize: 12, color: "var(--slate-500)" }}>
                    {s.level === "download" ? "Can download" : "View only"}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ color: "var(--red-500)", borderColor: "#fecaca" }}
                  disabled={busyId === s.user_id}
                  onClick={() => handleRevoke(s.user_id)}
                >
                  {busyId === s.user_id ? "Revoking..." : "Revoke"}
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="dialog-footer">
          <button type="button" className="btn btn-outline-teal" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </dialog>
  );
}

interface UploadDialogProps {
  open: boolean;
  onClose: () => void;
  onUploaded: () => void;
}

export function UploadDialog({ open, onClose, onUploaded }: UploadDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open && !el.open) {
      setFile(null);
      setError(null);
      el.showModal();
    } else if (!open && el.open) {
      el.close();
    }
  }, [open]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiFetch("/documents", { method: "POST", body: fd });
      onUploaded();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  return (
    <dialog ref={dialogRef} className="tv-dialog" onCancel={onClose}>
      <form className="dialog-body" onSubmit={handleSubmit}>
        <h2 className="dialog-title">Upload Document</h2>
        <p className="dialog-sub">
          Supported types: PDF, PNG, JPEG, plain text (max 20 MB). Private by default.
        </p>

        {error && <div className="alert-error">{error}</div>}

        <div className="field-group">
          <label className="field-label" htmlFor="upload-file">
            Select file
          </label>
          <input
            id="upload-file"
            className="field-input"
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            required
          />
        </div>

        <div className="dialog-footer">
          <button type="button" className="btn btn-outline-teal" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={!file || uploading}>
            <Upload size={16} />
            {uploading ? "Uploading..." : "Upload"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
