export function profileComplete({degree, grad_year, location, role}) {
  return [degree, location, role].every(value => typeof value === "string" && value.trim().length > 0)
    && Number.isInteger(grad_year) && grad_year >= 1900 && grad_year <= 2100;
}

export function profileFields(data) {
  const read = key => String(data.get(key) ?? "").trim();
  return {
    degree: read("degree"),
    grad_year: Number(read("grad_year")),
    location: read("location"),
    role: read("role"),
  };
}
