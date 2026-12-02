// Adapted from React Bits CountUp by David Haz. See ../../REACT-BITS-LICENSE.md.
import { animate, useInView, useReducedMotion } from 'motion/react';
import React, { useEffect, useRef } from 'react';

export default function CountUp({ value, digits = 0, suffix = '', duration = 0.68 }) {
  const ref = useRef(null);
  const inView = useInView(ref, { once: true });
  const reduced = useReducedMotion();
  const finalText = value.toFixed(digits) + suffix;

  useEffect(() => {
    const node = ref.current;
    if (reduced || !inView) {
      node.textContent = finalText;
      return;
    }
    const control = animate(0, value, {
      duration,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: current => { node.textContent = current.toFixed(digits) + suffix; },
    });
    return () => control.stop();
  }, [reduced, inView, value, digits, suffix, duration, finalText]);

  return (
    <>
      <span className="sr-only">{finalText}</span>
      <span aria-hidden="true" ref={ref}>{finalText}</span>
    </>
  );
}
