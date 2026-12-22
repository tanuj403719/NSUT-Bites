import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PunchCard } from "@/components/campus-finds/PunchCard";
import { PriceFacts } from "@/components/campus-finds/PriceFacts";
import { SeatStrip } from "@/components/campus-drops/SeatStrip";
import { apiClient } from "@/services/apiClient";
import { replaceBasket } from "@/services/campusDropService";

describe("PunchCard", () => {
  it("shows exactly the backend's verified and required counts", () => {
    render(<PunchCard findId="f1" verified={2} required={3} published={false} />);
    expect(screen.getByRole("list", { name: "2 of 3 purchases verified" })).toBeInTheDocument();
    expect(screen.getByText("Purchase 3 not yet verified")).toBeInTheDocument();
  });
  it("says Repeat-3 verified when published", () => {
    render(<PunchCard findId="f2" verified={3} required={3} published />);
    expect(screen.getByRole("list", { name: "Repeat-3 verified" })).toBeInTheDocument();
  });
});

describe("SeatStrip", () => {
  it("shows the goal as a goal, never as a minimum", () => {
    const { container } = render(<SeatStrip joined={1} target={5} capacity={10} />);
    expect(container.textContent).toContain("1 joined");
    expect(container.textContent).toContain("goal 5");
    expect(container.textContent).toContain("9 places left");
    expect(container.textContent?.toLowerCase()).not.toMatch(/minimum|needs? \d|required/);
  });
});

describe("PriceFacts", () => {
  it("never shows a whole-order total as the dish price", () => {
    const { container } = render(<PriceFacts find={{ item_price_paise: null, order_total_paise: 42000, discount_paise: null, quantity: 1 }} />);
    expect(container.textContent).toContain("Whole order");
    expect(container.textContent).toContain("dish price unknown");
    expect(container.textContent).not.toContain("paid for the dish");
  });
});

describe("basket requests", () => {
  it("send only dish ids and quantities (never prices or totals)", async () => {
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({ data: {} });
    const forged = { menu_item_id: "dish-1", quantity: 2, unit_price_paise: 1, line_total_paise: 2 } as never;
    await replaceBasket("drop-1", [forged]);
    expect(put).toHaveBeenCalledWith("/campus-drops/drop-1/basket", { items: [{ menu_item_id: "dish-1", quantity: 2 }] });
    put.mockRestore();
  });
});
