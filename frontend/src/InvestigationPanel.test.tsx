import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { InvestigationPanel } from "./InvestigationPanel";

afterEach(cleanup);
const controls = {
  onStart: vi.fn(),
  submitting: false,
  disabled: false,
  error: "",
};

// Disclosure must be visible before a user authorizes the model call.
it("requests investigation only after an explicit click", () => {
  render(<InvestigationPanel {...controls} job={null} />);
  const button = screen.getByRole("button", { name: "Investigate" });
  expect(button).toHaveAccessibleDescription(/evidence to Gemini/);
  expect(controls.onStart).not.toHaveBeenCalled();
  fireEvent.click(button);
  expect(controls.onStart).toHaveBeenCalledOnce();
});

// A pending or failed investigation must not charge for a second request.
it.each(["queued", "processing", "failed"] as const)(
  "avoids duplicate investigations while %s",
  (status) => {
    render(
      <InvestigationPanel
        {...controls}
        job={{
          status,
          result: null,
          error: status === "failed" ? "Provider unavailable." : null,
        }}
      />,
    );
    expect(screen.queryByRole("button")).toBeNull();
    if (status === "failed")
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Provider unavailable.",
      );
    else expect(screen.getByRole("status")).toBeVisible();
  },
);

// Evidence may contain untrusted markup; uncertain results need human review.
it("displays gaps and expandable evidence as inert text", () => {
  render(
    <InvestigationPanel
      {...controls}
      job={{
        status: "completed",
        error: null,
        result: {
          uncertain: true,
          cause: "No confirmation",
          recommendation: "Ask procurement",
          gaps: ["Missing amendment"],
          citations: [
            { id: "E1", title: "Supplier message", text: "<img src=secret>" },
          ],
        },
      }}
    />,
  );
  expect(screen.getByRole("status")).toHaveTextContent("Human review required");
  expect(screen.getByText("Missing amendment")).toBeVisible();
  expect(screen.getByText("Ask procurement")).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
  fireEvent.click(screen.getByText("E1"));
  expect(screen.getByText("<img src=secret>")).toBeVisible();
  expect(screen.queryByRole("img")).toBeNull();
});
