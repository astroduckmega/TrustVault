import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Download, Lock } from "lucide-react";
import { ApiError, fetchPageBlobUrl } from "../api";
import type { ViewSession } from "../types";

interface SecureViewerProps {
  session: ViewSession;
  onBack: () => void;
}

export function SecureViewer({ session, onBack }: SecureViewerProps) {
  const [page, setPage] = useState(1);
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [revoked, setRevoked] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    let currentUrl: string | null = null;
    setLoading(true);
    setLoadError(null);

    fetchPageBlobUrl(session.view_id, page)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        currentUrl = url;
        setImgUrl(url);
        setRevoked(false);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && (err.status === 404 || err.status === 403 || err.status === 401)) {
          setRevoked(true);
        } else {
          setLoadError(err instanceof Error ? err.message : "Failed to load document page");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [session.view_id, page]);

  return (
    <div className="viewer-wrap">
      <div className="page-header" style={{ marginBottom: 4 }}>
        <div>
          <button type="button" className="btn btn-ghost" onClick={onBack} style={{ marginBottom: 12 }}>
            <ArrowLeft size={16} /> Back
          </button>
          <h1 className="page-title">{session.filename}</h1>
          <p className="page-subtitle">Personalized watermark applied on every page</p>
        </div>
        {session.level !== "view" && (
          <a
            href={`/api/documents/${session.document_id}/download`}
            className="btn btn-primary"
            style={{ textDecoration: "none" }}
          >
            <Download size={16} /> Download
          </a>
        )}
      </div>

      {session.level === "view" && (
        <div className="viewer-banner">View only. Download disabled</div>
      )}

      <div className="viewer-stage">
        {loading && !revoked && <p className="page-subtitle">Rendering watermarked page...</p>}
        {!loading && loadError && !revoked && (
          <div className="alert-error" role="alert" style={{ alignSelf: "center" }}>
            {loadError}
          </div>
        )}
        {!loading && !loadError && imgUrl && !revoked && (
          <img
            src={imgUrl}
            alt={`Page ${page} of ${session.filename}`}
            className="viewer-page-img"
            onContextMenu={(e) => e.preventDefault()}
          />
        )}

        {revoked && (
          <div className="revoked-overlay" role="alert">
            <div className="revoked-card">
              <div className="revoked-card-head">
                <Lock size={34} />
              </div>
              <div className="revoked-card-body">
                <h3>Access revoked.</h3>
                <p>You no longer have access to this document.</p>
                <button type="button" className="btn btn-primary btn-full" onClick={onBack}>
                  Return to Documents
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="viewer-nav">
        <button
          type="button"
          className="btn btn-ghost"
          disabled={page <= 1 || revoked}
          onClick={() => setPage((p) => Math.max(1, p - 1))}
          aria-label="Previous page"
        >
          <ArrowLeft size={16} />
        </button>
        <span style={{ fontWeight: 600, fontSize: 15 }}>
          {page} / {session.page_count}
        </span>
        <button
          type="button"
          className="btn btn-ghost"
          disabled={page >= session.page_count || revoked}
          onClick={() => setPage((p) => Math.min(session.page_count, p + 1))}
          aria-label="Next page"
        >
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
