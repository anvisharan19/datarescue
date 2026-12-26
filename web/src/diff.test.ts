import { expect, test } from "vitest";
import { diff, type Piece } from "./diff";

const show = (p: Piece[]) => p.map((x) => (x.differs ? `[${x.text}]` : x.text)).join("");
const both = (a: string, b: string) => diff(a, b).map(show);

test("marks only the characters that differ", () => {
  expect(both("Divya Reddy", "Divya Redy")).toEqual(["Divya Red[d]y", "Divya Redy"]);
  expect(both("9840055667", "9840155667")).toEqual(["9840[0]55667", "9840[1]55667"]);
});
test("ignores capitals", () => {
  expect(both("RAHUL", "Rahul")).toEqual(["RAHUL", "Rahul"]);
});
test("marks unrelated values whole", () => {
  expect(both("9000000001", "9111111112")).toEqual(["[9000000001]", "[9111111112]"]);
});
test("handles blanks", () => {
  expect(both("", "")).toEqual(["", ""]);
  expect(both("Asha", "")).toEqual(["[Asha]", ""]);
});
test("never loses text", () => {
  for (const [a, b] of [["No. 12, MG Rd", "12 MG Road"], ["K. Iyer", "Karthik Iyer"], ["José", "Jose"]] as const) {
    const [x, y] = diff(a, b);
    expect(x.map((p) => p.text).join("")).toBe(a);
    expect(y.map((p) => p.text).join("")).toBe(b);
  }
});
