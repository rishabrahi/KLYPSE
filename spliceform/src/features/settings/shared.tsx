import type { CSSProperties, ReactNode } from "react";
import css from "./tools.module.css";

export function ToolHeader({ label, title, description, actions }: {
  label: string; title: string; description: string; actions?: ReactNode;
}) {
  return <header className={css.header}><div><div className={css.kicker}><i />{label}</div><h1>{title}</h1><p>{description}</p></div>{actions}</header>;
}

export function ToolPanel({ title, description, action, children, footer }: {
  title: string; description?: string; action?: ReactNode; children: ReactNode; footer?: ReactNode;
}) {
  return <section className={css.panel}>
    <header className={css.panelHead}><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{action}</header>
    <div className={css.panelBody}>{children}</div>
    {footer && <footer className={css.panelFoot}>{footer}</footer>}
  </section>;
}

export function Field({ label, hint, error, children, wide }: {
  label: string; hint?: string; error?: string; children: ReactNode; wide?: boolean;
}) {
  return <div className={`${css.field} ${wide ? css.wide : ""}`}>
    <label><span>{label}</span>{children}</label>
    {hint && <small>{hint}</small>}
    {error && <small role="alert" className={css.error}>{error}</small>}
  </div>;
}

export function Choice({ values, ...props }: React.SelectHTMLAttributes<HTMLSelectElement> & { values: string[] }) {
  return <select {...props}>{values.map((value) => <option key={value}>{value}</option>)}</select>;
}

export function Meter({ value, label }: { value: number; label: string }) {
  const percent = Math.max(0, Math.min(100, value));
  return <div className={css.meter} role="progressbar" aria-valuenow={Math.round(percent)} aria-label={label}>
    <i style={{ "--meter-value": percent + "%" } as CSSProperties} />
  </div>;
}

export function Demo({ children = "Demo data" }: { children?: ReactNode }) {
  return <span className={css.demo}><i />{children}</span>;
}
