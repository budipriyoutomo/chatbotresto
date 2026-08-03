"use client";

/**
 * Load a list from the API and keep the three states a screen actually has to render:
 * loading, error, and data. Written once so every screen reports failures the same way.
 *
 * `loading` is *derived*, not stored: each query has an identity, and the hook is loading
 * exactly while the settled result belongs to a different one. That keeps the effect free of
 * synchronous `setState`, which React 19 flags because it cascades an extra render.
 *
 * `ApiError.message` is shown verbatim: the backend already writes human-readable, non-leaking
 * messages (07 §1), so re-wording them here would only add a second place to keep in sync.
 */

import { useCallback, useEffect, useState } from "react";

import { ApiError, type ApiMeta, type ApiResult } from "@/lib/api";

export type ApiListState<T> = {
  items: T[];
  meta: ApiMeta;
  error: string | null;
  loading: boolean;
  reload: () => void;
};

type Settled<T> = { key: string; items: T[]; meta: ApiMeta; error: string | null };

export function useApiList<T>(
  load: () => Promise<ApiResult<T[]>>,
  deps: readonly unknown[],
): ApiListState<T> {
  const [nonce, setNonce] = useState(0);
  const key = JSON.stringify([deps, nonce]);
  const [settled, setSettled] = useState<Settled<T> | null>(null);

  const reload = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    let active = true;
    load()
      .then((result) => {
        // A response that arrives after the inputs changed belongs to a query nobody is
        // looking at any more — dropping it prevents an older result overwriting a newer one.
        if (active) {
          setSettled({ key, items: result.data ?? [], meta: result.meta, error: null });
        }
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setSettled({
          key,
          items: [],
          meta: {},
          error: cause instanceof ApiError ? cause.message : "Terjadi kesalahan.",
        });
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const fresh = settled?.key === key ? settled : null;
  return {
    items: fresh?.items ?? [],
    meta: fresh?.meta ?? {},
    error: fresh?.error ?? null,
    loading: fresh === null,
    reload,
  };
}
