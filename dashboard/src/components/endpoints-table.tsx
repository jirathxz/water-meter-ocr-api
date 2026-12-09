import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type VisibilityState,
} from "@tanstack/react-table";
import { ChevronDown, ChevronUp, Columns3, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import type { EndpointRow } from "@/lib/api";
import { cn, formatMs, formatNumber, formatPercent } from "@/lib/utils";

export function EndpointsTable({
  rows,
  loading,
  onInspectPath,
}: {
  rows: EndpointRow[];
  loading: boolean;
  onInspectPath: (path: string) => void;
}) {
  const [filter, setFilter] = useState("");
  const [showColumns, setShowColumns] = useState(false);
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({
    rejection_rate: true,
    p50: true,
    p99: false,
  });

  const columns = useMemo<ColumnDef<EndpointRow>[]>(
    () => [
      {
        accessorKey: "path",
        header: "Endpoint",
        cell: ({ row }) => (
          <button
            onClick={() => onInspectPath(row.original.path)}
            className="num flex items-center gap-1 text-left text-[12px] hover:underline"
            title="Show traces for this endpoint"
          >
            <span className="truncate">{row.original.path}</span>
            <CopyButton value={row.original.path} label="Endpoint copied" />
          </button>
        ),
      },
      {
        accessorKey: "requests",
        header: "Requests",
        cell: ({ getValue }) => <span className="num">{formatNumber(getValue<number>())}</span>,
      },
      {
        accessorKey: "error_rate",
        header: "5xx rate",
        cell: ({ getValue }) => {
          const value = getValue<number>();
          return (
            <Badge tone={value > 0 ? "crit" : "ok"} className="num">
              {formatPercent(value)}
            </Badge>
          );
        },
      },
      {
        accessorKey: "rejection_rate",
        header: "Rejection",
        cell: ({ getValue }) => <span className="num text-muted-foreground">{formatPercent(getValue<number>())}</span>,
      },
      {
        accessorKey: "p50",
        header: "p50",
        cell: ({ getValue }) => <span className="num">{formatMs(getValue<number>())}</span>,
      },
      {
        accessorKey: "p95",
        header: "p95",
        cell: ({ getValue }) => {
          const value = getValue<number>();
          return (
            <span className={cn("num", value > 2000 && "text-warn")}>{formatMs(value)}</span>
          );
        },
      },
      {
        accessorKey: "p99",
        header: "p99",
        cell: ({ getValue }) => <span className="num text-muted-foreground">{formatMs(getValue<number>())}</span>,
      },
    ],
    [onInspectPath],
  );

  const table = useReactTable({
    data: rows,
    columns,
    state: { columnVisibility, globalFilter: filter },
    onColumnVisibilityChange: setColumnVisibility,
    onGlobalFilterChange: setFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    initialState: { sorting: [{ id: "p95", desc: true }] },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Endpoint performance</CardTitle>
        <div className="flex items-center gap-1.5">
          <div className="relative">
            <Search className="pointer-events-none absolute left-1.5 top-1/2 h-3 w-3 -translate-y-1/2 text-muted-foreground" />
            <input
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="filter path"
              className="num h-7 w-40 rounded-md border border-border bg-background pl-6 pr-2 text-[11px] outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>
          <Button variant="outline" size="sm" onClick={() => setShowColumns((open) => !open)}>
            <Columns3 className="mr-1 h-3 w-3" />
            Columns
          </Button>
        </div>
      </CardHeader>

      {showColumns && (
        <div className="mx-3 mb-2 flex flex-wrap gap-2 rounded-md border border-border p-2">
          {table.getAllLeafColumns().map((column) => (
            <label key={column.id} className="num flex items-center gap-1 text-[11px] text-muted-foreground">
              <input
                type="checkbox"
                checked={column.getIsVisible()}
                onChange={column.getToggleVisibilityHandler()}
                className="h-3 w-3"
              />
              {column.id}
            </label>
          ))}
        </div>
      )}

      <CardContent className="px-0 pb-0">
        {loading && rows.length === 0 ? (
          <div className="space-y-1 px-3 pb-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-7 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="px-3 pb-6 pt-2 text-center text-[12px] text-muted-foreground">
            No endpoints observed in this window.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id} className="border-y border-border bg-secondary/50">
                    {headerGroup.headers.map((header) => {
                      const sorted = header.column.getIsSorted();
                      return (
                        <th
                          key={header.id}
                          onClick={header.column.getToggleSortingHandler()}
                          className="cursor-pointer select-none px-3 py-1.5 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground first:pl-3 last:pr-3"
                        >
                          <span className="inline-flex items-center gap-0.5">
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {sorted === "asc" && <ChevronUp className="h-3 w-3" />}
                            {sorted === "desc" && <ChevronDown className="h-3 w-3" />}
                          </span>
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="group/row border-b border-border last:border-0 hover:bg-accent/50"
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-3 py-1.5 text-[12px] first:pl-3 last:pr-3">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}