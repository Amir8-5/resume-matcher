"use client";

import { AlertCircle, ArrowLeft, ArrowUpRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { formatPostedDate } from "@/lib/format";
import { LOCATION_MAX_LENGTH } from "@/lib/jobs-query";
import {
  type CompanyFilter,
  describeLevel,
  extractApiError,
  isWebUrl,
  type Level,
  levelLabel,
  type MatchItem,
  type MatchListResponse,
  postedAfterIsoDate,
  summarizeSkills,
} from "@/lib/resume-types";

import styles from "../../resume-flow.module.css";
import { MatchBreakdown } from "./match-breakdown";

type PostedWithinFilter = "any" | "7" | "14" | "30";

export type MatchesFlowProps = {
  resumeId: string;
  initialItems: MatchItem[];
  companies: CompanyFilter[];
  /** The level jobs are ranked for; null when unknown. */
  level?: Level | null;
  initialNotReady?: boolean;
  initialError?: string | null;
  debounceMs?: number;
};

type QueryTrigger = {
  version: number;
  immediate: boolean;
};

export function MatchesFlow({
  resumeId,
  initialItems,
  companies,
  level = null,
  initialNotReady = false,
  initialError = null,
  debounceMs = 250,
}: MatchesFlowProps) {
  const [items, setItems] = useState<MatchItem[]>(initialItems);
  const [company, setCompany] = useState("");
  const [location, setLocation] = useState("");
  const [postedWithin, setPostedWithin] = useState<PostedWithinFilter>("any");
  const [selectedId, setSelectedId] = useState<number | null>(initialItems[0]?.job_id ?? null);
  const [mobileShowDetail, setMobileShowDetail] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(initialError);
  const [notReady, setNotReady] = useState(initialNotReady);
  const [expired, setExpired] = useState(false);

  // Explicit user-driven version prevents unsolicited fetches under React 19
  // <StrictMode> double-effects and Next 16 <Activity> re-activation.
  const [trigger, setTrigger] = useState<QueryTrigger>({ version: 0, immediate: true });
  const completedVersionRef = useRef(0);
  const mobileBackRef = useRef<HTMLButtonElement>(null);

  const encodedId = encodeURIComponent(resumeId);
  const hasActiveFilters = company !== "" || location.trim() !== "" || postedWithin !== "any";

  useEffect(() => {
    if (mobileShowDetail) {
      mobileBackRef.current?.focus();
    }
  }, [mobileShowDetail, selectedId]);

  useEffect(() => {
    if (trigger.version <= completedVersionRef.current) return;
    if (expired || notReady) return;

    const targetVersion = trigger.version;
    const delay = trigger.immediate ? 0 : debounceMs;
    const controller = new AbortController();

    async function runFetch() {
      setLoading(true);
      setError(null);
      const params = new URLSearchParams();
      if (company) params.set("company", company);
      const trimmedLocation = location.trim();
      if (trimmedLocation) params.set("location", trimmedLocation);
      if (postedWithin !== "any") {
        params.set("posted_after", postedAfterIsoDate(Number(postedWithin)));
      }
      const qs = params.toString();
      const url = `/api/resumes/${encodedId}/matches${qs ? `?${qs}` : ""}`;

      try {
        const response = await fetch(url, {
          cache: "no-store",
          signal: controller.signal,
        });
        let payload: unknown = null;
        try {
          payload = await response.json();
        } catch {
          payload = null;
        }
        if (controller.signal.aborted) return;

        completedVersionRef.current = targetVersion;

        if (response.status === 404) {
          setExpired(true);
          return;
        }
        if (response.status === 409) {
          setNotReady(true);
          return;
        }
        if (response.ok && payload && typeof payload === "object" && "items" in payload) {
          const data = payload as MatchListResponse;
          setItems(data.items);
          return;
        }
        setError(extractApiError(payload, "Couldn't load matches. Try again.").message);
      } catch (err) {
        if (controller.signal.aborted || (err as { name?: string })?.name === "AbortError") {
          return;
        }
        completedVersionRef.current = targetVersion;
        setError("Couldn't reach the match service. Try again in a moment.");
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    if (delay <= 0) {
      void runFetch();
      return () => {
        controller.abort();
      };
    }

    const timer = setTimeout(() => void runFetch(), delay);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [company, debounceMs, encodedId, expired, location, notReady, postedWithin, trigger]);

  const selectedJob: MatchItem | null =
    items.find((item) => item.job_id === selectedId) ?? items[0] ?? null;

  const selectedSkills = selectedJob ? summarizeSkills(selectedJob) : null;
  const selectedLevelText = selectedJob ? describeLevel(selectedJob) : null;
  const handleExpired = useCallback(() => setExpired(true), []);
  const handleNotReady = useCallback(() => setNotReady(true), []);

  function bumpQuery(immediate: boolean) {
    setMobileShowDetail(false);
    setTrigger((prev) => ({ version: prev.version + 1, immediate }));
  }

  function handleCompanyChange(value: string) {
    setCompany(value);
    bumpQuery(true);
  }

  function handleLocationChange(value: string) {
    setLocation(value);
    bumpQuery(false);
  }

  function handlePostedWithinChange(value: PostedWithinFilter) {
    setPostedWithin(value);
    bumpQuery(true);
  }

  function clearFilters() {
    setCompany("");
    setLocation("");
    setPostedWithin("any");
    bumpQuery(true);
  }

  function selectJob(jobId: number) {
    setSelectedId(jobId);
    setMobileShowDetail(true);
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

  if (notReady) {
    return (
      <div className={styles.notFoundCard}>
        <h1>Your resume is still being prepared</h1>
        <p>
          Wait until your resume finishes parsing and embedding on the review page before running
          matches.
        </p>
        <Link href={`/resumes/${encodedId}`} className={styles.primaryButton}>
          Back to resume review
        </Link>
      </div>
    );
  }

  const hideEmptyBecauseOfError = Boolean(error) && items.length === 0;

  return (
    <>
      <p className={styles.back}>
        <Link href={`/resumes/${encodedId}`} className={styles.backLink}>
          <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
          Back to resume review
        </Link>
      </p>

      <header className={styles.matchesHeader}>
        <div>
          <h1>Ranked matches</h1>
          <p className={styles.lead}>
            Open Canadian English postings, ranked by how much of what they ask for your resume shows
            {level ? ` and how close they are to ${levelLabel(level)} level` : ""}.{" "}
            <Link href={`/resumes/${encodedId}`} className={styles.inlineLink}>
              {level ? "Change your level" : "Set your level to rank out-of-reach jobs lower"}
            </Link>
          </p>
        </div>
        {!hideEmptyBecauseOfError && (
          <p className={styles.matchesCount} role="status">
            {loading ? (
              <>
                <Loader2
                  size={14}
                  strokeWidth={1.75}
                  className={styles.spinner}
                  aria-hidden="true"
                  style={{ display: "inline", verticalAlign: "-2px", marginRight: "0.375rem" }}
                />
                Updating matches…
              </>
            ) : (
              `${items.length} ${items.length === 1 ? "match" : "matches"}`
            )}
          </p>
        )}
      </header>

      <form
        aria-label="Filter matches"
        className={styles.matchFilters}
        onSubmit={(event) => {
          event.preventDefault();
          bumpQuery(true);
        }}
      >
        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Company</span>
          <select
            value={company}
            disabled={companies.length === 0}
            onChange={(event) => handleCompanyChange(event.target.value)}
          >
            <option value="">
              {companies.length === 0 ? "All companies (unavailable)" : "All companies"}
            </option>
            {companies.map((entry) => (
              <option key={entry.id} value={String(entry.id)}>
                {entry.name} ({entry.job_count})
              </option>
            ))}
          </select>
        </label>

        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Location</span>
          <input
            type="text"
            value={location}
            maxLength={LOCATION_MAX_LENGTH}
            onChange={(event) => handleLocationChange(event.target.value)}
            placeholder="e.g. Toronto"
          />
        </label>

        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Posted within</span>
          <select
            value={postedWithin}
            onChange={(event) =>
              handlePostedWithinChange(event.target.value as PostedWithinFilter)
            }
          >
            <option value="any">Any time</option>
            <option value="7">Past 7 days</option>
            <option value="14">Past 14 days</option>
            <option value="30">Past 30 days</option>
          </select>
        </label>

        {hasActiveFilters && (
          <button type="button" onClick={clearFilters} className={styles.secondaryButton}>
            Clear
          </button>
        )}
      </form>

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
              disabled={loading}
              onClick={() => bumpQuery(true)}
              style={{ marginTop: "var(--space-2)", paddingLeft: 0 }}
            >
              {loading ? "Retrying…" : "Try again"}
            </button>
          </div>
        </div>
      )}

      {!hideEmptyBecauseOfError &&
        (items.length === 0 ? (
          <div className={styles.emptyMatches}>
            <p>
              {hasActiveFilters
                ? "No matched postings fit these filters."
                : "No matches found for this resume yet. Make sure your Experience, Projects, or Skills bullets are filled in."}
            </p>
            {hasActiveFilters ? (
              <button type="button" onClick={clearFilters} className={styles.secondaryButton}>
                Clear filters
              </button>
            ) : (
              <Link href={`/resumes/${encodedId}`} className={styles.secondaryButton}>
                Edit resume bullets
              </Link>
            )}
          </div>
        ) : (
          <div className={styles.matchesSplit}>
            <ul
              aria-label="Ranked job matches"
              className={
                mobileShowDetail ? `${styles.matchList} ${styles.mobileHidden}` : styles.matchList
              }
            >
              {items.map((item) => {
                const selected = selectedJob?.job_id === item.job_id;
                const skills = summarizeSkills(item);
                const posted = formatPostedDate(item.posted_at);
                const levelText = describeLevel(item);
                const meta = [item.company_name, item.location_raw, posted]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <li key={item.job_id} className={styles.matchListItem}>
                    <button
                      type="button"
                      aria-pressed={selected}
                      onClick={() => selectJob(item.job_id)}
                      className={
                        selected
                          ? `${styles.matchRowButton} ${styles.matchRowSelected}`
                          : styles.matchRowButton
                      }
                    >
                      <div className={styles.matchRowTop}>
                        <span className={styles.matchRowTitle}>{item.title}</span>
                        {skills && (
                          <span
                            className={
                              skills.strong
                                ? `${styles.scorePill} ${styles.scorePillHigh}`
                                : styles.scorePill
                            }
                          >
                            {skills.count} skills
                          </span>
                        )}
                      </div>
                      <span className={styles.matchRowMeta}>{meta}</span>
                      {levelText && <span className={styles.matchRowMeta}>{levelText}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>

            {selectedJob && (
              <article
                aria-label={`${selectedJob.title} match details`}
                className={
                  mobileShowDetail
                    ? styles.matchDetailPane
                    : `${styles.matchDetailPane} ${styles.mobileHidden}`
                }
              >
                <button
                  ref={mobileBackRef}
                  type="button"
                  onClick={() => setMobileShowDetail(false)}
                  className={styles.mobileBackButton}
                >
                  <ArrowLeft size={16} strokeWidth={1.75} aria-hidden="true" />
                  Back to matches
                </button>

                <header className={styles.matchDetailHeader}>
                  <div className={styles.matchDetailTitleRow}>
                    <div>
                      <h2 className={styles.matchDetailTitle}>{selectedJob.title}</h2>
                      <p className={styles.matchDetailMeta}>
                        {[
                          selectedJob.company_name,
                          selectedJob.location_raw,
                          formatPostedDate(selectedJob.posted_at)
                            ? `Posted ${formatPostedDate(selectedJob.posted_at)}`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                      {selectedLevelText && (
                        <p className={styles.matchDetailMeta}>{selectedLevelText}</p>
                      )}
                      {selectedJob.also_in.length > 0 && (
                        <p className={styles.matchDetailMeta}>
                          Also posted in {selectedJob.also_in.join(" · ")}
                        </p>
                      )}
                    </div>
                    <div className={styles.scoreSummary}>
                      {selectedSkills ? (
                        <>
                          <span className={styles.scoreNumber}>{selectedSkills.count}</span>
                          <span className={styles.scoreCaption}>{selectedSkills.caption}</span>
                        </>
                      ) : (
                        <span className={styles.scoreCaption}>No named skills to compare</span>
                      )}
                    </div>
                  </div>

                  <div className={styles.matchDetailActions}>
                    {isWebUrl(selectedJob.url) && (
                      <a
                        href={selectedJob.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className={styles.primaryButton}
                      >
                        View original posting
                        <span className="sr-only"> (opens in a new tab)</span>
                        <ArrowUpRight size={16} strokeWidth={1.75} aria-hidden="true" />
                      </a>
                    )}
                    <Link href={`/jobs/${selectedJob.job_id}`} className={styles.secondaryButton}>
                      View job details
                    </Link>
                  </div>
                </header>

                <MatchBreakdown
                  key={selectedJob.job_id}
                  resumeId={resumeId}
                  jobId={selectedJob.job_id}
                  onExpired={handleExpired}
                  onNotReady={handleNotReady}
                />
              </article>
            )}
          </div>
        ))}
    </>
  );
}
