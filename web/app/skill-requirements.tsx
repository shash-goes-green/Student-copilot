import { implementation } from "./passport";

const groups = [
  ["required", "Required"],
  ["preferred", "Preferred"],
  ["mentioned", "Mentioned · priority unclear"],
] as const;

export type SkillEvidence = {
  slug: string; name: string; category: string;
  priority: typeof groups[number][0];
  source: "title" | "description"; line: number; original_text: string;
};

const states = {
  covered: "Covered",
  partial: "Partial evidence",
  missing_evidence: "No current evidence",
  unassessed: "Not assessed",
};

type Comparison = {
  slug: string; state: keyof typeof states; level: number | null;
  citation: { project: string; url: string; test_url: string | null } | null;
};
type Group = { coverage: number | null; items: Comparison[] };
type Match = { required: Group; preferred: Group };
export type JobSkills = { skill_requirements?: SkillEvidence[]; skill_match?: Match };

function PassportEvidence({ item, name }: { item: Comparison; name: string }) {
  if (item.state === "unassessed") return <p>The passport cannot assess {name} yet. Check your own projects for examples.</p>;
  const kind = implementation(item.slug);
  if (!item.citation) return <p>Review your passport or sync a project with a {name} {kind} you wrote.</p>;
  const { project, url, test_url } = item.citation;
  return <div className="passport-proof">
    <strong>Passport level {item.level}</strong>
    <p><a href={url} target="_blank" rel="noopener noreferrer">View {kind} in {project} ↗</a></p>
    {test_url ? <p><a href={test_url} target="_blank" rel="noopener noreferrer">View linked test ↗</a> · Test results unverified</p>
      : kind === "query" ? <p>Query evidence is limited to level 1. The database engine and query results are unverified.</p>
      : <p>Add a test for this {kind} and sync the project to strengthen your evidence.</p>}
  </div>;
}

export function SkillRequirements({ job }: { job: JobSkills }) {
  const { skill_requirements: skills, skill_match: match } = job;
  if (!skills) return null;
  const comparable = match && [...match.required.items, ...match.preferred.items];
  return <section className="job-skills">
    <h4>Skills in this posting</h4>
    {!skills.length ? <p>No skills recognized from the current dictionary. Check the full description.</p> : <>
      {comparable && (comparable.length ? <div className="coverage-note">
        <strong>Your passport evidence</strong>
        <p>The passport checks Python, FastAPI, Flask, SQL and PostgreSQL. Missing evidence does not mean you lack a skill.</p>
        {comparable.some(item => item.state !== "unassessed") && <p>Level 1 earns half credit. Levels 2 and 3 earn full credit.
          Each listed skill counts, including unassessed skills at zero. Mentions are excluded.</p>}
      </div> : <p>No clear required or preferred skills to compare.</p>)}
      <p>Priorities are estimates. Expand a skill to check the original text.</p>
      {groups.map(([level, label]) => {
        const items = skills.filter(item => item.priority === level);
        const group = level === "mentioned" ? undefined : match?.[level];
        const assessable = group?.items.some(item => item.state !== "unassessed");
        return items.length > 0 && <div key={level}>
          <h5>{label}</h5>
          {group && group.coverage !== null && <p className="coverage-total">{assessable ?
            Math.round(group.coverage * 100) + "% evidence coverage" : "Outside current passport coverage"}</p>}
          {items.map(item => {
            const comparison = group?.items.find(entry => entry.slug === item.slug);
            return <details key={item.slug}>
            <summary>{item.name} <small>{item.category}</small>
              {comparison && <span className={"skill-state " + comparison.state}>{states[comparison.state]}</span>}
            </summary>
            {comparison && <PassportEvidence item={comparison} name={item.name} />}
            <small>{item.source === "title" ? "Job title" : "Description · line " + item.line}</small>
            <blockquote dir="auto">{item.original_text}</blockquote>
          </details>;
          })}
        </div>;
      })}
    </>}
  </section>;
}
