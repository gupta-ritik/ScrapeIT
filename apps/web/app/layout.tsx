import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./style.css";

export const metadata: Metadata = {
  title: "ScrapeIT | Compare shopping prices",
  description: "Compare retailer offers for the same product variant and track prices.",
  other: { "page-type": "software", "site-kind": "software" },
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en" data-type="software"><body>{children}</body></html>;
}
