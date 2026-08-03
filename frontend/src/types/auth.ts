/** Mirrors the API's auth payloads (07 §3). Kept as plain types — the API is the contract. */

/** The four fixed roles of 15-RBAC.md §1. */
export type Role = "super_admin" | "tenant_admin" | "brand_manager" | "outlet_manager";

export type ApiUser = {
  id: string;
  full_name: string;
  email: string;
  role: Role;
  /** null for super_admin, the only cross-tenant role (15 §1). */
  tenant_id: string | null;
};

/** GET /auth/me — the user plus the BM/OM assignments that define their scope. */
export type CurrentUser = {
  user: ApiUser;
  brand_ids: string[];
  outlet_ids: string[];
};

export type LoginResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: ApiUser;
};
