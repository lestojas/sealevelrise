import { render, screen } from "@testing-library/react";
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { App } from "./App";

describe("scaffolding", () => {
  it("renders the app shell heading", () => {
    render(<App />);
    expect(
      screen.getByRole("heading", { name: /coastal sea level map/i })
    ).toBeInTheDocument();
  });

  it("fast-check is wired up (sanity property)", () => {
    // A trivial property just to confirm fast-check runs in the test env.
    fc.assert(
      fc.property(fc.integer(), fc.integer(), (a, b) => a + b === b + a)
    );
  });
});
