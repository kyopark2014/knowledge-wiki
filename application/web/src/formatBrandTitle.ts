export function formatBrandTitle(projectName: string, userId?: string | null): string {
  const cleaned = projectName.replace(/-/g, " ").trim();
  const base = !cleaned
    ? "Agent"
    : cleaned
        .split(/\s+/)
        .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
        .join(" ");
  const id = userId?.trim();
  return id ? `${base} (${id})` : base;
}
