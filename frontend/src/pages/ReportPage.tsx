import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Field, INPUT } from "../components/ui/Field";
import { sendReport } from "../lib/api";
import type { Report } from "../types";

export function ReportPage() {
  const [kind, setKind] = useState<Report["kind"]>("remove_photos");
  const { mutate, isPending, isSuccess, error } = useMutation({ mutationFn: sendReport });
  const removal = kind === "remove_photos";

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    mutate({
      kind,
      brand: text("brand") || null,
      message: text("message"),
      contact_email: text("contact_email") || null,
    });
  };

  if (isSuccess) {
    return (
      <div className="max-w-md mx-auto px-4 pt-40 pb-24 text-center">
        <h1 className="text-2xl font-bold text-white">Thanks, we&apos;ve got it</h1>
        <p className="text-zinc-400 mt-2">A person will look at it.</p>
      </div>
    );
  }

  return (
    <div className="max-w-lg mx-auto px-4 pt-20 pb-16">
      <h1 className="text-2xl font-bold text-white mb-8">Report a problem</h1>
      <form onSubmit={onSubmit} className="space-y-5">
        <Field label="What is it about?">
          <select value={kind} onChange={(e) => setKind(e.target.value as Report["kind"])} className={INPUT}>
            <option value="remove_photos">Remove my brand&apos;s photos</option>
            <option value="wrong_label">An item is labelled wrong</option>
            <option value="other">Something else</option>
          </select>
        </Field>
        <Field label="Brand" hint={removal ? undefined : "Optional"}>
          <input name="brand" required={removal} maxLength={255} className={INPUT} />
        </Field>
        <Field label="Your email" hint={removal ? "So we can confirm it's done." : "Optional"}>
          <input name="contact_email" type="email" required={removal} maxLength={320} className={INPUT} />
        </Field>
        <Field label="Details">
          <textarea name="message" rows={4} required maxLength={1000} className={INPUT} />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-red-400">
            {error.message.includes("429")
              ? "Too many reports from here. Try again in an hour."
              : "That didn't send. Check the details and try again."}
          </p>
        )}
        <button
          type="submit"
          disabled={isPending}
          className="w-full py-3 rounded-full bg-violet-700 text-white font-medium hover:bg-violet-600 transition-colors disabled:opacity-40"
        >
          {isPending ? "Sending…" : "Send"}
        </button>
      </form>
    </div>
  );
}
