import {
  buildDevAuthHeaders,
  isDevAuthEnabled,
  type DevAuthIdentity,
} from "./auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type DocumentStatus =
  | "pending"
  | "processing"
  | "ready"
  | "failed"
  | string;

export type DocumentRecord = {
  id: string;
  title: string;
  mime_type: string;
  status: DocumentStatus;
  version: number;
  created_at?: string;
  updated_at?: string;
  workspace_id?: string;
  s3_uri?: string;
  metadata?: Record<string, unknown>;
};

export type Citation = {
  document_id: string;
  document_title?: string;
  page_number: number | null;
  snippet?: string;
  quote?: string;
  chunk_id?: string;
};

export type SelectedCitation = {
  documentId: string;
  documentTitle?: string;
  pageNumber: number | null;
  chunkId?: string | null;
  quote?: string | null;
};

export type DocumentContentBlob = {
  blob: Blob;
  mimeType: string;
  filename: string | null;
  title: string | null;
  objectUrl: string;
};

export type CitationExcerpt = {
  document_id: string;
  document_title: string;
  page_number: number | null;
  chunk_id?: string | null;
  section_path?: string | null;
  content: string;
  page_content?: string | null;
};

export type ReportSection = {
  heading: string;
  body: string;
};

export type ResearchReport = {
  id?: string;
  question: string;
  answer: string;
  title?: string;
  summary?: string;
  sections?: ReportSection[];
  citations: Citation[];
  created_at?: string;
  s3_uri?: string | null;
};

export type EmbedSession = {
  dashboard_id: string;
  guest_token: string;
  expires_in_seconds: number;
};

export type ApiClientOptions = {
  identity?: DevAuthIdentity | null;
  bearerToken?: string | null;
  /** When using OIDC, send selected workspace as header override. */
  workspaceIdOverride?: string | null;
};

export type WorkspaceRecord = {
  id: string;
  name: string;
  tenant_id: string;
};

