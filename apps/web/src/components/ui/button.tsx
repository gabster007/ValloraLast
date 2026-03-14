import type { ButtonHTMLAttributes } from 'react';

export function Button(props: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className={`rounded-md bg-accent px-3 py-2 text-sm font-medium text-slate-950 hover:bg-sky-300 ${props.className || ''}`}
    />
  );
}
