/** One color key for points, wherever this page draws them. */
export const tone = (points: number) =>
  points === 0 ? 'none' : points <= 12 ? 'slight' : points <= 25 ? 'some' : points <= 40 ? 'strong' : 'full';
