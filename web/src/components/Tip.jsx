export function Tip({ tip }) {
  if (!tip) return null;
  const shiftX = tip.flipX ? "-100%" : "0";
  const shiftY = tip.flipY ? "-100%" : "0";
  return (
    <p
      className="tip"
      style={{ left: tip.x, top: tip.y, transform: `translate(${shiftX}, ${shiftY})` }}
    >
      {tip.text}
    </p>
  );
}

export function tipFromEvent(event, text) {
  const wrap = event.currentTarget.closest(".rink-wrap").getBoundingClientRect();
  const offset = 14;
  const estimatedWidth = 270;
  const estimatedHeight = 76;
  let x = event.clientX - wrap.left + offset;
  let y = event.clientY - wrap.top + offset;
  let flipX = false;
  let flipY = false;
  if (x + estimatedWidth > wrap.width) {
    x = event.clientX - wrap.left - offset;
    flipX = true;
  }
  if (y + estimatedHeight > wrap.height) {
    y = event.clientY - wrap.top - offset;
    flipY = true;
  }
  return { text, x, y, flipX, flipY };
}
