/** A hook that measures a box, for options that need its pixel size (the gauge's ring and needle). */
import { useEffect, useRef, useState, type RefObject } from 'react';

export interface IBoxSize {
  width: number;
  height: number;
}

/** A box's size in pixels, kept current with a ResizeObserver (null until it is first measured). */
export function useBoxSize<T extends HTMLElement>(): [RefObject<T>, IBoxSize | null] {
  const ref = useRef<T>(null);
  const [size, setSize] = useState<IBoxSize | null>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () => {
      const width = Math.round(element.clientWidth);
      const height = Math.round(element.clientHeight);
      setSize((current) =>
        current && current.width === width && current.height === height ? current : { width, height }
      );
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    });
    observer.observe(element);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, []);
  return [ref, size];
}
