import React from 'react';

interface Props {
  text: string;
}

/** Lightweight safe markdown renderer (bold, inline code, bullet lists, newlines). */
export const SimpleMarkdown: React.FC<Props> = ({ text }) => {
  const lines = text.split('\n');

  const renderInline = (line: string, keyPrefix: string) => {
    const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return (
          <strong key={`${keyPrefix}-b-${i}`} className="font-semibold text-[#14151A]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return (
          <code
            key={`${keyPrefix}-c-${i}`}
            className="rounded bg-[#F1F3F6] px-1.5 py-0.5 text-[12px] font-medium text-[#374151]"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={`${keyPrefix}-t-${i}`}>{part}</React.Fragment>;
    });
  };

  return (
    <div className="space-y-1.5 text-[14px] leading-relaxed text-[#252833]">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} className="h-1" />;
        if (trimmed.startsWith('- ')) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-1">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#FF5A1F]" />
              <span>{renderInline(trimmed.slice(2), `l-${idx}`)}</span>
            </div>
          );
        }
        return <p key={idx}>{renderInline(line, `p-${idx}`)}</p>;
      })}
    </div>
  );
};
