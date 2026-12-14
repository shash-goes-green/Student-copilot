"use client";

import { useRef, useState } from "react";
import { moveRole, roleKey } from "./profile.mjs";

export type RoleOption = { name: string; aliases: string[] };

export default function RolePicker({ initial, options }: { initial: string[]; options: RoleOption[] }) {
  const [roles, setRoles] = useState(initial);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const title = query.trim().replace(/\s+/g, " ");
  const key = roleKey(title);
  const labels = (r: RoleOption) => [r.name, ...r.aliases].map(roleKey);
  const standard = (value: string) => options.find(r => labels(r).includes(roleKey(value)))?.name;
  const id = (value: string) => roleKey(standard(value) ?? value);
  const chosen = new Set(roles.map(id));
  const duplicate = chosen.has(id(title));
  const matches = options.filter(r => !chosen.has(id(r.name)) &&
    labels(r).some(label => label.includes(key))).slice(0, 6);

  function add(value: string) {
    if (!value || roles.length >= 5 || chosen.has(id(value))) return;
    const name = standard(value) ?? value;
    setRoles([...roles, name]);
    setNotice(name + " added.");
    setQuery("");
    search.current?.focus();
  }

  function move(index: number, to: number) {
    setRoles(moveRole(roles, index, to));
    setNotice(roles[index] + (to === 0 ? " is now primary." : " moved to priority " + (to + 1) + "."));
  }

  function remove(index: number) {
    const next = roles.filter((_, i) => i !== index);
    setRoles(next);
    setNotice(roles[index] + " removed." + (index === 0 && next.length ? " New primary: " + next[0] : ""));
  }

  return <fieldset className="roles">
    <legend>Target roles <span>{roles.length} / 5</span></legend>
    <p id="role-help">Choose one to five roles in order of preference. The first is your primary role.</p>
    <ol>
      {roles.map((name, i) => <li key={name}>
        <input type="hidden" name="target_roles" value={name} />
        <div><strong>{i + 1}. {name}</strong>{i === 0 && <span className="badge">Primary</span>}</div>
        <div className="role-tools">
          {i !== 0 && <button type="button" aria-label={"Make " + name + " primary"} onClick={() => move(i, 0)}>Make primary</button>}
          {i > 1 && <button type="button" aria-label={"Move " + name + " up"} onClick={() => move(i, i-1)}>↑ Up</button>}
          {i < roles.length-1 && <button type="button" aria-label={"Move " + name + " down"} onClick={() => move(i, i+1)}>↓ Down</button>}
          <button type="button" aria-label={"Remove " + name} onClick={() => remove(i)}>Remove</button>
        </div>
      </li>)}
    </ol>
    {roles.length < 5 ? <>
      <label htmlFor="role-search">Search or enter a custom role</label>
      <input id="role-search" ref={search} value={query} autoComplete="off" maxLength={120}
        aria-describedby="role-help" placeholder="e.g. Backend Developer"
        onChange={event => { setQuery(event.target.value); setNotice(""); }}
        onKeyDown={event => {
          if (event.key === "Enter" && !event.nativeEvent.isComposing) {
            event.preventDefault();
            if (key && !duplicate) add(standard(title) ?? matches[0]?.name ?? title);
          }
        }} />
      <div className="suggestions">
        {matches.map(r => <button key={r.name} type="button" onClick={() => add(r.name)}>+ {r.name}</button>)}
        {key && !duplicate && !standard(title) &&
          <button className="custom" type="button" onClick={() => add(title)}>Add “{title}”</button>}
      </div>
    </> : <p>Five roles selected. Remove one to add another.</p>}
    <p role="status">{duplicate ? "This role is already selected." : notice}</p>
  </fieldset>;
}
