import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ProjectReport } from "./.next/report-test/projects.js";

const head = "a".repeat(40);
const previous = "b".repeat(40);
function render(changes) {
  const repo = {
    full_name: "sample/demo", head_sha: head,
    analysis: {
      languages: {}, sources: [], skipped: 0,
      comparison: changes && { previous_sha: previous, changes },
    },
  };
  return renderToStaticMarkup(createElement(ProjectReport, { repo }));
}

test("distinguishes a baseline from two revisions with matching findings", () => {
  assert.match(render(), /Sync after the next commit/);
  assert.match(render([]), /No changes detected in the sample/);
});

test("changes link to the revision where each finding was observed", () => {
  const html = render([
    { status: "detected", path: "src/new #1.py", technologies: ["Flask"] },
    { status: "path_removed", path: "old.py", technologies: ["FastAPI"] },
    { status: "unchecked", path: "other.py", technologies: ["pandas"] },
    { status: "no_longer_detected", path: "main.py", technologies: ["Celery"] },
  ]);
  assert.ok(html.includes(`/blob/${head}/src/new%20%231.py`));
  for (const path of ["old.py", "other.py", "main.py"]) {
    assert.ok(html.includes(`/blob/${previous}/${path}`));
  }
  assert.match(html, /File skipped or unreadable · pandas/);
  assert.match(html, /No longer detected · Celery/);
});
