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

export function SkillRequirements({ skills }: { skills?: SkillEvidence[] }) {
  if (!skills) return null;
  return <section className="job-skills">
    <h4>Skills in this posting</h4>
    {!skills.length ? <p>No skills recognized from the current dictionary. Check the full description.</p> : <>
      <p>Estimated from the wording. Expand a skill to check the original text.</p>
      {groups.map(([level, label]) => {
        const items = skills.filter(item => item.priority === level);
        return items.length > 0 && <div key={level}>
          <h5>{label}</h5>
          {items.map(item => <details key={item.slug}>
            <summary>{item.name} <small>{item.category}</small></summary>
            <small>{item.source === "title" ? "Job title" : "Description · line " + item.line}</small>
            <blockquote dir="auto">{item.original_text}</blockquote>
          </details>)}
        </div>;
      })}
    </>}
  </section>;
}
