import { KeyRound, Loader2, Plus, RefreshCw, RotateCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { CopyButton } from "@/components/copy-button";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Skeleton } from "@/components/ui";
import { api, type DeviceList, type RangeKey } from "@/lib/api";
import { cn, formatDateTime, formatMs, formatPercent } from "@/lib/utils";

export function DevicesView({ range }: { range: RangeKey }) {
  const [adminToken, setAdminToken] = useState(() => localStorage.getItem("wm-admin-token") ?? "");
  const [list, setList] = useState<DeviceList | null>(null);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [issued, setIssued] = useState<{ label: string; key: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setList(await api.devices(range));
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    void load();
  }, [load]);

  function persistToken(value: string) {
    setAdminToken(value);
    localStorage.setItem("wm-admin-token", value);
  }

  async function create() {
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      const created = await api.createDevice(name.trim(), location.trim(), adminToken.trim());
      setIssued({ label: created.device.name, key: created.api_key });
      setName("");
      setLocation("");
      toast.success("Device registered", { description: "The key is shown once below." });
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Could not register device");
    } finally {
      setBusy(false);
    }
  }

  async function rotate(deviceId: string, deviceName: string) {
    setBusy(true);
    try {
      const rotated = await api.rotateDevice(deviceId, adminToken.trim());
      setIssued({ label: deviceName, key: rotated.api_key });
      toast.success("Key rotated", { description: "The previous key is now revoked." });
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Could not rotate key");
    } finally {
      setBusy(false);
    }
  }

  async function remove(deviceId: string, deviceName: string) {
    setBusy(true);
    try {
      await api.deleteDevice(deviceId, adminToken.trim());
      toast.success(`Removed ${deviceName}`);
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Could not remove device");
    } finally {
      setBusy(false);
    }
  }

  const adminEnabled = list?.admin_enabled ?? false;
  const devices = list?.items ?? [];

  return (
    <div className="space-y-2">
      {issued && (
        <Card className="border-warn/40 bg-warn-soft">
          <CardContent className="flex items-start gap-3 pt-2.5">
            <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
            <div className="min-w-0 flex-1">
              <div className="text-[12px] font-semibold text-warn">
                API key for {issued.label} — shown once
              </div>
              <div className="num mt-1 flex items-center gap-2 break-all rounded border border-warn/30 bg-background px-2 py-1 text-[11px]">
                {issued.key}
                <CopyButton value={issued.key} label="API key copied" className="opacity-100" />
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground">
                Only a hash is stored, so this cannot be recovered. Copy it into the device now.
              </div>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setIssued(null)}>
              Dismiss
            </Button>
          </CardContent>
        </Card>
      )}

      {error && (
        <div className="rounded-md border border-crit/30 bg-crit-soft px-3 py-1.5 text-[12px] text-crit">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-2 xl:grid-cols-12">
        <div className="xl:col-span-4">
          <Card className="h-full">
            <CardHeader>
              <CardTitle>Register a device</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              <label className="block text-[11px] text-muted-foreground">
                Admin token
                <input
                  type="password"
                  value={adminToken}
                  onChange={(event) => persistToken(event.target.value)}
                  placeholder="OCR_ADMIN_TOKEN"
                  className="num mt-0.5 h-7 w-full rounded-md border border-border bg-background px-2 text-[11px] text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              {!adminEnabled && !loading && (
                <p className="rounded border border-border bg-secondary/60 px-2 py-1 text-[11px] text-muted-foreground">
                  Management is disabled on the server. Set <span className="num">OCR_ADMIN_TOKEN</span> and
                  restart to enable it.
                </p>
              )}

              <label className="block text-[11px] text-muted-foreground">
                Device name
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="gate-north-01"
                  className="mt-0.5 h-7 w-full rounded-md border border-border bg-background px-2 text-[11px] text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              <label className="block text-[11px] text-muted-foreground">
                Location
                <input
                  value={location}
                  onChange={(event) => setLocation(event.target.value)}
                  placeholder="north building, floor 2"
                  className="mt-0.5 h-7 w-full rounded-md border border-border bg-background px-2 text-[11px] text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              <div className="flex items-center gap-1.5">
                <Button onClick={create} disabled={!adminEnabled || !name.trim() || busy}>
                  {busy ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Plus className="mr-1 h-3.5 w-3.5" />}
                  Register
                </Button>
                <Button variant="outline" size="sm" onClick={() => void load()}>
                  <RefreshCw className="mr-1 h-3 w-3" />
                  Refresh
                </Button>
              </div>

              {list?.require_api_key && (
                <p className="text-[11px] text-muted-foreground">
                  Keys are enforced: OCR requests without a valid key are rejected with 401.
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="xl:col-span-8">
          <Card className="h-full">
            <CardHeader>
              <CardTitle>Edge devices</CardTitle>
              <span className="num text-[11px] text-muted-foreground">
                online = seen within {list?.online_window_seconds ?? 300}s
              </span>
            </CardHeader>
            <CardContent className="px-0 pb-0">
              {loading && devices.length === 0 ? (
                <div className="space-y-1 px-3 pb-3">
                  {Array.from({ length: 3 }).map((_, index) => (
                    <Skeleton key={index} className="h-7 w-full" />
                  ))}
                </div>
              ) : devices.length === 0 ? (
                <div className="px-3 pb-8 pt-4 text-center">
                  <div className="text-[12px] font-medium">No edge devices registered</div>
                  <div className="mt-0.5 text-[11px] text-muted-foreground">
                    Register one to issue an API key and see per-device traffic.
                  </div>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse">
                    <thead>
                      <tr className="border-y border-border bg-secondary/50">
                        {["Device", "Status", "Key", "Requests", "Rejection", "p95", "Last seen", ""].map((header) => (
                          <th
                            key={header}
                            className="px-3 py-1.5 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground"
                          >
                            {header}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {devices.map((device) => (
                        <tr key={device.id} className="group/row border-b border-border last:border-0 hover:bg-accent/50">
                          <td className="px-3 py-1.5">
                            <div className="text-[12px] font-medium">{device.name}</div>
                            <div className="text-[11px] text-muted-foreground">{device.location || "—"}</div>
                          </td>
                          <td className="px-3 py-1.5">
                            {device.revoked ? (
                              <Badge tone="neutral">revoked</Badge>
                            ) : device.online ? (
                              <Badge tone="ok">online</Badge>
                            ) : (
                              <Badge tone="warn">offline</Badge>
                            )}
                          </td>
                          <td className="px-3 py-1.5">
                            <span className="num flex items-center gap-1 text-[11px] text-muted-foreground">
                              {device.key_masked}
                              <CopyButton value={device.key_masked} label="Masked key copied" />
                            </span>
                          </td>
                          <td className="num px-3 py-1.5 text-[12px]">{device.requests}</td>
                          <td className={cn("num px-3 py-1.5 text-[12px]", device.rejection_rate > 0.2 && "text-warn")}>
                            {formatPercent(device.rejection_rate)}
                          </td>
                          <td className="num px-3 py-1.5 text-[12px]">{formatMs(device.p95)}</td>
                          <td className="num px-3 py-1.5 text-[11px] text-muted-foreground">
                            {device.last_seen_ms ? formatDateTime(device.last_seen_ms) : "never"}
                          </td>
                          <td className="px-3 py-1.5">
                            <div className="flex items-center justify-end gap-1">
                              <Button
                                variant="ghost"
                                size="icon"
                                title="Rotate key"
                                disabled={!adminEnabled || busy}
                                onClick={() => void rotate(device.id, device.name)}
                              >
                                <RotateCw className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                variant="ghost"
                                size="icon"
                                title="Remove device"
                                disabled={!adminEnabled || busy}
                                onClick={() => void remove(device.id, device.name)}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-crit" />
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}