import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Home from "./page";

describe("Home page", () => {
  it("renders the main heading and the MVP roadmap", () => {
    render(<Home />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Panel en construcción");
    expect(screen.getAllByRole("listitem")).toHaveLength(8);
  });
});