function buildHeaders(
  opts: ApiClientOptions,
  extra?: HeadersInit,
  isFormData = false,
): Headers {
  const headers = new Headers(extra);
  if (!isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (opts.bearerToken) {
    headers.set("Authorization", `Bearer ${opts.bearerToken}`);
    if (opts.workspaceIdOverride) {
      headers.set("X-Workspace-Id", opts.workspaceIdOverride);
    }
  } else if (isDevAuthEnabled() && opts.identity) {
    const dev = buildDevAuthHeaders(opts.identity);
    for (const [k, v] of Object.entries(dev)) {
      headers.set(k, v);
    }
  }
  return headers;
}

async function parseError(res: Response): Promise<Error> {
  let detail = res.statusText;
  try {
    const body = await res.json();
    detail = body.detail ?? body.message ?? JSON.stringify(body);
  } catch {
    /* ignore */
  }
  return new Error(`API ${res.status}: ${detail}`);
}

function normalizeReport(
  payload: Record<string, unknown>,
  question: string,
): ResearchReport {
  const nested =
    payload.report && typeof payload.report === "object"
      ? (payload.report as Record<string, unknown>)
      : payload;

  const sections = (nested.sections as ReportSection[] | undefined) ?? [];
  const summary = String(nested.summary ?? "");
  const sectionText = sections
    .map((s) => `## ${s.heading}\n${s.body}`)
    .join("\n\n");
  const answer =
    String(nested.answer ?? "") ||
    [summary, sectionText].filter(Boolean).join("\n\n");

  const citationsRaw = (nested.citations as Citation[] | undefined) ?? [];
  const citations = citationsRaw.map((c) => ({
    ...c,
    snippet: c.snippet ?? c.quote,
    page_number: c.page_number ?? null,
  }));

  return {
    id: String(payload.report_id ?? nested.id ?? ""),
    question: String(nested.question ?? question),
    answer,
    title: nested.title ? String(nested.title) : undefined,
    summary: summary || undefined,
    sections,
    citations,
    s3_uri: (payload.s3_uri as string | null | undefined) ?? null,
  };
}

export function createApiClient(opts: ApiClientOptions = {}) {
  const base = API_URL.replace(/\/$/, "");

  return {
    baseUrl: base,

    async listWorkspaces(): Promise<WorkspaceRecord[]> {
      const res = await fetch(`${base}/api/v1/workspaces`, {
        method: "GET",
        headers: buildHeaders(opts),
        cache: "no-store",
      });
      if (!res.ok) throw await parseError(res);
      return res.json();
    },

    async listDocuments(): Promise<DocumentRecord[]> {
      const res = await fetch(`${base}/api/v1/documents`, {
        method: "GET",
        headers: buildHeaders(opts),
        cache: "no-store",
      });
      if (!res.ok) throw await parseError(res);
      const data = await res.json();
      return Array.isArray(data) ? data : (data.items ?? data.documents ?? []);
    },

    async getDocumentExcerpt(
      documentId: string,
      optsQuery: { page?: number | null; chunkId?: string | null } = {},
    ): Promise<CitationExcerpt> {
      const params = new URLSearchParams();
      if (optsQuery.page != null) params.set("page", String(optsQuery.page));
      if (optsQuery.chunkId) params.set("chunk_id", optsQuery.chunkId);
      const qs = params.toString();
      const res = await fetch(
        `${base}/api/v1/documents/${encodeURIComponent(documentId)}/excerpt${qs ? `?${qs}` : ""}`,
        {
          method: "GET",
          headers: buildHeaders(opts),
          cache: "no-store",
        },
      );
      if (!res.ok) throw await parseError(res);
      return res.json();
    },

    async getDocumentContent(
      documentId: string,
      download = false,
    ): Promise<DocumentContentBlob> {
      const qs = download ? "?download=true" : "";
      const res = await fetch(
        `${base}/api/v1/documents/${encodeURIComponent(documentId)}/content${qs}`,
        {
          method: "GET",
          headers: buildHeaders(opts, undefined, true),
          cache: "no-store",
        },
      );
      if (!res.ok) throw await parseError(res);
      const blob = await res.blob();
      const mimeType =
        res.headers.get("Content-Type")?.split(";")[0]?.trim() ||
        blob.type ||
        "application/octet-stream";
      const disposition = res.headers.get("Content-Disposition") || "";
      const match = /filename="([^"]+)"/i.exec(disposition);
      const filename = match?.[1] ?? null;
      const title = res.headers.get("X-Document-Title");
      const objectUrl = URL.createObjectURL(blob);
      return { blob, mimeType, filename, title, objectUrl };
    },

    async uploadDocument(file: File, title?: string): Promise<DocumentRecord> {
      const form = new FormData();
      form.append("file", file);
      if (title) form.append("title", title);

      const res = await fetch(`${base}/api/v1/documents/upload`, {
        method: "POST",
        headers: buildHeaders(opts, undefined, true),
        body: form,
      });
      if (!res.ok) throw await parseError(res);
      const data = await res.json();
      return (data.document ?? data) as DocumentRecord;
    },

    async deleteDocument(documentId: string): Promise<void> {
      const res = await fetch(
        `${base}/api/v1/documents/${encodeURIComponent(documentId)}`,
        {
          method: "DELETE",
          headers: buildHeaders(opts),
        },
      );
      if (!res.ok) throw await parseError(res);
    },

    async reingestDocument(documentId: string): Promise<DocumentRecord> {
      const res = await fetch(
        `${base}/api/v1/documents/${encodeURIComponent(documentId)}/reingest`,
        {
          method: "POST",
          headers: buildHeaders(opts),
        },
      );
      if (!res.ok) throw await parseError(res);
      const data = await res.json();
      return (data.document ?? data) as DocumentRecord;
    },

    async research(question: string): Promise<ResearchReport> {
      const res = await fetch(`${base}/api/v1/agent/research`, {
        method: "POST",
        headers: buildHeaders(opts),
        body: JSON.stringify({ question }),
      });
      if (!res.ok) throw await parseError(res);
      const data = await res.json();
      return normalizeReport(data, question);
    },

    async listReports(): Promise<ResearchReport[]> {
      const res = await fetch(`${base}/api/v1/agent/reports`, {
        method: "GET",
        headers: buildHeaders(opts),
        cache: "no-store",
      });
      if (!res.ok) throw await parseError(res);
      const rows = (await res.json()) as Array<Record<string, unknown>>;
      return rows.map((row) => {
        const normalized = normalizeReport(
          {
            report_id: row.id,
            report: row.report,
            s3_uri: row.s3_uri,
          },
          String(row.question ?? ""),
        );
        return {
          ...normalized,
          created_at: row.created_at ? String(row.created_at) : undefined,
        };
      });
    },

    async mintEmbedToken(dashboardId: string): Promise<EmbedSession> {
      const res = await fetch(
        `${base}/api/v1/analytics/dashboards/${encodeURIComponent(dashboardId)}/embed-token`,
        {
          method: "POST",
          headers: buildHeaders(opts),
        },
      );
      if (!res.ok) throw await parseError(res);
      return res.json();
    },

    async listMetrics(): Promise<unknown[]> {
      const res = await fetch(`${base}/api/v1/analytics/metrics`, {
        method: "GET",
        headers: buildHeaders(opts),
        cache: "no-store",
      });
      if (!res.ok) throw await parseError(res);
      return res.json();
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
