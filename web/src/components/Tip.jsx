export function Tip({ tip }) {
  if (!tip) return null;
  return (
    <p className="tip" style={{ left: tip.x, top: tip.y }}>
      {tip.text}
    </p>
  );
}

export function tipFromEvent(event, text) {
  const wrap = event.currentTarget.closest(".rink-wrap").getBoundingClientRect();
  return {
    text,
    x: event.clientX - wrap.left + 12,
    y: event.clientY - wrap.top + 12,
  };
}
