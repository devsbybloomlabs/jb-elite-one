import type { Metadata } from "next";
import { about } from "@/content/about";
import { PageHero } from "@/components/PageHero";
import { ImageSlot } from "@/components/ImageSlot";
import { Timeline } from "@/components/motion/Timeline";

export const metadata: Metadata = {
  title: "About",
  description: about.intro,
  alternates: { canonical: "/about" },
};

export default function AboutPage() {
  return (
    <>
      <PageHero title={about.headline} intro={about.intro} />
      <section className="mx-auto grid max-w-[1440px] gap-12 px-4 py-16 md:grid-cols-12 md:gap-10 md:px-10 md:py-24" aria-labelledby="story">
        <h2 id="story" className="sr-only">Our story</h2>
        <div className="space-y-6 text-lg leading-relaxed md:col-span-7 md:col-start-1">
          {about.story.map((para) => (
            <p key={para}>{para}</p>
          ))}
        </div>
        <div className="md:col-span-4 md:col-start-9">
          <ImageSlot label="PLACEHOLDER: team or facility photograph (client to supply)" alt={about.imageAlt} ratio="3/4" />
        </div>
      </section>
      <section className="mx-auto max-w-[1440px] px-4 pb-16 md:px-10 md:pb-24" aria-labelledby="history-heading">
        <h2 id="history-heading" className="mb-12 text-4xl font-bold tracking-display md:mb-16 md:text-6xl">{about.historyTitle}</h2>
        <Timeline entries={about.history} label="Company milestones" />
      </section>
      <section className="bg-mist" aria-labelledby="values-heading">
        <div className="mx-auto max-w-[1440px] px-4 py-16 md:px-10 md:py-24">
          <h2 id="values-heading" className="text-4xl font-bold tracking-display md:text-6xl">{about.valuesTitle}</h2>
          <ul className="mt-12 grid gap-10 md:grid-cols-3">
            {about.values.map((v) => (
              <li key={v.title}>
                <h3 className="text-2xl font-semibold">{v.title}</h3>
                <p className="mt-3 text-lg text-muted">{v.body}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
