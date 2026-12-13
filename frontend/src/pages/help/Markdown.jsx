import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "@/lib/api";

/** Same anchors as the backend (help/guides.py slugify), so search results and AI citations land on the heading. */
export const slugify = (t) => String(t).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "section";

const text = (children) => (Array.isArray(children) ? children.map(text).join("") : typeof children === "string" || typeof children === "number"
  ? String(children) : children?.props ? text(children.props.children) : "");

/** Guide screenshots are served behind the staff login, so they are fetched with the bearer token. */
function GuideImage({ src, alt }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    const name = (src || "").split("/").pop();
    let obj;
    api.get(`/help/img/${name}`, { responseType: "blob" })
      .then((r) => { obj = URL.createObjectURL(r.data); setUrl(obj); })
      .catch(() => setUrl(""));
    return () => obj && URL.revokeObjectURL(obj);
  }, [src]);
  if (url === "") return null;
  return (
    <span className="my-4 block overflow-hidden rounded-xl border border-white/10 bg-inset">
      {url ? <img src={url} alt={alt} loading="lazy" className="block w-full" /> : <span className="block aspect-[16/10]" aria-hidden />}
      {alt && <span className="block px-3 py-2 text-xs text-white/55">{alt}</span>}
    </span>
  );
}

function A({ href = "", children }) {
  const guide = href.match(/^(?:\.\/)?([a-z0-9-]+)\.md(#.*)?$/);
  if (guide) return <Link to={`/help/${guide[1]}${guide[2] || ""}`} className="text-jb-soft underline underline-offset-2 hover:text-white">{children}</Link>;
  if (href.startsWith("/")) return <Link to={href} className="text-jb-soft underline underline-offset-2 hover:text-white">{children}</Link>;
  const external = /^https?:/i.test(href);
  // Only web, mail and phone links; anything else (javascript:, data:) renders as plain text.
  if (!external && !/^(mailto|tel):/i.test(href) && !href.startsWith("#")) return <span>{children}</span>;
  return <a href={href} className="text-jb-soft underline underline-offset-2 hover:text-white" {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}>{children}</a>;
}

const heading = (Tag, cls) => function H({ children }) {
  return <Tag id={slugify(text(children))} className={`scroll-mt-6 ${cls}`}>{children}</Tag>;
};

const COMPONENTS = {
  h1: heading("h2", "mt-8 text-xl font-bold text-white"),
  h2: heading("h2", "mt-8 border-t border-white/[0.06] pt-6 text-lg font-semibold text-white"),
  h3: heading("h3", "mt-5 text-base font-semibold text-white"),
  h4: heading("h4", "mt-4 text-sm font-semibold text-white"),
  p: ({ children }) => <p className="mt-3 leading-relaxed text-white/80">{children}</p>,
  ol: ({ children }) => <ol className="mt-3 list-decimal space-y-1.5 pl-6 text-white/80 marker:text-white/50">{children}</ol>,
  ul: ({ children }) => <ul className="mt-3 list-disc space-y-1.5 pl-6 text-white/80 marker:text-white/50">{children}</ul>,
  li: ({ children }) => <li className="leading-relaxed">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-white">{children}</strong>,
  code: ({ children }) => <code className="rounded bg-white/10 px-1.5 py-0.5 text-[0.85em] text-white">{children}</code>,
  blockquote: ({ children }) => <blockquote className="mt-3 border-l-2 border-jb/60 pl-4 text-white/70">{children}</blockquote>,
  table: ({ children }) => <div className="mt-3 overflow-x-auto rounded-xl border border-white/10"><table className="w-full text-left text-sm">{children}</table></div>,
  thead: ({ children }) => <thead className="bg-white/5 text-xs uppercase tracking-wide text-white/60">{children}</thead>,
  th: ({ children }) => <th scope="col" className="px-3 py-2 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border-t border-white/[0.06] px-3 py-2 align-top text-white/80">{children}</td>,
  a: A,
  img: GuideImage,
};

export default function Markdown({ children }) {
  return <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>{children}</ReactMarkdown>;
}
