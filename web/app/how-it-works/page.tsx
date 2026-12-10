/**
 * How it works: plain-English explanations of every method, illustrated
 * with real results from the case studies (read at build time).
 */
import type { Metadata } from "next";
import Link from "next/link";
import DigitChart from "@/components/charts/DigitChart";
import NullChart from "@/components/charts/NullChart";
import { getCase } from "@/lib/data";
import type { CheckResult } from "@/lib/types";

export const metadata: Metadata = { title: "How it works · TELLTALE" };

const SECTIONS = [
  ["pipeline", "The pipeline"],
  ["benford", "Benford's Law"],
  ["tvd", "Total variation distance"],
  ["pvalues", "p-values by simulation"],
  ["bootstrap", "Bootstrapping"],
  ["permutation", "Permutation tests"],
  ["multiple", "Many tests at once"],
  ["forest", "Isolation Forest"],
  ["limitations", "Limitations"],
] as const;

function find(checks: CheckResult[], id: string, column: string | null) {
  return checks.find((c) => c.check_id === id && c.column === column && c.status === "ran");
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="scroll-mt-24 border-t border-line py-12">
      <h2 className="font-display text-4xl">{title}</h2>
      <div className="mt-5 space-y-4 text-[16px] leading-relaxed">{children}</div>
    </section>
  );
}

function Figure({ children }: { children: React.ReactNode }) {
  return <div className="my-6 rounded-xl border border-line bg-surface p-4">{children}</div>;
}

