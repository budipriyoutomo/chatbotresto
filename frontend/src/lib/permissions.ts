/**
 * What each role is shown in the dashboard — a mirror of the matrix in 15-RBAC.md §2.
 *
 * **This is presentation, not enforcement.** The server decides; hiding a link only spares the
 * user a 403 they could not act on anyway (AGENTS §8 frontend). If this file and the backend
 * ever disagree, the backend is right and this file is the bug — never the other way round.
 */

import type { Role } from "@/types/auth";

export type NavItem = {
  href: string;
  label: string;
  /** Roles allowed to see the entry, straight from the 15 §2 table. */
  roles: readonly Role[];
};

const ALL: readonly Role[] = [
  "super_admin",
  "tenant_admin",
  "brand_manager",
  "outlet_manager",
];

const WITHOUT_OUTLET_MANAGER: readonly Role[] = [
  "super_admin",
  "tenant_admin",
  "brand_manager",
];

export const NAV_ITEMS: readonly NavItem[] = [
  // An outlet manager works below brand level and has no brand access at all (15 §2).
  { href: "/brands", label: "Brand", roles: WITHOUT_OUTLET_MANAGER },
  { href: "/outlets", label: "Outlet", roles: ALL },
  { href: "/catalog", label: "Katalog", roles: ALL },
  { href: "/whatsapp", label: "WhatsApp", roles: ALL },
  { href: "/conversations", label: "Percakapan", roles: ALL },
  { href: "/analytics", label: "Analytics", roles: ALL },
  // No /users entry: the API exists (E2-S4) but its screen is not in the Sprint 6 backlog
  // (E7-S2..S5), and a nav link to a page that does not exist is worse than no link.
];

export function navigationFor(role: Role): NavItem[] {
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}

/**
 * May this role write catalog rows that belong to a *brand* (`outlet_id: null`)?
 *
 * Brand rows are the shared definition every outlet inherits, so an outlet manager reads them
 * and expresses local deviation as an outlet row instead (E3-S4, 15 §2).
 */
export function canWriteBrandCatalog(role: Role): boolean {
  return role !== "outlet_manager";
}

/** May this role register, pair, or delete WhatsApp numbers? Moving a number rewrites the
 * phone→tenant mapping, so it stays with SA/TA (14 §4). */
export function canManageWhatsapp(role: Role): boolean {
  return role === "super_admin" || role === "tenant_admin";
}

/** May this role administer users and their assignments? */
export function canManageUsers(role: Role): boolean {
  return role === "super_admin" || role === "tenant_admin";
}

export const ROLE_LABELS: Record<Role, string> = {
  super_admin: "Super Admin",
  tenant_admin: "Tenant Admin",
  brand_manager: "Brand Manager",
  outlet_manager: "Outlet Manager",
};
