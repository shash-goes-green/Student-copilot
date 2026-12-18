import { skillNames } from "./passport";
import type { JobSkills } from "./skill-requirements";

const reasons = {
  graduation_year: "Your graduation year falls outside the stated requirement.",
  warning: "Review the safety warning before considering this posting.",
  expired: "The application deadline has passed.",
  no_requirements: "No clear required or preferred skills were recognized.",
  outside_passport: "The passport cannot assess the listed skills yet.",
};

export type Fit = {
  score?: number | null;
  eligibility?: "pass" | "unknown" | "fail";
  required_year?: number | null;
  unranked_reason?: keyof typeof reasons | null;
  breakdown?: { required: number | null; preferred: number | null; semantic: number | null };
  gaps?: string[];
  unassessed?: string[];
};

export function JobFit({ job, details = false }: { job: Fit & JobSkills; details?: boolean }) {
  if (job.score === undefined) return null;
  const { score, breakdown, required_year: year } = job;
  const names = (slugs: string[]) => slugs.map(slug =>
    job.skill_requirements?.find(item => item.slug === slug)?.name ??
    skillNames[slug as keyof typeof skillNames] ?? slug).join(", ");
  return <div className="job-fit">
    <div className="fit-heading">
      <strong>{score === null ? "Unranked" : score + "% skill fit"}</strong>
      <span>{job.eligibility === "pass" ? "Year matches · " + year :
        job.eligibility === "fail" ? "Year mismatch · " + year : "Check eligibility"}</span>
    </div>
    {score === null && job.unranked_reason && <p>{reasons[job.unranked_reason]}</p>}
    {score !== null && <>
      <meter min={0} max={100} value={score} aria-label="Skill fit out of 100" />
      {!!job.gaps?.length && <p>Evidence gaps · {names(job.gaps)}</p>}
      {details && breakdown && <>
        <h4>How this score was calculated</h4>
        {(["required", "preferred"] as const).map(key => {
          const value = breakdown[key];
          if (value === null) return null;
          const both = breakdown.required !== null && breakdown.preferred !== null;
          const weight = both ? (key === "required" ? "60/85" : "25/85") : "100%";
          return <p key={key}>{key === "required" ? "Required" : "Preferred"} · {Math.round(value * 100)}% coverage × {weight} weight</p>;
        })}
        {!!job.unassessed?.length && <p>Counted at zero because the passport cannot assess them yet · {names(job.unassessed)}</p>}
        <p>Only listed skill groups count. We use unrounded coverage and round the final score. This measures passport evidence. It cannot predict hiring outcomes.</p>
      </>}
    </>}
    {details && <p>{year ? "Required graduation year · " + year + ". " : "No confirmed graduation-year restriction. "}
      Verify experience, degree and other conditions with the employer.</p>}
  </div>;
}
