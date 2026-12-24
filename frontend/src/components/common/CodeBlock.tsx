import SyntaxHighlighter from "react-syntax-highlighter/dist/esm/prism-light";
import sql from "react-syntax-highlighter/dist/esm/languages/prism/sql";
import oneDark from "react-syntax-highlighter/dist/esm/styles/prism/one-dark";
import oneLight from "react-syntax-highlighter/dist/esm/styles/prism/one-light";

import { CopyButton } from "@/components/common/CopyButton";
import { useTheme } from "@/hooks/useTheme";

// Only SQL is registered, which keeps the highlighter small.
SyntaxHighlighter.registerLanguage("sql", sql);

interface CodeBlockProps {
  code: string;
  language?: "sql";
}

export function CodeBlock({ code, language = "sql" }: CodeBlockProps) {
  const { resolvedTheme } = useTheme();
  return (
    <div className="relative overflow-hidden rounded-lg border text-xs">
      <CopyButton
        text={code}
        label="Copy SQL"
        className="absolute top-1.5 right-1.5 z-10 bg-background/80"
      />
      <SyntaxHighlighter
        language={language}
        style={resolvedTheme === "dark" ? oneDark : oneLight}
        customStyle={{
          margin: 0,
          padding: "0.75rem",
          paddingRight: "2.5rem",
          fontSize: "0.75rem",
          background: "transparent",
        }}
        wrapLongLines
        // The backend sends each query as one long line: wrap it instead of scrolling sideways.
        codeTagProps={{
          style: { whiteSpace: "pre-wrap", wordBreak: "break-word" },
        }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}
