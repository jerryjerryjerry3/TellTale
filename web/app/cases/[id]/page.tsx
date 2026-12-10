/**
 * /cases/<id>/ : one page per case study.
 *
 * `[id]` in the folder name makes this a dynamic route. Because the site is
 * a static export, Next.js must know every id at build time:
 * generateStaticParams returns them from index.json, and Next builds one
 * HTML page per case.
 */
import type { Metadata } from "next";
import CaseView from "@/components/case/CaseView";
import { getCase, getCases } from "@/lib/data";

export function generateStaticParams() {
  return getCases().map((c) => ({ id: c.id }));
}

// In Next.js 15+, route params arrive as a Promise, hence `await params`.
export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const { summary } = getCase(id);
  return { title: `${summary.name} · TELLTALE`, description: summary.description };
}

export default async function CasePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <CaseView data={getCase(id)} />;
}
