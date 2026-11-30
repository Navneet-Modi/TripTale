import type { Transition, Variants } from "framer-motion";

/**
 * Centralized motion tokens for TripTale.
 * All transitions target 60fps compositor-only properties (transform, opacity)
 * and degrade gracefully when prefers-reduced-motion is enabled.
 */

export const motionDurations = {
  instant: 0.12,
  fast: 0.22,
  normal: 0.38,
  story: 0.62,
} as const;

export const motionEasings = {
  editorial: [0.22, 1, 0.36, 1] as const,
  smoothOut: [0.16, 1, 0.3, 1] as const,
  scrubber: [0.4, 0, 0.2, 1] as const,
};

export const motionSprings = {
  gentle: {
    type: "spring" as const,
    stiffness: 220,
    damping: 26,
    mass: 0.9,
  },
  snappy: {
    type: "spring" as const,
    stiffness: 380,
    damping: 30,
    mass: 0.8,
  },
  photoPop: {
    type: "spring" as const,
    stiffness: 310,
    damping: 22,
    mass: 0.75,
  },
  cameraEase: {
    type: "spring" as const,
    stiffness: 140,
    damping: 24,
    mass: 1.1,
  },
} satisfies Record<string, Transition>;

export const reducedMotionTransition: Transition = {
  duration: 0.01,
};

export const motionVariants = {
  fadeSlideUp: {
    hidden: { opacity: 0, y: 14 },
    visible: {
      opacity: 1,
      y: 0,
      transition: {
        duration: motionDurations.normal,
        ease: motionEasings.editorial,
      },
    },
  },
  photoPopIn: {
    hidden: { opacity: 0, scale: 0.92, y: 10 },
    visible: {
      opacity: 1,
      scale: 1,
      y: 0,
      transition: motionSprings.photoPop,
    },
  },
  staggerContainer: {
    hidden: { opacity: 0 },
    visible: {
      opacity: 1,
      transition: {
        staggerChildren: 0.06,
        delayChildren: 0.04,
      },
    },
  },
  cardHover: {
    rest: { scale: 1, y: 0 },
    hover: {
      scale: 1.015,
      y: -3,
      transition: motionSprings.gentle,
    },
  },
} satisfies Record<string, Variants>;

export function resolveMotionVariants(
  prefersReducedMotion: boolean | null,
  variants: Variants,
): Variants {
  if (!prefersReducedMotion) {
    return variants;
  }

  return Object.fromEntries(
    Object.entries(variants).map(([key, value]) => {
      if (typeof value === "object" && value !== null) {
        return [
          key,
          {
            ...value,
            x: 0,
            y: 0,
            scale: 1,
            transition: reducedMotionTransition,
          },
        ];
      }
      return [key, value];
    }),
  );
}
