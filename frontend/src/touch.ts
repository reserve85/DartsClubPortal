/**
 * A phone or tablet (finger as the main pointer). There a dropdown never
 * opens the on-screen keyboard: the list is tapped, not searched.
 */
export const TOUCH = typeof window !== "undefined" && !!window.matchMedia?.("(pointer: coarse)").matches;
