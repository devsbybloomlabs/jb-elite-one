import { ReactNode } from "react";

// One h1 per page. Dark field, large type, optional motif.
export function PageHero({ title, intro, children }: { title: string; intro?: string; children?: ReactNode }) {
  return (
    <section className="bg-ink text-white">
      <div className="mx-auto max-w-[1440px] px-4 pb-16 pt-14 md:px-10 md:pb-24 md:pt-24">
        <h1 className="reveal max-w-4xl text-[2.6rem] font-bold leading-[0.95] tracking-display md:text-[5.5rem]">
          {title}
        </h1>
        {intro ? <p className="reveal mt-6 max-w-2xl text-lg text-white/90 md:text-xl">{intro}</p> : null}
        {children ? <div className="reveal mt-8">{children}</div> : null}
      </div>
    </section>
  );
}
