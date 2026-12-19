"use client";

import { AlertCircle, ArrowLeft, ArrowUpRight, MinusCircle } from "lucide-react";
import { useMemo, useState } from "react";

import { formatPostedDate } from "@/lib/format";

import { PreviewBar } from "../preview-bar";
import styles from "../preview.module.css";
import { SENIORITY_OPTIONS, type SeniorityLevel, seniorityLabel } from "../review/fixtures";
import type { MatchesFixture, MatchItem, WorkMode } from "./fixtures";

export type MatchesScreenProps = {
  fixture: MatchesFixture;
};

type RemoteFilter = "any" | WorkMode;
type PostedWithinFilter = "any" | "7" | "14" | "30";

const WORK_MODE_LABEL: Record<WorkMode, string> = {
  remote: "Remote",
  hybrid: "Hybrid",
  onsite: "On-site",
};

function isWebUrl(url: string): boolean {
  return /^https?:\/\//i.test(url);
}

function daysBetween(referenceIso: string, postedIso: string): number {
  const refMs = Date.parse(referenceIso);
  const postedMs = Date.parse(postedIso);
  if (Number.isNaN(refMs) || Number.isNaN(postedMs)) return Number.POSITIVE_INFINITY;
  return (refMs - postedMs) / (1000 * 60 * 60 * 24);
}

