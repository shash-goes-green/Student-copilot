export const skillNames = { fastapi: "FastAPI", flask: "Flask", python: "Python", sql: "SQL", postgresql: "PostgreSQL" };
export function implementation(slug: string, count = 1) {
  if (slug === "sql" || slug === "postgresql") return count === 1 ? "query" : "queries";
  return (slug === "python" ? "function" : "route") + (count === 1 ? "" : "s");
}
type Skill = keyof typeof skillNames;
type Citation = { path: string; sha: string; line: number; url: string };
export type Contribution = Citation & {
  id: string; repo_id: string; project: string; skill: Skill;
  test?: Citation | null; excluded: boolean;
};
export type Rating = {
  slug: Skill;
  name: string;
  level: number;
  confidence: string;
  rationale: string;
  related: Skill[];
  evidence: Contribution[];
};

type Project = { name: string; branches: Map<Skill, Contribution[]> };

export function Passport({ ratings }: { ratings: Rating[] }) {
  if (!ratings.length) return null;
  // Reverse the API's skill-first grouping without recalculating any rating.
  const projects = new Map<string, Project>();
  const contributions = ratings.flatMap(rating => rating.evidence);
  for (const item of contributions) {
    const project = projects.get(item.repo_id) ?? { name: item.project, branches: new Map<Skill, Contribution[]>() };
    const branch = project.branches.get(item.skill) ?? [];
    branch.push(item);
    project.branches.set(item.skill, branch);
    projects.set(item.repo_id, project);
  }
  const totals = [
    ["Rated skills", ratings.length], ["Projects", projects.size],
    ["Implementations", new Set(contributions.map(item => item.url)).size],
    ["With tests", new Set(contributions.filter(item => item.test).map(item => item.url)).size],
  ] as const;
  return <>
    <dl className="passport-totals">
      {totals.map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}
    </dl>
    <h3>Skill graph</h3>
    <p>Follow a project to its skills. Expand a branch for the original code or select a skill for its rating.</p>
    <ul className="passport-map">
      {Array.from(projects, ([id, project]) => <li key={id}>
        <strong>{project.name}</strong>
        <ul>
          {Array.from(project.branches, ([slug, items]) => <li key={slug}>
            <a href={"#rating-" + slug}>{skillNames[slug]}</a>
            <details>
              <summary>{items.length} {implementation(slug, items.length)}</summary>
              {items.map(item => <div key={item.id}>
                <a href={item.url} target="_blank" rel="noreferrer">{item.path} · L{item.line}</a>
                {item.test && <a href={item.test.url} target="_blank" rel="noreferrer">
                  Test · {item.test.path} · L{item.test.line}
                </a>}
              </div>)}
            </details>
          </li>)}
        </ul>
      </li>)}
    </ul>
  </>;
}
