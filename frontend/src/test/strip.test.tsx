import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Strip } from "../components/Strip";

test("a strip shows stronger motion higher and keeps short walks visible", () => {
  render(
    <Strip
      parts={[
        ["still", 400, 500],
        ["walking", 500, 500.5],
        ["running", 600, 630],
      ]}
      length={1440}
      label="31 min in motion"
    />,
  );
  const bars = [
    ...screen
      .getByRole("img", { name: "31 min in motion" })
      .querySelectorAll("rect"),
  ];
  const heights = bars.map((bar) => Number(bar.getAttribute("height")));
  expect(heights[0]).toBeLessThan(heights[1]);
  expect(heights[1]).toBeLessThan(heights[2]);
  expect(Number(bars[1].getAttribute("width"))).toBe(2);
  expect(Number(bars[2].getAttribute("width"))).toBe(30);
});
