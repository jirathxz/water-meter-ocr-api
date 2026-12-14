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
      toast.success("ลงทะเบียนอุปกรณ์แล้ว", { description: "คีย์จะแสดงเพียงครั้งเดียวด้านล่าง" });
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "ไม่สามารถลงทะเบียนอุปกรณ์ได้");
    } finally {
      setBusy(false);
    }
  }

  async function rotate(deviceId: string, deviceName: string) {
    setBusy(true);
    try {
      const rotated = await api.rotateDevice(deviceId, adminToken.trim());
      setIssued({ label: deviceName, key: rotated.api_key });
      toast.success("หมุนเปลี่ยนคีย์แล้ว", { description: "คีย์เดิมถูกเพิกถอนทันที" });
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "ไม่สามารถหมุนเปลี่ยนคีย์ได้");
    } finally {
      setBusy(false);
    }
  }

  async function remove(deviceId: string, deviceName: string) {
    setBusy(true);
    try {
      await api.deleteDevice(deviceId, adminToken.trim());
      toast.success(`ลบอุปกรณ์ ${deviceName} แล้ว`);
      await load();
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "ไม่สามารถลบอุปกรณ์ได้");
    } finally {
      setBusy(false);
    }
  }

  const adminEnabled = list?.admin_enabled ?? false;
  const devices = list?.items ?? [];

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {issued && (
        <Card className="bg-warn-soft">
          <CardContent className="flex items-start gap-3 pt-3">
            <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-warn">
                API Key สำหรับ {issued.label} — แสดงเพียงครั้งเดียว
              </div>
              <div className="num mt-1 flex items-center gap-2 break-all rounded-lg bg-background/60 px-2.5 py-1.5 text-2xs">
                {issued.key}
                <CopyButton value={issued.key} label="คัดลอก API Key แล้ว" className="opacity-100" />
              </div>
              <div className="mt-1 text-2xs text-muted-foreground">
                ระบบเก็บเฉพาะค่า Hash จึงไม่สามารถกู้คืนได้ กรุณาคัดลอกไปใส่ในอุปกรณ์ทันที
              </div>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setIssued(null)}>
              ปิด
            </Button>
          </CardContent>
        </Card>
      )}

      {error && (
        <div className="rounded-lg bg-crit-soft px-3.5 py-2 text-xs text-crit">
          {error}
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-2 xl:grid-cols-12">
        <div className="flex flex-col xl:col-span-4">
          <Card className="flex h-full flex-col">
            <CardHeader>
              <CardTitle>ลงทะเบียนอุปกรณ์</CardTitle>
            </CardHeader>
            <CardContent className="flex-1 space-y-2">
              <label className="block text-2xs text-muted-foreground">
                Admin Token
                <input
                  type="password"
                  value={adminToken}
                  onChange={(event) => persistToken(event.target.value)}
                  placeholder="OCR_ADMIN_TOKEN"
                  className="num mt-0.5 h-8 w-full rounded-lg bg-secondary/70 px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              {!adminEnabled && !loading && (
                <p className="rounded-lg bg-secondary/50 px-2.5 py-1.5 text-2xs text-muted-foreground">
                  เซิร์ฟเวอร์ปิดการจัดการไว้ กรุณาตั้งค่า <span className="num">OCR_ADMIN_TOKEN</span> แล้วรีสตาร์ท
                </p>
              )}

              <label className="block text-2xs text-muted-foreground">
                ชื่ออุปกรณ์
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="gate-north-01"
                  className="mt-0.5 h-8 w-full rounded-lg bg-secondary/70 px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              <label className="block text-2xs text-muted-foreground">
                สถานที่ติดตั้ง
                <input
                  value={location}
                  onChange={(event) => setLocation(event.target.value)}
                  placeholder="อาคารเหนือ ชั้น 2"
                  className="mt-0.5 h-8 w-full rounded-lg bg-secondary/70 px-2.5 text-2xs text-foreground outline-none focus-visible:ring-1 focus-visible:ring-ring"
                />
              </label>

              <div className="flex items-center gap-1.5">
                <Button onClick={create} disabled={!adminEnabled || !name.trim() || busy}>
                  {busy ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Plus className="mr-1 h-3.5 w-3.5" />}
                  ลงทะเบียน
                </Button>
                <Button variant="outline" size="sm" onClick={() => void load()}>
                  <RefreshCw className="mr-1 h-3 w-3" />
                  รีเฟรช
                </Button>
              </div>

              {list?.require_api_key && (
                <p className="text-2xs text-muted-foreground">
                  เปิดบังคับใช้คีย์: คำขอ OCR ที่ไม่มีคีย์ถูกต้องจะถูกปฏิเสธด้วย 401
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="flex flex-col xl:col-span-8">
          <Card className="flex h-full flex-col">
            <CardHeader>
              <CardTitle>อุปกรณ์ Edge</CardTitle>
              <span className="num text-2xs text-muted-foreground">
                ออนไลน์ = พบภายใน {list?.online_window_seconds ?? 300} วินาที
              </span>
            </CardHeader>
            <CardContent className="flex-1 overflow-auto px-0 pb-0">
              {loading && devices.length === 0 ? (
                <div className="space-y-1 px-3 pb-3">
                  {Array.from({ length: 3 }).map((_, index) => (
                    <Skeleton key={index} className="h-7 w-full" />
                  ))}
                </div>
              ) : devices.length === 0 ? (
                <div className="flex h-full min-h-[180px] flex-col items-center justify-center px-3 py-8 text-center">
                  <div className="text-xs font-medium">ยังไม่มีอุปกรณ์ Edge ลงทะเบียน</div>
                  <div className="mt-0.5 text-2xs text-muted-foreground">
                    ลงทะเบียนอุปกรณ์เพื่อรับ API Key และดูสถิติรายเครื่อง
                  </div>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] border-collapse">
                    <thead>
                      <tr className="bg-secondary/40">
                        {[
                          { label: "อุปกรณ์", right: false },
                          { label: "สถานะ", right: false },
                          { label: "คีย์", right: false },
                          { label: "คำขอ", right: true },
                          { label: "ปฏิเสธภาพ", right: true },
                          { label: "p95", right: true },
                          { label: "ล่าสุด", right: false },
                          { label: "", right: true },
                        ].map((header) => (
                          <th
                            key={header.label || "actions"}
                            className={cn(
                              "px-3 py-1.5 text-2xs font-semibold uppercase tracking-wide text-muted-foreground",
                              header.right ? "text-right" : "text-left",
                            )}
                          >
                            {header.label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {devices.map((device) => (
                        <tr key={device.id} className="group/row border-b border-border/30 last:border-0 hover:bg-secondary/35">
                          <td className="px-3 py-1.5">
                            <div className="text-xs font-medium">{device.name}</div>
                            <div className="text-2xs text-muted-foreground">{device.location || "—"}</div>
                          </td>
                          <td className="px-3 py-1.5">
                            {device.revoked ? (
                              <Badge tone="neutral">เพิกถอน</Badge>
                            ) : device.online ? (
                              <Badge tone="ok">ออนไลน์</Badge>
                            ) : (
                              <Badge tone="warn">ออฟไลน์</Badge>
                            )}
                          </td>
                          <td className="px-3 py-1.5">
                            <span className="num flex items-center gap-1 text-2xs text-muted-foreground">
                              {device.key_masked}
                              <CopyButton value={device.key_masked} label="Masked key copied" />
                            </span>
                          </td>
                          <td className="num px-3 py-1.5 text-right text-xs">{device.requests}</td>
                          <td
                            className={cn(
                              "num px-3 py-1.5 text-right text-xs",
                              device.rejection_rate > 0.2 && "text-warn",
                            )}
                          >
                            {formatPercent(device.rejection_rate)}
                          </td>
                          <td className="num px-3 py-1.5 text-right text-xs">{formatMs(device.p95)}</td>
                          <td className="num px-3 py-1.5 text-2xs text-muted-foreground">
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