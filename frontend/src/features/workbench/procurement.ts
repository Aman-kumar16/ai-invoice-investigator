import { api } from "../../lib/api/v1";

export async function orderRegister(signal: AbortSignal, supplier?: string) {
  const [orders, suppliers] = await Promise.all([
    api.orders(signal, supplier),
    api.suppliers(signal),
  ]);
  return { orders, suppliers };
}

export async function orderDetails(id: string, signal: AbortSignal) {
  const [order, lines, receipts] = await Promise.all([
    api.order(id, signal),
    api.orderLines(id, signal),
    api.receipts(signal, id),
  ]);
  const supplier = await api.supplier(order.supplier_id, signal);
  return { order, lines, receipts, supplier };
}

export async function receiptRegister(signal: AbortSignal, orderId?: string) {
  const [orders, suppliers, receipts] = await Promise.all([
    orderId
      ? api.order(orderId, signal).then((order) => [order])
      : api.orders(signal),
    api.suppliers(signal),
    api.receipts(signal, orderId),
  ]);
  const groups = await Promise.all(
    orders.map((order) => api.orderLines(order.id, signal)),
  );
  const lines = groups.flat();
  return { orders, suppliers, receipts, lines };
}
