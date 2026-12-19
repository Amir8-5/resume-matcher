"use client";

import { ArrowRight, Check, Loader2, Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PreviewBar } from "../preview-bar";
import styles from "../preview.module.css";
import {
  type ParsedResume,
  type ResumeSection,
  SENIORITY_OPTIONS,
  type SeniorityLevel,
  seniorityLabel,
} from "./fixtures";

export type ReviewMode = "ready" | "reading";

export type ReviewScreenProps = {
  resume: ParsedResume;
  initialMode?: ReviewMode;
};

export function ReviewScreen({ resume, initialMode = "ready" }: ReviewScreenProps) {
  const [mode, setMode] = useState<ReviewMode>(initialMode);
  const [selectedLevel, setSelectedLevel] = useState<SeniorityLevel>(
    resume.seniority.detectedLevel,
  );
  const [sections, setSections] = useState<ResumeSection[]>(resume.sections);
  const [editedIds, setEditedIds] = useState<Record<string, boolean>>({});
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const totalBullets = sections.reduce((sum, section) => sum + section.bullets.length, 0);
  const isOverridden = selectedLevel !== resume.seniority.detectedLevel;

  function startEdit(bulletId: string, currentText: string) {
    setEditingId(bulletId);
    setDraftText(currentText);
    setSubmitted(false);
  }

  function cancelEdit() {
    setEditingId(null);
    setDraftText("");
  }

  function saveEdit(sectionKind: ResumeSection["kind"], bulletId: string) {
    const trimmed = draftText.trim();
    if (!trimmed) return;
    setSections((prev) =>
      prev.map((section) =>
        section.kind !== sectionKind
          ? section
          : {
              ...section,
              bullets: section.bullets.map((bullet) =>
                bullet.id === bulletId ? { ...bullet, text: trimmed } : bullet,
              ),
            },
      ),
    );
    setEditedIds((prev) => ({ ...prev, [bulletId]: true }));
    setEditingId(null);
    setDraftText("");
  }

  return (
    <main id="main-content" className={styles.narrowPage}>
      <PreviewBar
        current="/preview/review"
        controls={
          <>
            <span className={styles.stateSwitchLabel}>State:</span>
            <button
              type="button"
              aria-pressed={mode === "ready"}
              onClick={() => setMode("ready")}
              className={
                mode === "ready"
                  ? `${styles.stateButton} ${styles.stateButtonActive}`
                  : styles.stateButton
              }
            >
              Ready
            </button>
            <button
              type="button"
              aria-pressed={mode === "reading"}
              onClick={() => setMode("reading")}
              className={
                mode === "reading"
                  ? `${styles.stateButton} ${styles.stateButtonActive}`
                  : styles.stateButton
              }
            >
              Reading…
            </button>
          </>
        }
      />

      <header className={styles.header}>
        <h1>Review your resume</h1>
        <p className={styles.reviewHeaderMeta}>
          {resume.fileName} · {resume.pageCount} {resume.pageCount === 1 ? "page" : "pages"} ·{" "}
          {totalBullets} bullets
        </p>
      </header>

      {mode === "reading" ? (
        <section className={styles.readingCard} aria-label="Resume parsing status">
          <div className={styles.readingStatus} role="status">
            <Loader2 size={20} strokeWidth={1.75} className={styles.spinner} aria-hidden="true" />
            <div>
              <p className={styles.readingTitle}>Reading your resume…</p>
              <p className={styles.readingSubtitle}>
                Extracting sections, bullets, and experience level from {resume.fileName}.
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
      ) : (
        <div className={styles.reviewStack}>
          <section className={styles.seniorityCard} aria-label="Seniority estimate">
            <div className={styles.seniorityTop}>
              <p className={styles.seniorityLine}>
                We read you as <strong>{seniorityLabel(resume.seniority.detectedLevel)}</strong> (
                {resume.seniority.summary}).
              </p>
              {isOverridden && (
                <button
                  type="button"
                  className={styles.seniorityReset}
                  onClick={() => {
                    setSelectedLevel(resume.seniority.detectedLevel);
                    setSubmitted(false);
                  }}
                >
                  Reset to {seniorityLabel(resume.seniority.detectedLevel)}
                </button>
              )}
            </div>

            <fieldset className={styles.levelGroup}>
              <legend className={styles.levelLegend}>
                Match against roles for this level
                {isOverridden ? ` (matching as ${seniorityLabel(selectedLevel)})` : ""}
              </legend>
              <div className={styles.levelPills}>
                {SENIORITY_OPTIONS.map((option) => {
                  const radioId = `seniority-${option.value}`;
                  return (
                    <div key={option.value} className={styles.levelOption}>
                      <input
                        id={radioId}
                        type="radio"
                        name="seniority"
                        value={option.value}
                        checked={selectedLevel === option.value}
                        onChange={() => {
                          setSelectedLevel(option.value);
                          setSubmitted(false);
                        }}
                        className={styles.levelRadio}
                      />
                      <label htmlFor={radioId} className={styles.levelLabel}>
                        {option.label}
                      </label>
                    </div>
                  );
                })}
              </div>
            </fieldset>
          </section>

          {sections.map((section) => (
            <section
              key={section.kind}
              className={styles.sectionCard}
              aria-labelledby={`section-${section.kind}`}
            >
              <div className={styles.sectionHeader}>
                <h2 id={`section-${section.kind}`} className={styles.sectionTitle}>
                  {section.label}
                </h2>
                <span className={styles.sectionCount}>
                  {section.bullets.length} {section.bullets.length === 1 ? "bullet" : "bullets"}
                </span>
              </div>
              <ul className={styles.bulletList}>
                {section.bullets.map((bullet, index) => {
                  const isEditing = editingId === bullet.id;
                  const inputId = `edit-bullet-${bullet.id}`;
                  return (
                    <li key={bullet.id} className={styles.bulletItem}>
                      {isEditing ? (
                        <form
                          className={styles.bulletEditForm}
                          onSubmit={(event) => {
                            event.preventDefault();
                            saveEdit(section.kind, bullet.id);
                          }}
                        >
                          <label htmlFor={inputId} className="sr-only">
                            Edit {section.label} bullet {index + 1}
                          </label>
                          <textarea
                            id={inputId}
                            value={draftText}
                            onChange={(event) => setDraftText(event.target.value)}
                            className={styles.bulletTextarea}
                            rows={3}
                          />
                          <div className={styles.bulletEditActions}>
                            <button
                              type="submit"
                              disabled={draftText.trim().length === 0}
                              className={styles.primaryButton}
                            >
                              Save
                            </button>
                            <button
                              type="button"
                              onClick={cancelEdit}
                              className={styles.secondaryButton}
                            >
                              Cancel
                            </button>
                          </div>
                        </form>
                      ) : (
                        <div className={styles.bulletView}>
                          <div className={styles.bulletTextWrap}>
                            <p className={styles.bulletText}>{bullet.text}</p>
                            {editedIds[bullet.id] && (
                              <span className={styles.editedTag}>Edited</span>
                            )}
                          </div>
                          <button
                            type="button"
                            onClick={() => startEdit(bullet.id, bullet.text)}
                            className={styles.ghostButton}
                            aria-label={`Edit ${section.label} bullet ${index + 1}`}
                          >
                            <Pencil size={14} strokeWidth={1.75} aria-hidden="true" />
                            Edit
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}

          {submitted && (
            <div role="status" className={`${styles.alert} ${styles.alertSuccess}`}>
              <Check
                size={18}
                strokeWidth={1.75}
                className={styles.alertIcon}
                aria-hidden="true"
              />
              <p>
                Ready to match {totalBullets} bullets as {seniorityLabel(selectedLevel)}.{" "}
                <Link href="/preview/matches" className={styles.alertLink}>
                  Open matches preview
                </Link>
                .
              </p>
            </div>
          )}

          <div className={styles.reviewFooter}>
            <p className={styles.reviewFooterSummary}>
              {totalBullets} bullets across {sections.length} sections · Matching as{" "}
              {seniorityLabel(selectedLevel)}
            </p>
            <button
              type="button"
              className={styles.primaryButton}
              onClick={() => setSubmitted(true)}
            >
              Find matches
              <ArrowRight size={17} strokeWidth={1.75} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
