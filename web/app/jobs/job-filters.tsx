import { ChevronDown } from "lucide-react";
import Form from "next/form";
import Link from "next/link";

import type { CompanyFilter } from "@/lib/api/jobs";
import { hasFilters, jobsHref, LOCATION_MAX_LENGTH, type JobsQuery } from "@/lib/jobs-query";

import styles from "./jobs.module.css";

export type JobFiltersProps = {
  companies: CompanyFilter[];
  values: JobsQuery;
};

export function JobFilters({ companies, values }: JobFiltersProps) {
  return (
    // action="" submits to /jobs with the fields as search params. The cursor isn't
    // a field, so filtering starts again at page 1. The key remounts the form when
    // the URL's filters change (e.g. "Clear"), so the inputs show the new values.
    <Form action="" key={jobsHref({ ...values, cursor: undefined })} className={styles.filters}>
      <label className={styles.field}>
        <span className={styles.fieldLabel}>Company</span>
        <span className={styles.selectWrap}>
          <select name="company" defaultValue={values.company?.toString() ?? ""}>
            <option value="">All companies</option>
            {companies.map((company) => (
              <option key={company.id} value={company.id}>
                {company.name} ({company.job_count})
              </option>
            ))}
          </select>
          <ChevronDown
            size={16}
            strokeWidth={1.75}
            className={styles.selectChevron}
            aria-hidden="true"
          />
        </span>
      </label>
      <label className={styles.field}>
        <span className={styles.fieldLabel}>Location</span>
        <input
          type="text"
          name="location"
          defaultValue={values.location ?? ""}
          maxLength={LOCATION_MAX_LENGTH}
          placeholder="e.g. Toronto"
        />
      </label>
      <label className={styles.field}>
        <span className={styles.fieldLabel}>Posted after</span>
        <input type="date" name="posted_after" defaultValue={values.posted_after ?? ""} />
      </label>
      <div className={styles.actions}>
        <button type="submit" className={styles.filterButton}>
          Filter
        </button>
        {hasFilters(values) && (
          <Link href="/jobs" className={styles.clearLink}>
            Clear
          </Link>
        )}
      </div>
    </Form>
  );
}
