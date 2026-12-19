"use client";

import { AlertCircle, Clock, FileText, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import {
  type ChangeEvent,
  type DragEvent,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import {
  ACCEPTED_EXTENSIONS,
  ACCEPTED_MIME_TYPES,
  extractApiError,
  formatBytes,
  formatRetryMinutes,
  isSupportedUploadFile,
  MAX_UPLOAD_BYTES,
  MAX_UPLOAD_PAGES,
  type UploadAccepted,
} from "@/lib/resume-types";

import styles from "../resumes/resume-flow.module.css";

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading"; fileName: string; fileSizeBytes: number }
  | { kind: "wrong-type"; fileName: string }
  | { kind: "too-large"; fileName: string; fileSizeBytes: number }
  | { kind: "rate-limited"; retryAfterSeconds: number }
  | { kind: "error"; message: string };

const ACCEPT_ATTR = [...ACCEPTED_EXTENSIONS, ...ACCEPTED_MIME_TYPES].join(",");
const MAX_MB = Math.round(MAX_UPLOAD_BYTES / (1024 * 1024));

function parseRetryAfterSeconds(header: string | null): number {
  if (!header) return 60;
  const parsed = Number.parseInt(header, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 60;
}

export function UploadFlow() {
  const router = useRouter();
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const [dragging, setDragging] = useState(false);
  const inputId = useId();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  // Abort any in-flight upload and reset transient uploading/dragging UI when hidden
  // under Next 16 <Activity> or unmounted, so Back navigation never shows a stuck state.
  useEffect(() => {
    return () => {
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
        setState((prev) => (prev.kind === "uploading" ? { kind: "idle" } : prev));
      }
      setDragging(false);
    };
  }, []);

  async function submitFile(file: File) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ kind: "uploading", fileName: file.name, fileSizeBytes: file.size });

    const body = new FormData();
    body.append("file", file, file.name);

    try {
      const response = await fetch("/api/resumes", {
        method: "POST",
        body,
        signal: controller.signal,
      });

      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }

      if (controller.signal.aborted) return;

      if (response.ok) {
        const accepted = payload as UploadAccepted | null;
        if (accepted && typeof accepted.id === "string" && accepted.id) {
          setState({ kind: "idle" });
          router.push(`/resumes/${encodeURIComponent(accepted.id)}`);
          return;
        }
        setState({
          kind: "error",
          message: "The server returned an unexpected response. Try uploading again.",
        });
        return;
      }

      const apiErr = extractApiError(payload, "Couldn't upload your resume. Try again.");
      if (response.status === 415 || apiErr.code === "unsupported_type") {
        setState({ kind: "wrong-type", fileName: file.name });
        return;
      }
      if (response.status === 413 || apiErr.code === "too_large") {
        setState({ kind: "too-large", fileName: file.name, fileSizeBytes: file.size });
        return;
      }
      if (response.status === 429 || apiErr.code === "busy") {
        setState({
          kind: "rate-limited",
          retryAfterSeconds: parseRetryAfterSeconds(response.headers.get("retry-after")),
        });
        return;
      }
      setState({ kind: "error", message: apiErr.message });
    } catch (err) {
      if ((err as { name?: string })?.name === "AbortError") {
        return;
      }
      setState({
        kind: "error",
        message: "Couldn't reach the resume service. Try again in a moment.",
      });
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }

  function handleFile(file: File | undefined) {
    if (!file || state.kind === "uploading") return;
    if (!isSupportedUploadFile(file)) {
      setState({ kind: "wrong-type", fileName: file.name });
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setState({ kind: "too-large", fileName: file.name, fileSizeBytes: file.size });
      return;
    }
    void submitFile(file);
  }

  function handleCancel() {
    abortRef.current?.abort();
    abortRef.current = null;
    setState({ kind: "idle" });
  }

  function onInputChange(event: ChangeEvent<HTMLInputElement>) {
    handleFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (state.kind !== "uploading") setDragging(true);
  }

  function onDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
      setDragging(false);
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    handleFile(event.dataTransfer.files?.[0]);
  }

  return (
    <main id="main-content" className={styles.narrowPage}>
      <header className={styles.header}>
        <h1>Upload your resume</h1>
        <p className={styles.lead}>
          We pull out your bullets by section so you can review and edit them before matching
          against Canadian job postings.
        </p>
      </header>

      <div className={styles.uploadStack}>
        {state.kind === "wrong-type" && (
          <div role="alert" className={styles.alert}>
            <AlertCircle
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <p>
              <strong>{state.fileName}</strong> isn&apos;t a supported file type. Upload a PDF or
              DOCX resume.
            </p>
          </div>
        )}

        {state.kind === "too-large" && (
          <div role="alert" className={styles.alert}>
            <AlertCircle
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <p>
              <strong>{state.fileName}</strong> is {formatBytes(state.fileSizeBytes)}, which exceeds
              the {MAX_MB} MB limit.
            </p>
          </div>
        )}

        {state.kind === "rate-limited" && (
          <div role="alert" className={`${styles.alert} ${styles.alertWarning}`}>
            <Clock
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <p>
              Too many resumes are being read right now. Try again in{" "}
              {formatRetryMinutes(state.retryAfterSeconds)}.
            </p>
          </div>
        )}

        {state.kind === "error" && (
          <div role="alert" className={styles.alert}>
            <AlertCircle
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <p>{state.message}</p>
          </div>
        )}

        {state.kind === "uploading" ? (
          <section className={styles.uploadingCard} aria-label="Upload progress">
            <div className={styles.uploadingHeader}>
              <div className={styles.fileSummary}>
                <span className={styles.dropzoneIcon} aria-hidden="true">
                  <FileText size={20} strokeWidth={1.75} />
                </span>
                <div>
                  <p className={styles.fileName}>{state.fileName}</p>
                  <p className={styles.fileMeta}>{formatBytes(state.fileSizeBytes)}</p>
                </div>
              </div>
              <button type="button" className={styles.secondaryButton} onClick={handleCancel}>
                Cancel
              </button>
            </div>
            <div className={styles.progressTrack} aria-hidden="true">
              <div className={styles.progressFill} />
            </div>
            <p role="status" className={styles.fileMeta}>
              Uploading your resume…
            </p>
          </section>
        ) : (
          <div
            className={[styles.dropzone, dragging ? styles.dropzoneActive : ""]
              .filter(Boolean)
              .join(" ")}
            onDragOver={onDragOver}
            onDragLeave={onDragLeave}
            onDrop={onDrop}
          >
            <span className={styles.dropzoneIcon} aria-hidden="true">
              <Upload size={22} strokeWidth={1.75} />
            </span>
            <div>
              <p className={styles.dropzoneHeading}>Drop your resume here</p>
              <p className={styles.dropzoneHint}>
                Or choose a file from your device to get started.
              </p>
            </div>
            <input
              ref={fileInputRef}
              id={inputId}
              type="file"
              tabIndex={-1}
              accept={ACCEPT_ATTR}
              onChange={onInputChange}
              className={styles.fileInput}
            />
            <label htmlFor={inputId} className="sr-only">
              Resume file (PDF or DOCX)
            </label>
            <button
              type="button"
              className={styles.primaryButton}
              onClick={() => fileInputRef.current?.click()}
            >
              Choose PDF or DOCX
            </button>
            <p className={styles.constraintsRow}>
              PDF or DOCX · Up to {MAX_MB} MB · Max {MAX_UPLOAD_PAGES} pages
            </p>
          </div>
        )}

        <section className={styles.uploadNotes} aria-label="What happens next">
          <div>
            <h2 className={styles.uploadNoteTitle}>Review before matching</h2>
            <p className={styles.uploadNoteBody}>
              Edit, add, or remove parsed bullets before running match search against open roles.
            </p>
          </div>
          <div>
            <h2 className={styles.uploadNoteTitle}>3-page limit</h2>
            <p className={styles.uploadNoteBody}>
              Focused resumes produce cleaner requirement matches and fewer noisy signals.
            </p>
          </div>
          <div>
            <h2 className={styles.uploadNoteTitle}>Temporary &amp; private</h2>
            <p className={styles.uploadNoteBody}>
              No account needed. Resumes stay in memory for one hour and can be deleted anytime.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
