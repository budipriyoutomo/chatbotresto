"use client";

/**
 * E7-S6 — the numbers an operator can act on (03 §10, F12).
 *
 * Rates are shown next to the counts they came from: "10% (2 dari 20)" is actionable, "10%"
 * alone is not, because it hides whether the sample was 20 replies or 2.
 *
 * The "tidak tahu" column is labelled as an estimate on the screen, not only in the API docs.
 * It is recovered by phrase-matching replies, so it undercounts paraphrases — an operator who
 * plots it without knowing that will read a drop as an improvement.
 */

import { useAuth } from "@/components/AuthProvider";
import { DataState } from "@/components/DataState";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useApiList } from "@/hooks/useApiList";
import { listOutletAnalytics, listOutlets } from "@/lib/resourceService";
import type { Outlet, OutletAnalytics } from "@/types/api";

function share(part: number, whole: number, rate: number): string {
  if (whole === 0) return "—";
  return `${(rate * 100).toFixed(1)}% (${part} dari ${whole})`;
}

function ms(value: number | null): string {
  return value === null ? "—" : `${value} ms`;
}

export default function AnalyticsPage() {
  const { user } = useAuth();
  const role = user?.user.role;
  const rows = useApiList<OutletAnalytics>(() => listOutletAnalytics(), [role]);
  const outlets = useApiList<Outlet>(() => listOutlets(), [role]);

  const outletName = (id: string) => outlets.items.find((o) => o.id === id)?.name ?? id;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Analytics</h1>
        <p className="text-sm text-muted-foreground">30 hari terakhir, per outlet.</p>
      </div>

      <DataState
        loading={rows.loading}
        error={rows.error}
        empty={rows.items.length === 0}
        emptyLabel="Belum ada trafik pada periode ini."
      />

      {!rows.loading && !rows.error && rows.items.length > 0 ? (
        <>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Outlet</TableHead>
                  <TableHead>Percakapan</TableHead>
                  <TableHead>Pesan masuk</TableHead>
                  <TableHead>Balasan</TableHead>
                  <TableHead>Gagal dijawab</TableHead>
                  <TableHead>Tidak tahu*</TableHead>
                  <TableHead>Latensi rata²</TableHead>
                  <TableHead>Latensi p95</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.items.map((row) => (
                  <TableRow key={row.outlet_id}>
                    <TableCell>{outletName(row.outlet_id)}</TableCell>
                    <TableCell>{row.conversations}</TableCell>
                    <TableCell>{row.inbound_messages}</TableCell>
                    <TableCell>{row.outbound_messages}</TableCell>
                    <TableCell>
                      {share(row.fallback_replies, row.outbound_messages, row.fallback_rate)}
                    </TableCell>
                    <TableCell>
                      {share(row.unknown_replies, row.outbound_messages, row.unknown_rate)}
                    </TableCell>
                    <TableCell>{ms(row.ai_latency_ms_avg)}</TableCell>
                    <TableCell>{ms(row.ai_latency_ms_p95)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="space-y-1 text-xs text-muted-foreground">
            <p>
              <strong>Gagal dijawab</strong> — sistem tidak mendapat jawaban sama sekali (AI mati
              atau balasan kosong) dan mengirim pesan fallback. Angka ini pasti.
            </p>
            <p>
              <strong>Tidak tahu*</strong> — model menjawab, tapi menolak mengarang karena
              datanya tidak ada. Angka ini <strong>perkiraan</strong>: dikenali dari pilihan kata
              di balasan, jadi parafrase yang tak terdaftar tidak terhitung.
            </p>
          </div>
        </>
      ) : null}
    </div>
  );
}
