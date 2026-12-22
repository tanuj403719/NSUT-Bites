// Money helpers. NSUT Bites amounts are integer paise (100 paise = ₹1) with a KNOWN unit.
// Swiggy amounts with an unconfirmed unit are never converted here (see formatProviderValue).

const rupeeFormatter = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 0 });

// Formats integer paise as rupees: 8900 -> "₹89", 8950 -> "₹89.50". Returns "—" for missing values.
export function formatPaise(paise: number | null | undefined): string {
  if (paise === null || paise === undefined || !Number.isFinite(paise)) return "—";
  const rupees = paise / 100;
  const hasPaise = paise % 100 !== 0;
  const text = hasPaise
    ? new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(rupees)
    : rupeeFormatter.format(rupees);
  return `₹${text}`;
}

// Turns a rupee amount typed by an operator ("89" or "89.5") into integer paise, or null if it is not valid.
// Uses string arithmetic so 0.1 + 0.2 style float errors can never change the amount.
export function rupeesInputToPaise(input: string): number | null {
  const trimmed = input.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) return null;
  const [whole, fraction = ""] = trimmed.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

// Shows a Swiggy value whose unit is NOT confirmed exactly as received (no ₹, no conversion).
export function formatProviderValue(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return typeof value === "number" ? new Intl.NumberFormat("en-IN").format(value) : value;
}
