import { memo, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { alignNumbers, markCitations } from "../../lib/citations.mjs";

/** The text of an answer. `open` is the citation whose document is open: { number, claim }. */
function Answer({ text, count, open, onOpen }) {
  const plugins = useMemo(() => [alignNumbers, [markCitations, { count }]], [count]);
  const components = {
    cite: ({ node }) => {
      const { dataNumber, dataClaim } = node.properties;
      const number = Number(dataNumber);
      return (
        <button type="button" className="citation" onClick={() => onOpen(number, dataClaim)}
          aria-label={`Show source ${number}`} aria-pressed={Boolean(open && open.number === number && open.claim === dataClaim)}>
          {number}
        </button>
      );
    },
    table: ({ children }) => <div className="table-scroll" tabIndex={0} role="region" aria-label="Table"><table>{children}</table></div>,
  };
  return (
    <div className="answer-markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={plugins} disallowedElements={["img", "a"]} unwrapDisallowed components={components}>{text}</ReactMarkdown>
    </div>
  );
}

export default memo(Answer);
