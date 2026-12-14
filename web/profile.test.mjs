import test from "node:test";
import assert from "node:assert/strict";
import { profileComplete, profileFields, moveRole } from "./app/profile.mjs";

const student = {degree: "BTech", grad_year: 2028, location: "Pune", target_roles: ["Engineer", "Data Analyst"]};

test("new and partially onboarded students still need setup", () => {
  assert.equal(profileComplete({}), false);
  for (const key of Object.keys(student)) {
    assert.equal(profileComplete({...student, [key]: null}), false);
  }
  for (const grad_year of [1899, 2101, 2028.5, "2028"]) {
    assert.equal(profileComplete({...student, grad_year}), false);
  }
  for (const roles of [[], [" "], ["Data  Analyst", "data analyst"], ["a","b","c","d","e","f"]]) {
    assert.equal(profileComplete({...student, target_roles: roles}), false);
  }
});

test("promoting a role preserves the remaining priorities and the saved copy", () => {
  const roles = ["A", "B", "C", "D", "E"];
  assert.equal(profileComplete({...student, target_roles: roles}), true);
  assert.deepEqual(moveRole(roles, 3, 0), ["D", "A", "B", "C", "E"]);
  assert.deepEqual(moveRole(roles, 0, 1), ["B", "A", "C", "D", "E"]);
  assert.equal(roles[0], "A");
});

test("form trims input, converts the year and sends only editable fields", () => {
  const data = new FormData();
  for (const [key, value] of Object.entries(student)) {
    for (const item of [value].flat()) data.append(key, " " + item + " ");
  }
  data.set("login", "ignored");
  const saved = profileFields(data);
  assert.deepEqual(saved, student);
  assert.equal(profileComplete(saved), true);
});
