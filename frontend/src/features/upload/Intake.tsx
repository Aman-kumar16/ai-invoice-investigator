import { useRef, useState } from "react";
import { ArrowRight, FileText, Upload, LockKeyhole, Mail } from "lucide-react";
import { selectSample, upload, type Invoice } from "../../lib/api/invoices";
type Props = {
  disabled: boolean;
  onSubmit: (fn: () => Promise<Invoice>) => void;
};
export function Intake({ disabled, onSubmit }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  function submit(files: FileList) {
    if (disabled || !files.length) return;
    const file = files[0];
    onSubmit(async () => {
      if (files.length !== 1) throw new Error("Choose one invoice at a time.");
      return upload(file);
    });
  }
  return (
    <>
      <div className="intake grid md:grid-cols-2 gap-6">
        <div
          className={"drop " + (dragging ? "dragging" : "")}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={(event) => {
            if (
              !event.currentTarget.contains(event.relatedTarget as Node | null)
            )
              setDragging(false);
          }}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            submit(event.dataTransfer.files);
          }}
        >
          <div className="paper" aria-hidden="true">
            <div />
            <div />
            <FileText size={33} />
          </div>
          <h2>Drop an invoice here</h2>
          <p>Text PDF, XRechnung or ZUGFeRD · Up to 5 MiB</p>
          <button
            className="primary"
            disabled={disabled}
            onClick={() => input.current?.click()}
          >
            <Upload size={17} />
            Choose file
          </button>
          <input
            aria-label="Upload an invoice"
            hidden
            type="file"
            accept=".xml,.pdf"
            ref={input}
            onChange={(event) => {
              if (event.target.files) submit(event.target.files);
              event.target.value = "";
            }}
          />
        </div>
        <div className="samples">
          <h2>Try a sample</h2>
          <p>
            These scenarios use the same invoice and purchase order. The emails
            differ, but the recorded price stays the same.
          </p>
          {[
            "Price change agreed",
            "Price change rejected",
            "Trace a price amendment",
          ].map((name, i) => (
            <button
              key={name}
              disabled={disabled}
              className="sample"
              onClick={() =>
                onSubmit(() =>
                  selectSample(
                    ["DEV-PRICE-A", "DEV-PRICE-B", "DEV-CHAIN-01"][i],
                  ),
                )
              }
            >
              <span className="stamp">
                <Mail size={21} />
              </span>
              <span>
                <small>Scenario {["A", "B", "C"][i]}</small>
                <strong>{name}</strong>
              </span>
              <ArrowRight className="ml-auto" size={18} />
            </button>
          ))}
        </div>
      </div>
      <p className="notice flex gap-2">
        <LockKeyhole className="shrink-0 mt-0.5" size={15} />
        <span>
          Use non-sensitive files only. Plain PDF text goes to Gemini. Files
          expire when your two-hour session ends.
        </span>
      </p>
    </>
  );
}
