export function Highlights({ items, title = "Since last refresh" }) {
  if (!items || items.length === 0) return null;
  return (
    <div className="highlights">
      <p className="kicker">{title}</p>
      <div className="identity-cards highlight-cards">
        {items.map((item, index) => (
          <article key={`${item.key || item.title}-${index}`} className="identity-card highlight-card">
            <p className="kicker">{item.kicker}</p>
            <h3>{item.title}</h3>
            <p>{item.detail}</p>
          </article>
        ))}
      </div>
    </div>
  );
}

export function freshClass(row, keys, extra = "") {
  const key = row.key == null ? "" : String(row.key);
  const marked = Array.isArray(keys) && keys.map(String).includes(key);
  return [extra, marked ? "fresh" : ""].filter(Boolean).join(" ");
}
