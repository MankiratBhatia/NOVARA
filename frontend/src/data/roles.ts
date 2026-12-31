/**
 * Plain words for a paper's role in its landscape. The roles are set by rule when the papers are
 * ranked (`assign_role` in backend/app/ranking/ranker.py), and these words say only what that
 * rule checks.
 */
export interface RoleWords {
  name: string;
  meaning: string;
}

export const ROLES: Record<string, RoleWords> = {
  survey: { name: "Survey", meaning: "Its title says it is a survey, review or overview." },
  seminal: { name: "Seminal", meaning: "Older and among the most cited here." },
  core: { name: "Core", meaning: "Among the papers that match the topic best." },
  recent: { name: "Recent", meaning: "Published in the year before the papers were ranked." },
  peripheral: { name: "Peripheral", meaning: "Selected, but it matches the topic less closely." },
};
export const ROLE_ORDER = Object.keys(ROLES);

export function roleName(role: string): string {
  return ROLES[role]?.name ?? "Not stated";
}
