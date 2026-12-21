"use client";

import { AlertCircle, ArrowRight, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import {
  type BulletInput,
  extractApiError,
  formatExpiry,
  groupBulletsBySection,
  type Level,
  LEVEL_OPTIONS,
  levelLabel,
  MAX_BULLET_CHARS,
  MAX_BULLETS,
  MAX_ENTRY_CHARS,
  type Resume,
  type ResumeSectionKind,
  SECTION_META,
  SECTION_ORDER,
  toBulletInputs,
} from "@/lib/resume-types";

import styles from "../resume-flow.module.css";

export type ReviewFlowProps = {
  resumeId: string;
  initialResume: Resume | null;
  initialError?: string | null;
  pollIntervalMs?: number;
};

const MAX_POLL_FAILURES = 3;

function needsPolling(resume: Resume | null): boolean {
  if (!resume) return false;
  return resume.status === "queued" || resume.status === "parsing" || resume.status === "embedding";
}

function isResumePayload(payload: unknown): payload is Resume {
  return (
    payload !== null &&
    typeof payload === "object" &&
    "id" in payload &&
    "status" in payload &&
    "bullets" in payload &&
    Array.isArray((payload as Resume).bullets)
  );
}

export function ReviewFlow({
  resumeId,
  initialResume,
  initialError = null,
  pollIntervalMs = 1200,
}: ReviewFlowProps) {
  const router = useRouter();
  const [resume, setResume] = useState<Resume | null>(initialResume);
  const [error, setError] = useState<string | null>(initialError);
  const [expired, setExpired] = useState(false);
  const [saving, setSaving] = useState(false);
  const [reloading, setReloading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [pollNonce, setPollNonce] = useState(0);
  // The level being saved, shown as selected until the server answers.
  const [pendingLevel, setPendingLevel] = useState<Level | null>(null);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [draftText, setDraftText] = useState("");
  const [draftEntry, setDraftEntry] = useState("");

  const [adding, setAdding] = useState(false);
  const [addSection, setAddSection] = useState<ResumeSectionKind>("experience");
  const [addText, setAddText] = useState("");
  const [addEntry, setAddEntry] = useState("");

  // Monotonic sequence bumped on every user mutation so any in-flight poll or
  // refresh started earlier cannot overwrite newer state.
  const mutationSeqRef = useRef(0);
  const editTextareaRef = useRef<HTMLTextAreaElement>(null);
  const addFormRef = useRef<HTMLFormElement>(null);
  const addTextareaRef = useRef<HTMLTextAreaElement>(null);
  const confirmDeleteBtnRef = useRef<HTMLButtonElement>(null);

  const encodedId = encodeURIComponent(resumeId);
  const shouldPoll = !expired && !saving && !deleting && needsPolling(resume);

  useEffect(() => {
    if (editingId !== null) {
      editTextareaRef.current?.focus();
    }
  }, [editingId]);

  useEffect(() => {
    if (adding) {
      addFormRef.current?.scrollIntoView?.({ block: "nearest" });
      addTextareaRef.current?.focus();
    }
  }, [adding, addSection]);

  useEffect(() => {
    if (confirmDelete) {
      confirmDeleteBtnRef.current?.focus();
    }
  }, [confirmDelete]);

  useEffect(() => {
    if (!shouldPoll) return;

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let controller: AbortController | null = null;
    let consecutiveFailures = 0;

    async function pollOnce() {
      const seqAtStart = mutationSeqRef.current;
      controller = new AbortController();
      try {
        const response = await fetch(`/api/resumes/${encodedId}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        let payload: unknown = null;
        try {
          payload = await response.json();
        } catch {
          payload = null;
        }
        if (cancelled || seqAtStart !== mutationSeqRef.current) return;

        if (response.status === 404) {
          setExpired(true);
          return;
        }
        if (response.ok && isResumePayload(payload)) {
          consecutiveFailures = 0;
          setResume(payload);
          setError(null);
          if (needsPolling(payload)) {
            timer = setTimeout(() => void pollOnce(), pollIntervalMs);
          }
          return;
        }

        consecutiveFailures += 1;
        const apiErr = extractApiError(payload, "Couldn't refresh resume status.");
        if (consecutiveFailures >= MAX_POLL_FAILURES) {
          setError(apiErr.message);
          return;
        }
        timer = setTimeout(() => void pollOnce(), pollIntervalMs);
      } catch (err) {
        if (
          cancelled ||
          seqAtStart !== mutationSeqRef.current ||
          (err as { name?: string })?.name === "AbortError"
        ) {
          return;
        }
        consecutiveFailures += 1;
        if (consecutiveFailures >= MAX_POLL_FAILURES) {
          setError("Lost connection while reading your resume. Check status again to retry.");
          return;
        }
        timer = setTimeout(() => void pollOnce(), pollIntervalMs);
      }
    }

    timer = setTimeout(() => void pollOnce(), pollIntervalMs);

    return () => {
      cancelled = true;
      if (timer !== null) clearTimeout(timer);
      controller?.abort();
    };
  }, [encodedId, pollIntervalMs, pollNonce, shouldPoll]);

  async function refreshResume(options: { keepError?: boolean } = {}) {
    const seqAtStart = mutationSeqRef.current;
    setReloading(true);
    if (!options.keepError) {
      setError(null);
    }
    try {
      const response = await fetch(`/api/resumes/${encodedId}`, {
        cache: "no-store",
      });
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      if (seqAtStart !== mutationSeqRef.current) return;

      if (response.status === 404) {
        setExpired(true);
        return;
      }
      if (response.ok && isResumePayload(payload)) {
        setResume(payload);
        if (editingId !== null && !payload.bullets.some((b) => b.id === editingId)) {
          cancelEdit();
        }
        if (needsPolling(payload)) {
          setPollNonce((n) => n + 1);
        }
        return;
      }
      if (!options.keepError) {
        setError(extractApiError(payload, "Couldn't load your resume. Try again.").message);
      }
    } catch {
      if (!options.keepError) {
        setError("Couldn't reach the resume service. Try again in a moment.");
      }
    } finally {
      setReloading(false);
    }
  }

  async function patchResume(path: "bullets" | "level", body: object): Promise<boolean> {
    if (saving || deleting) return false;
    mutationSeqRef.current += 1;
    setSaving(true);
    setError(null);
    try {
      const response = await fetch(`/api/resumes/${encodedId}/${path}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      if (response.status === 404) {
        setExpired(true);
        return false;
      }
      if (response.ok && isResumePayload(payload)) {
        setResume(payload);
        if (needsPolling(payload)) {
          setPollNonce((n) => n + 1);
        }
        return true;
      }
      if (response.ok) {
        setError("The server returned an unexpected response. Refresh to see the latest version.");
        return false;
      }
      const apiErr = extractApiError(payload, "Couldn't save your changes.");
      setError(apiErr.message);
      if (response.status === 409) {
        void refreshResume({ keepError: true });
      }
      return false;
    } catch {
      setError("Couldn't reach the resume service to save your changes. Try again.");
      return false;
    } finally {
      setSaving(false);
    }
  }

  function commitBullets(nextBullets: BulletInput[]): Promise<boolean> {
    return patchResume("bullets", { bullets: nextBullets });
  }

  async function chooseLevel(level: Level | null) {
    if (saving || deleting) return;
    setPendingLevel(level ?? resume?.detected_level ?? null);
    await patchResume("level", { level });
    setPendingLevel(null);
  }

  function startEdit(bulletId: number, currentText: string, currentEntry: string | null) {
    setAdding(false);
    setEditingId(bulletId);
    setDraftText(currentText);
    setDraftEntry(currentEntry ?? "");
    setError(null);
  }

  function cancelEdit() {
    setEditingId(null);
    setDraftText("");
    setDraftEntry("");
  }

  async function saveEdit(bulletId: number) {
    if (!resume || saving || deleting) return;
    const trimmedText = draftText.trim();
    if (!trimmedText) return;
    const trimmedEntry = draftEntry.trim();
    const next = toBulletInputs(resume.bullets).map((bullet) =>
      bullet.id === bulletId
        ? { ...bullet, text: trimmedText, entry: trimmedEntry || null }
        : bullet,
    );
    const ok = await commitBullets(next);
    if (ok) {
      cancelEdit();
    }
  }

  async function handleDeleteBullet(bulletId: number) {
    if (!resume || saving || deleting) return;
    if (editingId === bulletId) cancelEdit();
    const next = toBulletInputs(resume.bullets).filter((bullet) => bullet.id !== bulletId);
    await commitBullets(next);
  }

  function openAddForm(section: ResumeSectionKind) {
    cancelEdit();
    setAddSection(section);
    setAddText("");
    setAddEntry("");
    setAdding(true);
    setError(null);
  }

  function cancelAdd() {
    setAdding(false);
    setAddText("");
    setAddEntry("");
  }

  async function saveNewBullet() {
    if (!resume || saving || deleting) return;
    const trimmedText = addText.trim();
    if (!trimmedText) return;
    const trimmedEntry = addEntry.trim();
    const next: BulletInput[] = [
      ...toBulletInputs(resume.bullets),
      {
        id: null,
        section: addSection,
        text: trimmedText,
        entry: trimmedEntry || null,
      },
    ];
    const ok = await commitBullets(next);
    if (ok) {
      cancelAdd();
    }
  }

  async function handleDeleteResume() {
    if (saving || deleting) return;
    mutationSeqRef.current += 1;
    setDeleting(true);
    setError(null);
    try {
      const response = await fetch(`/api/resumes/${encodedId}`, {
        method: "DELETE",
      });
      if (response.ok || response.status === 404) {
        setConfirmDelete(false);
        setExpired(true);
        router.push("/upload");
        return;
      }
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      setError(extractApiError(payload, "Couldn't delete your resume. Try again.").message);
      setConfirmDelete(false);
    } catch {
      setError("Couldn't reach the resume service. Try again in a moment.");
      setConfirmDelete(false);
    } finally {
      setDeleting(false);
    }
  }

  if (expired) {
    return (
      <div className={styles.notFoundCard}>
        <h1>Resume expired</h1>
        <p>
          This resume has expired or was deleted. Upload your resume again to review bullets and
          find matches.
        </p>
        <Link href="/upload" className={styles.primaryButton}>
          Upload your resume
        </Link>
      </div>
    );
  }

  if (!resume) {
    return (
      <div className={styles.notFoundCard}>
        <h1>Couldn&apos;t load your resume</h1>
        <p>{error ?? "The resume service isn't responding right now."}</p>
        <div className={styles.bulletEditActions}>
          <button
            type="button"
            className={styles.primaryButton}
            disabled={reloading}
            onClick={() => void refreshResume()}
          >
            {reloading ? "Retrying…" : "Try again"}
          </button>
          <Link href="/upload" className={styles.secondaryButton}>
            Upload a new file
          </Link>
        </div>
      </div>
    );
  }

  if (resume.status === "queued" || resume.status === "parsing") {
    return (
      <>
        <header className={styles.header}>
          <h1>Review your resume</h1>
          <p className={styles.lead}>
            Parsing your sections and bullets so you can check everything before matching.
          </p>
        </header>

        {error && (
          <div role="alert" className={styles.alert} style={{ marginBottom: "var(--space-6)" }}>
            <AlertCircle
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <div>
              <p>{error}</p>
              <button
                type="button"
                className={styles.ghostButton}
                disabled={reloading}
                onClick={() => void refreshResume()}
                style={{ marginTop: "var(--space-2)", paddingLeft: 0 }}
              >
                {reloading ? "Checking…" : "Check status again"}
              </button>
            </div>
          </div>
        )}

        <section className={styles.readingCard} aria-label="Resume parsing status">
          <div className={styles.readingStatus} role="status">
            <Loader2 size={20} strokeWidth={1.75} className={styles.spinner} aria-hidden="true" />
            <div>
              <p className={styles.readingTitle}>Reading your resume…</p>
              <p className={styles.readingSubtitle}>
                {resume.status === "queued"
                  ? "Waiting for a worker to pick up your upload."
                  : "Extracting sections and bullets from your file."}
              </p>
            </div>
          </div>
          <div className={styles.skeletonLines} aria-hidden="true">
            <div className={styles.skeletonLine} style={{ width: "36%" }} />
            <div className={styles.skeletonLine} style={{ width: "92%" }} />
            <div className={styles.skeletonLine} style={{ width: "84%" }} />
            <div className={styles.skeletonLine} style={{ width: "68%" }} />
          </div>
        </section>
      </>
    );
  }

  if (resume.status === "failed") {
    return (
      <div className={styles.notFoundCard}>
        <h1>We couldn&apos;t read this resume</h1>
        <p>{resume.error ?? "Something went wrong while parsing your file. Try uploading again."}</p>
        <Link href="/upload" className={styles.primaryButton}>
          Upload another resume
        </Link>
      </div>
    );
  }

  const sections = groupBulletsBySection(resume.bullets);
  const totalBullets = resume.bullets.length;
  const embeddedCount = resume.bullets.filter((bullet) => bullet.embedded).length;
  const selectedLevel = pendingLevel ?? resume.level;
  const detectedLevel = resume.detected_level;
  const expiryLabel = formatExpiry(resume.expires_in);
  const atBulletLimit = totalBullets >= MAX_BULLETS;
  const canMatch = resume.status === "ready" && embeddedCount > 0 && !saving && !deleting;

  return (
    <>
      <header className={styles.header}>
        <h1>Review your resume</h1>
        <p className={styles.reviewHeaderMeta}>
          {[
            `${totalBullets} ${totalBullets === 1 ? "bullet" : "bullets"}`,
            `${embeddedCount} used for matching`,
            expiryLabel,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </header>

      <div className={styles.reviewStack}>
        {resume.status === "embedding" && (
          <div role="status" className={styles.statusBanner}>
            <Loader2 size={18} strokeWidth={1.75} className={styles.spinner} aria-hidden="true" />
            <p>Updating embeddings for your edits…</p>
          </div>
        )}

        {error && (
          <div role="alert" className={styles.alert}>
            <AlertCircle
              size={18}
              strokeWidth={1.75}
              className={styles.alertIcon}
              aria-hidden="true"
            />
            <div>
              <p>{error}</p>
              {needsPolling(resume) && (
                <button
                  type="button"
                  className={styles.ghostButton}
                  disabled={reloading}
                  onClick={() => void refreshResume()}
                  style={{ marginTop: "var(--space-2)", paddingLeft: 0 }}
                >
                  {reloading ? "Checking…" : "Check status again"}
                </button>
              )}
            </div>
          </div>
        )}

        <section className={styles.levelCard} aria-label="Your level">
          <div className={styles.levelTop}>
            <p>
              {detectedLevel ? (
                <>
                  We read you as <strong>{levelLabel(detectedLevel)}</strong>
                  {resume.level_note && ` (${resume.level_note})`}.
                </>
              ) : (
                "We couldn't tell your level from the dates in this resume. Pick the closest one."
              )}
            </p>
            {detectedLevel && selectedLevel !== detectedLevel && (
              <button
                type="button"
                className={styles.ghostButton}
                disabled={saving || deleting}
                onClick={() => void chooseLevel(null)}
              >
                Reset to {levelLabel(detectedLevel)}
              </button>
            )}
          </div>
          <fieldset className={styles.levelGroup} aria-busy={pendingLevel !== null}>
            <legend className={styles.levelLegend}>Rank jobs for this level first</legend>
            <div className={styles.levelPills}>
              {LEVEL_OPTIONS.map((option) => (
                <div key={option.value} className={styles.levelOption}>
                  {/* Not disabled while saving: that would drop keyboard focus. */}
                  <input
                    id={`level-${option.value}`}
                    type="radio"
                    name="level"
                    value={option.value}
                    checked={selectedLevel === option.value}
                    onChange={() => void chooseLevel(option.value)}
                    className={styles.levelRadio}
                  />
                  <label htmlFor={`level-${option.value}`} className={styles.levelLabel}>
                    {option.label}
                  </label>
                </div>
              ))}
            </div>
          </fieldset>
        </section>

        {sections.length === 0 ? (
          <div className={styles.notFoundCard}>
            <h2>No bullets found</h2>
            <p>
              We couldn&apos;t find any bullets in this file. Add bullets below (Experience,
              Projects, or Skills) or upload a different resume.
            </p>
          </div>
        ) : (
          sections.map((section) => (
            <section
              key={section.kind}
              className={styles.sectionCard}
              aria-labelledby={`section-${section.kind}`}
            >
              <div className={styles.sectionHeader}>
                <div className={styles.sectionHeadingGroup}>
                  <h2 id={`section-${section.kind}`} className={styles.sectionTitle}>
                    {section.label}
                  </h2>
                  <span
                    className={
                      section.embedded
                        ? `${styles.sectionBadge} ${styles.sectionBadgeMatched}`
                        : `${styles.sectionBadge} ${styles.sectionBadgeContext}`
                    }
                  >
                    {section.embedded ? "Used for matching" : "Context only"}
                  </span>
                </div>
                <div className={styles.sectionHeaderMeta}>
                  <span className={styles.sectionCount}>
                    {section.bullets.length}{" "}
                    {section.bullets.length === 1 ? "bullet" : "bullets"}
                  </span>
                  <button
                    type="button"
                    className={styles.ghostButton}
                    disabled={saving || deleting || atBulletLimit}
                    onClick={() => openAddForm(section.kind)}
                    aria-label={`Add bullet to ${section.label}`}
                  >
                    <Plus size={14} strokeWidth={1.75} aria-hidden="true" />
                    Add
                  </button>
                </div>
              </div>

              <ul className={styles.bulletList}>
                {section.bullets.map((bullet, index) => {
                  const isEditing = editingId === bullet.id;
                  const textInputId = `edit-bullet-${bullet.id}`;
                  const entryInputId = `edit-entry-${bullet.id}`;
                  return (
                    <li key={bullet.id} className={styles.bulletItem}>
                      {isEditing ? (
                        <form
                          className={styles.bulletEditForm}
                          onSubmit={(event) => {
                            event.preventDefault();
                            void saveEdit(bullet.id);
                          }}
                        >
                          <div>
                            <label htmlFor={entryInputId} className={styles.bulletFieldLabel}>
                              Role, project, or context (optional)
                            </label>
                            <input
                              id={entryInputId}
                              type="text"
                              disabled={saving}
                              value={draftEntry}
                              maxLength={MAX_ENTRY_CHARS}
                              onChange={(event) => setDraftEntry(event.target.value)}
                              placeholder="e.g. Acme Corp · Backend Intern"
                              className={styles.bulletInput}
                            />
                          </div>
                          <div>
                            <label htmlFor={textInputId} className={styles.bulletFieldLabel}>
                              Bullet text
                            </label>
                            <textarea
                              ref={editTextareaRef}
                              id={textInputId}
                              disabled={saving}
                              value={draftText}
                              maxLength={MAX_BULLET_CHARS}
                              onChange={(event) => setDraftText(event.target.value)}
                              className={styles.bulletTextarea}
                              rows={3}
                            />
                          </div>
                          <div className={styles.bulletEditFooter}>
                            <div className={styles.bulletEditActions}>
                              <button
                                type="submit"
                                disabled={saving || draftText.trim().length === 0}
                                className={styles.primaryButton}
                              >
                                {saving ? "Saving…" : "Save"}
                              </button>
                              <button
                                type="button"
                                disabled={saving}
                                onClick={cancelEdit}
                                className={styles.secondaryButton}
                              >
                                Cancel
                              </button>
                            </div>
                            <span className={styles.charCount}>
                              {draftText.length} / {MAX_BULLET_CHARS}
                            </span>
                          </div>
                        </form>
                      ) : (
                        <div className={styles.bulletView}>
                          <div className={styles.bulletTextWrap}>
                            {bullet.entry && <p className={styles.bulletEntry}>{bullet.entry}</p>}
                            <p className={styles.bulletText}>{bullet.text}</p>
                            {bullet.edited && (
                              <div className={styles.bulletMeta}>
                                <span className={styles.editedTag}>Edited</span>
                              </div>
                            )}
                          </div>
                          <div className={styles.bulletActions}>
                            <button
                              type="button"
                              disabled={saving || deleting}
                              onClick={() => startEdit(bullet.id, bullet.text, bullet.entry)}
                              className={styles.ghostButton}
                              aria-label={`Edit ${section.label} bullet ${index + 1}`}
                            >
                              <Pencil size={14} strokeWidth={1.75} aria-hidden="true" />
                              Edit
                            </button>
                            <button
                              type="button"
                              disabled={saving || deleting}
                              onClick={() => void handleDeleteBullet(bullet.id)}
                              className={styles.dangerGhostButton}
                              aria-label={`Delete ${section.label} bullet ${index + 1}`}
                            >
                              <Trash2 size={14} strokeWidth={1.75} aria-hidden="true" />
                              Delete
                            </button>
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
        )}

        {adding ? (
          <form
            ref={addFormRef}
            className={styles.addBulletCard}
            aria-label="Add a bullet"
            onSubmit={(event) => {
              event.preventDefault();
              void saveNewBullet();
            }}
          >
            <div className={styles.addBulletRow}>
              <div>
                <label htmlFor="new-bullet-section" className={styles.bulletFieldLabel}>
                  Section
                </label>
                <select
                  id="new-bullet-section"
                  disabled={saving}
                  value={addSection}
                  onChange={(event) => setAddSection(event.target.value as ResumeSectionKind)}
                  className={styles.bulletSelect}
                >
                  {SECTION_ORDER.map((kind) => (
                    <option key={kind} value={kind}>
                      {SECTION_META[kind].label}
                      {SECTION_META[kind].embedded ? "" : " (context only)"}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="new-bullet-entry" className={styles.bulletFieldLabel}>
                  Role, project, or context (optional)
                </label>
                <input
                  id="new-bullet-entry"
                  type="text"
                  disabled={saving}
                  value={addEntry}
                  maxLength={MAX_ENTRY_CHARS}
                  onChange={(event) => setAddEntry(event.target.value)}
                  placeholder="e.g. Personal project · Distributed queue"
                  className={styles.bulletInput}
                />
              </div>
            </div>
            <div>
              <label htmlFor="new-bullet-text" className={styles.bulletFieldLabel}>
                New bullet
              </label>
              <textarea
                ref={addTextareaRef}
                id="new-bullet-text"
                disabled={saving}
                value={addText}
                maxLength={MAX_BULLET_CHARS}
                onChange={(event) => setAddText(event.target.value)}
                placeholder="Describe a concrete outcome, tool, or skill…"
                className={styles.bulletTextarea}
                rows={3}
              />
            </div>
            <div className={styles.bulletEditFooter}>
              <div className={styles.bulletEditActions}>
                <button
                  type="submit"
                  disabled={saving || addText.trim().length === 0}
                  className={styles.primaryButton}
                >
                  {saving ? "Adding…" : "Add bullet"}
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={cancelAdd}
                  className={styles.secondaryButton}
                >
                  Cancel
                </button>
              </div>
              <span className={styles.charCount}>
                {addText.length} / {MAX_BULLET_CHARS}
              </span>
            </div>
          </form>
        ) : (
          <div className={styles.addBulletTriggerRow}>
            <button
              type="button"
              className={styles.secondaryButton}
              disabled={saving || deleting || atBulletLimit}
              onClick={() => openAddForm("experience")}
            >
              <Plus size={16} strokeWidth={1.75} aria-hidden="true" />
              Add bullet
            </button>
            {atBulletLimit && (
              <span className={styles.charCount}>Maximum {MAX_BULLETS} bullets reached.</span>
            )}
          </div>
        )}

        <div className={styles.reviewFooter}>
          <p className={styles.reviewFooterSummary}>
            {embeddedCount === 0
              ? "Add at least one Experience, Projects, or Skills bullet to find matches."
              : `${embeddedCount} ${embeddedCount === 1 ? "bullet" : "bullets"} ready to match across ${sections.length} ${sections.length === 1 ? "section" : "sections"}`}
          </p>
          {canMatch ? (
            <Link href={`/resumes/${encodedId}/matches`} className={styles.primaryButton}>
              Find matches
              <ArrowRight size={17} strokeWidth={1.75} aria-hidden="true" />
            </Link>
          ) : (
            <button type="button" className={styles.primaryButton} disabled>
              {resume.status === "embedding" ? "Updating embeddings…" : "Find matches"}
              <ArrowRight size={17} strokeWidth={1.75} aria-hidden="true" />
            </button>
          )}
        </div>

        <div className={styles.retentionBar}>
          <span>{expiryLabel ?? "Stored temporarily in memory for one hour."}</span>
          {confirmDelete ? (
            <div className={styles.confirmRow}>
              <span>Remove this resume now?</span>
              <button
                ref={confirmDeleteBtnRef}
                type="button"
                className={styles.dangerButton}
                disabled={saving || deleting}
                onClick={() => void handleDeleteResume()}
              >
                {deleting ? "Deleting…" : "Confirm delete"}
              </button>
              <button
                type="button"
                className={styles.secondaryButton}
                disabled={deleting}
                onClick={() => setConfirmDelete(false)}
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              className={styles.dangerGhostButton}
              disabled={saving || deleting}
              onClick={() => setConfirmDelete(true)}
            >
              <Trash2 size={14} strokeWidth={1.75} aria-hidden="true" />
              Delete resume
            </button>
          )}
        </div>
      </div>
    </>
  );
}
