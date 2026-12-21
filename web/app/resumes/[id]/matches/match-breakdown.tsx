"use client";

import { AlertCircle, Loader2, MinusCircle } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";

import {
  type EvidenceBullet,
  extractApiError,
  type MatchDetail,
  type RequirementKind,
  SECTION_META,
} from "@/lib/resume-types";

import styles from "../../resume-flow.module.css";

const REASON_LABEL: Record<MatchDetail["not_assessed"][number]["reason"], string> = {
  degree: "Degree",
  years: "Years of experience",
  travel: "Travel",
};

/** "A, B or C" */
function joinOr(names: string[]): string {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}`;
}

type LoadState =
  | { status: "loading" }
  | { status: "ready"; detail: MatchDetail }
  | { status: "error"; message: string };

export type MatchBreakdownProps = {
  resumeId: string;
  jobId: number;
  onExpired: () => void;
  onNotReady: () => void;
};

function PriorityTag({ kind }: { kind: RequirementKind }) {
  return (
    <span
      className={`${styles.priorityTag} ${kind === "must" ? styles.priorityMust : styles.priorityNice}`}
    >
      {kind === "must" ? "Must-have" : "Nice-to-have"}
    </span>
  );
}

function Section({
  title,
  count,
  note,
  children,
}: {
  title: string;
  count: number;
  note?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.detailSection} aria-label={title}>
      <div className={styles.detailSectionHeading}>
        <h3>{title}</h3>
        <span className={styles.sectionCount}>{count}</span>
      </div>
      {note && <p className={styles.sectionNote}>{note}</p>}
      {children}
    </section>
  );
}

function PairCard({
  requirement,
  kind,
  shows,
  label,
  bullet,
  note,
}: {
  requirement: string;
  kind: RequirementKind;
  shows?: string[];
  label: string;
  bullet: EvidenceBullet;
  note?: string;
}) {
  const source = [SECTION_META[bullet.section].label, bullet.entry].filter(Boolean).join(" · ");
  return (
    <li className={styles.pairCard}>
      <div className={styles.pairRequirementRow}>
        <div>
          <span className={styles.pairLabel}>Posting asks for</span>
          <p className={styles.pairRequirement}>{requirement}</p>
        </div>
        <PriorityTag kind={kind} />
      </div>
      <div className={styles.pairBulletBox}>
        {shows && <p className={styles.pairShows}>Your resume shows {shows.join(", ")}</p>}
        <span className={styles.pairLabel}>
          {label} {source}
        </span>
        <p className={styles.pairBullet}>{bullet.text}</p>
      </div>
      {note && <p className={styles.sectionNote}>{note}</p>}
    </li>
  );
}

export function MatchBreakdownView({ detail }: { detail: MatchDetail }) {
  const { matched, possible, gaps, unclear, not_assessed: notAssessed } = detail;
  const others = unclear.length + notAssessed.length;

  if (matched.length + possible.length + gaps.length + others === 0) {
    return (
      <p className={styles.sectionNote}>
        We couldn&apos;t find a list of requirements in this posting. Read the original to compare.
      </p>
    );
  }

  return (
    <>
      <Section title="Matched skills" count={matched.length}>
        {matched.length === 0 ? (
          <p className={styles.sectionNote}>
            None of the skills this posting names appear in your resume.
          </p>
        ) : (
          <ul className={styles.pairList}>
            {matched.map((item, index) => (
              <PairCard
                key={index}
                requirement={item.requirement}
                kind={item.kind}
                shows={item.skills}
                label="For example, in"
                bullet={item.bullet}
                note={
                  item.years_not_checked
                    ? "This also asks for years of experience, which we don't check yet."
                    : undefined
                }
              />
            ))}
          </ul>
        )}
      </Section>

      <Section title="Gaps" count={gaps.length}>
        {gaps.length === 0 ? (
          <p className={styles.sectionNote}>No missing skills found in this posting.</p>
        ) : (
          <ul className={styles.gapList}>
            {gaps.map((gap, index) => (
              <li key={index} className={styles.gapCard}>
                <div className={styles.gapTop}>
                  <p className={styles.gapSummary}>
                    <MinusCircle
                      size={16}
                      strokeWidth={1.75}
                      className={styles.gapIcon}
                      aria-hidden="true"
                    />
                    No evidence of {joinOr(gap.skills)}
                  </p>
                  <PriorityTag kind={gap.kind} />
                </div>
                <p className={styles.gapRequirement}>{gap.requirement}</p>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {possible.length > 0 && (
        <Section
          title="Possible matches"
          count={possible.length}
          note="Your bullet sounds similar to these requirements. Check them yourself; they aren't counted."
        >
          <ul className={styles.pairList}>
            {possible.map((item, index) => (
              <PairCard
                key={index}
                requirement={item.requirement}
                kind={item.kind}
                label="Closest bullet, in"
                bullet={item.bullet}
              />
            ))}
          </ul>
        </Section>
      )}

      {others > 0 && (
        <details className={styles.otherRequirements}>
          <summary>Other requirements we couldn&apos;t judge ({others})</summary>
          <ul className={styles.gapList}>
            {unclear.map((item, index) => (
              <li key={`unclear-${index}`} className={styles.gapCard}>
                <p className={styles.gapRequirement}>{item.requirement}</p>
              </li>
            ))}
            {notAssessed.map((item, index) => (
              <li key={`not-assessed-${index}`} className={styles.gapCard}>
                <span className={styles.pairLabel}>
                  {REASON_LABEL[item.reason]} · not checked yet
                </span>
                <p className={styles.gapRequirement}>{item.requirement}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

/** Loads one job's breakdown. Give it a `key` per job so nothing carries over. */
export function MatchBreakdown({ resumeId, jobId, onExpired, onNotReady }: MatchBreakdownProps) {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch(
          `/api/resumes/${encodeURIComponent(resumeId)}/matches/${jobId}`,
          { cache: "no-store", signal: controller.signal },
        );
        const payload: unknown = await response.json().catch(() => null);
        if (controller.signal.aborted) return;
        if (response.ok && payload && typeof payload === "object" && "matched" in payload) {
          setState({ status: "ready", detail: payload as MatchDetail });
          return;
        }
        const error = extractApiError(payload, "Couldn't load the breakdown. Try again.");
        if (response.status === 404 && error.code === "not_found") onExpired();
        else if (response.status === 409) onNotReady();
        else setState({ status: "error", message: error.message });
      } catch {
        if (controller.signal.aborted) return;
        setState({
          status: "error",
          message: "Couldn't reach the match service. Try again in a moment.",
        });
      }
    }

    void load();
    return () => controller.abort();
  }, [attempt, jobId, onExpired, onNotReady, resumeId]);

  if (state.status === "loading") {
    return (
      <p role="status" className={styles.sectionNote}>
        <Loader2
          size={14}
          strokeWidth={1.75}
          className={styles.spinner}
          aria-hidden="true"
          style={{ display: "inline", verticalAlign: "-2px", marginRight: "0.375rem" }}
        />
        Comparing your resume with this posting…
      </p>
    );
  }

  if (state.status === "error") {
    return (
      <div role="alert" className={styles.alert}>
        <AlertCircle
          size={18}
          strokeWidth={1.75}
          className={styles.alertIcon}
          aria-hidden="true"
        />
        <div>
          <p>{state.message}</p>
          <button
            type="button"
            className={styles.ghostButton}
            onClick={() => {
              setState({ status: "loading" });
              setAttempt((n) => n + 1);
            }}
            style={{ marginTop: "var(--space-2)", paddingLeft: 0 }}
          >
            Try again
          </button>
        </div>
      </div>
    );
  }

  return <MatchBreakdownView detail={state.detail} />;
}
