/**
 * Sparks that fly off a blow, as elements that the browser moves on its own. The whole way of a spark
 * is known in advance: a list of places (keyframes). So the page draws nothing while it flies.
 */

const GRAVITY = 760;
const STEPS = 9;

/** The way of one spark: it is thrown, falls, points to where it flies, and burns out. */
export function fly(
  x: number,
  y: number,
  angle: number,
  speed: number,
  seconds: number,
): Keyframe[] {
  const [vx, vy] = [Math.cos(angle) * speed, Math.sin(angle) * speed];
  return Array.from({ length: STEPS + 1 }, (_, i) => {
    const t = (i / STEPS) * seconds;
    // The air slows it down: a fast spark is short of breath.
    const air = (1 - Math.exp(-1.6 * t)) / 1.6;
    const down = vy * air + (GRAVITY * t * t) / 2;
    const turn = Math.atan2(vy * Math.exp(-1.6 * t) + GRAVITY * t, vx * Math.exp(-1.6 * t));
    const left = 1 - i / STEPS;
    return {
      transform: `translate(${(x + vx * air).toFixed(1)}px, ${(y + down).toFixed(1)}px) rotate(${turn.toFixed(2)}rad) scale(${(0.35 + 0.65 * left).toFixed(2)}, 1)`,
      opacity: Number(Math.min(left * 1.8, 1).toFixed(2)),
    };
  });
}

/**
 * Throws sparks into a layer, from a place on it. They fly up in a fan; `lean` turns it to the left
 * (-1) or to the right (1). They are gone after about a second.
 */
export function burst(layer: HTMLElement, x: number, y: number, power: number, lean = 0) {
  const count = Math.round(8 + 20 * power);
  for (let i = 0; i < count; i++) {
    const spark = document.createElement("i");
    spark.className = "spark";
    layer.append(spark);
    const angle = -Math.PI / 2 + lean * 0.95 + (Math.random() - 0.5) * (lean ? 1.2 : 2.3);
    const speed = (180 + Math.random() * 520) * (0.5 + power * 0.5);
    const seconds = 0.6 + Math.random() * 0.75;
    const flight = spark.animate(fly(x, y, angle, speed, seconds), {
      duration: seconds * 1000,
      delay: Math.random() * 60,
      fill: "both",
    });
    flight.onfinish = () => spark.remove();
  }
}
