/**
 * Thin, typed wrappers over `apiFetch` for each resource (AGENTS §8: services, not components,
 * talk to the API). Nothing here validates input — the API is the single source of validation
 * truth (07 §4), and duplicating its rules in the browser is how the two drift apart.
 */

import { apiFetch, type ApiResult, type QueryValue } from "@/lib/api";
import type {
  Brand,
  Conversation,
  MenuItem,
  Message,
  Outlet,
  OutletAnalytics,
  PairingCode,
  WhatsappInstance,
} from "@/types/api";

type Query = Record<string, QueryValue>;

/* --------------------------------------------------------------- organization */

export function listBrands(query: Query = {}): Promise<ApiResult<Brand[]>> {
  return apiFetch<Brand[]>("/brands", { query });
}

export function createBrand(body: {
  tenant_id: string;
  name: string;
  slug: string;
  description?: string | null;
}): Promise<ApiResult<Brand>> {
  return apiFetch<Brand>("/brands", { method: "POST", body });
}

export function listOutlets(query: Query = {}): Promise<ApiResult<Outlet[]>> {
  return apiFetch<Outlet[]>("/outlets", { query });
}

export function createOutlet(body: {
  brand_id: string;
  name: string;
  slug: string;
  address?: string | null;
  phone?: string | null;
  timezone?: string;
}): Promise<ApiResult<Outlet>> {
  return apiFetch<Outlet>("/outlets", { method: "POST", body });
}

export function updateOutlet(
  id: string,
  body: Record<string, unknown>,
): Promise<ApiResult<Outlet>> {
  return apiFetch<Outlet>(`/outlets/${id}`, { method: "PATCH", body });
}

/* -------------------------------------------------------------------- catalog */

export function listMenus(query: Query = {}): Promise<ApiResult<MenuItem[]>> {
  return apiFetch<MenuItem[]>("/menus", { query });
}

export function createMenu(body: {
  brand_id: string;
  outlet_id?: string | null;
  name: string;
  price: string;
  category?: string | null;
  description?: string | null;
}): Promise<ApiResult<MenuItem>> {
  return apiFetch<MenuItem>("/menus", { method: "POST", body });
}

export function updateMenu(id: string, body: Record<string, unknown>): Promise<ApiResult<MenuItem>> {
  return apiFetch<MenuItem>(`/menus/${id}`, { method: "PATCH", body });
}

export function deleteMenu(id: string): Promise<ApiResult<null>> {
  return apiFetch<null>(`/menus/${id}`, { method: "DELETE" });
}

/* ------------------------------------------------------------------- whatsapp */

export function listWhatsappInstances(query: Query = {}): Promise<ApiResult<WhatsappInstance[]>> {
  return apiFetch<WhatsappInstance[]>("/whatsapp-instances", { query });
}

export function registerWhatsappInstance(body: {
  outlet_id: string;
  phone_number: string;
}): Promise<ApiResult<WhatsappInstance>> {
  return apiFetch<WhatsappInstance>("/whatsapp-instances", { method: "POST", body });
}

export function pairWhatsappInstance(id: string): Promise<ApiResult<PairingCode>> {
  return apiFetch<PairingCode>(`/whatsapp-instances/${id}/pair`, { method: "POST" });
}

export function fetchWhatsappStatus(id: string): Promise<ApiResult<WhatsappInstance>> {
  return apiFetch<WhatsappInstance>(`/whatsapp-instances/${id}/status`);
}

export function deleteWhatsappInstance(id: string): Promise<ApiResult<null>> {
  return apiFetch<null>(`/whatsapp-instances/${id}`, { method: "DELETE" });
}

/* -------------------------------------------------------------- conversations */

export function listConversations(query: Query = {}): Promise<ApiResult<Conversation[]>> {
  return apiFetch<Conversation[]>("/conversations", { query });
}

export function listMessages(
  conversationId: string,
  query: Query = {},
): Promise<ApiResult<Message[]>> {
  return apiFetch<Message[]>(`/conversations/${conversationId}/messages`, { query });
}

/* ----------------------------------------------------------------- analytics */

export function listOutletAnalytics(query: Query = {}): Promise<ApiResult<OutletAnalytics[]>> {
  return apiFetch<OutletAnalytics[]>("/analytics/outlets", { query });
}
