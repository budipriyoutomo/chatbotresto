/** Read models returned by the API (07-API-Specification.md §4–§6). */

export type Brand = {
  id: string;
  tenant_id: string;
  name: string;
  slug: string;
  description: string | null;
  status: string;
};

export type Outlet = {
  id: string;
  tenant_id: string;
  brand_id: string;
  name: string;
  slug: string;
  address: string | null;
  city: string | null;
  phone: string | null;
  timezone: string;
  status: string;
  opening_hours: Record<string, { open: string; close: string }[]>;
};

export type MenuItem = {
  id: string;
  brand_id: string;
  /** null = brand-level default; set = this outlet's override (14 §5). */
  outlet_id: string | null;
  name: string;
  category: string | null;
  description: string | null;
  /** A 2-decimal string, mirroring NUMERIC(12,2) — never a float (07 §4 menus). */
  price: string;
  currency: string;
  is_available: boolean;
};

export type WhatsappInstance = {
  id: string;
  outlet_id: string;
  phone_number: string;
  status: string;
  last_connected_at: string | null;
};

export type PairingCode = {
  qr_base64: string;
  expires_in: number | null;
};

export type Conversation = {
  id: string;
  outlet_id: string;
  customer_phone: string;
  customer_name: string | null;
  detected_language: string | null;
  status: string;
  last_message_at: string | null;
};

export type Message = {
  id: string;
  conversation_id: string;
  direction: "inbound" | "outbound";
  content: string;
  message_type: string;
  /** Empty on a fallback reply — that absence is what marks it as un-generated (E4-S3). */
  ai_model: string | null;
  ai_latency_ms: number | null;
  created_at: string | null;
};

/** E7-S6 (03 §10). `unknown_rate` is approximate — the API says so in its `meta`. */
export type OutletAnalytics = {
  outlet_id: string;
  conversations: number;
  inbound_messages: number;
  outbound_messages: number;
  fallback_replies: number;
  fallback_rate: number;
  unknown_replies: number;
  unknown_rate: number;
  ai_latency_ms_avg: number | null;
  ai_latency_ms_p95: number | null;
};
