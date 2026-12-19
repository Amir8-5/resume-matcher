"use client";

import { AlertCircle, Clock, FileText, Upload } from "lucide-react";
import { type ChangeEvent, type DragEvent, useId, useRef, useState } from "react";

import { PreviewBar } from "../preview-bar";
import styles from "../preview.module.css";
import {
  SAMPLE_UPLOAD_STATES,
  type UploadConstraints,
  type UploadViewState,
} from "./fixtures";

export type UploadScreenProps = {
  constraints: UploadConstraints;
  initialState?: UploadViewState;
};

const STATE_OPTIONS: readonly { kind: UploadViewState["kind"]; label: string }[] = [
  { kind: "idle", label: "Idle" },
  { kind: "uploading", label: "Uploading" },
  { kind: "wrong-type", label: "Wrong type" },
  { kind: "too-large", label: "Too large" },
  { kind: "rate-limited", label: "429 limit" },
];

function formatBytes(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatRetryMinutes(seconds: number): string {
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return minutes === 1 ? "1 minute" : `${minutes} minutes`;
}

function isSupportedFile(file: File, constraints: UploadConstraints): boolean {
  const lower = file.name.toLowerCase();
  const hasValidExt = constraints.acceptedExtensions.some((ext) => lower.endsWith(ext));
  const hasValidMime =
    file.type !== "" && constraints.acceptedMimeTypes.includes(file.type);
  return hasValidExt || hasValidMime;
}

export function UploadScreen({
  constraints,
  initialState = SAMPLE_UPLOAD_STATES.idle,
}: UploadScreenProps) {
  const [state, setState] = useState<UploadViewState>(initialState);
  const [dragging, setDragging] = useState(false);
  const inputId = useId();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const disabled = state.kind === "rate-limited";
  const maxMb = Math.round(constraints.maxBytes / (1024 * 1024));
  const acceptAttr = [...constraints.acceptedExtensions, ...constraints.acceptedMimeTypes].join(
    ",",
  );

  function handleFile(file: File | undefined) {
    if (!file || disabled) return;
    if (!isSupportedFile(file, constraints)) {
      setState({ kind: "wrong-type", fileName: file.name });
      return;
    }
    if (file.size > constraints.maxBytes) {
      setState({ kind: "too-large", fileName: file.name, fileSizeBytes: file.size });
      return;
    }
    setState({ kind: "uploading", fileName: file.name, fileSizeBytes: file.size });
  }

  function onInputChange(event: ChangeEvent<HTMLInputElement>) {
    handleFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function onDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (!disabled) setDragging(true);
  }

  function onDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    handleFile(event.dataTransfer.files?.[0]);
  }

  return (
    <main id="main-content" className={styles.narrowPage}>
      <PreviewBar
        current="/preview/upload"
        controls={
          <>
            <span className={styles.stateSwitchLabel}>State:</span>
            {STATE_OPTIONS.map((option) => (
              <button
                key={option.kind}
                type="button"
                aria-pressed={state.kind === option.kind}
                onClick={() => setState(SAMPLE_UPLOAD_STATES[option.kind])}
                className={
                  state.kind === option.kind
                    ? `${styles.stateButton} ${styles.stateButtonActive}`
                    : styles.stateButton
                }
              >
                {option.label}
              </button>
            ))}
          </>
        }
      />

      <header className={styles.header}>
        <h1>Upload your resume</h1>
        <p className={styles.lead}>
          We pull out your bullets and experience level so you can review and edit them before
          matching against Canadian postings.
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
              the {maxMb} MB limit.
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
              Too many uploads, try again in {formatRetryMinutes(state.retryAfterSeconds)}.
            </p>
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
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={() => setState({ kind: "idle" })}
              >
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
            className={[
              styles.dropzone,
              dragging ? styles.dropzoneActive : "",
              disabled ? styles.dropzoneDisabled : "",
            ]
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
              accept={acceptAttr}
              disabled={disabled}
              onChange={onInputChange}
              className={styles.fileInput}
            />
            <label htmlFor={inputId} className="sr-only">
              Resume file (PDF or DOCX)
            </label>
            <button
              type="button"
              disabled={disabled}
              className={styles.primaryButton}
              onClick={() => fileInputRef.current?.click()}
            >
              Choose PDF or DOCX
            </button>
            <p className={styles.constraintsRow}>
              PDF or DOCX · Up to {maxMb} MB · Max {constraints.maxPages} pages
            </p>
          </div>
        )}

        <section className={styles.uploadNotes} aria-label="What happens next">
          <div>
            <h2 className={styles.uploadNoteTitle}>Review before matching</h2>
            <p className={styles.uploadNoteBody}>
              You can edit parsed bullets and adjust your detected seniority level before searching.
            </p>
          </div>
          <div>
            <h2 className={styles.uploadNoteTitle}>3-page limit</h2>
            <p className={styles.uploadNoteBody}>
              Focused resumes produce cleaner requirement matches and fewer noisy signals.
            </p>
          </div>
          <div>
            <h2 className={styles.uploadNoteTitle}>No account required</h2>
            <p className={styles.uploadNoteBody}>
              Upload a file, inspect your matches, and open postings directly on company boards.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
