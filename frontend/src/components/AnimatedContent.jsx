// Adapted from React Bits AnimatedContent by David Haz. See ../../REACT-BITS-LICENSE.md.
import React, { useLayoutEffect, useRef } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { useReducedMotion } from 'motion/react';

gsap.registerPlugin(ScrollTrigger);

export default function AnimatedContent({ children }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();

  useLayoutEffect(() => {
    if (reduced) return;
    const context = gsap.context(() => {
      gsap.from(ref.current, {
        y: 16, opacity: 0, duration: 0.52, ease: 'power3.out', clearProps: 'transform,opacity',
        scrollTrigger: { trigger: ref.current, start: 'top 92%', once: true },
      });
    });
    return () => context.revert();
  }, [reduced]);

  return <div ref={ref}>{children}</div>;
}
