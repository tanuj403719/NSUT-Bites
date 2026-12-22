import { Ban, CheckCheck, MapPin, Plus, UtensilsCrossed } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { SeatStrip } from "@/components/campus-drops/SeatStrip";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageHeader } from "@/components/layout/PageHeader";
import { SimulatedPriceTag } from "@/components/swiggy/SourceTag";
import { Button } from "@/components/ui/Button";
import { FilterChip } from "@/components/ui/Chip";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Dialog } from "@/components/ui/Dialog";
import { FieldShell, SelectInput, TextArea, TextInput } from "@/components/ui/Field";
import { Skeleton } from "@/components/ui/Skeleton";
import { DropStatusPill } from "@/components/ui/StatusPill";
import { VegMark } from "@/components/ui/VegMark";
import { useAddMenuItem, useCancelDrop, useCreateDrop, useDropMenu, useDrops, useFinalizeDrop, usePickupPoints } from "@/hooks/useCampusDrops";
import { LIMITS, type CampusDropResponse, type DropStatus, type PickupPointResponse } from "@/types/api";
import { formatPaise, rupeesInputToPaise } from "@/utils/money";
import { formatDayTime, formatWindow, kolkataInputValue, kolkataLocalInputToIso } from "@/utils/time";
import { toApiError } from "@/utils/errors";

// ---------- create drop ----------

