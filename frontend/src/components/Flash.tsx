import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

/**
 * Shows its children and lets them light up briefly when ``value`` changed
 * since the last render (live ticker: what is new after the background
 * update stands out). Nothing flashes on the first render.
 */
export function Flash({
  value,
  children,
  className = "",
  style,
  title,
}: {
  value: unknown;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
  title?: string;
}) {
  const previous = useRef(value);
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (Object.is(previous.current, value)) return;
    previous.current = value;
    setOn(false);
    // Restart the animation even when two changes come in a row.
    const start = window.requestAnimationFrame(() => setOn(true));
    const stop = window.setTimeout(() => setOn(false), 2200);
    return () => {
      window.cancelAnimationFrame(start);
      window.clearTimeout(stop);
    };
  }, [value]);
  return (
    <span className={`${className}${on ? " flash" : ""}`} style={style} title={title}>
      {children}
    </span>
  );
}
