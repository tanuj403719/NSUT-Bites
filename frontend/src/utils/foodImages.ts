import cholePhoto from "@/assets/food/chole-bhature.webp";
import chaiPhoto from "@/assets/food/chai.webp";
import momosPhoto from "@/assets/food/veg-momos.webp";
import paneerRollPhoto from "@/assets/food/paneer-roll.webp";
import pavBhajiPhoto from "@/assets/food/pav-bhaji.webp";
import samosaPhoto from "@/assets/food/samosa.webp";

// Bundled, licensed ILLUSTRATIVE photos (see assets/food/credits.json). Used only for simulated Campus Drop
// dishes whose name clearly matches; never for real restaurant dishes or Campus Find reviews.
const MATCHES: { pattern: RegExp; src: string; alt: string }[] = [
  { pattern: /paneer\s*(kathi\s*)?roll/i, src: paneerRollPhoto, alt: "Illustrative photo of a paneer roll" },
  { pattern: /chole\s*bhature/i, src: cholePhoto, alt: "Illustrative photo of chole bhature" },
  { pattern: /momo/i, src: momosPhoto, alt: "Illustrative photo of vegetable momos" },
  { pattern: /pav\s*bhaji/i, src: pavBhajiPhoto, alt: "Illustrative photo of pav bhaji" },
  { pattern: /samosa/i, src: samosaPhoto, alt: "Illustrative photo of samosas" },
  { pattern: /\bchai\b/i, src: chaiPhoto, alt: "Illustrative photo of a cup of chai" },
];

// Finds an illustrative photo for a simulated dish name, or null (then a typographic tile is shown).
export function illustrativePhotoFor(dishName: string): { src: string; alt: string } | null {
  const match = MATCHES.find((entry) => entry.pattern.test(dishName));
  return match ? { src: match.src, alt: match.alt } : null;
}
