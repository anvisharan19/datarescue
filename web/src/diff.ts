export interface Piece {
  text: string;
  differs: boolean;
}

/** Marks the characters that differ between two values, ignoring capitals.
 *  Values with little in common are marked whole: scattered marks would only confuse. */
export function diff(a: string, b: string): [Piece[], Piece[]] {
  const x = [...a];
  const y = [...b];
  const same = (i: number, j: number) => x[i]!.toLowerCase() === y[j]!.toLowerCase();
  const best = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--)
      best[i]![j] = same(i, j) ? best[i + 1]![j + 1]! + 1 : Math.max(best[i + 1]![j]!, best[i]![j + 1]!);

  if (best[0]![0]! < 0.6 * Math.max(x.length, y.length)) return [whole(a), whole(b)];

  const left: Piece[] = [];
  const right: Piece[] = [];
  let i = 0;
  let j = 0;
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && same(i, j)) {
      add(left, x[i++]!, false);
      add(right, y[j++]!, false);
    } else if (j >= y.length || (i < x.length && best[i + 1]![j]! >= best[i]![j + 1]!)) {
      add(left, x[i++]!, true);
    } else {
      add(right, y[j++]!, true);
    }
  }
  return [left, right];
}

const whole = (text: string): Piece[] => (text ? [{ text, differs: true }] : []);

function add(pieces: Piece[], ch: string, differs: boolean) {
  const last = pieces.at(-1);
  if (last?.differs === differs) last.text += ch;
  else pieces.push({ text: ch, differs });
}