// The "create Campus Drop" form. Times are typed as India (Asia/Kolkata) time and sent with +05:30.
function CreateDropDialog({ open, onOpenChange, points }: { open: boolean; onOpenChange: (open: boolean) => void; points: PickupPointResponse[] }) {
  const create = useCreateDrop();
  const [form, setForm] = useState(() => ({
    title: "", pickupPointId: points[0]?.id ?? "", restaurantId: "", restaurantName: "",
    cutoff: kolkataInputValue(60), start: kolkataInputValue(90), end: kolkataInputValue(120),
    target: "5", capacity: "10", fee: "60",
  }));
  const [error, setError] = useState<string | null>(null);
  const update = (key: keyof typeof form) => (value: string) => setForm((current) => ({ ...current, [key]: value }));

  // Checks the form like the backend does, then creates the drop.
  function submit(event: FormEvent) {
    event.preventDefault();
    const cutoff = kolkataLocalInputToIso(form.cutoff);
    const start = kolkataLocalInputToIso(form.start);
    const end = kolkataLocalInputToIso(form.end);
    const target = Number(form.target);
    const capacity = Number(form.capacity);
    const feePaise = rupeesInputToPaise(form.fee);
    if (!form.title.trim() || !form.restaurantId.trim() || !form.restaurantName.trim() || !form.pickupPointId) return setError("Fill in the title, pickup point and restaurant.");
    if (!cutoff || !start || !end) return setError("Enter all three times.");
    if (!(cutoff < start && start < end)) return setError("The cutoff must be before pickup starts, and pickup must start before it ends.");
    if (!Number.isInteger(target) || !Number.isInteger(capacity) || target < 1 || capacity < target) return setError("Capacity must be a whole number at least as big as the goal.");
    if (feePaise === null || feePaise > LIMITS.deliveryFeePaiseMax) return setError("Enter the delivery estimate in rupees, up to ₹1,000.");
    setError(null);
    create.mutate(
      {
        title: form.title.trim(), pickup_point_id: form.pickupPointId, restaurant_id: form.restaurantId.trim(), restaurant_name: form.restaurantName.trim(),
        booking_cutoff: cutoff, pickup_start: start, pickup_end: end, target_participants: target, capacity, estimated_delivery_fee_paise: feePaise,
      },
      {
        onSuccess: (drop) => { toast.success(drop.message); onOpenChange(false); },
        onError: (err) => setError(toApiError(err).message),
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Create a Campus Drop" description="Times are India time (Asia/Kolkata). Restaurant details you type are not verified with Swiggy.">
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        <FieldShell label="Title">{({ inputId }) => <TextInput autoComplete="off" id={inputId} value={form.title} maxLength={LIMITS.dropTitleMax} onChange={(e) => update("title")(e.target.value)} placeholder="Lunch Campus Drop" />}</FieldShell>
        <FieldShell label="Pickup point">
          {({ inputId }) => (
            <SelectInput id={inputId} value={form.pickupPointId} onChange={(e) => update("pickupPointId")(e.target.value)}>
              {points.map((point) => <option key={point.id} value={point.id}>{point.name}</option>)}
            </SelectInput>
          )}
        </FieldShell>
        <div className="grid gap-4 sm:grid-cols-2">
          <FieldShell label="Restaurant name">{({ inputId }) => <TextInput autoComplete="off" id={inputId} value={form.restaurantName} maxLength={LIMITS.restaurantNameMax} onChange={(e) => update("restaurantName")(e.target.value)} placeholder="Demo Kitchen (fictional)" />}</FieldShell>
          <FieldShell label="Restaurant ID" hint="Any stable id, e.g. demo-kitchen-1.">{({ inputId, describedBy }) => <TextInput autoComplete="off" id={inputId} value={form.restaurantId} maxLength={LIMITS.restaurantIdMax} spellCheck={false} onChange={(e) => update("restaurantId")(e.target.value)} aria-describedby={describedBy} />}</FieldShell>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <FieldShell label="Booking cutoff">{({ inputId }) => <TextInput id={inputId} type="datetime-local" value={form.cutoff} onChange={(e) => update("cutoff")(e.target.value)} />}</FieldShell>
          <FieldShell label="Pickup starts">{({ inputId }) => <TextInput id={inputId} type="datetime-local" value={form.start} onChange={(e) => update("start")(e.target.value)} />}</FieldShell>
          <FieldShell label="Pickup ends">{({ inputId }) => <TextInput id={inputId} type="datetime-local" value={form.end} onChange={(e) => update("end")(e.target.value)} />}</FieldShell>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <FieldShell label="Goal (students)" hint="An efficiency goal, not a minimum.">{({ inputId, describedBy }) => <TextInput id={inputId} type="number" inputMode="numeric" min={1} value={form.target} onChange={(e) => update("target")(e.target.value)} aria-describedby={describedBy} />}</FieldShell>
          <FieldShell label="Capacity">{({ inputId }) => <TextInput id={inputId} type="number" inputMode="numeric" min={1} value={form.capacity} onChange={(e) => update("capacity")(e.target.value)} />}</FieldShell>
          <FieldShell label="Delivery estimate (₹)" hint="Hypothetical group cost.">{({ inputId, describedBy }) => <TextInput autoComplete="off" id={inputId} inputMode="decimal" value={form.fee} onChange={(e) => update("fee")(e.target.value)} aria-describedby={describedBy} />}</FieldShell>
        </div>
        {error ? <p role="alert" className="rounded-[var(--radius-control)] bg-red-tint px-4 py-3 text-sm font-medium text-red">{error}</p> : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" loading={create.isPending} loadingText="Creating…">Create drop</Button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------- menu ----------

// Shows a drop's simulated menu and lets the operator add a dish (price typed in rupees, sent as paise).
function MenuDialog({ drop, onClose }: { drop: CampusDropResponse; onClose: () => void }) {
  const menu = useDropMenu(drop.id, true);
  const add = useAddMenuItem(drop.id);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [veg, setVeg] = useState<"" | "veg" | "nonveg">("veg");
  const [available, setAvailable] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const canAdd = drop.booking_open;

  // Validates and adds the dish; the backend marks it "operator_simulated", never a Swiggy price.
  function submit(event: FormEvent) {
    event.preventDefault();
    const pricePaise = rupeesInputToPaise(price);
    if (!name.trim()) return setError("Enter the dish name.");
    if (pricePaise === null || pricePaise > LIMITS.menuPricePaiseMax) return setError("Enter a price in rupees, like 89 or 89.50.");
    setError(null);
    add.mutate(
      { name: name.trim(), description: description.trim() || null, price_paise: pricePaise, is_veg: veg === "" ? null : veg === "veg", is_available: available },
      {
        onSuccess: (item) => { toast.success(`${item.name} added.`); setName(""); setDescription(""); setPrice(""); },
        onError: (err) => setError(toApiError(err).message),
      },
    );
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={`Menu · ${drop.restaurant_name}`} description="Simulated menu. Prices are set here in rupees and are not Swiggy prices.">
      <div className="flex flex-col gap-5">
        {menu.isPending ? <Skeleton className="h-24 w-full" /> : menu.isError ? <ErrorState error={toApiError(menu.error)} onRetry={() => void menu.refetch()} compact /> : menu.data.items.length === 0 ? (
          <p className="text-sm text-ink-2">No dishes yet.</p>
        ) : (
          <ul className="divide-y divide-line rounded-[var(--radius-control)] border border-line">
            {menu.data.items.map((item) => (
              <li key={item.id} className="flex items-center gap-3 px-3 py-2.5 text-sm">
                <VegMark isVeg={item.is_veg} />
                <span className="min-w-0 flex-1 truncate font-semibold">{item.name}</span>
                {!item.is_available ? <span className="text-ink-3">Unavailable</span> : null}
                <span className="tabular font-semibold">{formatPaise(item.price_paise)}</span>
              </li>
            ))}
          </ul>
        )}
        {canAdd ? (
          <form onSubmit={submit} noValidate className="flex flex-col gap-3 rounded-[var(--radius-control)] bg-kraft p-4">
            <p className="font-semibold">Add a dish <SimulatedPriceTag demo={false} /></p>
            <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_8rem]">
              <FieldShell label="Dish name">{({ inputId }) => <TextInput autoComplete="off" id={inputId} value={name} maxLength={LIMITS.menuNameMax} onChange={(e) => setName(e.target.value)} />}</FieldShell>
              <FieldShell label="Price (₹)">{({ inputId }) => <TextInput autoComplete="off" id={inputId} inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="89" />}</FieldShell>
            </div>
            <FieldShell label="Description" optional>{({ inputId }) => <TextArea id={inputId} rows={2} className="min-h-0" value={description} maxLength={LIMITS.menuDescriptionMax} onChange={(e) => setDescription(e.target.value)} />}</FieldShell>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-sm font-semibold">Type
                <SelectInput value={veg} onChange={(e) => setVeg(e.target.value as typeof veg)} className="h-10 w-36">
                  <option value="veg">Vegetarian</option><option value="nonveg">Non-vegetarian</option><option value="">Not stated</option>
                </SelectInput>
              </label>
              <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={available} onChange={(e) => setAvailable(e.target.checked)} className="size-4 accent-[var(--color-orange-ink)]" /> Available</label>
            </div>
            {error ? <p role="alert" className="text-sm font-medium text-red">{error}</p> : null}
            <Button type="submit" className="w-fit" loading={add.isPending} loadingText="Adding…"><Plus className="size-4" aria-hidden /> Add dish</Button>
          </form>
        ) : <p className="text-sm text-ink-2">Dishes can only be added while booking is open.</p>}
      </div>
    </Dialog>
  );
}

// ---------- drop row ----------

// One drop in the operator list with its counts and the actions the backend allows for its state.
function OperatorDropRow({ drop, onMenu, onFinalize, onCancel }: { drop: CampusDropResponse; onMenu: () => void; onFinalize: () => void; onCancel: () => void }) {
  const finalizable = drop.status === "open";
  const cancellable = drop.status === "open" || drop.status === "locked";
  return (
    <article className="flex flex-col gap-4 rounded-[var(--radius-card)] bg-surface p-5 shadow-[var(--shadow-card)] lg:flex-row lg:items-center">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2"><DropStatusPill status={drop.status} bookingOpen={drop.booking_open} /><span className="text-[0.8125rem] text-ink-3">Fee estimate {formatPaise(drop.estimated_delivery_fee_paise)}{drop.finalized_basket_count !== null ? ` · ${drop.finalized_basket_count} finalized basket${drop.finalized_basket_count === 1 ? "" : "s"}` : ""}</span></div>
        <h3 className="mt-1 truncate text-lg font-bold">{drop.restaurant_name} <span className="font-sans text-sm font-medium text-ink-2">· {drop.title}</span></h3>
        <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">
          <span className="inline-flex items-center gap-1"><MapPin className="size-3.5" aria-hidden />{drop.pickup_point.name}</span>
          <span className="tabular">Cutoff {formatDayTime(drop.booking_cutoff)}</span>
          <span className="tabular">Pickup {formatWindow(drop.pickup_start, drop.pickup_end)}</span>
        </p>
      </div>
      <SeatStrip joined={drop.participant_count} target={drop.target_participants} capacity={drop.capacity} compact className="lg:w-64" />
      <div className="flex flex-wrap gap-2 lg:w-auto">
        <Button size="sm" variant="secondary" onClick={onMenu}><UtensilsCrossed className="size-4" aria-hidden /> Menu</Button>
        {finalizable ? <Button size="sm" onClick={onFinalize} disabled={drop.booking_open} title={drop.booking_open ? "Available after the booking cutoff" : undefined}><CheckCheck className="size-4" aria-hidden /> Finalize</Button> : null}
        {cancellable ? <Button size="sm" variant="danger" onClick={onCancel}><Ban className="size-4" aria-hidden /> Cancel</Button> : null}
      </div>
    </article>
  );
}

const STATUS_TABS: { value: DropStatus | undefined; label: string }[] = [
  { value: "open", label: "Open" }, { value: "locked", label: "Locked" }, { value: "closed_empty", label: "Closed empty" }, { value: "cancelled", label: "Cancelled" }, { value: undefined, label: "All" },
];

// The operator dashboard: pickup points, every drop with its counts, and create / menu / finalize / cancel.
export function OperatorDashboardPage() {
  const [status, setStatus] = useState<DropStatus | undefined>("open");
  const points = usePickupPoints();
  const drops = useDrops({ status });
  const finalize = useFinalizeDrop();
  const cancel = useCancelDrop();
  const [creating, setCreating] = useState(false);
  const [menuDrop, setMenuDrop] = useState<CampusDropResponse | null>(null);
  const [finalizeDrop, setFinalizeDrop] = useState<CampusDropResponse | null>(null);
  const [cancelDrop, setCancelDrop] = useState<CampusDropResponse | null>(null);
  const [reason, setReason] = useState("");
  const reasonLength = reason.trim().length;

  return (
    <>
      <PageHeader
        title="Operator dashboard"
        description="Schedule Campus Drops, set their simulated menus, and close booking after the cutoff."
        actions={<Button onClick={() => setCreating(true)} disabled={!points.data?.items.length}><Plus className="size-4" aria-hidden /> Create drop</Button>}
      />

      <section aria-labelledby="points-heading" className="mb-8 rounded-[var(--radius-card)] bg-kraft p-5">
        <h2 id="points-heading" className="text-lg font-bold">Pickup points</h2>
        {points.isPending ? <Skeleton className="mt-3 h-10 w-full" /> : points.isError ? <ErrorState error={toApiError(points.error)} onRetry={() => void points.refetch()} compact /> : (
          <ul className="mt-3 grid gap-2 sm:grid-cols-3">
            {points.data.items.map((point) => (
              <li key={point.id} className="rounded-[var(--radius-control)] bg-surface px-3 py-2.5">
                <p className="flex items-center gap-1.5 font-semibold"><MapPin className="size-4 text-orange-ink" aria-hidden />{point.name}</p>
                <p className="mt-0.5 text-[0.8125rem] text-ink-2">Proposed prototype location</p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter drops by status">
        {STATUS_TABS.map((tab) => <FilterChip key={tab.label} selected={status === tab.value} onClick={() => setStatus(tab.value)}>{tab.label}</FilterChip>)}
      </div>
      {drops.isPending ? <div className="space-y-3">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-28 w-full rounded-[var(--radius-card)]" />)}</div>
        : drops.isError ? <ErrorState error={toApiError(drops.error)} onRetry={() => void drops.refetch()} />
        : drops.data.items.length === 0 ? <EmptyState title="No drops in this list" action={<Button variant="secondary" onClick={() => setCreating(true)}>Create a drop</Button>}>Create a drop at one of the pickup points above.</EmptyState>
        : (
          <ul className="flex flex-col gap-3">
            {drops.data.items.map((drop) => (
              <li key={drop.id}><OperatorDropRow drop={drop} onMenu={() => setMenuDrop(drop)} onFinalize={() => setFinalizeDrop(drop)} onCancel={() => { setReason(""); setCancelDrop(drop); }} /></li>
            ))}
          </ul>
        )}

      {creating && points.data ? <CreateDropDialog open onOpenChange={setCreating} points={points.data.items} /> : null}
      {menuDrop ? <MenuDialog drop={menuDrop} onClose={() => setMenuDrop(null)} /> : null}
      <ConfirmDialog
        open={finalizeDrop !== null}
        onOpenChange={(open) => !open && setFinalizeDrop(null)}
        title="Finalize this drop?"
        description="Booking closes for good. One or more students → the drop is locked and every confirmed basket gets a frozen simulated estimate. Nobody → closed as empty. A drop is never cancelled for low demand."
        confirmLabel="Finalize"
        loading={finalize.isPending}
        onConfirm={() => finalizeDrop && finalize.mutate(finalizeDrop.id, {
          onSuccess: (result) => { toast.success(result.message); setFinalizeDrop(null); },
          onError: (error) => toast.error(toApiError(error).message),
        })}
      />
      <ConfirmDialog
        open={cancelDrop !== null}
        onOpenChange={(open) => !open && setCancelDrop(null)}
        title="Cancel this drop?"
        description="Only for an exceptional operational reason (for example, the pickup point is unavailable). Low demand is never a reason to cancel."
        confirmLabel="Cancel drop"
        destructive
        confirmDisabled={reasonLength < LIMITS.cancelReasonMin || reasonLength > LIMITS.cancelReasonMax}
        loading={cancel.isPending}
        onConfirm={() => cancelDrop && cancel.mutate({ dropId: cancelDrop.id, body: { reason: reason.trim() } }, {
          onSuccess: (result) => { toast.success(result.message); setCancelDrop(null); },
          onError: (error) => toast.error(toApiError(error).message),
        })}
      >
        <FieldShell label="Reason" hint={`${reasonLength}/${LIMITS.cancelReasonMax} — at least ${LIMITS.cancelReasonMin} characters.`}>
          {({ inputId, describedBy }) => <TextArea id={inputId} rows={3} className="min-h-0" value={reason} maxLength={LIMITS.cancelReasonMax} onChange={(e) => setReason(e.target.value)} aria-describedby={describedBy} />}
        </FieldShell>
      </ConfirmDialog>
    </>
  );
}
