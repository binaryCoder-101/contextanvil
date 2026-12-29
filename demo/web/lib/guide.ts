/** How fast the spark catches up: in this many seconds, about two thirds of the way are gone. */
const LAG = 0.16;

/**
 * Where something is after some seconds that runs after a goal: fast while it is far behind, slow at
 * the end. Closer than half a pixel it is there. Many short steps lead as far as a few long ones, so
 * it looks the same on every computer.
 */
export function follow(place: number, goal: number, seconds: number): number {
  const next = goal + (place - goal) * Math.exp(-seconds / LAG);
  return Math.abs(goal - next) < 0.5 ? goal : next;
}
