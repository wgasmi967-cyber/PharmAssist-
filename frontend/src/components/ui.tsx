import type { ReactNode } from 'react';

export function Card({ children, title }: { children: ReactNode; title?: string }) {
  return <section className="card">{title && <h2>{title}</h2>}{children}</section>;
}
export function PageHeader({ title, description, eyebrow, actions }: {
  title: string; description?: string; eyebrow?: string; actions?: ReactNode;
}) {
  return <header className="page-header">
    <div className="page-header-copy">{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h1>{title}</h1>
      {description && <p>{description}</p>}</div>
    {actions && <div className="page-header-actions">{actions}</div>}
  </header>;
}
export function Metric({ label, value, tone }: { label: string; value: ReactNode; tone?: 'green' | 'orange' | 'red' }) {
  return <div className={`metric${tone ? ` ${tone}` : ''}`}><span>{label}</span><strong>{value}</strong></div>;
}
export function Feedback({ error, pending, message }: { error?: Error | null; pending?: boolean; message?: string }) {
  return <>{pending && <p role="status">Traitement en cours…</p>}{error && <p className="error" role="alert">{error.message}</p>}{message && <p role="status" className="success">{message}</p>}</>;
}
export function LoadState({ pending, error }: { pending: boolean; error: Error | null }) {
  return <Feedback pending={pending} error={error} />;
}
