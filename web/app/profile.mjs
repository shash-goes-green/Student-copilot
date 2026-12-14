export function roleKey(value) {
  return value.trim().replace(/\s+/g, " ").toLowerCase();
}

export function moveRole(roles, from, to) {
  const result = roles.slice();
  const [moved] = result.splice(from, 1);
  result.splice(to, 0, moved);
  return result;
}

export function profileComplete({degree, grad_year, location, target_roles}) {
  return Array.isArray(target_roles) && target_roles.length > 0 && target_roles.length <= 5
    && [degree, location, ...target_roles].every(value => typeof value === "string" && value.trim().length > 0)
    && new Set(target_roles.map(roleKey)).size === target_roles.length
    && Number.isInteger(grad_year) && grad_year >= 1900 && grad_year <= 2100;
}

export function profileFields(data) {
  const read = key => String(data.get(key) ?? "").trim();
  return {
    degree: read("degree"),
    grad_year: Number(read("grad_year")),
    location: read("location"),
    target_roles: data.getAll("target_roles").map(value => String(value).trim()),
  };
}
