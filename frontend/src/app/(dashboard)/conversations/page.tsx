"use client";

/**
 * E7-S5 — read the threads. Read-only by design: replying by hand is the handoff feature
 * (02-PRD F13), so this screen has no compose box for anyone to mistake for one.
 *
 * Search hits the customer's number and name only, never the message bodies — the API decides
 * that (07 §6) and this screen must not imply otherwise in its placeholder text.
 */

import { useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { DataState } from "@/components/DataState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApiList } from "@/hooks/useApiList";
import { listConversations, listMessages } from "@/lib/resourceService";
import type { Conversation, Message } from "@/types/api";

function formatTime(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("id-ID", { dateStyle: "short", timeStyle: "short" });
}

export default function ConversationsPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Conversation | null>(null);

  const threads = useApiList<Conversation>(() => listConversations({ q: query }), [role, query]);
  const messages = useApiList<Message>(
    () =>
      selected
        ? listMessages(selected.id, { per_page: 200 })
        : Promise.resolve({ data: [], meta: {} }),
    [selected?.id],
  );

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Percakapan</h1>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(search);
        }}
        className="flex gap-2"
        role="search"
      >
        <Input
          aria-label="Cari pelanggan"
          placeholder="Cari nomor atau nama pelanggan…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="max-w-xs"
        />
        <Button type="submit" variant="outline">
          Cari
        </Button>
      </form>

      <div className="grid gap-6 lg:grid-cols-[20rem_1fr]">
        <div className="space-y-2">
          <DataState
            loading={threads.loading}
            error={threads.error}
            empty={threads.items.length === 0}
            emptyLabel="Belum ada percakapan."
          />
          <ul className="space-y-1">
            {threads.items.map((thread) => (
              <li key={thread.id}>
                <button
                  type="button"
                  onClick={() => setSelected(thread)}
                  aria-current={selected?.id === thread.id ? "true" : undefined}
                  className={`w-full rounded-md border p-3 text-left text-sm ${
                    selected?.id === thread.id ? "bg-muted" : "hover:bg-muted/50"
                  }`}
                >
                  <span className="block font-medium">
                    {thread.customer_name ?? thread.customer_phone}
                  </span>
                  <span className="block text-xs text-muted-foreground">
                    {formatTime(thread.last_message_at)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div>
          {!selected ? (
            <p className="text-sm text-muted-foreground">
              Pilih satu percakapan untuk membaca isinya.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <h2 className="font-medium">
                  {selected.customer_name ?? selected.customer_phone}
                </h2>
                {selected.detected_language ? (
                  <Badge variant="secondary">{selected.detected_language}</Badge>
                ) : null}
              </div>
              <DataState
                loading={messages.loading}
                error={messages.error}
                empty={messages.items.length === 0}
                emptyLabel="Belum ada pesan."
              />
              <ol className="space-y-2">
                {messages.items.map((message) => (
                  <li
                    key={message.id}
                    className={`max-w-[80%] rounded-lg border p-3 text-sm ${
                      message.direction === "outbound" ? "ml-auto bg-muted" : ""
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{message.content}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {formatTime(message.created_at)}
                      {message.direction === "outbound"
                        ? // No model means the pipeline sent the fallback, not a generated
                          // answer (E4-S3) — worth seeing when a thread reads oddly.
                          ` · ${message.ai_model ?? "fallback"}`
                        : ""}
                    </p>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
