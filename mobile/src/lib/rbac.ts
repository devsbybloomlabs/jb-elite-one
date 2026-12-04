// Permission check, the same rule as the backend's core/rbac.py `_allows`: a role map {module: [actions]} where "*"
// is a wildcard for the module key and for the action.
export type Permissions = Record<string, string[] | undefined>;

export function allows(perms: Permissions | null | undefined, module: string, action = "view"): boolean {
  if (!perms) return false;
  for (const key of [module, "*"]) {
    const acts = perms[key] || [];
    if (acts.includes("*") || acts.includes(action)) return true;
  }
  return false;
}
