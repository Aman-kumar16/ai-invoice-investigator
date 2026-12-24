import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { pendingReview } from "../../../tests/fixtures/review";
import { ReviewForm } from "./ReviewForm";

afterEach(cleanup);
const controls = {
  onReplace: vi.fn(),
  onReview: vi.fn(),
  submitting: false,
  disabled: false,
  error: "",
  investigating: false,
  review: pendingReview,
};

// A pending investigation, pending correction or final decision blocks further decisions.
it.each([
  { investigating: true },
  { review: { ...pendingReview, replaced_by: "2" } },
  { review: { ...pendingReview, decision: "rejected" as const } },
])("offers notes only when locked %o", (props) => {
  render(<ReviewForm {...controls} {...props} validation="hold" />);
  expect(screen.getAllByRole("option")).toHaveLength(1);
  expect(screen.getByRole("option")).toHaveValue("note");
});

// Preserve a reason for retry if the server refuses a decision.
it("retains the rejection reason on failure", async () => {
  const onReview = vi.fn().mockResolvedValue(false);
  render(<ReviewForm {...controls} onReview={onReview} validation="matched" />);
  fireEvent.change(screen.getByLabelText("Review action"), {
    target: { value: "reject" },
  });
  const reason = screen.getByLabelText("Reason");
  fireEvent.change(reason, { target: { value: "  " } });
  const reject = screen.getByRole("button", { name: "Reject invoice" });
  expect(reject).toBeDisabled();
  fireEvent.change(reason, { target: { value: "Duplicate invoice" } });
  fireEvent.click(reject);
  await waitFor(() =>
    expect(onReview).toHaveBeenCalledWith({
      action: "reject",
      note: "Duplicate invoice",
    }),
  );
  expect(reason).toHaveValue("Duplicate invoice");
});