export default function HowItWorks() {
  const pay = getCase("synthetic-payments").checks;
  const sales = getCase("synthetic-sales").checks;
  const benford = find(pay, "benford_first_digit", "amount");
  const lastDigit = find(sales, "last_digit", "revenue");
  const change = find(sales, "change_point", "revenue");

  return (
    <div className="mx-auto grid max-w-6xl gap-10 px-4 pb-10 pt-12 sm:px-6 lg:grid-cols-[13rem_1fr]">
      <nav className="hidden lg:block">
        <ul className="sticky top-24 space-y-2 text-sm text-muted">
          {SECTIONS.map(([id, t]) => <li key={id}><a href={`#${id}`} className="hover:text-ink">{t}</a></li>)}
        </ul>
      </nav>

      <article className="min-w-0 max-w-3xl">
        <p className="eyebrow">How it works</p>
        <h1 className="mt-2 font-display text-5xl">The statistics, in plain English</h1>
        <p className="mt-4 text-lg leading-relaxed text-muted">
          Every TELLTALE finding answers one question: <em>if nothing were wrong, how surprising would this be?</em> Here is how each piece
          answers it, using real results from the case studies.
        </p>

        <Section id="pipeline" title="The pipeline">
          <ol className="list-decimal space-y-2 pl-5">
            <li><b>Profile.</b> Work out what each column holds (number, date, ID or category), clean currency symbols and placeholders like &quot;N/A&quot;, and record every change.</li>
            <li><b>Integrity checks.</b> Rule-like checks: duplicates, impossible dates, reused IDs, bulk inserts, rows where total ≠ quantity × price.</li>
            <li><b>Probability tests.</b> Tests with a p-value: Benford, last digits, round numbers, regular spacing, change over time, payments just under an approval limit.</li>
            <li><b>Anomaly model.</b> Summarise each vendor (or row) as a list of features, and rank how easy each is to isolate from the rest.</li>
            <li><b>Explanations.</b> Turn the three most unusual features into sentences, each next to the typical value.</li>
            <li><b>Report.</b> Export everything as JSON; this website only reads those files.</li>
          </ol>
          <p>
            Each test first checks its own assumptions. If they fail, it is <b>skipped</b> and says why, instead of producing a misleading number.
            For example, Benford&apos;s Law is skipped for a column of quantities from 1 to 20.
          </p>
        </Section>

        <Section id="benford" title="Benford's Law">
          <p>
            In many natural collections of numbers (invoice amounts, populations, river lengths), the first digit is far more often 1 than 9. The
            share starting with digit <i>d</i> is log<sub>10</sub>(1 + 1/<i>d</i>): about 30% start with 1 and under 5% with 9. It happens
            when values spread over several orders of magnitude, e.g. from $20 to $20,000.
          </p>
          <p>
            People inventing numbers tend to spread first digits evenly, so made-up data often drifts towards 11% per digit. Benford only
            applies with enough data (about 300+ values) spread over at least two orders of magnitude, so TELLTALE skips it otherwise.
          </p>
          {benford?.chart?.type === "digits" && (
            <Figure>
              <DigitChart
                labels={benford.chart.labels}
                observed={benford.chart.observed}
                expected={benford.chart.expected}
                ciLow={benford.chart.ci_low}
                ciHigh={benford.chart.ci_high}
                xTitle="first digit"
                expectedLabel="Benford's Law"
                caption="The synthetic vendor payments (6,228 amounts) follow Benford closely, even though a few vendors inside them don't. Column-wide tests can miss problems hidden inside one vendor; that's what the anomaly model is for."
              />
            </Figure>
          )}
        </Section>

        <Section id="tvd" title="Total variation distance (TVD)">
          <p>
            To measure how far one distribution is from another, we use the TVD: add up the absolute differences between the two lists of
            shares and divide by two. It runs from 0 (identical) to 1 (no overlap). If 26% of values start with 1 where Benford expects 30%,
            that digit contributes 4 percentage points to the sum.
          </p>
          <pre className="overflow-x-auto rounded-lg bg-surface-2 p-3 font-mono text-sm">TVD = ½ × Σ |observed share − expected share|</pre>
          <p>
            For Benford we also report Nigrini&apos;s mean absolute deviation (MAD), because it has published thresholds (above 0.015 =
            nonconformity) that don&apos;t depend on sample size.
          </p>
        </Section>

        <Section id="pvalues" title="p-values by simulation">
          <p>
            A TVD of 0.03: is that a lot? It depends on how much TVDs bounce around by chance. So we simulate it: draw 10,000 fake datasets of
            the same size from the expected distribution (the <b>null hypothesis</b>: nothing is wrong), compute each one&apos;s TVD, and see
            where the real TVD falls. The <b>p-value</b> is the share of simulations at least as extreme as the real data.
          </p>
          {lastDigit?.chart?.type === "digits" && (
            <Figure>
              <DigitChart
                labels={lastDigit.chart.labels}
                observed={lastDigit.chart.observed}
                expected={lastDigit.chart.expected}
                ciLow={lastDigit.chart.ci_low}
                ciHigh={lastDigit.chart.ci_high}
                xTitle="last whole-number digit of revenue"
                expectedLabel="uniform (10% each)"
                caption="Tampered sales data: after May 2024, half of all revenue figures were replaced by rounded guesses, so 0 and 5 stand out."
              />
              <div className="mt-6">
                <NullChart dist={lastDigit.chart.null} statLabel="TVD from uniform" />
              </div>
            </Figure>
          )}
          <p>
            With 10,000 simulations, the smallest p-value we can measure is about 0.0001 (we count the real data as one more simulation, so
            the p-value is never exactly zero). We also require the effect to be big enough to matter, because with 100,000 rows even a
            harmless 1-point difference becomes &quot;significant&quot;.
          </p>
        </Section>

        <Section id="bootstrap" title="Bootstrapping">
          <p>
            The error bars on digit charts are <b>95% bootstrap intervals</b>. We resample the data with replacement 2,000 times, recompute
            each digit&apos;s share every time, and keep the middle 95%. It shows how much each bar could wobble from sampling alone. When the
            expected marker sits far outside the bar&apos;s interval, that digit is out of line.
          </p>
          <p className="text-sm text-muted">
            Shortcut used in the code: resampling categories with replacement is exactly a multinomial draw with the observed shares, so numpy
            can do all 2,000 resamples in one call.
          </p>
        </Section>

        <Section id="permutation" title="Permutation tests">
          <p>
            Some questions have no formula for &quot;expected&quot;. Did the data change at some point in time? Do a vendor&apos;s payments
            keep climbing? For these we <b>shuffle</b>: if time order doesn&apos;t matter (the null hypothesis), shuffling the rows
            shouldn&apos;t change the statistic much. We shuffle 1,000+ times and see how often the shuffled data looks as extreme as the real
            order.
          </p>
          <p>
            The change-point test tries every month as a split, compares the digit pattern before and after with TVD, and keeps the best
            split. Each shuffled dataset gets to pick its best split too, which keeps the test honest about having searched.
          </p>
          {change?.chart?.type === "timeline" && (
            <Figure>
              <NullChart dist={change.chart.null} statLabel="weighted TVD at the best split" />
              <p className="mt-2 text-xs text-muted">
                Tampered sales: best split at {String(change.statistics.change_date)}; no shuffled dataset came close.
              </p>
            </Figure>
          )}
        </Section>

        <Section id="multiple" title="Running many tests at once">
          <p>
            A scan runs 20+ tests. Even on perfect data, 1 in 100 tests gives p &lt; 0.01 by luck, so some &quot;findings&quot; would be
            false alarms. After all checks run, TELLTALE adjusts the p-values with the <b>Benjamini–Hochberg</b> procedure: sort the
            p-values, multiply each by (number of tests ÷ its rank), and keep the running minimum from the top. The result (the q-value) is
            roughly the share of findings at that level expected to be false alarms. A rating is lowered if its q-value isn&apos;t small enough.
          </p>
          <p>
            Ratings combine both ideas: <span className="text-warn">worth a look</span> needs p &lt; 0.01 and a meaningful effect;{" "}
            <span className="text-bad">strongly unusual</span> needs p &lt; 0.001, a large effect, and a q-value below 0.001.
          </p>
        </Section>

        <Section id="forest" title="Isolation Forest">
          <p>
            For each vendor we compute ~14 features: the share of payments just under $5,000, how far its first digits are from Benford, the
            share approved by one person, whether its amounts keep climbing, and so on. Each feature becomes a <b>robust z-score</b>: distance
            from the median in units of the median absolute deviation, which (unlike the mean and SD) a few extreme vendors can&apos;t distort.
            Small vendors&apos; shares are pulled towards the overall share first (a vendor with 2 of 3 round amounts isn&apos;t as convincing as
            one with 600 of 1,000).
          </p>
          <Figure>
            <svg viewBox="0 0 520 200" className="chart w-full" role="img" aria-label="Isolation Forest illustration: an outlier is separated by a few random cuts">
              <rect x="10" y="10" width="500" height="170" fill="none" stroke="var(--line)" />
              {[[60, 120], [90, 140], [110, 100], [130, 130], [150, 110], [170, 150], [95, 90], [140, 80], [180, 120], [120, 160], [75, 150], [160, 95], [200, 140], [105, 125]].map(([x, y], i) => (
                <circle key={i} cx={x} cy={y} r="4.5" fill="var(--c-null)" />
              ))}
              <circle cx="430" cy="40" r="6" fill="var(--c-tail)" />
              <line x1="300" x2="300" y1="10" y2="180" stroke="var(--c-observed)" strokeWidth="2" strokeDasharray="5 4" />
              <line x1="300" x2="510" y1="75" y2="75" stroke="var(--c-observed)" strokeWidth="2" strokeDasharray="5 4" />
              <text x="306" y="170">cut 1</text>
              <text x="440" y="90">cut 2</text>
              <text x="380" y="30" style={{ fill: "var(--c-tail)" }}>isolated in 2 cuts</text>
              <text x="40" y="60">typical vendors: need many cuts</text>
            </svg>
          </Figure>
          <p>
            The Isolation Forest builds hundreds of random trees. Each tree keeps cutting the data at random points on random features. An
            unusual vendor ends up alone after only a few cuts, a typical one after many. The average number of cuts becomes the anomaly score,
            and the 5% easiest to isolate are flagged. We only score the suspicious direction of each feature (more round numbers is odd,
            fewer isn&apos;t), and fix the random seed so every run gives the same answer.
          </p>
          <p>
            The model doesn&apos;t say <em>why</em>, so TELLTALE reads it off the features: the three with the largest z-scores become the
            reasons, each shown next to the typical vendor&apos;s value.
          </p>
        </Section>

        <Section id="limitations" title="Limitations">
          <ul className="list-disc space-y-2 pl-5">
            <li><b>Unusual is not wrong.</b> Fixed fees, refunds, round-number contracts and seasonal swings are all legitimate and all look unusual. Every finding needs a human to look at the context.</li>
            <li><b>Benford has limits.</b> It doesn&apos;t apply to assigned numbers (IDs, prices set by policy), narrow ranges, or data with minimums and maximums, and a careful fabricator can follow it.</li>
            <li><b>The validation is optimistic.</b> We planted the problems ourselves, in data built to be otherwise clean. Real fraud adapts.</li>
            <li><b>Approval limits are guesses</b> unless you configure the real ones; $5,000 and $10,000 are defaults.</li>
            <li><b>Small groups are hard.</b> A vendor with 5 payments can&apos;t show much statistically; shrinkage keeps them from dominating the ranking, but also hides real problems in small vendors.</li>
            <li><b>Simulation resolution.</b> 10,000 simulations can&apos;t show a p-value below ~0.0001; beyond that we use a normal approximation of the simulated tail, only for the multiple-testing step.</li>
            <li><b>Contamination is a choice.</b> The model always flags about 5% of groups, even in clean data. The ranking matters more than the cut-off.</li>
          </ul>
          <p className="text-sm text-muted">
            See the <Link href="/methods/" className="text-accent underline">Methods Lab</Link> for measured accuracy, and the code on{" "}
            <a href="https://github.com/jerryjerryjerry3/TellTale" className="text-accent underline">GitHub</a>.
          </p>
        </Section>
      </article>
    </div>
  );
}