export function MatchesScreen({ fixture }: MatchesScreenProps) {
  const [location, setLocation] = useState("");
  const [remote, setRemote] = useState<RemoteFilter>("any");
  const [seniority, setSeniority] = useState<SeniorityLevel | "">("");
  const [postedWithin, setPostedWithin] = useState<PostedWithinFilter>("any");
  const [selectedId, setSelectedId] = useState<number | null>(fixture.items[0]?.jobId ?? null);
  const [mobileShowDetail, setMobileShowDetail] = useState(false);

  const hasActiveFilters =
    location.trim() !== "" || remote !== "any" || seniority !== "" || postedWithin !== "any";

  const filtered = useMemo(() => {
    const query = location.trim().toLowerCase();
    const maxDays = postedWithin === "any" ? null : Number(postedWithin);
    return fixture.items.filter((item) => {
      if (query && !item.locationRaw.toLowerCase().includes(query)) return false;
      if (remote !== "any" && item.workMode !== remote) return false;
      if (seniority && item.level.jobLevel !== seniority) return false;
      if (maxDays !== null && daysBetween(fixture.referenceDate, item.postedAt) > maxDays) {
        return false;
      }
      return true;
    });
  }, [fixture.items, fixture.referenceDate, location, postedWithin, remote, seniority]);

  const selectedJob: MatchItem | null =
    filtered.find((item) => item.jobId === selectedId) ?? filtered[0] ?? null;

  function clearFilters() {
    setLocation("");
    setRemote("any");
    setSeniority("");
    setPostedWithin("any");
  }

  function selectJob(jobId: number) {
    setSelectedId(jobId);
    setMobileShowDetail(true);
  }

  return (
    <main id="main-content" className={styles.page}>
      <PreviewBar current="/preview/matches" />

      <header className={styles.matchesHeader}>
        <div>
          <h1>Ranked matches</h1>
          <p className={styles.lead}>
            Canadian openings ranked for your {seniorityLabel(fixture.resumeLevel)} profile, with
            matched resume bullets and missing requirements.
          </p>
        </div>
        <p className={styles.matchesCount}>
          Showing {filtered.length} of {fixture.items.length}
        </p>
      </header>

      <section aria-label="Filter matches" className={styles.matchFilters}>
        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Location</span>
          <input
            type="text"
            value={location}
            onChange={(event) => setLocation(event.target.value)}
            placeholder="e.g. Toronto"
          />
        </label>

        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Remote</span>
          <select
            value={remote}
            onChange={(event) => setRemote(event.target.value as RemoteFilter)}
          >
            <option value="any">Any work mode</option>
            <option value="remote">Remote only</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">On-site</option>
          </select>
        </label>

        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Seniority</span>
          <select
            value={seniority}
            onChange={(event) => setSeniority(event.target.value as SeniorityLevel | "")}
          >
            <option value="">All levels</option>
            {SENIORITY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className={styles.filterField}>
          <span className={styles.filterLabel}>Posted within</span>
          <select
            value={postedWithin}
            onChange={(event) => setPostedWithin(event.target.value as PostedWithinFilter)}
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
      </section>

      {filtered.length === 0 ? (
        <div className={styles.emptyMatches}>
          <p>No matched postings fit these filters.</p>
          <button type="button" onClick={clearFilters} className={styles.secondaryButton}>
            Clear filters
          </button>
        </div>
      ) : (
        <div className={styles.matchesSplit}>
          <ul
            aria-label="Ranked job matches"
            className={
              mobileShowDetail ? `${styles.matchList} ${styles.mobileHidden}` : styles.matchList
            }
          >
            {filtered.map((item) => {
              const selected = selectedJob?.jobId === item.jobId;
              const posted = formatPostedDate(item.postedAt);
              const meta = [item.companyName, item.locationRaw, posted].filter(Boolean).join(" · ");
              return (
                <li key={item.jobId} className={styles.matchListItem}>
                  <button
                    type="button"
                    aria-pressed={selected}
                    onClick={() => selectJob(item.jobId)}
                    className={
                      selected
                        ? `${styles.matchRowButton} ${styles.matchRowSelected}`
                        : styles.matchRowButton
                    }
                  >
                    <div className={styles.matchRowTop}>
                      <span className={styles.matchRowTitle}>{item.title}</span>
                      <span
                        className={
                          item.score >= 80
                            ? `${styles.scorePill} ${styles.scorePillHigh}`
                            : styles.scorePill
                        }
                      >
                        {item.score}%
                      </span>
                    </div>
                    <span className={styles.matchRowMeta}>{meta}</span>
                    {item.level.hint && (
                      <span className={styles.levelHint}>
                        <AlertCircle size={13} strokeWidth={1.75} aria-hidden="true" />
                        {item.level.hint}
                      </span>
                    )}
                    <span className={styles.matchRowStats}>
                      {item.matchedPairs.length} matched · {item.gaps.length}{" "}
                      {item.gaps.length === 1 ? "gap" : "gaps"}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>

          {selectedJob && (
            <article
              aria-label={`${selectedJob.title} match breakdown`}
              className={
                mobileShowDetail
                  ? styles.matchDetailPane
                  : `${styles.matchDetailPane} ${styles.mobileHidden}`
              }
            >
              <button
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
                        selectedJob.companyName,
                        selectedJob.locationRaw,
                        /remote/i.test(selectedJob.locationRaw) && selectedJob.workMode === "remote"
                          ? null
                          : WORK_MODE_LABEL[selectedJob.workMode],
                        formatPostedDate(selectedJob.postedAt)
                          ? `Posted ${formatPostedDate(selectedJob.postedAt)}`
                          : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </div>
                  <div className={styles.scoreSummary}>
                    <span className={styles.scoreNumber}>{selectedJob.score}% match</span>
                  </div>
                </div>

                {selectedJob.level.hint && (
                  <div className={`${styles.alert} ${styles.alertWarning}`}>
                    <AlertCircle
                      size={17}
                      strokeWidth={1.75}
                      className={styles.alertIcon}
                      aria-hidden="true"
                    />
                    <p>{selectedJob.level.hint}.</p>
                  </div>
                )}

                {isWebUrl(selectedJob.url) && (
                  <div className={styles.matchDetailActions}>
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
                  </div>
                )}
              </header>

              <section className={styles.detailSection} aria-label="Matched requirements">
                <div className={styles.detailSectionHeading}>
                  <h3>Matched requirements</h3>
                  <span className={styles.sectionCount}>{selectedJob.matchedPairs.length}</span>
                </div>
                <ul className={styles.pairList}>
                  {selectedJob.matchedPairs.map((pair) => (
                    <li key={pair.id} className={styles.pairCard}>
                      <div className={styles.pairRequirementRow}>
                        <div>
                          <span className={styles.pairLabel}>Posting requirement</span>
                          <p className={styles.pairRequirement}>{pair.requirement}</p>
                        </div>
                        <span
                          className={
                            pair.priority === "must"
                              ? `${styles.priorityTag} ${styles.priorityMust}`
                              : `${styles.priorityTag} ${styles.priorityNice}`
                          }
                        >
                          {pair.priority === "must" ? "Must-have" : "Nice-to-have"}
                        </span>
                      </div>
                      <div className={styles.pairBulletBox}>
                        <span className={styles.pairLabel}>
                          Matched your bullet · {pair.resumeSection}
                        </span>
                        <p className={styles.pairBullet}>{pair.resumeBullet}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>

              <section className={styles.detailSection} aria-label="Requirement gaps">
                <div className={styles.detailSectionHeading}>
                  <h3>Gaps</h3>
                  <span className={styles.sectionCount}>{selectedJob.gaps.length}</span>
                </div>
                {selectedJob.gaps.length === 0 ? (
                  <p className={styles.matchDetailMeta}>
                    No major requirement gaps detected for this posting.
                  </p>
                ) : (
                  <ul className={styles.gapList}>
                    {selectedJob.gaps.map((gap) => (
                      <li key={gap.id} className={styles.gapCard}>
                        <div className={styles.gapTop}>
                          <p className={styles.gapSummary}>
                            <MinusCircle
                              size={16}
                              strokeWidth={1.75}
                              className={styles.gapIcon}
                              aria-hidden="true"
                            />
                            {gap.summary}
                          </p>
                          <span
                            className={
                              gap.priority === "must"
                                ? `${styles.priorityTag} ${styles.priorityMust}`
                                : `${styles.priorityTag} ${styles.priorityNice}`
                            }
                          >
                            {gap.priority === "must" ? "Must-have" : "Nice-to-have"}
                          </span>
                        </div>
                        <p className={styles.gapRequirement}>{gap.requirement}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </article>
          )}
        </div>
      )}
    </main>
  );
}
