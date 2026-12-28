import {
  ClipboardList,
  FileSearch,
  PackageCheck,
  ScanLine,
  ShieldCheck,
  UsersRound,
} from "lucide-react";
import { useLayoutEffect, useRef } from "react";
import { Empty } from "../features/workbench/ui";
import { Register } from "../pages/Register";
import { Samples } from "../pages/Samples";
import { Invoice } from "../pages/Invoice";
import {
  GoodsReceipts,
  PurchaseOrderDetails,
  PurchaseOrders,
  Suppliers,
} from "../pages/Procurement";
import { recordId, useLocation } from "./location";

const links = [
  { path: "/invoices", label: "Invoice Register", Icon: FileSearch },
  { path: "/purchase-orders", label: "Purchase Orders", Icon: ClipboardList },
  { path: "/goods-receipts", label: "Goods Receipts", Icon: PackageCheck },
  { path: "/suppliers", label: "Suppliers", Icon: UsersRound },
];

export default function App() {
  const { path, params } = useLocation();
  const area = path === "/samples" ? "/invoices" : "/" + path.split("/")[1];
  const orderId = recordId(path, "purchase-orders");
  const invoiceId = recordId(path, "invoices");
  const main = useRef<HTMLElement>(null);
  const previousPath = useRef(path);
  useLayoutEffect(() => {
    if (previousPath.current === path) return;
    previousPath.current = path;
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [path]);
  return (
    <div className="workspace">
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          main.current?.focus();
        }}
      >
        Skip to content
      </a>
      <aside className="sidebar">
        <a className="brand" href="#/invoices">
          <span className="brand-mark">
            <ScanLine aria-hidden="true" size={22} />
          </span>
          <span>
            AI Invoice <br />
            Investigator
          </span>
        </a>
        <nav aria-label="Workspace">
          {links.map(({ path: target, label, Icon }) => (
            <a
              key={target}
              href={`#${target}`}
              aria-current={
                area === target
                  ? path === target
                    ? "page"
                    : "location"
                  : undefined
              }
            >
              <Icon size={18} aria-hidden="true" />
              <span>{label}</span>
            </a>
          ))}
        </nav>
        <div className="session-label">
          <ShieldCheck size={17} aria-hidden="true" /> Private demo session
        </div>
      </aside>
      <main ref={main} id="main" tabIndex={-1} key={path} className="work-area">
        {path === "/invoices" ? (
          <Register />
        ) : path === "/samples" ? (
          <Samples />
        ) : invoiceId ? (
          <Invoice id={invoiceId} />
        ) : path === "/purchase-orders" ? (
          <PurchaseOrders key={params.get("supplier")} />
        ) : orderId ? (
          <PurchaseOrderDetails id={orderId} />
        ) : path === "/goods-receipts" ? (
          <GoodsReceipts key={params.get("order")} />
        ) : path === "/suppliers" ? (
          <Suppliers />
        ) : (
          <Empty title="Page not found">
            <a href="#/invoices">Return to Invoice Register</a>
          </Empty>
        )}
      </main>
    </div>
  );
}
