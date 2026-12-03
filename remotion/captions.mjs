export function captionPages(sentences, duration, maxWidth, measure) {
  const pages = [];
  for (let index = 0; index < sentences.length; index++) {
    const row = sentences[index];
    const start = Math.max(0, row.start);
    const end = Math.min(row.end, duration, sentences[index + 1]?.start ?? duration);
    if (end <= start) continue;
    const lines = [];
    let line = "";
    for (const word of row.text.trim().split(/\s+/).filter(Boolean)) {
      if (line && measure(`${line} ${word}`) > maxWidth) {
        lines.push(line);
        line = word;
      } else {
        line = line ? `${line} ${word}` : word;
      }
    }
    if (line) lines.push(line);
    const groups = [];
    for (let offset = 0; offset < lines.length; offset += 2) {
      groups.push(lines.slice(offset, offset + 2));
    }
    const total = groups.reduce((sum, group) => sum + group.join(" ").length, 0);
    let cursor = start;
    for (const [groupIndex, group] of groups.entries()) {
      const next = groupIndex === groups.length - 1
        ? end : cursor + (end - start) * group.join(" ").length / total;
      pages.push({start: cursor, end: next, lines: group});
      cursor = next;
    }
  }
  return pages;
}
