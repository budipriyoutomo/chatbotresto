"use client";

/** One place for "loading / failed / nothing here yet", so screens do not each invent one. */
export function DataState({
  loading,
  error,
  empty,
  emptyLabel = "Belum ada data.",
}: {
  loading: boolean;
  error: string | null;
  empty: boolean;
  emptyLabel?: string;
}) {
  if (loading) return <p className="py-6 text-sm text-muted-foreground">Memuat…</p>;
  if (error)
    return (
      <p role="alert" className="py-6 text-sm text-red-600">
        {error}
      </p>
    );
  if (empty) return <p className="py-6 text-sm text-muted-foreground">{emptyLabel}</p>;
  return null;
}
