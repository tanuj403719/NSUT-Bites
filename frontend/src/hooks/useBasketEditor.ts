import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { useReplaceBasket } from "@/hooks/useCampusDrops";
import type { BasketResponse } from "@/types/api";
import { toApiError } from "@/utils/errors";

const SAVE_DELAY_MS = 450;

// Turns the server's basket lines into a { menuItemId: quantity } map.
function quantitiesOf(basket: BasketResponse | undefined): Record<string, number> {
  return Object.fromEntries((basket?.items ?? []).map((line) => [line.menu_item_id, line.quantity]));
}

// Edits a basket smoothly: taps change the numbers on screen at once, and ONE PUT with only dish ids and
// quantities is sent after the taps stop. The screen shows "server basket + unsaved local edits"; once the
// backend answers, the local edits are dropped and its answer (prices, totals, status) is shown.
// On an error the local edits are dropped too, so the numbers snap back to the server's basket.
export function useBasketEditor(dropId: string, basket: BasketResponse | undefined) {
  const replace = useReplaceBasket(dropId);
  const serverQuantities = useMemo(() => quantitiesOf(basket), [basket]);
  const [localEdits, setLocalEdits] = useState<Record<string, number> | null>(null);
  const [scheduled, setScheduled] = useState(false);
  const timer = useRef<number | null>(null);
  const editVersion = useRef(0);
  const pending = useRef<Record<string, number> | null>(null);
  const basketRef = useRef(basket);
  useEffect(() => {
    basketRef.current = basket;
  }, [basket]);

  // Sends the pending quantities (only lines above zero) as the new basket.
  const save = useCallback(() => {
    timer.current = null;
    setScheduled(false);
    const toSend = pending.current;
    if (!toSend) return;
    const sentVersion = editVersion.current;
    const wasConfirmed = basketRef.current?.status === "confirmed";
    const items = Object.entries(toSend)
      .filter(([, quantity]) => quantity > 0)
      .map(([menu_item_id, quantity]) => ({ menu_item_id, quantity }));
    replace.mutate(items, {
      onSuccess: (saved) => {
        if (wasConfirmed && saved.status === "draft") toast.info(saved.message);
        if (editVersion.current === sentVersion) {
          pending.current = null;
          setLocalEdits(null);
        }
      },
      onError: (error) => {
        toast.error(toApiError(error).message);
        pending.current = null;
        setLocalEdits(null);
      },
    });
  }, [replace]);

  // Always call the newest save function.
  const saveRef = useRef(save);
  useEffect(() => {
    saveRef.current = save;
  }, [save]);

  // Changes one dish's quantity now and (re)starts the short save timer.
  const setQuantity = useCallback((menuItemId: string, quantity: number) => {
    editVersion.current += 1;
    const base = pending.current ?? quantitiesOf(basketRef.current);
    pending.current = { ...base, [menuItemId]: Math.max(0, quantity) };
    setLocalEdits(pending.current);
    setScheduled(true);
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => saveRef.current(), SAVE_DELAY_MS);
  }, []);

  // If the student leaves the page with an unsaved change, send it right away instead of losing it.
  useEffect(
    () => () => {
      if (timer.current) {
        window.clearTimeout(timer.current);
        timer.current = null;
        saveRef.current();
      }
    },
    [],
  );

  return { quantities: localEdits ?? serverQuantities, setQuantity, saving: scheduled || replace.isPending };
}
