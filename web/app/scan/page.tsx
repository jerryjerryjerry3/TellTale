import type { Metadata } from "next";
import ScanForm from "@/components/ScanForm";

export const metadata: Metadata = { title: "Scan your data · TELLTALE" };

export default function ScanPage() {
  return <ScanForm />;
}
