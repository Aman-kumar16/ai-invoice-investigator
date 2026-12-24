import { ScanLine, ShieldCheck } from "lucide-react";
import { InvoiceRegisterPage } from "../pages/InvoiceRegisterPage";

export default function App() {
  return (
    <>
      <header>
        <div className="wrap flex items-center justify-between gap-2">
          <div className="logo flex items-center gap-2">
            <span>
              <ScanLine size={23} />
            </span>
            Invoice Investigator
          </div>
          <div className="session flex items-center gap-2">
            <ShieldCheck size={16} />
            Private session
          </div>
        </div>
      </header>
      <InvoiceRegisterPage />
    </>
  );
}
