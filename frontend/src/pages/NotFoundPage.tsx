import { Link } from "react-router";
import { Button } from "@/components/ui/Button";

// A simple page for unknown addresses.
export function NotFoundPage() {
  return (
    <div className="flex flex-col items-start gap-3 py-10">
      <h1 className="text-2xl font-bold">This page doesn't exist</h1>
      <p className="text-ink-2">The link may be old. Head back to Home.</p>
      <Button asChild variant="secondary"><Link to="/">Go to Home</Link></Button>
    </div>
  );
}
