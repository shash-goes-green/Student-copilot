import test from "node:test";
import assert from "node:assert/strict";
import { profileComplete, profileFields } from "./app/profile.mjs";

const student = {degree: "BTech", grad_year: 2028, location: "Pune", role: "Engineer"};

test("new and partially onboarded students still need setup", () => {
  assert.equal(profileComplete({}), false);
  for (const key of Object.keys(student)) {
    assert.equal(profileComplete({...student, [key]: null}), false);
  }
  for (const grad_year of [1899, 2101, 2028.5, "2028"]) {
    assert.equal(profileComplete({...student, grad_year}), false);
  }
  assert.equal(profileComplete({...student, role: "  "}), false);
});

test("form trims input, converts the year and sends only editable fields", () => {
  const data = new FormData();
  for (const [key, value] of Object.entries(student)) data.set(key, " " + value + " ");
  data.set("login", "ignored");
  const saved = profileFields(data);
  assert.deepEqual(saved, student);
  assert.equal(profileComplete(saved), true);
});
