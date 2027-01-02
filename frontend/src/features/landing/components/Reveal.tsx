import { useEffect, useRef, useState, type ReactNode } from "react";

/**
 * Lets its content rise a little the first time it comes into view. Only a browser that can
 * watch for that ever hides it, so the content is there without the effect.
 */
export function Reveal({
  children,
  className = "",
  order = 0,
}: {
  children: ReactNode;
  className?: string;
  /** Its turn among blocks that appear together. */
  order?: 0 | 1 | 2 | 3;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    const el = ref.current;
    if (el === null || shown) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShown(true);
          observer.disconnect();
        }
      },
      { rootMargin: "0px 0px -6% 0px" },
    );
    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [shown]);
  return (
    <div
      ref={ref}
      className={`reveal ${className}`}
      data-wait={!shown || undefined}
      data-order={order}
    >
      {children}
    </div>
  );
}
