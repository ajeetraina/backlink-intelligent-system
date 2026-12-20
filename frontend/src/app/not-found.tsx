import Link from "next/link";

export default function NotFound() {
  return (
    <div className="py-24 text-center">
      <p className="text-4xl font-semibold">404</p>
      <p className="mt-2 text-sm text-muted-foreground">This page does not exist.</p>
      <Link href="/" className="mt-4 inline-block text-sm text-primary hover:underline">Back to overview</Link>
    </div>
  );
}
