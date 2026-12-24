import type { Invoice } from "../../src/lib/api/invoices";

export const pendingReview: Invoice["review"] = {
  decision: "pending",
  resolution: null,
  recipient: null,
  available_update: null,
  replaces: null,
  replaced_by: null,
  history: [],
};
